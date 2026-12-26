# Managing several feeds

**0.9.16** · [Daily startup, tradeshow enrollment, staff and visitor checks, floor plan and installation](STUDIO.md). Published to the public update feed as v0.9.16. Face comparison is off by default and available only in supervised Windows and Mac desktop tests.

Three modes share the same loopback dashboard. Use one at a time. The station binds only to 127.0.0.1 port 8765. Stop the server with Ctrl+C in its console.

| Launch from the project root | What runs |
| --- | --- |
| `python dashboard.py --demo` | Two simulated computers and four simulated cameras. No hardware, inference, video or remote connections. |
| `python dashboard.py --feeds feeds.local.json` | Independently controlled real inputs on one computer. No preview by default. |
| `python dashboard.py` | Original single desktop counter with local device profile switching. |

## Demo

The North computer starts two simulated counters. The South computer starts one, then simulates link loss. Select a camera card to view its totals and history. Changing cards leaves all running counters active. Disconnect or reconnect a simulated computer using the button under the totals. Disconnection freezes the displayed snapshot for all of that computer's cameras and blocks commands. Reconnection reconciles simulated cumulative counts using elapsed time. No commands are queued. Each run starts a new session. Historical session totals are stored in .local/simulated.sqlite3 and kept separate from live data.

These are deterministic synthetic counters with an in-memory link switch. The simulator does not implement remote devices, network retransmission, authentication, or durable offline queues.

## Local concurrent workers

Copy feeds.example.json to feeds.local.json and specify unique positive IDs, labels and input sources. Numeric sources are local camera indices. Local AVI, MOV or MP4 files use paths relative to the working directory or absolute paths. Stream inputs are supported by the decoder for a future authorized environment. A direct RTSP or HTTP(S) URL would initiate network access. Do not use one for offline testing. Never put passwords or access tokens in the configuration. Only the local operator supplies sources. The browser cannot submit paths or URLs.

Start cameras separately on their cards. Each active feed has its own spawned process, decoder, CPU model, tracker and boundary. Quitting one worker, losing input or ending a file leaves the others running. A missing heartbeat marks a worker stalled after five seconds. The manager stops an unresponsive worker after 25 seconds and forces a stuck stop after three seconds. Failed inputs require manual restart. Session totals and saved areas persist in .local/feeds.sqlite3. A manager restart marks unfinished runs interrupted. Counts since the last received snapshot can be lost. Reassigning an ID to a different physical device would merge histories, so always allocate a new ID. Available camera indices can change after reconnects.

Add `--edit` for local OpenCV windows on the machine doing inference. Each window controls that feed only. Drag to replace a rectangle. Press P, click 3–64 corners around a simple polygon, then Enter. Backspace removes the last corner and P cancels. Concave shapes are supported. Self-intersections, repeated or straight corners and very small areas are rejected. Keep narrow parts wider than twice the margin. R resets the window counter. Session totals keep earlier crossings. Neither raw images nor rendered previews travel over the control API or get recorded.

Omit zone for a default centered rectangle. Configured coordinates refer to the aspect-preserving preview fitted within 960 × 540. The array starts with actual preview width and height. For a rectangle append left, top, right, bottom, margin. For a polygon append "polygon", an array of [x,y] corners and the margin. The six-pixel default band on both sides of an edge is neutral. Two stable detections establish or change sides. A saved boundary overrides initial configuration. Set reset_zone to true for one launch to replace it after a resolution or placement change, then remove the flag.

## One total from two or three cameras

Start the cameras and choose **Align cameras → Match points**. Each number represents the same detail across two previews. Use any fixed objects. Pick any order and spread the details out, near and far, high and low. Details at different depths need 8 to 16 and match the pair by objects. Details on one flat surface need 3 to 5, with four or five for different angles. Save 1 + 2, then **+ Add camera pair** for 2 + 3. The two sets of points may be in different places. A direct pair takes precedence over a mapping through the middle view. Recheck after a move, device swap, zoom or resolution change.

**Pairs matched by objects.** The app learns the line in one view along which a detail from the other must lie. Use **Test a detail** to see that line before saving. For the combined total each crossing carries about 1.6 seconds of that person's head positions, as coordinates only. Two crossings in the same direction within 0.8 seconds count once when the heads stay on each other's lines while both cameras see the person. A line is weaker than a point: people walking close together can be paired with each other's sightings, which leaves the total unchanged, and someone only one camera sees is never merged. These pairs cannot project a drawing, so **Linked boundaries** is unavailable and each camera needs its own main area or opening line. They can be placed on the event plan together: see [Cameras matched by objects](STUDIO.md). With three cameras, match every pair that sees the same space. An object match cannot pass through a middle camera, and two cameras without a direct match keep their crossings separate.

Draw on the clearest matched camera. A saved main rectangle or polygon, extra spot or opening line appears in overlapping views. **Linked boundaries** below a preview controls projection of its saved drawings. On an existing setup, check the desired shape there. A new main drawing takes over as the source. Unchecking restores the independent areas. Pause the booth total before changing these settings. Unlinking removes dependent projections.

For partial coverage, use **+ Add spot → Opening line** once per outside segment. Check each projected IN arrow. Add a separate line for exterior sections only another view sees. Choose **Set up total**, select two or three connected views, and choose **Opening lines**. When one camera sees the full perimeter, **Main areas** can use the projected portion on other views. Avoid counting the inside seam between cameras. An existing shared area plan can be converted to matching points. This retires the shared counters and keeps the archived reports.

The estimate projects points on a flat floor. A camera frame edge never closes the visible part of a projected polygon. A clipped line needs 20 preview pixels. Projection can be unreliable beyond the matched points, with lens distortion or when using an intermediate view. Check the warnings below the images. Inspect old manual lines for duplicates. Near-coincident local lines take priority and may suppress a longer projection. Check both ends. Each camera can display up to 12 areas. A projected main replaces the active local main while retaining the original geometry. Its crossings continue the camera history. Extra projected badges track observations while the copy is active. Only the original extra spot has a separate saved history. Projected opening lines participate in the combined estimate. Raw opening reports cover local drawings.

The combined estimate uses one observation per camera per crossing. All members of a group must agree on time, direction and floor position. Results take about two seconds. When a camera stops the other selected feeds keep contributing with incomplete coverage. In **Export counts**, **All in this mode** includes separate booth_total rows. Raw counts, shared areas and the whole booth estimate are distinct measures. Adding them together double counts people. Visits can repeat. Blind spots and disputed matches can produce misses or duplicates.

## Two views of the same booth

For one shared footprint, follow [calibration and camera agreement](TRACKING.md). This mode stores aggregate session summaries independently of the camera totals. Use separate routes below for travel between areas.

## Anonymous transitions

One area per feed. Each route in the example maps a source exit to a target entry. minimum and maximum are inclusive travel seconds, up to 20. The optional booleans source_entering and target_entering select different crossing directions. Include a separate reverse route if needed.

For overlapping views only, add an independently calibrated mapping such as `"affine":[1,0,0,0,1,0],"radius":0.05`. This identity example only fits aligned views. For normalized source bottom-center coordinates x,y the six coefficients predict target position (a*x+b*y+c, d*x+e*y+f). Distance must be within radius in normalized target coordinates. Fit with surveyed common points on the same plane and validate elsewhere. Strong perspective, non-planar floors, wide-angle distortion and a hidden foot can invalidate an affine approximation. No geometry is inferred from camera numbers.

The prototype compares timestamped crossing events on one local monotonic clock. It delays results by the largest configured window plus two seconds to include competing arrivals. A single mutually unique candidate is **possible**. Multiple candidates or competing arrivals are **ambiguous**. A target arrival without a qualifying source is **unmatched** for that route. Route statistics can overlap and must not be summed as distinct people. They never change camera totals. Route observations stay out of the database. Transition samples stay in memory up to twice the largest window plus two seconds (at most 42 seconds while ticking), with a 1,024-event cap. Late or overflow events invalidate the pending batch. Stopping or changing a participating feed can discard pending associations. These route statistics use no facial analysis, appearance embeddings, stored person IDs or saved images.

This cannot establish identity. Similar walking times, occlusion, missing crossings and decoder delays can generate false links or misses, including a unique but incorrect match. Separate computers would require clock synchronization, event-time uncertainty handling and a secure transport. Overlapping public recordings have been tested with approximate geometry. Physical calibration and live route validation remain pending.

## Validation still needed

Run the release gates on Windows and Linux with real devices. Check USB bandwidth, driver contention, CPU/memory use per process, thermal throttling, frame latency, simultaneous starts, unplug and reconnect, zone persistence and polygon editing. Test storefront angles with manually tallied crossings, partial people, lighting changes and crowded directional flows. Evaluate route ambiguity and wrong matches with staged timings and known paths. Do not use estimates for individual decisions. Review REMOTE.md before considering any remote system.
