# FOUND-IT++ 接入 Robonix 方案（v1 · 讨论稿）

> 状态：方向已与用户确认（完全替换 nav2/rbnx mapping；server 包形态；部署平台
> pku-rb 4×5090）。本文档是实施的基准，变更需在此文件留痕。
> 实测依据：本机 5060 Ti 已完成的适配与基准见
> `/home/lxh/FOUND-IT/local-docs/`（DA3-适配开发文档 / TUM-基准结果汇总）。

## 1. 目标

FOUND-IT++（VGGT-Omega/DA3 前馈 SLAM + 场景图 + places 导航）以 **robonix
server 包**形态接入，**完全替换** nav2 与 rbnx mapping 服务：

- 建图：单目 RGB 在线 SLAM（places 图 + 稀疏点云 + 回环），不再产出 2D 栅格
- 导航：regions 查询 → places 图 Dijkstra → WaypointFollower 纯跟踪 → /cmd_vel
- 部署平台：pku-rb 4×5090（robonix 栈 + FOUND-IT++ fp32 全精度共存）
- 本机 5060 Ti 8GB：开发验证（DA3 bf16 / 256-text 紧凑配置）

## 2. 平台矩阵

| 平台 | 跑什么 | 备注 |
|---|---|---|
| 本机 5060 Ti 8GB | DA3 bf16 / 256-text 紧凑配置 + Webots 仿真 | robnix 栈与 FOUND-IT++ 显存互斥，二选一 |
| pku-rb 4×5090 | foundit-rbnx 服务包正式部署 + fp32 论文协议复现 | 注意：根盘满走 DataDisk；ssh 重试；无头——Webots 仿真仍在本机 |

## 3. 包设计：foundit-rbnx

参照 service-map-rbnx 结构（`examples/webots/rbnx-boot/cache/` 里现有范本）：

```
foundit-rbnx/
├── package_manifest.yaml      # capabilities + Driver + start/stop
├── config.spec                # instance 配置（backbone/world/lc_thres/...）
├── capabilities/
│   ├── foundit_mapping.v1.toml    # 在线建图（rpc，viser 端口随响应返回）
│   ├── foundit_navigate_region.v1.toml  # regions 查询→导航（rpc）
│   ├── foundit_query_objects.v1.toml    # 物体查询（rpc，依赖 sam3）
│   └── driver.v1.toml             # 共享生命周期
├── driver/                    # CMD_INIT: 拉起 main_ros2.py；CMD_SHUTDOWN: 清理
├── config/                    # office_building 部署参数（本机/pku-rb 两套）
└── scripts/                   # pdl.py / render_h.py / bag2frames.py
```

### capabilities 草案

| 契约 ID | 模式 | 说明 |
|---|---|---|
| `robonix/service/foundit/mapping` | rpc | 启停在线建图（内部 main_ros2），返回 viser URL |
| `robonix/service/foundit/navigate_region` | rpc | regions 查询 + Dijkstra + 跟踪，run_id + /status /cancel |
| `robonix/service/foundit/object_query` | rpc | SAM3 现场检测 + 点云（依赖 sam3 权重） |

生命周期：Driver(CMD_INIT) 校验依赖（相机话题/odom/权重文件）→ 后台拉起
main_ros2.py；CMD_SHUTDOWN pkill + 清理。**导航执行器**（WaypointFollower）
常驻于 mapping 进程内（FOUND-IT 原生设计），navigate_region 只是设置目标。

## 4. 导航链路（替换 nav2 的对应关系）

| nav2/rbnx 现有 | FOUND-IT++ 替代 | 状态 |
|---|---|---|
| 2D 栅格（rbnx mapping） | places 图（拓扑+度量混合，Dijkstra 可查） | ✅ 已在产出 |
| nav2 规划器（全局+局部） | places 图 Dijkstra + reactive 避障（auto_driver 的 scan/位移逻辑） | ✅ 路径规划已有（pathfinding.py），reactive 避障已在 auto_driver 验证 |
| nav2 执行器 | WaypointFollower 纯跟踪 10Hz → /cmd_vel | ✅ FOUND-IT 原生（main_ros2 内置） |
| explore 技能（frontier） | FOUND-IT compute_frontier（places 图上） | ✅ 原生 |
| TF/里程计对齐 | odom 前向传播 + 5m 尺度标定 | ✅ 原生（--use_odom_topic --odom_scale） |

## 5. 分阶段实施与验收

| 阶段 | 内容 | 验收标准 | 状态 |
|---|---|---|---|
| M1 | Webots 在线建图（本机） | office_building 上持续产出 submaps，viser 可见，无 OOM | 🔧 进行中（关键帧门控 bug 修复中） |
| M2 | robnx 分支工具与文档落盘 | 本分支含 driver/脚本/方案文档 | ✅ 本分支 |
| M3 | foundit-rbnx 包骨架 + rbnx boot 一键起 | `rbnx boot -f` 含 foundit 服务后，viser 可访问 | 待实施 |
| M4 | 房间导航复现（V-D） | 查询 building 内某区域名 → 自主到达（odom 判定进入目标区域） | 待实施（M1 后） |
| M5 | pku-rb fp32 全精度复现（含对齐头、w16） | xyz ATE ≤ 0.017 验证残留差距归因 | 待实施（数据在本地 /opt） |
| M6 | sam3 物体层 + 语义查询 | /object_pcd 可查 | 待实施（sam3 镜像权重已缓存） |

## 6. 已知风险与决策记录

| # | 决策/风险 | 结论（2026-11-29 用户确认） |
|---|---|---|
| 1 | 接入形态 | server 包（foundit-rbnx）✅ |
| 2 | 与 nav2/rbnx mapping 关系 | **完全替换**（非并行共存）✅ |
| 3 | fp32 全精度显存 | pku-rb 5090 平台 ✅；本机 8GB 用 DA3 bf16/紧凑配置 |
| 4 | 回环阈值按数据集漂移 | LC-debug 校准流程（office 0.75 / TUM 0.8 / 需逐场景定） |
| 5 | 256-text fp32 xyz 残留差距 13-20% | M5 在 pku-rb fp32+对齐头开启复现归因 |
| 6 | 玻璃幕墙导致激光穿透 | auto_driver 位移式卡死检测已覆盖；长期可加视觉变化检测 |
| 7 | 8GB 与 robonix 栈显存互斥 | FOUND-IT++ 运行时 rbnx shutdown；或部署于 pku-rb |

## 7. 本机环境事实（复现依赖）

- sim 容器 host 网络：zenohd 127.0.0.1:7447 与宿主机进程天然互通
- 相机话题：`/head_front_camera/rgb/image_raw`（30Hz, 640×480）
- 里程计：`/odom` + `odom→base_link` TF（diffdrive 桥发布）
- 底盘：`/cmd_vel`（diffdrive 桥订阅）
- 避坑：rbnx shutdown 会连带杀死容器内 ros2 launch 树（进程组级 kill）——
  需要 sim 的 ROS 图时，shutdown 后必须 `docker restart robonix_tiago_sim`
- office_building world 由 `ROBONIX_WEBOTS_WORLD` 环境变量选择；
  **docker restart 不清容器 /tmp**——webots IPC 残留会导致控制器连不上，
  必须用 `sim/stop.sh`（compose down）而非 restart
