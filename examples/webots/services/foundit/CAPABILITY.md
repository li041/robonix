# FOUND-IT service

Provides `robonix/service/foundit/*` for online mapping and frontier navigation.

- `robonix/service/foundit/status` reports the pipeline state, camera provider,
  resolved RGB topic, and map export directory.
- `robonix/service/foundit/mapping` starts or stops the mapping pipeline. When
  `auto_explore` is enabled, FOUND-IT's ground-tile frontier planner drives its
  waypoint follower and publishes velocity commands to the robot.
- `robonix/service/foundit/navigate_region` runs the configured CLIP room query
  and uses the same FoundIt waypoint follower to navigate to that room.

The RGB topic is resolved through Atlas from the configured camera provider's
`robonix/primitive/camera/rgb` capability. It is not selected by a local topic
guess. Odometry and `/cmd_vel` use the Webots ROS 2 graph.

The service host needs the FOUND-IT checkout, its configured Python/ROS
environment, VGGT-Omega and places checkpoints, and camera extrinsics. See
`config.spec` for the runtime paths and model settings.
