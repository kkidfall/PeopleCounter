# Groups crossing an open booth

Credit to the EC-funded [CAVIAR project, IST 2001 37540](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA1/), CC BY-SA. See [sources and reuse](README.md) and [file hashes](videos.sha256). These angled Lisbon mall recordings show compact pairs and staggered groups. The virtual booth occupies a patch of corridor. Sustained dense trade show crowds and actual venue performance remain untested.

## What changed

Before uses the previous booth preset. After (`gap12`) keeps temporarily hidden tracks for 12 missed frames instead of eight. Both share exactly the same detections and association radius. The confidence cutoff remains 0.55 for Intel person-detection-retail-0013 FP16. Each point sits 5% of box height above bottom centre. All polygon edges count with a four-pixel neutral band. The polygon at 720 × 540 has corners (197,266), (326,266), (334,326), (189,326). A track must be observed on both sides. Entry or exit by an entirely hidden person cannot be recovered.

## Review method

I screened 13 additional front views. I selected eight windows in seven recordings including a single and an empty control. Four windows are from previously unused videos. Four are from videos previously used for doorway work. I marked approximate foot crossings visually from sampled frames before testing these windows. These estimates lack independent human review. The [reference CSV](crowds.csv) gives zero-based starts, exclusive ends and ambiguous cases. Every frame in each window was processed with a fresh tracker per window. Times in [evidence](crowd-events.csv) use original clip seconds at 25 fps.

A grouped crossing has another reference crossing in the same direction within 20 frames in that window. This measures temporal clustering, even when walkers are unrelated. Match separately by direction and window, one to one within ±20 frames, maximizing matches then minimizing timing error. This cannot confirm individual identities. Both candidate settings were compared on the same sample and the better one selected. Treat these numbers as exploratory.

| Sample | Before | After | Grouped before → after |
|---|---:|---:|---:|
| New recordings | 11/14 | 13/14 | 6 → 7 of 8 |
| Earlier doorway recordings | 12/20 | 13/20 | 9 → 10 of 16 |
| Combined entries | 10/17 | 13/17 | 7 → 9 of 12 |
| Combined exits | 13/17 | 13/17 | 8 → 8 of 12 |
| Combined crossings | 23/34 | 26/34 | 15 → 17 of 24 |

Zero unmatched predictions in either setting with the established tolerance. Recall rose from 67.6% to 76.5% and F1 from 80.7% to 86.7%. A second model pass on a cropped view (`dual`) only reached 24/34 and 15/24 grouped at roughly twice the inference work. It stays in the benchmark. With a tighter ±10 frames the main comparison gives 23 versus 25 matches, zero versus one extra. The entry at 54.00 s in TwoEnterShop2 was counted at 54.68 s. ShopAssistant1 recovered entries at 58.80 and 60.16 s. TwoLeaveShop2 still missed half of four crossings.

Separately, the two previous validation clips served as development data for experimenting with crops, inset and gap duration. Full replay scored 25 → 26 of 36. [Three other earlier full clips](crowd-regression.csv) scored 16 → 17 of 24 with no extras. ThreePastShop1 stayed at 5/12. In that clip the tightly overlapping trio had one matched entry and zero matched exits. Avoid interpreting a single box as a known group size.

## Reproduction

Use the existing isolated Python 3.12 test environment with telemetry declined and OS network denial during inference. This run used the Mac test environment with OpenVINO 2026.5.1. Production Windows and Linux pins are unchanged. Place the listed public files under .local/caviar using the hash manifest names. Run from the project root.

- `python benchmark_crowds.py` regenerates the selected windows and development evidence.
- `python benchmark_crowds.py --regression` regenerates the earlier three full clips.
- `python benchmark_scores.py` summarizes both CSVs using the standard library.
- For blind review use `python review_crossings.py ShopAssistant1 --frame 1390` locally with a GUI. Mark entries with E and exits with L. Add `--marks` only for comparison after an independent pass.
