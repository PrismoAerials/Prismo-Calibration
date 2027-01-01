"""Exercise the actual staged installer without touching devices or host services."""
import importlib.util
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tarfile
import time

import pytest

ROOT = Path(__file__).resolve().parents[3]
builder = runpy.run_path(str(ROOT / "tools/build_calibration_bundle.py"))


@pytest.fixture
def staged(tmp_path):
    archive = builder["build"](tmp_path / "output")
    output = tmp_path / "staged"
    output.mkdir()
    with tarfile.open(archive) as tar:
        for member in tar:
            assert member.isfile() and Path(member.name).name == member.name
            assert Path(member.name).suffix in {".py", ".html", ".js", ".css", ".json", ".service"}
            (output / member.name).write_bytes(tar.extractfile(member).read())
    path = output / "install-guided-calibration.py"
    spec = importlib.util.spec_from_file_location("staged_calibration", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_reproducible_archive_and_offline_check(staged, tmp_path):
    output = tmp_path / "output"
    saved = ROOT / "artifacts" / staged.VERSION
    for name in ("manifest.json", "SHA256SUMS", builder["ARCHIVE"]):
        assert (output / name).read_bytes() == (saved / name).read_bytes()
    subprocess.run([sys.executable, "-I", "-S", staged.__file__, "--check-only"], check=True)
    manifest = staged.verify_bundle()
    assert not manifest["flight_qualified"]
    assert "wingman-detector" not in (staged.HERE / staged.UNIT).read_text()
    assert all("detector" not in name for name in manifest["files"])
    (staged.HERE / "calibration_home.js").write_text("changed")
    with pytest.raises(ValueError, match="hash mismatch"):
        staged.verify_bundle()


@pytest.mark.parametrize("name", ["detector/wingman-detector", "../extra.py", "other.py"])
def test_manifest_cannot_add_destinations(staged, name):
    manifest = staged.verify_bundle()
    manifest["files"][name] = "0" * 64
    (staged.HERE / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="Unexpected"):
        staged.verify_bundle()


class Camera:
    def __init__(self, url):
        assert url == "http://127.0.0.1:8082/"

    def read(self):
        self.timestamp_us = time.monotonic_ns() // 1000
        return True, object()

    def release(self):
        pass


@pytest.mark.parametrize("existing", [True, False])
@pytest.mark.parametrize("upgrade", [True, False])
@pytest.mark.parametrize("failure", [None, "no_feed", "startup"])
def test_install_and_restore(staged, tmp_path, monkeypatch, existing, upgrade, failure):
    root = tmp_path / "device"
    target = root / "data/wingman"
    app = target / "calibration-app"
    unit = root / "etc/systemd/system" / staged.UNIT
    router = root / "etc/mavlink-router/main.conf"
    detector = target / "detector/wingman-detector"
    saved = target / "calibration/session-1/result.json"
    receipt = target / "guided-calibration-install.json"
    for path in (unit, router, saved):
        path.parent.mkdir(parents=True, exist_ok=True)
    saved.write_text("saved session")
    router.write_text("original\n")
    if existing:
        detector.parent.mkdir()
        detector.write_bytes(b"independently managed")
        before = detector.stat()
    if upgrade:
        unit.write_text("previous unit")
        app.mkdir()
        (app / "calibration_app.py").write_text("previous application")
        receipt.write_text("previous receipt")
    state = {"active": upgrade, "enabled": upgrade}
    calls = []

    def service(*args, check=True):
        calls.append(args)
        assert all("detector" not in arg for arg in args)
        verb = args[0]
        if verb == "is-active":
            return state["active"]
        if verb == "is-enabled":
            return state["enabled"]
        if verb in ("stop", "start", "enable"):
            state["active"] = verb != "stop"
        if verb in ("enable", "disable"):
            state["enabled"] = verb == "enable"
        return True

    def startup():
        if failure == "startup":
            raise ValueError("failed to start")

    monkeypatch.setattr(staged, "service", service)
    monkeypatch.setattr(staged, "wait_until_idle", startup)
    if failure == "no_feed":
        monkeypatch.setattr(Camera, "read", lambda self: (False, None))
        ticks = iter([0, 60])
        monkeypatch.setattr(staged.time, "monotonic", lambda: next(ticks))
    checked = []
    args = (staged.verify_bundle(), lambda: checked.append(True), Camera, root)
    if failure:
        with pytest.raises(ValueError, match="failed to start|timestamped camera feed"):
            staged.install(*args)
        assert router.read_text() == "original\n"
        assert state == {"active": upgrade, "enabled": upgrade}
        assert unit.exists() == receipt.exists() == upgrade
        if upgrade:
            assert (app / "calibration_app.py").read_text() == "previous application"
            assert unit.read_text() == "previous unit"
            assert receipt.read_text() == "previous receipt"
        else:
            assert not list(app.iterdir())
    else:
        result = staged.install(*args)
        assert state == {"active": True, "enabled": True}
        assert result["timestamped_camera_verified"] and not result["flight_qualified"]
        assert "14568" in router.read_text()
        assert (app / "calibration_home.js").is_file()
        assert unit.read_bytes() == (staged.HERE / staged.UNIT).read_bytes()
    assert len(checked) >= 2 and calls
    assert saved.read_text() == "saved session"
    assert detector.exists() == existing
    if existing:
        assert detector.stat().st_ino == before.st_ino
        assert detector.stat().st_mtime_ns == before.st_mtime_ns
        assert detector.read_bytes() == b"independently managed"
