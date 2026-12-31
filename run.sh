#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
case "${1:-}" in
  usb)
    shift
    command -v iproxy >/dev/null || { echo 'Install libusbmuxd-tools'; exit 1; }
    ports=(49200 49200)
    if iproxy --help 2>&1 | grep -q 'LOCAL.*:.*DEVICE'; then
      ports=(49200:49200)
    fi
    # iproxy prints the device identifier for each connection attempt.
    iproxy "${ports[@]}" > /dev/null 2>&1 &
    proxy=$!
    trap 'kill "$proxy" 2>/dev/null || true' EXIT
    sleep 0.5
    kill -0 "$proxy" 2>/dev/null || { echo 'USB転送を開始できません。別の run.sh を停止し、USB接続とポート49200を確認してください。'; exit 1; }
    python3 bridge.py --host 127.0.0.1 "$@"
    ;;
  wifi)
    host="${2:?Specify iPhone Wi-Fi IPv4}"
    shift 2
    python3 bridge.py --host "$host" "$@"
    ;;
  *) echo 'bash run.sh usb [--check] | bash run.sh wifi IP [--check]'; exit 1;;
esac
