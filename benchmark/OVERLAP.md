# Overlapping walkers at a booth

The [public videos](README.md) are credited to the EC-funded [CAVIAR project, IST 2001 37540](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA1/), CC BY-SA. This exercise reuses previously inspected footage and assistant visual annotations. No independent human review or new unseen sample was available. The camera looks across a Lisbon mall. Counts apply to a virtual floor polygon in that image. Sustained dense trade show traffic remains untested.

## Comparison protocol

- Seven full clips from [booth.csv](booth.csv) and eight windows from [crowds.csv](crowds.csv) cover 14 distinct files. Each run begins with empty tracks. The eight windows include a quiet control and a single walker.
- Both variants process every selected frame and share the original boxes. They use the verified Intel person-detection-retail-0013 FP16 files, score cutoff 0.55, 720 × 540 preview, four-pixel polygon margin, 5% foot inset, 45-pixel matching radius and a 12-frame missing-track limit. The [booth protocol](CROWDS.md) describes the fixed polygon and direction rules.
- The new option uses OpenCV CLAHE on each colour channel with clip limit 5 and an 8 × 8 tile grid. Cross-view matching uses one-to-one proximity and box overlap. A secondary box is eligible only if unmatched and overlapping another box in that same pass. An isolated extra detection cannot create another track. Counting still requires sustained observations across an edge.
- In each direction, match one prediction per reference crossing within ±20 frames (0.8 s). Maximize matches, then minimize timing error. Repeat with ±10 frames to expose late predictions. The 3+ subset includes every reference crossing in any same-direction triple spanning at most 20 frames. Group membership stays fixed when tightening timing tolerance. The 2+ subset also includes 3+. These are time clusters. ThreePastShop2 includes an opposing walker. A staggered trio can fall outside the 3+ rule. Matching does not prove a specific person was followed.
- Results are exploratory. The development cases were ThreePastShop1, ThreePastShop2 and OneStopMoveEnter1. The choice of a restricted second pass also used observed errors in other clips. No new images or tracks are saved. Additional boxes indicate possible separation and may include duplicates.

## Evidence and reproduction

Run from the project root with networking denied at OS level and telemetry declined in the isolated Python 3.12 test environment. The existing model checksums and [video hashes](videos.sha256) are verified before inference. This was a Mac CPU test with OpenVINO 2026.5.1. Production Windows and Linux pins are unchanged.

1. `python benchmark_overlap.py` runs the [sharpening and unrestricted contrast trials](overlap-events.csv).
2. `python benchmark_overlap.py --split-only` produces the [final comparison](split-events.csv) and [per-frame box totals](split-boxes.csv). The box audit counts footpoints strictly within x 100–430 and y 230–365 near the booth, including approaches. These are raw counts in a larger region. They are separate from entry and exit events.
3. `python overlap_scores.py` rescores the saved evidence. Add `--trials` to compare the first experiments.
4. `python verify_overlap.py` checks the integrated file worker with no preview, camera or persistent database. The [example configuration](overlap-example.json) can also be used by the feed manager.
5. For an independent visual tally use `python review_crossings.py ThreePastShop1 --frame 1128` with a local display. E and L mark crossings. Review the source before comparing against the recorded marks.

## What the extra boxes changed

In ThreePastShop1 frames 1154–1190 inclusive the tight trio was moving across the zone. The baseline returned two boxes near the booth in 1 of those 37 frames. The restricted contrast pass did so in 12. Neither returned three in that interval. The two recovered exit predictions were at 47.64 s and 48.40 s. The second matches my 47.80 s mark only with the wider timing allowance. Only one of three entries was matched by either method. The integrated feed worker finished this full clip with two entries and five exits.

In ThreePastShop2 frames 538–574, both methods returned three boxes in 9 of 37 frames. They each matched four of eight clustered crossings. In OneStopMoveEnter1 both matched three of six clustered crossings. The new mode recovered one entry in the earlier TwoEnterShop2 window at 13.60 s. Results do not establish identity continuity through occlusion.

The original sharpening trial recovered two exits but lost two entries in ShopAssistant1. Unrestricted local contrast matched 74 of 96 crossings and added one unmatched prediction. Requiring overlap in the second view removed the 38.92 s prediction in OneStopMoveEnter1. The one-to-one matcher then paired 38.60 s with the reference instead of marking it extra. These experiments were used to select the option.

## Final results

[Local chart and event times](overlap-report.html) can be regenerated with `python overlap_report.py`. The 9,541 frames include 96 reference events. The baseline matched 71 and the restricted pass matched 74 with no extras at ±0.8 s. At ±0.4 s the corresponding figures are 68 with three extras and 70 with four. The earlier eight-window sample alone went from 26 to 27 matches out of 34. The 3+ subset rose from 8 to 10 matches out of 20, entirely from exits in ThreePastShop1. Both versions still missed five of ten clustered entries. The second pass requires another inference per processed frame, plus image processing and matching. Expect reduced throughput per computer.
