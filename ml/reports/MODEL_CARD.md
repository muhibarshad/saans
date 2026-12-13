# Model card: Saans PM2.5 forecaster (lahore)

## Intended use
Hour-by-hour forecasts of ground-level PM2.5 (µg/m³) for the next 1–48 hours in
Lahore, converted to US EPA AQI categories (2024 breakpoints), with a P10–P90
range. Meant for general public guidance (plan outdoor activity, masks, school runs).
**Not medical advice.** People with symptoms should see a doctor.

## Data
- Target: mean hourly PM2.5 across valid OpenAQ sensors within 25 km (US Embassy
  reference monitor, Clarity, AirGradient and Hawanama low-cost sensors), after dropping
  broken sensors and per-hour outliers. Sensors kept: 22,
  dropped: 4.
- Labelled hours: 29084 from 2022-08-05 06:00:00+00:00 to 2026-12-13 07:00:00+00:00 (UTC).
- Inputs: CAMS global PM2.5/PM10 (Open-Meteo), weather (Open-Meteo archive/forecast),
  calendar features, fire counts when FIRMS data exists.
- Holdout: target hours after 2026-10-14 07:00:00+00:00 (UTC), untouched during selection.

## Holdout metrics (champion per horizon)

| h | model | MAE | RMSE | R² | AQI acc | Unh. recall | persist. MAE | CAMS MAE | P10–P90 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | ridge | 13.2 | 19.3 | 0.95 | 0.88 | 1.00 | 15.9 | 72.6 | 78% |
| 3 | ridge | 27.3 | 37.9 | 0.81 | 0.75 | 1.00 | 40.1 | 72.6 | 73% |
| 6 | ridge | 34.7 | 47.4 | 0.71 | 0.68 | 1.00 | 66.2 | 72.6 | 63% |
| 12 | ridge_tuned | 38.0 | 51.2 | 0.66 | 0.64 | 1.00 | 88.9 | 72.6 | 60% |
| 24 | lightgbm_tuned | 38.6 | 52.2 | 0.64 | 0.66 | 1.00 | 53.6 | 72.6 | 74% |
| 36 | lightgbm_tuned | 40.0 | 54.8 | 0.61 | 0.65 | 0.99 | 95.0 | 72.6 | 76% |
| 48 | lightgbm_tuned | 39.9 | 54.8 | 0.61 | 0.65 | 1.00 | 61.5 | 72.6 | 74% |

## Limitations
- **Historical inputs are not true forecasts.** Phase 1 stores the latest CAMS and
  weather values per hour; for past hours these are analyses / reanalysis, not the
  forecast that was available at issue time. Training therefore sees slightly better
  inputs than production will, so live errors at long horizons may be higher than shown.
- **Sensor coverage changes over time.** The US Embassy monitor stops in March 2025;
  most low-cost sensors start mid/late 2025. Low-cost sensors read differently from
  reference monitors (humidity bias) and the sensor mix shifts the target's level.
- **Smog-season extremes.** Very high episodes (> 300 µg/m³) are rare in training data;
  the models tend to under-predict peaks, and P90 may be too low on the worst days.
- AQI is defined by EPA on 24-hour averages; hourly AQI here is an approximation.
- Islamic holidays (moving dates) are not in the holiday feature.
