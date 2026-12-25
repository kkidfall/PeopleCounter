# EXCON floor map replay · 0.9.3 and 0.9.4

[Compare crossings and play the clips](floor-review.html) · [0.9.3 timestamps](floor-93.csv) · [0.9.4 timestamps](floor-94.csv) · [Visual notes](visual.csv) · [Sources, licenses and original review method](README.md)

**The delayed three-view simulation produced 32 extra crossings, down from 40.** One more visual crossing matched. The largest remaining problem is the outdoor closing window, which alone accounts for 21 of those 32 extras. The three views reuse one real camera's measurements. Real three-camera accuracy remains unknown.

## What changed

The map tracker gives more weight to strong position matches. After 220 ms it reduces a stale track's priority when a newer track is competing for the same observation. It smooths changes in walking speed and considers the last measured foot position after a gap longer than 250 ms, so a person who stopped can be picked up again. The detector, confidence cutoff, merging radius, ambiguity rules and staff thresholds stayed fixed.

## Results

Each row covers the same **25 crossing marks** repeated at four starting offsets. That gives 44 expected entries and 56 expected exits across replays. These counts represent repeated tests of the same people. An extra is a prediction with no matching mark. It can be caused by timing error, a false detection, a duplicate, an incorrect direction or a missing visual mark.

| View setup | Predicted in / out, before → after | Matched | Missed | Extra | Event F1 at ±0.8 s | Event F1 at ±0.4 s |
| --- | --- | --- | --- | --- | --- | --- |
| One view | 47 / 60 → 43 / 62 | 80 → 84 | 20 → 16 | 27 → 21 | 77.3% → 82.0% | 36.7% → 40.0% |
| Three exact copies | 47 / 60 → 43 / 62 | 80 → 84 | 20 → 16 | 27 → 21 | 77.3% → 82.0% | 36.7% → 40.0% |
| Three delayed views | 56 / 66 → 52 / 63 | 82 → 83 | 18 → 17 | 40 → 32 | 73.9% → 77.2% | 36.9% → 38.1% |
| Partial overlap and interruptions | 54 / 65 → 49 / 61 | 79 → 78 | 21 → 22 | 40 → 32 | 72.1% → 74.3% | 39.3% → 39.0% |

Three identical copies produced the exact same event times as one view. Under partial overlap, the reduction in extras came with two more missed exits, one fewer missed entry and slightly worse F1 at ±0.4 s. At ±0.8 s, delayed-view F1 ranges from 71.7% to 80.0% in 0.9.4 depending on which frame starts the replay. Every offset is included.

### Delayed views at ±0.8 seconds

| Window | Repeated marks | Matched, before → after | Missed | Extra |
| --- | ---: | ---: | ---: | ---: |
| Aisle, three abreast | 24 | 24 → 24 | 0 → 0 | 0 → 0 |
| Aisle, five walkers | 40 | 27 → 28 | 13 → 12 | 5 → 5 |
| Outdoor opening | 4 | 3 → 3 | 1 → 1 | 1 → 1 |
| Outdoor closing | 24 | 20 → 20 | 4 → 4 | 30 → 21 |
| Indoor | 8 | 8 → 8 | 0 → 0 | 4 → 5 |

## How to review

Open the [map review](floor-review.html) locally. Choose a view setup, sampling offset and timing allowance. Pick a version and a window. Select a visual or model timestamp to seek to that frame in the original clip. Under **All four passes**, the offset column identifies repeated marks. For example, in the trio window at offset 0 the first entry was marked at frame 151 (5.033 s) and reported at frame 174 (5.800 s). This is a match under the wider allowance and a miss under the tighter one. The frame logs remain usable without video. Playback requires the existing WebM files and a compatible browser.

- Five registered windows in three EXCON 2025 clips yielded 1,607 window frames and 1,493 distinct source frames. The six uncertain visual marks stayed in the score. The marks are assistant annotations without independent human review. The tracker was tuned on these same examples.
- The CPU detector ran offline at 0.55 with the saved focus regions and overlap processing. A map update used every fourth frame at 30 fps. Four passes began at offsets 0, 1, 2 and 3 within each window. Each pass started with a fresh tracker. Foot positions were scaled at an illustrative 2 cm per registered pixel. Perspective and differences in body visibility between real angles are unmeasured.
- The delayed case reuses observations from 0, 2 and 4 frames earlier with offsets of (0, 0), (−9, 8) and (9, −8) cm. Partial overlap also restricts the first two views to x < 600 and x > 500 source pixels respectively and blanks the third for 16 frames out of every 60. These are controlled stress tests. No visitors were identified and no staff matching was used.
- Within each window, direction, view setup and phase, timestamps are matched one-to-one to maximize matches, then minimize timing error. F1 is twice the matches divided by twice the matches plus misses and extras. The earlier 95.8% Steady result used the individual camera counter with all frames and fixed crops. That result cannot establish map accuracy.
- An independent trial should cover unseen, synchronized angles, measured floor landmarks and more crowded crossings. Count both directions separately. Record stops, turnarounds, opposing groups and occlusions without identifying visitors. Keep the independent count hidden from the app operator until the run ends.

## Reproduce locally

Use the project Python environment and the existing licensed inputs listed in [inputs.sha256](inputs.sha256). Block external networking and keep telemetry declined. Run `python benchmark_floor.py --previous` from the project root to verify inputs, rerun inference, score both trackers and rebuild the review. It requires the original local 0.9.3 Mac package for the hash-checked previous tracker. The cache under `.local/floor-94.json` holds frame numbers and foot coordinates from the public clips. Use `--replay --previous` to reuse that cache. A second fresh inference run reproduced both CSV files byte for byte.

With the two CSV files alone and the project review inputs, `python benchmark_floor.py --report` verifies the match assignments and rebuilds the local page. No video, model or serving process is needed for this step.
