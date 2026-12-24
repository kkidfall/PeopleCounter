# Desktop test builds 0.6.9

[Install and use](INSTALL.md) · [Runtime sources and hashes](desktop/runtimes.json) · [Original license review](SOURCES.md)

The three test packages were assembled locally on macOS. Downloads are public. The counter runs locally. Production signing and notarization are outstanding. No credentials were created. The earlier PyInstaller script remains an alternate native one-folder experiment. All builds embed Python and OpenCV. The Mac launcher uses AppKit and a nonpersistent WebKit dashboard. Windows uses a sandboxed Electron renderer. Linux uses the system browser and local OpenCV windows. The managed Python environment is unchanged.

## Draw once across cameras in 0.6.9

[Downloads](https://github.com/kkidfall/PeopleCounter/releases/tag/v0.6.9) · [Checksums](https://github.com/kkidfall/PeopleCounter/releases/download/v0.6.9/SHA256SUMS) · [Setup](INSTALL.md#three-cameras-at-different-angles)

Save a main area, extra spot or opening line on one point-matched camera. Other views display the visible edges automatically. Use **Linked boundaries** beneath a preview to project an older drawing or restore local shapes. Matching does not itself activate default rectangles. A direct pair takes priority, with a two-pair route available for the third view. The preview identifies partial projections and intermediate routes. The frame border never creates an extra counting edge. Projected opening lines preserve the inside direction under reflection. Review old manual lines for gaps or duplicate coverage.

### Offline checks

Three concurrent workers ran the existing person detector and Steady tracker on synchronized synthetic video files of one moving public photo. The files differed by a vertical offset. Cameras 1 and 2 used four matching points. Cameras 2 and 3 used five. The source crossed one way and returned. No external IP access, physical cameras, new models or new dependencies were used. OpenVINO telemetry was declined.

| Case | Local histories, IN / OUT | Booth total, IN / OUT | Duplicate observations merged | Uncertain / skipped |
| --- | --- | --- | --- | --- |
| One polygon on camera 1, partial on camera 3 | 3 / 3 | 1 / 1 | 4 | 0 / 0 |
| One opening on camera 1 | 1 / 1 | 1 / 1 | 4 | 0 / 0 |
| Earlier workflow with three manual lines | 3 / 3 | 1 / 1 | 4 | 0 / 0 |

Run `python verify_booth.py --main`, `python verify_booth.py --project` and `python verify_booth.py` respectively. A projected primary contributes to each camera’s primary history. Extra projected badges are temporary, so only the original opening is in raw opening history. All three views contributed to the combined estimate. Tests also checked the saved total after restart. This controlled replay is a functional check. Accuracy with physical cameras, different real angles, crowds, occlusions and the actual booth remains unmeasured for this feature.

- 237 Python and 35 Node tests passed, including partial and concave shapes, reversed views, jitter, direction, invalid geometry, duplicate line guards and restoration. WebKit ran the staged dashboard with three simulated previews. It projected an existing main area, restored the local areas, reapplied projection and started the combined total.
- Package checks covered the NSIS header and 2,083 Windows staging files, all Debian archive members and 2,605 Mac files. Windows and Linux execution remains untested here. Windows and Mac update staging passed with local release bytes. The Mac 0.6.8 disposable upgrade, backup, shutdown guard, desktop pipe checks and packaged photo inference passed. The Mac outer signature verified. The bundled OpenVINO core library still fails individual signature validation despite matching its wheel record. Production signing and notarization are outstanding.

## Combined booth counts and independent matches in 0.6.8

[Downloads](https://github.com/kkidfall/PeopleCounter/releases/tag/v0.6.8) · [Checksums](https://github.com/kkidfall/PeopleCounter/releases/download/v0.6.8/SHA256SUMS) · [Setup](INSTALL.md#three-cameras-at-different-angles)

**Match 3–5 points** registers arbitrary corresponding floor details. Three points yield an approximate affine map. Four or five estimate perspective. No lines join the landmarks. Saving a match leaves the counting geometry independent. Mark the visible exterior using opening lines in each camera. When every view covers the entire booth, matching primary areas can also be used.

**Booth total** combines new crossings from two or three selected profiles on the same computer. Each camera enters a group at most once. The app uses a direct floor map or a two-link path, snaps observed positions to the counted edge, then matches within 0.8 seconds in the same direction. Assignment favors the closest compatible events, starting in the view with the most observations. Each member must agree with all others. The direct tolerance is 5% of each preview diagonal. A perspective check can accept a common location with small joint projection error when one view magnifies the other's position error. These matches and competing assignments are flagged uncertain. Observations more than 1.2 seconds late or over the 128-item pending limit are skipped. Only geometry, settings and aggregates persist. The estimate can include duplicates or merge different people. Incorrectly drawn edges, incomplete views, delayed frames and camera moves can invalidate it. Today's total includes prior enabled sessions on the same local day.

### Offline verification

**Three concurrent file workers** ran real CPU inference on a moving crop of the existing public standing-person photo. Four scattered points matched views 1 and 2. Five different points linked 2 and 3. There was no direct 1 + 3 map. One scripted entry and exit produced **3 in / 3 out raw → 1 in / 1 out combined**, with four redundant observations merged. Both calibrations and the estimate persisted. This is a controlled test of translated images. It provides no physical three-camera accuracy measurement.

**Two real angles** used the earlier [CAVIAR registrations](benchmark/PAIRS.md), Steady tracker, standard preview, overlap pass, original offsets and the existing [visual annotations](benchmark/booth.csv) and [additional windows](benchmark/crowds.csv). These are assistant visual estimates without independent human review. Each window starts with a fresh tracker. One-to-one matches require the same direction within 20 frames (0.8 s). The comparison baseline simply adds the individual primary counts. The older guarded pair method counts a separately calibrated patch and is evaluated [elsewhere](benchmark/GUARDED.md).

| Windows | Visual IN / OUT | Raw sum | Booth total | Timed matches | Extra | Missed |
|---|---|---|---|---|---|---|
| Three development windows | 12 / 12 | 16 / 14 | 12 / 12 | 23 / 24 | 1 | 1 |
| Six more windows from five recordings | 16 / 16 | 20 / 21 | 15 / 15 | 28 / 32 | 2 | 4 |
| All nine | 28 / 28 | 36 / 35 | 27 / 27 | 51 / 56 | 3 | 5 |

Across the nine windows, 17 observations merged and 15 groups were flagged uncertain. The initial symmetric distance check alone produced 14 in / 14 out on the three development windows. The joint projection check was developed using those three. The six additional windows used the resulting rules without further tuning. The reference and raw totals do not establish event-level accuracy. See the [per-window figures, flags and timestamps](benchmark/booth-total-results.txt). The original videos are elevated corridor views. Neither the booth layout nor camera coverage at a show was reproduced.

Use `python verify_booth.py` for the controlled three-worker test and `python verify_booth_pairs.py` with existing verified originals for the paired replay. External IP was blocked and telemetry declined during inference. No cameras were opened and no extra models or dependencies were installed.

- 220 Python and 35 JavaScript tests passed. The staged Windows dashboard ran in a WebKit harness with three simulated previews and scripted point clicks. It verified two independent registrations and enabled combined counting. Native Windows and Linux installation and real camera testing remain outstanding.
- Package audits checked 2,082 Windows staging files and the NSIS header, all Debian members and 2,604 Mac files. The update test staged and verified the new Windows and Mac files locally. A disposable 0.6.7 Mac copy upgraded successfully, retained its backup and passed CPU inference. The bundled detector passed the photo control and the active demo blocked shutdown until stopped. The Mac app's outer ad hoc signature passed. The existing OpenVINO library still fails individual signature verification despite matching its package record. Production signing and notarization are outstanding.

## Multiple overlaps and guided walks in 0.6.7

[Downloads](https://github.com/kkidfall/PeopleCounter/releases/tag/v0.6.7) · [Checksums](https://github.com/kkidfall/PeopleCounter/releases/download/v0.6.7/SHA256SUMS) · [Three-camera setup](INSTALL.md#three-cameras-at-different-angles)

Two pairs can use a common camera while each covers a different floor patch. Five-point matching fits corners 1–4 and checks the fifth point in both directions. The tolerance is the larger of 6 pixels and 1.2% of the target preview diagonal. A fifth point alone cannot validate the whole plane. A straight walk gives too little geometry. Even a very small fit error can arise from the wrong people or from camera delay. Review the floor in both views.

### How often did the app propose a map?

For the three real [CAVIAR pairs](benchmark/PAIRS.md), the previous stationary-detail scan found **0 of 3**. The new walking method also found **0 of 3**. No fit was forced. These clips show ordinary corridor traffic and have no guided walk. The alignment test measures availability of a proposal. It provides no improvement claim for in/out counting.

| Clip | Front frames, inclusive | Corridor offset in frames | Paired frames | Frames with one motion candidate per view | Sampled | Distinct paired positions | Walk result |
|---|---|---:|---:|---:|---:|---:|---|
| ThreePastShop1 | 1100–1249 | −78 | 150 | 27 | 11 | 8 | Declined |
| ThreePastShop2 | 480–639 | −77 | 160 | 0 | 0 | 0 | Declined |
| OneStopMoveEnter1 | 870–1089 | −77 | 220 | 0 | 0 | 0 | Declined |

Run `python verify_walk.py` with the verified local benchmark originals. The CPU detector ran on 1,060 frames at the standard 720 × 540 preview size and 0.55 threshold, with no crop or additional tile pass. The pairs use the earlier timecode offsets at 25 fps. No frame pair had exactly one detection in each view. Motion filtering ignores stationary candidates. The estimator accepts observations up to 120 ms apart and needs 20 spatially distinct pairs for a final attempt. It holds out two positions in every eight before estimating a homography. No threshold was relaxed for these clips.

### Local verification

- `python verify_three.py` used three concurrent file workers with real CPU inference on artificial motion. A crop of the public test photo traversed a loop, shifted down by 27 pixels in the second view. A run found 20 supporting positions and a median 1.42 px error on eight held-out positions. The scripted second map used five corresponding clicks, with zero discrepancy at the fifth point. Both plans were active and labeled on the middle camera. Stopping camera 1 kept 2 + 3 active. Both plans and histories reloaded. File timing depends on worker startup and CPU load. Earlier trials with a smaller subject or a different translation failed the sample or residual checks. This controlled example has no actual walking, perspective change or occlusion.
- 207 Python and 35 JavaScript tests passed. Synthetic cases include perspective changes, missing observations, competing walkers, straight paths, unrelated routes, bad fifth points, undo, cancellation, restart and three concurrent links. The WebKit test used the staged Windows UI, a simulated bridge, three simulated previews and scripted marks. It exercised switching from walking to five points and saving a second pair. The pipe test sent 12 demo frames with no sockets.
- All three archives passed local checks, including 2,081 Windows staging files and 2,603 Mac files. Using simulated release metadata, the updater verified, staged, reused and cleared the Windows and Mac packages. Upgrading a disposable Mac copy from 0.6.6 preserved a backup and passed the CPU self-test. A running demo blocked handoff and the idle backend stopped successfully. The bundled Mac detector found the public control at 0.8154 with telemetry declined. External IP was blocked during inference. No physical camera was opened.
- Verify camera latency, angles, occlusion, lighting, movement and counting by hand on site. Windows and Linux installation and Windows automatic download and restart still need native testing. The Mac archive passed the outer ad hoc signature check. The existing OpenVINO core library still fails individual signature verification despite matching its wheel record. Keep OS protections enabled.

## Partial overlap in 0.6.6

[Downloads](https://github.com/kkidfall/PeopleCounter/releases/tag/v0.6.6) · [Checksums](https://github.com/kkidfall/PeopleCounter/releases/download/v0.6.6/SHA256SUMS) · [Alignment guide](INSTALL.md#align-two-cameras)

- Start the installed 0.6.5 Windows or Apple Silicon app to test automatic discovery. **Updates** shows progress. The 264,077,161-byte Windows installer and 98,662,304-byte Mac archive passed local staging, verification, reuse and cleanup with simulated metadata. Package checks covered 2,080 staged Windows files, the NSIS header, the Debian archive and 2,602 Mac files. A disposable Mac update from 0.6.5 respected the busy guard, kept the old copy and passed the CPU self-test.
- 198 Python and 34 JavaScript tests passed. WebKit exercised the staged Windows dashboard with simulated devices and a mock desktop bridge. Both manual setup and automatic matching stay local. No new runtime dependencies, physical camera capture or additional models were used.
- Run `python verify_auto_align.py` with telemetry declined for a dual-worker synthetic test. Two partly overlapping MJPEG videos yielded 23 supporting matches, 0.15 px median fit error and 0.51 px center projection error at 960 × 540. The plan was activated in both workers and persisted across restart. Unit tests rejected disjoint, masked, blank and tightly clustered cases.
- With existing benchmark media, add `--excon --caviar`. In five EXCON windows we compared two overlapping crops with a known perspective change from the **same recording**. Maximum transfer errors across nine grid locations per window were 0.97, 0.49, 0.63, 0.55 and 0.79 preview pixels respectively for aisle west, aisle east, outdoor opening, outdoor closing and indoor. This checks coordinate mapping. There is no parallax in these simulated pairs.
- The actual paired CAVIAR views of ThreePastShop1, ThreePastShop2 and OneStopMoveEnter1 yielded **zero reliable automatic proposals in three attempts**. The matcher declined each for insufficient common stationary details. Use manual alignment in these cases. No counting accuracy improvement is claimed.
- Native Windows and Linux execution and the full Windows automatic download, install and restart still need device testing. Distribution signatures are outstanding. The outer Mac app passes its ad hoc signature check. The existing OpenVINO library still fails individual signature verification, with unchanged bytes matching its package record.

## Automatic public updates in 0.6.5

[Release downloads](https://github.com/kkidfall/PeopleCounter/releases/tag/v0.6.5) · [Checksums](https://github.com/kkidfall/PeopleCounter/releases/download/v0.6.5/SHA256SUMS) · [Update behavior](GITHUB-UPDATES.md)

- Windows and Apple Silicon Mac default to the public PeopleCounter release feed. The helper checks the name, numeric repository ID and public visibility. Older versions need a one-time manual upgrade. The Linux package still uses manual installation.
- 194 Python tests and 32 JavaScript tests passed. The packaged Mac helper fetched public metadata without credentials or an installer download. A WebKit harness ran the Windows dashboard with a simulated desktop bridge and two simulated cameras. It checked the launch sequence, [update notice](docs/update-ready-demo.png), camera controls and alignment. The 0.6.6 notice is a fixture.
- Offline tests used the actual Windows EXE (264,071,529 bytes) and Mac ZIP (98,656,510 bytes) with simulated release metadata. Both were verified, staged, reused and removed. Package inspection covered the NSIS header, 2,079 Windows staging files, the Debian archive and 2,601 Mac files. On a disposable Mac copy, a busy callback blocked replacement. The idle update from 0.6.4 preserved the old app and passed the new app’s CPU self-test with telemetry declined.
- Windows and Ubuntu native installation, live end-to-end download and restart, real cameras and production signing remain unverified. Apple’s signature check passes on the outer ad hoc Mac app and fails on the individual OpenVINO core library. Its bytes match both the installed package and its RECORD hash. Keep OS protections enabled and resolve vendor signature verification before production use.

## Live camera controls in 0.6.4

[Release downloads](https://github.com/kkidfall/PeopleCounter/releases/tag/v0.6.4) · [Checksums](https://github.com/kkidfall/PeopleCounter/releases/download/v0.6.4/SHA256SUMS)

- Live views carry the model and picker number into alignment. The picker uses the same readiness checks as the engine. A changed session must be reselected. A disabled button explains why the pair is unavailable.
- Windows shows the editor under its matching video tile. Mac has named rows below the native preview grid. Set a primary area and add named polygons without changing cards. Shared plan editing remains separate.
- Optional local Shi–Tomasi corner detection refines clicks before alignment. Each selection stays within nine pixels and uncertain ties retain the original click. There is no automatic camera matching.
- A WebKit harness loaded the Windows assets with four profiles, two simulated live cameras and a simulated bridge. Profiles 1 and 4 appeared as identical models at indices 0 and 2. The test opened a main drawing on 1, an extra spot on 4, cancelled both and began guided alignment for both. A separate CPU test exercised the two real processing workers on the public CAVIAR clip pair. The floor plan, shared counts and historical records persisted. The snap test used synthetic shapes.
- Verified Windows staging and package header, Debian archive, Mac archive, a disposable Mac update from 0.6.3 and hash checks with simulated GitHub metadata. Native Windows and Ubuntu runs, real cameras, and an authenticated live update on an installed device remain untested. Mac distribution signing limitations remain.

## Private GitHub Releases in 0.6.3

[Windows x64 setup](dist/0.6.3/PeopleCounter-0.6.3-win-x64.exe) and the [Apple Silicon archive](dist/0.6.3/PeopleCounter-macOS-arm64.zip) include [optional GitHub checks](GITHUB-UPDATES.md). The [Ubuntu package](dist/0.6.3/people-counter_0.6.3_amd64.deb) still uses system installation. [Digests](dist/0.6.3/SHA256SUMS) cover all three packages.

- 188 Python and 30 Node tests passed. The tests cover source selection, identity pinning, versions, digests, redirect restrictions, corrupted downloads, automatic checks and disconnection. A WebKit test of the packaged Windows UI used a simulated native bridge and three simulated cameras. See [setup](dist/0.6.3/GitHub-setup-demo.png) and [update ready](dist/0.6.3/Update-ready-demo.png). The example 0.6.4 release and repository are fixtures.
- An offline test simulated GitHub metadata and streamed the actual 264,068,507-byte Windows setup and 98,653,397-byte Mac archive through validation, staging, reuse, pre-install checks and cleanup. No upload, network download or credential access occurred. The separate port isolation test delivered 12 synthetic frames with a stale test page occupying 8766.
- Verified the NSIS header and 2,079 staged Windows files, the Debian archive and 2,601 Mac manifest entries. The Mac package initialized TLS with hostname verification. A disposable 0.6.2 to 0.6.3 replacement rejected a simulated busy session, retained the original app and passed its offline CPU self-test. The existing nested Mac code-signing limitation remains.
- Further checks require approval for a private release and both OS credential stores, installation and automatic restart on Windows, real camera drivers, and Ubuntu installation. These unsigned private packages are not published.

## Windows dashboard isolation in 0.6.2

The reported 0.6.1 window displayed earlier dashboard text and a separate OpenCV preview. A shared local HTTP address could let a new launcher reach an older dashboard. The exact listener on that PC is unknown. The [new Windows package](dist/0.6.2/PeopleCounter-0.6.2-win-x64.exe) verifies its engine and web files, loads only packaged assets in a private Electron session and uses its own child process for commands and previews. No Windows dashboard listener is created. An open history file triggers a retry prompt. Mac and Linux retain their earlier transports.

- 176 Python and 26 Node tests passed. With 8766 already occupied, the staged assets rejected the legacy address. The engine ran with bind, connect, physical capture and external preview calls blocked. Three fixture inputs were listed and the synthetic demo sent 12 labeled frames. A Mac WebKit harness used the staged interface, a simulated bridge and three fixture devices. It verified [selection](dist/0.6.2/Three-selected.png), [three in-window previews](dist/0.6.2/Three-camera-demo.png), labels, expansion and the update dialog.
- A separate Mac integration test ran three concurrent local video files through inference, with 47 previews per worker. A failed fourth input stayed isolated. These checks used no webcams.
- [Release digests](dist/0.6.2/SHA256SUMS), NSIS header, 2,077 Windows payload files, Debian archive and 2,598 Mac files passed verification. Outer Mac signature and disposable 0.6.1 to 0.6.2 update with CPU test passed. Earlier nested Mac library signing limitations still apply.
- [Windows test ZIP](dist/0.6.2/PeopleCounter-0.6.2-Windows-test.zip) and [instructions](desktop/WINDOWS-TEST.md) provide a local diagnostic before setup. Its protocol check passed on Mac with a simulated device list. Windows installation, real Chromium/Electron rendering, Windows device enumeration and simultaneous hardware feeds still require a Windows test. No Windows executable was run on Mac. Linux installation is untested.

After packaging, run `node desktop/verify_isolation.cjs .venv-mac-retry/bin/python build/windows-XXXXX/payload` with the actual staging directory. This leaves an existing listener untouched.

## Earlier Windows preview and discovery changes in 0.6.1

The [versioned Windows installer](dist/0.6.1/PeopleCounter-0.6.1-win-x64.exe) launches its own executable directly and creates versioned Start menu and desktop shortcuts. Prior releases could share a shortcut. The old unversioned setup is preserved in dist/0.1.0. A build badge identifies the active window. Windows desktop sessions require a working embedded preview. The packaged engine redirects direct launches to Electron. Workers reject a missing private display before opening video. The legacy OpenCV dashboard layout remains available to the source CLI and Linux package.

Windows lists input names and available device metadata using DirectShow, Media Foundation and present video interfaces. [Discovery notes](INSTALL.md#windows-quick-check) explain why driver counts can differ. Each feed has a preview above the controls and a separate stop action. HTML text overlays remain at interface resolution. See [two simulated feeds](dist/0.6.1/Two-camera-demo.png) and [three simulated feeds](dist/0.6.1/Three-camera-demo.png).

- 172 Python tests and 23 Node tests passed. Tests used simulated Windows metadata, stubbed Electron and OS calls, and the real project launcher code. Separate WebKit checks selected two and three mock devices and verified the ordering, labels, controls, diagnostics and version. The three-tile check exercised hiding labels and expanding and restoring the video. A private Python-to-Node check on macOS received 12 synthetic frames, overlays, and a drawing command.
- With external IP blocked and telemetry declined, `verify_workers.py` ran three concurrent OpenVINO workers on generated clips of the existing public control image. Each delivered 47 previews at the checkpoint. The invalid fourth input failed independently. The primary (In, Out) totals were (1, 0), (0, 1), (0, 1). The sqlite histories matched after restart. These are controlled video tests. No physical camera was opened.
- The [package digests](dist/0.6.1/SHA256SUMS), Windows NSIS header and 2,076 staged Windows files, Debian archive and 2,598 Mac manifest entries passed inspection. The outer Mac signature and the replacement and CPU test on a disposable 0.6.0 copy passed. The previously documented individual Mac library signature warning remains. No new software or model was downloaded.
- Remaining checks include first run on Windows, three real input names, driver index stability when USB devices are reconnected, confirmation of one window for all feeds, label clarity at different display scales and sustained simultaneous capture. Linux execution and the complete native upgrade flow still require validation. These are private test packages.

## Desktop changes in 0.6.0

Windows now uses [Electron 45.8.2](https://github.com/electron/electron/releases/tag/v45.8.2) with a packaged application under resources/app, isolated preload and renderer sandbox. No npm install is required. The main process launches the packaged Python engine without a console and opens its window after the child confirms loopback binding. Camera tiles and pointer commands use inherited pipes. The Mac window uses a private socket for the same frame protocol. No endpoint returns camera images. Only local controls, device metadata and counts are available over loopback. The app still assumes a trusted computer and local account.

The dashboard separates current video devices from saved profiles. Metadata enumeration does not open streams. Windows uses DirectShow, Apple Silicon uses AVFoundation and Linux reads primary V4L2 nodes from sysfs. The booth database stores a hashed OS ID and a label. OS identifiers can change with ports and drivers or be reused. Recheck physical assignments before a show. Existing profiles and single-camera locations originally used numeric indexes. Neither discovery nor the count history establishes that a specific webcam remained at a given mount.

Updates are [offline and user initiated](INSTALL.md#offline-updates). The Windows host can run a newer versioned NSIS file after hash checks and native confirmation. The Mac helper verifies the release ZIP and exchanges the app with its replacement, retaining a backup. The backend refuses update shutdown if a session or schedule is active. Before an online updater, add publisher signing, trusted version metadata with downgrade protection, a managed release source, interrupted-install recovery and tested data migration. No publisher identity or service was created.

## Checks on the 0.6.0 packages

- 166 Python tests and 21 Node tests passed. They cover the new HTTP routes, stable profile selection after device reordering, device loss, independent startup failures, the private frame protocol, update archives, installer checksums and version checks. The host, origin, cross-site and preflight checks cover camera and update routes.
- A local WebKit harness presented three simulated devices. Selecting only two identical USB device names produced [two simulated preview tiles](dist/0.6.0/Camera-monitor-simulation.png). Separately, the Python-to-Node test received 12 synthetic JPEG frames with labels, sent a drawing command and stopped on pipe closure. This test ran without Electron or camera access.
- The native Mac camera picker showed two named OS sources and both stayed off. The native update dialog displayed version 0.6.0 and the Mac ZIP instructions. A packaged simulated session reported 2 in and 2 out with restart persistence. Scheduling, CSV, JSON and station simulation passed. The bundled CPU detector found one person at 0.815430 on the [public control photo](tests/PHOTO.md). This is a detection confidence on one image, not a measurement of counting accuracy. External IP was blocked and the telemetry policy returned DECLINED.
- The packaged Mac backend rejected update shutdown during an active demo and exited cleanly when idle. In a separate test the new helper was run against a disposable 0.5.0 app copy. It refused a simulated busy callback, exchanged the old and new app folders on an idle callback, kept the original launcher and passed the replacement app's CPU self-test. The 0.5.0 app itself has no update UI. Final file selection, user confirmation and Launch Services restart together still need a later real release test.
- [SHA-256 verification](dist/0.6.0/SHA256SUMS) passed. The NSIS header and 2,075 staged Windows files, Linux archive members and 2,597 Mac manifest entries passed offline inspection. Actual Windows installation, Electron rendering, device ordering, in-app upgrade and rollback, Linux execution and physical multi-camera performance remain unverified. No camera capture was used for these release checks.
- The outer ad hoc Mac signature passed verification. Individual verification of `libopenvino.2651.dylib` still reports an invalid signature. The copy matches the original OpenVINO distribution RECORD hash. Resolve this with the vendor before signing and distributing a Mac release.

### Repeat the local checks

Use the approved local Python and Node runtimes from the project root. Use a temporary project HOME and TMPDIR. Restrict external IP, allow only loopback and quit any running copy before the integration checks. The packaged update replacement check also requires the original local 0.6.8 ZIP and its checksum file.

```sh
.venv-mac-retry/bin/python -B -m unittest discover -s tests
node --test tests/*.cjs
node desktop/verify_pipe.cjs .venv-mac-retry/bin/python
.venv-mac-retry/bin/python -B desktop/verify_releases.py
bundle="dist/0.6.9/People Counter.app/Contents"
.venv-mac-retry/bin/python -B desktop/verify_launch.py "$bundle/MacOS/PeopleCounter"
"$bundle/Resources/engine/bin/python3.12" -I -S -B desktop/verify_mac_update.py
"$bundle/Resources/engine/bin/python3.12" -I -S -B desktop/verify_update_stop.py
"$bundle/Resources/engine/bin/python3.12" -I -S -B desktop/verify_photo.py
```

## Components

- Windows x64 uses the [CPython 3.11.9 embeddable distribution](https://www.python.org/downloads/release/python-3119/). The download digest was taken from the [Python.org Sigstore metadata](https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip.sigstore). Only the digest was compared. The existing NSIS 3.13 compiler made the [per-user installer](desktop/setup.nsi). Its bootstrap is PE32 and the Python runtime is x64. Setup adds a Start menu entry and an uninstaller with a file-by-file removal list.
- Ubuntu amd64 uses [Astral python-build-standalone](https://github.com/astral-sh/python-build-standalone/releases/tag/20261215) CPython 3.11.18, x86_64-unknown-linux-gnu, stripped install-only. The digest came from the release asset metadata. Only the interpreter, required runtime libraries and standard library subset are staged. The [Debian format](https://manpages.debian.org/bookworm/dpkg-dev/deb.5.en.html) archive installs under /opt/people-counter with a desktop entry under /usr/share/applications.
- Windows and Linux use the unmodified [production pins](requirements.txt). The ten wheel selections include two platform-independent wheels shared by both systems. SHA-256 digests came from the release metadata on official PyPI. No other wheels or runtime packages were installed. The build preserves module licenses and notices and supplies the Apache 2.0 license text for the model.
- The Mac test uses the existing local Python 3.12.14 executable and standard library subset plus the five installed distributions in .venv-mac-retry. OpenVINO is 2026.5.1 on this Mac only. The builder checks the installed file hashes against RECORD before copying them. It excludes the managed site-packages tree. The macOS bundle has an ad hoc signature, an Apple Silicon launcher, and an [Apple camera usage description](https://developer.apple.com/documentation/bundleresources/information-property-list/nscamerausagedescription). Its individual OpenVINO core library still reports an invalid upstream signature. Outer bundle verification alone does not establish trust in a nested library.
- Every build verifies the existing Intel person-detection-retail-0013 FP16 model with SHA-384 before staging. No experimental model, external checkout, user configuration, histories, camera recordings or benchmark data is included. The project module list and resources are explicit. The application carries an opt-out for the pinned OpenVINO telemetry checker. It is applied in the entry point and in spawned workers without changing the user's Intel preferences. An OS network sandbox is separately required for isolated testing.

## Earlier changes and checks in 0.5.0

[Camera quality and openings](INSTALL.md#camera-quality-and-openings) cover capture requests and native input tiling, telemetry-free measurements, and directed opening lines. The per-device settings and opening IDs use additive SQLite tables. The protected /quality command requires same-origin JSON. The browser receives input dimensions and processing rate without live frames. Production pins and the model are unchanged.

155 tests passed. A local WebKit harness tested a third stopped slot, saving the 4K request, entering opening editing and the alignment and report forms. [Offline results](benchmark/excon/RESOLUTION.md) include the earlier EXCON videos and controlled comparisons. The extracted Mac app passed the packaged CPU and public photo controls with telemetry declined. Its native demo-only window started, counted, entered line drawing mode, stopped and quit. The Windows NSIS header and 1,998 staged files, Linux archive members and 2,595 Mac archive entries passed verification. See [local digests](dist/0.5.0/SHA256SUMS). Native Windows and Linux tests, camera negotiation, USB load, the physical booth layout and the existing Mac nested signature warning remain open.

## Changes and checks in 0.4.0

The [interactive setup guide](INSTALL.md#align-two-cameras) covers matched floor corners, projected areas, automatic hours and local reports. The alignment profile, stable shared IDs, per-minute aggregates and saved schedules use additive SQLite tables. Schedule activation is memory-only. The three new POST routes use the same strict loopback JSON checks. The Mac page can request a user-confirmed CSV or JSON save through a main-frame-only handler. The page has no path selector or arbitrary file read access. No new dependencies or production pin changes were required.

141 tests passed. The loopback matrix includes /report, /schedule and /alignment. A separate WebKit check exercised the forms and SVG drawing using simulated corner input. `verify_alignment.py` ran two local CAVIAR views with network denied, followed by `verify_workers.py` with two generated videos and an invalid third source. The Mac worker self-test and positive photo control passed with telemetry declined. The bundled launcher using a temporary project home passed synthetic preview, restart, scheduled demo and report checks. `verify_installers.py` checked the NSIS header and 1,997 staged files, the Debian members and the Mac archive with 2,594 manifest entries. The three digests are in [SHA256SUMS](dist/0.4.0/SHA256SUMS). Native Windows and Linux installation and physical camera checks remain outstanding. Preserve the earlier Mac signature warning below.

## Preview changes in 0.3.0

The Mac preview height limit increased from 48% to 67% of the main window and individual feeds can expand to fill it. The private frame message carries the name, session totals, label position and color for each area alongside its matching JPEG. Mac draws the labels using AppKit. The other desktop previews use OpenCV. This leaves input resolution, saved layouts and detection thresholds unchanged. The preview toggle only changes rendering.

A camera-disabled Mac UI check verified editing from the expanded view, returning with Escape and Show controls, and concurrent spot labels. The two-file worker test checked label metadata against the separate primary and secondary counts. Check the portable rendering on the target desktops and actual camera hardware before distribution.

## Continuous local monitoring

The Mac launcher waits for its own child to bind 127.0.0.1 before navigating. The main frame accepts only the two local dashboard views. The [App Transport Security exception](https://developer.apple.com/documentation/bundleresources/information-property-list/nsapptransportsecurity/nsallowslocalnetworking) is confined to 127.0.0.1. The camera views are native image tiles, outside WebKit. An inherited unnamed Unix socket carries transient JPEGs and mouse or key events. Only the latest pending preview per feed is retained in the display queue. The native view blanks stale frames. The private connection closing stops the child. HTTP serves no frame endpoint. The new /edit command requires the same host, origin and JSON protections as other writes, plus the current feed and session IDs. The database stores layouts, names and counts. The local dashboard still assumes a trusted user and host. It has no remote authentication.

On Mac, use the app executable with `--demo-only` for a separate camera-disabled in-memory demo on 127.0.0.1 port 8767. The default version uses 8766. Use `--no-browser` to test the background engine with separate OpenCV windows. The camera-free test and normal app should be launched separately to avoid confusion. For UI tests restrict off-machine IP traffic while allowing local macOS process communication. A sandbox denying all socket types also disrupts WebKit.

The project test suite passed 126 checks. It covers cross-origin attempts against /edit, session isolation, invalid polygons, boundary jitter, independent counting and persistence. Two concurrent generated inputs delivered 47 preview frames each at the verification checkpoint in `verify_workers.py`. An invalid third source failed independently. The release Mac app displayed both inputs during an additional manual UI check with `desktop/verify_monitors.py` and a project-local bundle path. This helper temporarily generates two clips from the existing public test image and deletes them on exit. Start each file in the test window, add a spot, check its graph, stop one and quit. The source image does not establish crowded-scene accuracy. Physical cameras and native Windows and Linux execution remain open checks.

## Offline assembly

Only the optional fetch step accesses the network. It reads the locked archive URLs and verifies SHA-256. This project's cache under .local/packaging/downloads already contains the approved files. The project-local builder uses Python 3.12, the existing NSIS makensis for Windows, the standard library for the DEB and Xcode command line tools for the Mac. The Windows builder additionally needs the runtime ZIP and SHASUMS256.txt from the [locked Electron release](SOURCES.md#windows-desktop-shell-and-connected-cameras-in-060) under `.local/packaging/electron`. The default destination is `dist/0.6.1`. Use an empty destination for new artifacts. The builder refuses to overwrite existing installers.

```sh
# Only when acquiring approved build inputs
.venv-mac-retry/bin/python -B desktop/fetch.py

# Offline build on this machine
.venv-mac-retry/bin/python -B build_installers.py windows
.venv-mac-retry/bin/python -B build_installers.py linux
.venv-mac-retry/bin/python -B build_installers.py mac
```

The builder prints each staging directory. Run `python -B verify_installers.py build/windows-XXXX/payload` with the printed Windows path to verify the staged Windows payload and the actual Linux and Mac archives. Use the same project Python as the builder. The verifier compares the two x64 package trees to the locked wheels and checks the embedded application code, model and dashboard. The NSIS output itself is checked for file format and checksum. Extracting and verifying the installed Windows payload remains a native test. Each installer has its own .sha256 sidecar. Checksums provide integrity checks and are not publisher signatures.

## Native tests still required

1. Test installation, first launch, shutdown, reinstall and removal on clean Windows 11 x64 and Ubuntu 22.04 x86-64 desktops without Python. Verify dependencies, folder permissions, in-app Windows previews, Linux browser startup, paths with spaces, camera denial, device loss, permissions and session restoration. Confirm the macOS Finder and permissions flow on an independent Apple Silicon Mac. Test real workloads on each platform before making performance claims.
2. In a network-denied test environment, run the installed self-test. On Windows use the installed engine/python.exe with arguments `-I -S -B -X utf8 app/entry.py --self-test` from the installed directory. On Linux run `/opt/people-counter/PeopleCounter --self-test`. On Mac pass `--self-test` to the app's Contents/MacOS/PeopleCounter launcher. The synthetic CPU check invokes a child process. It never opens a camera.
3. For Mac project-local checks use the extracted bundle's Resources/engine/bin/python3.12 with `-I -S -B desktop/verify_photo.py` in a network-denied environment. To test a temporary simulated preview, run `python -B desktop/verify_launch.py "path/to/People Counter.app/Contents/MacOS/PeopleCounter"` with only loopback permitted. Both tools require a build inside the project. The launch check uses a temporary project home. Run the full suite with `python -B -m unittest discover -s tests`, permitting ephemeral loopback only.
4. Resolve the Mac library signature issue with the vendor and use a current, independently verifiable redistributable Python runtime for future Mac releases. Update and revalidate the Windows embedded runtime for security maintenance before public use. Review all transitive licenses, Qt and FFmpeg redistribution obligations, model attribution and source materials, and produce a complete software bill of materials. Review the privacy and retention policy.
5. External distribution needs separate approval, platform signing and notarization where applicable, verification of final artifacts on clean machines and fresh digests. No publishing, public dashboard, remote preview or automatic updater has been configured.
