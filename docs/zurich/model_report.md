# Occupancy model Zurich - evaluation

- Target: free spaces **60 min** ahead, per garage (regression)
- Data: real, 37 garages, ParkenDD history, one row per garage per 15 minutes
- Features: free, hour, weekday, garage_id, capacity
- Split by time (no shuffling):
  - Train: 2025-11-22 to 2026-10-25, 833,064 rows
  - Validation: 2026-10-25 to 2026-11-08, 49,580 rows
  - Test: 2026-11-08 to 2026-11-22, 46,309 rows
- Trained: 2026-12-05T12:29:19+00:00

## Comparison on the validation set (MAE in spaces, lower is better)

| Model | Train MAE | Validation MAE |
|---|---:|---:|
| k-NN (k=10) | 4.38 | 7.54 |
| k-NN (k=20) | 4.74 | 7.76 |
| k-NN (k=5) | 4.02 | 7.99 |
| k-NN (k=50) | 5.31 | 8.40 |
| k-NN (k=3) | 3.84 | 8.51 |
| Baseline: same as now | 8.72 | 10.50 |

## Final result on the test set (used once, best model only)

| | Test MAE |
|---|---:|
| **k-NN (k=10)** | **6.93** |
| Baseline: same as now | 9.98 |

The model is off by 6.9 spaces on average, the baseline by 10.0.

## Later arrivals: one extra model per horizon

Chosen on the validation set like the 1-hour model, tested once. Between two horizons the app blends the two models (e.g. at 90 min the 1-hour and the 2-hour model count half each).

| Minutes ahead | Best model | Validation MAE | Test MAE | Baseline: same as now (test) |
|---:|---|---:|---:|---:|
| 120 | k-NN (k=10) | 11.37 | 9.94 | 18.41 |
| 180 | k-NN (k=10) | 14.13 | 11.94 | 25.95 |
| 240 | k-NN (k=10) | 15.79 | 13.27 | 32.54 |
| 360 | k-NN (k=20) | 17.29 | 14.73 | 43.94 |

## Feature importance

How much larger the MAE gets on the validation set when a feature is shuffled.

![Feature importance](feature_importance.svg)

| Feature | Extra MAE when shuffled |
|---|---:|
| Free spaces now | +108 |
| Capacity | +31 |
| Hour of day | +9.3 |
| Garage | +8.7 |
| Weekday | +2.3 |
