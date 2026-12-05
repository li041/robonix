# Runtime configuration accepted by the FOUND-IT++ primitive.
#
# This documents the mapping passed as the package instance's `config:` value.
# It is not loaded as a schema. Values below are runtime defaults.

config:
  # absolute path to the VGGT-Omega checkpoint (256-text for the paper config).
  omega_checkpoint: /opt/foundit-data/hf/bucket_mirrors/vggt_omega_1b_256_text.pt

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
  da_seg: /home/lxh/FOUND-IT/checkpoints/giant_layer_28.pt

  # int frames per submap forward. Lower = less VRAM (4 fits 8 GB fp32;
  # 16 is the paper TUM protocol on 24 GB GPUs).
  submap_size: 8

  # float loop-closure retrieval distance threshold. Distances drift per
  # dataset (office_loop 0.68-1.1, TUM xyz 0.4-0.6) — recalibrate per scene.
  lc_thres: 0.8

  # string absolute ROS 2 topic, 30 Hz sensor_msgs/Image, FOUND-IT's only
  # visual input (monocular, uncalibrated).
  image_topic: /head_front_camera/rgb/image_raw

  # string odom frame published by the chassis bridge; main_ros2 anchors
  # submap poses to it and forward-propagates with odometry deltas.
  odom_frame: odom

  # string robot base frame (child of odom_frame).
  base_frame: base_link

  # string path to the hand-eye camera_from_base 4x4 YAML. Extracted from
  # the Webots URDF (zero head joints) — see FOUNDIT_INTEGRATION_PLAN.md.
  camera_from_base_yaml: /home/lxh/FOUND-IT/camera_from_base.yaml

  # bool calibrate metric scale from wheel odometry over the first meters
  # of travel (paper: first 3 m; code default 5 m). Needs a moving robot.
  odom_scale: true

  # bool use the lighter PE-B16 instead of PE-L14 (objects layer embed).
  use_smaller_pe_model: true
