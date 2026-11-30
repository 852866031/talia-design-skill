# Studio Board skill

A design-collaboration board an AI agent can run and change. A designer and an AI work through **cards** instead of chat: the AI posts self-contained cards (regulation lookups, scaled reference drawings with clickable elements, checks, area tables) that end in multiple-choice questions; the designer picks answers, comments directly on drawings, and edits project facts. The agent can also edit the board's own layout and elements on request.

- `SKILL.md`: skill entry point (install by copying this folder into `~/.claude/skills/studio-board/`)
- `board/`: server (FastAPI), DXF renderer, single-file web page, workspace rules template, `init_board.py`
- `docs/FORMAT.md`: inbox event, card manifest and facts formats
- `examples/reference_drawing.py`: how to draw a card drawing with clickable elements and marks

Quick start:

```bash
python3 -m venv .venv && .venv/bin/pip install -r board/requirements.txt
.venv/bin/python board/init_board.py ~/boards/demo --dxf plan.dxf
board/run.sh ~/boards/demo
```

The UI is in Chinese. Export to PNG/PDF uses Google Chrome at its default macOS path.
