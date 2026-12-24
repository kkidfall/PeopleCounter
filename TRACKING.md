# Trackers and two views of one booth

This feature runs on the local computer with the existing dependencies. Existing profiles retain the original tracker. A pair is optional. Use it for two fixed views of **the same footprint**. For movement from one booth to a different area, keep using the separate anonymous routes in MULTI.md.

## Steady tracking for an open booth

To try the experimental tracker, set these fields in one feed in your local JSON file and restart the feed manager. Leave other feeds unchanged. The default remains `classic`.

```json
{
  "tracker": "steady",
  "booth": true,
  "crowd": true,
  "overlap": true
}
```

Draw a polygon around the open floor. Set the optional `region` array to the left, top, right and bottom of a **larger** rectangle in preview pixels. Keep each full person and the approaches outside the polygon in view. The detector processes that rectangle while the polygon defines which trips count. Check this framing on your own footage. The best EXCON result used a crop and every frame at 30 fps. Allow CPU time for two detector passes per frame per camera.

Steady uses the same person detector. It assigns boxes one-to-one using the last observation and a motion forecast capped at four frames. This helps a track survive a pause or turn. It prefers an established track when two boxes briefly cover a person. A much shorter box aligned at the top, or a foot covered by a much larger foreground box, suspends crossing evidence. A missing or obscured person cannot trigger an event. More than 12 consecutive unreliable observations in crowd mode require the track to establish its side again. A long obstruction can hide an entire trip.

For an uncalibrated booth polygon, Steady samples 2.5% of the box height above the bottom. It scales the neutral band with height (3.5%, bounded by 1.5 pixels and the configured margin). The baseline requires two clear observations. Changing sides requires two consecutive clear observations and 3–8 observations on the new side in the last 15 processed frames, depending on box height. Rapid alternation across the edge clears accumulated evidence. These checks can delay a count or suppress a real quick reversal. Calibrated feeds retain the 5% booth inset, physical margin and two-observation rule. Paired operation with Steady has no field validation.

Only transient geometry is used. A follow highlight can switch people during an obstruction. Select `classic` to revert. See the [single-view EXCON comparison](benchmark/excon/README.md) for the measured limits.

## Configure a station

1. Start with a feeds JSON file. Give each source its own stable positive integer ID. Use two local cameras or synchronized files for the same booth. Keep enough visible floor outside each edge to see people approaching. Keep the cameras fixed.
2. Select a tracker per feed. Use `"tracker": "classic"` for the original point tracker, `"bytetrack"` for two-stage association, `"ocsort"` for observation-based recovery, or `"hybrid"` for both. In each case set `"booth": true`, `"crowd": true`, `"overlap": true` to use the tested polygon preset. Overlap mode runs two detector passes. The original CAVIAR comparison covered these four modes. Its paired guarded test used Classic.
3. Mark a rectangle on the floor and measure it in centimetres. Its four corners are A, B, C, D in order. A is the origin. The distance A–B gives the width and B–C gives the depth. Use the same physical A, B, C, D in both images even if the second view appears reversed.
4. On the capture machine, stop the running feeds before calibration. These examples assume camera IDs 601 and 602 and a measured 300 × 150 cm rectangle. Calibration opens one frame from the configured local input and displays it locally. It writes only the chosen coordinates and settings. It does not start a server. Numeric sources open a physical device. For camera-free work use local video paths.

```sh
python dashboard.py --feeds feeds.local.json --calibrate 601 300 150 first.json
python dashboard.py --feeds first.json --calibrate 602 300 150 both.json
```

Click A, B, C and D. Backspace corrects a mistake, Esc cancels and Enter saves to a **new** JSON file. A pre-existing output file is refused. Check both views against a fifth measured point. For a nonrectangular booth, replace both `floor.boundary_cm` arrays with the same ordered 3–64 corner polygon in those floor coordinates. Set `margin_cm` to the desired neutral distance either side of the perimeter. The default is 8 cm. Each image must contain the whole boundary. Avoid a margin that covers the entire interior.

5. Add this top-level property alongside the feeds array. The first camera is the primary view. Use the second angle to see walkers who overlap in the primary view. The system does not use facial identification.

```json
"agreement": [
  {"name":"Exhibit A","cameras":[601,602],"policy":"guarded",
   "seconds":0.8,"radius_cm":75,"boundary_match":true}
]
```

6. Start `python dashboard.py --feeds both.json --view` and start both cameras on the local dashboard. Omit `--view` for headless operation. For a packaged build substitute the PeopleCounter executable for `python dashboard.py`. Select either camera for the shared estimate and five recent paired sessions. The original totals, trends and history stay independent. The example in benchmark/agreement-example.json uses placeholder local filenames and illustrative coordinates.

A calibrated feed ignores earlier saved image areas. Its outline is the inverse projection of the world polygon. Dragging and P are locked to prevent one camera from independently changing the common footprint. Clicking tracks and resetting the preview still work. Recalibrate after moving a camera, changing the lens or resolution, or changing the reference marks. Removing calibration can restore a previously saved uncalibrated area. Use a fresh ID for a different booth.

## How counting works

The tracker uses image boxes for association and a projected footpoint for the side of the boundary. Calibration fits a planar homography through the four marks, with the same neutral band in physical units across the footprint. It cannot compensate for a tilted floor, lens distortion, bad foot estimates or a crowd hiding all evidence of someone.

The ByteTrack and OC-SORT modes are independent local adaptations of the published algorithms. They use global one-to-one assignment, intersection over union and a constant-velocity Kalman filter on box centre and dimensions. The 0.55 strong cutoff is unchanged. Only ByteTrack and hybrid retain primary-view detections from 0.15 up to 0.55 for a second match against active established tracks. Such boxes cannot seed a track, establish a side or confirm a crossing. OC-SORT and hybrid use recent observed direction, retry unmatched boxes against the last observation and replay interpolated measurements only inside the motion filter. No predicted or interpolated crossings are counted. The implementations differ from the upstream trackers in state representation, confirmation rules, thresholds and lifetimes. Their scores here apply to this code.

## Reading shared counts

The pair compares events in the same direction from two workers on the same host. A pair starts with the second worker and closes when either worker ends. Live timestamps use local frame read time. Buffering and CPU contention can move events out of agreement. Start files in sync for comparison. The offline benchmark instead aligns source frames by their recorded timecodes.

- **Guarded** is the dashboard default for a configured pair without a policy. Explicit `assist` and `union` configurations keep their behavior. To use the new rule on an existing installation set `"policy":"guarded"` on the pair and restart the local dashboard. Make the more reliable view primary. Read the shared estimate once from either camera. Adding the two independent camera totals would count people twice.
- Guarded counting preserves primary crossings and uses a one-to-one assignment between views. A delayed or repeated report cannot create a second match for the same observation. The system checks a proposed extra walker against every occupied position in the group. A sustained track with evidence well inside and outside the perimeter can also contribute when the primary misses a crossing. These remain estimates. The dashboard separates additions with group support from additions based on sustained tracks, and reports observations held out.
- At the example settings, group matching uses 0.8 seconds. An isolated crossing from the second camera may wait up to 1.2 seconds of camera progress for a late primary report. Worker heartbeats and other events in a group can delay display further. Areas with narrow edges, people walking close together, low frame rates and different capture delays can cause false merges and misses. Both cameras can still miss someone, and a repeat on the primary is retained. See [paired rules and limits](benchmark/GUARDED.md).
- **Assist** is the previous rule. Keep primary crossings. To add a secondary observation, require temporally overlapping activity, an aligned pair within the distance tolerance and an additional unmatched secondary position at least 25 cm from an aligned secondary observation. Held observations are excluded. The estimate can miss a group completely invisible to the first camera. Ambiguous groups are flagged. An extra observation can still come from the wrong track.
- **Union** includes single-view events from either camera. A mutually unique time and position pair contributes one crossing. Where events compete the dashboard shows a range from maximum compatible pairing to no pairing within that component. The range describes ambiguity of observed events only. It cannot bound the true total. This policy can overcount heavily.
- With `boundary_match` on, each observation is compared at the nearest perimeter position. Off uses the projected observed point directly. `seconds` ranges from 0.05 to 2 and `radius_cm` from 1 to 300. The sample settings are provisional. Pair order matters.
- Results wait for both feeds to advance past possible competitors. Unfinished tail observations are skipped on stop. Stale timestamps, overload or a missing worker can discard comparisons. A maximum of 128 recent observations is kept per pair. Pending positions expire after six seconds during normal ticking. SQLite stores aggregate paired-session summaries, never paired coordinates or track IDs. In dense crowds long chains of competing matches may be dropped. Check skipped counts, individual histories and stalled worker status.

## Repeating the tests

See [offline results](benchmark/comparison.html), [paired protocol](benchmark/PAIRS.md) and [single-view table](benchmark/tracker-results.md) in the source project. All benchmark scripts require local verified public files and a telemetry-declined, network-denied environment for inference. No new tracker packages are needed. The heads comparison requires the previously approved TinyLens file. It uses an approximate projection specific to that recording, with no effect on live camera settings.

- `python compare.py` regenerates both reports from saved event logs using the standard library.
- `python compare.py --replay` runs the single-view, original paired and guarded comparisons first. It replaces the benchmark output files. No download step is included.
- `python compare.py --replay-guarded` reruns just the paired classic comparison and controlled repeat simulation before rebuilding the reports. The report checks each baseline timestamp against the original logs.
- `python verify_agreement.py` tests independent workers, a mirrored public video with a deliberate blackout and reopened history. `python verify_pair_workers.py` tests two aligned public extracts, the guarded policy and persisted history. Temporary files are deleted automatically. It mocks GUI clicks while using real decoding and worker processes.
- `python -m unittest discover -s tests` exercises tracker, geometry, ambiguity, history and loopback behavior. Some tests bind an ephemeral local-only port.

The target remains Windows and Linux. Validate CPU limits, device timing, viewing angles, calibration and real group crossings with independent observers at the intended venue.
