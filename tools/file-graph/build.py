#!/usr/bin/env python3
"""Regenerate docs/file-graph.html from this repository's source.

    python3 tools/file-graph/build.py

Runs tools/file-graph/config.py, which describes how this repository's files
connect. Standard library only; no install step.
"""
import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
CONFIG = os.path.join(HERE, "config.py")

if not os.path.exists(CONFIG):
    sys.exit("tools/file-graph/config.py가 없습니다. config.example.py를 복사해 이 저장소에 맞게 고친 뒤 다시 실행하세요.")

sys.dont_write_bytecode = True  # keep tools/file-graph free of __pycache__
os.environ["FILE_GRAPH_ROOT"] = ROOT
sys.path.insert(0, HERE)
os.chdir(ROOT)
runpy.run_path(CONFIG, run_name="__main__")
