#!/usr/bin/env python3
# SPDX-License-Identifier: MulanPSL-2.0
"""FOUND-IT++ primitive — Capability-based driver.

Owns `primitive/foundit/*`. Manages the main_ros2.py subprocess (VGGT-Omega
online SLAM + viser + places navigation) and exposes:

  primitive/foundit/status          rpc (MCP, JSON stack snapshot)
  primitive/foundit/start           rpc  (MCP, launches the mapping stack)
  primitive/foundit/stop            rpc  (MCP)
  primitive/foundit/navigate_region rpc  (MCP, region goal via ROS topic;
                                         main_ros2 side handles Dijkstra +
                                         WaypointFollower execution)

The driver runs on the HOST: the sim container is host-networked, so the
zenoh ROS graph (camera/odom/cmd_vel) is shared; main_ros2.py needs the
host GPU and the FOUND-IT checkout, neither of which exist in-container.
"""
from __future__ import annotations

import json
import os
import subprocess
import threading

from robonix_api import Primitive, Ok, Err, Deferred
import std_msgs_mcp
from std_msgs_mcp import Empty, String

foundit = Primitive(id="foundit", namespace="robonix/primitive/foundit")

# ── shared state ─────────────────────────────────────────────────────────────
state_lock = threading.Lock()
proc: subprocess.Popen | None = None
cfg: dict = {}

MAIN = "/home/lxh/FOUND-IT/main_ros2.py"
PY = "/opt/foundit-data/envs/foundit/bin/python"
LOG = "/home/lxh/tmp/foundit_mainros2.log"
CWD = "/home/lxh/FOUND-IT"


def _alive() -> bool:
    return proc is not None and proc.poll() is None


def _build_cmd() -> list[str]:
    lc = str(cfg.get("lc_thres", "0.8"))
    w = str(cfg.get("submap_size", "4"))
    cmd = [
        PY, MAIN,
        "--image_topic", str(cfg.get("image_topic", "/head_front_camera/rgb/image_raw")),
        "--use_odom_topic",
        "--odom_frame", str(cfg.get("odom_frame", "odom")),
        "--base_frame", str(cfg.get("base_frame", "base_link")),
        "--camera_from_base_yaml", str(cfg.get("camera_from_base_yaml",
                                               "/home/lxh/FOUND-IT/camera_from_base.yaml")),
        "--use_omega",
        "--omega_checkpoint", str(cfg.get("omega_checkpoint",
                                          "/opt/foundit-data/hf/bucket_mirrors/vggt_omega_1b_256_text.pt")),
        "--omega_resolution", str(cfg.get("omega_resolution", "256")),
        "--omega_skip_alignment",
        "--lc_thres", lc,
        "--submap_size", w,
        "--odom_scale",
        "--use_smaller_pe_model",
        "--vis_map",
    ]
    da_seg = cfg.get("da_seg")
    if cfg.get("backbone") == "da3":
        cmd += ["--use_da", "--da_model",
                str(cfg.get("da_model", "depth-anything/DA3NESTED-GIANT-LARGE"))]
        if da_seg:
            cmd += ["--da_seg", str(da_seg)]
    return cmd


@foundit.on_init
def init(c):
    global cfg
    with state_lock:
        cfg = dict(c or {})


@foundit.mcp("robonix/primitive/foundit/start")
def start(msg: Empty) -> String:
    global proc
    with state_lock:
        if _alive():
            return String(json.dumps({"ok": True, "already_running": True,
                                      "pid": proc.pid}))
        env = dict(os.environ)
        env.update({
            "HF_HOME": "/opt/foundit-data/hf",
            "HF_HUB_DISABLE_XET": "1",
            "HF_HUB_OFFLINE": "1",
            "RMW_IMPLEMENTATION": "rmw_zenoh_cpp",
            "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True",
        })
        logf = open("/home/lxh/tmp/foundit_mainros2.log", "ab")
        proc = subprocess.Popen(_build_cmd(), stdout=logf,
                                stderr=subprocess.STDOUT, env=env,
                                cwd=CWD, start_new_session=True)
        return String(json.dumps({"ok": True, "pid": proc.pid}))


@foundit.mcp("robonix/primitive/foundit/stop")
def stop(msg: Empty) -> String:
    global proc
    with state_lock:
        if proc is None:
            return String(json.dumps({"ok": True, "was_running": False}))
        pid = proc.pid
        proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
    with state_lock:
        proc = None
    return String(json.dumps({"ok": True, "stopped_pid": pid}))


@foundit.mcp("robonix/primitive/foundit/status")
def status(msg: Empty) -> String:
    with state_lock:
        running = _alive()
        tail = ""
        if os.path.exists(LOG):
            with open(LOG, "rb") as f:
                f.seek(0, os.SEEK_END)
                size = f.tell()
                f.seek(max(0, size - 4096))
                tail = f.read().decode(errors="replace")[-1500:]
        return String(json.dumps({"ok": True, "running": running,
                                  "pid": proc.pid if proc else None,
                                  "log_tail": tail}))
