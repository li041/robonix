#!/usr/bin/env python3
# SPDX-License-Identifier: MulanPSL-2.0
"""Robonix service for FOUND-IT++ mapping and ground-tile navigation."""
from __future__ import annotations

import json
import os
import shlex
import signal
import subprocess
import threading
import time
from pathlib import Path

from robonix_api import ATLAS, Err, Ok, Service, Transport
from std_srvs_mcp import (
    SetBool_Request,
    SetBool_Response,
    Trigger_Request,
    Trigger_Response,
)

foundit = Service(id="foundit", namespace="robonix/service/foundit")

_lock = threading.Lock()
_proc: subprocess.Popen | None = None
_config: dict[str, str | int | float | bool] = {}
_camera_topic = ""
_camera_provider = ""
_log_path = ""

CAMERA_RGB = "robonix/primitive/camera/rgb"


def _resolved_path(cfg: dict, key: str, env: str, default: str) -> Path:
    return Path(str(cfg.get(key, os.environ.get(env, default)))).expanduser().resolve()


def _running() -> bool:
    return _proc is not None and _proc.poll() is None


def _tail_log(limit: int = 2000) -> str:
    if not _log_path or not os.path.isfile(_log_path):
        return ""
    with open(_log_path, "rb") as log_file:
        log_file.seek(0, os.SEEK_END)
        log_file.seek(max(0, log_file.tell() - limit))
        return log_file.read().decode(errors="replace")


def _build_command() -> list[str]:
    repo = Path(str(_config["repo"]))
    cmd = [
        str(_config["python"]), str(repo / "main_ros2.py"),
        "--image_topic", _camera_topic,
        "--use_odom_topic",
        "--odom_frame", str(_config["odom_frame"]),
        "--base_frame", str(_config["base_frame"]),
        "--camera_from_base_yaml", str(_config["camera_from_base_yaml"]),
        "--submap_size", str(_config["submap_size"]),
        "--min_disparity", str(_config["min_disparity"]),
        "--lc_thres", str(_config["lc_thres"]),
        "--places",
        "--map_export_dir", str(_config["map_export_dir"]),
        "--vis_map",
    ]
    if _config["run_os"]:
        cmd += ["--run_os"]
    if _config["auto_explore"]:
        cmd += ["--auto_explore"]
        if _config["odom_scale"]:
            cmd += ["--odom_scale"]
    if _config["places_full"]:
        cmd += ["--places_full"]
    if _config["use_smaller_pe_model"]:
        cmd += ["--use_smaller_pe_model"]
    if _config["backbone"] == "omega":
        cmd += [
            "--use_omega", "--omega_checkpoint", str(_config["omega_checkpoint"]),
            "--omega_seg", str(_config["omega_seg_checkpoint"]),
            "--omega_resolution", str(_config["omega_resolution"]),
        ]
        if _config["omega_skip_alignment"]:
            cmd += ["--omega_skip_alignment"]
    elif _config["backbone"] == "da3":
        cmd += ["--use_da", "--da_model", str(_config["da_model"])]
        if _config["da_seg"]:
            cmd += ["--da_seg", str(_config["da_seg"])]
    else:
        raise ValueError("backbone must be 'omega' or 'da3'")
    return cmd


def _start() -> tuple[bool, str]:
    global _proc, _log_path
    with _lock:
        if _running():
            return True, f"FOUND-IT is already running with pid {_proc.pid}"

        repo = Path(str(_config["repo"]))
        python = Path(str(_config["python"]))
        setup = Path(str(_config["env_setup"]))
        checkpoint = Path(str(_config["omega_checkpoint"]))
        segmentation = Path(str(_config["omega_seg_checkpoint"]))
        camera_extrinsics = Path(str(_config["camera_from_base_yaml"]))
        for path, label in ((repo / "main_ros2.py", "FOUND-IT main_ros2.py"),
                            (python, "FOUND-IT Python"), (setup, "ROS environment"),
                            (camera_extrinsics, "camera extrinsics file")):
            if not path.is_file():
                return False, f"{label} is missing: {path}"
        if not os.access(python, os.X_OK):
            return False, f"FOUND-IT Python is not executable: {python}"
        if _config["backbone"] == "omega" and not checkpoint.is_file():
            return False, f"VGGT-Omega checkpoint is missing: {checkpoint}"
        if _config["backbone"] == "omega" and not segmentation.is_file():
            return False, f"VGGT-Omega places checkpoint is missing: {segmentation}"

        Path(str(_config["map_export_dir"])).mkdir(parents=True, exist_ok=True)
        Path(_log_path).parent.mkdir(parents=True, exist_ok=True)
        env = dict(os.environ)
        env.update({
            "HF_HOME": str(_config["hf_home"]),
            "HF_HUB_DISABLE_XET": "1",
            "HF_HUB_OFFLINE": "1",
            "PYTHONUNBUFFERED": "1",
            "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True",
        })
        command = " ".join(shlex.quote(part) for part in _build_command())
        shell_command = f"source {shlex.quote(str(setup))} >/dev/null && exec {command}"
        log_file = open(_log_path, "ab")
        _proc = subprocess.Popen(
            ["bash", "-lc", shell_command], cwd=repo, env=env,
            stdout=log_file, stderr=subprocess.STDOUT, start_new_session=True,
        )
        log_file.close()
        return True, f"FOUND-IT started with pid {_proc.pid}"


def _stop() -> tuple[bool, str]:
    global _proc
    with _lock:
        process = _proc
        if process is None:
            return True, "FOUND-IT is not running"
        if process.poll() is not None:
            _proc = None
            return True, f"FOUND-IT exited with code {process.returncode}"
        try:
            os.killpg(process.pid, signal.SIGTERM)
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
        except ProcessLookupError:
            process.wait()
        _proc = None
    return True, f"FOUND-IT stopped (pid {process.pid})"


@foundit.on_init
def init(cfg: dict):
    global _config, _camera_topic, _camera_provider, _log_path
    try:
        repo = _resolved_path(
            cfg, "foundit_repo", "FOUNDIT_REPO", "~/lixinhao_HDD/foundit",
        )
        python = _resolved_path(
            cfg, "foundit_python", "FOUNDIT_PYTHON",
            "~/lixinhao_HDD/envs/foundit/bin/python",
        )
        setup = _resolved_path(
            cfg, "ros_setup", "FOUNDIT_ENV_SETUP",
            "~/lixinhao_HDD/envs/foundit/setup.bash",
        )
        omega_checkpoint = _resolved_path(
            cfg, "omega_checkpoint", "FOUNDIT_OMEGA_CHECKPOINT",
            "~/lixinhao_HDD/foundit-weights/vggt_omega_1b_256_text.pt",
        )
        omega_seg_checkpoint = _resolved_path(
            cfg, "omega_seg_checkpoint", "FOUNDIT_OMEGA_SEG_CHECKPOINT",
            str(repo / "checkpoints/omega_256_7.pt"),
        )
        camera_from_base = _resolved_path(
            cfg, "camera_from_base_yaml", "FOUNDIT_CAMERA_FROM_BASE",
            str(repo / "camera_from_base.yaml"),
        )
        map_export_dir = _resolved_path(
            cfg, "map_export_dir", "FOUNDIT_MAP_EXPORT_DIR", "~/.robonix/foundit/map",
        )
        _config = {
            "repo": str(repo), "python": str(python), "env_setup": str(setup),
            "omega_checkpoint": str(omega_checkpoint),
            "omega_seg_checkpoint": str(omega_seg_checkpoint),
            "camera_from_base_yaml": str(camera_from_base),
            "map_export_dir": str(map_export_dir),
            "hf_home": str(_resolved_path(
                cfg, "hf_home", "FOUNDIT_HF_HOME", "~/.cache/huggingface",
            )),
            "submap_size": int(cfg.get("submap_size", 8)),
            # --run_os loads the PE-Core CLIP model; required by the
            # navigate_region room query. Off by default (extra VRAM).
            "run_os": bool(cfg.get("run_os", False)),
            # Room query text for navigate_region (CLIP semantic regions).
            "region_query": str(cfg.get("region_query", "meeting room")),
            "min_disparity": float(cfg.get("min_disparity", 50.0)),
            "lc_thres": float(cfg.get("lc_thres", 0.8)),
            "omega_resolution": int(cfg.get("omega_resolution", 256)),
            "backbone": str(cfg.get("backbone", "omega")),
            "da_model": str(cfg.get("da_model", "depth-anything/DA3NESTED-GIANT-LARGE")),
            "da_seg": str(cfg.get("da_seg", "")),
            "auto_explore": bool(cfg.get("auto_explore", True)),
            "odom_scale": bool(cfg.get("odom_scale", True)),
            "places_full": bool(cfg.get("places_full", True)),
            "use_smaller_pe_model": bool(cfg.get("use_smaller_pe_model", True)),
            "omega_skip_alignment": bool(cfg.get("omega_skip_alignment", True)),
            "odom_frame": str(cfg.get("odom_frame", "odom")),
            "base_frame": str(cfg.get("base_frame", "base_link")),
        }
        _camera_provider = str(cfg.get("camera_provider_id", "tiago_camera"))
        camera = ATLAS.find_unique_capability(
            contract_id=CAMERA_RGB, transport=Transport.ROS2,
            provider_id=_camera_provider,
        )
        channel = foundit.connect_capability(camera, CAMERA_RGB, Transport.ROS2)
        _camera_topic = channel.endpoint
        _log_path = str(_resolved_path(cfg, "log_path", "FOUNDIT_LOG_PATH",
                                       "~/.robonix/logs/foundit.log"))
        return Ok()
    except Exception as exc:
        return Err(f"FOUND-IT initialization failed: {type(exc).__name__}: {exc}")


@foundit.on_shutdown
def shutdown():
    _stop()
    return Ok()


@foundit.mcp("robonix/service/foundit/mapping")
def mapping(req: SetBool_Request) -> SetBool_Response:
    """Start or stop FOUND-IT mapping and its ground-tile navigation loop."""
    ok, detail = _start() if req.data else _stop()
    return SetBool_Response(success=ok, message=detail)


@foundit.mcp("robonix/service/foundit/status")
def status(req: Trigger_Request) -> Trigger_Response:
    """Return FOUND-IT process, RGB binding, and map export status."""
    del req
    with _lock:
        running = _running()
        payload = {
            "running": running,
            "pid": _proc.pid if running else None,
            "camera_provider_id": _camera_provider,
            "image_topic": _camera_topic,
            "auto_explore": bool(_config.get("auto_explore", False)),
            "map_export_dir": _config.get("map_export_dir"),
            "log_tail": _tail_log(),
        }
    return Trigger_Response(success=True, message=json.dumps(payload))


@foundit.mcp("robonix/service/foundit/navigate_region")
def navigate_region(req: Trigger_Request) -> Trigger_Response:
    """Navigate to the configured named region (room query + path follow)."""
    del req
    with _lock:
        running = _running()
    if not running:
        return Trigger_Response(success=False,
                                message="pipeline not running (start mapping first)")
    export_dir = Path(str(_config.get("map_export_dir", "")))
    if not export_dir.is_dir():
        return Trigger_Response(success=False,
                                message="map export dir missing")
    req_path = export_dir / "request.json"
    out_path = export_dir / "navigate_result.json"
    out_path.unlink(missing_ok=True)
    req_path.write_text(json.dumps({
        "kind": "navigate_region",
        "query": str(_config.get("region_query", "")),
        "out": str(out_path),
    }))
    result = None
    for _ in range(120):   # room query + planning can take tens of seconds
        time.sleep(1)
        if out_path.exists():
            result = json.loads(out_path.read_text())
            break
    if result is None:
        return Trigger_Response(success=False,
                                message="navigate_region timed out (no result file)")
    return Trigger_Response(success=bool(result.get("ok")),
                            message=str(result.get("status", "")))


if __name__ == "__main__":
    foundit.run()
