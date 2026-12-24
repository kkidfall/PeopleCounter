# Local validation

Host was an Apple M5 Pro MacBook Pro running macOS 27.4 arm64. Both test environments used the existing bundled CPython 3.12.14 with isolated site packages. Windows and Linux remain the release targets.

## Installation and model

- The project environment .venv-mac-test has exactly the five pins in requirements.txt. The official OpenVINO 2025.1.0 wheel failed at import because the loader reported that the __LINKEDIT segment of libopenvino.2510.dylib extended eight bytes past EOF. No binary patch, re-signing or security setting change was made.
- .venv-mac-retry reused local copies of the same four supporting packages and a single [OpenVINO 2026.5.1 wheel](https://pypi.org/project/openvino/2026.5.1/#files) for CPython 3.12 macOS arm64. pip required SHA-256 f3274e86f2c6d8ac4d8af999c466864e36e170e427c01decf88eca8bd56e7141. The installed OpenVINO files matched their recorded SHA-256 hashes. Both environments passed pip check. The retry ran on CPU, although macOS codesign --verify reported an invalid signature for libopenvino.2651.dylib. Treat this as a test result only. Investigate with the vendor before considering Mac distribution.
- Both environments used the same Intel FP16 XML and BIN. Both matched the SHA-384 values in detector.py and the [Intel manifest](https://github.com/openvinotoolkit/open_model_zoo/blob/master/models/intel/person-detection-retail-0013/model.yml).

## Actual and simulated results

| Test | Result |
| --- | --- |
| Camera-only test | Permission granted. 75 built-in camera frames, 1920 × 1080. Cocoa preview worked. |
| Real inference, retry environment | 180 frames in 7.80 s including startup/shutdown. Mean detector call 7.34 ms. Zero qualifying boxes, zero entering, zero leaving. |
| Real diagnostic repeat | 90 frames in 4.55 s. Mean detector call 7.16 ms. Sampled mean pixel values ranged from 0 to 106.68, including a black frame. Highest reported person score 0.1581, below the unchanged 0.55 threshold. Zero entering and leaving. |
| Synthetic demo | Four entries and four exits. Loopback Start and Stop, online state, and identical totals after SQLite reopen verified again after HTTP hardening. |
| Automated suite | 20 tests passed in each environment. JavaScript syntax check passed. No browser rendering or manual browser interaction test was performed. |

Live tests called app.run with a built-in camera selected by device name, the real detector, local OpenCV preview and an in-memory station database. Timings include preprocessing in detector calls. No controlled full-body crossing was established. These results do not measure accuracy. Repeat with a fixed full-body view, someone entering and leaving, and a manual tally before relying on the detector.

The camera runs used a process-local HOME under the project, a telemetry consent file set to 0, and a macOS process sandbox denying network access. The opt-in checker returned DECLINED before and after inference. A socket bind probe was denied. The Python audit hook saw no connect, DNS lookup or sendto events. No camera frames were saved or transmitted. The separate dashboard tests permitted localhost traffic only. A normal launch outside this test harness does not automatically apply the test sandbox or private HOME.

## Local HTTP verification

Tests use ephemeral IPv4 loopback ports on the production server class. The normal port is 8765. The suite covers GET /, /panel.js, /panel.css and /state, plus POST /locations, /start and /stop. It checks exact Host including port, duplicate and invalid headers, rejected foreign/null origins, same-site and cross-site requests, absolute request targets, rejected preflights, missing write Origin, form content types and read-header enforcement. Static browser navigation can omit Origin. The state API requires X-Station-Read and writes require the exact local Origin and JSON. There is no CORS grant or video endpoint. This protects the browser boundary. A local program can forge headers. There is no user authentication.

Run the standard-library suite with `python -B -m unittest discover -s tests -v` in an environment that permits temporary IPv4 loopback sockets. No listeners were left running. No Windows/Linux packaging, remote access or live network stream was tested.

## Follow-up validation

The earlier results above are historical. The expanded standard-library suite passed 35 tests on bundled CPython 3.12.14. Tests include protected HTTP simulation controls, concurrent sessions, offline and stale-command handling, SQLite recovery, polygon editing, concavity, jitter and anonymous associations. [Image results and licenses](tests/PHOTO.md) record the actual CPU detections at 0.55 on public test data. The pinned production runtime was unchanged.

verify_workers.py generated two temporary 960 × 540, 15 fps MJPEG files from the public-domain control photograph translated across a black background. It used the actual OpenCV decoder, the isolated OpenVINO 2026.5.1 CPU detector, two spawned processes and independent zones. The rectangle on feed 2 produced 0 in / 1 out and the polygon on feed 1 produced 1 in / 0 out. Both were active together. The timing route 2 → 1 returned one possible candidate. The invalid third file failed in isolation. After feed 1 stopped the second worker continued delivering heartbeats. Both totals and the failure were verified after closing and reopening SQLite. This is controlled image motion, not evidence of reliable identification or real pedestrian flow. Timing is based on processing time and can vary across machines. The temporary files and test database were removed at test completion.

Only public files and synthetic inputs were used in this follow-up. Inference and worker checks ran inside a network-denied process sandbox with the project-local telemetry decline file. Dashboard tests use localhost-only networking. No additional hardware capture, packages, models, signing, remote credentials or deployment were involved.
