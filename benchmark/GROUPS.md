# Group crossings and camera overlap · 0.9.9 → 0.9.10

[Review crossings with local EXCON video](excon/floor-910-review.html) · [Before and after with standard counting](groups-audit-standard.csv) · [With recovery](groups-audit-recovery.csv) · [Run a booth walk](../STUDIO.md#check-overlapping-cameras)

**The two crowded tradeshow aisles reached 95.9% event F1 with simulated camera delays and 94.2% with partial overlap.** The complete tradeshow replay scored 89.2% and 84.6% respectively with recovery. The two real cameras scored 87.4% overall. A 95% result for the booth remains unverified.

These are development comparisons against the same assistant-estimated crossing times used for tuning. No independent human tally was available. Replaying each event at several sampling offsets tests sensitivity to when the camera updates. It does not add visitors to the sample.

## All windows

Each row holds the recovery setting, detector outputs, camera alignment, boundaries, and timing rule fixed. The app counts crossings in each direction. F1 is twice the matched count divided by the sum of visual marks and app counts. A match requires the same direction within ±0.8 seconds, in the same clip, window and sampling pass. Each mark and prediction can match once. Ties favor the lower total timing error. Extra predictions can reflect jitter, timing differences, duplicates or an annotation error.

| Recording and setting | Matched | Missed | Extra | Event F1 |
| --- | ---: | ---: | ---: | ---: |
| CAVIAR · real camera pair, standard | 204 → 206 | 30 → 28 | 43 → 38 | 84.8% → 86.2% |
| CAVIAR · real camera pair, recovery | 209 → 211 | 25 → 23 | 43 → 38 | 86.0% → 87.4% |
| EXCON · simulated delays, standard | 89 → 90 | 11 → 10 | 15 → 13 | 87.3% → 88.7% |
| EXCON · simulated delays, recovery | 90 → 91 | 10 → 9 | 15 → 13 | 87.8% → 89.2% |
| EXCON · partial overlap and outages, either | 82 → 85 | 18 → 15 | 24 → 16 | 79.6% → 84.6% |
| EXCON · one view or three identical copies | 84 → 84 | 16 → 16 | 21 → 21 | 82.0% → 82.0% |

Scheduled sessions use standard counting. Optional recovery needs a manually started visitor-only map. It is incompatible with automatic staff exclusion. These changes apply to the calibrated floor map. Individual Live counters and the separate Live booth total use different logic.

| Recovery on | Expected in / out | App in / out | Matched in / out | Extra in / out |
| --- | ---: | ---: | ---: | ---: |
| CAVIAR | 117 / 117 | 117 / 135 → 116 / 133 | 101 / 108 → 102 / 109 | 16 / 27 → 14 / 24 |
| EXCON delayed | 44 / 56 | 46 / 59 → 46 / 58 | 39 / 51 → 40 / 51 | 7 / 8 → 6 / 7 |
| EXCON partial | 44 / 56 | 46 / 60 → 45 / 56 | 34 / 48 → 37 / 48 | 12 / 12 → 8 / 8 |

Eight missed and eight extra exits cancel in the partial-overlap total of 56. That is why the time-matched score matters. On CAVIAR, the combined tracker with recovery still missed ten marks matched by at least one solo tracker, down from eleven. Two were matched by both solo trackers. The combined tracker also matched twelve that neither solo tracker matched, up from eleven.

## Groups of three or more

The following scores include **every** crossing and extra in the named windows, including stragglers. Standard and recovery gave the same results here.

| Crowded windows | Repeated marks | Matched | Extra | Event F1 |
| --- | ---: | ---: | ---: | ---: |
| CAVIAR · three windows, two real views | 72 | 68 → 70 | 10 → 9 | 90.7% → 92.7% |
| EXCON · trio, either simulation | 24 | 24 → 24 | 0 → 0 | 100% → 100% |
| EXCON · five walkers, delayed | 40 | 34 → 35 | 0 → 0 | 91.9% → 93.3% |
| EXCON · five walkers, partial | 40 | 30 → 33 | 1 → 0 | 84.5% → 90.4% |
| EXCON · both aisles, delayed | 64 | 58 → 59 | 0 → 0 | 95.1% → 95.9% |
| EXCON · both aisles, partial | 64 | 54 → 57 | 1 → 0 | 90.8% → 94.2% |

**Group recall** uses only visual marks belonging to a cluster of at least three same-direction crossings within 0.8 s. It excludes extras because the footage has no identity labels to link extra predictions to groups. On the real pair it rose from 57/60 to 59/60 (98.3%). On EXCON it rose from 42/48 to 43/48 (89.6%) with delays and 38/48 to 41/48 (85.4%) with partial coverage. The three CAVIAR windows start at frames 1100 of ThreePastShop1, 480 of ThreePastShop2 and 870 of OneStopMoveEnter1.

## What changed

The calibrated map needs four paired updates in 3/7 second with distinct camera observations. The detector and its 0.55 threshold are unchanged.

- When a group hides the approach to the edge, two outside positions supported by the same two cameras can establish a new track's initial side. A single view needs three outside observations with the middle one clear of the margin. Each walker still needs an observed crossing. The app never estimates a count from group size.
- Shallow movement along the edge needs another observation before counting an entry. An incomplete crossing interrupted for more than 650 ms among other walkers must establish its side again. A real visitor who disappears just inside the booth can still be missed.
- A possible repeat must come from a different camera within 400 ms and 42 cm with compatible motion and mutual coverage. The tracker keeps simultaneous crossings, ambiguous candidates and walkers seen side by side in one view. It skips this filter during automatic staff decisions. Two people in very close succession seen separately can still be mistaken for one. The check uses short-lived positions in memory.

**Isolating the repeat filter** by disabling just that last check in 0.9.10 gave 40 extras on CAVIAR. Enabling it reduced that to 38 and kept every match. The other three fewer extras came from the boundary changes. The repeat filter alone had no effect on EXCON. These are unmatched events removed, with no identity evidence to prove duplication. [Standard controls](groups-duplicates-standard.csv) · [Recovery controls](groups-duplicates-recovery.csv)

## Review the changes by frame

- **CAVIAR**. Both new matches came from OneStopMoveEnter1, offset 0. The entry at frame 943 (37.720 s) matched frame 939 (37.560 s). The new exit at 957 (38.280 s) matched mark 968, freeing prediction 963 to match mark 976 (39.040 s). The entry at 925 (37.000 s) remains missed in offset 2. Subtract 77 frames to find the corresponding corridor frame.
- **CAVIAR extras removed**. In offset 1, ThreePastShop2 entry 580 and TwoEnterShop1 exit 1419. In offset 0, TwoEnterShop2 exit 413, entry 1379 and exit 1406.
- **EXCON**. Select aisle-east in the [video comparison](excon/floor-910-review.html). Delayed offset 3 added an entry at 226 (7.533 s). Partial offsets 1, 2 and 3 added one at 224, 225 and 226 (7.467–7.533 s). Partial offset 3 dropped an extra at 314 (10.467 s). The indoor window accounts for the seven other extras removed under partial coverage and both removed with delays.

| Event logs | 0.9.9 standard | 0.9.10 standard | 0.9.9 recovery | 0.9.10 recovery |
| --- | --- | --- | --- | --- |
| CAVIAR | [Before](map-pairs-98-standard.csv) | [After](map-pairs-910-standard.csv) | [Before](map-pairs-98.csv) | [After](map-pairs-910.csv) |
| EXCON | [Before](excon/floor-98-standard.csv) | [After](excon/floor-910-standard.csv) | [Before](excon/floor-98.csv) | [After](excon/floor-910.csv) |

## Timing and remaining risks

At **±0.4 seconds**, overall F1 with recovery went from 66.7% to 67.5% on the real pair, 47.8% to 48.0% on delayed EXCON and 44.7% to 45.8% on partial EXCON. The additional EXCON entries are late by that stricter rule. In the five-walker window alone, tighter F1 fell from 37.8% to 37.3% with delays and 39.4% to 38.4% with partial views. The results depend heavily on timing and uncertainty in the visual marks.

All previously matched marks remained matched at both tolerances across the two audits, including 5, 6.25, 7, 8, 9 and 10 updates/s and the [standard delay trials](timing-910.csv) with one input 120 or 240 ms late. No gains appeared at 5, 6.25 or 7 updates/s. [Timing methodology](TIMING.md)

Before relying on a 95% target, use synchronized independent views and an observer who counts entries and exits separately. Freeze alignment, the tracker and the boundary first. Include shoulder-to-shoulder groups, opposing traffic, stops, turns and furniture occlusion at Open A and Open C. Keep a fresh test separate from these tuning clips.

## Reproduce locally

Replays used cached anonymous foot positions from prior OpenVINO inference with external IP access blocked. The script checks both SHA-256 digests and verifies the complete previous event logs before writing the comparison. The 0.9.9 tracker used the same 0.9.8 event logs. Both packaged Mac trackers independently reproduced all their corresponding rows. The comparison requires the [local caches](RECOVERY.md). Playback also requires the original local EXCON files.

```sh
python benchmark_groups.py standard --stress
python benchmark_groups.py recovery --stress
python benchmark_groups.py standard --isolate-duplicates
python benchmark_groups.py recovery --isolate-duplicates
python -m unittest discover -s tests
```

- [CAVIAR source and license](README.md) · [Synchronization](PAIRS.md) · [Marks](booth.csv) · [Additional windows](crowds.csv). EC-funded CAVIAR project, IST 2001 37540, CC BY-SA. Eight shopping corridor pairs, 15 windows, 5,744 paired frames, 78 estimates repeated at three offsets at 25/3 updates/s.
- [EXCON source and license](excon/README.md) · [Marks](excon/visual.csv). Gpkp, CC BY-SA 4.0. Three single-angle tradeshow recordings, five windows, 25 estimates including six uncertain, four offsets at 7.5 updates/s. The simulated copies lag 0, 2 and 4 frames at 30 fps and shift by (0, 0), (−9, 8) and (9, −8) nominal cm. Partial overlap restricts the first two views to x below 600 and above 500 respectively on the 960-pixel image and drops the third for 16 of every 60 frames. These copies cannot reveal someone hidden from the source camera.
