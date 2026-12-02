# TTC & Weather Data Source Assessment

**Status:** pre-download research (2026-12-01). **Counts in table 1.3 and section 1.5 were updated with full-file figures from notebook 01.** Findings come from the official portal metadata and API, and from **~9,000-row API samples per mode** spread across each file. All figures will be re-verified on the full files in Phase 1.

---

## 1. Primary source: TTC delay data

### 1.1 Official source and availability
| Item | Finding |
|---|---|
| Publisher | Toronto Transit Commission, via the City of Toronto Open Data portal (CKAN) |
| Datasets | `ttc-bus-delay-data`, `ttc-streetcar-delay-data`, `ttc-subway-delay-data` |
| Refresh | Monthly. Last refresh was 2026-11-23, and the data runs to **2026-10-31**. |
| Formats | CSV / JSON / XML / API (2025 onwards), and yearly XLSX files (2014–2024) |
| Licence | **Open Government Licence – Toronto** (the portal metadata's `license_title`). The licence page URL returned 404, so the **exact attribution wording still needs verifying** on the portal before I publish. |

### 1.2 Structure (2025+ files, all three modes)
`Date, Time, Day, Line, Station, Code, Min Delay, Min Gap, Bound, Vehicle`

| Column | Meaning |
|---|---|
| `Date`, `Time`, `Day` | When the incident occurred (minute resolution) |
| `Line` | Route, e.g. "504 KING" or "102 MARKHAM ROAD", or subway line (YU, BD, SHP) |
| `Station` | Location, written as **free text**. It can be a station, an intersection or a garage. |
| `Code` | Delay cause code. It joins to the published *Code Descriptions* table (46 bus / 85 streetcar / 140 subway codes). |
| `Min Delay` | Minutes the vehicle was delayed |
| `Min Gap` | Minutes between this vehicle and the one ahead, i.e. the service gap riders experienced |
| `Bound` | Direction (N/S/E/W) |
| `Vehicle` | Vehicle number |

### 1.3 Coverage (2025-01-01 to 2026-10-31, 22 months)
| Mode | Incidents | Lines | Distinct "stations" | Codes used (sample) |
|---|---|---|---|---|
| Bus | 112,771 | 710 labels (168 with ≥100 incidents) | 17,752 (messy free text) | 75 |
| Streetcar | 25,882 | 207 labels (15 with ≥100) | 3,344 | 149 |
| Subway | 50,682 | 40 labels (5 with ≥100) | 1,280 | 143 |

Historical yearly files go back to **2014**. Their schema and cause codes **have not been verified**; older bus files are known to use a different layout.

### 1.4 Is this real operational data? **Yes, with strong evidence**
- **Heavy-tailed delays:**
  - Bus: median 11 min, p90 30 min, p99 276 min, max 928.
  - Subway: median 0, p90 7, p99 25.
  - Real disruption data looks like this. The Kaggle data was flat.
- **Real time-of-day structure:**
  - Bus incidents peak 14:00–18:00 and at the 06:00 service start.
  - Subway incidents almost vanish at 03:00–04:00, when the subway is closed.
- **Real places and lines:** 501 Queen, 504 King, Line 1 Yonge–University and Kennedy Station all exist.
- **Specific operational cause codes:** signal failures, door faults, "Priority One – train in contact with person", operator not available, and more.
- **Human data-entry noise**, the kind only a real log has: typos, truncated station names, "YU/ BD" vs "YU/BD".

### 1.5 Data quality (sample estimates)
| Issue | Magnitude | Planned treatment |
|---|---|---|
| `Bound` missing | 21.7 % bus, 23.1 % streetcar, 34.9 % subway | Keep the rows. Treat direction as optional. |
| `Line` missing | ~1–1.5 % | Exclude from line-level analysis only |
| **Zero-minute incidents** | 12.9 % bus, 22.4 % streetcar, **65.9 % subway** | These are logged incidents with no delay. Analyse them separately (incident frequency vs delay severity). |
| Extreme delays (hours) | Present in all modes | Investigate, not delete. They may be closures or major incidents. Use robust statistics (median, p90). |
| Free-text stations | 17,752 bus / 3,344 streetcar / 1,280 subway labels | Light standardisation for subway stations. For bus and streetcar, analyse by line, not station. |
| Line label variants | e.g. YU/BD, "YU/ BD", bus routes inside the subway file | Mapping table |
| Encoding errors in code descriptions | e.g. "â" instead of "–" | Fix on load (UTF-8 / cp1252 repair) |
| `Min Gap` < `Min Delay` | ~1 % | Flag as a logical inconsistency |

### 1.6 The key structural limitation: it's an *incident log*, not a *trip log*
- The data records **only disruptions**. There are no records of trips that ran on time, and no count of scheduled trips.
- **On-time performance % and "probability a trip is delayed" can't be calculated.**
  - Any KPI must be incident-based: counts, minutes lost, severity.
  - Exception: adding the TTC GTFS schedule to estimate service volume, but that's out of scope for now.
- **Route rankings by raw incident count are biased toward busy routes.**
  - More buses → more incidents, even if each bus is equally reliable.
  - Severity measures (median delay, % severe) don't depend on service volume. Counts must be read with this caveat.

### 1.7 Cause taxonomy
- The first letter of each code appears to mark a cause family:
  - **E**: Equipment / vehicle
  - **M**: Miscellaneous (passengers, diversions, medical)
  - **P**: Plant / infrastructure (track, signals, power)
  - **S**: Security
  - **T**: Transportation / operator
- The second letter marks the mode: F = bus, T = streetcar, U = subway.
- This is **inferred from the descriptions** and will be validated in Phase 1. If it holds, I get a clean, analysable cause hierarchy: family → code → description.

---

## 2. Weather source: Environment and Climate Change Canada (ECCC)

### 2.1 Candidate stations (daily data, 2025-01 to 2026-10)
| Station | Location | Temp | Rain / snow split | Total precip | Max gust |
|---|---|---|---|---|---|
| **TORONTO INTL A** (Pearson, ID 51459) | ~20 km NW of downtown | 0 % missing | **0 % missing** | 0 % missing | ~22 % missing |
| TORONTO CITY (ID 31688) | Downtown | 1–2 % missing | **100 % missing** | 1–2 % missing | 100 % missing |
| TORONTO CITY CENTRE (ID 48549) | Island airport | 1–2 % missing | 100 % missing | 2–11 % missing | ~23 % missing |

`Snow on ground` is 64–100 % missing at every station. It's probably reported only in winter, which will be checked.

**Hourly data** is available at Pearson, but **hourly precipitation is blank**. Hourly weather would only give me temperature, wind, visibility and a text "Weather" description.

### 2.2 Compatibility verdict
- **Geography:** compatible at **city scale**. One station represents all of Toronto, so I can't analyse weather per route. Pearson is not downtown; lake-effect snow can differ across the city. I document this as measurement error.
- **Time:** full overlap with the TTC 2025–2026 period. The weather is **daily**, so the integration grain is **date × mode** (or date × line), not individual incidents at specific times.
- **Built-in validation:** TTC has weather cause codes (`MUWEA`, `MTWEA`, `MFWEA`, `PUTIS` ice/snow, `PUSIS`). If weather-coded incidents spike on high-snow days at Pearson, that independently confirms the join is meaningful.

### 2.3 Licence
- ECCC's own *Licence Agreement for Use of ECCC Data* allows use and redistribution, with attribution: "based on Environment and Climate Change Canada data".
- It's a limited licence, not a standard open licence. Uses it doesn't specify need permission. A non-commercial portfolio project with attribution fits within normal use, but I'll document this.
- Data is provided "as is".

### 2.4 Recommended
- **Primary:** Pearson daily (temp max/min/mean, rain, snow, total precipitation, max gust).
- **Optional:** Toronto City daily temperature as a downtown cross-check.

---

## 3. Events and holidays
- **Holidays:** Ontario statutory holidays can be derived as a documented calendar table (~20 dates in the period).
- **Events:** no event dataset is attached.
  - TTC cause codes include *parades/marches* (`MFPR`, `MTPR`), police holds and *force majeure*, so event-*caused* incidents can be analysed through codes.
  - Linking delays to concerts or sports would need an external events calendar. Not recommended for now (low reliability, high effort).
