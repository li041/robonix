#!/usr/bin/env python3
"""点云质检渲染：RGB 俯视 + 高度着色俯视 + 高度着色侧视。
用法: python3 render_h.py <point_cloud.ply|.pcd> [输出前缀]
输出: <前缀>_{rgb,height,side}.png
"""
import sys
import numpy as np
import open3d as o3d
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import Normalize

ply = sys.argv[1]
prefix = sys.argv[2] if len(sys.argv) > 2 else ply.rsplit(".", 1)[0]

pcd = o3d.io.read_point_cloud(ply)
pts = np.asarray(pcd.points)
cols = np.asarray(pcd.colors) if len(pcd.colors) else None
if cols is not None and cols.size and cols.max() > 1:
    cols = cols / 255.0

# 高度用竖直方向：相机系(首帧锚定)里是 -Y，世界系里是 Z——取跨度最大的方向当"竖直"
span = pts.max(0) - pts.min(0)
up_ax = int(np.argmin(span))          # 跨度最小的轴 = 竖直
h_ax = [a for a in range(3) if a != up_ax]
h = pts[:, up_ax]

fig, axes = plt.subplots(1, 3, figsize=(19, 7))
titles = ["RGB 俯视", f"高度着色 俯视 (竖直=轴{up_ax})", "高度着色 侧视"]

axes[0].scatter(pts[:, h_ax[0]], pts[:, h_ax[1]], c=cols, s=0.4, linewidths=0)
axes[1].scatter(pts[:, h_ax[0]], pts[:, h_ax[1]], c=h, cmap="turbo",
                s=0.4, linewidths=0, norm=Normalize(h.min(), h.max()))
axes[2].scatter(pts[:, h_ax[1]], h, c=cols, s=0.4, linewidths=0)

for ax, t in zip(axes, titles):
    ax.set_title(t); ax.set_aspect("equal"); ax.grid(alpha=0.3)
axes[1].set_xlabel(f"轴{h_ax[0]}"); axes[1].set_ylabel(f"轴{h_ax[1]}")
plt.suptitle(f"{ply.split('/')[-1]} — {len(pts)} 点")
plt.tight_layout()
out = f"{prefix}_h.png"
plt.savefig(out, dpi=120)
print("saved", out)
