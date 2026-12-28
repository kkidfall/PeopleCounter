# Desktop test builds

**0.9.17** · [Daily startup, tradeshow enrollment, staff and visitor checks, floor plan and installation](STUDIO.md). Published to the public update feed as v0.9.17. Face comparison is off by default and available only in supervised Windows and Mac desktop tests.

## Public release 0.9.17: counts, cameras and alerts in GameReady

[Downloads](https://github.com/kkidfall/PeopleCounter/releases/tag/v0.9.17). The links below are local build paths.

[Windows installer](dist/0.9.17/PeopleCounter-0.9.17-win-x64.exe) · [Windows offline check kit](dist/0.9.17/PeopleCounter-0.9.17-windows-check.zip) · [Apple silicon ZIP](dist/0.9.17/PeopleCounter-macOS-arm64.zip) · [Ubuntu x64](dist/0.9.17/people-counter_0.9.17_amd64.deb) · [Checksums](dist/0.9.17/SHA256SUMS)

- **GameReady.** Optional and off until a pairing code is entered. Sends today's counts, camera status and alerts. Camera stills are a second switch, off by default, and are sent only while someone has the cameras open. See [GameReady](STUDIO.md#gameready) for what is sent.
- **One camera failing no longer stops the rest.** Daily startup waits at most 25 seconds for a missing camera, counts with the others and lets it rejoin by itself.
- **Movement check at every start.** A camera that has moved since setup is left out and named. An uncertain one keeps counting with a warning. Cameras set up in an earlier version save their view at the first start and are not checked until the next.
- **One main number** above every page, with where it comes from.
- **Automatic daily backup** to a chosen folder or USB stick. Off until a folder is chosen.
- **Problem report** without pictures, face data, counts or names.
- **Sleep and closing.** The computer is asked to stay awake while counting. The Windows window hides at once on close and a stuck engine is ended. Engine, worker and window failures are logged.
- **Retry lost USB** is now on unless it was turned off.
- 580 Python and 61 JavaScript tests passed before packaging, and `verify_booth.py`, `verify_worker_recovery.py`, `verify_viewcheck.py`, `verify_daily_feeds.py`, `verify_object_map.py` and `verify_quality.py` pass. The GameReady sender was run against the real receiving code and a disposable database. It has not been run from a packaged app against the live service. Phone alerts also need a GameReady Check-in version that is not released yet. Native Windows execution and Linux installation are untested, and none of this has been tried on real booth cameras by the developer. These builds lack production signing and notarization. Published as v0.9.17 on 2026-12-27. Packaged documents still describe it as a local preview.

## Public release 0.9.16: matching that accepts imprecise clicks

[Downloads](https://github.com/kkidfall/PeopleCounter/releases/tag/v0.9.16). The links below are local build paths.

[Windows installer](dist/0.9.16/PeopleCounter-0.9.16-win-x64.exe) · [Windows offline check kit](dist/0.9.16/PeopleCounter-0.9.16-windows-check.zip) · [Apple silicon ZIP](dist/0.9.16/PeopleCounter-macOS-arm64.zip) · [Ubuntu x64](dist/0.9.16/people-counter_0.9.16_amd64.deb) · [Checksums](dist/0.9.16/SHA256SUMS)

- **A click that does not line up no longer blocks saving.** Among nine or more details it is named and left out, up to a quarter of them, and the rest are saved under one numbering. With fewer the app asks for one more detail and nothing has to be undone. In 0.9.15 the only way forward was to undo back to that point, which removed every later point too.
- **Details close together in one view.** Two details within 10 px in one preview and apart in the other were refused with a request to spread the points out. That is an ordinary sight for details at different depths and is now accepted. Only the same place in both views is refused.
- Simulation, 60 scenes each with ideal cameras: with 6 px click error and 10 details, 47 were accepted before and 60 now. With 8 px and 10 details, 36 before and 59 now. With 8 px and exactly 8 details, 39 before and 43 now, the rest asking for a ninth. Clicks that were blocked before are now accepted, so their lines are looser. The wizard says the match is loose when the largest gap is over 13 px. Lens bending of up to about 100 px at the side edge changed acceptance little.
- **Wizard.** Counting up to eight details shows as progress and no longer in the warning colour. The camera rows say which point to click until enough details agree. They used to say more points were optional while the message asked for more.
- **Windows window.** A failure message now appears on the window, with its reason, and cannot sit hidden behind it. Closing the window again, 3 seconds or more after a stop that has not finished, ends the app. **Quit** closes the window when the counter no longer answers. The page explains a lost link in plain words.
- **Engine.** A camera picture is never sent with labels the window refuses: more than 12, over 32,768 bytes, or values that are not valid JSON. The picture goes without labels.
- Reported on 0.9.15: during **Match points** on Windows the window showed that the counter was unavailable and could not be quit. The cause on that PC is not known. The same engine driven through the window's private channel on a Mac ran matching, saving, plan placement, counting and quit without failing.
- 504 Python and 53 JavaScript tests passed before packaging, and `verify_objects.py`, `verify_object_map.py` and `verify_booth.py` pass. The window changes are covered only by tests with a stand-in for Electron. Native Windows execution and Linux installation are untested, and matching by objects has not been tried on real cameras by the developer. These builds lack production signing and notarization. Published as v0.9.16 on 2026-12-25. Packaged documents still describe it as a local preview.

## Public release 0.9.15: match cameras by any objects

[Downloads](https://github.com/kkidfall/PeopleCounter/releases/tag/v0.9.15). The links below are local build paths.

[Windows installer](dist/0.9.15/PeopleCounter-0.9.15-win-x64.exe) · [Windows offline check kit](dist/0.9.15/PeopleCounter-0.9.15-windows-check.zip) · [Apple silicon ZIP](dist/0.9.15/PeopleCounter-macOS-arm64.zip) · [Ubuntu x64](dist/0.9.15/people-counter_0.9.15_amd64.deb) · [Checksums](dist/0.9.15/SHA256SUMS)

- **Match points** takes up to 16 numbered details on any fixed objects. Details at different depths (8 or more) match the pair by objects, with no shared surface. Details on one flat surface keep the earlier 3 to 5 point mapping. Five points that do not share a surface now ask for more instead of reporting that they disagree.
- **Test a detail** draws the line in the other view along which a clicked detail must lie. A click that does not line up with the rest is named.
- **Combined total.** Pairs matched by objects merge a person seen by both cameras by following the top of their box along those lines for up to 1.6 seconds. These pairs cannot project drawings.
- Checks: 23 new tests in `tests/test_sightline.py`. `python verify_objects.py` runs two file workers drawn from one imaginary room, matches them with ten clicked details and expects one entry and one exit from two cameras' four crossings. In that scene the walker moves parallel to the line between the cameras, so it proves the plumbing, not the ability to tell people apart; the unit tests cover that with simulated geometry. Not tried on real cameras.
- Simulation with 3 px click error: a head sits about 5 px from its line with 8 details and 3 px with 12 (960 × 540 preview). On public two-view clips fitted from detections, the same person followed for 0.6 s stayed within 12 px 98% of the time.
- **Event plan.** A pair matched by objects is placed on the plan by marking 4 or more of its numbered details there (**Place on plan**). The app works out where the two cameras sit, locates each head both cameras see and drops it onto the plan. Nothing at ground level is used. The lens length is chosen by how well the marked details fit, and cameras are assumed to be mounted roughly level. A person only one camera sees is placed where its line of sight meets head height, learned from heads both cameras see and stored in `head_levels`. A line of sight flatter than 1 in 6 (1 in 8 for a person just measured by both) is not used.
- Checks: 26 new tests in `tests/test_placement.py`. `python verify_object_map.py` runs two file workers, matches them with ten details, marks six on a 4 × 5.6 m plan and expects one entry and one exit. In that run the walker was placed within 6 cm along a 1.8 m path. Not tried on real cameras.
- Simulation (2 px detail clicks, 8 cm plan clicks, 5 px head jitter, cameras tilted 3 to 4 degrees, up to four people): typical position error 7 to 12 cm with 8 to 12 matched details and 4 to 8 on the plan. 3 to 9% of positions were more than 50 cm out, mostly two people paired with each other before the head level was learned. One camera alone, strangers of varied height: 2.4 m mounts placed about two thirds of sightings (the rest were beyond reach) at 30 cm typical and 70 cm for the worst tenth; 3 m mounts placed all at 19 cm typical; 1.5 m mounts placed 4%.
- **Head height keeps learning.** The usual head height is the commonest one among up to 900 recent clear sightings. Every head with a single possible partner counts toward it, including one outside the range accepted so far, so a child walking through first or a wrong saved value is replaced within a second or two of other people being seen. Before this, a wrong first value rejected everyone else and could never change. A head counts as the same person from 70 cm above the usual height to 75 cm below it.
- **Browser walkthrough.** With two generated camera files and the real detector, the plan steps were clicked through in a browser: mark, skip and undo details, a deliberately wrong mark (refused with its distance, now shown beside the buttons as well as in the message bar), **Place cameras**, **Start map counting**, the Coverage layer and the pair's coverage line. The walker's dot followed the true path within about 6 cm and two passes through the booth gave two entries and two exits. The camera preview windows, which show the saved numbers during marking, were not looked at in this run; unit tests cover what they are sent.
- **Updating with daily startup approved.** The approval is a fingerprint of the saved plan, and this version adds an empty list of object placements to every plan. The first build's packaged upgrade rehearsal failed on exactly that: at the next shift 0.9.15 would have reported a changed setup and switched daily startup off. A plan with no object placements is now fingerprinted as before, so an approval from 0.9.14 stays valid. Placing a pair by objects changes the fingerprint like any other setup change. The rehearsal now allows that one plan addition and nothing else. Cameras placed by objects also carry the map identity that daily startup and the observer check read; without it both would have stopped with an internal error once a pair was placed.
- 499 Python and 51 JavaScript tests passed before packaging. The build command repeats both suites and its package, upgrade, shift and worker checks before the checkpoint commit, whose message holds the four SHA-256 values. Matching by objects and the plan placement have not been tried on real cameras. Native Windows execution and Linux installation are untested. These builds lack production signing and notarization. Published as v0.9.15 on 2026-12-25. Packaged documents still describe it as a local preview.

## Public release 0.9.14

[Downloads](https://github.com/kkidfall/PeopleCounter/releases/tag/v0.9.14). The links below are local build paths.

[Windows installer](dist/0.9.14/PeopleCounter-0.9.14-win-x64.exe) · [Windows offline check kit](dist/0.9.14/PeopleCounter-0.9.14-windows-check.zip) · [Apple silicon ZIP](dist/0.9.14/PeopleCounter-macOS-arm64.zip) · [Ubuntu x64](dist/0.9.14/people-counter_0.9.14_amd64.deb) · [Checksums](dist/0.9.14/SHA256SUMS)

- **Standing on the booth line.** The floor map keeps about two seconds of each person's distance from the edge. A side change that only flickers across the line is held until a clear step. In seeded simulations of one person on the line with 8 cm position noise, false crossings fell from 12.3 to 0.10 per minute with one camera and from 11.5 to zero with two. With 12 cm noise one camera still produced 12.3 per minute, down from 32. Simulated walk-throughs counted the same with the guard on and off. On the recorded corridor pair and partial-overlap tradeshow replay, matched crossings went from 300 to 298 of 334 and event F1 from 89.4% to about 89.1%. Real camera position noise is unmeasured. The observer comparison still labels the current tracker 0.9.12.
- **Unexpected errors.** An internal error in one camera's data ends that camera with **Failed: internal error** and the others keep running. A background step that fails is skipped and retried. One that fails on every attempt for 10 seconds stops the app as before. Errors go to a bounded `engine.log` in the data folder with the time, step, message and code locations. No screen reports that an entry was written.
- **Daily startup.** Staff matching that times out within a minute before the scheduled close is treated as the normal close and keeps the approval. Earlier stops still disable daily startup.
- 445 Python and 48 JavaScript tests passed before packaging. The build command repeats both suites and its package, upgrade, shift and worker checks before the checkpoint commit, whose message holds the four SHA-256 values. Native Windows execution, Linux installation, real cameras and a real clock adjustment at closing are untested. These builds lack production signing and notarization. Published as v0.9.14 on 2026-12-25 at the owner's decision, ahead of the 1.0.0 review. Packaged documents still describe it as a local preview.

## Local rehearsal build 0.9.13

[Windows installer](dist/0.9.13/PeopleCounter-0.9.13-win-x64.exe) · [Windows offline check kit](dist/0.9.13/PeopleCounter-0.9.13-windows-check.zip) · [Apple silicon ZIP](dist/0.9.13/PeopleCounter-macOS-arm64.zip) · [Ubuntu x64](dist/0.9.13/people-counter_0.9.13_amd64.deb) · [Checksums](dist/0.9.13/SHA256SUMS)

[Setup guide preview with simulated cameras](dist/0.9.13/Setup-guide-demo.png) · [Build checkpoints and retention](LOCAL-BUILDS.md) · [Remaining rehearsal and score sheet](REHEARSAL.md)

- The six-step **Setup guide** opens the matching camera, event, floor and observer controls. Directional warnings distinguish below 80% from below 85%. The detector thresholds and 0.9.12 tracking algorithms are unchanged. The [previous results](benchmark/SPATIAL.md) are development measurements. This build adds no new accuracy claim.
- Reconnect attempts are bounded even when a worker cannot start. A busy worker has a per-tick message limit. Losing a mapped view during manually activated automatic staff exclusion pauses the map and clears working samples. Workers and the coordinator explicitly overwrite additional temporary feature arrays. This does not guarantee complete erasure of every intermediate memory copy.
- Local Git checkpoint `0eac51e` contains the source used for these packages and the four SHA-256 values in its commit message. The verified build retired the older 0.9.11 packages and 0.9.12 staging after saving the checkpoint. The public build, benchmark dependency and previous preview remain. Historical entries below may reference retired installers. Earlier checksums and example reports are retained.
- Final test run passed 421 Python and 48 JavaScript tests. The packaged Mac engine passed a 150-test subset. A 20-step WebKit walkthrough used the staged Windows interface with simulated inputs. The simulated Windows pipe checks received 12 labeled frames per run. Native Windows execution and Linux installation are pending.
- The Mac archive and 118 individual native signatures passed local verification. A disposable 0.9.12 to 0.9.13 upgrade and reopen preserved history, the map, corrections, heat data and generated approvals. Busy update refusal and idle handoff passed. Local update tests used release files as fixtures. The packaged model returned 0.81543 on the existing public positive control.
- A 186.27-second run with three generated camera files and the real CPU detector counted 14 expected entries, 14 exits and 14 completed visits. The median was 9.4 aligned updates per second and no crossings were recorded as dropped. The inputs repeated the same image at known offsets. This cannot measure real-world crowd accuracy. A separate worker crash and manual restart kept both other sessions running. A separate simulation exited during an SQLite write and preserved three committed entries and exits on two reopens.
- Accelerated tests simulated eight and twelve hours and three scheduled show days. The scheduled simulation used one generated enrollment and one approval with mock storage. It recorded 64 visitor entries and exits and 32 staff entries and exits each day. No real staff recognition or sustained USB trial took place.
- Retirement tests used disposable copies of three Mac versions and the Windows staging tree with a mock uninstaller. Extra files prevented removal. No installed app outside the project was changed. Tested offline with external IP denied and loopback available. No new software, camera capture or public release.

## Local rehearsal build 0.9.12

[Windows installer](dist/0.9.12/PeopleCounter-0.9.12-win-x64.exe) · [Windows offline check kit](dist/0.9.12/PeopleCounter-0.9.12-windows-check.zip) · [Apple silicon ZIP](dist/0.9.12/PeopleCounter-macOS-arm64.zip) · [Ubuntu x64](dist/0.9.12/people-counter_0.9.12_amd64.deb) · [Checksums](dist/0.9.12/SHA256SUMS)

[Calibration and obstruction results](benchmark/SPATIAL.md) · [Review crossings on the same footage](benchmark/excon/floor-912-review.html) · [Compare heatmaps](dist/0.9.12/Heatmap-comparison.html) · [Simulated alignment](dist/0.9.12/Floor-alignment-demo.png)

- The floor map can make small, temporary position corrections in shared areas and reconnect eligible anonymous tracks after gaps of up to three seconds. The overlap check compares the current tracker with standard 0.9.11. Smooth areas is the default heatmap display. Recorded cells still shows the underlying measurements.
- On the same real corridor pair and partial-overlap tradeshow simulation, standard F1 rose from 86.9% to 89.4%. Optional visitor-only recovery rose from 87.7% to 90.2%. Entry and exit totals moved farther from the reference split. Longer reconnection worked on controlled synthetic paths. There was no measurable crossing benefit from the longer timeout alone on the replay. Validation against independent observers on the installed cameras is pending.
- 407 Python and 45 JavaScript tests passed. The packaged Mac engine passed a 130-test subset. Both packaged tracker versions reproduced the main crossing logs. The 20-step offline WebKit rehearsal used the staged Windows interface and simulated desktop and camera inputs. Two simulated 12 cm discrepancies produced 6 cm adjustments. Heatmap switching, keyboard inspection, comparisons, playback and the local EXCON video review passed.
- The offline Mac upgrade from 0.9.11 preserved the test history, map, corrections, heat and simulated approvals. The packaged CPU test scored 0.81543 on the public person photo. Three synthetic file workers and simulated shifts passed with telemetry declined. All four SHA-256 checks, Windows installer header and 2,096 staged files, 2,101 check kit entries, Debian archive and modes, 2,618 Mac ZIP files, clean Mac bundle and 118 individual signatures passed. These local builds lack production signing and notarization. Native Windows and Linux installation and real cameras remain untested. No release was published.

## Local rehearsal build 0.9.11

[Windows installer](dist/0.9.11/PeopleCounter-0.9.11-win-x64.exe) · [Windows offline check kit](dist/0.9.11/PeopleCounter-0.9.11-windows-check.zip) · [Apple silicon ZIP](dist/0.9.11/PeopleCounter-macOS-arm64.zip) · [Ubuntu x64](dist/0.9.11/people-counter_0.9.11_amd64.deb) · [Checksums](dist/0.9.11/SHA256SUMS)

[Camera timing and accuracy report](benchmark/SYNC.md) · [Local comparison video](benchmark/excon/floor-911-review.html) · [Simulated timing display](dist/0.9.11/Camera-timing-demo.png)

- **Synchronization**. Floor plan → Camera timing shows the gap between camera reads before and after matching projected observations. The tracker can confirm a corroborated crossing earlier, estimate the minute of a delayed crossing and reset a disputed change of side after an occlusion. Registration and local read times still require a walk test. The Previous row uses the 0.9.10 standard tracker with the same paired samples.
- **Accuracy**. Pooling the real shopping corridor pair and the partial-overlap tradeshow simulation, standard event F1 rose from 85.7% to 86.9%. Optional manual recovery went from 86.5% to 87.7%. In the eight separate delay trials event F1 rose from 80.4% to 84.1%, while confirmation F1 moved from 80.4% to 80.3%. Two delay conditions got worse on event time. No human-reviewed ground truth or real three-camera booth validation.
- **Offline checks**. 393 Python and 42 Node tests passed. The packaged Mac engine passed 116 tests covering the floor map, timing and event history. A 20-step WebKit rehearsal used the staged Windows interface with mocked devices and bridge. The timing display flagged 190 ms skew and reduced a simulated 250 ms gap to zero for 80 updates. The EXCON comparison played the original video at the selected frame. Both packaged trackers reproduced all main crossing logs.
- **Local builds**. An offline Mac upgrade and reopen preserved approvals, maps, counts, corrections, saved heat and simulated enrollment. The packaged CPU test scored 0.81543 on the approved public photo. Three file workers and simulated shifts passed with telemetry declined. All four SHA-256 checks, the Windows installer header, 2,095 staging files, 2,100 check kit entries, Debian contents and modes, and 2,617 Mac ZIP files passed. Native macOS services verified the clean bundle and all 118 native signatures. FinderInfo metadata on the extracted Documents copy prevented strict verification there. Ordinary deep verification passed. Distribution signing, notarization and Windows and Linux installation tests are still pending. Nothing published.

## Local rehearsal build 0.9.10

[Windows installer](dist/0.9.10/PeopleCounter-0.9.10-win-x64.exe) · [Windows offline check kit](dist/0.9.10/PeopleCounter-0.9.10-windows-check.zip) · [Apple silicon ZIP](dist/0.9.10/PeopleCounter-macOS-arm64.zip) · [Ubuntu x64](dist/0.9.10/people-counter_0.9.10_amd64.deb) · [Checksums](dist/0.9.10/SHA256SUMS)

[Group and overlap results](benchmark/GROUPS.md) · [Compare crossing times on local video](benchmark/excon/floor-910-review.html) · [Check camera timing](STUDIO.md#check-camera-timing)

- The calibrated floor map can establish a short approach in a group and wait for a clearer crossing when a walker skims the edge. It discards a disputed crossing after a long gap in traffic. A narrow check for repeated crossings from different views runs when automatic staff matching is off. The observer comparison uses 0.9.9 as the previous standard tracker. Recheck the setup after upgrading.
- On the same cached detections from two real cameras, standard F1 rose from 84.8% to 86.2%. With optional recovery it rose from 86.0% to 87.4%. Repeated group marks improved from 57/60 to 59/60 with either setting. Removing just the repeat check restored two extra predictions. The trade show partial-overlap simulation improved from 79.6% to 84.6%, including a gain from 90.8% to 94.2% in its two crowded aisles. Earlier matches were retained across the tested sampling rates and timing trials. The visual estimates were used during development and lack independent human review.
- 380 Python and 42 Node tests passed. The packaged Mac engine passed 103 Python tests. Both packaged Mac versions reproduced every event row in the main comparisons. WebKit played the local review video and sought to frame 151. A 20-step WebKit rehearsal tested the staged Windows interface on the Mac with a simulated bridge and generated data.
- With external IP blocked and telemetry declined, packaged Mac inference on the public test photo scored 0.81543. Three file workers completed the restart diagnostic. A simulated 12-hour shift completed 144 visits, a simulated scheduled show ran three mornings, and a disposable 0.9.9 upgrade preserved history and approvals. No physical camera, live staff identification or real-time endurance test was used.
- All four SHA-256 checks passed. Verified Windows installer header, 2,095 staging files, 2,100 check ZIP entries, Debian contents and modes and 2,617 Mac ZIP files. The clean Mac archive extraction passed strict verification and 118 native signatures. The copy in Documents passed ordinary deep verification but failed strict verification with FinderInfo metadata present. Distribution signing, notarization, Windows and Linux installation tests and a synchronized three-camera booth test remain open. This preview is local only.

## Local rehearsal build 0.9.9

[Windows installer](dist/0.9.9/PeopleCounter-0.9.9-win-x64.exe) · [Windows offline check kit](dist/0.9.9/PeopleCounter-0.9.9-windows-check.zip) · [Apple silicon ZIP](dist/0.9.9/PeopleCounter-macOS-arm64.zip) · [Ubuntu x64](dist/0.9.9/people-counter_0.9.9_amd64.deb) · [Checksums](dist/0.9.9/SHA256SUMS)

[Heatmap overview](dist/0.9.9/Heatmaps-demo.png) · [Expanded dwell map](dist/0.9.9/Dwell-demo.png) · [Comparison](dist/0.9.9/Reports-demo.png) · [Station demo](dist/0.9.9/Stations-demo.png). All four screenshots use generated data in WebKit on the Mac. The Windows label comes from a simulated desktop connection.

### Changes

- **Reliability**. Standard Windows and Mac desktop launches can retry a failed engine once after it was ready. Windows also has a single display reload. A sustained loss of detail or contrast triggers a local camera warning. Check for darkness or a blocked lens. Previously approved schedules can resume on reopening within a shift. Manual groups need operator attention after restart.
- **Heatmaps**. The new tab shows foot traffic, total dwell, net movement and low activity over the same plan. Expand one, inspect individual cells, replay quarter hours or compare two days with a shared scale for each layer. Saved coverage masks keep the low-activity layer available after shutdown. Older records lack this coverage. Apparent coverage can include blind spots.
- **Events**. Compare days and events side by side. Local PDF reports run at closing or midnight, catch up after reopening and regenerate after corrections. A new compressed event copy includes map history and undoable corrections. Restore creates a separate event. The file is unencrypted. Keep it private. See [what transfers](STUDIO.md#reports-and-event-copies).
- **Stations**. Switch between this event, read-only local snapshots and two simulated stations. Check camera issues and quarter-hour traffic. Start, stop, disconnect and reconnect operate only on the simulations. No remote server, login, push alert, video or phone connection is active. [Remote design and remaining controls](REMOTE.md).
- **Overlap**. The camera health view now reports the median delay behind the newest input per camera. In a [fixed delay replay](benchmark/TIMING.md), holding the faster view helped in three conditions and hurt the fourth. With the front input 240 ms late, F1 fell from 84.7% to 77.8%. The standard tracker, detector, optional recovery and thresholds are unchanged. There is no automatic buffering. The original aligned CAVIAR result stayed at 84.8% event F1, including 57 of 60 repeated group marks. No independent human review or 95% claim.

### Local verification

- 372 Python tests and 42 Node tests passed. The packaged Mac engine reran 95 Python tests. A 20-step WebKit rehearsal used the staged Windows interface, simulated bridge and generated data. It exercised the heatmaps, day comparison, archived PDFs, local stations, simulated outage, snapshot import and an event backup round trip. Restoring as a separate event returned 288 in and 240 out across eight quarter hours. The save dialog was simulated.
- Inference ran with external IP blocked and telemetry declined. Three actual CPU OpenVINO workers on generated 960 × 540 files ran for 186.68 seconds, counted all 14 entries and 14 exits, and completed 14 visits with 3,500 merged observations, 281 uncertain, zero dropped and zero recovery additions. Median aligned map rate was 9.4 updates/s over 18 readings. After reopening, the saved history matched. The scheduled three-worker file test counted one entry and exit with 228 merged observations, 18 uncertain and none dropped, then paused the group at end of file.
- [Three concurrent 4K file workers](verify_4k_feeds.py) each processed 168 frames in both modes. At 12 fps input, median processed rates per camera were 10.6 fps Standard and 0.9 fps Native detail. Elapsed times were 15.9 and 191.9 seconds. The enlarged public-photo subject does not test real optical detail, USB throughput, remote streams or accuracy gains.
- The accelerated 12-hour visitor-only run recorded 144 entries, exits and completed visits across 48 slots. Two eight-hour controls recorded 96 entries and exits with matching off, then 64 visitor and 32 staff crossings in each direction with matching on. One simulated enrollment and one approval worked across three scheduled mornings. These used generated positions and textures. No actual 12-hour soak, biometric accuracy test or physical camera capture took place.
- The packaged Mac positive photo check scored 0.81543. The private preview simulation delivered 12 labeled frames. The packaged file diagnostic restarted one of three workers and saved four sessions. The disposable 0.9.8 upgrade preserved map history, corrections, check results and simulated enrollment. A show without approval remained unapproved.
- All four SHA-256 checks passed. Verified Windows installer header, 2,095 staging files and 2,100 check ZIP entries. Verified Debian contents and modes and 2,617 Mac ZIP files. A clean extraction passed strict bundle verification and all 118 native code signatures. The extracted Documents app passed ordinary deep verification but failed strict verification with FinderInfo metadata present. This is a development build. No distribution signing or notarization. Windows and Ubuntu installers have not been run.

### Before 1.0.0

Test the real Windows, Linux and Mac installs and upgrades on target hardware. Rehearse failures of a running engine, entire machine and power supply, actual USB reconnects, 8–12 hours of continuous operation, lighting and partial occlusions. Recheck staff over-exclusion separately with permission. Validate Open A and Open C on synchronized independent camera views with human-reviewed group, turn and opposing-direction counts. Remote access requires separate authorization, authentication, encrypted transport, auditing and deployment. No public update, live cameras, service, new download or install was used for this preview.

## Local rehearsal build 0.9.8

[Windows installer](dist/0.9.8/PeopleCounter-0.9.8-win-x64.exe) · [Windows offline check kit](dist/0.9.8/PeopleCounter-0.9.8-windows-check.zip) · [Apple silicon ZIP](dist/0.9.8/PeopleCounter-macOS-arm64.zip) · [Ubuntu x64](dist/0.9.8/people-counter_0.9.8_amd64.deb) · [Checksums](dist/0.9.8/SHA256SUMS)

- **Crowded crossings**. The map checks for entries close to a corner and abrupt track changes between cameras. It can keep someone moving past a stationary person separate using the recent positions from each view. The 70 cm passing case improved in a synthetic test. That change alone had no measurable effect on the recordings.
- **Floor plan → Camera timing** reports complete map updates per second, the rate within 150 ms and the 95th percentile spread over ten seconds. Cameras shows the contribution of each view. A larger gap cancels pending overlap recovery. Standard tracking continues. [Simulated 190 ms gap](dist/0.9.8/Timing-demo.png) · [Timing guide](STUDIO.md#check-camera-timing).
- **Validate your counts → Camera overlap** compares the current map, the previous standard tracker, individual camera estimates and the alternate recovery setting on the same visitor walk. Check summaries and exports now include the number of complete and late updates and the worst spread. A prior check is retained as history for a different setup.
- The [offline report](benchmark/CORNERS.md) shows the two real CAVIAR views improving from 83.4% to 84.8% event F1 with standard counting, and from 84.6% to 86.0% with optional recovery. The five new matches came from one crowded window. Group recall improved from 53 to 57 of 60 repeated marks. No previous match was lost across the tested update rates and tolerances, although 8, 9 and 10 updates/s added one extra each at ±0.8 s. The [EXCON delayed-view simulation](benchmark/excon/floor-98-review.html) improved from 87.4% to 87.8% with recovery on. Partial coverage stayed at 79.6%. These are development replays of visual estimates with no independent human review.

### Local verification

- 361 Python and 40 Node tests passed. The packaged Mac engine also passed 86 of those Python tests. The two packaged map trackers reproduced every CAVIAR and EXCON event row with recovery on and off. The EXCON review loaded local video and sought to frame 151. A 15-step WebKit rehearsal on the Mac used the staged Windows UI, a simulated bridge, three simulated feeds and simulated storage. A 190 ms delay displayed the expected warning and zero aligned updates/s. The simulated 98% floor coverage in the screenshot has no bearing on the physical booth.
- With external IP blocked and telemetry declined, verify_endurance.py ran three concurrent CPU OpenVINO workers for 186.1 s on temporary 960 × 540 files generated from the same public photo. The map recorded 14 in, 14 out, 14 complete visits, 3,464 merged observations, 286 uncertain, zero dropped by the tracker and no recovered additions. All three previews received over 2,050 frames. Across 18 ten-second readings the median was 9.3 aligned updates/s. Reopening the temporary database reproduced the history with no active feeds. These are repeated generated visits.
- The scheduled file test started all three workers on reopen, counted one entry and one exit, merged 228 observations, flagged 21 uncertain and dropped none. End of file paused the group. The packaged Mac detector scored a person at 0.81543 on the existing public photo. The packaged file diagnostic restarted one of three workers with four saved sessions. A separate pipe simulation received 12 labeled frames.
- A disposable 0.9.7 to 0.9.8 Mac upgrade preserved history, maps, processing, corrections, previous checks, existing simulated enrollment and an earlier approval. An unapproved show stayed off. The accelerated three-day test exercised one approval for three scheduled starts, 192 visitor entries and exits, 96 staff entries and exits and expiry using generated data and simulated storage. No physical devices or real employee data were used.
- Verified all four SHA-256 sums, the Windows installer header, 2,093 staged files and 2,098 check kit entries, Debian contents and modes, and 2,615 Mac ZIP files. The clean Mac extraction passed strict verification and all 118 native signatures. The extracted app in Documents passed ordinary deep verification. Strict verification there failed with FinderInfo present. This build has development signing only. Keep system protections enabled. Windows and Ubuntu installers were not run.

### Before 1.0.0

Hold this tracker fixed for independently reviewed footage. Focus on extra exits, true partial overlap and groups at Open A and Open C. Check actual USB and stream delays, long runs, obstructions and reconnects on the three mounted cameras. Verify native installs and upgrades on Windows and Ubuntu, distribution signing and notarization on Mac, and staff over-exclusion and storage with permission. Optional recovery remains off for daily startup and staff sessions. No installs, downloads, live camera tests, deployment or publication were performed for this preview.

## Local rehearsal build 0.9.7

[Windows installer](dist/0.9.7/PeopleCounter-0.9.7-win-x64.exe) · [Windows offline check kit](dist/0.9.7/PeopleCounter-0.9.7-windows-check.zip) · [Apple silicon ZIP](dist/0.9.7/PeopleCounter-macOS-arm64.zip) · [Ubuntu x64](dist/0.9.7/people-counter_0.9.7_amd64.deb) · [Checksums](dist/0.9.7/SHA256SUMS)

- **Floor plan → Boundary coverage** measures gaps, one-camera stretches and overlapping stretches. Select Open C on the L-shaped preset and simulate an offline camera to see how much coverage would be lost. The overlay uses the calibrated floor, focus crops and a 40 cm approach on either side. It cannot measure obstructions. [Guide](STUDIO.md#check-both-sides-of-a-counting-line) · [Simulated outage example](dist/0.9.7/Boundary-demo.png).
- **Validate your counts → Camera overlap** now compares recovery on and off using the same observer taps. The comparison reports qualifying updates, misses and extra counts in addition to each individual view. [Simulated rehearsal with one hidden exit](dist/0.9.7/Recovery-demo.png).
- **Overlap recovery** is off by default. This experimental second pass is limited to manually started visitor sessions. It requires four complete updates in at most 3/7 s. It can add a crossing supported by multiple views after a delay. It does not change dwell or product history. Analytics and CSV and workbook exports separate the additions for review. [Restrictions and workflow](STUDIO.md#optional-overlap-recovery).
- The [offline comparison](benchmark/RECOVERY.md) shows event F1 moving from 83.4% to 84.6% on the real CAVIAR pairs. The [delayed EXCON simulation](benchmark/excon/floor-97-review.html) moved from 86.8% to 87.4%. No earlier matched marks were lost at either timing tolerance. Extras, exit matches, crowded group recall and partial coverage did not improve. The recordings are development samples with repeated visual estimates and no independent observer. The 95% target remains open.

### Local verification

- 350 Python and 40 Node tests passed. The packaged Mac engine also passed 76 of those Python tests covering map geometry, overlap, staff, history and exports. The staged Windows web UI passed a 15-step WebKit rehearsal on the Mac with a simulated bridge, feeds and protected storage. Synthetic mapping of the preset produced a 5.91 m gap on Open C after taking one simulated camera out of the estimate. This is a UI fixture, not a measurement of the booth. The EXCON review decoded the local WebM and sought to frame 151.
- With external IP blocked and telemetry declined, three scheduled OpenVINO workers on generated files produced one entry and one exit as expected, 238 merged samples, 23 uncertain and zero dropped. End of file paused the group. The packaged public photo produced a 0.81543 person score. A separate packaged diagnostic restarted one of three file workers and saved four sessions. There was no camera capture.
- A disposable 0.9.6 to 0.9.7 Mac upgrade preserved local history, corrections, maps, processing and the previous check. Busy mode refused the update. The simulated show kept an existing approval, left unapproved events off, recovered after a missing device and expired the generated records. The accelerated three-day check counted 192 visitor entries and exits and 96 staff entries and exits. Enrollment inputs and protected storage were simulated. No real employee matching was tested.
- Verified the four hashes, NSIS installer header, 2,093 Windows staged files, 2,098 check kit entries, Debian contents and modes, 2,615 Mac archive files and offline update handoffs. The Windows pipe simulation received 12 labeled frames from three simulated devices. Windows and Linux installers were not executed.
- The original Mac ZIP passed strict bundle verification plus all 118 native signatures in a clean temporary extraction. The app in Documents passed ordinary deep verification. FinderInfo on the extracted folder caused strict verification to fail. Removing this display metadata on the newly generated copy allowed strict verification to pass briefly, then FinderInfo returned and the check failed again. Keep OS protections enabled. This is a development build without production signing or notarization.

### Before 1.0.0

Prioritize extra exits and group crossings using separate, independently reviewed footage. Check actual three-camera coverage, clock delays, occlusions, USB load and full-day stability. Test real installs, upgrades and recovery on Windows and Ubuntu, distribution signing on Mac, and native protected storage and staff decisions with permission. No new packages, model downloads, real camera tests, publication or deployment occurred. Remote networking remains disabled.

## Local rehearsal build 0.9.6

[Windows installer](dist/0.9.6/PeopleCounter-0.9.6-win-x64.exe) · [Windows offline check kit](dist/0.9.6/PeopleCounter-0.9.6-windows-check.zip) · [Apple silicon ZIP](dist/0.9.6/PeopleCounter-macOS-arm64.zip) · [Ubuntu x64](dist/0.9.6/people-counter_0.9.6_amd64.deb) · [Checksums](dist/0.9.6/SHA256SUMS)

**Overlap walkthrough** under Floor plan → Validate your counts → Camera overlap compares visitor crossings against the previous tracker and each mapped view on the same inputs. The summary and CSV split gains, losses, recall and precision by direction. Disable staff features for the comparison. The observer screen hides predictions. A missing stream of paired samples invalidates the comparison. [Instructions](STUDIO.md#check-overlapping-cameras) · [Simulated screen with one intentionally missing exit](dist/0.9.6/Overlap-demo.png).

**Tracking** now handles one-frame claims, slow crossings and jumps across long gaps. Below seven paired updates per second it retains the prior rules. A separate correction fixes how a third camera inherits floor coordinates through a middle camera. Recheck all mapped views and any daily approval after upgrading. Existing history is unchanged.

### Local results

- The [comparison and limitations](benchmark/OVERLAP.md) include time-stamped video evidence, a [review page](benchmark/excon/floor-96-review.html) and [match audit](benchmark/overlap-audit.csv). F1 rose from 81.4% to 83.4% on two real shopping corridor views. The delayed tradeshow simulation improved from 79.4% to 86.8%. Partial overlap improved from 75.7% to 79.6%. Every earlier mark remained matched at both timing tolerances. Both individual cameras still caught nine marks missed by the combined tracker. These trials used cached public-footage detections and reused visual estimates. The evidence does not establish 95% accuracy.
- 340 Python tests and 40 Node tests passed. In WebKit the 14-step rehearsal used the staged Windows UI with a simulated bridge, camera inventory and generated movement. It verified three linked views, comparisons, group taps, staff controls and schedules. The local EXCON review loaded its WebM and sought to frame 151.
- External IP traffic was blocked for inference. Scheduled startup opened three simultaneous OpenVINO CPU workers on generated files using a public photo. Expected and observed one entry and one exit, 5.42 s, 230 merged samples, 21 uncertain and none dropped. End of file paused the group. The packaged public photo scored 0.81543. Telemetry was declined. A packaged three-day simulated schedule with synthetic textures and storage counted 192 visitor entries and exits and 96 staff entries and exits. These simulations cannot validate real recognition.
- Disposable Mac update and database upgrade checks from 0.9.5 passed. Busy mode blocked replacement. The profile, historical check, corrections, heat, product totals and generated enrollment reopened. Previously unapproved events stayed off. Scheduled recovery ran on test data with simulated storage. The packaged file diagnostic restarted one worker while the other two continued. The private Windows pipe check used 3 simulated devices and 12 generated preview frames.
- Verified all four local hashes, the Windows installer header and 2,093 staging files, 2,098 check kit entries, Debian files and modes, 2,615 Mac archive files and the simulated download handoff. The ZIP passed strict verification including 118 native binaries. In Documents the extracted copy passed standard deep verification but failed strict verification with FinderInfo present. Keep system protections enabled. Production signing and notarization remain outstanding.

### Before 1.0.0

Test actual Windows and Ubuntu installations, hardware load, long runs and native update handoffs. Verify Mac distribution signing, native protected storage and startup with permission. Obtain independent three-camera booth annotations, particularly around the two front corners and Open C, and measure false visitor exclusions separately. No camera capture, external publication, model changes, deployments or installs were part of this preview. Remote station networking remains disabled.

## Local rehearsal build 0.9.5

[Observer guide](STUDIO.md#validate-the-booth-with-an-independent-observer) · [Tally screen with simulated numbers](dist/0.9.5/Observer-demo.png) · [Checksums](dist/0.9.5/SHA256SUMS) · [Windows check kit](desktop/WINDOWS-TEST.md)

- **Floor plan → Validate your counts** opens an observer screen that hides the map predictions. It supports one to five people per tap, keyboard shortcuts, queued rapid taps, undo and six walk tests. Sequence checks reject stale actions. Rehearsal crossings stay out of the live map totals. Independent camera counts continue.
- **Recent checks** shows up to 12 summaries per event. Save checks CSV includes all saved checks, role and direction breakdowns and interrupted runs. Old check records remain readable. Changed camera geometry or processing, a failed camera, a paused group or different staff settings can invalidate a check. Repeat it after changes.
- The map can join isolated observations across a wider gap only where both views cover the points. Such a match is uncertain and cannot contribute staff votes. See the [two-camera comparison and limitations](benchmark/MAP-PAIRS.md) and [interactive EXCON review](benchmark/excon/floor-95-review.html).
- The Windows kit includes a six-process schedule rehearsal. On Windows it uses a temporary database and Windows user protection for generated data. The test simulates the camera hardware, clock and feed states. There is no camera capture in the kit.

### Checks completed locally

| Check | Result |
| --- | --- |
| Regression tests | 328 Python and 40 Node passed. Coverage includes group and stale taps, trial history and interrupted sessions, scheduled recovery, mutual visibility, uncertain staff votes and recomputing the paired crossing evidence. |
| Two real views | Offline CPU inference on eight CAVIAR pairs, 5,744 frame pairs. With 78 visual marks repeated at three offsets, matches changed from 195 to 193, extras from 60 to 47, and F1 from 79.8% to 81.4%. The corridor camera alone reached 81.6%. These are tuned development samples. |
| Tradeshow | EXCON replay used cached detections from public footage. Three delayed simulated copies improved from 77.2% to 79.4% F1. Partial overlap improved from 74.3% to 75.7%. The local report loaded WebM and sought to the selected crossing in WebKit. |
| Three workers | The packaged Mac file diagnostic restarted the middle feed while adjacent previews continued, and verified four stopped sessions. Separately, verify_daily_feeds.py reopened the scheduled event and ran three real OpenVINO CPU workers on a moving public-photo subject in generated files. One expected and observed entry and exit, 5.55 s visit, 226 merged observations, 20 uncertain, zero dropped. End of file paused the group. Clock, storage and hardware inventory were simulated. Files bypass staff matching. |
| Scheduled show | Packaged three-day test with generated textures, storage and positions recorded 192 visitor entries and 192 exits plus 96 staff entries and 96 exits with one simulated approval. This does not test real biometric accuracy. The separate packaged public-photo control returned 0.81543 with telemetry declined. All inference ran with external IP blocked. |
| Upgrade | A disposable 0.9.4 Mac copy upgraded to 0.9.5 with the old launcher preserved. Active demo blocked replacement. Saved counts, corrections, coverage, heat, products, processing and previous checks reopened unchanged. The schedule rehearsal preserved Stop for today, waited before opening, retried on a missing camera, restarted all three simulated feeds after a loss and erased the generated records at expiry. Previously unapproved events stayed off. |
| Interface | 14 WebKit steps using the staged Windows interface and simulated native bridge, including group taps, rapid taps, undo, check history, staff scoring and schedule controls. The private pipe test used three fixture devices and 12 generated preview frames. No real Windows desktop or hardware was accessed. |
| Packages | All four SHA-256 checks passed, along with the NSIS header, 2,093 Windows staging files, 2,098 Windows kit entries, Debian payload hashes and executable bits, and 2,615 Mac archive files. Update delivery was simulated locally. No installer ran. |

### Remaining work before 1.0.0

- Run the [Windows kit](desktop/WINDOWS-TEST.md) on actual Windows 11 x64. Verify DPAPI, the Electron window, installation and removal, sign-in startup, live USB load and recovery, and update handoff. Validate Ubuntu 22.04 installation and upgrades. Linux provides individual camera schedules.
- Check the Mac desktop with an authorized test account, actual protected storage, production signing and notarization. The original archive contents and all 118 native binaries passed strict verification. The extracted application in this Documents folder passed standard deep verification. Strict verification still rejects metadata on the extracted folder, which carries FinderInfo. Keep OS protections enabled and stop if verification fails.
- Validate an overnight schedule, camera positioning, genuine simultaneous three-camera counts and staff recognition with permission and independent reviewers. Include occlusion, opposing traffic, similar-looking visitors and returning employees. Record missed staff and false exclusions separately. Live remote monitoring remains unavailable. No public release, deployment or new software or model download occurred.

## Local rehearsal build 0.9.4

[Setup](STUDIO.md) · [Windows offline checks](desktop/WINDOWS-TEST.md) · [SHA-256 list](dist/0.9.4/SHA256SUMS) · [Simulated storage screen](dist/0.9.4/Storage-check-demo.png) · [Compare map crossings](benchmark/excon/floor-review.html) · [Scoring and limits](benchmark/excon/FLOOR.md)

This preview is local. The public updater has no 0.9.4 release. No installation, publishing or deployment was performed.

- Fixed a camera worker bug that could silently disable staff enrollment or comparison while the earlier Live booth total was active alongside the floor map. A new regression exercises both features at once.
- Added **Settings → Staff matching → Test protected storage** to the Windows and Mac desktops. It needs a local confirmation and generates its own temporary test record. It checks readback and removal without a camera or team sample. Failed cleanup is queued for retry. Run it before enabling scheduled startup. The Windows check ZIP now also runs the three-feed diagnostic.
- Updated the map tracker to handle gaps, stops and competing observations. The detector cutoff and staff matching rules stayed the same.

### Evidence from the development Mac

| Check | Result |
| --- | --- |
| Automated | 317 Python and 40 Node tests passed. New tests cover the private storage command, denial over HTTP, failed cleanup, combined booth and staff operation, stale tracks, opposing groups of three to five in each direction, generated staff votes and review log consistency. |
| Packaged Mac | CPU self-test passed. The existing positive control gave one person at (217, 127, 280, 356), confidence 0.81543. Three real CPU workers processed three generated blank video files. The middle feed restarted while the others produced further labeled previews. Four stopped sessions reopened with zero crossings. External IP was blocked and telemetry declined. |
| Scheduled feeds | verify_daily_feeds.py started three CPU workers after reopening with simulated hardware inventory, approval storage and clock. Three generated files of the moving public-photo subject yielded the expected one entry and one exit, a 5.41 s visit, 224 merged observations, 23 uncertain and zero dropped. End of file paused the group. No biometric comparison was performed on files. |
| Whole event | Packaged verify_show.py scenarios used one synthetic enrollment over three simulated days. With one scheduled approval the map reported 192 visitor entries and 192 exits, plus 96 staff entries and 96 exits across 96 intervals. Three manual activations gave the same totals. Samples expired during shutdown. Exact repeated generated textures do not measure real face matching. |
| Map tracking | Two fresh EXCON inference runs yielded identical logs for both trackers. Measured against 25 visual estimates repeated with four offsets, simulated delayed views improved from 73.9% to 77.2% event F1. Partial overlap improved from 72.1% to 74.3%, with one more miss and eight fewer extras. At ±0.4 s partial overlap declined from 39.3% to 39.0%. These are tuned examples with copied views. No independent human tally or three-angle recording is available. |
| Desktop | All 14 steps passed in WebKit using the staged Windows UI and a simulated desktop bridge. The test covered simulated storage readback and removal, map editing, daily startup, stop and disable. The private pipe exercise used three simulated sources and 12 labeled frames. The standalone review page passed comparison, offset, timing and actual local WebM seek checks. |
| Upgrade | A disposable 0.9.3 Mac copy upgraded to 0.9.4 with its old launcher retained. Active demo blocked replacement and idle shutdown passed. desktop/verify_show_upgrade.py preserved saved data and an existing synthetic enrollment. Without approval there was no automatic unlock or start. In a separate previously approved trial, Stop for today survived the upgrade. The next opening started three simulated devices and staff matching. The approval and sample expired at the final close. |
| Packaging | Four checksums passed. Verified the Windows NSIS header and 2,092 staged files, 2,096 Windows kit files, Debian archive hashes and executable modes, and 2,614 Mac archive files. Update delivery and private device enumeration were simulated locally. |

### Mac verification follow-up

The earlier nested OpenVINO failure was reproducible only in the restricted verification environment. With native verification services available and external IP blocked, the unchanged library passed. Running `desktop/verify_mac_bundle.py` on the 0.9.3 and 0.9.4 ZIPs verified the original bundle contents with strict deep checks and each of 118 individual native binaries. The script checks an independent fresh extraction under build without editing the installed copy.

The extracted 0.9.4 application in this Documents folder passes standard deep verification. Strict verification there still rejects folder metadata, including com.apple.FinderInfo. The app is development signed only. Keep OS protections on and stop if verification fails. Installed-copy checks, production signing and notarization are open items. See [Apple’s macOS code signing guidance](https://developer.apple.com/library/archive/technotes/tn2206/).

### Remaining work before 1.0.0

1. Exercise the [Windows kit](desktop/WINDOWS-TEST.md) on native Windows 11 x64. Check DPAPI across processes and restarts, then verify the installed window, startup at sign-in, named camera selection, concurrent USB load, reconnect, update and removal. Test the Ubuntu package on Ubuntu 22.04 x64. Linux currently supports individual schedules.
2. Verify the Mac installation, update and protected storage with a permitted test account. Test access after restart, lock, cancellation, deletion and real event expiry. No live DPAPI or Keychain data was accessed here.
3. Run a permitted, attended trial with three distinct fixed angles. Include staff re-entry, visitors in similar clothing, stops and obstructions. Score visitor and staff errors independently in each direction, then repeat with new traffic. Keep matching off outside an approved trial. There is no validated 95% result or real employee recognition score. Test a full overnight schedule on the intended hardware. Live remote operation remains unavailable.

## Local rehearsal build 0.9.3

[Daily startup guide](STUDIO.md#daily-startup-for-one-tradeshow) · [Simulated schedule screen](dist/0.9.3/Daily-startup-demo.png) · [Checksums](dist/0.9.3/SHA256SUMS) · [Windows check kit](desktop/WINDOWS-TEST.md)

This private preview adds one desktop approval for the whole dated event. Every scheduled opening requires the approved cameras, map and protected team samples. Closing stops the managed cameras and clears the working samples. The approval survives restart and expires at the final close. The default for a new or upgraded installation is off. No automatic wake, login or background service is included. See STUDIO.md for permissions, retention and operating conditions.

### Checks on the development Mac

| Check | Result |
| --- | --- |
| Automated tests | 309 Python and 38 Node tests passed. The 15 daily startup tests include missing and reordered hardware, late opening, overnight shifts, a disabled day, restart, wait for all cameras, protected record failure, changed setup, withdrawal, independent worker cutoffs, skipped shifts, final expiry and update blocking. Separate tests reject activation over HTTP and exercise the Electron confirmation with a simulated window. |
| Three days in verify_show.py | One generated enrollment per trial. Manual mode used three activations. Scheduled mode used one approval and three starts. Each produced 64 visitor entries and 64 exits plus 32 staff entries and 32 exits per day. Both reached 192 visitor entries and 192 exits, 96 staff entries and 96 exits in 96 intervals. Included reopen and expiry while closed. The packaged Mac modules repeated these tests. The simulated storage, positions and exact repeated synthetic textures cannot measure face recognition accuracy. |
| Scheduled worker integration | verify_daily_feeds.py reopened the event at a simulated opening and started three real OpenVINO CPU workers using temporary files of one moving public-photo subject. Expected and observed one entry, one exit. The final run recorded a 5.39 s completed visit, 222 merged observations, 22 uncertain and zero dropped. End of file paused the group. Hardware inventory, clock and protected records were simulated. File sources skip biometric comparison. External IP was blocked and telemetry declined. The separate packaged public-photo check returned 0.81543. |
| Desktop | 14 steps in WebKit with the staged Windows UI and simulated desktop bridge, including copying opening hours, enabling daily startup on three views, stopping for today and disabling. The Windows pipe checks used three simulated devices and 12 synthetic preview frames. The kit now also checks a generated approval under DPAPI when run on Windows. |
| Upgrade | A disposable 0.9.2 Mac installation upgraded to 0.9.3, preserved the previous launcher and passed the CPU check. A running demo blocked replacement. Idle shutdown passed. desktop/verify_show_upgrade.py compared both an empty enrollment index and an enrolled synthetic team from the old package across two reopens. Counts, adjustments, map, coverage, saved focus, heat, products and check scores agreed. No camera, automatic approval or automatic sample unlock resulted from migration. |
| Package audit | Four SHA-256 checks passed. Verified the Windows NSIS header and 2,092 staged files, 2,096 Windows check ZIP entries, Debian archive members and 2,614 Mac manifest files. Local update metadata and delivery were simulated. No downloads, publishing or deployment. |

### Before 1.0.0

- Validate installation, sign-in launch, consent, automatic recovery, overnight operation and removal on native Windows. Validate Ubuntu installation and upgrades. Linux has individual camera schedules only. Neither physical cameras nor actual Windows DPAPI or Mac Keychain were exercised here.
- The outer ad hoc Mac signature passed. Verification of the nested libopenvino.2651.dylib failed in the original sandbox. The follow-up in 0.9.4 verified the unchanged binary. Its SHA-256 is e4fea3150501815fbd510a26861864b05f13c31ff88b931e6fb014417546b28d, unchanged from the previous build. Resolve this and production signing and notarization before distribution. Keep OS protections enabled.
- Run a supervised, independently scored three-camera trial across actual opening and closing times. Check groups, re-entry, missed staff and false visitor exclusions separately. The synthetic controls do not support a 95% accuracy claim. Keep enrollment off outside a permitted trial. Remote operation is still simulated.

## Local rehearsal build 0.9.2

[Enrollment and removal](STUDIO.md) · [Local checksums](dist/0.9.2/SHA256SUMS) · [Settings walkthrough](dist/0.9.2/Whole-tradeshow-demo.png) · [Validation screen](dist/0.9.2/Staff-check-demo.png) · [Windows check kit instructions](desktop/WINDOWS-TEST.md)

**Private preview only.** Whole tradeshow keeps one event's templates through daily closures on the same account and computer. After starting the cameras and map, use **Resume auto-exclusion** and confirm once. Locking, switching and quitting clear the working copies. Deletion can remove one sample or all samples without cameras running. No templates enter the setup backup, event copy or count reports. Daily hours and the final enrollment deadline are distinct. When the app is closed, expiry cleanup waits for its next launch.

### What ran

| Check | Result and scope |
| --- | --- |
| Tests | 294 Python and 37 Node tests passed. Checks include denial of HTTP activation and removal, native confirmation, record substitution, per-event isolation, interrupted storage, time limits and inactive records awaiting deletion. |
| Three simulated days | `verify_show.py` ran with project and packaged Mac modules. One enrollment, three activations, three simultaneous synthetic views per interval, 96 intervals. Exactly 192 visitor entries and 192 exits, 96 staff entries and 96 exits. The same generated texture repeated exactly. The SQLite index survived reopen. The protected store was an in-memory test double. Expiry while closed was cleaned up at next startup. |
| Staff validation | The built-in manual check now separates visitor and staff taps. It flags likely classification errors only on isolated same-direction pairs within 1.25 s. Overlapping candidate times are reported as ambiguous. The aggregate check results stay separate from event analytics. |
| Desktop | Twelve steps in WebKit with staged Windows UI assets and a simulated Electron bridge. Three previews, floor mapping, focus, two saved sample entries, removal, restart of map counting, resume from the toolbar, visitor and staff checks, clearing and the L-shaped booth passed. No hardware camera, face or OS vault was used. |
| Actual inference | `verify_venue.py` ran three OpenVINO CPU workers on generated files using the same public photo at three offsets. One entry, one exit, one 5.43 s visit, 222 merged observations, 19 uncertain and zero dropped. The packaged Mac CPU check returned a 0.81543 person score on the public standing image. No staff matching was used in these detector checks. External IP was blocked and telemetry declined. |
| Upgrade | A disposable 0.9.1 Mac installation upgraded to 0.9.2 with the old launcher preserved. Active demo blocked replacement and idle shutdown passed. `desktop/verify_show_upgrade.py` compared two reopens to the previous packaged engine's synthetic database. Map, coverage, focus, history, adjustments, products, grid and legacy score matched. Update metadata and delivery were simulated locally. |
| Packages | Four SHA-256 checks passed. Verified Windows NSIS header and 2,091 staged files, all Debian archive members, 2,613 Mac manifest files and 2,095 Windows test ZIP members. The Windows test kit's channel worked with three simulated devices and 12 labeled demo frames on this Mac. Native Windows DPAPI and Mac Keychain operations were not exercised. No new software, credentials or model was obtained. |

### Remaining before 1.0.0

- Verify Windows installation, updates, removal and the [camera-free Windows check](desktop/WINDOWS-TEST.md) on Windows x64. The kit uses generated bytes to exercise protection across two native processes. Verify a different OS account cannot reuse enrollment. Test Ubuntu desktop installation, camera sources and upgrade. Linux has no native staff matching.
- Verify native storage add, lock, read after restart, revoke, expiry, failed deletion and cleanup with generated fixtures on both platforms. Check OS backup exclusions and the effect of a changed application signature. Confirm consent and event policies before a supervised rehearsal. The hardware-specific storage implementations use [Windows DPAPI](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata) and [Mac Keychain](https://developer.apple.com/documentation/technotes/tn3137-on-mac-keychains).
- Independently score physical groups, opposing traffic and high camera angles. Include staff returns and non-staff lookalikes in both directions. Separate detection misses from guest over-exclusion. Test three simultaneous USB feeds under load, recovery and overnight schedules. There is no supported claim of 95% booth or face accuracy.
- Resolve the existing Mac OpenVINO library signature issue. The outer ad hoc signature passed and the nested library still failed with the same SHA-256 as 0.9.0. Keep protections enabled. Complete production signing, notarization, rollback and release validation before public distribution. No public upload, deployment or remote camera access was enabled.

## Local rehearsal build 0.9.1

[Staff setup and expiry](STUDIO.md) · [Checksums](dist/0.9.1/SHA256SUMS) · [Simulated settings screen](dist/0.9.1/Staff-matching-demo.png) · [Simulated floor plan](dist/0.9.1/L-shaped-booth-demo.png)

**Local testing only.** Public delivery stays on hold until 1.0.0. No new software, models, credentials, physical camera capture or remote station access. The detector runs used existing files with external IP blocked and telemetry declined.

### Staff matching

Start map counting on Windows or Mac. Choose **Settings → Staff matching**. Confirm each consenting employee’s sample, then choose **Auto-exclude staff** once. Review only is still available. Matching also processes bystanders and requires permission from all participants in these trials. Use a closed test area.

The accelerated offline check in `verify_shift.py` repeats a three-person group at 15-minute intervals over eight simulated hours. Three offset views see the same group. One rotating view supplies a generated sample just after entry. Two generated visitor textures are distinct. The employee texture exactly repeats the enrolled sample. This bypasses cameras, detection and extraction. It tests the decisions downstream of extracting a sample.

| Synthetic run | Visitor in / out | Staff in / out | Complete visitor stays |
| --- | ---: | ---: | ---: |
| Off | 96 / 96 | 0 / 0 | 96 |
| Automatic | 64 / 64 | 32 / 32 | 64 |

All 32 intervals and counts survived restart. Samples expired. The same numbers in a real trial would still need per-crossing review to rule out compensating errors. No real faces were enrolled. There is no measured staff recognition rate. Test both directions, turned heads, backlighting, guest lookalikes, groups, occlusion and all camera pairs. Have an independent observer record times and direction with only staff or visitor labels. Report missed staff and wrongly excluded visitors separately. The built-in manual check scores visitor crossings only.

### Camera focus

The same five [EXCON development windows](benchmark/excon/README.md) used 25 existing assistant visual estimates, six uncertain. The match window was ±24 frames at 30 fps, one-to-one in the same direction. The individual Steady counter used the existing registration, contrast pass, 0.55 threshold and fixed perimeter. No independent human review. This measures body crossings on tuned footage. Staff comparisons were disabled.

| Steady input | Matched in / 11 | Matched out / 14 | Misses | Extras | Event F1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Full frame](benchmark/full-91.csv) | 5 | 7 | 13 | 4 | 58.5% |
| [Whole percentage edges](benchmark/whole-91.csv) | 9 | 12 | 4 | 4 | 84.0% |
| [Tenths in Camera processing](benchmark/tenths-91.csv) | 10 | 13 | 2 | 0 | 95.8% |
| [Prior pixel crops](benchmark/focus-91.csv) | 10 | 13 | 2 | 0 | 95.8% |

Tenths reproduced every previous Steady crop crossing time and 92% recall. Whole percentages moved some edges by just a few pixels. A focus rectangle may also cut off approaches or leave blind spots. Retest after any change. Under Cameras use left, top, right, bottom percentages. The aisle used 31.2, 41.7, 80.7, 94.4. Outdoor used 49.8, 39.3, 99.8, 96.3. Indoor used 27.3, 34.8, 97.4, 99.1. These values apply only to the aligned benchmark frames.

Use `verify_crowd_views.py --tradeshow` for full frames. Add `--crop` for the frozen pixel regions, `--focus --whole` for rounded fields or `--focus` for the shipped precision. Outputs go to .local. Sharpening matched 14/25 with four extras at full frame and 23/25 with zero extras on the pixel crops. It remains a test option only. Run the script without arguments for [CAVIAR crowded intervals](benchmark/corridor-91.csv). With Classic, sharpening raised matches from 11/22 to 12/22, with 9/20 to 10/20 in groups of three or more. Steady stayed at 4/22 and 4/20. No extras in these runs. The mirror pass added no matches. The CAVIAR method and reference group definition appear in the 0.9.0 results below.

### Local verification

- 281 Python tests and 36 Node tests passed. A ten-step WebKit run used the Windows staging assets, a simulated desktop bridge and generated previews. It exercised decimal focus settings, enrollment, eight-hour mode, automatic activation, clearing and the booth setup. Native camera permissions remain untested.
- `verify_venue.py` ran three actual offline file workers with OpenVINO CPU using three offsets of the same moving public-photo subject. The map recorded one entry, one exit and a 5.38-second completed stay. It merged 224 observations, flagged 18 uncertain and dropped zero. Restart restored the plan and analytics.
- All installer SHA-256 checks passed. The NSIS header and 2,090 Windows staging files, all Debian archive members and 2,612 Mac ZIP manifest files passed verification. The Mac app passed its outer ad hoc signature check. The nested library failed individually with the same digest as in the previous build.
- Local fixtures exercised Windows and Mac update discovery and staging without contacting GitHub. A disposable Mac upgrade from 0.9.0 to 0.9.1 preserved the old launcher. A running demo blocked replacement. Idle handoff passed. The packaged Mac CPU detector found the public standing person at 0.81543 in box (217, 127, 280, 356). The packaged module shift test matched the table above. The private desktop pipe passed with three mock devices and 12 demo frames.
- Windows and Linux hardware tests, physical three-camera endurance, native permissions, real-world staff matching, production signing and notarization, and live update delivery are still outstanding. The nested Mac OpenVINO library signature issue described below still blocks distribution. Do not disable OS protections.

## Local rehearsal build 0.9.0

[Setup and limitations](STUDIO.md) · [Digest list](dist/0.9.0/SHA256SUMS) · [Timestamped crowd replay](benchmark/focus-90.csv)

**Distribution is on hold.** The Windows installer, Apple silicon archive and Ubuntu desktop package are local only. Test installers use existing cached runtimes, pins and models. No physical cameras, employee images or customer data were used. Inference ran with external IP blocked and OpenVINO telemetry declined.

| Check | Result |
| --- | --- |
| Automated tests | 269 Python and 36 JavaScript passed. |
| Native interface simulation | Ten steps in macOS WebKit using staged Windows UI assets and a simulated Electron bridge. Three selected views, pair alignment, linked boundaries, booth total, event editing, floor registration, analytics, camera checks, staff sample controls and the three-pin L layout. |
| Three file workers | One moving public-photo subject at three offsets. CPU inference counted 1 entry, 1 exit and one complete stay of 5.39 s in the final replay. 222 observations merged, 24 uncertain samples, zero dropped. The restart retained history and mapping. Motion detection originally paused a worker on a moving patch. Requiring distributed background motion fixed the missed exit on this control. |
| Three-person group | Three entries and three exits from synthetic tracks with missing samples. This bypassed person detection. |
| Staff review | Two passes each by a simulated employee and visitor resulted in 2 staff entries and exits and 2 visitor entries and exits with explicit confirmations. Blank-frame cascade checks, generated textures, mocked face landmarks, worker messages, stale response rejection, expiration, clearing and correction undo passed. Real face accuracy is unknown. |
| Package integrity | All three checksums passed. NSIS header and 2,090 Windows staging files verified. All Debian members and 2,612 Mac manifest files verified. |
| Offline update test | Simulated 0.6.9 release metadata with actual 0.9.0 assets. Staged, checked, reused and removed Windows and Mac fixtures. A disposable Mac copy preserved the older app. A running demo blocked replacement. Idle handoff passed. |
| Packaged detector | Mac CPU detected the standing person at confidence 0.81543, box (217, 127, 280, 356) on a 655 × 435 public photo. |
| Desktop pipe | Three simulated devices and twelve demo frames, labels, drawing, stop and shutdown passed without sockets. |

**Stress test.** Run verify_crowd_focus.py with the existing verified benchmark materials. The three [CAVIAR development windows](benchmark/OVERLAP.md) cover ThreePastShop1 frames 1128–1209, ThreePastShop2 frames 516–604 and OneStopMoveEnter1 frames 905–999. Each has 50 warm-up frames. The existing assistant annotations in benchmark/booth.csv were matched one-to-one in the same direction within 20 frames at 25 fps. A group of three or more means any three reference crossings in the same direction over at most 20 frames. The CSV grouped column marks two or more. Recompute triples from visual_frame for each clip and direction. Results have no independent human review.

| Per-camera configuration | Matched / 22 | Missed | Extra | Matched in triples / 20 |
| --- | ---: | ---: | ---: | ---: |
| Steady with 2.5% inset, default | 4 | 18 | 0 | 4 |
| Steady with either experimental rescan | 4 | 18 | 0 | 4 |
| Classic with 5% inset | 11 | 11 | 0 | 9 |
| Classic with either experimental rescan | 11 | 11 | 0 | 9 |

Both the tracker and foot inset differ. Extra crops using head detections or clusters of small bodies did not improve totals. No rescan was enabled by default. These selected single-view corridor tests cannot predict accuracy on the three-camera booth.

**Outstanding checks.** Physical concurrent cameras, new staff prompts on real desktops, guest false suggestions, long-run stability, native Windows and Linux installation, real updater delivery and the target floor remain untested. Remote access is disabled. The outer ad hoc Mac signature passed. The existing libopenvino.2651.dylib fails individual signature verification in both the original environment and the archive. Their matching SHA-256 is e4fea3150501815fbd510a26861864b05f13c31ff88b931e6fb014417546b28d. Resolve this with a verified runtime before distribution. No production signatures or notarization were created.

## Published test builds 0.6.9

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
