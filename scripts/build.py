"""Build the Python zipapps from named inputs only. No device or keyring access."""
import argparse
import hashlib
import plistlib
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build"
BRIDGE = ("bridge.py", "rgbd.py", "phone_usb.py")
VIEWER = BRIDGE + ("__main__.py", "cloud3d.py", "connect_window.py", "geometry3d.py",
                   "example3d.py", "receiver3d.py", "phone_keys.py", "phone_network.py",
                   "network_window.py")
CONNECT_MAIN = b"""import bridge
try:
    bridge.main(quick=True)
except (KeyboardInterrupt, EOFError):
    pass
"""


def archive(name, files):
    path = OUT / name
    with ZipFile(path, "w") as z:
        for entry, data in sorted(files.items()):
            info = ZipInfo(entry)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    print(path.name)
    return path


def read(names):
    return {name: (ROOT / name).read_bytes() for name in names}


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() + "  " + path.name + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--with-ipa", action="store_true",
                        help="Also include build/PhoneROS-unsigned.ipa in the Ubuntu setup kit")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    viewer = archive("PhoneROS-3D.zip", read(VIEWER))
    connect = archive("PhoneROS-Connect.zip", {**read(BRIDGE), "__main__.py": CONNECT_MAIN})
    assets = [viewer, connect]
    if args.with_ipa:
        ipa = OUT / "PhoneROS-unsigned.ipa"
        digest = OUT / (ipa.name + ".sha256")
        if digest.read_text().split() != checksum(ipa).split():
            raise SystemExit("IPA digest mismatch")
        with ZipFile(ipa) as z:
            if any("_CodeSignature" in s or s.endswith(".mobileprovision") for s in z.namelist()):
                raise SystemExit("Do not publish a signed or provisioned IPA")
            info = plistlib.loads(z.read("Payload/PhoneROS.app/Info.plist"))
            if info["CFBundleIdentifier"] != "jp.lab.PhoneROS" or info["CFBundleShortVersionString"] != "1.2":
                raise SystemExit("Unexpected iOS app or version")
        files = read(BRIDGE + ("run.sh", "test_bridge.py", "README.md"))
        files.update({p.name: p.read_bytes() for p in [ipa, digest, viewer, connect,
                     ROOT / "docs/media/PhoneROS-simulator.png", ROOT / "docs/SETUP.md"]})
        files["__main__.py"] = (ROOT / "scripts/ubuntu-setup.py").read_bytes()
        assets.extend([ipa, digest, archive("PhoneROS-Setup.zip", files)])
    (OUT / "SHA256SUMS").write_text("".join(map(checksum, assets)))


if __name__ == "__main__":
    main()
