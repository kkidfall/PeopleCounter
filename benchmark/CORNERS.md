# Crowded booth crossings and camera timing in 0.9.8

[Walk test](../STUDIO.md#check-camera-timing) · [CAVIAR standard event log](map-pairs-98-standard.csv) · [CAVIAR with recovery](map-pairs-98.csv) · [EXCON video review](excon/floor-98-review.html) · [Standard audit](corner-audit-off.csv) · [Recovery audit](corner-audit-on.csv)

**The two real views matched five more crossings with one fewer extra at the main timing tolerance.** All five gains came from one crowded sequence. The 95% figure describes recall on repeated group marks only. It does not establish group precision or show-wide accuracy. The annotations are assistant visual estimates used during development. There was no independent human review.

## Comparison at ±0.8 seconds

| Input and mode | Matched | Missed | Extra | Event F1 |
| --- | ---: | ---: | ---: | ---: |
| CAVIAR, two real views, standard | 199 → 204 | 35 → 30 | 44 → 43 | 83.4% → 84.8% |
| CAVIAR, recovery on | 204 → 209 | 30 → 25 | 44 → 43 | 84.6% → 86.0% |
| EXCON, simulated delayed views, standard | 89 → 89 | 11 → 11 | 16 → 15 | 86.8% → 87.3% |
| EXCON, simulated delayed views, recovery on | 90 → 90 | 10 → 10 | 16 → 15 | 87.4% → 87.8% |
| EXCON, partial views and outages, either mode | 82 | 18 | 24 | 79.6% |
| EXCON, one view or three identical copies | 84 | 16 | 21 | 82.0% |

The baseline for standard counting is 0.9.7 with recovery off, which used the 0.9.6 tracker. Each comparison holds the recovery setting fixed. Standard counting applies to scheduled shows. Experimental recovery must be started manually on a visitor-only map. The individual Live counters and the older Live booth total use separate logic.

| CAVIAR with recovery | Visual marks | Matched | Extra | App counts |
| --- | ---: | ---: | ---: | ---: |
| In | 117 | 98 → 101 | 16 → 16 | 114 → 117 |
| Out | 117 | 106 → 108 | 28 → 27 | 134 → 135 |

Matching totals can hide errors. The latest entry total equals the visual total because 16 misses cancel 16 extras. The latest exit total increased because the tracker gained two matches while removing one extra. On these data, combined recall is 89.3% and precision is 82.9%. Of the references matched by at least one camera alone, the combined map now misses 11, down from 14. It also matches 11 references missed by both solo trackers. Two marks detected separately by both cameras still go missing after combining them.

For the simulated EXCON delays with recovery, the app recorded 46 in and 59 out against 44 in and 56 out. It matched 39 in and 51 out. The outdoor closing window accounts for 13 of 15 extras, down from 14 of 16. There was no gain on partial coverage. [Before](excon/floor-97.csv) · [After](excon/floor-98.csv) · [After with recovery off](excon/floor-98-standard.csv)

## Review the five additional matches

All are in OneStopMoveEnter1, frames 870–1089. The group rule marks each member of a same-direction cluster of at least three reference crossings within 20 frames. With either recovery setting, matched group marks rose from 53/60 to 57/60. Twenty group marks were scored three times. The four new group matches are marked below. No identity labels exist to assign extras reliably to groups or individuals.

| Direction | Group | Offset | Visual frame · seconds | App frame · seconds |
| --- | --- | ---: | --- | --- |
| In | Yes | 1 | 925 · 37.000 | 937 · 37.480 |
| In | Yes | 2 | 943 · 37.720 | 938 · 37.520 |
| Out | Yes | 2 | 968 · 38.720 | 956 · 38.240 |
| Out | Yes | 1 | 976 · 39.040 | 958 · 38.320 |
| In | No | 0 | 992 · 39.680 | 987 · 39.480 |

Three group misses remain in this same window in both modes. Offset 0 missed the entry at 37.720 s and the exit at 39.040 s. Offset 2 missed the entry at 37.000 s. All three matched in at least one other pass, so the sampling phase still matters.

Times are on the front camera clock. Subtract 77 frames for this corridor view. These are newly matched references after one-to-one assignment. In close groups, a new prediction can change which reference matches a previous prediction. [Original estimates](booth.csv) · [Earlier recovery events](map-pairs-97.csv) · [Earlier standard events](map-pairs-96.csv)

## Changes and failure cases

- The map uses the recent paired update rate. Four paired observations must span at most 3/7 second. Repeated identical views cannot activate the new rules.
- A crossing near a corner can be hidden by the neutral margin of the neighboring edge. With three nearby observations, the tracker can confirm that entry from two successive positions inside, both clear of the actual crossed edge, with continuing motion and a recent outside observation. A shallow step into the margin of the crossed edge alone is insufficient.
- A sudden, poorly predicted switch between cameras across the middle of an edge can start a new track. The prior track and staff decisions end there. The rule requires mutual projected visibility, other observations, a gap over 220 ms through 650 ms and an abrupt displacement. Rapid real motion can still be lost. A broader version lost three previous matches at eight updates per second and was discarded.
- A moving track and a stationary track can remain separate at the wider 42–80 cm merge distance when the two views separately support recent positions and motion. Both signals are uncertain for staff voting. The 70 cm synthetic passing test now counts one entry. This change alone had no measurable benefit on the recorded replays. Very close or poorly registered positions can still merge.
- Frame spread above 150 ms discards pending recovery candidates and resets its qualifying sequence. Regular counting continues. A frame can be delayed before it reaches the computer. Neither the live timing display nor a good score guarantees physical synchronization.

## Timing sensitivity

No previously matched reference was lost at either tolerance in the two audits. At ±0.4 seconds with recovery, the paired tracker went from 159 matches and 89 extras to 162 matches and 90 extras. On delayed EXCON it stayed at 49 matches with 57 → 56 extras. At ±0.8 seconds the alternate CAVIAR update rates with recovery gave the following results.

| Updates/s | Repeated marks | Matched | Extra |
| ---: | ---: | ---: | ---: |
| 5 | 390 | 282 → 282 | 58 → 58 |
| 6.25 | 312 | 245 → 245 | 47 → 47 |
| 7 | 234 | 186 → 186 | 46 → 45 |
| 8 | 234 | 194 → 196 | 48 → 49 |
| 9 | 234 | 199 → 204 | 48 → 49 |
| 10 | 234 | 200 → 204 | 61 → 62 |

These are repeated samples of the same footage. At 5 and 6.25 Hz the replay uses every fifth and fourth frame across all offsets. At integer rates of 7–10 Hz it samples the latest available frame on a fixed clock with three initial offsets. The audits identify the recording frame rate in the fps column and the test rate in the case name.

## Reproduction and sources

The replays reuse local anonymous foot positions from the same OpenVINO detector with cutoff 0.55. No new model inference was needed to score the recordings. For [CAVIAR](PAIRS.md), the EC-funded CAVIAR project, IST 2001 37540, CC BY-SA, the 15 windows from eight pairs contain 5,744 aligned frame pairs. The main test samples every third frame at 25 fps. Its 78 visual estimates appear in three passes. For [EXCON by Gpkp, CC BY-SA 4.0](excon/README.md), each real single-angle video supplies the same measurements to the simulated views. Five windows have 25 estimates, six uncertain, repeated four times at 30/4 Hz. The simulated delays are 0, 2 and 4 source frames with small position offsets. The partial case masks image regions and intermittently blanks one view. These tests cannot measure real three-view occlusion or USB timing.

Pair events only within the same clip, window, direction and pass. Maximize one-to-one matches, then minimize timing error. Count unmatched references as misses and unmatched predictions as extras. F1 is twice the matches divided by the sum of reference and prediction counts. The in-app manual check allows ±1.25 seconds to accommodate observer taps. Report that separately.

Use the existing offline environment and [cache checksums](RECOVERY.md#interpretation-and-reproduction). The audit without --slower only needs the CSV files. The interactive review needs the local WebM files for playback.

```sh
python benchmark_map_pairs.py --replay
python benchmark_floor.py --replay
python benchmark_map_audit.py --corners --slower
python benchmark_map_audit.py --corners --recovery --slower
python benchmark_map_audit.py --corners --recovery --views
```

For the next evaluation, freeze this version before collecting independent observer counts. Score Open A, Open C and the core separately. Include groups walking side by side, simultaneous opposing crossings, long stops behind furniture and staff re-entry. Check precision and recall separately for both directions. At 223 matches on these 234 marks, at most 11 extras would be compatible with 95% precision.
