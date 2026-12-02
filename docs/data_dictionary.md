# Data Dictionary (raw sources)

Describes the **raw** files as published. The profile statistics come from `notebooks/01_dataset_assessment.ipynb` (data snapshot: 2025-01-01 → 2026-10-31).
The cleaned tables produced in Phase 2 are described after the raw files, from `incidents_clean` onwards.

## 1. TTC delay incidents
Files: `data/raw/ttc/ttc_{bus,streetcar,subway}_delays_2025plus.csv`. Total: **189,335 rows**.
- Bus: 112,771
- Streetcar: 25,882
- Subway: 50,682

**Grain:** one row per logged delay incident. On-time trips are **not** recorded.

| Column | Raw type | Description | Missing | Quality notes |
|---|---|---|---|---|
| `_id` | int | Row number within each file | 0 % | Not an incident ID; not used for duplicate detection |
| `Date` | text | Incident date | 0 % | Bus uses `YYYY-MM-DDT00:00:00`, others `YYYY-MM-DD` |
| `Time` | text `HH:MM` | Incident time (24 h) | 0 % | All values parse |
| `Day` | text | Weekday name | 0 % | Redundant with `Date`. Wrong on all 235 rows of 2026-04-26 ("Saturday" instead of Sunday). |
| `Line` | text | Bus or streetcar route ("504 KING"), or subway line code (`YU` = Line 1, `BD` = Line 2, `SHP` = Line 4) | bus 1.2 %, streetcar 1.4 %, subway 0.4 % | 710 / 207 / 40 distinct labels. Route number leads in 99.6 % of bus/streetcar labels. Subway has combined and variant labels (`YU/BD`, `YU/ BD`). |
| `Station` | text | Incident location: station, intersection, garage or loop | 0 % | Free text. 17,752 bus / 3,344 streetcar / 1,280 subway distinct labels, with truncations and typos. |
| `Code` | text | Delay cause code (see the code table) | 0 % | 1st letter = cause family (E/M/P/S/T). 2nd letter = mode table (F bus, T streetcar, U subway). 4–7 % of incidents use undocumented codes. `XX…` = placeholder. |
| `Min Delay` | int | Minutes the vehicle or service was delayed | 0 % | 0–999. Zero-delay share: 12.9 % bus, 22.4 % streetcar, **65.9 % subway**. Extreme values (≥ 480 min, 0.26 %) are mostly bus diversions (`MFDV`). Bus and streetcar values are heaped on multiples of 5. |
| `Min Gap` | int | Minutes between this vehicle and the one ahead (service gap experienced by riders) | 0 % | Gap < Delay in 0.7–1.6 % of rows (logical inconsistency). **Gap = exactly 2 × delay for 83.5 % of bus, 60 % of streetcar and 28 % of subway incidents (delay > 0, excl. diversions)**, so it's mostly derived from the delay and can't be used as an independent measure of headway (Phase 4). |
| `Bound` | text | Direction: N, S, E, W, B (both) | bus 21.7 %, streetcar 23.1 %, subway 34.9 % | 30 rows have stray values (`8`, `Q`, `` ` ``, …) |
| `Vehicle` | text | Vehicle number | 0 % | `0` = no specific vehicle (39.6 % of subway rows) |

Exact duplicate rows (all fields identical except `_id`): **393 (0.21 %)**.

## 2. TTC cause-code tables
Files: `data/raw/ttc/ttc_{bus,streetcar,subway}_codes.csv`. **271 codes in total** (46 bus / 85 streetcar / 140 subway). No code appears in more than one table.

| Column | Description | Notes |
|---|---|---|
| `_id` | Row number | |
| `CODE` | Cause code | Joins to `Code` above |
| `DESCRIPTION` | Plain-text meaning | Double-encoded UTF-8 (en dashes appear as "â€“"). Repaired in `src/data/load.py`. |

**Cause families** (from the first letter; consistent with all descriptions):

| Letter | Family | Examples |
|---|---|---|
| E | Equipment / vehicle | Doors, brakes, HVAC, propulsion |
| M | Miscellaneous (passenger, medical, operational) | Ill customer, unsanitary vehicle, on diversion, weather |
| P | Plant / infrastructure | Signals, track, switches, traction power |
| S | Security | Disorderly patron, assault, police, suspicious package |
| T | Transportation / operator | No operator available, collisions, unable to maintain schedule |

## 3. Weather: ECCC daily climate data, TORONTO INTL A (Pearson)
Files: `data/raw/weather/eccc_pearson_daily_{2025,2026}.csv`. Station ID 51459, climate ID 6158731, at 43.68 °N, 79.63 °W, about 20 km north-west of downtown Toronto. **669 days** in the study period, with no duplicates. The 2026 file also contains empty future rows, which are filtered out.

| Column (used) | Unit | Description | Missing | Notes |
|---|---|---|---|---|
| `Date/Time` | date | Calendar day (local standard time) | 0 % | Join key to TTC `date` |
| `Max Temp (°C)` / `Min Temp (°C)` / `Mean Temp (°C)` | °C | Daily temperatures | 0 % | Range −20.8 to 36.8 |
| `Total Rain (mm)` | mm | Rainfall | 0.1 % | Flag `T` (trace) on 61 days |
| `Total Snow (cm)` | cm | Snowfall | 0.1 % | 53 days with ≥ 1 cm. Max 46.2 cm. |
| `Total Precip (mm)` | mm | Rain + snow water equivalent | 0 % | |
| `Snow on Grnd (cm)` | cm | Snow depth | 73.1 % | **Structurally missing**: reported in winter only |
| `Spd of Max Gust (km/h)` | km/h | Strongest gust | 21.2 % | Minimum reported value is 31 km/h, so missing probably means below threshold (to verify) |
| `* Flag` columns | code | `T` trace, `M` missing, `E` estimated | | ECCC conventions |

## 4. Kaggle case-study file (not used for analysis)
`data/raw/public_transport_delays.csv`: see `docs/00_initial_dataset_assessment.md`.

## Attribution
- **TTC data:** Toronto Transit Commission, via City of Toronto Open Data, under the Open Government Licence – Toronto. *Exact attribution wording to be confirmed on the portal before publishing.*
- **Weather data:** "based on Environment and Climate Change Canada data".

---
# Processed tables (Phase 2, `data/processed/*.parquet`)

## `incidents_clean`: one row per incident (188,939 rows)
| Column | Description |
|---|---|
| `mode` | bus / streetcar / subway |
| `date`, `timestamp` | Incident date and date-time |
| `year`, `month`, `year_month`, `weekday_num` (Mon=0), `weekday`, `is_weekend` | Calendar fields derived from `date` |
| `is_holiday`, `holiday_name`, `day_type` | Ontario holidays. `day_type` = Weekday / Weekend / Holiday. |
| `season` | Meteorological season (Dec–Feb = Winter, …) |
| `hour`, `service_period`, `is_peak` | Hour 0–23. Overnight / AM peak (06–09) / Midday / PM peak (15–19) / Evening. Peak = weekday non-holiday peak period. |
| `line`, `route_id`, `route_type` | Clean line name, route number (bus/streetcar), Regular / Night / Express / Subway / Unknown |
| `station` | Standardised subway station (77 values); empty for bus and streetcar |
| `location_raw`, `bound`, `vehicle` | Raw location text, cleaned direction, vehicle number |
| `code`, `cause_description`, `cause_family`, `code_documented` | Cause code, description, family (Equipment / Miscellaneous / Plant & infrastructure / Security / Transportation & operator / Unknown), whether the code is in the published tables |
| `min_delay`, `min_gap` | Minutes of delay and service gap (integers) |
| `severity` | No delay / Minor (1–9) / Moderate (10–29) / Severe (30–59) / Major (60+) |
| `is_zero_delay`, `is_severe` | Delay = 0. Delay ≥ `SEVERE_DELAY_MIN` (30). |
| `is_diversion`, `is_weather_cause`, `is_event_cause`, `is_replacement_bus`, `flag_gap_lt_delay` | Flags (see `cleaning_log.md`) |

## `daily_mode`: one row per date × mode (2,007 rows)
- **KPIs:**
  - `incidents`, `incidents_with_delay`, `severe_incidents`, `diversion_incidents`, `weather_cause_incidents`
  - `delay_minutes`, `delay_minutes_excl_diversions`
  - `median_delay_nonzero`, `p90_delay_nonzero`
- **Plus:** every `calendar` and `weather_daily` column

## `weather_daily`: one row per date (669 rows)
- **Measurements:** `temp_max_c`, `temp_min_c`, `temp_mean_c`, `rain_mm`, `snow_cm`, `precip_mm`, `snow_on_ground_cm`, `gust_max_kmh`
- **Flags:** `rain_trace`, `snow_trace`, `gusty_day`, `weather_imputed`
- **Bands:** `snow_band`, `rain_band`, `temp_band`, `weather_severity`

## `calendar`: one row per date (669 rows)
- `date`, `year`, `month`, `year_month`, `weekday_num`, `weekday`, `is_weekend`, `season`, `holiday_name`, `is_statutory`, `is_holiday`, `day_type`
