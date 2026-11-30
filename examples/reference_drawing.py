"""Minimal reference drawing for a board card: plan only (geometry, dimensions, room names, letter marks).
Usage: python reference_drawing.py out.svg
- axes fill the figure, so the card's manifest drawing.extent = [X0, X1, Y0, Y1] (metres) maps the image edges
- clickable elements: gid "el:<name>"; letter marks: gid "mark:<letter>" (reasons/items point at them)
- no explanation text on the drawing: reasons and the verified/assumed/omitted items go in the card"""
import sys, logging
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
plt.rcParams["font.family"] = ["Hiragino Sans GB", "PingFang SC", "Noto Sans CJK SC", "sans-serif"]
X0, X1, Y0, Y1 = -1.0, 9.0, -1.2, 5.0
fig = plt.figure(figsize=((X1 - X0) * 0.9, (Y1 - Y0) * 0.9))
a = fig.add_axes([0, 0, 1, 1])

def room(x, y, w, h, name):
    a.add_patch(Rectangle((x, y), w, h, fc="#fff", ec="#111", lw=2.2, gid=f"el:{name}"))
    a.text(x + w / 2, y + h - 0.2, name, ha="center", va="top", fontsize=11, fontweight="bold")

def mark(x, y, n):
    a.text(x, y, n, ha="center", va="center", fontsize=13, fontweight="bold", color="white", gid=f"mark:{n}",
           bbox=dict(boxstyle="circle,pad=0.22", fc="#1e7d45", ec="none"))

def dim(x0, x1, y, t):
    a.annotate("", xy=(x0, y), xytext=(x1, y), arrowprops=dict(arrowstyle="<->", color="#555", lw=1))
    a.text((x0 + x1) / 2, y - 0.1, t, ha="center", va="top", fontsize=10, color="#333")

room(0, 0, 5, 4, "会议室")
room(5, 0, 3, 4, "储藏")
a.add_patch(Rectangle((0.5, 1.2), 4, 1.2, fc="#cfe3f7", ec="#345", lw=1, gid="el:会议桌"))
mark(2.5, 3.2, "A")
dim(0, 5, -0.4, "5.00")
dim(5, 8, -0.4, "3.00")
a.set_xlim(X0, X1); a.set_ylim(Y0, Y1); a.set_aspect("equal"); a.axis("off")
plt.savefig(sys.argv[1], facecolor="white")
