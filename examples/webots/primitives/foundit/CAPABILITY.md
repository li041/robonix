# FOUND-IT++ primitive — 在线 VGGT-Omega/DA3 建图 + places 导航。

拥有 `primitive/foundit/*`。管理 main_ros2.py 子进程（VGGT-Omega 在线 SLAM
+ viser 可视化 + places 图导航），并通过 MCP 暴露能力：

  primitive/foundit/status          rpc (MCP, JSON 栈快照)
  primitive/foundit/start           rpc  (MCP, 启动建图栈)
  primitive/foundit/stop            rpc  (MCP)
  primitive/foundit/navigate_region rpc  (MCP, 区域目标 → Dijkstra → 跟踪)

驱动在 **宿主机** 运行：sim 容器是 host 网络（相机/odom/cmd_vel 经 zenoh 共
享），main_ros2.py 需要宿主机 GPU 与 FOUND-IT checkout——两者都不在容器内。

## 依赖

- Webots sim 容器（`bash sim/start.sh`，world=`office_building.wbt`）
- FOUND-IT checkout：`/home/lxh/FOUND-IT`（含 local-docs 适配补丁）
- foundit env：`/opt/foundit-data/envs/foundit`（robostack rclpy + torch 2.11 cu130）
- VGGT-Omega 256-text 权重（bucket 镜像手动下载）或 DA3 路径（免下载）

## 使用

```sh
bash scripts/start.sh          # 注册 primitive（需 Atlas）
# 经 MCP 调 robonix/primitive/foundit/start 启动建图
# viser: http://localhost:8080
```

适配背景与基准：`/home/lxh/FOUND-IT/local-docs/`（三份文档）。
