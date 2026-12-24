# Two views of one booth

[Open the comparison](comparison.html) · [Configure the dashboard](../TRACKING.md) · [Camera offsets, calibration and attribution](PAIRS.md)

## Results on the same 5,744 frame pairs

Both policies reported **36 entries and 36 exits** against 39 of each in the annotations. The new policy found five additional matches and avoided five unmatched predictions. Totals alone hide this difference. F1 is the harmonic mean of precision and recall. The guarded rule fell short of 95% F1 and 95% recall.

| Metric at ±0.8 seconds | Previous assist | Guarded |
|---|---:|---:|
| Matched / annotated | 66 / 78 | 71 / 78 |
| Entries matched / extras | 31 / 5 | 35 / 1 |
| Exits matched / extras | 35 / 1 | 36 / 0 |
| Misses / extra predictions | 12 / 6 | 7 / 1 |
| Precision | 91.7% | 98.6% |
| Recall | 84.6% | 91.0% |
| F1 | 88.0% | 94.7% |
| In bursts of at least three | 14 / 20 | 18 / 20 |
| All three crowded windows, matches / extras | 18 / 1 | 22 / 0 |
| Other shared frames, matches / extras | 18 / 3 | 20 / 0 |
| Other five pairs, matches / extras | 30 / 2 | 29 / 1 |

At **±0.4 seconds**, assist matched 61 with 11 extra predictions and guarded matched 63 with nine extras. F1 increased from 81.3% to 84.0%. Clustered matches increased from 11 to 15 of 20. The more generous timing tolerance materially affects the headline result.

**Controlled duplicate test.** A separate branch of the replay feeds an exact copy of each of the 92 secondary crossings back to the pair three frames (0.12 seconds) later, without a second confirmation. The original input timelines and reference annotations stay fixed. Assist rose from 72 to 107 predictions (67 matches, 40 extras). Guarded remained at 72 (71 matches, one extra) with identical timestamps and directions. The CSV variants ending in `_echo` describe this simulation. It tests a repeat at the same point, and does not establish resistance to every possible tracking or synchronization error.

**Concurrent workers.** On the public trio extract, the workers counted 1 in / 1 out and 3 in / 3 out. The guarded session reported 3 in / 3 out with both groups marked ambiguous. With the primary deliberately blacked out, the secondary again reported 3 in / 3 out. The pair accepted 2 in / 2 out through sustained evidence and held two observations. Both summaries survived reopening the database. These are integration checks separate from the 78-event replay.

### Remaining discrepancies

| Recording | Direction | Front frame and time | Outcome |
|---|---|---|---|
| OneStopMoveEnter1 | Enter | 943 · 37.72 s | Miss |
| OneStopMoveEnter1 | Leave | 976 · 39.04 s | Miss |
| ThreePastShop1 | Enter | 1594 · 63.76 s | Miss |
| ThreePastShop1 | Leave | 1626 · 65.04 s | Miss |
| ShopAssistant2 | Enter | 3498 · 139.92 s | Miss |
| ShopAssistant2 | Enter | 3532 · 141.28 s | Extra prediction |
| TwoEnterShop2 | Leave | 380 · 15.20 s | Miss |
| TwoEnterShop2 | Enter | 398 · 15.92 s | Miss |

## What changed

Use the shared booth estimate from either camera. Summing the two camera histories will count people visible in both. The separate camera histories and trend charts are unchanged. A configured dashboard pair with no explicit policy uses `guarded`. To switch an older pair, replace `"policy":"assist"` or `"policy":"union"` with `"policy":"guarded"` and restart the dashboard. The first listed camera is the primary. The previous policies remain selectable.

The estimate keeps each resolved primary crossing. It matches same-direction events one-to-one and allows extra evidence from the second view. It does not establish who a person is or count unique visitors. Use the layout where the primary can see the full perimeter and produces few false positives.

1. Discard secondary repeats less than 15 cm apart within 0.2 seconds before grouping. Mark nearby opposite movements within 50 cm and 0.32 seconds as possible reversals. Two opposing reports in a single frame cannot be a reversal by one track. The configured time window caps both intervals.
2. Group neighboring events in the same direction from either view. Apply a maximum-cardinality assignment within the time window. Prefer more matches within the floor radius, then prefer shorter floor displacement and timing error with weights of 3 to 1. A distant time match can block a double count but cannot establish support for another walker.
3. A candidate extra must be at least 25 cm from **every** occupied secondary position within the time window. Group support requires a simultaneous primary crossing and a separate aligned secondary observation within twice the floor radius. A nearby primary limits additions to the excess of secondary over primary observations in the group. Quick reversals need sustained evidence.
4. A secondary observation without group support can qualify through motion on both sides of the boundary. Require at least eight measured samples spanning 0.24 seconds on each side and at least one sample 25 cm or more from the perimeter on each side. Look back and ahead at most 0.8 seconds. The worker stores up to 64 side and distance samples on a transient track, using strong visible detections only. It reports confirmation by timestamp and event index. Only confirmations within the configured matching window count. No track IDs, samples or images are saved in session history.
5. For isolated secondary evidence only, wait 1.5 times the configured window to veto a delayed copy of a primary event. This can suppress a real person following another. The normal pairing window stays at 0.8 seconds in the example. Counts can appear later due to clustering and worker heartbeats. A stalled feed, more than 128 pending observations, an unresolved chain beyond six seconds or stopping early can cause skipped observations. Watch the dashboard's skipped and held counts.

Real distances require both views calibrated to the same measured floor. Closely spaced walkers, a very shallow zone, low frame rate and long continuous groups can break these assumptions. The system does not suppress false primary crossings, and cannot recover a person hidden from both views. A moving camera or unsynchronized buffers require correction at the source.

## Review and reproduce

The unchanged recordings are from the EC-funded [CAVIAR project](https://groups.inf.ed.ac.uk/vision/DATASETS/CAVIAR/CAVIARDATA1/), IST 2001 37540, CC BY-SA, version unspecified in the archive text. This is an angled shopping-centre corridor with a virtual polygon. The original front-view annotations are assistant visual estimates without independent human review. The recordings, frame offsets, floor projections, observation times, classic tracker, 0.55 strong detector cutoff, 5% foot inset, overlap setting, and reference matching tolerances are unchanged. Each inference pass uses the verified Intel person-detection-retail-0013 FP16 model. No head model is used. The test environment used the existing isolated Python 3.12, OpenVINO 2026.5.1 CPU runtime, a project-local telemetry decline and process network denial. Windows and Linux production pins remain unchanged.

- [Crowded windows](guard-pair-events.csv), [other shared frames](guard-remaining-events.csv), [five more pairs](guard-check-events.csv). Use `classic_assist` and `classic_guarded` for unmodified input results. Each row includes direction, reference and predicted frame and seconds on the front camera clock. The `grouped` field marks a neighboring reference event. The 3+ metric uses a separate sliding window of three same-direction annotations spanning at most 20 frames. One visual event belongs to that subset at most once. It does not prove that the people were together.
- The assignment to visual references is one-to-one within each window and direction. Maximize the number of matches, then minimize total absolute timing error. Recalculate with 20 and 10 frames at 25 fps. Timestamps can match a different walker in a burst. An unmatched prediction can be a duplicate, a false detection, a timing discrepancy or a reference error.
- [Crowded audit](guard-pair-audit.csv), [remaining audit](guard-remaining-audit.csv), [additional audit](guard-check-audit.csv). Read the last three fields once per window and tracker because they cover both directions. Held counts include uncredited secondary observations. They do not measure how many duplicates were eliminated.
- `python compare.py` regenerates the comparison from the logs. It verifies both individual camera timelines and the assist timeline against the original logs, and checks the reference frames for all new variants. `python compare.py --replay-guarded` reruns the three paired sets from verified local files before rebuilding. Run inference with networking denied and OpenVINO telemetry declined. No downloads are performed by these scripts.
- `python verify_pair_workers.py` tests two actual local file workers on temporary MJPEG extracts of the first trio. `--mask-primary` blanks the first file to check the sustained-track path. These checks use live worker timing and a transcode, separate from the original MPEG results. Temporary files and session databases are removed after each check.

## Limits on the conclusion

The three crowded recordings informed the first rule. The [initial run on the five additional pairs](initial-guard-check-events.csv) matched 29 of 32 with two extras compared with 30 matches and two extras before. Its [audit](initial-guard-check-audit.csv) is preserved. Repeated observations could link groups before being suppressed, and the second view could add someone already counted slightly later by the first. The final version rejects near repeats on arrival, includes neighbors from both cameras and distinguishes simultaneous opposing walkers from a quick reversal. It matched 29 of 32 with one extra on those pairs. Counting one fewer extra cost one match relative to the original policy. The final results therefore use development footage throughout.

Before relying on this for a trade show, freeze the rule and use a separate session from the actual booth. Independently annotate synchronized views with two reviewers, reconcile disagreements and record anonymous crossing times, directions and edges. Include people lingering on lines, staff returning, opposing traffic, hidden feet and groups of at least three. Report each direction, group subset, skipped observations and processing latency separately. On the target Windows and Linux machines, measure the achievable frame rate with all cameras active and verify time alignment with a common visible action. Test the 95% goal on previously unseen recordings with both precision and recall reported.
