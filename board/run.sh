#!/bin/bash
# usage: board/run.sh <workspace_dir>   (first time: python3 -m venv .venv && .venv/bin/pip install -r board/requirements.txt)
cd "$(dirname "$0")/.." && BOARD_WORKSPACE="$(cd "$1" && pwd)" exec .venv/bin/python board/server.py
