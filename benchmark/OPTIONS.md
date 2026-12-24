# Open-source options for a booth counter

We can keep the current station management, camera workers, polygon editor, graph and count history. Replace the tracking or detection stage behind the same replay protocol. This is a source and license review only. No listed package, repository or checkpoint was installed or run.

| Project | Fit | Integration considerations |
|---|---|---|
| [ByteTrack](https://github.com/FoundationVision/ByteTrack) · MIT | Match strong detections first and use weaker detections to help continue tracks through partial occlusion. | Our detector currently discards scores below 0.55 before tracking. Preserve those scores in a separate experimental path and allow only strong detections to create tracks. Require a confirmed crossing. Do not rely on weak boxes alone. |
| [OC-SORT](https://github.com/noahcao/OC_SORT) · [MIT](https://github.com/noahcao/OC_SORT/blob/master/LICENSE) | Recover temporarily hidden tracks using observed movement. | Compare this with the current greedy point matching using identical boxes. Evaluate when people turn around or walk in opposite directions. |
| [Roboflow Trackers](https://github.com/roboflow/trackers) · Apache-2.0 | One framework to compare both trackers with our existing detector. | The [development manifest](https://github.com/roboflow/trackers/blob/develop/pyproject.toml) requires NumPy 2.0.2 or newer, SciPy and Supervision. The app pins NumPy 1.26.4. Evaluate separately before any dependency change. |
| [HeadHunter](https://github.com/Sentient07/HeadHunter) · [MIT code](https://github.com/Sentient07/HeadHunter/blob/master/LICENSE.MIT) | Targets small heads in dense crowds. Useful if several people become one detection. | The [training options](https://github.com/Sentient07/HeadHunter/blob/master/README.md) include SCUT-HEAD, CrowdHuman and CroHD. Confirm license and provenance of any specific weights, or train with appropriate licensed examples. No compatible deployment weights were verified here. |
| [Norfair](https://github.com/tryolabs/norfair) · BSD-3-Clause | Flexible tracking of points. | Compare custom distances between estimated ground positions once each camera is calibrated. A tracker cannot infer an unseen person's location reliably. |

Check the exact revision, notices, dependencies and any weight licenses before reusing code. Independent adaptations of the published ByteTrack and OC-SORT methods are now tested with the existing OpenVINO outputs. See [results](tracker-results.md).

## Pilot design

1. Agree on what counts. A trip across any edge is an entry and a later exit. Track dwell-qualified visits separately. Agree how to treat staff, repeated visits, people stopping on the line and people cutting across a corner. Avoid reconciling totals by forcing entries and exits to agree.
2. For an open booth, draw the same footprint for all systems. Include approach floor on every side. Try a higher mounting angle with a clear view of each edge. If two cameras cover the same floor, measure duplicate crossings explicitly.
3. Reserve a separate scored run after setup. Include individuals, pairs and rows of three or four, simultaneous opposite traffic, passers-by, corner turns and long stops. Repeat from all open sides. Include furniture and people already inside.
4. Two observers should independently tally time and direction and resolve disagreements before inspecting system outputs. Record only event data. Export one timestamp per crossing from each implementation. Compare matched, missed and extra events by direction, group size and edge, plus net occupancy drift after the booth empties. A system that misses ten entries and ten exits can still show zero drift.
5. Set acceptance criteria per direction and group size in advance. Keep inference offline and export locally. Check throughput with all planned cameras active. Do not rely on headline percentages from doorway tests for a free-standing booth.
