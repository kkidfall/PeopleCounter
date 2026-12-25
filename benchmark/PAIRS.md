# Paired camera evaluation

[0.9.12 calibration and obstruction results](SPATIAL.md) · [0.9.11 timing](SYNC.md) · [0.9.10 groups and overlap](GROUPS.md) · [0.9.8 crowded crossings](CORNERS.md) · [0.9.7 recovery results](RECOVERY.md) · [0.9.6 overlap results](OVERLAP.md) · [0.9.5 floor map comparison on these same pairs](MAP-PAIRS.md)

[Open the local report](comparison.html) · [Configure a pair](../TRACKING.md) · [Earlier source and annotation method](README.md)

See the [follow-up on guarded counting](GUARDED.md) for the latest comparison. The results below describe the original policies.

## What the data supports

On the same 78 visually estimated events, the classic front camera matched 56 without extras. Adding a second view in assist mode matched 66 with six extra predictions. Entry matches moved from 29 to 31 of 39 and exit matches from 27 to 35 of 39. The assisted system reported 36 entries and 36 exits because five extra entries and one extra exit coincided with misses. Equal totals can conceal considerable error.

In the 20 events clustered in groups of at least three, the front view matched 10 and assistance matched 14. The corridor view matched 20 but also overcounted elsewhere. The 20 events all come from the development clips. At ±0.4 seconds the combined assist result was 61 of 78 with 11 extras and 11 of 20 clustered events. Counting every unmatched event from either angle matched 75 of 78 at ±0.8 seconds but added 34 unmatched predictions. These results do not establish 95% reliable counting.

| Classic tracker at ±0.8 s | Reference | Front matches / extras | Assist matches / extras |
|---|---:|---:|---:|
| Three crowded windows | 24 | 14 / 0 | 18 / 1 |
| Other shared frames of those recordings | 22 | 17 / 0 | 18 / 3 |
| Six windows from five further camera pairs | 32 | 25 / 0 | 30 / 2 |

The first two rows informed development. The last row used the same fixed rules after their selection. Those front views had already been used in earlier single-camera work. This is neither independent human validation nor a production accuracy estimate. Separate camera placement made more difference than changing trackers. The second angle provides more separation for side-by-side people while giving poorer depth resolution. An imperfect map, varying box bottoms and frame timing can produce duplicates. Confirm by staging a separate test with real floor measurements and human observers.

## Reproduction

The [University of Edinburgh CAVIAR archive](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA1/) describes simultaneous corridor and frontal views that may begin at different times. Credit to the EC-funded CAVIAR Project, IST 2001 37540, Creative Commons BY-SA. The archive does not specify a version in the text. The local corridor files retain the cor suffix. The unchanged public files were checked against [recorded SHA-256 hashes](videos.sha256) before processing. Frame numbers in results use the front video clock. On the corridor side subtract the listed number of frames to locate the equivalent event.

| Corridor source | Offset in frames | Front window, end excluded |
|---|---:|---|
| [ThreePastShop1](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/ThreePastShop1cor/ThreePastShop1cor.mpg) | 78 | 1100–1250 |
| [ThreePastShop2](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/ThreePastShop2cor/ThreePastShop2cor.mpg) | 77 | 480–640 |
| [OneStopMoveEnter1](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/OneStopMoveEnter1cor/OneStopMoveEnter1cor.mpg) | 77 | 870–1090 |
| [ShopAssistant1](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/ShopAssistant1cor/ShopAssistant1cor.mpg) | 76 | 1390–1590 |
| [ShopAssistant2](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/ShopAssistant2cor/ShopAssistant2cor.mpg) | 78 | 3380–3600 |
| [TwoEnterShop1](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/TwoEnterShop1cor/TwoEnterShop1cor.mpg) | 78 | 1280–1470 |
| [TwoEnterShop2](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/TwoEnterShop2cor/TwoEnterShop2cor.mpg) | 78 | 230–480 and 1280–1460 |
| [TwoLeaveShop2](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/TwoLeaveShop2cor/TwoLeaveShop2cor.mpg) | 77 | 275–450 |

Offsets were estimated visually from burned-in clocks at 25 fps. A frame or two of residual uncertainty can remain. The remaining test includes each of the first three recordings from the first shared frame up to its window and from the window end through the last front frame. Trackers restart per window. The initial unshared front portion is excluded, including two earlier exits in ThreePastShop1. The other five pairs use only the table windows. This totals 5,744 pairs of frames. The paired evaluation uses the previously recorded front-view crossing annotations. The observer did not change them after seeing the second camera.

Floor corners were estimated visually on synchronized views. Front points at 720 × 540 are (197,266), (326,266), (334,326), (189,326). Corridor points in corresponding physical order are (88,435), (99,377), (441,377), (456,435). They map to a nominal 300 × 150 unit rectangle with margin 8. These are approximate calibration units. The true physical dimensions are unknown. All variants use the same person detector and overlap setting. Heads are excluded in the paired test. Raw union and nearest-boundary union use 0.6 s and 75 units. Assist uses 0.8 s and 75 units at the perimeter. The policies and time settings differ, so their comparison does not isolate any single parameter.

The three replay commands are `python benchmark_pairs.py`, `python benchmark_pairs.py --remaining` and `python benchmark_pairs.py --check`. The audit files repeat each tracker's total skipped, held and added over both directions in each direction row. Read those fields once per tracker per window. Union scoring uses its lower estimate. Ambiguous cases use the primary time for possible pairs, retaining the other view's time for additional predictions. Source video inference ran with networking denied and telemetry declined on the existing Mac CPU test environment. The [automatic report](../compare.py) also covers eight configurations over a separate 9,541-frame single-camera replay.

## Worker checks

The physical camera paths were never opened. Two concurrent file workers processed aligned, temporary MJPEG transcodes of the first trio segment. Four calibration clicks per view were simulated through the actual local calibration functions. The two workers reported 1/1 and 3/3 in/out and the assisted aggregate reported 3/3 with ambiguity flagged. On the original MPEG files in the benchmark that trio scored 4 of 6 with assist. Re-encoding and using worker reception times can change results. Use original-file scores for comparison.

A second worker check used a mirrored duplicate of TwoLeaveShop1 with a deliberate blackout. One paired entry and one single-view exit persisted after database reopen in union mode. This checks plumbing under controlled loss. Only the synchronized CAVIAR footage tests genuinely different views. No private frames were captured, stored or transmitted.
