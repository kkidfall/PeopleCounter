# Camera synchronization and late crossings · 0.9.10 → 0.9.11

[Review EXCON crossings on local video](excon/floor-911-review.html) · [Standard results](sync-audit-standard.csv) · [Recovery results](sync-audit-recovery.csv) · [Additional delay trials](sync-offsets.csv) · [Simulated dashboard example](../dist/0.9.11/Camera-timing-demo.png)

**Overall event F1 reached 87.7%** when pooling the real CAVIAR pair with the harder EXCON partial-overlap simulation, with optional recovery. This is 7.3 percentage points short of 95%. For scheduled operation the same combination reached **86.9%**. The cameras at the actual booth have not been tested.

## How to read these numbers

- A match is a single prediction and a single visual estimate in the same direction, window and sampling pass within ±0.8 seconds. The assignment maximizes matches, then minimizes timing error. F1 is twice the matches divided by the sum of estimates and predictions. Extra predictions include timing errors, false positives and possible duplicate counts.
- **Event time** is the app’s estimate of when someone crossed. **Confirmation time** is the first replay step when the algorithm returned the count. A correction can move a count to the right reporting minute without showing it to the operator any sooner. Confirmation excludes display refresh, physical camera buffering, staff review and actual inference time.
- CAVIAR contains two real shopping-corridor angles. EXCON is real tradeshow footage from one angle per clip. The additional EXCON views simulate timing, spatial offsets, partial overlap and missing detections. The model, 0.55 detector threshold, crops, boundaries, registration, marks and scoring windows stayed fixed.
- The same previously inferred positions were replayed offline. The assistant's visual estimates were used for development and have no independent human review. Repeated offsets measure sensitivity to sampling. They are not independent visitors. The pooled comparison uses just one EXCON scenario at a time to avoid counting the same scene twice.

## Original footage at the main tolerance

| Input and setting | Matched | Missed | Extra | Event F1 |
| --- | ---: | ---: | ---: | ---: |
| Real pair, standard | 206 → 206 | 28 → 28 | 38 → 36 | 86.2% → 86.6% |
| Real pair, recovery | 211 → 211 | 23 → 23 | 38 → 36 | 87.4% → 87.7% |
| Tradeshow delayed, standard | 90 → 90 | 10 → 10 | 13 → 13 | 88.7% → 88.7% |
| Tradeshow delayed, recovery | 91 → 91 | 9 → 9 | 13 → 13 | 89.2% → 89.2% |
| Tradeshow partial, either | 85 → 88 | 15 → 12 | 16 → 13 | 84.6% → 87.6% |
| Real pair + partial, standard | 291 → 294 | 43 → 40 | 54 → 49 | 85.7% → 86.9% |
| Real pair + partial, recovery | 296 → 299 | 38 → 35 | 54 → 49 | 86.5% → 87.7% |
| Real pair + delayed, recovery | 302 → 302 | 32 → 32 | 51 → 49 | 87.9% → 88.2% |

Across the 334 repeated marks in the real pair plus partial simulation, 299 matches give 89.5% recall and 85.9% precision. At 95% for both, the same sample would require at least 318 matches with at most 16 extras at that match count. The remaining errors involve far more than camera timing.

**Groups.** The two real views still matched 59 of 60 repeated group marks. Group recall excludes extras. In the two crowded tradeshow aisle windows, all-event F1 stayed at 95.9% with delays (59/64 matches and no extras), and 94.2% with partial overlap (57/64 and no extras). The five-walker partial window alone remained at 33/40 with no extras, or 90.4% F1. The other aisle was a trio with 24/24. [Group definition and windows](GROUPS.md)

**In and out counts with recovery.** The real camera pair had 117 expected entries and 117 exits. App totals went from 116 in / 133 out to 114 in / 133 out. Two false entry predictions disappeared, at frame 473 of OneStopMoveEnter1 (offset 0, window start 77) and 353 of TwoLeaveShop2 (offset 0, window start 275). The raw entry total moved farther from 117 because misses previously canceled extras. All original matched marks remained matched. The EXCON totals stayed at 46 in / 58 out with delays and 45 in / 56 out with partial overlap against 44 in / 56 out.

## Which late counts changed

In EXCON outdoor-closing, the estimated entry is at frame 1036 (34.533 s). In partial overlap the three new matches came from **the same entry** in three sampling passes. No new people were inferred. The other offset already matched.

| Offset | 0.9.10 time | 0.9.11 event time | 0.9.11 confirmation |
| ---: | ---: | ---: | ---: |
| 0 | 35.467 s | 35.200 s | 35.467 s |
| 1 | 35.500 s | 35.233 s | 35.500 s |
| 3 | 35.433 s | 35.167 s | 35.433 s |

When scored at confirmation, partial F1 stayed at 84.6%. Some other counts really did appear earlier. In the aisle trio, the offset 1 exit was confirmed at frame 239 instead of 243, a 133 ms improvement. On the real pair, ShopAssistant1 offset 0 confirmed an exit at frame 1540 instead of 1546, a 240 ms improvement.

| Recovery on, stricter ±0.4 s | Event F1 | Confirmation F1 | Median absolute event error among ±0.8 s matches |
| --- | ---: | ---: | ---: |
| Real pair | 67.5% → 69.4% | 65.8% → 66.9% | 280 → 280 ms |
| Tradeshow delayed | 48.0% → 63.7% | 47.1% → 47.1% | 467 → 333 ms |
| Tradeshow partial | 45.8% → 53.7% | 45.8% → 45.8% | 433 → 367 ms |

At the stricter event tolerance the real pair gained four and lost zero matches. The delayed simulation gained 19 and lost three, and partial gained 13 and lost five. At ±0.8 s the real pair retained all previously matched marks at 5, 6.25, 7, 8, 9 and 10 updates/s with both settings. At ±0.4 s the 9 Hz run lost one and gained three. Sampling still matters.

## What if one real camera falls behind?

A separate standard-mode test delays one input at a time. A delay visible in the local read timestamps can be corrected. Hidden camera or encoder latency cannot be inferred this way. At the 120 ms map cadence the 120 and 240 ms delays line up exactly with earlier samples. The 160 and 200 ms delays leave a 40 ms difference. Each row has 234 repeated marks. The first column is both the event and confirmation score for the previous standard tracker.

| Injected delay | 0.9.10 F1 | New event F1 | New confirmation F1 | Group matches out of 60, event time |
| --- | ---: | ---: | ---: | ---: |
| Front 120 ms | 81.2% | 86.6% | 84.5% | 49 → 59 |
| Corridor 120 ms | 77.5% | 86.6% | 84.5% | 47 → 59 |
| Front 160 ms | 84.4% | 80.9% | 79.6% | 55 → 56 |
| Corridor 160 ms | 77.8% | 82.0% | 80.3% | 46 → 54 |
| Front 200 ms | 83.4% | 82.2% | 76.7% | 55 → 54 |
| Corridor 200 ms | 78.1% | 81.0% | 77.6% | 50 → 56 |
| Front 240 ms | 84.9% | 86.6% | 79.4% | 55 → 59 |
| Corridor 240 ms | 76.2% | 86.6% | 79.4% | 46 → 59 |
| Pooled delay trials | 80.4% | 84.1% | 80.3% | 403 → 456 |

Pooled over the eight perturbations, event matches rose from 1,506 to 1,592 and extras fell from 367 to 324. Confirmation matches rose to 1,520 but extras rose to 396. **The clock correction helped reports more than immediate feedback.** The stress rows are separate from the original footage scores. Two conditions regressed on event time. The 160 ms front delay lost 25 matched slots and gained 17. A tighter 25 ms pairing experiment largely removed the benefits for the equally offset corridor view. The app uses 50 ms. Exact simultaneous read times do not establish correct geometric calibration.

## Implementation and review

1. Each camera supplies its local monotonic read timestamp. The map buffers up to eight projected observation sets per camera, discards samples aged 450 ms or more and consumes each selected read once. For 80–260 ms skew, it tries the closest unused read per camera to the oldest of the newest samples and accepts only a complete set within 50 ms. A bounded wait allows a missing first view or a compatible delayed stream to catch up. A prolonged outage allows partial counting. No frames are queued by this feature.
2. The map runs on the latest selected read time. A third consecutive position across the edge can confirm an event when two views corroborate the last two samples and the newest clears the full margin. Slow movement through the boundary band can use the measured position two updates earlier. Nearby same-direction events prevent that adjustment. Ambiguous side changes after a gap over 650 ms can restart the side check. [In-app checks](../STUDIO.md#check-camera-timing)
3. The tradeshow simulation's 0, 67 and 133 ms offsets do not provide a complete group within 50 ms. The queue falls back to the original samples. Its gains come from crossing logic. At the booth, check the read and paired gaps, walk the same edge both ways, use a separate observer, and repeat with turns and groups. Independent synchronized cameras, realistic jitter, actual USB congestion, staff exclusion and human-reviewed counts remain unvalidated.

| Evidence | 0.9.10 | 0.9.11 |
| --- | --- | --- |
| Real pair | [Standard](map-pairs-910-standard.csv) · [Recovery](map-pairs-910.csv) | [Standard](map-pairs-911-standard.csv) · [Recovery](map-pairs-911.csv) |
| EXCON | [Standard](excon/floor-910-standard.csv) · [Recovery](excon/floor-910.csv) | [Standard](excon/floor-911-standard.csv) · [Recovery](excon/floor-911.csv) |
| 120 and 240 ms | [Earlier](timing-910.csv) | [Current](timing-911.csv) |
| 160 and 200 ms | [Earlier](timing-offsets-910.csv) | [Current](timing-offsets-911.csv) |

[Standard event and confirmation frames](sync-clock-standard.csv) · [Recovery event and confirmation frames](sync-clock-recovery.csv) · [160/200 ms frames](sync-clock-offsets.csv) · [Tests](../tests/test_camera_sync.py)

The [replay script](../benchmark_sync.py) checks the same cached SHA-256 digests and reproduces the prior logs for the original and 120/240 ms trials before writing the updated records. The 160/200 ms test computes both versions. All replays ran with external IP blocked. The two packaged Mac trackers independently reproduced all main event records with both settings.

```sh
python benchmark_sync.py standard --stress
python benchmark_sync.py recovery --stress
python benchmark_sync.py offsets
python -m unittest discover -s tests
```

[Existing cache details](RECOVERY.md) · [CAVIAR sources, alignment and licensing](PAIRS.md) · [EXCON sources, licensing and annotations](excon/README.md). CAVIAR is an EC-funded project, IST 2001 37540, CC BY-SA. Eight pairs in 15 windows cover 5,744 paired frames and 78 estimates at three offsets. EXCON footage is by Gpkp, CC BY-SA 4.0. Five windows cover 25 estimates at four offsets, including six uncertain estimates.
