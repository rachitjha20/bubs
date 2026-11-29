#!/usr/bin/env python3
"""V1 entry point (Bubs 1.0.0 shipped this file). Runs bubs.py with the same arguments."""
import os
import runpy
import sys

sys.argv[0] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bubs.py")
runpy.run_path(sys.argv[0], run_name="__main__")
