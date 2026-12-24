# Detection detail and camera resolution · 0.5.0

The footage, licensing and annotation protocol are described in [EXCON](README.md). The full-size videos are 1920 × 1080 at 30 fps. No genuine 4K booth video or physical camera was used. Tests ran locally with IP networking denied and the existing OpenVINO telemetry policy declined. The Intel FP16 model and 0.55 strong detection cutoff are unchanged.

## Crossing estimates on real 1080p video

The five frozen windows include 25 visually estimated crossings, 11 entering and 14 leaving. Six are uncertain. The marks are the assistant’s visual estimates without independent human review. Results use the existing Steady booth tracker and one-to-one same-direction matching at ±0.8 s. Timestamps and every unmatched event are in the linked files.

| Full view | Estimated in / out | Matched | Missed | Extra | Event F1 | Aisle trio + five walkers, matches / extras |
|---|---:|---:|---:|---:|---:|---:|
| [Standard](resolution-standard.csv) | 8 / 8 | 12 | 13 | 4 | 58.5% | 5 of 16 / 0 |
| [Enhanced](resolution-detail.csv) | 12 / 13 | 19 | 6 | 6 | 76.0% | 12 of 16 / 1 |
| [Full pixel scan](resolution-native.csv) | 14 / 15 | 23 | 2 | 6 | 85.2% | 16 of 16 / 1 |

All modes use the original registered 960 × 540 context view and contrast pass. The baseline reproduced the earlier full-view event frames. For extra passes we independently register the original 1080p frames at double the resolution, with a pixel-centre correction. The model always consumes 544 × 320. Enhanced adds four overlapping crops. Full pixel scan uses 25 native-size tiles for these 1080p frames. The comparison changes analysis at a fixed input resolution. The earlier 95.8% F1 used a specially selected crop on these same development windows. It remains a better result for that framing.

The comparison processed **every recorded frame** offline. Timed detector and tracker work ranged from about 64–75 fps for Standard, 19–27 fps for Enhanced and 5–6 fps for full scans. These measurements exclude video decoding, benchmark registration, display and other feeds. A live input can skip frames under load. An offline score with all observations retained cannot predict live performance.

## Controlled 4K versus 1080p

[Results by target height](resolution-targets.csv) use a synthetic 3840 × 2160 test array and a 1920 × 1080 reduction of exactly that array. Four rows each contain three adjacent copies of the same isolated pedestrian from [reference 7](../../tests/PHOTO.md), a photo by mertxe iturrioz, CC BY-SA 2.0. The test crops, scales and repeats the patch in memory. It saves only measurements. The earlier accepted box was used as a template to derive target locations, with corresponding UHD heights of 240, 160, 96 and 64 pixels. A match requires at least 0.5 intersection over union, once per target, with no confidence change. This is a pipeline control with one repeated subject. It does not measure crowd accuracy or optical quality.

| Analysis | 1080p matches / extra | 4K matches / extra | 1080p time | 4K time |
|---|---:|---:|---:|---:|
| Standard | 1 of 12 / 1 | 1 of 12 / 1 | 19 ms | 15 ms |
| Enhanced | 7 of 12 / 2 | 7 of 12 / 1 | 42 ms | 38 ms |
| Full pixel scan | 10 of 12 / 2 | 11 of 12 / 1 | 163 ms | 547 ms |

Short single-frame timings are illustrative. One more 64-pixel target matched on the 4K full scan, at substantially higher processing cost. No new detail becomes visible where a person is completely obscured.

The original [licensed 3840-pixel-wide photographs](../../tests/PHOTO.md) were also evaluated at 3840 × 2160 by cropping only the vertical extent. Standard, Enhanced and full scans placed 3 / 5 / 5 box bottoms in field 4, 1 / 8 / 4 in field 5, and 1 / 1 / 1 in field 6. Earlier visual estimates were 3, 5 and 2 main walkers respectively. The complete images contain further people outside the selected rectangles. Box bottoms can fall inside from outside, and several people overlap. These are raw box counts, unsuitable as true-positive scores.

## Local functional checks

- Two concurrent 3840 × 2160 MJPEG files used the same stationary test pattern at 6 fps. The workers reported delivered 3840 × 2160 and sampled processing rates of 5.6 fps Enhanced and 1.5 fps full scan. Both completed with zero crossings. These inputs do not measure maximum throughput.
- Three simultaneous 1920 × 1080 files at 15 fps used one simulated lateral passage each from the same licensed pedestrian patch. Real CPU inference ran in Enhanced mode. Lines A, B and C produced 1 in, 1 out and 1 in respectively. Their aggregate was 2 in and 1 out in both the local display state and report. No physical USB devices were involved.
- Reproduction commands using the existing environment under a network-denied sandbox are `python -B benchmark_resolution.py stills standard detail native`, `python -B verify_quality.py` and `python -B verify_openings.py`. The benchmark scripts regenerate the measurement CSVs. No media needs to leave this project.
