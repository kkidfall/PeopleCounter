# People Counter

[Local checkpoints and cleanup](LOCAL-BUILDS.md) · [Latest local builds and tests](RELEASE.md)

**0.9.17** · [Daily startup, tradeshow enrollment, staff and visitor checks, floor plan and installation](STUDIO.md). Published to the public update feed as v0.9.17. Face comparison is off by default and available only in supervised Windows and Mac desktop tests.

[Spatial alignment and obstruction results](benchmark/SPATIAL.md) · [Smooth heatmaps](STUDIO.md#heatmaps) · [Daily reports and backups](STUDIO.md#reports-and-event-copies) · [Local station demo](STUDIO.md#stations) · [Camera synchronization results](benchmark/SYNC.md) · [Group and overlap results](benchmark/GROUPS.md) · [Timing experiment](benchmark/TIMING.md)

[Local test results](RELEASE.md) · [Observer check](STUDIO.md#validate-the-booth-with-an-independent-observer) · [Interactive floor map benchmark](benchmark/excon/floor-912-review.html) · [Earlier paired camera results](benchmark/CORNERS.md)

[Windows x64 installer](https://github.com/kkidfall/PeopleCounter/releases/download/v0.6.9/PeopleCounter-0.6.9-win-x64.exe) · [Mac and Linux packages](https://github.com/kkidfall/PeopleCounter/releases/tag/v0.6.9) · [Installation](INSTALL.md) · [GitHub updates](GITHUB-UPDATES.md)

**0.6.9** lets you draw a boundary once and see the overlapping parts on two or three matched cameras. Use **Align cameras → Match points** (named Match 3–5 points in that release) to match scattered floor details by number in 1 + 2, then use **+ Add camera pair** for 2 + 3. Four or five points work best at different angles.

Draw a main area, extra spot or opening line on the clearest view and save. Check the other previews for the projected edges. Use **Linked boundaries** under a preview to project an existing shape or restore independent areas.

For a booth with partial coverage, use **+ Add spot → Opening line** once per outside segment. Check the IN arrows and draw only missing sections from another angle. Choose **Set up total**, select the linked views, confirm the boundaries and start counting. The app matches likely duplicates by time, direction and floor location. It can still miss or double count crossings. See the [step-by-step guide](INSTALL.md#three-cameras-at-different-angles) and [offline results](RELEASE.md).

**Start walk** is experimental. Ask one person to trace a wide loop in both views with feet visible. It worked on a controlled moving-photo test. All three real corridor clips had too few matching positions for a proposal. [Limitations and test results](RELEASE.md).

To test the update from 0.6.8, launch that version on Windows or Apple Silicon Mac. It should fetch 0.6.9 automatically. Open **Updates** to see progress. These are test builds without production publisher signatures. Read the [Mac signature warning](INSTALL.md) before using the Mac package.

Use **Set main area** and **Add spot** below the previews. Start the cameras you want to use, then choose **Align cameras**. The picker lists only the running views ready for alignment, with the device model, index and saved profile. [See the alignment example](docs/alignment-demo.png).

![Two simulated cameras with independent monitoring controls](docs/live-areas-demo.png)

## How counting works

A Python desktop app for a fixed camera. The green outline defines a floor area. Entering and Leaving are cumulative crossings in this session. A person already inside at startup can leave without having entered during the session. The totals therefore cannot establish current occupancy.

## Camera quality and individual entrances

Choose **Camera quality** on a stopped input. Start with 1080p and Enhanced. A 4K camera can request 3840 × 2160 and inspect native source tiles. Check the actual received dimensions and processing rate. See [resolution benchmarks](benchmark/excon/RESOLUTION.md) and the [three-camera planning tool](Booth%20camera%20plan.html).

For distinct entrances use **Opening line**. Click the two ends, then a point inside the booth. For a raw sum use one camera per opening. With overlapping coverage configure the booth total above and draw each outside segment once on the clearest matched camera. See [setup and limitations](INSTALL.md#camera-quality-and-openings).

## Alignment, schedules and exports

- In **Booth cameras**, run the fixed views, then use **Align cameras**. **Find overlap** can propose a relative map from stationary features. For measured alignment choose **Mark manually**, click the same four physical corners, enter dimensions in centimetres and draw shared polygons once. Use a single estimate per crossing and review uncertain groups. Each preview shows its own observations.
- Set **Schedule** separately on each profile. Save days, local hours and optional event dates. Enable each schedule while stopped. Quit disarms schedules while retaining the hours.
- **Export counts** prepares local CSV or JSON. Export sessions or recorded interval totals. Files include station and area names. Sharing is manual. See [setup, report definitions and limitations](INSTALL.md#align-two-cameras).

## Desktop test packages

Start with the [installation guide](INSTALL.md) and [0.6.9 packages](https://github.com/kkidfall/PeopleCounter/releases/tag/v0.6.9). Windows 11 x64 and Apple Silicon Mac open the camera picker in a dedicated window. Check the devices you want under **Connected cameras**, then **Start selected**. Windows reads its own packaged UI and communicates with its engine over private pipes. See the [three-camera simulation](docs/three-camera-demo.png) and [Windows setup](INSTALL.md#windows-quick-check). The Windows build shows device metadata and diagnostics beneath the live previews. Each preview has its own profile, count labels and **Expand** control. Use **Rename camera** while stopped. Under **Monitoring spots**, choose **Add spot**, click corners and **Save spot**. Each of up to eight booth profiles supports a primary area and eleven extra areas. The [Mac project launcher](Open%20People%20Counter.command) reuses project-local settings. The Ubuntu 22.04 amd64 package retains browser controls and separate OpenCV video windows.

Windows and Mac check for [new releases](GITHUB-UPDATES.md) on startup and every six hours while open. Choose **Updates** to check now, disable automatic downloads or [install from a file](INSTALL.md#offline-updates). The project Mac launcher blocks external IP. Open the installed Mac app for online checks. Linux uses manual DEB updates. Windows and Linux still require native validation. See [release checks](RELEASE.md).

## Trade show booths

Use a polygon fitted to the booth floor. The counter treats all sides as open and counts trips, including people who walk straight across. See the [booth guide](BOOTH.md) and [time-stamped public video comparisons](benchmark/README.md). The graph shows recorded entries and exits by 15 minutes, hour or day. Local preview windows support clicking a detected box to highlight one temporary track.

Try [the Steady tracker](TRACKING.md#steady-tracking-for-an-open-booth) on a cropped booth view. On the [EXCON development footage](benchmark/excon/README.md), it matched 23 of 25 visually marked crossings with no extras at ±0.8 seconds. Classic matched 20 with six extras. [Compare the two locally](benchmark/excon/review.html). Performance drops with less precise camera framing. Two-camera accuracy at a trade show remains unmeasured.

For optional ByteTrack-style and OC-SORT-style tracking, four-point perspective calibration and paired views, see the [setup guide](TRACKING.md). For two angles of one booth, use the guarded shared estimate once. Set `"policy":"guarded"` in existing pair settings and restart the local dashboard. See [the duplicate checks](benchmark/GUARDED.md), [the measured results](benchmark/comparison.html) and [how the camera pairs were aligned](benchmark/PAIRS.md).

## Multi-camera dashboard

Run `python dashboard.py --demo` for the camera-free multi-station simulator. Run `python dashboard.py --feeds feeds.local.json` for concurrent local capture with a separate worker per input. See [multi-camera configuration and anonymous transitions](MULTI.md), [example settings](feeds.example.json), and [licensed image test results](tests/PHOTO.md). Real remote connectivity and browser video are disabled.

## Original single-camera dashboard

Run `python dashboard.py` in the prepared project environment. It opens [this computer's dashboard](http://127.0.0.1:8765/). Use `--no-browser` to open the page yourself. Choose Demo or a camera profile and press Start. Stop before switching capture. Add location assigns a label to a local camera index. No video is served to the browser.

See [quick start](QUICKSTART.txt), [native release checklist](RELEASE.md) and [future remote management](REMOTE.md). Switching between separate computers and control over the internet are not implemented. [GameReady](STUDIO.md#gameready) can show counts and cameras elsewhere, but controls nothing. Keep the dashboard on a trusted single-user machine.

The source dashboard stores SQLite history under `.local/counts.sqlite3`. Counts accumulate across preview resets until Stop. Saved rectangles are specific to a profile and preview size. Choose a new profile if the aspect ratio changes. After five seconds without a processed frame the active feed shows Offline. Closing the tab leaves capture running. Use Stop then Ctrl+C in the console. The direct CLI below remains session-only and supports streams.

## What you need for source development

| Task | Requirements |
| --- | --- |
| Unit tests | Python 3.10+ with NumPy and OpenCV for the full suite. No camera or model needed. |
| Animated test preview | Desktop with display, 64-bit CPython 3.11, NumPy 1.26.4 and opencv-python 4.11.0.86. No model or input. |
| Live counting | Same desktop plus OpenVINO 2025.1.0 CPU runtime, openvino-telemetry 2025.1.0 and packaging 24.2, the two FP16 files below and one video input. |

Target an x86-64 Intel CPU with AVX2, Windows 11 x64 or Ubuntu 22.04 x86-64 desktop. Use an interactive desktop with room for a 960 × 630 window plus borders. Windows needs the Microsoft Visual C++ x64 runtime (2015–2022 compatible) and media support. Linux needs Python venv, pip, a working X11 or XWayland display, Qt xcb runtime libraries and libGL. Use the GUI OpenCV wheel. Avoid installing other OpenCV wheels in the same environment. The dashboard requires a modern browser and Python SQLite support. No GPU, cloud account, external FFmpeg command, database service, Apple framework or reference checkout is required.

## Tests available immediately

With NumPy and OpenCV available, run `python3 -B -m unittest discover -s tests -v` (Windows equivalent uses `py -3.11`). The tests simulate crossings, track loss, jitter, reordered observations, bounding-box filtering, editing the zone and a demo cycle. They do not exercise native video, GUI rendering or inference.

## Future setup on the target machine

These steps require permission to install packages and obtain the model. Native Windows and Linux installation tests are still pending. Run from the project root. For demo only, replace the requirements install with `python -m pip install numpy==1.26.4 opencv-python==4.11.0.86`.

Ubuntu shell

```sh
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install --only-binary=:all: -r requirements.txt
```

Windows Command Prompt

```bat
py -3.11 -m venv .venv
.venv\Scripts\activate.bat
python -m pip install --only-binary=:all: -r requirements.txt
```

Run `python app.py --demo` to see two synthetic boxes. With the default rectangle, expect two entries and two exits after about six seconds, then four of each at twelve seconds. The demo loops. It bypasses capture and detection.

The repository and packages include the two verified Intel Open Model Zoo 2023.0 FP16 files and the [model license](models/LICENSE.txt). For recovery, use the original filenames below. The [model manifest](https://github.com/openvinotoolkit/open_model_zoo/blob/master/models/intel/person-detection-retail-0013/model.yml) lists their origins, license and SHA-384 digests.

- [person-detection-retail-0013.xml](https://storage.openvinotoolkit.org/repositories/open_model_zoo/2023.0/models_bin/1/person-detection-retail-0013/FP16/person-detection-retail-0013.xml)
- [person-detection-retail-0013.bin](https://storage.openvinotoolkit.org/repositories/open_model_zoo/2023.0/models_bin/1/person-detection-retail-0013/FP16/person-detection-retail-0013.bin)

Run `python detector.py` to check both files. The app also verifies them before opening a real source. There is no automatic download.

## Run and verify

Choose one input per run. Replace sample addresses with a trusted, authorized direct feed.

```sh
python app.py --camera 0
python app.py --stream "rtsp://192.168.1.20:554/live"
python app.py --stream "http://192.168.1.20:8080/video"
```

- A local built-in or USB camera needs OS permission and an available OpenCV device index. Try 1 if 0 selects the wrong camera. On Linux check access to /dev/video*.
- RTSP (for example H.264) and HTTP(S) video (for example MJPEG) depend on the wheel's FFmpeg protocols and codecs. Web pages, login flows, DRM, WebRTC and proprietary camera apps are unsupported. Avoid credentials in URLs, which may appear in shell history, process lists or decoder logs.
- The initial rectangle counts immediately. Drag with the left mouse button from one corner to another anywhere on the video. A valid replacement (at least 40 × 40 preview pixels) resets counts and tracks. Leave visible floor beyond the edges. **R** resets totals and tracks while keeping the rectangle. **Q** or **Esc** quits.
- Check that white boxes follow people and gold dots land near their feet. Reset with one person standing outside. Walk inside, pause, then walk out and pause. Expect 1 entering and 1 leaving. Repeat for 2 and 2. Stand still near an edge and check for extra counts. Repeat on each actual feed and compare against a manual tally before relying on results.
- When video stops, check the source and restart. The standalone CLI keeps counts and frames in memory only. It has no server, recording or upload function. A network feed contacts its origin. OpenVINO includes a [telemetry dependency](https://pypi.org/project/openvino-telemetry/2025.1.0/) with its own consent settings. Leave telemetry off and use an offline webcam machine if network isolation is required.

## How counting works and where it fails

The [person detector](https://github.com/openvinotoolkit/open_model_zoo/blob/master/models/intel/person-detection-retail-0013/README.md) uses 544 × 320 BGR input and confidence ≥ 0.55. The tracker matches bottom centers to velocity predictions within 85 preview pixels, one detection per track. The first two consistent observations establish a baseline. Two consecutive observations on the opposite side confirm a crossing. Points within six pixels of any boundary on the rectangle are neutral. Four missed processed frames are tolerated. Gaps over a second clear tracks. Repeated trips count again.

The latest frame replaces queued frames to reduce lag. Low frame rates, fast motion, narrow zones, cropped feet, distant people, crowds, shadows, occlusion, moving cameras and steep overhead views can cause misses, identity swaps or duplicates. Disappearing alone never counts as leaving. The standalone CLI supports a session-only rectangle or polygon. Press P to start a polygon, click corners and press Enter. Use a stationary, well-lit full-body view with clear space on both sides. This is an estimate without field accuracy validation.

See [source and license review](SOURCES.md).

See [local test results and remaining checks](TEST-RESULTS.md) for the Mac test environments and dashboard defenses.
