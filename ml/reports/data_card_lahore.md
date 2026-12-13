# Data card: lahore

- Hourly grid rows: 38232
- Rows with ground-truth target: 29084 (76.07%)
- Grid range (UTC): ['2022-08-04 00:00:00+00:00', '2026-12-13 23:00:00+00:00']
- Target range (UTC): ['2022-08-05 06:00:00+00:00', '2026-12-13 07:00:00+00:00']
- Target PM2.5 stats (µg/m³): {'count': 29084.0, 'mean': 120.1, 'std': 111.1, 'min': 0.0, '50%': 74.0, '90%': 279.0, '99%': 503.0, 'max': 974.0}
- Sensors kept: 22, dropped: 4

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
| boundary_layer_height | 11.42 |
| pm25 | 23.93 |
| n_sensors | 0.0 |

## Dropped sensors

- 14363855: only 8 valid hours
- 14686625: only 5 valid hours
- 17125528: only 3 valid hours
- 17768961: only 5 valid hours
