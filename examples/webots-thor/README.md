# webots-thor — full-stack split deployment on the AGX Thor DevKit

One `rbnx boot` on the Thor board brings up the whole stack for the TIAGo
Webots simulation:

- **Thor board** (JetPack 7, CUDA, arm64): Atlas, Chronos, soma, executor,
  pilot, liaison, vitals, mapping, nav2, and Scene (native, CUDA DualMap),
  plus explore (docker).
- **Ubuntu sim host** (the laptop): the four TIAGo primitives, started
  through SSH wrappers (`primitives/*` forward their `build`/`start`/`stop`
  over `remote.env:HOST_SSH`), each docker-exec'ing its driver into the sim
  container.

This mirrors `examples/webots-aibox/` with the board swapped: same manifest
shape, same wrapper flow, two deployment-level differences —

- **Zenoh ROS data over Ethernet.** The simulator host's Zenoh router listens
  at `192.168.137.1:7447`; Thor uses client mode to connect to it. A separate
  router-free peer-mode ROS probe also passed over the Ethernet link with both
  sessions bound to their RJ45 interfaces. The SSH wrappers and Atlas gRPC
  endpoints in `remote.env` still use the USB addresses `192.168.55.0/24`.
  Check `/clock` and `/odom` from Thor when verifying the ROS data path.
- **Scene on CUDA.** The board has a GPU, so DualMap runs the upstream
  `Eku127/DualMap` checkout with the torch side on the Thor GPU. The AIBOX
  deployment's NPU bundle, `SCENE_CG_FORCE_CPU`, and the li041 fork pins do
  not apply.

The Webots sim itself stays outside boot — it is a GUI/headless container
owned by `examples/webots/sim/start.sh` / `sim/stop.sh` (see the
`deploy-aibox-ubuntu` skill for the headless-GPU invocation on a Wayland
host).

The Astra RGB and depth devices, Scene camera observations, Nav2 costmap depth
layers, and the depth collision-monitor source are enabled in this deployment.

## One-time setup

1. Board → sim host SSH, BatchMode-capable: generate a keypair on the
   board (`ssh-keygen`), authorize its public key in the sim host's
   `~/.ssh/authorized_keys`, and add the `sim-laptop` alias (host
   `192.168.55.100`, user, identity key) to the board's `~/.ssh/config`.
   Verify with `ssh -o BatchMode=yes sim-laptop true`.
2. `remote.env` — copy `remote.env.example` to `remote.env`; the shipped
   values match the USB addresses used by the SSH wrappers and Atlas gRPC
   endpoints.
3. Board env — copy the three examples in this directory into the board's
   `~/robonix/run/` (drop the `.example` suffix): `webots-ubuntu.env`
   (Zenoh client connection), `zenoh-thor.json5` (the session config it points
   to), and `vlm.env` (VLM credentials; the real file never leaves the
   board). `boot.env` sources the first and third from the deploy
   directory.
4. Board prerequisites (one-time, see the board-setup notes): rustup +
   cargo build of the workspace (`robonix-cli` and `robonix-soma` must
   carry the 180 s `DRIVER_REGISTER_TIMEOUT`), ROS 2 Jazzy at
   `/opt/ros/jazzy`, docker, the Scene dependency venv, DualMap at
   `~/dualmap` (pinned `157235e`), and the CLIP ViT-B/32 weights at
   `~/weights/clip/ViT-B-32.pt`.
5. Mapping, nav2, and explore are upstream packages referenced by `url:`
   in the manifest; `rbnx build` / `rbnx boot` keeps them built in the
   board's `examples/webots-thor/rbnx-boot/cache/`. If the board cannot
   reach GitHub, pre-clone the three repos into that cache from a host
   that can.

## Bring up

```bash
# Ubuntu sim host — headless GPU mode (no desktop dependency):
  cd /home/lxh/robonix
  WEBOTS_HEADLESS_MODE=nvidia \
    bash examples/webots/sim/start-aibox-ubuntu.sh --world office.wbt
# wait for "[sim/start] live odom, RGB, and lidar data received"

# Thor board:
cd ~/robonix/examples/webots-thor
. ./boot.env
rbnx build -f robonix_manifest.yaml
rbnx boot -f robonix_manifest.yaml --no-update-check -v
```

Boot waits for each layer to register before the next: the four primitives
must be ACTIVE before mapping starts, followed by nav2, Scene, and explore.

Verify with `rbnx caps -v` (expect the four TIAGo primitives, mapping, nav2,
Scene, and explore) and a `rbnx ask "What can you see in front of the robot?"`.

## Tear down

```bash
rbnx shutdown        # on the board, in the deployment directory
```

Shutdown reaches each remote driver via Atlas, then the stop hooks sweep any
leftover remote wrapper or driver (wrapper first — a live wrapper would
respawn its driver), then the board-side processes. Stop the sim last on the
Ubuntu host with `bash examples/webots/sim/stop.sh`.
