# Cleaning & Transformation Log (Phase 2)

- **Code:** `src/data/clean.py`. Thresholds are in `src/config.py`.
- **Run:** `python -m src.data.clean` (or notebook `02_data_cleaning.ipynb`).
- **Tests:** `python -m pytest tests/test_clean.py` (29 tests).
- **Machine-readable audit trail:** `data/processed/cleaning_log.json`

## Incidents (189,335 raw → 188,939 clean; 396 removed = 0.21 %)
| # | Step | Rows affected | Decision and rationale |
|---|---|---|---|
| 1 | Remove exact duplicates | 393 removed | Every field identical, i.e. a double entry. First copy kept. |
| 2 | Standardise types | — | Bus `YYYY-MM-DDT00:00:00` and `YYYY-MM-DD` unified. `timestamp` = date + time. Minutes stored as integers. Every value converted; none failed. |
| 3 | Study-period filter | 0 | Fixes the snapshot to 2025-01-01 → 2026-10-31, so future monthly refreshes don't change results silently |
| 4 | Weekday from date | 235 corrected | Raw `Day` said "Saturday" for all of Sunday 2026-04-26. `Date` treated as truth. |
| 5 | Direction (`bound`) | 29 set to missing | Only N/S/E/W/B are valid. Stray digits and symbols removed. 22–35 % missing direction is left as is; direction is optional. |
| 6 | Lines / routes | 2,651 without line | Bus and streetcar: `route_id` = leading route number, and the display name is the most common label. Streetcar restricted to 301–312 and 501–512. Subway → Line 1/2/3/4, "Multiple lines" or "Unmapped". `route_type` = Regular / Night (300s) / Express (900s). |
| 6b | Remove near-duplicates | 3 removed | Same vehicle, minute, place and cause, logged with two spellings of the line label ("600 RAD" / "600"). Found by a unit test. |
| 7 | Subway stations | 1,280 labels → 77 stations; 5.2 % not a station | Rules (cut at "STATION", platform suffixes, positional prefixes, aliases for interchanges and renamings), then fuzzy matching (difflib ≥ 0.85) for rare typos only. Bus and streetcar locations stay as raw text and are analysed by route. |
| 8 | Cause codes | 11,815 (6.3 %) undocumented | Description joined from the published tables (encoding repaired). Family from the code's first letter. Undocumented codes are kept with description "Undocumented code". |
| 9 | Flags | see below | Nothing deleted |
| 10 | Time features | — | hour, weekday, weekend, Ontario holidays (rule-generated), meteorological season (from date), service period, `is_peak` (weekday non-holiday AM 06–09 / PM 15–19) |

**Flags:**
- `is_diversion`: 11,111 incidents. Bus: 7.3 % of incidents but 41.5 % of delay-minutes. Streetcar: 11.1 % and 28.5 %.
- `is_replacement_bus`: 2,793 bus-coded incidents in the streetcar file
- `flag_gap_lt_delay`: 1,882
- `is_zero_delay`, `is_severe`, `is_weather_cause`, `is_event_cause`
- `severity` band: No delay / 1–9 / 10–29 / 30–59 / 60+. The bounds sit on rounding heaps.

## Weather (669 days)
| Step | Rows | Decision |
|---|---|---|
| Rain/snow from zero precipitation | 0 | If total precip = 0, then rain = snow = 0 |
| Impute rain on a warm day | 1 (2025-02-25) | Rain and snow missing, precip 0.2 mm, mean +4.2 °C → rain = 0.2, snow = 0. Flagged `weather_imputed`. |
| Snow on ground, May–Oct | 368 → 0 | Structurally not reported outside winter. Winter gaps stay missing. |
| Gust indicator | 142 missing | `gusty_day` = gust ≥ 31 km/h. Missing is assumed to be below the reporting threshold (an assumption). |
| Bands | — | Snow, rain, temperature and composite weather severity (Normal / Adverse / Severe). These are analyst rules of thumb, not ECCC categories. Small groups: 8 heavy-snow days, 10 hot days, 22 severe days. |

## Decisions
| Decision | Status |
|---|---|
| Remove exact duplicates | Decided |
| Keep and flag diversions; report KPIs with and without them | Decided |
| Severe-delay threshold = 30 min, network-wide | Decided (headline KPI) |
| Remove 3 near-duplicates | Made during implementation (same incident, two label spellings) |
| Weather imputation for 2025-02-25 | Made during implementation (1 day, flagged) |

## What the threshold analysis showed
- Bus-route rankings by severe-incident rate are consistent for thresholds of 15–30 min (ρ = 0.69–0.90).
- They change substantially from 30 to 45 min (ρ = 0.47).
- So *frequent moderate* delays and *rare very long* delays affect **different routes**. The vulnerability index (Phase 7) should measure both.
