# data/history (Part A)

Training and replay history for Hyderabad. Rebuild with `ml/fetch_cpcb.py` then `ml/build_dataset.py`.

| File | Source | Licence |
|---|---|---|
| `cpcb_hyderabad_<year>.parquet` (2019–2025) | CPCB/TSPCB CAAQMS 15-minute data via [Vonter/india-cpcb-aqi](https://github.com/Vonter/india-cpcb-aqi) yearly releases, averaged to hourly means | ODbL 1.0 (dataset); data © CPCB |
| `stations.json` | 14 Hyderabad stations; **coordinates approximate** (the archive has none) | — |
| `era5_points.parquet` | Open-Meteo archive (ERA5), 4 points around the city, hourly 2019–2025 | CC BY 4.0 |
| `cams_points.parquet` | Open-Meteo air-quality history (CAMS global), same points, Aug 2022 – 2025 (none earlier) | CC BY 4.0 |
| `panel.parquet` | Joined panel (not committed; `ml/build_dataset.py` rebuilds it in seconds) | — |

Notes:
- **Timestamps.** The source marks timestamps as UTC, but they are IST wall-clock times: ozone peaks at 13:00, temperature at 14:00 and NO2 at 10:00 in the raw labels. `fetch_cpcb.py` shifts each 15-minute value by −5:30 before averaging, so hours here are true UTC, labelled by the hour they start. With the fix, Diwali 2025 peaks at 16:00 UTC (21:30 IST).
- Values outside physical ranges (e.g. PM2.5 > 1000 µg/m³) are dropped. `n_<pollutant>` columns count the valid 15-minute values per hour.
- Completeness of PM2.5 is ~38 % in 2019–2021 (only some stations operated) and 79–86 % in 2022–2025.
