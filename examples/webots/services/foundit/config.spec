# Runtime configuration accepted by the FOUND-IT++ service.
#
# This documents the mapping passed as the package instance's `config:` value.
# It is not loaded as a schema. Values below are runtime defaults.

config:
  # absolute path to the VGGT-Omega checkpoint (256-text for the paper config).
  omega_checkpoint: ~/lixinhao_HDD/foundit-weights/vggt_omega_1b_256_text.pt
  omega_seg_checkpoint: ~/lixinhao_HDD/foundit/checkpoints/omega_256_7.pt

  # FOUND-IT source checkout and Python/ROS environment on the service host.
  foundit_repo: ~/lixinhao_HDD/foundit
  foundit_python: ~/lixinhao_HDD/envs/foundit/bin/python
  ros_setup: ~/lixinhao_HDD/envs/foundit/setup.bash
  hf_home: ~/.cache/huggingface
  log_path: ~/.robonix/logs/foundit.log
  map_export_dir: ~/.robonix/foundit/map
  camera_provider_id: tiago_camera

  # bool load the PE-Core CLIP model (--run_os); required by the
  # navigate_region room query, costs extra VRAM. Off by default.
  run_os: false

  # str room query text used by navigate_region (CLIP semantic regions,
  # e.g. "meeting room"). No effect unless run_os is true.
  region_query: meeting room

  # int image resolution for VGGT-Omega inference (256 = paper default).
  omega_resolution: 256

  # bool build without the text-alignment head (~0.77 GiB fp32 saved;
  # mapping never uses text alignment). Set false only for full
  # paper-fidelity runs on GPUs with >= 12 GB.
  omega_skip_alignment: true

  # "omega" (VGGT-Omega, paper backbone) or "da3" (Depth Anything 3
  # NESTED-GIANT, ungated — no checkpoint download needed).
  backbone: omega

  # when backbone is da3: HF repo id for the DA3 model.
  da_model: depth-anything/DA3NESTED-GIANT-LARGE

  # when backbone is da3: path to the places seg head checkpoint.
  da_seg: ~/lixinhao_HDD/foundit/checkpoints/giant_layer_28.pt

  # int frames per submap forward. Lower = less VRAM (4 fits 8 GB fp32;
  # 16 is the paper TUM protocol on 24 GB GPUs).
  submap_size: 8

  # float loop-closure retrieval distance threshold. Distances drift per
  # dataset (office_loop 0.68-1.1, TUM xyz 0.4-0.6) — recalibrate per scene.
  lc_thres: 0.8

  # float minimum optical-flow disparity in pixels before a keyframe is kept.
  min_disparity: 50.0

  # string odom frame published by the chassis bridge; main_ros2 anchors
  # submap poses to it and forward-propagates with odometry deltas.
  odom_frame: odom

  # string robot base frame (child of odom_frame).
  base_frame: base_link

  # string path to the hand-eye camera_from_base 4x4 YAML. Extracted from
  # the Webots URDF (zero head joints) — see FOUNDIT_INTEGRATION_PLAN.md.
  camera_from_base_yaml: ~/lixinhao_HDD/foundit/camera_from_base.yaml

  # bool calibrate metric scale from wheel odometry over the first meters
  # of travel (paper: first 3 m; code default 5 m). Needs a moving robot.
  odom_scale: true

  # bool use the complete places graph for room queries and route planning.
  places_full: true

  # bool use the lighter PE-B16 instead of PE-L14 (objects layer embed).
  use_smaller_pe_model: true

  # bool follow FOUND-IT's frontier route over the ground tiles and publish
  # velocity commands through its waypoint follower.
  auto_explore: true
