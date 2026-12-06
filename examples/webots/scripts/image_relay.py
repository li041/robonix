#!/usr/bin/env python3
"""Throttled image relay for the cross-machine zenoh link.

The Webots camera pushes ~27 MB/s of raw frames; the campus link to the
GPU server sustains ~3 MB/s. The SLAM keyframe gate only accepts ~2
frames/s anyway, so this relay subscribes the local raw topic and
republishes at RELAY_HZ to a separate topic that crosses the WAN.

Run on the LOCAL machine (next to the sim).
"""
import time
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy
from sensor_msgs.msg import Image
import numpy as np

RELAY_HZ = 2.0
SRC = "/head_front_camera/rgb/image_raw"
DST = "/relay/image"


class Relay(Node):
    def __init__(self):
        super().__init__("image_relay")
        qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT,
                         history=HistoryPolicy.KEEP_LAST)
        self.sub = self.create_subscription(Image, SRC, self.on_img, qos)
        self.pub = self.create_publisher(Image, DST, qos)
        self._last = 0.0
        self._sent = 0

    def on_img(self, msg):
        now = time.monotonic()
        if now - self._last < 1.0 / RELAY_HZ:
            return
        self._last = now
        # downscale 2x to halve the bytes: 640x480 -> 320x240, enough for
        # the 256-res VGGT input and the keyframe gate
        arr = np.frombuffer(msg.data, dtype=np.uint8).reshape(
            msg.height, msg.width, 4)[:, :, :3]
        small = arr[::2, ::2]
        out = Image()
        out.header = msg.header
        out.height, out.width = small.shape[:2]
        out.encoding = "rgb8"
        out.is_bigendian = 0
        out.step = small.shape[1] * 3
        out.data = small.tobytes()
        self.pub.publish(out)
        self._sent += 1


def main():
    rclpy.init()
    n = Relay()
    import time as _t
    n._last = _t.monotonic()
    rclpy.spin(n)


if __name__ == "__main__":
    main()
