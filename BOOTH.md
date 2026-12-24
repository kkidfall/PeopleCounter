# Angled cameras and open booth boundaries

A booth can have several open sides. Choose a floor polygon for each camera. A crossing through any edge counts. A person first seen inside establishes a baseline. Disappearing does not count as leaving. A person who walks straight through can add one entry and one exit. Repeated visits count again. Totals do not represent unique people, engagement, or current occupancy.

## Local preview and editing

- For local simultaneous inputs, launch `python dashboard.py --feeds feeds.local.json --view` and start the desired feeds on the dashboard. The optional preview is an OpenCV window on the capture computer for each running feed. It is off by default. No browser video, saved camera frames or remote preview. The original single-input app also has a preview.
- Press P. Click around the actual footprint in the camera image, then press Enter. Use Backspace to undo. Follow the floor perspective, so a rectangular booth may be a trapezoid on screen. Trace concave edges around an aisle if needed. Avoid drawing across counters, pillars or obscured feet. Leave enough visible floor outside every boundary to establish a track. The worker remembers the polygon for this feed. Keep the camera fixed.
- The dot is the point tested against the floor. Check people walking each side in both directions, a person staying just outside, a pause on the edge, a return, and several people walking together. Use staged directions and independently tallied events before relying on counts. Use a different camera or reposition if there is no view of feet. Multiple cameras covering the same space can count the same trip twice. Do not sum them for a unique visitor total.
- Click a single white detection box to highlight that temporary track and its last 30 visible points. C or a blank click clears it. Overlapping boxes require another selection. Brief gaps can reconnect by predicted movement. Longer gaps clear selection. In crowds the tracker can jump to another person. This is an on-screen highlight within one camera, with no identity, face matching, automatic handoff or pan/tilt control.
- The optional feed setting `"booth": true` applies only to polygon areas. It samples 5% above the bottom of the box, uses a four-pixel neutral margin, a 45-pixel matching radius and eight missed frames. Standard settings use the box bottom, six pixels by default, 85 pixels and four frames. These are preview coordinates, not physical distances. This is an experiment. Keep the standard settings unless local review supports a change.
- A separate optional field `"region": [left,top,right,bottom]` crops the inference input in preview coordinates. This is separate from the counted area. Excluding an approach path may prevent a track from establishing its initial side. Full-frame inference is the default.
- A directed segment is available for actual doorways only. In a feed's zone array use `[720,540,"gate",[619,278],[394,278],6]` for the CAVIAR door benchmark. Swap endpoints to reverse the direction. This is not the booth setup.

## Graphs

Choose a camera, then select 15 minutes (16 buckets), hourly (24 buckets), or daily (14 local calendar days). Use the arrows to look back and the table for exact figures. Each bar counts recorded crossing events in that interval across sessions. It is not a cumulative occupancy chart. The rightmost current interval is incomplete. Missing capture and genuinely quiet intervals can both show zero.

Multi-feed increments are stored at minute resolution in the local SQLite database, using receipt time. Older sessions without minute data are not backfilled. Reconnected simulations credit the catch-up delta at reconnection. Original single-camera mode uses its existing change timestamps. Times use the station's timezone. Keep the browser and station on the same computer. Data remains local until removed by the operator.

## Camera-free local example

The included reference config uses a licensed public file in the ignored .local directory and never opens a webcam. In an environment prepared for this model run `python dashboard.py --feeds benchmark/booth-example.json --view` after stopping the demo server. Use a normal network-denied test environment and decline OpenVINO telemetry. Select Start. This file is for evaluation only. The default demo at port 8765 is synthetic and does not process any videos.

## Groups at an open edge

For a polygon feed, set both `"booth": true` and `"crowd": true` in its JSON object and restart the local feed manager. The [example](benchmark/crowd-example.json) points to a local public recording. The extra setting keeps unmatched tracks for up to 12 processed frames instead of eight. At 25 processed frames per second this gives an obscured person 0.48 seconds to reappear. A new observation must still match predicted position and two definite observations must confirm a change of side. A single merged detection never creates additional people by assumption.

Use this setting experimentally. A longer gap can connect the wrong person, including when highlighting a track. At lower processing rates those 12 frames cover more time. Confirm your own performance with staged groups and an independent tally. See [crowd results](benchmark/CROWDS.md).

## Separating overlapping walkers

For a polygon feed that already uses booth and crowd mode, add `"overlap": true` to its feed object. See the [public file example](benchmark/overlap-example.json) and [measured results](benchmark/OVERLAP.md). All three options must be JSON booleans. Overlap mode defaults to off. It takes effect on a polygon, including one drawn while the worker runs. Editing the feed configuration requires restarting the manager.

Each processed frame runs twice through the existing detector. The second view boosts local contrast to bring out details in dark clothing. It can add a box only when that view also detects another overlapping person. The two passes use the same confidence cutoff. The second image is transient. There is no extra camera, recording, face recognition or preview transmission.

Allow CPU capacity for two inference passes per enabled feed. Check processing rate with every feed running. Slow processing changes how much time a 12-frame gap covers. Duplicate boxes, wrong track assignments and hidden feet can still distort counts. Validate with a separate tally of actual visitors before enabling it at an event.
