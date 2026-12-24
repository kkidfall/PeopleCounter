# Angled video benchmark

## Source, reuse and scope

Credit to the EC-funded [CAVIAR project](https://homepages.inf.ed.ac.uk/rbf/CAVIAR/), IST 2001 37540. The [University of Edinburgh dataset page](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA1/) states Creative Commons BY-SA without a version in the license text. Keep attribution and share-alike obligations with reused clips or adaptations. The local test files are unchanged copies named without the "front" suffix. They are ignored by Git and excluded from the app build. No private camera material is used.

These are staged public recordings from across a Lisbon shopping centre corridor, 384 × 288 at 25 decoded frames per second. They represent an elevated, angled camera. They do not establish performance for a ceiling view or an actual trade show. A separate search did not verify a freely reusable near-vertical shop entrance set. [MERL](https://www.merl.com/research/highlights/merl-shopping-dataset) covers shopping actions and [MICC](https://www.micc.unifi.it/resources/datasets/micc-people-counting/) uses staged room flows. Neither was used.

## Reference method

The assistant visually inspected sampled video contact sheets before running detection on each set, including closer intervals around crossings. These independent-of-detector estimates are **not human-reviewed ground truth**. No official CAVIAR labels were used. The sample spacing varied from about 25–50 frames for overview to about 5–12 frames for individual events. Foot contacts, tight groups and partial occlusion make counts and times uncertain. The notes in [booth.csv](booth.csv) and [annotations.csv](annotations.csv) describe the decisions. Mark the approximate frame where the middle of the feet crosses the edge and movement continues onto the other side. Do not count first appearance, passing wholly outside, a pause, or disappearance. Someone starting inside can contribute an exit without a preceding entry.

Frames are zero-based. Divide by 25 for seconds from clip start. Match events in the same clip and direction within ±20 frames (0.8 s), one-to-one, maximizing matches then minimizing total absolute timing error. Late detections outside tolerance produce both a miss and an extra. There is no identity comparison. Close groups can match by chance. F1 is twice the number of matches divided by total reference plus predicted events. Recall is matches divided by reference events. A quiet clip contributes no true negatives. Raw totals can conceal opposite errors.

## Booth results

A virtual trapezoid on open floor to the left of the shop counted all four edges. Its corners in 720 × 540 preview pixels are (197,266), (326,266), (334,326), (189,326). All variants used person-detection-retail-0013 FP16, CPU OpenVINO 2026.5.1, the same 0.55 threshold and all frames, with network access denied and telemetry declined. The standard polygon used the box bottom. The focus trial cropped the inference input to (0,30,435,405). The inset trial used full frames, a point 5% above the box bottom, a 4-pixel neutral band, a 45-pixel association radius and up to 8 missed frames. The comparison changes these settings together.

| Set | Reference | Standard matches | Focus matches | Inset matches |
| --- | ---: | ---: | ---: | ---: |
| Two initial clips | 2 | 1 | 1 | 2 |
| Three comparison clips | 24 | 15 | 10 | 16 |
| Two fresh clips after settings were frozen | 36 | 22 | Not run | 25 |

Only the last row is fresh validation for the inset variant. The first five clips informed its selection. On fresh validation, standard produced 13 entries and 10 exits with 22 matches, 1 extra and 14 misses. Inset produced 13 entries and 12 exits with 25 matches, no extras and 11 misses. Reference was 18 in and 18 out. Recall improved from 61.1% to 69.4%, F1 from 74.6% to 82.0%. On ThreePastShop2 the inset model matched 6 of 10. On OneStopMoveEnter1 it matched 19 of 26. This tiny, single-camera sample includes ambiguous group crossings. Zero extras does not imply perfect precision in real use. The option is off by default.

Evidence for the first five clips is in [standard](booth-all.csv), [focus](booth-focus-all.csv) and [inset](booth-inset-all.csv). Final validation has separate [standard](booth-validation.csv) and [inset](booth-inset-validation.csv) logs. Each row records reference and detected frame and seconds, including missing and extra crossings.

## Original doorway comparison

The doorway comparison is separate and shares two clips with the initial booth set. The baseline used a rectangle (394,75,619,278). The directed gate spanned (619,278) to (394,278) with a 6-pixel margin and a cropped detector input (270,56,720,388). Four development clips informed this setting. The other four contained 4 annotated entries and 9 exits. The [baseline](baseline-all.csv) matched 8 of 13 with 2 extras. The [gate](door-all.csv) matched 9 of 13 with 1 extra, increasing F1 from 69.6% to 78.3%. The gate matched all four entries and five exits. Use the booth evaluation for open floor areas.

## Review and reproduction

Run from the project root. The files and hashes in videos.sha256 identify every input. For a blind human review, play the entire clip before opening the comparison CSV. For example, run `python review_crossings.py ThreePastShop2`. Space plays/pauses, A and D move one frame, J and K step one second, E and L record an entry or exit, U undoes, S saves a new independent file under .local, and Q quits. Add --door for the shop setup. Add --marks only after blind review to display the assistant estimates. A review CSV contains no images. Use a second independent reviewer to reconcile disputed crossings.

For inference use the isolated test environment with networking denied and telemetry explicitly declined. No automatic downloads are made. Run `python benchmark_videos.py --variant booth-inset --split validation` and repeat with booth. Use split all for the eight doorway clips with baseline and door. For the first five booth clips use split all with booth, booth-focus or booth-inset. Run `python benchmark/report.py` for scores. Rerunning the benchmark replaces the corresponding generated result CSV. Source annotations remain untouched. The Windows and Linux pins have not been changed.

## Direct university links
- [EnterExitCrossingPaths1front.mpg](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/EnterExitCrossingPaths1front/EnterExitCrossingPaths1front.mpg)
- [EnterExitCrossingPaths2front.mpg](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/EnterExitCrossingPaths2front/EnterExitCrossingPaths2front.mpg)
- [OneLeaveShopReenter1front.mpg](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/OneLeaveShopReenter1front/OneLeaveShopReenter1front.mpg)
- [OneLeaveShopReenter2front.mpg](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/OneLeaveShopReenter2front/OneLeaveShopReenter2front.mpg)
- [OneShopOneWait1front.mpg](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/OneShopOneWait1front/OneShopOneWait1front.mpg)
- [OneStopMoveEnter1front.mpg](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/OneStopMoveEnter1front/OneStopMoveEnter1front.mpg)
- [OneStopMoveNoEnter2front.mpg](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/OneStopMoveNoEnter2front/OneStopMoveNoEnter2front.mpg)
- [OneStopNoEnter1front.mpg](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/OneStopNoEnter1front/OneStopNoEnter1front.mpg)
- [ThreePastShop1front.mpg](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/ThreePastShop1front/ThreePastShop1front.mpg)
- [ThreePastShop2front.mpg](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/ThreePastShop2front/ThreePastShop2front.mpg)
- [TwoEnterShop1front.mpg](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/TwoEnterShop1front/TwoEnterShop1front.mpg)
- [TwoEnterShop2front.mpg](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/TwoEnterShop2front/TwoEnterShop2front.mpg)
- [TwoLeaveShop2front.mpg](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/TwoLeaveShop2front/TwoLeaveShop2front.mpg)

## Additional crowd tests

See [group crossings](CROWDS.md) for the new comparison. Additional front views screened under the same CAVIAR terms are linked below. Only the windows listed in the comparison contributed to its scores.

- [OneShopOneWait2front.mpg](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/OneShopOneWait2front/OneShopOneWait2front.mpg)
- [OneStopMoveEnter2front.mpg](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/OneStopMoveEnter2front/OneStopMoveEnter2front.mpg)
- [WalkByShop1front.mpg](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/WalkByShop1front/WalkByShop1front.mpg)
- [ShopAssistant2front.mpg](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/ShopAssistant2front/ShopAssistant2front.mpg)
- [OneStopNoEnter2front.mpg](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/OneStopNoEnter2front/OneStopNoEnter2front.mpg)
- [TwoEnterShop3front.mpg](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/TwoEnterShop3front/TwoEnterShop3front.mpg)
- [ShopAssistant1front.mpg](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/ShopAssistant1front/ShopAssistant1front.mpg)
- [OneLeaveShop1front.mpg](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/OneLeaveShop1front/OneLeaveShop1front.mpg)
- [OneLeaveShop2front.mpg](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/OneLeaveShop2front/OneLeaveShop2front.mpg)
- [OneStopEnter1front.mpg](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/OneStopEnter1front/OneStopEnter1front.mpg)
- [OneStopEnter2front.mpg](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/OneStopEnter2front/OneStopEnter2front.mpg)
- [OneStopMoveNoEnter1front.mpg](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/OneStopMoveNoEnter1front/OneStopMoveNoEnter1front.mpg)
- [TwoLeaveShop1front.mpg](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA2/TwoLeaveShop1front/TwoLeaveShop1front.mpg)

### Overlapping people

[Overlap experiment](OVERLAP.md) compares the previous 12-frame crowd setting with a second contrast-enhanced pass on the same public files, including groups with three or more crossings close together.

### Head detection

The [offline head benchmark](HEADS.md) compares the same recordings with TinyLens heads, the original overlap mode and several ways of combining them. The weights are excluded from the application build.

### Tracking and two camera views

The [local comparison](comparison.html) combines tracker results and a separate time-aligned benchmark of eight real camera pairs. See [paired methods, additional video URLs and limitations](PAIRS.md) and [tracker totals](tracker-results.md).
