#!/usr/bin/env bash
# Use a disposable X display for GUI checks, e.g. xvfb-run -a bash scripts/test.sh
set -eu
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1
python3 scripts/build.py
python3 test_bridge.py
python3 build/PhoneROS-3D.zip --help >/dev/null
python3 build/PhoneROS-Connect.zip --help >/dev/null
for suite in tests/test3d.py tests/desktop.py tests/zip3d.py tests/network.py; do
  python3 "$suite"
done
