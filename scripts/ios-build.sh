#!/usr/bin/env bash
# Xcode and its iOS SDK are required. No developer account is used by this script.
set -euo pipefail
cd "$(dirname "$0")/.."
dest="$PWD/build"
mkdir -p "$dest"
common=(-project PhoneROS.xcodeproj -scheme PhoneROS -derivedDataPath "$dest/DerivedData")
products="$dest/DerivedData/Build/Products"

build_device() {
    xcodebuild -version
    xcrun --sdk iphoneos --show-sdk-version
    plutil -lint App/Info.plist
    xcodebuild "${common[@]}" -configuration Release -sdk iphoneos \
        -destination 'generic/platform=iOS' CODE_SIGNING_ALLOWED=NO \
        CODE_SIGNING_REQUIRED=NO ONLY_ACTIVE_ARCH=NO build
    app="$products/Release-iphoneos/PhoneROS.app"
    test -x "$app/PhoneROS"
    xcrun lipo "$app/PhoneROS" -verify_arch arm64
    if strings "$app/PhoneROS" | grep -F 'phone-ros-check' >/dev/null; then
        echo "Simulator check found in device binary" >&2
        exit 1
    fi
    test "$(plutil -extract DTPlatformName raw "$app/Info.plist")" = iphoneos
    test ! -e "$app/embedded.mobileprovision"

    # Package only the device app. Use a fresh directory to exclude stale files.
    stage=$(mktemp -d "$dest/package.XXXXXXXX")
    mkdir "$stage/Payload"
    ditto "$app" "$stage/Payload/PhoneROS.app"
    (cd "$stage" && /usr/bin/zip -qry PhoneROS-unsigned.ipa Payload)
    unzip -tq "$stage/PhoneROS-unsigned.ipa"
    mv "$stage/PhoneROS-unsigned.ipa" "$dest/"
    (cd "$dest" && shasum -a 256 PhoneROS-unsigned.ipa > PhoneROS-unsigned.ipa.sha256)
    echo "Unsigned device build ready. Installation requires Apple signing."
}

smoke_test() {
    udid=$(xcrun simctl list devices available --json | python3 -c '
import json, sys
devices = json.load(sys.stdin)["devices"]
for runtime in sorted(devices, reverse=True):
    if ".iOS-" not in runtime:
        continue
    for d in devices[runtime]:
        if d["name"].startswith("iPhone") and d["isAvailable"]:
            print(d["udid"])
            sys.exit(0)
sys.exit("No available iPhone simulator for the selected Xcode.")
')
    condition=DEBUG
    if [[ -n "${RUNNER_TEMP:-}" && "${GITHUB_ACTIONS:-}" == true ]]; then
        condition=PHONE_ROS_TEST
    fi
    xcodebuild "${common[@]}" -configuration Debug -sdk iphonesimulator "SWIFT_ACTIVE_COMPILATION_CONDITIONS=$condition" \
        -destination "platform=iOS Simulator,id=$udid" build
    app="$products/Debug-iphonesimulator/PhoneROS.app"
    bundle=$(plutil -extract CFBundleIdentifier raw "$app/Info.plist")
    xcrun simctl bootstatus "$udid" -b
    xcrun simctl install "$udid" "$app"
    result=$(xcrun simctl launch --terminate-running-process "$udid" "$bundle")
    echo "$result"
    pid=${result##* }
    [[ $pid =~ ^[0-9]+$ ]]
    sleep 5
    # A successful launch request alone doesn't rule out a startup crash.
    kill -0 "$pid"
    xcrun simctl io "$udid" screenshot "$dest/PhoneROS-simulator.png"
    test -s "$dest/PhoneROS-simulator.png"
    kill -0 "$pid"
    if [[ "$condition" == PHONE_ROS_TEST ]]; then
        python3 -B scripts/simulator-test.py "$udid" "$bundle"
    fi
}

case "${1:-}" in
    device) build_device 2>&1 | tee "$dest/iphoneos.log" ;;
    simulator) smoke_test 2>&1 | tee "$dest/simulator.log" ;;
    *) echo "Usage: bash scripts/ios-build.sh device|simulator" >&2; exit 2 ;;
esac
