# Camera overlap and missed crossings · 0.9.5 to 0.9.6

[Optional recovery in 0.9.7](RECOVERY.md) · [Review EXCON video](excon/floor-96-review.html) · [Before](map-pairs.csv) · [After](map-pairs-96.csv) · [Match retention](overlap-audit.csv) · [Combined and individual views](overlap-views.csv) · [Earlier single-camera study](#overlapping-walkers-at-a-booth)

**The two real angles improved from 81.4% to 83.4% event F1.** The new replay kept all 193 earlier matches, recovered six and produced three fewer extra counts. A 95% result remains unverified. This study covers floor map crossings. The individual Live counters and separate Live booth total use other logic.

## What changed in the counts

The same visual estimates were scored at different sampling offsets. These are development samples I used to choose the rules. The offsets reuse people, timings and detector results. No independent human reviewer has confirmed these annotations. A match requires one crossing in the same direction and window within the stated time. The scorer maximizes the number matched in chronological order and then minimizes timing error. An extra can mean a duplicate, a timing disagreement, a detection error, a wrong direction or an incomplete annotation.

| View setup | Matched | Missed | Extra | Recall | Precision | Event F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| CAVIAR front | 145 | 89 | 0 | 62.0% | 100% | 76.5% |
| CAVIAR corridor | 177 | 57 | 23 | 75.6% | 88.5% | 81.6% |
| CAVIAR both | 193 → 199 | 41 → 35 | 47 → 44 | 82.5 → 85.0% | 80.4 → 81.9% | 81.4 → 83.4% |
| EXCON one or three identical copies | 84 | 16 | 21 | 84% | 80% | 82.0% |
| EXCON three delayed copies | 83 → 89 | 17 → 11 | 26 → 16 | 83 → 89% | 76.1 → 84.8% | 79.4 → 86.8% |
| EXCON partial overlap and outages | 78 → 82 | 22 → 18 | 28 → 24 | 78 → 82% | 73.6 → 77.4% | 75.7 → 79.6% |

At ±0.8 seconds, recall is matched crossings divided by visual marks and precision is matched crossings divided by app crossings. F1 is twice the number matched divided by the sum of marks and predictions. In the paired case 95% recall would require at least 223 of 234 marks, another 24. At 223 matches, 95% precision would allow at most 11 extras.

**Does combining cameras still miss people?** Yes. In the paired recordings, 209 marks matched at least one individual camera. The combined map missed 19 of those, down from 25. Nine were matched by both cameras individually and still missed in the combined count. The combined map also found nine marks that neither matched alone. Compared with the single EXCON view, the delayed simulation gained seven and lost two. Partial overlap gained three and lost five. The last case still scores lower than the original view. A timing match cannot establish a person's identity.

## Timing, direction and groups

| Setup | Marked in / out | App in / out | Matched in / out | Extra in / out | F1 at ±0.4 s |
| --- | --- | --- | --- | --- | --- |
| CAVIAR both | 117 / 117 | 108 / 132 → 109 / 134 | 89 / 104 → 93 / 106 | 19 / 28 → 16 / 28 | 62.9 → 64.6% |
| EXCON delayed | 44 / 56 | 47 / 62 → 45 / 60 | 34 / 49 → 38 / 51 | 13 / 13 → 7 / 9 | 38.3 → 46.8% |
| EXCON partial | 44 / 56 | 46 / 60 → 46 / 60 | 32 / 46 → 34 / 48 | 14 / 14 → 12 / 12 | 39.8 → 44.7% |

The in and out breakdown uses ±0.8 s. At ±0.4 s the combined replays retained all prior matches but many crossings fall outside that tighter window. Correct totals can hide offsetting errors. In the paired group test, 52 of 60 repeated visual marks matched before and 53 after. Groups mean at least three same-direction marks in 20 frames. This is group recall. A group-specific false positive rate cannot be inferred from membership of the reference marks alone.

| Real recording | Matches | Misses | Extra |
| --- | ---: | ---: | ---: |
| OneStopMoveEnter1 | 62 → 63 | 16 → 15 | 17 → 14 |
| ShopAssistant1 | 12 → 12 | 6 → 6 | 3 → 3 |
| ShopAssistant2 | 12 → 14 | 6 → 4 | 3 → 4 |
| ThreePastShop1 | 21 → 23 | 9 → 7 | 7 → 7 |
| ThreePastShop2 | 29 → 30 | 1 → 0 | 3 → 3 |
| TwoEnterShop1 | 12 → 12 | 0 → 0 | 3 → 3 |
| TwoEnterShop2 | 33 → 33 | 3 → 3 | 9 → 8 |
| TwoLeaveShop2 | 12 → 12 | 0 → 0 | 2 → 2 |

The largest remaining EXCON error is at outdoor closing. The delayed simulation recorded 20 hits, 4 misses and 14 extras. The partial simulation recorded 16 hits, 8 misses and 13 extras. This scene and the nine paired misses shared by both individual trackers deserve separate review before expanding merge distances.

## Changes and stress tests

- A position seen only once loses its claim after 0.5 s, or 0.3 s when the new observation comes from multiple cameras. This leaves more established tracks available for a match. Original geometric ambiguity checks still apply to staff evidence.
- A slow step up to 80 cm/s can use two measured positions beyond the line when the first is more than 2 cm across and the second clears the full 8 cm margin. It needs a common view, at least five samples and three recent observations. There is no detector threshold change, interpolated crossing or retrospective timestamp shift.
- After a gap over 0.65 s, a disputed jump in an area visible to all contributing views can restart side confirmation. This requires single-view evidence at both ends, more than one current observation, displacement over 42 cm and insufficient motion support. Plausible straight walking behind furniture is preserved in the synthetic test. A real turn during a long blind interval may still be lost.
- The refinements require distinct camera samples and four paired updates spanning at most 3/7 s. Tests before this guard lost two earlier matches at 6.25 updates/s and four at 5 updates/s despite better totals. The final guard reverts to the earlier association and crossing rules. Across all starting offsets, 6.25 Hz retained 245 of 312 with 47 extras and 5 Hz retained 282 of 390 with 58 extras, identical to 0.9.5. The tighter windows also retained all earlier matches.
- A separate fix composes two linked camera transforms in the correct order. The preview could look aligned while floor positions were wrong. A WebKit rehearsal generated three entries and two visible exits across three simulated cameras, with an intentional missing exit against six taps. Before the fix the map invented a third exit. After the fix it showed 3 in and 2 out, correctly flagging the missed tap. The in-app previous tracker comparison uses the corrected geometry for both rows. The two-angle replay has no chain and cannot measure this fix.

## Evidence and reproduction

[CAVIAR source, license and offsets](PAIRS.md) · [Visual notes](README.md) · [Earlier map method](MAP-PAIRS.md) · [EXCON source and license](excon/README.md) · [EXCON visual marks](excon/visual.csv) · [Before](excon/floor-95.csv) · [After](excon/floor-96.csv)

CAVIAR uses 5,744 aligned frame pairs in 15 windows across eight shopping corridor recordings. It repeats 78 estimates three times at 25 fps sampled every third frame. EXCON repeats 25 estimates, six uncertain, four times at 30 fps sampled every fourth frame. Its extra views simulate timing drift, shifts, cropped coverage and outages from a single recording. Neither dataset shows three independent angles at this booth.

The offline replay reused existing public-footage detections with a 0.55 cutoff. No staff comparisons were made from this footage. The old event CSVs reproduced byte for byte. In the project environment with telemetry declined and external traffic blocked, run the following commands. The first two require the existing local detector caches. The last command without the slower option needs only the saved CSVs. Video playback needs the original local EXCON files.

```sh
python benchmark_map_pairs.py --replay
python benchmark_floor.py --replay
python benchmark_map_audit.py --views
python benchmark_map_audit.py --slower
```

The [audit](../benchmark_map_audit.py) compares the same visual mark by clip, window, sampling offset, direction, frame and ordinal. The [paired tests](../tests/test_map_pairs.py) and [EXCON tests](../tests/test_excon.py) recompute the evidence from the CSVs. The [overlap rehearsal](../STUDIO.md#check-overlapping-cameras) uses ±1.25 s for human reaction time. Keep that result separate from video scoring. Before claiming 95%, repeat on independently tallied three-camera booth footage, including the two corners and Open C, with a separate test of false staff exclusions.

---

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
