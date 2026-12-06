#!/usr/bin/env python3
# SPDX-License-Identifier: MulanPSL-2.0
"""FOUND-IT++ service endpoint — HTTP wrapper around the online stack.

Platform-neutral service form of the foundit primitive (the robonix
primitive driver wraps the same operations over MCP; this FastAPI app
exposes them over plain HTTP so the pipeline can run on a GPU box —
pku-rb — and be driven from anywhere, no Atlas required).

  POST /start   {config overrides}  -> spawn main_ros2.py, return pid
  POST /stop                          -> terminate the pipeline
  GET  /status                        -> running/pid/submaps/viser url
  POST /navigate_region {region}      -> region query + Dijkstra + follower
                                         (file handshake with navigate.py)

Run:  uvicorn server:app --host 0.0.0.0 --port 8012
"""
from __future__ import annotations

import json
import os
import shlex
import subprocess
import threading
import time

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="foundit-rbnx", version="0.1.0")

# ── shared state ─────────────────────────────────────────────────────────────
_lock = threading.Lock()
_proc: subprocess.Popen | None = None
_active_cfg: StartCfg | None = None   # the config the running pipeline was started with

REPO = os.environ.get("FOUNDIT_REPO", os.path.expanduser("~/lixinhao_HDD/foundit"))
PY = os.environ.get("FOUNDIT_PY", "/home/lixinhao/lixinhao_HDD/envs/foundit/bin/python")
# One log file per spawn (timestamped + latest symlink): interleaved appends
# from stacked processes made single-file logs unreadable.
RUNS_DIR = os.path.expanduser("~/lixinhao_HDD/foundit_runs")
CWD = REPO
DEFAULT_EXPORT_DIR = os.environ.get(
    "FOUNDIT_EXPORT_DIR", os.path.expanduser("~/foundit_export"))


class StartCfg(BaseModel):
    """Instance config; mirrors the foundit primitive's config.spec keys."""
    omega_checkpoint: str = os.path.expanduser(
        "~/lixinhao_HDD/foundit-weights/vggt_omega_1b_256_text.pt")
    image_topic: str = "/head_front_camera/rgb/image_raw"
    submap_size: int = 8
    lc_thres: float = 0.8
    backbone: str = "omega"
    da_model: str = "depth-anything/DA3-LARGE-1.1"
    da_seg: str = ""
    vis_map: bool = True
    places: bool = True
    auto_explore: bool = True
    map_export_dir: str = DEFAULT_EXPORT_DIR


def _alive() -> bool:
    return _proc is not None and _proc.poll() is None


def _build_cmd(c: StartCfg) -> list:
    cmd = [PY, f"{REPO}/main_ros2.py",
           "--image_topic", c.image_topic,
           "--use_odom_topic", "--odom_frame", "odom", "--base_frame", "base_link",
           "--camera_from_base_yaml", f"{REPO}/camera_from_base.yaml",
           "--lc_thres", str(c.lc_thres), "--submap_size", str(c.submap_size),
           "--vis_map", "--use_smaller_pe_model"]
    if c.backbone == "omega":
        cmd += ["--use_omega", "--omega_checkpoint", c.omega_checkpoint,
                "--omega_resolution", "256",
                "--omega_seg", f"{REPO}/checkpoints/omega_256_7.pt",
                "--omega_skip_alignment"]
    if c.backbone == "da3":
        cmd += ["--use_da", "--da_model", str(c.da_model)]
        if c.da_seg:
            cmd += ["--da_seg", str(c.da_seg)]
    if c.places:
        cmd += ["--places", "--places_full"]
    if c.auto_explore:
        cmd += ["--auto_explore", "--odom_scale"]
    if c.map_export_dir:
        os.makedirs(c.map_export_dir, exist_ok=True)
        cmd += ["--map_export_dir", c.map_export_dir]
    return cmd


@app.post("/start")
def start(c: StartCfg):
    global _proc, _active_cfg
    with _lock:
        if _alive():
            return {"ok": True, "already_running": True, "pid": _proc.pid}
        _active_cfg = c
        env = dict(os.environ)
        env.update({"RMW_IMPLEMENTATION": "rmw_zenoh_cpp",
                    "HF_HUB_OFFLINE": "1",
                    "HF_HOME": os.environ.get("FOUNDIT_HF_HOME",
                                              os.path.expanduser("~/.cache/huggingface")),
                    "PYTHONUNBUFFERED": "1",
                    "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True"})
        os.makedirs(RUNS_DIR, exist_ok=True)
        logf_path = os.path.join(RUNS_DIR, time.strftime("run_%Y%m%d_%H%M%S.log"))
        logf = open(logf_path, "ab")
        latest = os.path.join(RUNS_DIR, "latest.log")
        tmp_link = latest + ".tmp"
        if os.path.islink(latest) or os.path.exists(latest):
            try:
                os.remove(latest)
            except OSError:
                pass
        try:
            os.symlink(logf_path, tmp_link)
            os.replace(tmp_link, latest)
        except OSError as e:
            print(f"[foundit] latest.log update failed: {e}")
        # source the ROS env before exec: the spawned pipeline needs
        # AMENT_PREFIX_PATH/LD_LIBRARY_PATH that no login shell set for us
        env_setup = os.environ.get("FOUNDIT_ENV_SETUP",
                                   "/opt/foundit-data/envs/foundit/setup.bash")
        inner = " ".join(shlex.quote(a) for a in _build_cmd(c))
        wrapped = ["bash", "-c",
                   f"source {shlex.quote(env_setup)} > /dev/null && exec {inner}"]
        _proc = subprocess.Popen(wrapped, stdout=logf,
                                 stderr=subprocess.STDOUT, env=env,
                                 cwd=CWD, start_new_session=True)
        return {"ok": True, "pid": _proc.pid}


@app.post("/stop")
def stop():
    global _proc
    with _lock:
        if _proc is None:
            return {"ok": True, "was_running": False}
        _proc.terminate()
        try:
            _proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            _proc.kill()
        pid = _proc.pid
        _proc = None
        return {"ok": True, "stopped_pid": pid}


@app.get("/status")
def status():
    with _lock:
        running = _alive()
        tail = ""
        latest = os.path.join(RUNS_DIR, "latest.log")
        if os.path.exists(latest):
            with open(latest, "rb") as f:
                f.seek(0, os.SEEK_END)
                size = f.tell()
                f.seek(max(0, size - 4096))
                tail = f.read().decode(errors="replace")[-1200:]
        return {"ok": True, "running": running,
                "pid": _proc.pid if _proc else None,
                "viser": "http://<this-host>:8080" if running else None,
                "log_tail": tail}


@app.post("/navigate_region")
def navigate_region(body: dict):
    """Drive the robot to a named region via the file handshake with
    main_ros2's navigate watcher (foundit/navigate.py)."""
    region = str(body.get("region", "")).strip()
    if not region:
        raise HTTPException(400, "region required")
    if not _alive():
        raise HTTPException(409, "pipeline not running")
    nav_dir = (_active_cfg.map_export_dir if _active_cfg
               else DEFAULT_EXPORT_DIR)
    nav_dir = os.path.dirname(os.path.expanduser(nav_dir))
    os.makedirs(nav_dir, exist_ok=True)
    status_path = os.path.join(nav_dir, "status.json")
    try:
        os.remove(status_path)   # stale terminal state must not answer this goal
    except OSError:
        pass
    with open(os.path.join(nav_dir, "goal.json"), "w") as f:
        json.dump({"region": region}, f)
    status_path = os.path.join(nav_dir, "status.json")
    deadline = time.time() + 20
    state = "navigating"
    while time.time() < deadline:
        try:
            with open(status_path) as f:
                state = json.load(f).get("state", "navigating")
        except Exception:  # noqa: BLE001
            pass
        if state in ("arrived", "failed", "no_region"):
            break
        time.sleep(1.0)
    code = {"arrived": 200, "failed": 500, "no_region": 404}.get(state, 202)
    if code != 200:
        raise HTTPException(code, f"{state}: {region}")
    return {"ok": True, "state": state, "region": region}


@app.post("/map/export")
def map_export(body: dict):
    """Dump the live map: {"kind": "points"|"places"|"poses"} -> local file.

    File handshake with main_ros2's export watcher (see foundit/map_export.py).
    Returns the exported file path on the service host.
    """
    kind, out = body.get("kind", ""), body.get("out", "")
    if kind not in ("points", "places", "poses"):
        raise HTTPException(400, "kind must be points|places|poses")
    if out and ("/" in out or ".." in out):
        raise HTTPException(400, "out must be a bare filename")
    if not out:
        out = f"map_export_{kind}_{int(time.time())}{'.pcd' if kind == 'points' else '.json' if kind == 'places' else '.txt'}"
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "exports", os.path.basename(out))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    export_dir = (_active_cfg.map_export_dir if _active_cfg
                  else DEFAULT_EXPORT_DIR)
    export_dir = os.path.expanduser(export_dir)
    os.makedirs(export_dir, exist_ok=True)
    with open(os.path.join(export_dir, "request.json"), "w") as f:
        json.dump({"kind": kind, "out": out}, f)
    deadline = time.time() + 30
    while time.time() < deadline:
        if os.path.exists(out):
            return {"ok": True, "kind": kind, "file": out}
        time.sleep(0.5)
    raise HTTPException(504, "export watcher did not respond in 30 s")
