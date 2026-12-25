# Invisible boundaries at EXCON 2025

[0.9.12 spatial review](floor-912-review.html) · [Calibration and obstruction results](../SPATIAL.md) · [0.9.11 timing review](floor-911-review.html) · [0.9.10 group review](floor-910-review.html) · [0.9.8 crossing review](floor-98-review.html) · [Crowded crossings](../CORNERS.md) · [0.9.7 recovery review](floor-97-review.html) · [Recovery results](../RECOVERY.md) · [0.9.6 simulated overlap](floor-96-review.html) · [Accuracy and misses](../OVERLAP.md) · [Review the 0.9.5 map comparison](floor-95-review.html) · [Paired and simulated views](../MAP-PAIRS.md) · [Earlier map comparison](floor-review.html) · [Original method](FLOOR.md)

[Compare individual crossings](review.html) · [Visual estimates](visual.csv) · [All tracker outputs](tracker-predictions.csv) · [Matched, missed and extra events](tracker-events.csv)

**Steady reached 95.8% event F1 and 92% recall** on the cropped EXCON development footage. At ±0.8 seconds it matched 23 of 25 crossing times, with two misses and no extras. Classic matched 20 and added six extras. Steady was developed by inspecting errors on these same windows. The 25 visual marks include six uncertain times and have no independent human review. Use this as a development comparison. Performance at a new booth is unknown.

## Tracking comparison

The replay runs both trackers against each identical set of strong detector boxes. The 0.55 confidence cutoff, contrast pass, frozen polygons, registration, crops, annotations, full-rate input and scoring method stayed fixed. The new preset changes assignment, occlusion checks, confirmation and foot position. Results use the frame when the counter actually reported the event. They do not backdate a late confirmation.

| Cropped view, every frame | Classic | Steady |
|---|---:|---:|
| Predicted entries / exits, reference 11 / 14 | 11 / 15 | 10 / 13 |
| Matched entries / exits at ±0.8 s | 8 / 12 | 10 / 13 |
| Missed / extra | 5 / 6 | 2 / 0 |
| Precision | 76.9% | 100% |
| Recall | 80.0% | 92.0% |
| F1 at ±0.8 s | 78.4% | 95.8% |
| F1 at ±0.4 s | 47.1% | 75.0% |

| Location | Visual crossings | Classic matches / extras | Steady matches / extras |
|---|---:|---:|---:|
| Aisle, trio | 6 | 6 / 0 | 6 / 0 |
| Aisle, five walkers | 10 | 8 / 1 | 9 / 0 |
| Outdoor opening | 1 | 1 / 0 | 1 / 0 |
| Outdoor closing | 6 | 4 / 1 | 5 / 0 |
| Indoor equipment and sign | 2 | 1 / 4 | 2 / 0 |

- The indoor passage was marked at 10.433 and 11.833 seconds. Classic emitted five counts, including an apparent in/out at 8.800 and 9.033 seconds. Steady reported one entry at 10.567 and one exit at 11.733. Across the exhibit windows F1 rose from 60.0% to 94.1%. Across the aisle windows it rose from 90.3% to 96.8%.
- The unmatched reference times are 6.600 seconds in the group of five (entry) and 39.467 seconds near the outdoor cluster (exit). The latter two exits are close together, as are the aisle entries. Time matching cannot tell which individual was missed.
- One uncertain outdoor exit at 36.933 seconds matched at 37.733, exactly 24 frames later. Even tightening the allowance by one frame drops Steady to 22 matches and one extra, or 91.7% F1. At ±0.4 seconds it matched 18, missed seven and added five. Zero extras at the wider tolerance cannot establish zero duplicate people.

### How much did each change help?

The inset is the distance above the bottom center of the measured box as a percentage of height. The two control runs swap only the inset. They use the same underlying detections and the ±0.8-second rule.

| Cropped preset | Matches / misses / extras | F1 |
|---|---:|---:|
| Classic, 5% original | 20 / 5 / 6 | 78.4% |
| Classic, 2.5% | 23 / 2 / 8 | 82.1% |
| Steady, 5% | 20 / 5 / 1 | 87.0% |
| Steady, 2.5% new preset | 23 / 2 / 0 | 95.8% |

[Steady setup and tracking rules](../../TRACKING.md#steady-tracking-for-an-open-booth) cover short gaps, turns, overlapping boxes and foot visibility. The app keeps Classic as the default. It does not store volunteer or attendee images for tracking. A box becoming shorter can indicate furniture, another walker, a crouch or a depth change. The algorithm cannot identify the cause.

### Sensitivity to camera framing and processing rate

| F1 at ±0.8 seconds | Classic | Steady |
|---|---:|---:|
| Crop, all 30 frames per second | 78.4% | 95.8% |
| Crop, even frames only | 69.2% | 89.4% |
| Crop, odd frames only | 78.4% | 85.1% |
| Full view, all frames | 56.5% | 58.5% |
| Full view, even frames only | 54.5% | 48.6% |
| Full view, odd frames only | 57.8% | 31.6% |

Both 15 fps simulations discard alternating observations after detection and keep the original video clock. These are sampling tests on the same footage. They do not measure real-time throughput or physical camera performance. With small people in a wide view, stricter tracking can lose genuine crossings. Even at 30 fps full-frame matches fell from 13 to 12 while extras fell from eight to four. Prefer a tightly framed booth with approaches visible and check the actual processing rate under load.

## Footage and license

The recordings are by [Gpkp](https://commons.wikimedia.org/wiki/User:Gpkp), listed as own work on Wikimedia Commons under [Creative Commons Attribution-ShareAlike 4.0 International](https://creativecommons.org/licenses/by-sa/4.0/). All three are from EXCON 2025 at the Bangalore International Exhibition Centre, India. Links in the first column lead to the description and license for each file. The filenames link to the original files, the versions covered by [the SHA-256 manifest](inputs.sha256).

| Source and date | Local file under `.local/expo/` | Scene |
|---|---|---|
| [EXCON 2025, Bangalore International Exhibition Centre (18)](https://commons.wikimedia.org/wiki/File:EXCON_2025,_Bangalore_International_Exhibition_Centre_%2818%29.webm) · 11 Dec 2025 | [ex18.webm](https://upload.wikimedia.org/wikipedia/commons/8/8b/EXCON_2025%2C_Bangalore_International_Exhibition_Centre_%2818%29.webm) | Elevated pan over a crowded outdoor aisle |
| [EXCON 2025, Bangalore International Exhibition Centre (15)](https://commons.wikimedia.org/wiki/File:EXCON_2025,_Bangalore_International_Exhibition_Centre_%2815%29.webm) · 11 Dec 2025 | [ex15.webm](https://upload.wikimedia.org/wikipedia/commons/9/98/EXCON_2025%2C_Bangalore_International_Exhibition_Centre_%2815%29.webm) | Close view of an outdoor machinery exhibit |
| [EXCON 2025, Bangalore International Exhibition Centre (10)](https://commons.wikimedia.org/wiki/File:EXCON_2025,_Bangalore_International_Exhibition_Centre_%2810%29.webm) · 9 Dec 2025 | [ex10.webm](https://upload.wikimedia.org/wikipedia/commons/7/7d/EXCON_2025%2C_Bangalore_International_Exhibition_Centre_%2810%29.webm) | Indoor exhibit with machinery and signs |

The originals stay in the ignored local media directory. Playback adds a moving polygon and the benchmark resizes, registers and crops frames in memory. Any resulting adapted video imagery is under the same CC BY-SA 4.0 license. Retain attribution, source, license and change notices if reusing it. No endorsement by the creator or exhibitors is implied. The report contains timing data and polygon coordinates. It reads the originals locally and needs no server.

I could not verify a reusable pair showing **one footprint at the same time**. These locations and times differ. The aisle windows share a single camera and some frames. They test two separate virtual footprints and different groups. The [earlier two-camera corridor comparison](../GUARDED.md) evaluated different footage. Its 94.7% F1 cannot be applied to this show. No EXCON result here measures duplicate suppression between cameras.

## Original Classic results

Both runs used the same polygon, footage, people model, confidence threshold, tracker and settings. The only difference between the two columns is the part of the registered frame sent to the detector. Each crop includes approach space outside the polygon. See [window definitions](windows.json) for coordinates.

| Within ±0.8 s | Full frame | Booth crop |
|---|---:|---:|
| Predicted in / out (visual estimate 11 / 14) | 12 / 9 | 11 / 15 |
| Matched in / out | 7 / 6 | 8 / 12 |
| Missed in / out | 4 / 8 | 3 / 2 |
| Extra in / out | 5 / 3 | 3 / 3 |
| Precision | 61.9% | 76.9% |
| Recall | 52.0% | 80.0% |
| Event F1 | 56.5% | 78.4% |
| Stricter ±0.4 s, matches / misses / extras | 8 / 17 / 13 | 12 / 13 / 14 |
| Stricter ±0.4 s, event F1 | 34.8% | 47.1% |

| Window in original video, seconds | Visual in / out | Full in / out | Crop in / out | Crop matched / missed / extra at ±0.8 s |
|---|---:|---:|---:|---:|
| 18 west aisle, 3.667–9.367 · trio | 3 / 3 | 2 / 3 | 3 / 3 | 6 / 0 / 0 |
| 18 east aisle, 5.567–12.533 · three abreast plus two followers | 5 / 5 | 2 / 0 | 4 / 5 | 8 / 2 / 1 |
| 15 outdoor opening, 0–7.700 | 1 / 0 | 1 / 0 | 1 / 0 | 1 / 0 / 0 |
| 15 outdoor closing, 32.667–40.367 | 1 / 5 | 3 / 3 | 1 / 4 | 4 / 2 / 1 |
| 10 indoor, 0–25.500 | 1 / 1 | 4 / 3 | 2 / 3 | 1 / 1 / 4 |

**Aisle versus exhibits.** Combining the two aisle polygons, cropping changed F1 from 60.9% to 90.3% (7 to 14 matches of 16, 0 to 1 extra). Combining the three exhibit windows, it changed F1 from 52.2% to 60.0% (6 matches of 9 in either case, 8 to 5 extra). The indoor window got worse with cropping. The booth outline sits next to equipment and a placard partly hides the feet of the person walking across. At 8.800 and 9.033 seconds the crop produced a quick in/out pair before the visually marked entry at 10.433 seconds. The review cannot isolate the cause from crossing times alone.

**Timing matters.** For the trio, the cropped view registered the three entries about 0.53–0.60 seconds after the visual marks. At ±0.4 seconds just 2 of the 6 events matched. In the five-person group the crop missed two marked entries at 6.600 and 6.800 seconds and returned an extra entry at 7.833 seconds at the wider tolerance. Totals alone hide timing and substitution errors. A matched event does not establish which person the tracker saw.

## Review method and limitations

1. I chose windows with a visible approach, drew four-sided areas on the floor and visually reviewed registered frames with the outline. The boundaries represent open, pass-through areas. They are hypothetical and do not establish the exhibitor's legal stall dimensions, dwell time, interest in the products or unique visitor counts. The middle of clip 15 was excluded before scoring because large foreground occlusions made foot positions unreliable. The aisle windows target visible groups while the camera sweeps past them. These choices bias the sample toward reviewable traffic.
2. I used the approximate midpoint between the feet moving across any edge, checking nearby frames for continued motion. I marked entries from outside and exits from inside. Someone already inside can leave. Disappearing alone does not count. All 25 timestamps, including the six flagged uncertain because of occlusion, are assistant visual annotations. **No independent human tally is available.** The media, transformations, boundaries, crops and labels were hashed before detector scoring. Reviewers can record their own frame numbers independently and compare them with [the frozen marks and notes](visual.csv).
3. Windows are zero-based, include start and exclude stop, at 30 fps. Scores cover 1,607 window frames and 1,493 distinct source frames (49.77 seconds). Each window has a fresh tracker, including clip 15 after the gap. There are no synthetic pedestrians or simulated second views. A short window can truncate confirmation at the edges.
4. The same [matching routine](../../benchmark_videos.py) used for the corridor compares one window, mode and direction at a time. It maximizes the number of one-to-one time pairs, then minimizes total absolute timing error. Each match needs a distance of at most 24 frames (or 12 in the sensitivity check). Precision is matches divided by predictions, recall is matches divided by visual marks and F1 is twice the matches divided by the sum of predictions and marks. An extra could be a duplicate, mistimed detection, false positive or annotation error.
5. The original 1920 × 1080 frames were resized to 960 × 540. To compensate for handheld motion, static scene features were aligned to reference frames 225, 0 and 360 in clips 18, 15 and 10 respectively. OpenCV SIFT matches used a 0.72 distance ratio. Clip 18 used projective RANSAC with a 3-pixel tolerance every three frames, excluding matches in the lower central crowd. Clips 15 and 10 used partial affine RANSAC with a 2-pixel tolerance every six frames, restricted to the upper 345 and 314 rows respectively. The saved CSVs contain frame number and nine row-major matrix coefficients. The runner interpolates between keys and holds the last one for the final four frames of clip 15 and two frames of clip 10. The replay projects the polygon back onto the original frame. Transparent overlay graphics never go into inference.
6. This preprocessing approximates a fixed view. Perspective, parallax, camera motion, black borders, obscured feet and stabilization drift can still shift the apparent crossing. The live app requires a stationary camera. It does not automatically stabilize panning video. The benchmark also processes every frame without real-time skipping.

## Local reproduction

- Open [review.html](review.html) as a local file in a browser with WebM support. Choose a tracker, window and visual or app timestamp. Use the frame buttons to inspect the person’s approach. The statistics work without video. Playback needs the three files at the relative paths above. The exact frame numbers are in [tracker-events.csv](tracker-events.csv). Browser seeking may be approximate.
- Run `python -B benchmark_excon.py` from the project root to rebuild the comparison and replay from [tracker-predictions.csv](tracker-predictions.csv) with standard-library Python. No raw video or model is needed for this step. The [original predictions](predictions.csv) and [original event log](events.csv) are retained separately.
- For fresh inference, use a network-denied process, decline OpenVINO telemetry in its home directory and run `python -B benchmark_excon.py --infer` in the prepared environment. This replaces the comparison outputs only if the original Classic timestamps and directions reproduce. The script verifies original video hashes, frame timestamps, polygon visibility, model hashes and telemetry state. It does not create an OS network restriction on its own. WebM decoding here uses the installed OpenCV FFmpeg backend. The dashboard file selector has a separate list of supported file types.
- This test used the existing isolated Apple Silicon test environment with Python 3.12.14, NumPy 1.26.4, OpenCV 4.11.0.86, OpenVINO 2026.5.1 CPU, openvino-telemetry 2025.1.0 and packaging 24.2. Inference used the project-local home and temporary folders and an OS sandbox denying all network access. Telemetry reported DECLINED before and after inference. The final run reproduced all 47 original Classic events across the two framing options. Windows and Linux production pins are unchanged and those systems have not been measured here.
- The existing Intel FP16 `person-detection-retail-0013` detector ran at confidence 0.55 with `booth`, `crowd` and `overlap` on. Each framing used a second contrast pass. Classic uses a footpoint 5% above the box bottom, a 4-pixel neutral margin, a 45-pixel association radius and up to 12 missed frames. Steady uses the [rules described here](../../TRACKING.md#steady-tracking-for-an-open-booth). No new models, software, camera access or external inference were used.

For a meaningful two-camera test, use simultaneous fixed angles with the same measured corners and synchronized clocks. Have independent reviewers mark crossings, including staff, groups, occlusions and people returning along a boundary. Compare both individual cameras and the shared estimate against one reconciled timeline on unseen footage.
