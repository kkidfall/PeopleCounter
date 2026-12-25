# Floor calibration and obstructions · 0.9.11 → 0.9.12

[Watch the EXCON crossings locally](excon/floor-912-review.html) · [Standard totals](spatial-totals-standard.csv) · [Recovery totals](spatial-totals-recovery.csv) · [Check floor alignment](../STUDIO.md#check-floor-alignment) · [Compare heatmaps on a simulated floor](../dist/0.9.12/Heatmap-comparison.html)

**Overall event F1 rose from 86.9% to 89.4% for scheduled counting and from 87.7% to 90.2% with optional recovery.** Both settings gained six matches and removed 12 extras on the primary replay. The split between entries and exits got worse. The results do not establish 95% accuracy at a new booth.

## What changed

The calibrated floor map now checks for small, consistent discrepancies in where two cameras place feet on the shared floor. It also resets a disputed side change when a different camera appears to pick up the wrong person after a gap in a crowd. A separate safeguard can reconnect an anonymous track after a longer obstruction. Live camera counters and the separate Live booth total use other logic. Scheduled operation uses standard counting. Optional overlap recovery requires a manually started visitor-only map.

- **Floor alignment.** Each camera is compared directly with the lowest numbered camera in the first eligible set. Learning needs complete, sufficiently frequent samples with at most 150 ms of skew. Mutual nearest neighbours must be within 34 cm with a 30 cm lead over alternatives. The app retains up to 64 offset samples per comparison for up to eight seconds, with 20 cm bins for the reference positions. It requires 36 samples across at least six updates, spread across the floor away from a single line.
- **Small corrections.** The median translation must be over 5 and under 20 cm, with median deviation at most 7 cm. Half that translation, capped at 8 cm, must improve median agreement on both the whole sample and the latest 12 pairs. An accepted shift is fixed for the run and its sample buffer is cleared. The displayed median gap describes selected nearby pairs before correction. Large errors, scale, perspective, camera motion and hidden sensor delays require a fresh walk and floor check. No saved points, preview outlines or images change. [Example with two simulated offsets](../dist/0.9.12/Floor-alignment-demo.png)
- **Long gaps.** The ordinary timeout is 1.4 seconds. A stable anonymous track with five clear observations, at least three supported by multiple views, can reconnect up to three seconds after the last sighting. Two shared cameras must support an isolated return with a plausible trajectory or a nearby stop on the same side. Competing tracks, close neighbours, ambiguous multi-edge jumps and staff evidence block reconnection. A change of side needs a follow-up observation within 220 ms. The app flags a possible reconnection and never credits heat, movement or a guessed crossing during the blind interval. Elapsed visit time can span it. A different person following the same path can still be confused with the original walker.

## Same footage, same scoring

The primary comparison follows the [previous timing audit](SYNC.md). It pools one real pair scenario and one partial-overlap scenario. Repeated passes test sensitivity to update timing. There are **103 distinct visual crossing estimates**, yielding **334 scoring opportunities**. The estimates are the assistant's own annotations on development footage, without independent human review. The footage has informed tuning. No private recordings, physical cameras or additional models were used.

- [CAVIAR, sources and licenses](PAIRS.md). Eight real camera pairs from a shopping corridor, 15 windows and 5,744 aligned frame pairs. Credit to the EC-funded CAVIAR project, IST 2001 37540, CC BY-SA. The original 78 marks repeat at three offsets of a 25 fps clock, approximately 8.33 map updates per second. Landmarks and the 300 × 150 floor scale are approximate.
- [EXCON, sources and licenses](excon/README.md). Gpkp, CC BY-SA 4.0. Three real tradeshow recordings from one angle apiece, five windows and [25 marks](excon/visual.csv), six uncertain. Four offsets at 30 fps give 7.5 updates per second. The two additional views are simulations of the same detection stream. Arrival offsets are 0, 2 and 4 frames. Position shifts are (0, 0), (−9, 8) and (9, −8) in illustrative floor units. Partial overlap also crops views one and two and blanks the third for 16 of every 60 frames. The delayed case lacks these extra restrictions and is scored separately.
- Replays used the same verified cached OpenVINO detections, 0.55 confidence threshold, crops, original mapping and boundaries. No new detector pass was needed. Each mark can match one prediction of the same direction within ±0.8 s in the same window and sampling pass. Ordered matching maximizes matches, then minimizes timing error. F1 is twice the matches divided by marks plus predictions. An extra can be a duplicate, timing error, detection error or annotation discrepancy. Group timing does not verify individual identities.

| Event time at ±0.8 s | Matched | Missed | Extra | F1 |
| --- | ---: | ---: | ---: | ---: |
| Real pair, standard | 206 → 206 | 28 → 28 | 36 → 29 | 86.6% → 87.8% |
| Real pair, recovery | 211 → 211 | 23 → 23 | 36 → 29 | 87.7% → 89.0% |
| Tradeshow partial, either | 88 → 94 | 12 → 6 | 13 → 8 | 87.6% → 93.1% |
| **Pair + partial, standard** | **294 → 300** | **40 → 34** | **49 → 37** | **86.9% → 89.4%** |
| **Pair + partial, recovery** | **299 → 305** | **35 → 29** | **49 → 37** | **87.7% → 90.2%** |
| Tradeshow delayed, standard | 90 → 90 | 10 → 10 | 13 → 13 | 88.7% → 88.7% |
| Tradeshow delayed, recovery | 91 → 91 | 9 → 9 | 13 → 13 | 89.2% → 89.2% |
| Pair + delayed, recovery | 302 → 302 | 32 → 32 | 49 → 42 | 88.2% → 89.1% |
| Tradeshow single or identical copies | 84 → 84 | 16 → 16 | 21 → 21 | 82.0% → 82.0% |

Every previously matched visual mark in the primary comparison still matched. With recovery, recall rose from 89.5% to 91.3% and precision from 85.9% to 89.2%. Reaching 95% on both measures would require at least 318 matches with at most 16 extras at that match count. The delayed simulation gained and lost two marks with recovery, three each in standard mode.

### Why direction still matters

| Pooled, recovery on | Visual | App total | Matches | Misses | Extras |
| --- | ---: | ---: | ---: | ---: | ---: |
| Entering | 161 | 159 → 150 | 142 → 142 | 19 → 19 | 17 → 8 |
| Leaving | 173 | 189 → 192 | 157 → 163 | 16 → 10 | 32 → 29 |

Fewer extra entries canceled the missed entries. More genuine exits matched while 29 extra exits remained. In standard mode the split also worsened, from 154 in / 189 out to 145 in / 192 out. The next priorities are the 19 missed entries and 29 extra exits with recovery. Validate separately with an independent observer on the real three-camera booth. Apparent agreement in a grand total can hide errors in both directions.

### Groups and specific crossings

- The real pair still matched 59/60 repeated group marks (29/30 entries and 30/30 exits). These belong to same-direction clusters of at least three within 0.8 s. In the three crowded windows with recovery, including stragglers and extras, F1 rose from 92.7% to 94.0% (70/72 matched and nine extras reduced to seven).
- EXCON's trio stayed at 24/24 with no extras. The five-walker window with partial overlap went from 33/40 to 36/40, or 90.4% to 94.7% F1. Combined, both aisles moved from 57/64 to 60/64 with no extras, or **94.2% to 96.8% F1**. Recall was 93.8%. The delayed version moved from 59/64 to 60/64.
- All six newly matched partial-overlap marks were exits. The east aisle reference at frame 282 (9.400 s) matched in three more passes at frames 292, 289 and 290. Outdoor closing frame 1184 (39.467 s) matched at 1200 and 1197 in two more passes. Frame 1195 (39.833 s, uncertain) matched at 1202 in one more pass. These are three distinct visual marks. Matching may reassign predictions within a group. Entry frame 198 in the east aisle still missed all four passes. Outdoor exit 1184 missed passes 2 and 3.
- Seven predictions disappeared from the real pair with recovery. Examples include the exit at frame 3561 of ShopAssistant2 (142.44 s) and frame 411 of TwoEnterShop2 (16.44 s), both in pass 1. [Old real pair](map-pairs-911.csv) · [New real pair](map-pairs-912.csv) · [Old EXCON](excon/floor-911.csv) · [New EXCON](excon/floor-912.csv)

## What helped and what failed

[Individual feature checks](spatial-components.csv) kept the other changes enabled. None of the 45 real paired passes accepted a constant floor shift. Their improvement came from rejecting disputed handoffs. On EXCON partial, 13 of 20 passes adjusted both simulated secondary views, three adjusted one and four adjusted neither. Enabling translation alone on top of the other changes moved 88 matches to 94 and 11 extras to eight. With simulated delays alone it left matches unchanged at 90 and raised extras from 11 to 13. [Standard calibration details](spatial-fits-standard.csv) · [Recovery details](spatial-fits-recovery.csv)

**No eligible long reconnections occurred in the unmodified replay.** In a separate standard-mode stress test all observations disappeared for 1.6 or 2.4 seconds starting 1.5 seconds into each seven-second cycle. Camera clocks, ticks and references continued. This simulates a complete blind interval. The changes below include the calibration and handoff safeguards.

| Input | 1.6 s blind, F1 | 2.4 s blind, F1 | Possible reconnections at 1.6 / 2.4 s |
| --- | ---: | ---: | ---: |
| Real pair | 70.3% → 70.8% | 51.9% → 52.4% | 0 / 0 |
| Tradeshow partial | 59.5% → 65.4% | 29.7% → 35.4% | 20 / 0 |
| Tradeshow delayed | 64.2% → 63.4% | 32.1% → 34.1% | 36 / 34 |

The delayed case regressed with 1.6 s gaps, losing five matches and gaining four. The 90 possible reconnections have no identity labels. Restoring the old timeout alone left the event scores unchanged on these trials. [Masked event frames](occlusion-events.csv) · [All results](occlusion-audit.csv) · [Possible reconnections](occlusion-fits.csv)

In the [controlled synthetic tests](../tests/test_spatial.py), a single walker or three walkers 120 cm apart crossed in either direction at 96 cm/s. Three views at 8 Hz lost them for 1.5, 2, 2.5 or 3 seconds between measured positions. They returned 375 ms beyond the crossing and confirmed at 500 ms. The old tracker matched 0/32 and the new tracker 32/32. A 3.25 s gap, one flash on return, a single camera or three competing walkers were rejected. These ideal paths establish that the feature can work under controlled conditions. They cannot validate a person disappearing behind real furniture.

### A fixed blind patch beside a display

In four separate trials per window, hide a rectangle crossing each edge in turn. The mask spans the middle 60% of the edge, from 80 nominal cm outside to 20 cm inside. It hides observations from either the first view alone or every view. This is a controlled floor mask applied to measured points. It cannot model actual sight lines behind furniture. Every pass is included even if the view already missed that strip. [Per-edge scores and number of points hidden](display-audit.csv)

| Standard F1, all four edge trials pooled | Only view 1 masked | All views masked |
| --- | ---: | ---: |
| Real pair, 936 repeated marks | 85.3% → 86.1% | 79.9% → 80.3% |
| Tradeshow partial, 400 | 82.9% → 88.8% | 82.5% → 87.3% |
| Tradeshow delayed, 400 | 87.9% → 88.8% | 83.0% → 83.0% |

With only one view masked the new real pair matched 799 marks. With both masked it matched 699. In those two cases it lost three and six matches versus the old tracker, while removing 23 and 17 extras respectively. No long reconnections qualified. Keeping the counting edge visible from a second angle is particularly important where a display can block approaching feet.

## Timing checks and reproduction

Event time estimates when someone crossed. Confirmation time is when the tracker returned the count in replay, excluding physical buffering, inference time, staff review and screen refresh. At ±0.8 s pooled confirmation F1 went from 86.0% to 88.5% in standard mode and 85.6% to 88.2% with recovery. At the stricter ±0.4 s on event time, recovery F1 went from 69.4% to 69.6% on the real pair (two fewer matches), 53.7% to 58.4% for partial overlap and 63.7% to 68.6% for delayed views.

Standard-mode delay trials added 120, 160, 200 and 240 ms to one real camera at a time. Across 1,872 repeated marks, event matches stayed at 1,592 and extras fell from 324 to 274 (84.1% to 85.2% F1). Confirmation matches fell from 1,520 to 1,517, with extras down from 396 to 349 (80.3% to 81.2%). On the paired rate checks at 5, 6.25, 7, 8, 9 and 10 updates per second, both modes retained all previous matches at ±0.8 s. At ±0.4 s the 9 Hz test lost one.

[Standard audit](spatial-audit-standard.csv) · [Recovery audit](spatial-audit-recovery.csv) · [Event and confirmation frames, standard](spatial-clock-standard.csv) · [Event and confirmation frames, recovery](spatial-clock-recovery.csv)

Run from the project folder with external networking blocked and the existing Python environment. The position caches are local test inputs excluded from source distribution. The scripts verify both SHA-256 values in [benchmark_groups.py](../benchmark_groups.py) and reproduce the preceding primary event logs before scoring the update. Local video review also needs the [original EXCON files](excon/inputs.sha256). It defaults to the delayed simulation. Choose partial overlap for the main comparison.

```sh
.venv-mac-retry/bin/python -B benchmark_spatial.py standard --stress
.venv-mac-retry/bin/python -B benchmark_spatial.py recovery --stress
.venv-mac-retry/bin/python -B benchmark_spatial.py obstructions
.venv-mac-retry/bin/python -B benchmark_spatial.py components
.venv-mac-retry/bin/python -B benchmark_spatial.py displays
.venv-mac-retry/bin/python -B -m unittest discover -s tests -p 'test_spatial.py'
node --test tests/test_heatmaps.cjs
```

The 0.9.11 and 0.9.12 tracker modules from the local Mac packages separately reproduced the main event logs, both with recovery and without. The real three-angle booth, employee exclusion accuracy, USB latency and unscripted obstructions still require independent measurements.
