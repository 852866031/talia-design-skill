---
name: studio-board
description: Run a local "Studio Board" web page where a designer (e.g. an architecture student) and an AI collaborate on a project through cards instead of chat - the AI posts self-contained cards (regulation lookups, scaled reference drawings, checks, area tables, multiple-choice questions), the designer answers by picking options, commenting directly on drawings and editing project facts. The AI may also change the board's own layout and page elements on request. Use when someone wants a shared visual workspace for a design project, wants to "开一个看板/平面设计图", or asks to change how the board page looks.
license: MIT
metadata:
  argument-hint: <workspace dir, or what to change on the board>
---

# Studio Board

A small LAN web server (FastAPI + one vanilla-JS page, no build step). The designer's actions land as JSON files in `<workspace>/inbox/`; a dispatcher runs Claude Code non-interactively in the workspace, and the AI answers by writing card folders into `<workspace>/cards/`. The page updates live (SSE).

Paths below are relative to this skill's directory (`SKILL_DIR`).

## Start a board

```bash
python3 -m venv .venv && .venv/bin/pip install -r board/requirements.txt   # once, in SKILL_DIR
.venv/bin/python board/init_board.py ~/boards/myproject --dxf plan.dxf --brief brief.pdf   # both optional
board/run.sh ~/boards/myproject
```

- Prints a LAN URL with a token (`state/token.txt`). Send the designer that URL; `&who=helper` is the helper's view. Keep the token private.
- Env: `PORT` (8765), `HOST`, `DISPATCHER=off` (no auto AI; process the inbox by hand), `CLAUDE_BIN`, `BOARD_DESIGNER` / `BOARD_HELPER` (display names).
- Fill in `<workspace>/project/README.md` (who, what project, brief, how to read the drawings) and, for multi-view drawings, `<workspace>/project/floors.json`: `{"1": {"label": "一层", "window": [x0, x1, y0, y1]}}`. Without it the whole DXF is one view.
- Plan views go in the left pane's first row ("大纲"). Every current card with a `drawing.extent` appears in the second row ("平面设计").

## Answer the designer (content)

The rules the AI follows live in `<workspace>/CLAUDE.md` (copied from `board/workspace_CLAUDE.md`). File formats are in `docs/FORMAT.md`. In short:

- Read `project/facts.json` first; the designer's facts (`source: designer`) win over your inferences.
- Every output is a card: `cards/cNNNN/manifest.json` (written last) + `body.html` + `assets/`. Each card is self-contained, splits items into verified / assumed / omitted, and ends with 1-3 multiple-choice questions (`form`), because the designer picks rather than writes prompts.
- Drawings: plan only (geometry, dimensions, room names, letter marks). Explanations go in the card and link to marks. Clickable elements carry `gid="el:<name>"`, marks `gid="mark:<A>"`. See `examples/reference_drawing.py`.
- Do not output CAD files or design decisions; never re-raise items in the `dismissed` fact group.
- Manual mode (`DISPATCHER=off`): when told "处理 inbox", process `status: queued` jobs in `state/queue.json` and mark them `done`.

## Change the board itself (layout and elements)

The AI is allowed to edit the page. The whole UI is `board/static/index.html`; a browser refresh shows the change, no restart needed.

1. Read the part you are changing (`renderPlan`, `renderFeed`, `cardHTML`, `formHTML`, the CSS block at the top). Keep the existing style: `$()`, `h()` for escaping, `render*()` functions, Chinese UI text.
2. Make the smallest edit that does it. Column widths are `#app { grid-template-columns: ... }`.
3. Check: extract the `<script>` and run `node --check`; take a headless screenshot:
   `"$CHROME" --headless=new --window-size=1600,900 --virtual-time-budget=6000 --screenshot=out.png "http://<host>:<port>/?token=<token>&nosse=1"` (`nosse=1` stops the live connection so the screenshot finishes; `floor=<view key or card id>` opens a view).
4. Tell the designer what changed (a short `reply` card when working through the inbox).

- The dispatcher backs up `index.html` to `<workspace>/state/ui_backups/<job>.html` before every AI job; restore from there if a change breaks the page.
- The dispatched AI may edit only `board/static/**`. Changes to `board/server.py` or `board/plan.py` need a server restart: do those in an interactive session, then restart `board/run.sh`.

## Request

$ARGUMENTS

If a workspace path is given, start (or init) that board. If it is a description of a page change, make it as above. If empty, infer from the conversation.
