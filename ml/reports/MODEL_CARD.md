# Model card: Saans PM2.5 forecaster (lahore)

## Intended use
Hour-by-hour forecasts of ground-level PM2.5 (µg/m³) for the next 1–48 hours in
Lahore, converted to US EPA AQI categories (2024 breakpoints), with a P10–P90
range. Meant for general public guidance (plan outdoor activity, masks, school runs).
**Not medical advice.** People with symptoms should see a doctor.

## Data
- Target: mean hourly PM2.5 across valid OpenAQ sensors within 25 km (US Embassy
  reference monitor, Clarity, AirGradient and Hawanama low-cost sensors), after dropping
  broken sensors and per-hour outliers. Sensors kept: 74,
  dropped: 11.
- Labelled hours: 29245 from 2022-08-05 06:00:00+00:00 to 2026-12-13 09:00:00+00:00 (UTC).
- Inputs: CAMS global PM2.5/PM10 (Open-Meteo), weather (Open-Meteo archive/forecast),
  calendar features, fire counts when FIRMS data exists.
- Holdout: target hours after 2026-10-14 09:00:00+00:00 (UTC), untouched during selection.

## Holdout metrics (champion per horizon)

| h | model | MAE | RMSE | R² | AQI acc | Unh. recall | persist. MAE | CAMS MAE | P10–P90 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | linear | 11.3 | 16.6 | 0.96 | 0.88 | 0.99 | 14.3 | 68.7 | 74% |
| 3 | ridge | 24.2 | 34.0 | 0.83 | 0.77 | 1.00 | 37.5 | 68.7 | 72% |
| 6 | ridge | 31.3 | 43.2 | 0.73 | 0.70 | 1.00 | 62.4 | 68.7 | 65% |
| 12 | ridge_tuned | 34.5 | 46.7 | 0.68 | 0.66 | 1.00 | 84.0 | 68.7 | 58% |
| 24 | ridge_tuned | 35.3 | 47.6 | 0.67 | 0.67 | 1.00 | 47.7 | 68.7 | 54% |
| 36 | random_forest_tuned | 37.8 | 51.9 | 0.61 | 0.65 | 1.00 | 90.4 | 68.7 | 54% |
| 48 | random_forest_tuned | 37.1 | 51.0 | 0.62 | 0.66 | 1.00 | 57.6 | 68.7 | 58% |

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
