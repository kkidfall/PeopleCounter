# When one camera is late

[Read the 0.9.11 synchronization and crossing comparison](SYNC.md) for the current app. This page describes the 0.9.9 experiment.

The experiment asks whether always waiting for the slower camera helps. Waiting helped in three of four simulated delays. At 240 ms with the front camera late, it lost ten matches and added 26 extras. Version 0.9.9 had no automatic delay adjustment. **Cameras** now shows each mapped camera’s median lag behind the newest sample in complete updates. This is a diagnostic based on local read timestamps. It cannot see latency inside the device or reliably identify simultaneous exposures.

| Input timing | Matched | Missed | Extra | Group matches / 60 | Event F1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original alignment | 204 | 30 | 43 | 57 | 84.8% |
| Front 120 ms late | 186 | 48 | 38 | 49 | 81.2% |
| Corridor 120 ms late | 183 | 51 | 58 | 47 | 77.1% |
| Wait 120 ms for either | 199 | 35 | 48 | 55 | 82.7% |
| Front 240 ms late | 197 | 37 | 34 | 55 | 84.7% |
| Corridor 240 ms late | 179 | 55 | 60 | 46 | 75.7% |
| Wait 240 ms for either | 187 | 47 | 60 | 51 | 77.8% |

[Time-stamped results](timing-99.csv) · [Offline script](../benchmark_timing.py) · [Evidence checks](../tests/test_timing_replay.py) · [Inputs, annotations and calibration](MAP-PAIRS.md)

## Reproduce

Run `python benchmark_timing.py` with the existing local cache from `benchmark_map_pairs.py`. This replays anonymous foot positions previously detected in eight pairs of real CAVIAR videos across 15 windows. There is no new inference. Credit to the EC-funded CAVIAR project, IST 2001 37540, CC BY-SA. See [sources and license](PAIRS.md).

The same 78 visually estimated crossings are used at three sampling offsets, yielding 234 repeated marks per condition. They have no independent human review. Each pass samples every third frame at 25 source fps. Three or six frames of latency are injected into each view in turn. The original per-clip alignment is approximate. Each comparison uses the same standard floor tracker and thresholds as 0.9.8 with optional recovery off. These are laboratory perturbations. They omit real jitter, clock drift, dropped frames, USB capture and the live scheduler.

For a known fixed delay the experiment holds the faster view for exactly that duration. Either camera being late produces the same synchronized pair after the wait. Each shifted window starts with empty observations for a delayed view and drains the remaining observations at the end, without borrowing from the next window. Scoring uses the model’s crossing time on the delayed clock. It never subtracts the added latency, so a correctly detected but late event can become a miss plus an extra. The tests check that the buffered predictions equal the aligned predictions shifted in time. These scores measure timely detection, and cannot isolate duplicate counts.

Match each visual crossing to at most one prediction of the same direction in the same window and phase within ±0.8 s. Group marks are same-direction clusters of at least three over 20 frames. F1 is twice the number of matches divided by the sum of visual and predicted counts. The baseline reproduces every event in the previous standard replay. These results do not establish 95% accuracy, three-camera performance or performance at the actual booth.
