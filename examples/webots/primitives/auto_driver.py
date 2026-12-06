#!/usr/bin/env python3
"""Reactive exploration driver for the Webots Tiago.

Subscribes LaserScan + Odometry, publishes /cmd_vel:
- forward until the nearest obstacle is closer than FRONT_CLEAR, then
  rotate toward the freer side;
- MOVEMENT-BASED stuck detection: while commanded forward, if odom
  displacement over the last 4 s is below MIN_PROGRESS, force a turn.
  This handles walls the lidar cannot see (glass storefronts).

Usage (inside the sim container):
  python3 /robonix_pkgs/primitives/auto_driver.py [--scan auto] [--odom /odom]
Logs odom pose every 5 s to stdout.
"""
import argparse, time, math
import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist
from sensor_msgs.msg import LaserScan
from nav_msgs.msg import Odometry

FRONT_CLEAR = 0.55   # m — obstacle distance that triggers a turn
SPEED = 0.22         # m/s forward
TURN_SPEED = 0.9     # rad/s in-place rotation
MIN_PROGRESS = 0.10  # m — min displacement per PROGRESS_WINDOW while forward
PROGRESS_WINDOW = 4.0  # s


class Driver(Node):
    def __init__(self, scan_topic, odom_topic):
        super().__init__("auto_driver")
        self.scan = None
        self.pos = None
        self.yaw = None
        self.state = "forward"
        self.turn_until = 0.0
        self.close_since = None   # wall-clock when front first went < 0.25
        self.prog_t0 = time.time()
        self.prog_p0 = None
        self.stuck_count = 0
        self.cmd = self.create_publisher(Twist, "/cmd_vel", 10)
        if not scan_topic:
            time.sleep(3.0)
            for name, types in self.get_topic_names_and_types():
                if "sensor_msgs/msg/LaserScan" in types:
                    scan_topic = name
                    self.get_logger().info(f"auto-detected scan topic: {name}")
                    break
        if not scan_topic:
            self.get_logger().error("no LaserScan topic found")
            raise SystemExit(1)
        self.create_subscription(LaserScan, scan_topic, self.on_scan, 10)
        self.create_subscription(Odometry, odom_topic, self.on_odom, 10)
        self.create_timer(0.1, self.tick)
        self.create_timer(5.0, self.log_pose)
        self.get_logger().info(f"auto_driver ready (scan={scan_topic})")

    def on_scan(self, msg):
        import numpy as np
        r = np.array(msg.ranges, dtype=float)
        r = r[np.isfinite(r) & (r > 0.05)]
        r[r > 6.0] = 6.0
        if len(r) < 10:
            return
        n = len(r)
        mid = r[n // 3: 2 * n // 3]
        left = r[: n // 3]
        right = r[2 * n // 3:]
        self.scan = (float(mid.min()), float(left.min()), float(right.min()))

    def on_odom(self, msg):
        p = msg.pose.pose.position
        self.yaw = 2.0 * math.atan2(msg.pose.pose.orientation.z,
                                    msg.pose.pose.orientation.w)
        self.pos = (p.x, p.y)

    def log_pose(self):
        if self.pos:
            self.get_logger().info(
                f"pose x={self.pos[0]:.2f} y={self.pos[1]:.2f} "
                f"yaw={math.degrees(self.yaw):.0f}deg state={self.state} "
                f"stuck={self.stuck_count} front={self.scan[0] if self.scan else -1:.2f}")

    def tick(self):
        now = time.time()
        if self.scan is None or self.pos is None:
            return
        # physics-ejection guard: wedging into geometry can fling the body
        # far outside the building; stop and flag instead of mapping void
        if abs(self.pos[0]) > 25 or abs(self.pos[1]) > 15:
            self.cmd.publish(Twist())   # zero velocity
            if self.state != "lost":
                self.state = "lost"
                self.get_logger().info(
                    f"LOST: odom at ({self.pos[0]:.1f},{self.pos[1]:.1f}) — "
                    "outside building bounds; robot stopped, sim reset needed")
            return
        front, left, right = self.scan

        # movement-based stuck detection while commanded forward
        if self.state == "forward":
            if self.prog_p0 is None:
                self.prog_p0 = self.pos
                self.prog_t0 = now
            elif now - self.prog_t0 > PROGRESS_WINDOW:
                d = math.dist(self.pos, self.prog_p0)
                if d < MIN_PROGRESS:
                    self.stuck_count += 1
                else:
                    self.stuck_count = 0   # progress resets the consecutive count
                    if self.stuck_count >= 2:
                        # two movement failures in a row: rotation alone
                        # cannot escape (concave pocket) — force reverse
                        self.state = "reverse"
                        self.turn_until = now + 1.8
                        self.close_since = None
                    else:
                        self.state = "turn"
                        self.turn_until = now + 2.5
                self.prog_p0 = self.pos
                self.prog_t0 = now

        msg = Twist()
        # reverse escape: nose pressed against an obstacle for too long —
        # wheels spin, encoder odom "moves", but the body is pinned. Back out.
        if front < 0.25:
            if self.close_since is None:
                self.close_since = now
            elif now - self.close_since > 3.0:
                self.state = "reverse"
                self.turn_until = now + 1.6
                self.close_since = None
                self.prog_p0 = None
        else:
            self.close_since = None

        if self.state == "reverse":
            msg.linear.x = -0.15
            if now > self.turn_until:
                self.state = "turn"
                self.turn_until = now + 2.0
        elif self.state == "turn":
            msg.angular.z = TURN_SPEED
            if now > self.turn_until:
                self.state = "forward"
                self.prog_p0 = None   # re-arm progress window
        elif front < FRONT_CLEAR:
            msg.angular.z = TURN_SPEED if right >= left else -TURN_SPEED
            self.state = "turn"
            self.turn_until = now + (1.5 if self.stuck_count == 0 else 2.5)
            self.prog_p0 = None
        else:
            msg.linear.x = SPEED
            if left < 0.25 or right < 0.25:
                msg.angular.z = 0.15 if right < 0.25 else -0.15
        self.cmd.publish(msg)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scan", default="auto")
    ap.add_argument("--odom", default="/odom")
    args = ap.parse_args()
    if args.scan == "auto":
        args.scan = ""
    rclpy.init()
    node = Driver(args.scan, args.odom)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
