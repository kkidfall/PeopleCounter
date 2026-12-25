# Floor map comparison · 0.9.4 to 0.9.5

[Two-angle baseline](map-pairs-94.csv) · [Updated timestamps](map-pairs.csv) · [Visual marks](booth.csv) · [Additional visual marks](crowds.csv) · [Simulated three-view review](excon/floor-95-review.html)

## Two independent cameras

**Combining the two views produced 13 fewer extra crossings and two more misses.** At ±0.8 seconds event F1 rose from 79.8% to 81.4%. The corridor view alone still scored slightly higher. Combining the views matched more of the visual marks, including two additional group crossings compared with the corridor camera, at the cost of more extra counts.

These clips show an elevated shopping corridor with an invisible boundary. Each pair has a real front and corridor recording. They do not reproduce the three angles or crowd behavior of the tradeshow. Each of the 78 assistant-marked crossings appears in three sampling passes, totaling 117 expected entries and 117 expected exits. No independent human tally was available. All results below are development measurements on reused footage.

| Views | App in / out | Matched | Missed | Extra | Matches in groups of 3+ | F1 at ±0.8 s | F1 at ±0.4 s |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Front | 70 / 75 | 145 | 89 | 0 | 24 / 60 | 76.5% | 62.8% |
| Corridor | 92 / 108 | 177 | 57 | 23 | 50 / 60 | 81.6% | 55.3% |
| Both · 0.9.4 | 116 / 139 | 195 | 39 | 60 | 51 / 60 | 79.8% | 61.8% |
| Both · 0.9.5 | 108 / 132 | 193 | 41 | 47 | 52 / 60 | 81.4% | 62.9% |

**By recording at ±0.8 seconds**. Rows include all scored windows and all three offsets for that pair.

| Recording | Matches before → after | Misses before → after | Extras before → after |
| --- | ---: | ---: | ---: |
| ThreePastShop1 | 20 → 21 | 10 → 9 | 8 → 7 |
| ThreePastShop2 | 28 → 29 | 2 → 1 | 7 → 3 |
| OneStopMoveEnter1 | 64 → 62 | 14 → 16 | 20 → 17 |
| ShopAssistant1 | 14 → 12 | 4 → 6 | 3 → 3 |
| ShopAssistant2 | 12 → 12 | 6 → 6 | 5 → 3 |
| TwoEnterShop1 | 12 → 12 | 0 → 0 | 5 → 3 |
| TwoEnterShop2 | 33 → 33 | 3 → 3 | 9 → 9 |
| TwoLeaveShop2 | 12 → 12 | 0 → 0 | 3 → 2 |

### Method and limitations

- Credit to the EC-funded CAVIAR project, IST 2001 37540, CC BY-SA. See [source files, offsets, calibration and license](PAIRS.md) and [annotation notes](README.md). The original timecodes and floor landmarks were visually estimated. Times in both CSVs use the front camera clock. Subtract the lag in frames to find the corresponding corridor frame.
- The offline CPU run checked the local media hashes and telemetry opt-out. It processed 5,744 aligned frame pairs across 15 windows from eight pairs. Each view used 720 × 540 input, the existing OpenVINO person detector, 0.55 cutoff and standard overlap processing. Each replay uses every third frame from a different offset at 25 fps, approximately 8.33 updates per second. Matches are one-to-one within a single window, direction and pass. Group marks belong to a same-direction cluster of at least three visual crossings within 20 frames.
- Both versions use the exact same detector observations. The map compares projected foot positions using a nominal 300 × 150 cm area and 8 cm boundary margin. Version 0.9.5 retains the 42 cm merge distance for ordinary matches. For observations 42 to under 80 cm apart, a pair must be the sole candidate in both directions and visible in each other's mapped view. The app flags the wider match as uncertain and discards its staff votes. Different people can still be mistaken for one another if each is missed by the other view. No staff matching was tested with the footage.
- I compared different radii and gap handling on these examples. A blanket 80 cm merge lost ten matches and five group matches versus the original, so I limited the extension to isolated observations. The final algorithm lost one entry and one exit overall. Extra predictions include duplicates, timing disagreements and false detections. A reduction in extras cannot measure duplicate suppression alone.
- The 0.9.4 CSV was captured before the change and reproduced byte for byte with the extra merge path disabled. Run `python benchmark_map_pairs.py` in the existing offline project environment with telemetry declined and media in `.local/caviar`. For rescoring only, use `--replay`. The local cache contains anonymous foot positions from these public clips. The [timestamp tests](../tests/test_map_pairs.py) check the per-window matches, calibration offsets, timestamps, group labels and aggregate counts without reading videos.

## Three simulated views

[Interactive review](excon/floor-95-review.html) · [0.9.4 timestamps](excon/floor-94.csv) · [0.9.5 timestamps](excon/floor-95.csv) · [EXCON source, license and method](excon/FLOOR.md)

The EXCON replay reuses existing detector outputs on real single-view tradeshow footage. Three copies simulate timing, position errors, interruptions and partial overlap. Each case repeats the same 25 visual estimates at four sampling offsets. Six times are uncertain. Run `python benchmark_floor.py --replay` with the existing cache or `--report` for the local review pages from CSV alone.

| View setup | Matches | Missed | Extra | F1 at ±0.8 s | F1 at ±0.4 s |
| --- | ---: | ---: | ---: | --- | --- |
| Single or three identical | 84 → 84 | 16 → 16 | 21 → 21 | 82.0% → 82.0% | 40.0% → 40.0% |
| Delayed | 83 → 83 | 17 → 17 | 32 → 26 | 77.2% → 79.4% | 38.1% → 38.3% |
| Partial | 78 → 78 | 22 → 22 | 32 → 28 | 74.3% → 75.7% | 39.0% → 39.8% |

A live deployment still needs independent counts from three calibrated cameras on the actual booth. Use the [observer check](../STUDIO.md#validate-the-booth-with-an-independent-observer) for each camera placement and test traffic in both directions. Measure staff errors separately. These replays do not support a 95% claim.
