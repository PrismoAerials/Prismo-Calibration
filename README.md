# Prismo Prism

[Prismo Tactical · Prism](https://tactical.prismoaerials.com/prism)

Part of the [PrismoAerials](https://github.com/PrismoAerials) flight family.

**Sensor Cal — Orqa edition.** A standalone, local app for Orqa equipment and
Orqa equipment with Prismo. Choose the board, integration and installed firmware;
follow the sensor steps; check fresh measurements; download the result and evidence.
No cloud service or Internet connection is needed while using the app.

Setup choices are Orqa DTK/APB, H7 and F405, each with optional Prismo integration.
Firmware family and version are operator-supplied provenance, not automatic
detection or proof of compatibility. The numeric core remains separate from the
Orqa experience. See the [Orqa edition guide](apb/docs/ORQA_EDITION.md).

| Workflow | Available now | Input |
| --- | --- | --- |
| Camera lens | Intrinsics, radtan/fisheye distortion, separate view checks | Checkerboard photos or recording import; guided capture with Prismo APB services |
| Camera + IMU | Rotation, sensor spacing, gyro/accelerometer bias and time offset, separate motion check | Recording import; guided capture with Prismo APB services |
| Optical flow | XY scale/axis mapping, orientation, drift, separate recording check | Recording import |
| Multi-camera alignment | 2–8 cameras, relative transforms, metric spacing, boresight and physical adjustment angles | Synchronized target-corner recording import |

Orqa-only mode uses all four import workflows without contacting Prismo. Prismo
mode offers a read-only readiness check before exposing guided capture. H7/F405
guided setups need an attached APB camera/companion and the recorder's MAVLink
services. Direct stock-Orqa USB/MSP capture and parameter application are not
implemented. Old profile IDs remain accepted for compatibility. See the
[recording guide](apb/docs/SENSOR_RECORDINGS.md).
Other sensors, including standalone IMU intrinsics, compass, barometer and
rangefinder calibration, need additional workflows and are not claimed as supported.

## Manual alignment and lever arms

Open **Manual camera alignment & lever-arm bench** from the home screen, or visit `/alignment`. Compare 2–8 browser-visible cameras or local images using crosshairs, display zoom and overlay/wipe. Record signed camera/IMU/flow/GNSS positions relative to a declared measurement frame, with units, sensing-point definitions, method and estimated bounds. Download/reopen a manual worksheet. Visual matching and manual positions remain separate from numerical calibration and settings application. See the [workbench guide](apb/docs/MANUAL_ALIGNMENT.md).

## Install and launch

Use Python 3.10–3.12 (verified with 3.12):

```sh
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/orqa-sensor-cal --open --output ./sessions
```

Alternatively run `python -m prismo_calibration` from an environment where the
package is installed. The app listens on <http://127.0.0.1:8091/> by default.
`prismo-calibration` remains a compatible launch command. The home screen includes
Orqa/Prismo setup, connection checks, sensor selection, photo/recording imports,
clearly labelled synthetic examples and saved imported sessions.
Each successful import saves the original recording, a JSON calibration and an
offline HTML report in a downloadable ZIP. Sessions survive application restarts.

The existing camera screen is at <http://127.0.0.1:8091/camera>. It displays a
checkerboard on a laptop, captures camera views, estimates camera/IMU alignment
and timing, and checks the result using a separate motion recording. It includes
ASUS PX13, Flow Z13 and Zephyrus G14 display presets.

The four stages are camera calibration, camera/IMU alignment, independent
validation, and session download. Validated sessions include an OpenVINS
camera-chain export. This calibrates inputs for VIO; estimator activation and
physical navigation validation are separate. Results retain `vio_ready=false`.

## Run the web UI

For local development, use Python 3.12:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python apb/scripts/calibration_app.py --output ./sessions
```

Open <http://127.0.0.1:8091/>. Imports and solving work locally; live capture runs
on the APB and requires its camera and flight-controller telemetry services.
The default integration uses:

| Service | Address |
| --- | --- |
| Timestamped, pre-overlay camera feed | `http://127.0.0.1:8082/` |
| APB telemetry and preflight checks | `http://127.0.0.1:8088/` |
| Dedicated MAVLink-router calibration endpoint | `127.0.0.1:14568/UDP` |
| Installed calibration web UI | `http://192.168.75.1:8091/` |

Remove propellers, keep the aircraft disarmed, and verify the displayed reference
size against a ruler before recording. See the original
[operating guide](apb/docs/GUIDED_CAMERA_CALIBRATION.md) for the complete workflow,
capture requirements and solver limits.

## Files

| Path | Purpose |
| --- | --- |
| `apb/scripts/calibration_home.html` | Customer sensor workspace and recording import |
| `apb/scripts/calibration_home.js` | Orqa setup, readiness checks and import UI |
| `apb/scripts/calibration_app.html` | Web UI, display presets and checkerboard |
| `apb/scripts/calibration_app.py` | Standalone HTTP server and camera calibration |
| `apb/scripts/sensor_calibration.py` | Hardware-neutral optical-flow and camera-rig solvers |
| `apb/scripts/calibration_workspace.py` | Hardware profiles, immutable session storage and reports |
| `apb/scripts/calibration_examples.py` | Synthetic recording examples |
| `apb/scripts/calibration_recordings.py` | Lens and camera/IMU recording adapters |
| `apb/scripts/calibration_photos.py` | Bounded JPEG/PNG target extraction |
| `apb/scripts/orqa_setup.py` | Orqa equipment, integration and firmware rules |
| `apb/scripts/calibration_motion.py` | Guided camera/IMU recordings |
| `apb/scripts/calibration_imu.py` | IMU recording and clock synchronization |
| `apb/scripts/camera_imu_calibration.py` | Alignment solver, validation and export |
| `apb/scripts/wingman_vio*.py`, `fusion_control.py` | Original camera and timing dependencies |
| `apb/deploy/wingman-calibration.service` | APB systemd service |
| `artifacts/0.4.2/` | Calibration-only APB installer, manifest and checksums |


## Verify

The existing tests use synthetic camera/IMU data, a simulated UDP router, and
Node.js for browser logic. Install Node.js and the development requirements, then:

```sh
.venv/bin/python -m pytest -q
```

The OpenCV dependency is pinned to 4.6 to match the original APB verification
target. The APB camera service and OpenVINS build system are separate dependencies.

Build an installable wheel with `python -m pip wheel --no-deps . -w dist`.
The wheel contains both browser interfaces and the local solvers. Deploying to
an APB still requires its target-compatible Python/OpenCV installation and live
services. The service template explicitly retains `/data/wingman/calibration`;
desktop launches default to `./sessions`.

## Calibration-only APB installer

Version 0.4.2 installs the application under `/data/wingman/calibration-app`.
It preserves sessions under `/data/wingman/calibration`. It relies on an
independently provided timestamped camera feed and fresh disarmed telemetry.
It does not supply, overwrite or manage the camera service. Use the local
application for recording imports and manual alignment without those services.

Rebuild from the repository root with `python3 tools/build_calibration_bundle.py`.
Verify a trusted copy in a new empty directory before installation.

```sh
cd artifacts/0.4.2
sha256sum -c SHA256SUMS
stage=$(mktemp -d)
tar -xzf prismo-calibration-0.4.2.tar.gz -C "$stage"
python3 -I "$stage/install-guided-calibration.py" --check-only
```

Actual installation requires a disarmed bench and an APB administrator.
The installer backs up replaced files, configures the dedicated router endpoint
when missing and verifies the camera timestamps and application startup.
A failed health check restores the previous application and router configuration.
An installation receipt does not qualify an aircraft for flight.

## Origin and license

This source snapshot starts with Prismo Calibration 0.4.1. The Prism name begins with release 0.4.2. It includes work
from the AI Wingman calibration project and the Sensor Calibration Lab manual
alignment workbench. The original development history and migration records
are maintained separately. The license below continues to apply.

Copyright (c) 2026 Midwest Nice UAS LLC. Proprietary; see [LICENSE](LICENSE).
