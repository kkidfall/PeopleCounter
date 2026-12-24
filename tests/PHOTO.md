[Obama standing in the Oval Office](https://commons.wikimedia.org/wiki/File:Obama_standing_in_the_Oval_Office.jpg), credited to whitehouse.gov, Executive Office of the President. The [original JPEG](https://upload.wikimedia.org/wikipedia/commons/a/a5/Obama_standing_in_the_Oval_Office.jpg) is mirrored by Wikimedia Commons and identified there as a US federal work in the public domain in the US (PD-USGov-POTUS). Unmodified, renamed oval-office.jpg. Used only as an offline positive control in verify_photo.py. No endorsement implied.

## Elevated and overhead views

Wikimedia Commons JPEG renditions, locally named overhead-N.jpg. Small overviews 0–3 were used to choose representative areas. Larger renditions 4–7 are cropped in memory for testing. No altered photographs are distributed. Retain attribution, mark changes and follow the respective share-alike terms for any future adaptations.

- 0 / 4. [Busy street seen from above, Vieux-Québec.jpg](https://commons.wikimedia.org/wiki/File:Busy_street_seen_from_above%2C_Vieux-Qu%C3%A9bec.jpg) by Wilfredor. [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). [Overview](https://upload.wikimedia.org/wikipedia/commons/thumb/a/af/Busy_street_seen_from_above%2C_Vieux-Qu%C3%A9bec.jpg/960px-Busy_street_seen_from_above%2C_Vieux-Qu%C3%A9bec.jpg) · [Test image](https://upload.wikimedia.org/wikipedia/commons/thumb/a/af/Busy_street_seen_from_above%2C_Vieux-Qu%C3%A9bec.jpg/3840px-Busy_street_seen_from_above%2C_Vieux-Qu%C3%A9bec.jpg)
- 1 / 5. [Rue Saint-Jean seen from above in winter, Quebec City.jpg](https://commons.wikimedia.org/wiki/File:Rue_Saint-Jean_seen_from_above_in_winter%2C_Quebec_City.jpg) by Wilfredor. [CC0](https://creativecommons.org/publicdomain/zero/1.0/). [Overview](https://upload.wikimedia.org/wikipedia/commons/thumb/8/88/Rue_Saint-Jean_seen_from_above_in_winter%2C_Quebec_City.jpg/960px-Rue_Saint-Jean_seen_from_above_in_winter%2C_Quebec_City.jpg) · [Test image](https://upload.wikimedia.org/wikipedia/commons/thumb/8/88/Rue_Saint-Jean_seen_from_above_in_winter%2C_Quebec_City.jpg/3840px-Rue_Saint-Jean_seen_from_above_in_winter%2C_Quebec_City.jpg)
- 2 / 6. [Crosswalk of Market at Third, San Francisco.jpg](https://commons.wikimedia.org/wiki/File:Crosswalk_of_Market_at_Third%2C_San_Francisco.jpg) by Dllu. [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). [Overview](https://upload.wikimedia.org/wikipedia/commons/thumb/b/b3/Crosswalk_of_Market_at_Third%2C_San_Francisco.jpg/960px-Crosswalk_of_Market_at_Third%2C_San_Francisco.jpg) · [Test image](https://upload.wikimedia.org/wikipedia/commons/thumb/b/b3/Crosswalk_of_Market_at_Third%2C_San_Francisco.jpg/3840px-Crosswalk_of_Market_at_Third%2C_San_Francisco.jpg)
- 3 / 7. [View of people from above at Centre Georges-Pompidou (4653064309).jpg](https://commons.wikimedia.org/wiki/File:View_of_people_from_above_at_Centre_Georges-Pompidou_(4653064309).jpg) by mertxe iturrioz. [CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0/). [Overview](https://upload.wikimedia.org/wikipedia/commons/thumb/6/6b/View_of_people_from_above_at_Centre_Georges-Pompidou_%284653064309%29.jpg/500px-View_of_people_from_above_at_Centre_Georges-Pompidou_%284653064309%29.jpg) · [Test image](https://upload.wikimedia.org/wikipedia/commons/thumb/6/6b/View_of_people_from_above_at_Centre_Georges-Pompidou_%284653064309%29.jpg/1920px-View_of_people_from_above_at_Centre_Georges-Pompidou_%284653064309%29.jpg)

## CPU results on the Mac test environment

OpenVINO 2026.5.1, person-detection-retail-0013 FP16, original 0.55 threshold, network denied, telemetry declined. The standing control yielded one accepted box (217,127,280,356) at 0.815430. Run verify_photo.py and verify_overhead.py from the project root in the isolated environment with network denied. The overhead script prints even rejected candidates. Hashes are in overhead.sha256.

The four test fields were chosen before scoring. Expected counts are manual counts of the main visible people excluding partial figures cut by the frame. These are oblique high angles, not a ceiling camera benchmark. Coordinates below are left, top, right, bottom in pixels relative to each crop, with right/bottom exclusive for crop selection. The detector resizes the selected image to 544 × 320 internally. Scores are model outputs, not calibrated probabilities.

| View and original crop | Expected | Accepted | Interpretation |
| --- | ---: | ---: | --- |
| 4 · Vieux-Québec (1340,1540,1980,1828) | 3 | 5 | Three primary walkers plus two cropped people at the top |
| 5 · Rue Saint-Jean shop (220,1924,1260,2524) | 5 | 7 | Three by the door, two walking away and two additional partial figures |
| 6 · San Francisco curb (1630,0,2480,432) | 2 | 1 | The upper pedestrian was missed. The accepted box overlaps both walkers |
| 7 · Centre Pompidou (300,0,1660,680) | 1 | 1 | Single walker |

All accepted boxes and confidence scores, in model order

- 4 — (343,39,413,233) 0.999023, (409,58,476,226) 0.997070, (254,97,312,284) 0.984375, (397,0,446,126) 0.959961, (437,0,490,117) 0.772461.
- 5 — (733,39,829,306) 0.996582, (592,67,696,308) 0.981445, (302,203,393,490) 0.968262, (211,129,279,386) 0.927734, (279,170,366,445) 0.906738, (643,0,726,185) 0.813477, (800,0,888,176) 0.777832.
- 6 — (418,77,503,307) 0.941895. A rejected candidate (422,55,490,207) scored 0.258789 in the upper person's region. The strongest other rejected candidate was (179,-5,387,340) at 0.416016, mostly over the pole.
- 7 — (319,290,520,606) 0.989258.

Four extra edge boxes are overcounts relative to the manual inclusion rule, not proof of hallucinated people. Confidence alone cannot enforce that rule. Position a zone away from cropped edges. No threshold tuning was performed. These stills do not test crossing direction, foot placement, occlusion recovery, or tracking accuracy.
