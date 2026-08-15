#!/usr/bin/env bash
set -euo pipefail

# System package that provides Tkinter, matplotlib's TkAgg GUI backend used
# to render the live plot window. Idempotent: apt-get is a no-op when present.
sudo apt-get update -qq
sudo apt-get install -y --no-install-recommends python3-tk

# Python dependencies: matplotlib (plot), numpy, pyserial (serial I/O).
pip install --user -r requirements.txt
