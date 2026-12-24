# Same footage with a head detector

Fourteen CAVIAR recordings, 9,541 frames, 96 visually estimated crossings. See [method and limitations](HEADS.md).

The 3+ column is a subset of the 2+ column. Extra predictions are reported over all crossings. F1 accounts for extra and missed events.

## Within 0.8 seconds

| Method | 3+ | 2+ | Entries | Exits | All | Extra | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Current overlap mode | 10/20 | 43/60 | 37/47 | 37/49 | 74/96 | 0 | 87.1% |
| Only heads | 8/20 | 30/60 | 22/47 | 25/49 | 47/96 | 0 | 65.7% |
| Body plus unmatched heads | 9/20 | 42/60 | 38/47 | 36/49 | 74/96 | 0 | 87.1% |
| Body plus nearby unmatched heads | 8/20 | 41/60 | 37/47 | 35/49 | 72/96 | 0 | 85.7% |
| Only heads at 0.55 | 0/20 | 6/60 | 3/47 | 6/49 | 9/96 | 0 | 17.1% |
| Body plus unmatched heads at 0.55 | 11/20 | 44/60 | 38/47 | 38/49 | 76/96 | 0 | 88.4% |
| Body plus nearby heads at 0.55 | 11/20 | 44/60 | 37/47 | 38/49 | 75/96 | 0 | 87.7% |
| Independent counters merged by time | 11/20 | 44/60 | 37/47 | 38/49 | 75/96 | 0 | 87.7% |
| Independent counters merged at 0.55 | 10/20 | 43/60 | 37/47 | 37/49 | 74/96 | 0 | 87.1% |

### Groups of three or more by clip

| Method | ThreePastShop1 | ThreePastShop2 | OneStopMoveEnter1 |
|---|---:|---:|---:|
| Current overlap mode | 3/6 | 4/8 | 3/6 |
| Only heads | 2/6 | 2/8 | 4/6 |
| Body plus unmatched heads | 1/6 | 4/8 | 4/6 |
| Body plus nearby unmatched heads | 1/6 | 4/8 | 3/6 |
| Only heads at 0.55 | 0/6 | 0/8 | 0/6 |
| Body plus unmatched heads at 0.55 | 3/6 | 4/8 | 4/6 |
| Body plus nearby heads at 0.55 | 3/6 | 4/8 | 4/6 |
| Independent counters merged by time | 3/6 | 4/8 | 4/6 |
| Independent counters merged at 0.55 | 3/6 | 4/8 | 3/6 |

## Within 0.4 seconds

| Method | 3+ | 2+ | Entries | Exits | All | Extra | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Current overlap mode | 9/20 | 39/60 | 35/47 | 35/49 | 70/96 | 4 | 82.4% |
| Only heads | 8/20 | 29/60 | 21/47 | 20/49 | 41/96 | 6 | 57.3% |
| Body plus unmatched heads | 9/20 | 40/60 | 37/47 | 35/49 | 72/96 | 2 | 84.7% |
| Body plus nearby unmatched heads | 8/20 | 39/60 | 36/47 | 34/49 | 70/96 | 2 | 83.3% |
| Only heads at 0.55 | 0/20 | 5/60 | 3/47 | 5/49 | 8/96 | 1 | 15.2% |
| Body plus unmatched heads at 0.55 | 10/20 | 40/60 | 35/47 | 36/49 | 71/96 | 5 | 82.6% |
| Body plus nearby heads at 0.55 | 10/20 | 40/60 | 35/47 | 36/49 | 71/96 | 4 | 83.0% |
| Independent counters merged by time | 10/20 | 40/60 | 35/47 | 36/49 | 71/96 | 4 | 83.0% |
| Independent counters merged at 0.55 | 9/20 | 39/60 | 35/47 | 35/49 | 70/96 | 4 | 82.4% |
