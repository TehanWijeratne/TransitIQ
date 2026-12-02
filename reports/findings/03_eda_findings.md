# Exploratory Analysis Findings (Phase 3)

- **Data:** 188,939 TTC delay incidents, 2025-01-01 → 2026-10-31, and daily weather at Toronto Pearson (ECCC).
- **Full analysis:** `notebooks/03_exploratory_analysis.ipynb`. Figures: `reports/figures/03_*.png`.

**Conventions:**
- Severe = delay ≥ 30 min.
- Percentiles use incidents with delay > 0.
- "Recommendation / hypothesis" items are suggestions to evaluate, **not causal conclusions**.
- Incident counts depend on service volume, which isn't in the data.

## A. Network-wide performance
| Mode | Incidents/day | Median delay | P90 | P95 | Severe % | Zero-delay % |
|---|---|---|---|---|---|---|
| Bus (incl. diversions) | 168.1 | 14 | 30 | 60 | 11.2 | 12.9 |
| Bus (excl. diversions) | 155.8 | 12 | 25 | 30 | 6.3 | 13.5 |
| Streetcar (incl.) | 38.7 | 10 | 45 | 71 | 13.4 | 22.4 |
| Streetcar (excl.) | 34.4 | 10 | 35 | 56 | 9.7 | 24.3 |
| Subway | 75.7 | 5 | 13 | 19 | 0.7 | 65.8 |

- **Shows:** 282 incidents/day across the network. The modes differ mainly in severity. The streetcar has the heaviest non-diversion tail.
- **Matters:** subway incidents are frequent but short. Bus and streetcar incidents are longer.
- **Recommendation:** always report bus and streetcar KPIs with diversions separated.

## B. Route intelligence
- **Shows:**
  - Bus frequency leaders (52 Lawrence West 3.7/day, 32 Eglinton West, 102 Markham Road) are not the severity leaders. Frequency vs severe rate: Spearman ρ = −0.34 (n = 134 routes).
  - Two of the top bus severity routes are driven by delays logged as *exactly* 30 min: 169 Huntingwood 86 %, 101 Downsview Park 41 %, against 4.6 % network-wide.
  - 59 Maple Leaf and 109 Ranee are severe without that pattern.
  - Streetcar: 501 Queen and 504 King are the most frequent; 505 Dundas and 506 Carlton have the highest day-route severe rates (about 13 %).
- **Matters:** "worst route" depends on the question, and recording conventions can distort severity rankings.
- **Recommendation:**
  - Score frequency and severity separately in Phase 7, with a recording-quality check.
  - Review whether "30" is used as a default delay entry.

## C. Temporal patterns
- **Shows:**
  - Bus volume follows the service day: 182 per weekday, 140 per weekend day, 118 per holiday.
  - Streetcar shows no weekday/weekend difference.
  - Bus severity is highest overnight (about 30 % severe at 02:00–03:00 vs about 8 % in the PM peak).
  - The subway 22:00 spike is a **logging artefact**: 697 entries at exactly 22:00, mostly "misc other" and an undocumented code, 73 % with zero delay.
  - February 2025 and January 2026 are the worst months.
- **Matters:** daytime volume mostly reflects service levels. Overnight riders face the longest disruptions.
- **Hypothesis / recommendation:**
  - Overnight severity might be linked to lower service frequency. (Phase 4 found this can't be tested with this data: `min_gap` is mostly calculated from the delay.)
  - Consider extra overnight recovery capacity.

## D. Causes (excluding diversions)
- **Shows:**
  - **Bus:** equipment "OTHER" (EFO) is the largest code (18 % of incidents and minutes), followed by no operator available (about 9–10 %). 6 codes account for 50 % of bus minutes.
  - **Streetcar:** auto foul rail is 6 % of incidents but 13 % of minutes.
  - **Subway:** security (28 %) and passenger/medical (41 %) causes dominate. Plant & infrastructure is 16 % of incidents but 23 % of minutes.
- **Matters:** each mode needs different levers. The largest bus cause can't be acted on as currently coded.
- **Recommendation:**
  - Split the EFO code into specific sub-codes.
  - Evaluate on-platform security and medical response for the subway.

## E. Weather
- **Shows:**
  - Within winter months, light and moderate snow make little difference.
  - The **8 heavy-snow days (≥ 10 cm)** stand out: bus 288 vs 160 incidents/day, severe bus incidents about 2×, non-diversion bus minutes about 2.6×.
  - Extreme cold (26 days) is also elevated, but overlaps with the storm periods.
  - Rain: small or inconclusive differences.
  - Hot days: elevated, but only 10 days.
  - Overall Spearman correlations are weak (0.07–0.15) because the effect is concentrated in a few extreme days.
- **Matters:** the planning problem is a handful of extreme storm days.
- **Recommendation / hypothesis:**
  - Consider storm protocols triggered by forecasts of ≥ 10 cm (tentative, based on 8 events).
  - Test the snow and cold effects with controls in Phase 4.

## F. Diversions
- **Shows:**
  - Bus diversions: median 65 min. They're 7 % of bus incidents but 42 % of bus delay-minutes.
  - 233 routes are affected, and the top 10 hold only about 19 % of diversion minutes.
  - The monthly share ranges from 29 to 55 %, highest in Jul–Oct 2026.
- **Matters:** this is largely planned disruption, which needs coordination rather than incident response.
- **Recommendation:** make diversions a separate KPI family. The 2026 increase could be linked to construction data in future.

## G. Subway stations
- **Shows:**
  - The top 15 of 77 stations account for about 46 % of station incidents.
  - Bloor-Yonge has the most (about 5/day), and 57 % of them are security incidents.
  - Terminals (Kennedy, Finch, Kipling, VMC) are dominated by passenger and medical causes.
  - Severity is uniformly low (median 4–5 min).
- **Matters:** cause profiles differ by station type (interchange vs terminal).
- **Recommendation / hypothesis:**
  - Station-type-specific interventions.
  - The terminal pattern may come from end-of-line train clearing (to test).

## Data-quality discoveries during EDA
1. Route severity is distorted by delays logged as a default "30" on some routes.
2. The subway 22:00 spike is administrative logging.
3. The largest bus cause code (EFO "OTHER") is non-specific.
