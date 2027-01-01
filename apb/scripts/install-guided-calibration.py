#!/usr/bin/env python3
"""Install only the verified calibration application. --check-only is offline."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = Path(__file__).resolve().parent
VERSION = "0.4.1"
UNIT = "wingman-calibration.service"
INSTALLER = "install-guided-calibration.py"
PAYLOAD = (
    "alignment.css", "alignment.html", "alignment.js", "alignment_model.js",
    "calibration_app.html", "calibration_app.py", "calibration_examples.py",
    "calibration_home.html", "calibration_home.js", "calibration_imu.py",
    "calibration_motion.py", "calibration_photos.py", "calibration_recordings.py",
    "calibration_workspace.py", "camera_imu_calibration.py", "fusion_control.py",
    "orqa_setup.py", "sensor_calibration.py", "wingman_vio.py", "wingman_vio_native.py",
    UNIT,
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_bundle():
    manifest = json.loads((HERE / "manifest.json").read_text())
    expected = set(PAYLOAD) | {INSTALLER}
    if (manifest.get("schema") != 2 or manifest.get("version") != VERSION
            or set(manifest["files"]) != expected):
        raise ValueError("Unexpected calibration bundle contents or version")
    for name in expected:
        path = HERE / name
        if path.is_symlink() or not path.is_file() or digest(path) != manifest["files"][name]:
            raise ValueError("Package hash mismatch: " + name)
    return manifest


def service(*args, check=True):
    return subprocess.run(["systemctl", *args], check=check).returncode == 0


def require_camera(verify_disarmed, reader_class):
    deadline = time.monotonic() + 45
    while True:
        verify_disarmed()
        reader = None
        try:
            reader = reader_class("http://127.0.0.1:8082/")
            ok, _ = reader.read()
            if ok and reader.timestamp_us and 0 <= time.monotonic_ns() // 1000 - reader.timestamp_us < 250000:
                return
        except (OSError, ValueError):
            pass
        finally:
            if reader is not None:
                reader.release()
        if time.monotonic() >= deadline:
            raise ValueError("No fresh timestamped camera feed. Check the independent camera service.")
        time.sleep(1)


def wait_until_idle():
    deadline = time.monotonic() + 15
    while True:
        try:
            with urllib.request.urlopen("http://127.0.0.1:8091/api/status", timeout=2) as response:
                if json.load(response).get("state") == "idle":
                    return
        except (OSError, ValueError):
            pass
        if time.monotonic() >= deadline:
            raise ValueError("Calibration application failed to start")
        time.sleep(1)


def replace_file(dest, data):
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
        pending = Path(f.name)
        try:
            f.write(data)
            f.close()
            pending.chmod(0o644)
            os.replace(pending, dest)
        finally:
            pending.unlink(missing_ok=True)


def install(manifest, verify_disarmed, reader_class, root=Path("/")):
    verify_disarmed()
    target = root / "data/wingman"
    app = target / "calibration-app"
    unit = root / "etc/systemd/system" / UNIT
    router = root / "etc/mavlink-router/main.conf"
    config = router.read_text()
    endpoint = "[UdpEndpoint calibration]"
    if endpoint not in config:
        updated = config + "\n" + endpoint + "\nMode = Normal\nAddress = 127.0.0.1\nPort = 14568\n"
    else:
        block = config.split(endpoint, 1)[1].split("[", 1)[0]
        if "14568" not in block or "127.0.0.1" not in block:
            raise ValueError("Existing calibration endpoint has a different configuration")
        updated = config

    destinations = {name: unit if name == UNIT else app / name for name in PAYLOAD}
    if app.is_symlink() or any(path.is_symlink() for path in destinations.values()):
        raise ValueError("Refusing a symlinked calibration destination")
    backup = target / "rollback" / ("guided-calibration-" + secrets.token_hex(5))
    backup.mkdir(parents=True)
    originals = {}
    for name, dest in destinations.items():
        if dest.exists():
            originals[name] = shutil.copy2(dest, backup / name)
    shutil.copy2(router, backup / "router.conf")
    (backup / "manifest.json").write_text(json.dumps(manifest, indent=2))
    was_active = service("is-active", "--quiet", UNIT, check=False)
    was_enabled = service("is-enabled", "--quiet", UNIT, check=False)
    if was_active:
        service("stop", UNIT)
    try:
        app.mkdir(exist_ok=True)
        for name, dest in destinations.items():
            replace_file(dest, (HERE / name).read_bytes())
            if digest(dest) != manifest["files"][name]:
                raise ValueError("Installed hash mismatch: " + name)
        service("daemon-reload")
        if updated != config:
            router.write_text(updated)
            service("restart", "mavlink-router")
        require_camera(verify_disarmed, reader_class)
        service("enable", "--now", UNIT)
        wait_until_idle()
        receipt = {**manifest, "installed": True, "backup": str(backup),
                   "timestamped_camera_verified": True, "flight_qualified": False}
        replace_file(target / "guided-calibration-install.json", json.dumps(receipt, indent=2).encode())
    except BaseException:
        service("stop", UNIT, check=False)
        if not was_enabled:
            service("disable", UNIT, check=False)
        for name, dest in destinations.items():
            if name in originals:
                shutil.copy2(originals[name], dest)
            else:
                dest.unlink(missing_ok=True)
        if updated != config:
            shutil.copy2(backup / "router.conf", router)
        service("daemon-reload")
        if updated != config:
            service("restart", "mavlink-router")
        if was_active:
            service("start", UNIT)
        raise
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    manifest = verify_bundle()
    if args.check_only:
        print("Package checks passed")
        return
    if os.geteuid() != 0:
        raise ValueError("Installation requires the APB administrator")
    sys.path.insert(0, str(HERE))
    from calibration_app import verify_disarmed
    from wingman_vio import MjpegHttpReader
    print(json.dumps(install(manifest, verify_disarmed, MjpegHttpReader)))


if __name__ == "__main__":
    main()
