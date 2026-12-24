# Same-frame tracking comparison

A match is a crossing with the correct direction and timing. Grouped columns are subsets of all crossings. The 3+ subset comprises 20 events in three previously inspected clips. These are visual estimates without independent human review.

The classic row is the existing overlap counter. The heads suffix adds projected heads using the previous 0.55 setting. All rows use identical strong person boxes. Only ByteTrack and hybrid can maintain a track from a weak box.

## Within 0.8 seconds

| Tracker | 3+ | 2+ | Enter | Leave | Matched | Miss | Extra | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| classic | 10/20 | 43/60 | 37/47 | 37/49 | 74/96 | 22 | 0 | 100.0% | 77.1% | 87.1% |
| bytetrack | 10/20 | 39/60 | 32/47 | 37/49 | 69/96 | 27 | 0 | 100.0% | 71.9% | 83.6% |
| ocsort | 11/20 | 41/60 | 32/47 | 39/49 | 71/96 | 25 | 0 | 100.0% | 74.0% | 85.0% |
| hybrid | 10/20 | 38/60 | 31/47 | 37/49 | 68/96 | 28 | 0 | 100.0% | 70.8% | 82.9% |
| classic_heads | 11/20 | 44/60 | 38/47 | 38/49 | 76/96 | 20 | 0 | 100.0% | 79.2% | 88.4% |
| bytetrack_heads | 10/20 | 39/60 | 34/47 | 37/49 | 71/96 | 25 | 0 | 100.0% | 74.0% | 85.0% |
| ocsort_heads | 10/20 | 39/60 | 32/47 | 38/49 | 70/96 | 26 | 0 | 100.0% | 72.9% | 84.3% |
| hybrid_heads | 10/20 | 38/60 | 33/47 | 37/49 | 70/96 | 26 | 0 | 100.0% | 72.9% | 84.3% |

### Clustered crossings, three or more

| Tracker | ThreePastShop1 | ThreePastShop2 | OneStopMoveEnter1 |
|---|---:|---:|---:|
| classic | 3/6 | 4/8 | 3/6 |
| bytetrack | 2/6 | 4/8 | 4/6 |
| ocsort | 3/6 | 4/8 | 4/6 |
| hybrid | 2/6 | 4/8 | 4/6 |
| classic_heads | 3/6 | 4/8 | 4/6 |
| bytetrack_heads | 2/6 | 4/8 | 4/6 |
| ocsort_heads | 3/6 | 4/8 | 3/6 |
| hybrid_heads | 2/6 | 4/8 | 4/6 |

## Within 0.4 seconds

| Tracker | 3+ | 2+ | Enter | Leave | Matched | Miss | Extra | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| classic | 9/20 | 39/60 | 35/47 | 35/49 | 70/96 | 26 | 4 | 94.6% | 72.9% | 82.4% |
| bytetrack | 9/20 | 36/60 | 31/47 | 35/49 | 66/96 | 30 | 3 | 95.7% | 68.8% | 80.0% |
| ocsort | 10/20 | 36/60 | 28/47 | 37/49 | 65/96 | 31 | 6 | 91.5% | 67.7% | 77.8% |
| hybrid | 10/20 | 35/60 | 29/47 | 36/49 | 65/96 | 31 | 3 | 95.6% | 67.7% | 79.3% |
| classic_heads | 10/20 | 40/60 | 35/47 | 36/49 | 71/96 | 25 | 5 | 93.4% | 74.0% | 82.6% |
| bytetrack_heads | 9/20 | 36/60 | 32/47 | 35/49 | 67/96 | 29 | 4 | 94.4% | 69.8% | 80.2% |
| ocsort_heads | 9/20 | 35/60 | 29/47 | 36/49 | 65/96 | 31 | 5 | 92.9% | 67.7% | 78.3% |
| hybrid_heads | 10/20 | 35/60 | 30/47 | 36/49 | 66/96 | 30 | 4 | 94.3% | 68.8% | 79.5% |

Both baselines reproduced their previous timestamps. [Event evidence](tracker-events.csv) · [Method](../TRACKING.md)
