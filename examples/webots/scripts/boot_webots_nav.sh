#!/usr/bin/env bash
# One-shot: Webots(office_building) + FOUND-IT online mapping + auto driver
set -uo pipefail

WEBOTS_DIR=/home/lxh/robonix/examples/webots
PY=/opt/foundit-data/envs/foundit/bin/python
ENV_SETUP=/opt/foundit-data/envs/foundit/setup.bash

cd "$WEBOTS_DIR"

echo "[1/4] starting sim (proxy stripped, world=office_building)"
ROBONIX_WEBOTS_WORLD=office_building.wbt \
  env -u HTTP_PROXY -u HTTPS_PROXY -u ALL_PROXY -u http_proxy -u https_proxy -u all_proxy \
  bash sim/start.sh 2>&1 | tail -2

echo "[2/4] waiting for camera topic..."
for i in $(seq 1 60); do
  if docker exec robonix_tiago_sim bash -lc \
    'source /opt/ros/humble/setup.bash; export RMW_IMPLEMENTATION=rmw_zenoh_cpp; ros2 topic list 2>/dev/null | grep -q head_front_camera'; then
    echo "topics ready after ${i}0s"; break
  fi
  sleep 10
done

echo "[3/4] launching FOUND-IT online mapping"
source "$ENV_SETUP"
export RMW_IMPLEMENTATION=rmw_zenoh_cpp
export HF_HOME=/opt/foundit-data/hf HF_HUB_DISABLE_XET=1 HF_HUB_OFFLINE=1
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
nohup "$PY" /home/lxh/FOUND-IT/main_ros2.py \
  --image_topic /head_front_camera/rgb/image_raw \
  --use_odom_topic --odom_frame odom --base_frame base_link \
  --camera_from_base_yaml /home/lxh/FOUND-IT/camera_from_base.yaml \
  --use_omega \
  --omega_checkpoint /opt/foundit-data/hf/bucket_mirrors/vggt_omega_1b_256_text.pt \
  --omega_resolution 256 --omega_skip_alignment \
  --lc_thres 0.8 --submap_size 4 --odom_scale \
  --use_smaller_pe_model --vis_map \
  > /home/lxh/tmp/mainros2_online.log 2>&1 &
echo "main_ros2 pid $!"

echo "[4/4] launching auto driver (in container)"
docker exec -d robonix_tiago_sim bash -lc \
  'source /opt/ros/humble/setup.bash; export RMW_IMPLEMENTATION=rmw_zenoh_cpp; python3 /robonix_pkgs/primitives/auto_driver.py --odom /odom > /robonix_runtime/soma/auto_driver.log 2>&1'

sleep 10
echo "=== main_ros2 log head:"
head -8 /home/lxh/tmp/mainros2_online.log
echo "=== driver log tail:"
docker exec robonix_tiago_sim bash -c 'tail -2 /robonix_runtime/soma/auto_driver.log'
echo "READY (viser: http://localhost:8080)"
