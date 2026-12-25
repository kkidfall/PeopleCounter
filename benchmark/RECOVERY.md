# Does overlap recovery prevent missed crossings?

[Standard CAVIAR events](map-pairs-96.csv) · [Recovery events](map-pairs-97.csv) · [EXCON video review](excon/floor-97-review.html) · [Retention audit](recovery-audit.csv) · [Individual camera audit](recovery-views.csv) · [Run a walk test](../STUDIO.md#check-overlapping-cameras)

**The two real camera angles recovered five entry matches at the same number of extras.** Four distinct visual estimates account for the five gains because one was recovered in two sampling passes. Exits and groups of three or more did not improve. The new option is off by default. The evidence falls short of 95%.

## What changed

Standard map counting is the 0.9.6 baseline. The optional second pass uses separate anonymous trackers for each view and keeps a short queue of crossings. It can add an entry or exit when the combined tracker misses one. It never removes a normal crossing. No changes were made to the Intel model, its 0.55 threshold, individual Live counters, or the separate Live booth total.

- Require four consecutive complete map updates in at most 3/7 s. A view reporting no people still counts as an update. A missing view, overloaded tracker or insufficient update rate discards proposals.
- Require at least two independent measurements in the same direction within 0.5 seconds and less than 42 cm apart. Identical positions at identical times alone cannot qualify. All cameras projected to see the center must agree. Each participating camera must cover all the measured positions. Multiple nearby crossings from one camera are ambiguous.
- Wait at least 1.3 s after the first report. Reject nearby ordinary crossings in the same direction from 0.8 s before the first report through 0.8 s after the last, within 1.70 m of the center. A confirmed addition also blocks nearby proposals. This conservative rule can leave group misses. A delayed or spatially displaced duplicate can still slip through.
- Assign the first measured time and its original reporting minute. No visit duration, staff decision or occupancy is invented. The second pass is for manually started visitor-only maps. Its additional processing cost depends on the number of cameras and people.

## Results at ±0.8 seconds

| Recording and setup | Matched | Missed | Extra | Recall | Precision | Event F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| CAVIAR two real views | 199 → 204 | 35 → 30 | 44 → 44 | 85.0 → 87.2% | 81.9 → 82.3% | 83.4 → 84.6% |
| EXCON delayed three-view simulation | 89 → 90 | 11 → 10 | 16 → 16 | 89 → 90% | 84.8 → 84.9% | 86.8 → 87.4% |
| EXCON partial overlap and outages | 82 | 18 | 24 | 82% | 77.4% | 79.6% |
| EXCON one view or three identical copies | 84 | 16 | 21 | 84% | 80% | 82.0% |

| Setup | Visual in / out | App in / out | Matched in / out | Extra in / out | Event F1 at ±0.4 s |
| --- | --- | --- | --- | --- | --- |
| CAVIAR both | 117 / 117 | 109 / 134 → 114 / 134 | 93 / 106 → 98 / 106 | 16 / 28 | 64.6 → 66.0% |
| EXCON delayed | 44 / 56 | 45 / 60 → 46 / 60 | 38 / 51 → 39 / 51 | 7 / 9 | 46.8 → 47.6% |
| EXCON partial | 44 / 56 | 46 / 60 | 34 / 48 | 12 / 12 | 44.7% |

At both tolerances every previously matched reference slot still matched, with no additional extras. At the main tolerance, the CAVIAR pair missed 14 marks matched by at least one solo tracker, down from 19. Four were matched by both solo trackers, down from nine. The combined map also matched nine references that neither solo view matched. Group recall stayed at 53/60 (88.3%). The group definition includes same-direction triples spanning no more than 20 frames. A group-specific extra rate cannot be inferred just from those marks.

The trial before adding the rate guard introduced two more extras at 6.25 updates/s and five more at 5 updates/s. With the guard, both slower CAVIAR runs were unchanged at 245/312 matched with 47 extras and 282/390 with 58 extras respectively. The slower runs repeat the same marks four or five times.

## Review every new prediction

All six were entries. Times use the aligned source clock in seconds. The app reports additions after the wait, so its reporting timestamp can precede display by over a second.

| Source | Window start frame | Sampling offset | Visual frame · seconds | App frame · seconds |
| --- | ---: | ---: | --- | --- |
| OneStopMoveEnter1 | 77 | 2 | 574 · 22.960 | 568 · 22.720 |
| OneStopMoveEnter1 | 1090 | 0 | 1419 · 56.760 | 1414 · 56.560 |
| ShopAssistant2 | 3380 | 0 | 3455 · 138.200 | 3458 · 138.320 |
| TwoEnterShop2 | 230 | 0 | 398 · 15.920 | 398 · 15.920 |
| TwoEnterShop2 | 230 | 2 | 398 · 15.920 | 397 · 15.880 |
| EXCON outdoor opening, delayed | 0 | 0 | 149 · 4.967 | 144 · 4.800 |

## Interpretation and reproduction

[CAVIAR source, license and camera offsets](PAIRS.md) · [Visual annotation method](README.md) · [EXCON source and license](excon/README.md) · [Visual events](excon/visual.csv) · [Standard EXCON log](excon/floor-96.csv) · [Recovery EXCON log](excon/floor-97.csv) · [Earlier comparison](OVERLAP.md)

This is an offline replay of cached detector positions. The tracker taken from the packaged 0.9.6 app reproduced every baseline event record for both studies. CAVIAR covers 5,744 paired frames from eight shopping corridor recordings in 15 windows. The 78 visual estimates repeat over three offsets at 25/3 updates per second. EXCON uses one real tradeshow angle and simulates the extra views with delays, shifts, crops and outages. Its 25 visual estimates repeat over four offsets at 7.5 updates per second. Six estimates are uncertain. Both sets were annotated by the assistant and used during development. No independent human count or three-camera tradeshow validation is available. Repeated passes do not represent new visitors.

Use one-to-one chronological matching within the same window, direction and offset. Maximize matches first and minimize timing error second. Recall is matches divided by visual marks. Precision is matches divided by predictions. Event F1 is twice the matches divided by the sum of marks and predictions. An extra can be a duplicate, timing disagreement, tracking error or omitted visual mark. Agreement in time cannot establish identity. The in-app observer allows ±1.25 seconds for manual tapping and should be reported separately.

For 95% recall on these paired marks the tracker would need 223 matches, 19 more. At 223 matches, 95% precision permits at most 11 extras. The next priority is the 28 extra exits and EXCON outdoor closing, responsible for 14 of the 16 delayed-view extras. Freeze each candidate before testing on fresh human-reviewed footage. Include separate tests of counterflow, group crossings and staff exclusions. The measured fields of view and actual occlusions at Open A and Open C are unknown.

Run in the existing offline project environment with telemetry declined. The CSV audit and review page rebuild need no video. The two replay commands and the slower pass use the existing local caches. Local video playback needs the original EXCON WebMs.

```sh
python benchmark_map_pairs.py --replay
python benchmark_floor.py --replay
python benchmark_map_audit.py --recovery --slower
python benchmark_map_audit.py --recovery --views
python benchmark_floor.py --report
```

| Local cache | SHA-256 |
| --- | --- |
| .local/map-pairs.json | 34a1a8603f9af74c5e24924c287ed1035207c9c183e51242c89bd2df0229fc8b |
| .local/floor-94.json | b92712957172f8c24b3d86b1481de407bf011ded676404758317583018f57838 |
