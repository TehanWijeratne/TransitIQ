# Initial Dataset Assessment

> **Case study: evidence-based rejection of a dataset.**
> This dataset was assessed and then **rejected** as the analytical foundation of TransitIQ (decision taken 2026-12-01). It's kept as documentation showing data quality assessment, statistical validation, detection of synthetic patterns, predictive-feasibility testing and target-leakage identification.
> The primary dataset is now real Toronto Transit Commission (TTC) delay data. See `01_ttc_data_assessment.md`.

**File:** `data/raw/public_transport_delays.csv` (267 KB)
**Source:** Kaggle, "Public Transport Delays with Weather & Events" (khushikyad001)
**Assessed:** 2026-12-01 with pandas 3.1.2, SciPy 1.18.1 and scikit-learn 1.9.1
**Status:** final. This assessment is why I switched to the TTC data; notebook 01 assesses the TTC files instead.

---

## 1. Structure and dimensions
- **2,000 rows × 24 columns.** One row is one scheduled trip.
- `trip_id` runs from T00000 to T01999 and is unique.

## 2. Columns
| Group | Columns |
|---|---|
| Identifiers | `trip_id`, `route_id` (20), `origin_station` (50), `destination_station` (50), `transport_type` (Bus/Metro/Train/Tram) |
| Time | `date`, `time`, `scheduled_departure`, `scheduled_arrival`, `weekday` (0=Mon), `peak_hour` (0/1), `holiday` (0/1), `season` |
| Outcome | `actual_departure_delay_min`, `actual_arrival_delay_min`, `delayed` (0/1) |
| Weather | `weather_condition` (6 levels), `temperature_C`, `humidity_percent`, `wind_speed_kmh`, `precipitation_mm` |
| Events / traffic | `event_type` (5 types + "None"), `event_attendance_est` (0/500/2,000/10,000/50,000), `traffic_congestion_index` (0–99) |

## 3. Data types
- `date`, `time`, `scheduled_departure` and `scheduled_arrival` load as text. They need parsing.
- Everything else loads with a sensible type.

## 4. Missing values
- There are **no real missing values.**
- Watch out: pandas reads the literal text `"None"` in `event_type` as missing by default, which shows up as 1,173 "missing" values. "None" means *no event*, so I must load the file with `keep_default_na=False`.

## 5. Duplicates
- There are no duplicate rows or duplicate trip IDs.

## 6. Ranges and outliers
| Variable | Range | Note |
|---|---|---|
| Arrival delay | −3 to 29 min | Integers. The distribution is roughly flat, with **no long right tail**. |
| Departure delay | −2 to 19 min | Integers, roughly flat. |
| Temperature | −5 to 35 °C | Statistically indistinguishable from a uniform distribution (KS p = 0.79) |
| Humidity / wind / precipitation | 30–99 % / 0–59 km/h / 0–20 mm | All consistent with a uniform distribution (KS p > 0.14) |
| Congestion | 0–99 | Close to uniform |

- No values are physically impossible.
- There are also none of the extreme delays (60+ minutes) that real networks produce.
- 45 trips have a scheduled arrival "before" departure. These all leave at 23:xx and arrive after midnight, so it's a date roll-over to fix in cleaning, not an error.

## 7. Date and time coverage
- **22 days only: 2023-01-01 to 2023-01-22.**
- One trip every 15 minutes, exactly, around the clock. 96 slots × ~21 days = 2,000 rows.
- Real networks don't run one vehicle per 15 minutes across all modes at 3 a.m.
- No monthly, seasonal or long-term trend analysis is possible.

## 8. Cardinality
- 4 transport types, 20 routes and 50 stations.
- Each route has ~100 trips and each station ~40, so samples per group are small.
- **Every route is served by all four transport types.** In a real network a route belongs to one mode, so "routes" here aren't real lines.
- 46 trips have the same origin and destination station.

## 9. Target variable
- **`actual_arrival_delay_min`:** mean 13.3 min, median 13, std 9.3.
- **`delayed`** = 1 for 75 % of trips.
- `delayed` is exactly `actual_arrival_delay_min > 5`, with 100 % agreement.
  - It's a derived column, not independent information.
  - Using it as a feature next to the delay minutes, or the other way round, would be **target leakage**.
- Departure delay and arrival delay have essentially zero correlation (r = −0.007). In reality, a late departure is the strongest predictor of a late arrival.

## 10. Logical consistency (the decisive checks)
| Check | Result | Expected if real |
|---|---|---|
| `weekday` vs `date` | Matches 100 % | ✓ |
| `season` vs `date` | All rows are in January, yet they split evenly across Winter / Spring / Summer / Autumn | All "Winter" |
| `holiday` vs `date` | Varies **row by row within the same day** (~9 % of rows on every date) | Constant within a date |
| `peak_hour` vs time of day | ~27 % at **every** hour, including 00:00–04:00 | Concentrated in the commuting hours |
| `event_attendance_est` vs `event_type` | Independent. Trips with no event can have 50,000 attendees. | 0 when there's no event |
| Weather vs season | Independent (χ² p = 0.25). Snow and Clear are equally likely. | Strongly linked |

## 11. Is the dataset synthetic?
**Conclusion: almost certainly synthetic.** Each column appears to be drawn independently at random, with no causal structure built in. The evidence:
- **Uniform distributions:** continuous variables and category frequencies are flat. Weather levels make up 16–17 % each and modes 25–26 % each.
- **Broken calendars:** `season`, `holiday` and `peak_hour` contradict the timestamps.
- **No physical relationships:** departure delay doesn't relate to arrival delay, and event attendance doesn't relate to event type.
- **No association with delay**, shown in the next section.

## 12. Is there any signal?
| Test | Result |
|---|---|
| Spearman ρ between arrival delay and each of 10 numeric features | All \|ρ\| ≤ 0.05. Only event attendance has p < 0.05 (ρ = 0.05, p = 0.025), which is what chance alone predicts for 1 test in 10. |
| Kruskal-Wallis on arrival delay by mode, weather, event, season, route, hour and origin | **None significant** (all p ≥ 0.20). Group means differ by ~1 min. |
| 5-fold CV regression (linear and random forest) | R² ≈ −0.04, MAE ≈ 8.1, compared with 7.95 for always predicting the mean. **The models are worse than the baseline.** |
| Random-forest classifier for `delayed` | 75.0 % accuracy, identical to always guessing "delayed" |

None of the variables carries detectable information about delays.

## 13. Implications for TransitIQ
- **Feasible:** cleaning, KPI calculation, SQL design, dashboard engineering, and running statistical tests correctly, including when the results are null.
- **Not feasible honestly:**
  - "Weather/events/congestion drive delays" findings
  - Predictive modelling
  - A route vulnerability ranking that means anything (the differences between routes are noise)
  - Model-based what-if scenarios
  - Seasonal or trend analysis
- Any "insight" drawn from this data would describe the random generator, not a transit system.
