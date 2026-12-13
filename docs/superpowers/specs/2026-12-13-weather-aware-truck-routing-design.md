# PART 1 — DESIGN

## Context / intent
Spotter's Full Stack Developer take-home (`fs-assessment-spotter.pdf`). Build a React + Django app that helps a truck driver pick the safest route from weather, load weight and travel time. Deliverables: GitHub repo, hosted app, 5–10 min Loom. Grading: 40% routes/weather/risk/recommendation logic, 40% UI/map/heatmap smoothness & performance, 15% code quality, 5% docs/walkthrough. Spec says: *correctness and clarity over extra features.* Time budget: 2–3 days. Project folder currently holds only the PDF (greenfield).

## Goals
- 3 route options per trip (Mapbox), checkpoints every 10/25/50 mi (user choice), weather at each checkpoint's ETA, risk per spec tables + load rules, recommended route by spec's tie-break order.
- Map with all routes, risk-colored checkpoints, ETAs, summaries; corridor heatmap with a 0–48 h slider that is instant (no refetch).
- Every ambiguity in the spec resolved explicitly and documented (README + Loom).
- Risk + ranking logic covered by table-driven unit tests.

## Non-goals
Hours-of-Service breaks (ETAs = continuous driving; documented as simplification), auth/saved trips, live traffic re-routing, own routing engine, non-US trips, mobile app.

## Anti-goals (would fail even if "working")
- Slider that refetches or stutters.
- Silent deviations from the spec's thresholds/rules.
- Recommendation the user can't understand (no "why").

## Decisions made with the user
- Routing: **Mapbox Directions** (`driving` profile, `alternatives=true`, `max_weight`); also Mapbox for base map + geocoding.
- Heatmap: **combined risk (load rules applied) by default + dropdown for raw Wind / Rain / Snow**.
- Slider: **hour 0 = departure time**, 0–48 h, with a **truck marker** showing where the selected route's truck is at that hour, plus a play button.
- ETAs: **continuous driving, no HOS**.
- Architecture: **Approach A — two parallel calls** (`/api/plan`, `/api/heatmap`).

## Approaches considered
| | Approach | Trade-off | Verdict |
|---|---|---|---|
| A | Two parallel endpoints: `/api/plan` (routes+checkpoints+risk+ranking) and `/api/heatmap` (48 h corridor grid) | Routes appear in ~2–3 s, heatmap fills in; slightly more code | **Chosen** — best perceived speed, a graded item |
| B | One endpoint returns everything | Simplest; blank screen until slowest part finishes | Rejected — hurts smoothness score |
| C | Celery/Redis job + polling | Extra infra to host, no visible gain | Rejected — overkill for 2–3 days |

## Stack (builder's calls, stated)
- **Backend:** Python 3.12, Django 5 + Django REST Framework (input validation/serializers), `requests`, `django-cors-headers`, gunicorn. Django local-memory cache. pytest + pytest-django + `responses` (HTTP mocking).
- **Frontend:** Vite + React 18 + TypeScript, `react-map-gl` (v7) + `mapbox-gl`, TanStack Query, Tailwind CSS, `@mapbox/search-js-react` (address autocomplete, US only). Vitest for utils.
- **Weather:** Open-Meteo forecast API (free, no key; base URL + optional API key configurable via env for the paid tier).
- **Hosting:** Frontend on Vercel, backend on Render (free tier sleeps → frontend fires a `/api/health` warm-up ping on page load; README notes the $7/mo always-on option for grading week).
- **Repo:** monorepo `/backend`, `/frontend`, `/docs`, root `README.md`.

## User flow & UI
```
┌──────────────┬──────────────────────────────────────┐
│ Origin  [  ] │                                      │
│ Dest    [  ] │      MAP  (routes, checkpoints,      │
│ Depart  [  ] │            heatmap, truck marker)    │
│ Load lb [  ] │                                      │
│ Every [25mi▾]│                                      │
│ [Plan routes]│                                      │
│──────────────│                                      │
│ ★ Route A    │                                      │
│   ▇▇▇▇▅▃     │                                      │
│   Route B    ├──────────────────────────────────────┤
│   Route C    │ Heatmap [Risk▾]  0h ━━━●━━━━ 48h  ▶  │
└──────────────┴──────────────────────────────────────┘
```
- Inputs: origin/destination (Mapbox autocomplete, US), departure (local datetime, `now` … `now+7d`), load weight lb (1–80,000), spacing 10/25/50 mi (default 25).
- On submit both requests fire. Route cards + map appear when `/plan` returns; heatmap appears when `/heatmap` returns (skeleton/spinner on slider bar until then).
- Route cards (ranked): recommended pinned with ★ and a one-line "why" (first criterion that separates it from the runner-up, e.g. "0 Severe mi vs 50 on Route B"); distance, drive time, arrival, stacked bar of miles per risk level, avg risk, ⚠ badge if any No Travel miles. Clicking a card selects that route (bold on map, others faded).
- Checkpoint dots colored by level; click → popup: mile, ETA (browser local time, tz labeled), sustained wind, gust, rain, snow, level, triggering rule(s) e.g. "Wind 47 mph + 38,000 lb → No Travel".
- Heatmap dropdown Risk/Wind/Rain/Snow; slider 0–48 h (labels show clock time); play steps 1 h / 400 ms; truck marker on selected route at `departure + hour` (hidden after arrival, shows "Arrived").
- Legend for risk colors: Low green, Moderate yellow, High orange, Severe red, No Travel purple, Unknown grey.

## Domain rules (authoritative — the 40%)

### Weather inputs (Open-Meteo, `wind_speed_unit=mph`, `precipitation_unit=inch`, `timezone=UTC`)
- Wind = `wind_speed_10m` (sustained, mph) — used for classification. `wind_gusts_10m` shown only (informational).
- Rain = `rain` (in, sum over the preceding hour ⇒ in/hr).
- Snow = `snowfall` (in of snow depth over preceding hour ⇒ in/hr; inches when `precipitation_unit=inch`).
- Hour selection for an ETA `t`: wind uses the hourly value nearest `t`; rain/snow use the row at `ceil(t)` (the hour being driven through, since those are preceding-hour sums).

### Classification (levels 0..4 = Low, Moderate, High, Severe, No Travel)
Boundaries are **lower-inclusive**; the top band follows the table literally (`>` for rain/snow, `≥` for wind):
| | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind mph | w<25 | 25≤w<35 | 35≤w<45 | 45≤w<55 | w≥55 |
| Rain in/hr | r<0.10 | 0.10≤r<0.25 | 0.25≤r<0.50 | 0.50≤r≤1.00 | r>1.00 |
| Snow in/hr | s<0.5 | 0.5≤s<1.0 | 1.0≤s<2.0 | 2.0≤s≤3.0 | s>3.0 |

Load rules raise the **wind** level only:
- w≥55 → No Travel (any load) — already in table.
- 45≤w<55 and load>30,000 lb → No Travel.
- 35≤w<45 and load>40,000 lb → Severe.

Checkpoint level = **max(adjusted wind, rain, snow)**. Each checkpoint records the reason(s) that produced its level. Missing weather → level `Unknown`, excluded from averages, surfaced as a warning.

### Checkpoints & ETAs
- Mapbox returns full geometry + per-segment `distance`/`duration` annotations → cumulative distance/time arrays.
- **Truck speed cap:** each segment's duration = max(Mapbox duration, distance / 65 mph) (configurable `TRUCK_MAX_MPH`), because Mapbox times are car times. Documented.
- Checkpoints at mile 0, i, 2i, …, plus the destination. Position + time interpolated linearly on the cumulative arrays. ETA = departure + time offset.
- **Mile coverage (midpoint rule):** checkpoint k covers from the midpoint with its previous neighbour to the midpoint with its next one, i.e. `(m[k+1] − m[k−1]) / 2`; the first and last cover half the gap to their single neighbour. Sum of coverage = route length exactly, even when the last gap is shorter than the interval.

### Route summary & recommendation
- `miles_by_level` = sum of coverage per level. `avg_risk` = mile-weighted mean of level numbers over known checkpoints.
- Ranking key (ascending): `(no_travel_mi, severe_mi, high_mi, avg_risk, duration_s)`. No Travel isn't in the spec's list; ranking it first is our documented interpretation. Miles compared at 0.1 mi, avg_risk at 0.01.
- Recommendation reason = first key element that differs between #1 and #2, rendered as a sentence.

### Getting 3 routes
1. Mapbox `driving`, `alternatives=true`, `overview=full`, `geometries=geojson`, `annotations=distance,duration`, `max_weight` = (load lb + 35,000 lb assumed tractor-trailer tare) in tonnes, capped at 100. No `depart_at` (traffic prediction adds nothing days out; the speed cap dominates).
2. If <3 routes: generate detour candidates — via points offset perpendicular to the primary route at 50% (then 25%, 75%) of its length, offset distance = clamp(15% of length, 15 mi, 80 mi), both sides; request `origin;via;destination` with `waypoints=0;2` (via is pass-through). Max 4 extra calls.
3. Drop candidates > 1.5× primary distance, and near-duplicates (≥85% of sampled points within 2 km of an accepted route).
4. If still <3, return what we have + a warning. Each route carries `source: "mapbox" | "detour"`.

### Corridor heatmap (independent of routes, so it runs in parallel)
- Band around the origin→destination line: half-width = max(50 mi, 20% of straight-line distance), extended 30 mi past each end.
- Grid spacing chosen so the band has ≤ ~300 points (min 0.25°); points snapped to grid.
- Fetch hourly weather for `floor(departure)` … +48 h for all points; compute per hour: risk level (with load rules), wind, rain, snow.
- Response is compact: `{hours:[iso…49], points:[[lon,lat]…], risk:[[49]…], wind:[[49]…], rain:[[49]…], snow:[[49]…]}`; the client converts once to GeoJSON with flattened props `risk_0…risk_48`, `wind_0…` (Mapbox GL stringifies array props in GeoJSON sources, so `["at"]` on arrays won't work).
- Slider only calls `map.setPaintProperty(heatLayer, 'heatmap-weight', ['/', ['get', `${layer}_${h}`], maxForLayer])` via a map ref — no React re-render of the map, no refetch. Heatmap radius interpolated by zoom so the grid reads as continuous.

### Weather client & quotas
- Open-Meteo multi-location requests (batches of ≤100 coords), parallelized with a small thread pool.
- Cache key: (lat,lon snapped to 0.1°, forecast hour window) in Django cache, TTL 1 h. Checkpoints are snapped to 0.1° before lookup (dedupes neighbours).
- Free tier ≈10k location-calls/day ⇒ caching matters; on 429/failure: serve cache if present else mark Unknown + warning banner. `OPEN_METEO_BASE_URL` / `OPEN_METEO_API_KEY` env allow switching to paid tier.

## API contract
`POST /api/plan`
```json
{"origin":{"lat":41.88,"lon":-87.63,"label":"Chicago, IL"},
 "destination":{"lat":39.74,"lon":-104.99,"label":"Denver, CO"},
 "departure":"2026-12-14T08:00:00-06:00","load_lb":38000,"interval_mi":25}
```
→ `{"routes":[{"id","name","rank","recommended","source","distance_mi","duration_s","arrival",
"geometry":{GeoJSON LineString, simplified ~100 m},"timeline":[t_offset_s per simplified vertex],
"summary":{"miles_by_level":{"low","moderate","high","severe","no_travel","unknown"},"avg_risk","has_no_travel"},
"checkpoints":[{"mile","lon","lat","eta","wind_mph","gust_mph","rain_in","snow_in","level","reasons":[]}]}],
"recommendation":{"route_id","reason"},"warnings":[]}`

`POST /api/heatmap` — `{origin, destination, departure, load_lb}` → compact grid above.
`GET /api/health` → `{"ok":true}`.
Errors: 400 validation (departure in past / >7 d, load out of range, interval not in {10,25,50}); 422 no route found; 502 upstream failure with message.

## Constraints
- Mapbox token: public `pk.` token in frontend (URL-restricted to Vercel + localhost); separate token in backend env.
- US-only autocomplete; units mph / in / lb.
- Departure ≤ now+7 d so departure+48 h and all ETAs stay within Open-Meteo's 16-day horizon.

## Left to the builder
Exact Tailwind styling, component breakdown, color hex values, play speed tuning, polyline simplification tolerance, thread-pool size.


---

## Amendment 1: weather source changed to the US NWS (approved 2026-12-13)

Open-Meteo's free tier was exhausted on the hosted app (HTTP 429 on every batch). The user approved switching the weather source to the US National Weather Service (api.weather.gov) and these rules:

- **Source:** NWS gridpoint forecasts. Each location is resolved once via `/points/{lat},{lon}` to a grid cell, cached 7 days. Each grid cell's forecast is fetched and cached 1 hour. Open-Meteo is removed.
- **Units:** wind and gust km/h → mph (×0.621371). Rain and snow mm → inches (÷25.4). Classification thresholds are unchanged.
- **Wind and gust:** NWS publishes one value per interval (1–21 h). Every hour in the interval takes that value.
- **Rain and snow:** NWS publishes totals per interval (usually 4–6 h). Each total is spread evenly over its hours and expressed as in/hr. Hour labels follow the existing rule: rain and snow at the end of the hour they describe, so `ceil(t)` still selects the hour being driven through.
- **Coverage:** wind and gust cover the 7-day departure window. Rain and snow only cover about 3 days ahead. Later hours are `unknown`, with the existing warning. Departure window unchanged.
- **Gaps:** unknown weather stays `unknown` and is excluded from averages, as in the original spec.
- **Identification:** NWS requires a `User-Agent`; the app sends the generic name `SpotterRouting/1.0`.
- **Not changed:** risk thresholds, load rules, ranking, response fields, interval and load limits.
