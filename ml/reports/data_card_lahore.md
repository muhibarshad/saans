# Data card: lahore

- Hourly grid rows: 38268
- Rows with ground-truth target: 29245 (76.42%)
- Grid range (UTC): ['2022-08-04 00:00:00+00:00', '2026-12-15 11:00:00+00:00']
- Target range (UTC): ['2022-08-05 06:00:00+00:00', '2026-12-13 09:00:00+00:00']
- Target PM2.5 stats (µg/m³): {'count': 29245.0, 'mean': 120.4, 'std': 111.1, 'min': 0.0, '50%': 73.5, '90%': 280.2, '99%': 499.0, 'max': 974.0}
- Sensors kept: 74, dropped: 11

## Missing % per column

| column | missing % |
| --- | --- |
| cams_pm25 | 0.0 |
| cams_pm10 | 0.0 |
| temperature_2m | 0.0 |
| relative_humidity_2m | 0.0 |
| dew_point_2m | 0.0 |
| surface_pressure | 0.0 |
| precipitation | 0.0 |
| wind_speed_10m | 0.0 |
| wind_direction_10m | 0.0 |
| boundary_layer_height | 11.41 |
| pm25 | 23.58 |
| n_sensors | 0.0 |

## Dropped sensors

- 14363855: only 8 valid hours
- 14686625: only 5 valid hours
- 14686628: only 25 valid hours
- 14686630: only 5 valid hours
- 14686639: only 21 valid hours
- 14806380: only 83 valid hours
- 17125528: only 3 valid hours
- 17766073: only 1 valid hours
- 17768961: only 5 valid hours
- 17769586: only 128 valid hours
- 17769596: only 147 valid hours
