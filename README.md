# Weather-Aware Truck Routing

Pick the safest route for a truck from the weather, the load weight and the travel time.

Enter an origin, a destination, a departure time and a load weight. The app asks Mapbox for up to three routes, drops a checkpoint every 10, 25 or 50 miles, looks up the forecast for each checkpoint **at the time the truck will actually be there**, classifies the risk, and recommends one route with a one-line reason. A corridor heatmap shows how the weather evolves over the 48 hours after departure, and a slider scrubs through it with no network traffic.

- **Live app:** https://spotter-weather-routing-lemon.vercel.app (API: https://spotter-api-al5n.onrender.com)
- **Design spec:** [docs/superpowers/specs/2026-12-13-weather-aware-truck-routing-design.md](docs/superpowers/specs/2026-12-13-weather-aware-truck-routing-design.md)
- **Implementation plan:** [docs/superpowers/plans/2026-12-13-weather-aware-truck-routing.md](docs/superpowers/plans/2026-12-13-weather-aware-truck-routing.md)

## Architecture

The client fires two independent requests in parallel, so routes appear in a few seconds while the heavier heatmap fills in behind them.

```mermaid
flowchart LR
  UI["React + Mapbox GL (Vercel)"]
  UI -->|"POST /api/plan"| API
  UI -->|"POST /api/heatmap"| API
  UI -->|"GET /api/health (warm-up)"| API
  subgraph API["Django + DRF (Render)"]
    PLAN["services/plan<br/>routes → checkpoints → weather at ETA → risk → ranking"]
    HEAT["services/heatmap<br/>corridor grid × 49 hourly frames"]
  end
  PLAN --> MB["Mapbox Directions"]
  PLAN --> NWS["US National Weather Service"]
  HEAT --> NWS
```

Pure domain logic (`risk`, `checkpoints`, `ranking`) is separated from the HTTP providers (`mapbox`, `nws`), so the rules are unit-tested without any network.

```
backend/trucking/
  domain/     risk.py, ranking.py          # classification, load rules, ranking, reasons
  geo/        geometry.py, checkpoints.py  # polyline maths, checkpoint placement, coverage
  providers/  mapbox.py, route_options.py, nws.py, weather.py
  services/   plan.py, heatmap.py
  api/        serializers.py, views.py, urls.py
frontend/src/
  api/ lib/ map/ components/               # client, risk colours, map layers, UI
```

The heatmap slider only calls `map.setPaintProperty(...)` on the heatmap layer. It does not re-render the map and does not refetch.

## Interpretations & assumptions

The brief leaves several things open. Every call below is deliberate, implemented as written, and covered by tests where it is logic.

### Risk bands

| Level | Wind (mph) | Rain (in/hr) | Snow (in/hr) |
|---|---|---|---|
| Low | < 25 | < 0.10 | < 0.5 |
| Moderate | 25 ≤ w < 35 | 0.10 ≤ r < 0.25 | 0.5 ≤ s < 1.0 |
| High | 35 ≤ w < 45 | 0.25 ≤ r < 0.50 | 1.0 ≤ s < 2.0 |
| Severe | 45 ≤ w < 55 | 0.50 ≤ r ≤ 1.00 | 2.0 ≤ s ≤ 3.0 |
| No Travel | w ≥ 55 | r > 1.00 | s > 3.0 |

- **Band edges.** Lower bounds are inclusive: exactly 25 mph is Moderate, exactly 35 is High. The top band follows the brief's wording literally: wind uses `≥ 55`, while rain and snow use `> 1.00` and `> 3.0`, so exactly 1.00 in/hr of rain is still Severe.
- **Load rules raise the wind level only.** 45 ≤ wind < 55 with a load over 30,000 lb becomes No Travel. 35 ≤ wind < 45 with a load over 40,000 lb becomes Severe. Wind of 55 mph or more is No Travel at any load. Rain and snow are not load-adjusted.
- **Checkpoint level** is the maximum of the load-adjusted wind, rain and snow levels. Each checkpoint records which rule(s) produced it, shown in its popup (for example "Wind 47 mph + 38,000 lb → No Travel").
- **Missing weather** gives the level `Unknown`. Unknown checkpoints are left out of averages and surfaced as a warning rather than guessed.

### Weather inputs

- **Sustained wind, not gusts.** Classification uses the NWS sustained `windSpeed` (converted km/h → mph). The NWS `windGust` is displayed for information only, because the brief's wind table is expressed as wind speed, not gust speed.
- **Hour selection.** For an ETA `t`, wind uses the hour nearest `t`. Rain and snow use the row at `ceil(t)`, which is the hour the truck is driving through.
- **Wind and gust intervals.** NWS reports wind as one value per interval (1 to 21 hours long). Every hour in an interval gets that value, so a sudden change inside an interval is not visible. This is the main accuracy trade-off of using the NWS.
- **Rain and snow intervals.** NWS reports rain and snow as totals per interval (usually 4 to 6 hours, in mm). Each total is spread evenly across the hours it covers and converted to inches per hour, so a short, heavy burst can look milder than it was.
- **Forecast coverage.** Wind and gusts cover the full 7-day departure window. Rain and snow are only published for about 3 days ahead (at the time of writing, to 16 Dec 12:00 UTC for Chicago). Later hours have no rain or snow data, so their checkpoints are `unknown` and the response carries a warning. Departures up to about 3 days ahead are fully scored.
- **Units.** NWS reports km/h and mm. Both are converted to mph and inches, so the risk thresholds are unchanged.

### Routes, ETAs and coverage

- **Checkpoints** sit at mile 0, every interval after that, and the destination. Position and time are interpolated linearly along the route's cumulative distance and time. A trip shorter than one interval gets just the start and the destination.
- **Midpoint coverage.** Each checkpoint is responsible for the miles halfway to its neighbours: `(m[k+1] − m[k−1]) / 2`. The first and last cover half the gap to their single neighbour. The coverage of all checkpoints sums to the route length exactly, even when the final gap is shorter than the interval. Per-level mile totals are built from this.
- **65 mph speed cap.** Mapbox's `driving` profile returns car times. Each segment's duration is `max(Mapbox duration, distance / 65 mph)`. The cap is configurable with `TRUCK_MAX_MPH`.
- **35,000 lb tare.** Mapbox `max_weight` is the load plus an assumed 35,000 lb tractor-trailer tare, converted to tonnes and capped at 100 t.
- **No traffic prediction.** `depart_at` is not sent. Predicted traffic days out adds little, and the speed cap dominates the estimate.
- **Three routes.** Mapbox alternatives are used first. If there are fewer than three, detour candidates are generated by routing through a via point offset perpendicular to the primary route (at 50%, then 25% and 75% of its length, both sides, offset 15% of the length clamped to 15–80 mi). Candidates more than 1.5× the primary distance, or with 85% or more of their sampled points within 2 km of an accepted route, are dropped. If fewer than three survive, the app returns what it has with a warning. Each route is tagged `mapbox` or `detour`.
- **No Hours-of-Service.** ETAs assume continuous driving with no breaks, rest or fuel stops. Real long-haul trips take longer, which shifts the weather that is sampled. This is a deliberate simplification.

### Ranking and recommendation

- **Ranking key**, ascending: `(no_travel_mi, severe_mi, high_mi, avg_risk, duration_s)`.
- **No Travel ranks first.** The brief's tie-break list starts at Severe. A route with No Travel miles is worse than any Severe-only route, so No Travel is compared before it. This is our interpretation, and routes with any No Travel miles also get a ⚠ badge.
- **Rounding for comparison.** Miles are compared at 0.1 mi and `avg_risk` at 0.01, so floating-point noise cannot flip a ranking.
- **`avg_risk`** is the mile-weighted mean of the level numbers (Low 0 … No Travel 4) over known checkpoints.
- **Reason text** is the first key element that differs between the top two routes, rendered as a sentence such as "0 Severe mi vs 50 on Route B".

### Corridor heatmap

- **Band.** The corridor is a band around the origin→destination straight line, with half-width `max(50 mi, 20% of the straight-line distance)`, extended 30 mi past each end. It is independent of the routes, which is why it can load in parallel.
- **Grid.** Spacing is chosen so the band holds at most 120 points (minimum 0.25°), with points snapped to the grid. This keeps the number of NWS requests down; a Chicago → Denver corridor is about 110 points.
- **Frames.** 49 hourly frames: hour 0 is the departure floored to the hour, through hour 48. The default layer is combined risk with the load rules applied. A dropdown switches to raw Wind, Rain or Snow.
- **Slider semantics.** Hour 0 is the departure time. The truck marker shows where the selected route's truck is at `departure + hour`, and is hidden after arrival.

### Scope and limits

- **US only.** Address autocomplete is restricted to the US. Trips that cannot be routed (for example Honolulu → Denver, or an identical origin and destination) return HTTP 422 with a readable message.
- **Departure window.** Departure must be between 15 minutes ago and 7 days ahead. That keeps `departure + 48 h` and all ETAs inside the NWS forecast horizon for wind (rain and snow are shorter, see Weather inputs).
- **Units.** mph, inches and pounds throughout. Load must be 1–80,000 lb. Spacing must be 10, 25 or 50 mi.
- **Time zones.** The API normalises any departure offset to UTC and returns ISO-8601 `Z` timestamps. The UI shows browser-local times with the zone labelled.
- **NWS requests and caching.** Each location is looked up once to find its NWS grid cell (cached for 7 days), then each grid cell's forecast is fetched once and cached for 1 hour. Nearby points share a grid cell (about 2.5 km), so they share one forecast request. The NWS asks clients to identify themselves, so requests send a `User-Agent` (`NWS_USER_AGENT`). It has no API key and no published daily quota, but it rate-limits heavy use, so a cold trip makes many requests. Requests are batched (up to 100 coordinates), made in parallel, and cached for 1 hour. The key is the coordinate snapped to 0.1° plus the forecast window, so neighbouring checkpoints share one lookup. On Render the cache is a database table (`CACHE_BACKEND=db`), so both gunicorn workers share it. If a grid lookup fails, the affected checkpoints are `unknown` and the response carries a warning. The request still succeeds, and failures are logged with their HTTP status but never the URL or body.
- **The cache is shared but not durable.** It is a database table on the free instance's disk, so a redeploy or restart empties it. Local development uses Django's local-memory cache. A paid Redis-style cache would be the next step if the quota became a problem again.

## Local setup

You need Python 3.12, a current Node LTS and a Mapbox account. Use a separate token for the backend (`MAPBOX_TOKEN`) and a **public (`pk.`)** token, URL-restricted, for the frontend (`VITE_MAPBOX_TOKEN`).

**Backend** (PowerShell):

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env      # then fill in MAPBOX_TOKEN and a DJANGO_SECRET_KEY
python manage.py runserver  # http://localhost:8000
```

**Frontend:**

```powershell
cd frontend
npm install
copy .env.example .env.local   # then set VITE_MAPBOX_TOKEN
npm run dev                    # http://localhost:5173
```

Secrets live only in `backend/.env` and `frontend/.env.local`, both git-ignored.

## Tests

```powershell
cd backend;  .\.venv\Scripts\Activate.ps1; python -m pytest -v
cd frontend; npx vitest run; npm run build
```

Backend tests cover the risk boundaries and load rules, checkpoint placement and coverage, ranking and its reasons, the weather client, route options, both endpoints and the production settings. They never touch the network: Mapbox and NWS are mocked with `responses`.

## Deployment

The API runs on [Render](https://render.com) from [render.yaml](render.yaml). The web app runs on [Vercel](https://vercel.com) with its root directory set to `frontend`, using [frontend/vercel.json](frontend/vercel.json) for the single-page-app rewrite.

### Environment variables to set

**Render** (service `spotter-api`):

| Variable | Value | Notes |
|---|---|---|
| `MAPBOX_TOKEN` | your backend Mapbox token (separate from the frontend one) | Required. Set in the dashboard (`sync: false`). |
| `ALLOWED_HOSTS` | the API hostname, e.g. `spotter-api.onrender.com` | Required. Comma separated. `RENDER_EXTERNAL_HOSTNAME` is added automatically. |
| `CORS_ALLOWED_ORIGINS` | the Vercel origin, e.g. `https://your-app.vercel.app` | Required. Comma separated, `https://`, no trailing slash. Add a custom domain here too if you use one. |
| `DJANGO_SECRET_KEY` | generated | Created by `render.yaml` (`generateValue`). Don't set it by hand. |
| `DEBUG` | `0` | Set by `render.yaml`. |
| `NWS_USER_AGENT` | `SpotterRouting/1.0` | Set by `render.yaml`. NWS asks API clients to identify themselves. |
| `NWS_BASE_URL` | `https://api.weather.gov` | Optional. Defaults to the public NWS API. |
| `PYTHON_VERSION` | `3.12.6` | Set by `render.yaml`. |
| `TRUCK_MAX_MPH` | `65` | Optional override of the speed cap. |

**Vercel** (project root directory `frontend`):

| Variable | Value | Notes |
|---|---|---|
| `VITE_API_URL` | the Render URL, e.g. `https://spotter-api.onrender.com` | Required. No trailing slash. Baked in at build time, so redeploy after changing it. |
| `VITE_MAPBOX_TOKEN` | your public `pk.` Mapbox token | Required. Restrict it to the Vercel domain and `localhost` in the Mapbox dashboard. |

`CORS_ALLOWED_ORIGINS` (Render) and `VITE_API_URL` (Vercel) reference each other, so deploy the API first, then the web app, then paste the Vercel URL back into Render.

### Cold starts

Render's free instances sleep when idle. The web app sends a `GET /api/health` warm-up ping on page load and shows a "waking the server" notice while a plan request is slow. For a demo or grading week, a paid always-on instance (about $7/mo) removes the wait.

## Limitations and future work

- No Hours-of-Service breaks, so long-trip ETAs are optimistic.
- Forecasts only. There is no live traffic, closure or incident data.
- Detour routes are geometric guesses, so they may be unusual roads; they are labelled `detour`.
- The weather cache lives on the free instance's disk, so it resets on each deploy.
- US trips only, imperial units only.
- Weather is sampled at checkpoints, so a narrow storm cell between two checkpoints can be missed. The 10-mile option narrows that gap.
