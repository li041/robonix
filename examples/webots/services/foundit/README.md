# FOUND-IT Robonix service

This service runs FOUND-IT++ online RGB mapping and can enable its native
ground-tile frontier navigation. It binds its RGB input through Atlas to a
Robonix camera provider, then consumes the provider's ROS 2 image topic. The
FOUND-IT waypoint follower publishes velocity commands into the Webots ROS 2
graph.

## Runtime configuration

The service host needs the FOUND-IT checkout, model checkpoints, camera
extrinsics, GPU, and the ROS environment used by the simulator. The paths and
frontier-navigation option are listed in `config.spec`. `camera_provider_id`
defaults to `tiago_camera` and must name a provider that offers
`robonix/primitive/camera/rgb` over ROS 2.

## Build and start

From the repository root, with Atlas and the simulator's camera primitive
running:

```bash
rbnx build -p examples/webots/services/foundit
rbnx start -p examples/webots/services/foundit --endpoint 127.0.0.1:50051
```

The lifecycle initialization verifies the Atlas camera binding. Call
`robonix/service/foundit/mapping` with `data: true` to start mapping and with
`data: false` to stop it. Call `robonix/service/foundit/status` to inspect the
RGB binding, process, and recent log output. With `run_os: true`,
`robonix/service/foundit/navigate_region` uses `region_query` and FoundIt's
room planner and waypoint follower to navigate to the configured room.

Build this package from the same pku-rb checkout that runs the Webots
simulator. Its local GPU and ROS environment run the model process beside the
simulator's Zenoh router.

With `auto_explore: true`, FOUND-IT builds its places graph and ground tiles,
plans to frontier tiles, and uses its waypoint follower for navigation. The
default map export directory is `~/.robonix/foundit/map` on the service host.
