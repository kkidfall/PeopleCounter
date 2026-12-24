# Counting with heads on an angled camera

See the [comparison table](head-results.md), [frame-level crossing evidence](head-events.csv), [independent counter comparison](head-merged-events.csv), and [crowded frame totals and head confidences](head-boxes.csv). The same seven full clips and eight selected windows from 14 [CAVIAR recordings](README.md) were replayed locally. Credit to the EC-funded CAVIAR project, IST 2001 37540, CC BY-SA.

## Model and constraints

The [publisher](https://huggingface.co/tinylens/head-detector-small) explicitly licenses the model weights under Apache-2.0. See [source revision and license review](../SOURCES.md). I chose the full floating-point ONNX file for local OpenVINO CPU inference. The publisher's evaluation excludes dense crowds and lists small heads as a limitation. The model is a candidate for separating visible heads and has no identity output. No new packages were installed. The new weights are for offline evaluation only and outside the application build.

The test ran with networking denied and OpenVINO telemetry declined. OpenVINO 2026.5.1 ran on the Mac in the existing Python 3.12 test environment. Windows and Linux production pins were unchanged. No physical camera, credentials, remote service or saved frames were involved.

## What the rows mean

- The baseline is the actual two-pass person detector in [overlap mode](OVERLAP.md) replayed in the same loop as the head detector. All settings, including the 0.55 person cutoff, are unchanged.
- The head pass uses the original preview resized to 640 square, RGB in [0,1], and the model's sigmoid output. The default uses the publisher's example threshold above 0.40. Rows marked 0.55 apply a stricter cutoff to scores rounded to four decimal places. All variants use the same inference results.
- The head-only test uses a rough floor estimate 90 pixels below the head centre, based on upright walkers near the booth in the 720 × 540 preview. The horizontal coordinate stays fixed. This assumes similar heights and depth. It is a limitation of this test and unsuitable as a general camera calibration. Body points use the existing 5% inset from box bottom.
- The combined test assigns heads one-to-one near the tops of body boxes. It retains the body point when matched. Unmatched heads can add an estimated floor point unless too close to another point. The nearby version requires a neighbouring head matched to a body. Extra observations can also disturb existing tracks.
- The independent test keeps separate trackers, then merges predicted crossing events one-to-one per direction within 20 frames, keeping the body time and adding any unpaired head predictions. No visual labels enter this merge. This retrospective test can double count late observations or merge different people.
- A 3+ event belongs to at least three same-direction crossings within 20 frames (0.8 seconds). This includes unrelated visitors moving in opposite walking directions across different booth edges. It measures temporal clustering. Only three clips contribute to this subset. The two-person-or-larger column includes these events.
- Matching uses the original visual estimates and one-to-one timing rules. At most one prediction can match each crossing. No independent human tally or unseen evaluation set was available. These results cannot establish commercial accuracy or unique visitor counts. Extra predictions are reported separately so a false crossing cannot cancel a miss.

## Rerun

From the project root with the existing isolated environment, network denied and telemetry declined, run `python benchmark_heads.py` followed by `python head_scores.py`. The first script verifies the three model files and video hashes and runs inference. The second uses only saved events and standard Python. Model files must already be present. The scripts contain no download step. The near-booth audit records counts for x between 100 and 430 and estimated floor y between 230 and 365, plus scores for the included heads. It does not store identities, bounding boxes or video.

## What happened in the tightest group

In ThreePastShop1 frames 1154–1190, TinyLens at the publisher's example cutoff found zero heads near the booth in 13 frames, one in 19 and two in five. It never reported all three simultaneously there. At 0.55 it reported one in just three frames and none in the other 34. A head box also cannot by itself locate someone's feet. In this view the current detector still needs clear sight of a boundary crossing.

For open-source development alternatives, see the [local comparison plan](OPTIONS.md). This model has not been enabled on live feeds.
