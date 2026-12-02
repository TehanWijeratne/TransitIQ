# TransitIQ: executive summary

## What I looked at
TransitIQ looks at when, where and under what conditions the Toronto Transit Commission (TTC) logs service disruptions, and how long they last. I used the TTC's own delay logs for buses, streetcars and the subway from January 2025 to October 2026, and daily weather from Toronto Pearson Airport. After cleaning, that's **188,939 incidents over 669 days**, or about **282 a day** across the network.

One thing shapes how everything below should be read. The TTC data records incidents, not trips or passengers. It doesn't say how many trips ran, how many people were affected, or how many trips ran on time. So I don't report on-time performance, passenger impact or the chance of a given trip being disrupted. A busy route that runs more service will log more incidents even if each trip is just as reliable.

## The main findings
**1. Heavy snow is strongly linked to more bus incidents.**
On days with 10 cm or more of snow, buses logged about 1.8 times as many incidents as on similar days (95 % range 1.5 to 2.2 times), after allowing for month, weekday and holidays. On a typical winter weekday that's roughly 160 extra incidents. The pattern held in both winters and under nine different checks, but it rests on only eight storm days, and individual storms varied a lot. The subway showed a smaller increase; for streetcars the evidence wasn't consistent.

**2. Night-time bus incidents last longer.**
Bus incidents between 01:00 and 06:00 had about 2.6 times the odds of lasting 30 minutes or more, even after allowing for cause and route type. Rush-hour incidents were not longer than others. The data doesn't explain why nights are worse.

**3. The routes with the most incidents are not the routes with the longest ones.**
Busy trunk routes such as 52 Lawrence West and 32 Eglinton West log incidents almost every day, but most are short. Routes such as 109 Ranee and 59 Maple Leaf have few incidents, but a large share of them last more than 30 minutes. Which routes log the most incidents was very stable from 2025 to 2026. Which routes had the extreme delays (an hour or more) was not, which suggests those come from one-off events rather than particular routes.

**4. Diversions dominate the delay totals.**
Diversions are 7.3 % of bus records but 41.5 % of logged bus delay-minutes, because a diversion's "delay" is how long the route ran on a diversion, often for planned work. Counting them or not changes the headline numbers a lot, so I report both.

**5. How incidents are recorded affects the numbers.**
72.8 % of bus incidents of 30 minutes or more are logged as exactly 30 minutes. If routes were ranked on "30 minutes or more", they'd mostly be ranked on data-entry habits, so for route comparisons I used "longer than 30 minutes" instead. The largest bus cause code is a catch-all "equipment: other", which limits what can be said about bus causes.

## How well daily incidents can be forecast
I tested whether tomorrow's incident count can be forecast better than simple rules such as "same as this weekday over the last four weeks". The model was chosen using 2025 only and tested once on 2026.
- **Network:** average error of 27.9 incidents a day, against 34.6 for the best simple rule. That's about 19 % better.
- **Buses:** 24.1 against 28.4, about 15 % better.
- **Streetcar and subway:** the model was not clearly better than a good simple rule, so for the streetcar the simple rule was kept.

The model's ranges were reliable on ordinary days. Weather made little difference on average but roughly halved the error on heavy-snow days. The worst storm still exceeded the forecast range, so storm forecasts should be treated as a minimum.

## What the scenarios can and can't tell you
The dashboard's Scenario Explorer labels every number as observed, a model estimate, or simple arithmetic on an assumption the user enters.
- **Heavy snow:** gives a model estimate with its uncertainty (about +162 bus incidents on a winter weekday; a single storm day could plausibly see roughly 210 to 510).
- **Heat:** bus air-conditioning incidents rise sharply on hot days (about 3 a day at 28 to 30 °C, about 44 a day at 34 °C or more). The first heat wave of each summer was the worst. A model couldn't predict the size of this reliably from one year to the next, so the scenario shows real past days only.
- **Routes:** shows each route's typical range over a chosen period, based on its own history. When I checked ranges built from 2025 against 2026, they were too narrow (an 80 % range caught 64 % of bus months), because route volumes shift even though rankings don't. They are historical ranges, not predictions.
- **Diversions:** shows how much of the delay total comes from diversions.

The scenarios don't estimate the effect of any intervention, because the data contains none.

## Why this is useful
- **Winter planning:** heavy-snow days bring a large, consistent rise in bus incidents, and the forecast model handles them much better than simple rules. Planning around the upper end of the range is sensible, since storms vary.
- **Night service:** night-time incidents last longer. That's worth looking at in incident response, even though this data can't say why.
- **Route reviews:** frequent-but-short and rare-but-long are different problems, and they shouldn't be merged into one score.
- **Reporting:** separating diversions and checking for default values like "30 minutes" makes performance figures more meaningful.
- **Data collection:** splitting the "equipment: other" code, recording whether a diversion was planned, and keeping maintenance records for air conditioning would make future analysis much stronger.

## Limitations
- No ridership or trip counts, so no rates per trip or per passenger.
- The log only contains what the TTC recorded.
- One weather station stands in for the whole city, measured daily.
- All weather and time-of-day results are associations, not proof of cause.
- Only 8 heavy-snow days and 20 days at 32 °C or above.
- Delays are rounded; some causes are catch-all or unknown; bus and streetcar location text is inconsistent.
- The forecasts were trained on one year and lag behind sudden changes.

More detail: the [README](../README.md), the findings reports in [`reports/findings/`](findings/), and the dashboard.
