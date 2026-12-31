"""CI simulator only. No real device, no keys in argv, logs or artifacts."""
import os
from pathlib import Path
import queue
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import bridge

udid, bundle = sys.argv[1:]
if os.environ.get("GITHUB_ACTIONS") != "true":
    sys.exit("Only run on a disposable Actions simulator.")


def sim(*args, check=None):
    env = os.environ.copy()
    if check:
        env["SIMCTL_CHILD_PHONE_ROS_CHECK"] = check
    return subprocess.check_output(["xcrun", "simctl", *args], env=env, text=True, timeout=45).strip()


def launch(check):
    result = sim("launch", "--terminate-running-process", udid, bundle, check=check)
    return int(result.rsplit(" ", 1)[1])


def connection(check):
    folder = Path(sim("get_app_container", udid, bundle, "data"))
    path = folder / "Library/Caches/phone-ros-check"
    path.unlink(missing_ok=True)
    pid = launch(check)
    try:
        for _ in range(100):
            os.kill(pid, 0)
            if path.is_file():
                break
            time.sleep(0.1)
        key = path.read_text(encoding="ascii")
    finally:
        path.unlink(missing_ok=True)
    assert len(key) == 20
    # Wait for listener readiness and exercise the same authentication as Ubuntu.
    feedback = queue.Queue()
    feedback.put("ci-check")
    received = {}
    end = time.monotonic() + 12

    def done():
        return ("device" in received and "event" in received) or time.monotonic() > end

    def sink(kind, stamp, values):
        received[kind] = values

    while True:
        try:
            bridge.stream("127.0.0.1", 49200, key, sink, done, feedback)
            break
        except ConnectionRefusedError:
            if time.monotonic() > end:
                raise
            time.sleep(0.2)
    assert received.get("event") == ["tap"] and len(received["device"]) == 4
    jpeg, depth = received["rgbd"]
    assert jpeg[:2] == depth[:2] == [160,120]
    assert bridge.decode(jpeg[-1]).startswith(b"\xff\xd8")
    assert len(bridge.decode(depth[-1])) == 160*120*4
    print("Simulator authenticated. RGB-D pair, device and feedback OK.", flush=True)
    return key


try:
    for view in ["settings", "network", "graph", "depth", "rgbd", "points"]:
        pid = launch(view)
        time.sleep(2.5)
        os.kill(pid, 0)
        sim("io", udid, "screenshot", str(ROOT / "build" / f"PhoneROS-{view}.png"))
    sim("ui",udid,"appearance","dark")
    pid = launch("rgbd")
    time.sleep(2.5)
    os.kill(pid,0)
    sim("io",udid,"screenshot",str(ROOT / "build/PhoneROS-rgbd-dark.png"))
    sim("ui",udid,"appearance","light")
    marker = Path(sim("get_app_container", udid, bundle, "data")) / "Library/Caches/orbit-check"
    marker.unlink(missing_ok=True)
    pid = launch("spin")
    for _ in range(100):
        os.kill(pid, 0)
        if marker.is_file():
            break
        time.sleep(0.1)
    assert marker.read_text() == "ok", "Inertial motion did not settle"
    time.sleep(0.3)
    sim("io", udid, "screenshot", str(ROOT / "build/PhoneROS-spin.png"))
    print("Point cloud transform, damping, display-link animation and stop OK.", flush=True)
    initial = connection("link")
    assert initial == connection("link"), "Pairing did not survive app restart"
    assert initial != connection("renew"), "Explicit rotation did not change the pairing"
    print("Keychain persistence across relaunch and explicit rotation OK.")
finally:
    subprocess.run(["xcrun", "simctl", "terminate", udid, bundle], check=False)
