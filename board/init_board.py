"""Create a new board workspace.
Usage: python init_board.py <workspace_dir> [--dxf plan.dxf] [--brief brief.pdf]"""
import argparse, json, shutil, sys
from pathlib import Path

APP = Path(__file__).resolve().parent
ap = argparse.ArgumentParser()
ap.add_argument("workspace"); ap.add_argument("--dxf"); ap.add_argument("--brief")
a = ap.parse_args()
WS = Path(a.workspace).resolve()
if (WS / "project/facts.json").exists():
    sys.exit(f"{WS} already has a board; not touching it")
for d in ["project/plans", "inbox", "cards", "uploads", "state", "scripts"]:
    (WS / d).mkdir(parents=True, exist_ok=True)
(WS / "project/facts.json").write_text("[]")
(WS / "state/queue.json").write_text('{"jobs": []}')
shutil.copy(APP / "workspace_CLAUDE.md", WS / "CLAUDE.md")
(WS / "project/README.md").write_text("# 项目简介\n\n- 设计者：\n- 项目：\n- brief：project/brief.pdf\n- 图纸约定（单位、图层含义、视图）：\n")
if a.brief:
    shutil.copy(a.brief, WS / "project/brief.pdf")
if a.dxf:
    v = WS / "project/plans/v001"; v.mkdir()
    shutil.copy(a.dxf, v / "plan.dxf")
    sys.path.insert(0, str(APP)); import plan
    plan.build(v)
print(f"board workspace ready: {WS}\nstart it: BOARD_WORKSPACE={WS} python {APP / 'server.py'}")
