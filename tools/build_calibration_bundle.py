#!/usr/bin/env python3
"""Build a reproducible, calibration-only archive from the reviewed allowlist."""
import gzip
import io
import json
from pathlib import Path
import runpy
import tarfile

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "apb/scripts"
spec = runpy.run_path(str(SCRIPTS / "install-guided-calibration.py"))
VERSION = spec["VERSION"]
ARCHIVE = f"prismo-calibration-{VERSION}.tar.gz"


def build(output):
    output.mkdir(parents=True, exist_ok=True)
    sources = {name: SCRIPTS / name for name in (*spec["PAYLOAD"], spec["INSTALLER"])}
    sources[spec["UNIT"]] = ROOT / "apb/deploy" / spec["UNIT"]
    if any(p.is_symlink() or not p.is_file() for p in sources.values()):
        raise ValueError("Expected regular source files")
    hashes = {name: spec["digest"](path) for name, path in sources.items()}
    manifest = {"schema": 2, "version": VERSION, "flight_qualified": False, "files": hashes}
    sources["manifest.json"] = output / "manifest.json"
    sources["manifest.json"].write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    with (output / ARCHIVE).open("wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as compressed:
            with tarfile.open(fileobj=compressed, mode="w") as tar:
                for name, path in sorted(sources.items()):
                    data = path.read_bytes()
                    member = tarfile.TarInfo(name)
                    member.size = len(data)
                    tar.addfile(member, io.BytesIO(data))
    (output / "SHA256SUMS").write_text("".join(
        f"{spec['digest'](output / name)}  {name}\n" for name in (ARCHIVE, "manifest.json")
    ))
    return output / ARCHIVE


if __name__ == "__main__":
    print(build(ROOT / "artifacts" / VERSION))
