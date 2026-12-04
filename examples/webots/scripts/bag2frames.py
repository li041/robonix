#!/usr/bin/env python3
"""Dump sensor_msgs/Image from a rosbag2 directory into timestamp-named frames.

Usage: bag2frames.py <bag_dir> <out_dir> [topic_substr]
Filenames are <header.stamp>.png so sort_images_by_number keeps them in
capture order and the numeric stem doubles as the TUM-style timestamp.
"""
import sys, os
import numpy as np
import cv2
from rosbags.rosbag2 import Reader
from rosbags.typesys import Stores, get_typestore

bag, out = sys.argv[1], sys.argv[2]
sub = sys.argv[3] if len(sys.argv) > 3 else ""
os.makedirs(out, exist_ok=True)
ts = get_typestore(Stores.ROS2_HUMBLE)
n, skipped = 0, 0
with Reader(bag) as r:
    for conn, ts, raw in r.messages():
        if sub and sub not in conn.topic:
            continue
        m = ts.deserialize_ros2(raw, conn.msgtype)
        h, w = m.height, m.width
        enc = m.encoding.lower()
        arr = np.frombuffer(m.data, dtype=np.uint8)
        if arr.size != h * w * 3:
            skipped += 1
            continue
        arr = arr.reshape(h, w, 3)
        if enc in ("bgr8", "bgra8"):
            arr = arr[:, :, ::-1]
        t = m.header.stamp.sec + m.header.stamp.nanosec * 1e-9
        cv2.imwrite(os.path.join(out, f"{t:.6f}.png"), arr)
        n += 1
print(f"saved {n} frames to {out} (skipped {skipped} non-3ch)")
