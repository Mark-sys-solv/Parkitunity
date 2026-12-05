# Occupancy model Basel - evaluation

- Target: free spaces **60 min** ahead, per garage (regression)
- Data: real, 15 garages, Open Data Basel-Stadt (dataset 100014), one row per garage per hour
- Features: free, hour, weekday, garage_id, capacity
- Split by time (no shuffling):
  - Train: 2025-12-03 to 2026-11-04, 113,266 rows
  - Validation: 2026-11-04 to 2026-11-18, 4,051 rows
  - Test: 2026-11-19 to 2026-12-02, 4,134 rows
- Trained: 2026-12-05T12:29:16+00:00

## Comparison on the validation set (MAE in spaces, lower is better)

| Model | Train MAE | Validation MAE |
|---|---:|---:|
| k-NN (k=3) | 5.79 | 9.80 |
| k-NN (k=5) | 6.52 | 9.85 |
| k-NN (k=10) | 7.38 | 10.43 |
| k-NN (k=20) | 8.43 | 11.41 |
| k-NN (k=50) | 10.35 | 13.72 |
| Baseline: same as now | 16.41 | 20.14 |

## Final result on the test set (used once, best model only)

| | Test MAE |
|---|---:|
| **k-NN (k=3)** | **8.79** |
| Baseline: same as now | 19.24 |

The model is off by 8.8 spaces on average, the baseline by 19.2.

## Later arrivals: one extra model per horizon

Chosen on the validation set like the 1-hour model, tested once. Between two horizons the app blends the two models (e.g. at 90 min the 1-hour and the 2-hour model count half each).

| Minutes ahead | Best model | Validation MAE | Test MAE | Baseline: same as now (test) |
|---:|---|---:|---:|---:|
| 120 | k-NN (k=3) | 15.34 | 13.18 | 36.35 |
| 180 | k-NN (k=5) | 19.85 | 16.20 | 52.23 |
| 240 | k-NN (k=5) | 23.32 | 18.53 | 67.51 |
| 360 | k-NN (k=5) | 28.85 | 21.75 | 95.80 |

## Feature importance

How much larger the MAE gets on the validation set when a feature is shuffled.

![Feature importance](feature_importance.svg)

| Feature | Extra MAE when shuffled |
|---|---:|
| Free spaces now | +204 |
| Capacity | +26 |
| Hour of day | +20 |
| Garage | +16 |
| Weekday | +8.6 |
