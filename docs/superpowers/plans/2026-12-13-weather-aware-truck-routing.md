# Weather-Aware Truck Routing — Design + Implementation Plan

> Part 1 is the design (brainstormed + approved). Part 2 is the implementation plan.
> On execution, Task 0 copies Part 1 to `docs/superpowers/specs/2026-12-13-weather-aware-truck-routing-design.md`.

---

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

# PART 2 — IMPLEMENTATION PLAN

# Weather-Aware Truck Routing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A hosted React + Django app that returns 3 truck routes scored for weather risk at each checkpoint's ETA, recommends one, and shows a 0–48 h corridor risk heatmap.

**Architecture:** Django exposes `/api/plan` (routes → checkpoints → weather at ETA → risk → ranking) and `/api/heatmap` (corridor grid × 49 hourly frames); the React client fires both in parallel. Pure domain logic (risk, checkpoints, ranking) is isolated from HTTP providers (Mapbox, Open-Meteo) so it is unit-tested without network. The heatmap slider only swaps a Mapbox GL paint expression.

**Tech Stack:** Python 3.12, Django 5, DRF, requests, django-cors-headers, gunicorn, pytest/pytest-django/responses · Vite, React 18, TypeScript, react-map-gl 7, mapbox-gl 3, @mapbox/search-js-react, TanStack Query 5, Tailwind 3, Vitest · Render (API), Vercel (web).

**Execution (chosen by user):** Native — implement inline with superpowers:executing-plans, one fresh whole-branch review at the end.

**Spec:** Part 1 above → `docs/superpowers/specs/2026-12-13-weather-aware-truck-routing-design.md`.

## Global Constraints
- Risk thresholds exactly as Part 1 "Classification" table; lower-inclusive; rain/snow top band `>`; wind top band `≥`.
- Load rules: 45≤w<55 & load>30,000 → No Travel; 35≤w<45 & load>40,000 → Severe.
- Ranking key `(no_travel_mi, severe_mi, high_mi, avg_risk, duration_s)`, miles rounded to 0.1, avg_risk to 0.01.
- Level JSON names: `low, moderate, high, severe, no_travel, unknown`. Level ints 0–4; unknown = `null` internally.
- Intervals allowed: 10, 25, 50 mi. Load 1–80,000 lb. Departure ∈ [now−15 min, now+7 d].
- Truck speed cap `TRUCK_MAX_MPH=65`; assumed tare `TRUCK_TARE_LB=35000`; Mapbox `max_weight` ≤ 100 t.
- Heatmap: 49 frames (h=0..48 from departure floored to the hour, UTC), ≤ 300 points.
- All datetimes in API responses are ISO-8601 UTC with `Z`.
- Secrets only via env: `MAPBOX_TOKEN`, `OPEN_METEO_BASE_URL`, `OPEN_METEO_API_KEY`, `DJANGO_SECRET_KEY`, `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`; frontend `VITE_API_URL`, `VITE_MAPBOX_TOKEN`.
- Windows dev shell: run Python via `python -m …` inside `backend/.venv`.

## Review Focus
1. **Trip shorter than one interval** (8 mi trip, 25 mi spacing) → checkpoints at mile 0 and the destination, coverage 4 + 4 mi. Test in Task 4.
2. **Unroutable / identical endpoints** (Honolulu → Denver, or origin == destination) → HTTP 422 with readable message, not 500. Test in Task 8.
3. **Open-Meteo 429/5xx mid-plan** → 200 response, affected checkpoints `unknown`, `warnings` non-empty, ranking ignores unknowns in avg_risk. Test in Task 8.
4. **Mapbox gives 1 route and all detours are duplicates/too long** → response with 1–2 routes + warning; UI renders without crashing. Tests in Task 7 (backend) and Task 11 (render with 1 route).
5. **Departure with a non-UTC offset / across DST** → backend normalises to UTC; ETAs returned with `Z`; UI shows browser-local with tz label. Test in Task 8.

---

## File Structure
```
backend/
  manage.py  requirements.txt  pytest.ini  .env.example
  config/{settings.py,urls.py,wsgi.py}
  trucking/
    domain/risk.py         # Level, classify_*, apply_load_rules, assess
    domain/ranking.py      # RouteSummary, summarize, rank, recommendation_reason
    geo/geometry.py        # haversine, Polyline, point_at_mile, offsets, similarity, simplify
    geo/checkpoints.py     # place_checkpoints
    providers/open_meteo.py   # fetch_hourly (batched+cached), sample_at
    providers/mapbox.py       # fetch_directions, RawRoute, errors
    providers/route_options.py# get_route_options (alternatives + detours + dedupe)
    services/plan.py       # plan_trip
    services/heatmap.py    # corridor_points, build_heatmap
    api/{serializers.py,views.py,urls.py}
  tests/ test_health.py test_risk.py test_geometry.py test_checkpoints.py test_ranking.py
         test_open_meteo.py test_route_options.py test_plan_api.py test_heatmap.py
frontend/
  src/api/{types.ts,client.ts}
  src/lib/risk.ts                     # colors, labels, formatters
  src/map/{heatmap.ts,truck.ts}       # pure helpers (+ .test.ts)
  src/components/{TripForm,RouteCards,MapView,CheckpointPopup,HeatmapControls,Legend}.tsx
  src/{App.tsx,main.tsx,index.css}
render.yaml  README.md  docs/superpowers/{specs,plans}/
```

---

### Task 1: Repo + backend skeleton + health endpoint

**Files:** Create `.gitignore`, `docs/superpowers/specs/2026-12-13-weather-aware-truck-routing-design.md` (Part 1), `docs/superpowers/plans/2026-12-13-weather-aware-truck-routing.md` (Part 2), `backend/requirements.txt`, `backend/pytest.ini`, `backend/.env.example`, `backend/config/*`, `backend/trucking/api/{urls,views}.py`. Test: `backend/tests/test_health.py`.

**Interfaces:** Produces `GET /api/health` → `{"ok": true}`; settings read env vars from Global Constraints; `CACHES` = locmem; DRF + corsheaders installed.

- [x] Step 1: `git init`, add `.gitignore` (Python, node, `.env`, `.venv`, `dist`), copy Part 1/Part 2 into `docs/`.
- [x] Step 2: `python -m venv backend/.venv`; requirements: `Django>=5.0,<6`, `djangorestframework`, `django-cors-headers`, `requests`, `gunicorn`, `python-dotenv`, `pytest`, `pytest-django`, `responses`; `django-admin startproject config backend`; `python manage.py startapp trucking`.
- [x] Step 3: Write failing test:
```python
def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json() == {"ok": True}
```
- [x] Step 4: `cd backend; python -m pytest tests/test_health.py -v` → FAIL (404).
- [x] Step 5: Implement `health` view + `api/urls.py`, include under `api/` (no trailing slash: `APPEND_SLASH=False`).
- [x] Step 6: Re-run → PASS.
- [x] Step 7: Commit `chore: scaffold django backend with health endpoint`.

### Task 2: Risk classification

**Files:** Create `backend/trucking/domain/risk.py`; Test `backend/tests/test_risk.py`.

**Interfaces — Produces:**
- `class Level(IntEnum): LOW=0; MODERATE=1; HIGH=2; SEVERE=3; NO_TRAVEL=4` with `.json_name` → `"low"…"no_travel"`; `level_name(l: Level | None) -> str` (`None` → `"unknown"`).
- `classify_wind(mph: float) -> Level`, `classify_rain(in_hr: float) -> Level`, `classify_snow(in_hr: float) -> Level`
- `apply_load_rules(wind_mph: float, load_lb: int) -> Level` (table wind level then load bump)
- `@dataclass(frozen=True) Assessment: level: Level; reasons: list[str]`
- `assess(wind_mph: float, rain_in: float, snow_in: float, load_lb: int) -> Assessment` — level = max of the three; reasons = one string per component whose level equals the max, only when max > LOW.
- Reason copy (exact): wind with load bump `"Wind 47 mph + 38,000 lb → No Travel"`; wind alone `"Wind 56 mph → No Travel"`; `"Rain 0.30 in/hr → High"`; `"Snow 1.20 in/hr → High"` (wind rounded to int, precip 2 dp, load thousands separator).

- [x] Step 1: Write parametrized failing tests:
```python
@pytest.mark.parametrize("w,lvl", [(24.9,L.LOW),(25,L.MODERATE),(34.9,L.MODERATE),(35,L.HIGH),
    (44.9,L.HIGH),(45,L.SEVERE),(54.9,L.SEVERE),(55,L.NO_TRAVEL)])
def test_wind(w,lvl): assert classify_wind(w) == lvl
@pytest.mark.parametrize("r,lvl", [(0.09,L.LOW),(0.10,L.MODERATE),(0.249,L.MODERATE),(0.25,L.HIGH),
    (0.49,L.HIGH),(0.50,L.SEVERE),(1.00,L.SEVERE),(1.01,L.NO_TRAVEL)])
def test_rain(r,lvl): assert classify_rain(r) == lvl
@pytest.mark.parametrize("s,lvl", [(0.49,L.LOW),(0.5,L.MODERATE),(0.99,L.MODERATE),(1.0,L.HIGH),
    (1.99,L.HIGH),(2.0,L.SEVERE),(3.0,L.SEVERE),(3.01,L.NO_TRAVEL)])
def test_snow(s,lvl): assert classify_snow(s) == lvl
@pytest.mark.parametrize("w,load,lvl", [(47,30000,L.SEVERE),(47,30001,L.NO_TRAVEL),(40,40000,L.HIGH),
    (40,40001,L.SEVERE),(55,0,L.NO_TRAVEL),(30,80000,L.MODERATE),(44.9,40001,L.SEVERE)])
def test_load_rules(w,load,lvl): assert apply_load_rules(w,load) == lvl
def test_assess_load_bump_reason():
    a = assess(47, 0.30, 0, 38000)
    assert a.level == L.NO_TRAVEL and a.reasons == ["Wind 47 mph + 38,000 lb → No Travel"]
def test_assess_max_component():
    a = assess(10, 0.30, 0.6, 0)
    assert a.level == L.HIGH and a.reasons == ["Rain 0.30 in/hr → High"]
def test_assess_all_low(): assert assess(5,0,0,0) == Assessment(L.LOW, [])
def test_level_name_unknown(): assert level_name(None) == "unknown"
```
- [x] Step 2: Run `python -m pytest tests/test_risk.py -v` → FAIL (import error).
- [x] Step 3: Implement as threshold lists (`[(25,MOD),(35,HIGH),…]`) scanned in order; rain/snow top band uses strict `>`.
- [x] Step 4: Re-run → PASS.
- [x] Step 5: Commit `feat(risk): classify wind/rain/snow with load rules`.

### Task 3: Geometry utilities

**Files:** Create `backend/trucking/geo/geometry.py`; Test `backend/tests/test_geometry.py`.

**Interfaces — Produces** (`LonLat = tuple[float, float]`, lon first everywhere):
- `haversine_mi(a: LonLat, b: LonLat) -> float`
- `@dataclass Polyline: coords: list[LonLat]; cum_mi: list[float]; cum_s: list[float]`; `length_mi`, `duration_s` properties.
- `build_polyline(coords, seg_distance_m: list[float], seg_duration_s: list[float], max_mph: float) -> Polyline` — per segment `dur = max(seg_duration_s[i], miles_i / max_mph * 3600)`.
- `point_at_mile(pl: Polyline, mile: float) -> tuple[LonLat, float]` — linear interpolation of position and seconds; clamps to [0, length].
- `bearing_deg(a, b) -> float`; `destination_point(a: LonLat, bearing: float, dist_mi: float) -> LonLat`
- `similarity(a: list[LonLat], b: list[LonLat], tol_km: float = 2.0, samples: int = 50) -> float` — fraction of ~50 evenly spaced vertices of `a` within `tol_km` of any vertex of `b` (b densified to ≤1 km spacing).
- `simplify(coords: list[LonLat], times: list[float], tol_m: float = 100) -> tuple[list[LonLat], list[float]]` — Douglas-Peucker on coords, keeps aligned times.

- [x] Step 1: Failing tests: `haversine_mi((-87.63,41.88),(-104.99,39.74))` ≈ 920 ± 5; `build_polyline` with one 65-mi segment (104,607.36 m) and 3000 s car time → `cum_s[-1] == pytest.approx(3600)`; a 30-mi segment at 1800 s stays 1800; `point_at_mile` midpoint of a 2-vertex line returns the midpoint and half the time; `point_at_mile(pl, 999)` returns last vertex; `similarity(line, line) == 1.0`, `similarity(line, line_shifted_50km) == 0.0`; `simplify` of collinear 100 points returns 2 points with first/last times.
- [x] Step 2: Run → FAIL.
- [x] Step 3: Implement.
- [x] Step 4: Run → PASS.
- [x] Step 5: Commit `feat(geo): polyline, interpolation, similarity, simplify`.

### Task 4: Checkpoint placement

**Files:** Create `backend/trucking/geo/checkpoints.py`; Test `backend/tests/test_checkpoints.py`.

**Interfaces:** Consumes `Polyline`, `point_at_mile`. Produces `@dataclass CheckpointPos: mile: float; lonlat: LonLat; offset_s: float; coverage_mi: float` and `place_checkpoints(pl: Polyline, interval_mi: int) -> list[CheckpointPos]` (miles 0, i, 2i, … < L, then L; coverage by midpoint rule from Part 1).

- [x] Step 1: Failing tests (straight synthetic polylines along the equator):
```python
def test_even_100mi_25(): cps = place_checkpoints(line(100), 25)
    # miles [0,25,50,75,100], coverage [12.5,25,25,25,12.5]
def test_uneven_110mi_25():  # miles [...,100,110], coverage [12.5,25,25,25,17.5,5]; sum == 110
def test_short_trip_8mi_25():  # miles [0,8], coverage [4,4]      (Review Focus 1)
def test_offsets_monotonic_and_last_equals_duration():
```
- [x] Step 2: Run → FAIL. Step 3: Implement. Step 4: Run → PASS.
- [x] Step 5: Commit `feat(geo): checkpoint placement with midpoint coverage`.

### Task 5: Route summary, ranking, recommendation reason

**Files:** Create `backend/trucking/domain/ranking.py`; Test `backend/tests/test_ranking.py`.

**Interfaces:** Consumes `Level`. Produces:
- `@dataclass RouteSummary: route_id: str; name: str; miles_by_level: dict[str, float]; avg_risk: float | None; duration_s: float` (keys: all six level names incl. `unknown`).
- `summarize(route_id, name, items: list[tuple[float, Level | None]], duration_s) -> RouteSummary` — items are `(coverage_mi, level)`; avg over known items weighted by miles; `None` if no known items.
- `rank_key(s) -> tuple` = `(round(no_travel,1), round(severe,1), round(high,1), round(avg_risk if not None else 4, 2), duration_s)`.
- `rank(summaries) -> list[RouteSummary]` (stable sort by key).
- `recommendation_reason(ranked: list[RouteSummary]) -> str` — copy: 1 route → `"Only route available."`; else first differing criterion: `"Fewest No Travel miles: 0.0 vs 25.0 on Route B."`, `"Fewest Severe miles: …"`, `"Fewest High miles: …"`, `"Lowest average risk: 0.42 vs 0.80 on Route B."`, `"Shortest travel time: 14h 05m vs 14h 40m on Route B."`; all equal → `"Routes tie on every criterion; Route A listed first."`

- [x] Step 1: Failing tests: route with fewer severe but more high beats one with more severe; equal severe/high → lower avg wins; all equal → shorter duration wins; no_travel outranks severe; 0.04 mi difference treated as tie (rounding); unknown-only route has `avg_risk is None` and ranks after a known 3.9 avg; each reason string above asserted exactly; `summarize` miles sum equals input coverage sum.
- [x] Step 2: Run → FAIL. Step 3: Implement. Step 4: Run → PASS.
- [x] Step 5: Commit `feat(ranking): spec tie-break ordering with explained recommendation`.

### Task 6: Open-Meteo client (batched, cached) + ETA sampling

**Files:** Create `backend/trucking/providers/open_meteo.py`; Test `backend/tests/test_open_meteo.py`.

**Interfaces — Produces:**
- `snap(p: LonLat, step: float = 0.1) -> LonLat`
- `@dataclass HourlySeries: times: list[datetime]; wind: list[float|None]; gust: list[float|None]; rain: list[float|None]; snow: list[float|None]`
- `fetch_hourly(points: list[LonLat], start: datetime, end: datetime) -> dict[LonLat, HourlySeries]` — keys are snapped points; dedupes; per-point cache key `om:{lon}:{lat}:{start:%Y%m%d%H}:{end:%Y%m%d%H}` TTL 3600; misses fetched in batches of 100 via `ThreadPoolExecutor(max_workers=4)`; params `latitude`,`longitude` comma lists, `hourly=wind_speed_10m,wind_gusts_10m,rain,snowfall`, `wind_speed_unit=mph`, `precipitation_unit=inch`, `timezone=UTC`, `start_hour`,`end_hour` (`%Y-%m-%dT%H:00`), `apikey` if set. Failed batches are omitted from the result (logged), never raised.
- `@dataclass WeatherSample: wind_mph: float; gust_mph: float|None; rain_in: float; snow_in: float`
- `sample_at(series: HourlySeries, t: datetime) -> WeatherSample | None` — wind/gust at nearest hour; rain/snow at `ceil(t)` hour; `None` if outside range or values null.

- [x] Step 1: Failing tests with `responses`: request query contains `wind_speed_unit=mph` and `precipitation_unit=inch`; two points → one HTTP call, list response parsed into two series; second identical call → zero HTTP calls (cache; use `@override_settings` locmem + `cache.clear()` fixture); 500 response → `{}`; 150 points → 2 HTTP calls; `sample_at` with hours 10:00/11:00: t=10:20 → wind from 10:00, rain from 11:00; t=10:40 → wind from 11:00; t beyond range → `None`.
- [x] Step 2: Run → FAIL. Step 3: Implement. Step 4: Run → PASS.
- [x] Step 5: Commit `feat(weather): batched cached open-meteo client and ETA sampling`.

### Task 7: Mapbox directions + 3 route options

**Files:** Create `backend/trucking/providers/mapbox.py`, `backend/trucking/providers/route_options.py`; Test `backend/tests/test_route_options.py`.

**Interfaces — Produces:**
- `class NoRouteError(Exception)`, `class UpstreamError(Exception)`
- `@dataclass RawRoute: coords: list[LonLat]; seg_distance_m: list[float]; seg_duration_s: list[float]; distance_m: float; duration_s: float; source: str`
- `max_weight_tonnes(load_lb: int) -> float` = `min(100, round((load_lb + TRUCK_TARE_LB) / 2204.62, 2))`
- `fetch_directions(coords: list[LonLat], *, alternatives: bool, max_weight_t: float) -> list[RawRoute]` — `GET https://api.mapbox.com/directions/v5/mapbox/driving/{lon,lat;…}` with `alternatives`, `geometries=geojson`, `overview=full`, `annotations=distance,duration`, `max_weight`, `access_token`; when 3 coords also `waypoints=0;2`; segments concatenated across legs. Mapbox `code` `NoRoute`/`NoSegment` → `NoRouteError`; HTTP ≥500/timeout → `UpstreamError`.
- `get_route_options(origin: LonLat, dest: LonLat, load_lb: int, want: int = 3) -> tuple[list[RawRoute], list[str]]` — algorithm per Part 1 "Getting 3 routes" (detour fractions 0.5, 0.25, 0.75, offset clamp(0.15·L, 15, 80) mi, both sides, ≤4 detour calls, reject >1.5× primary or similarity ≥0.85 vs any accepted). Warning copy: `"Only {n} distinct route(s) found for this trip."`. Origin within 0.5 mi of destination → `NoRouteError("Origin and destination are the same place.")`.

- [x] Step 1: Failing tests (`responses` with canned Mapbox JSON built by a small fixture helper): `max_weight_tonnes(38000) == 33.11`, `max_weight_tonnes(250000) == 100`; Mapbox returns 3 routes → exactly 1 HTTP call, 3 routes, sources all `"mapbox"`; returns 1 → detour calls made, distinct detour accepted with `source=="detour"`; detour identical to primary → rejected; detour 1.6× longer → rejected; all rejected → 1 route + warning `"Only 1 distinct route(s) found for this trip."` (Review Focus 4); `NoRoute` code → `NoRouteError`; same origin/dest → `NoRouteError`.
- [x] Step 2: Run → FAIL. Step 3: Implement. Step 4: Run → PASS.
- [x] Step 5: Commit `feat(routing): mapbox alternatives with detour fallback and dedupe`.

### Task 8: Plan service + `/api/plan`

**Files:** Create `backend/trucking/services/plan.py`, `backend/trucking/api/serializers.py`; Modify `backend/trucking/api/{views,urls}.py`; Test `backend/tests/test_plan_api.py`.

**Interfaces:** Consumes Tasks 2–7. Produces:
- `PlanRequestSerializer` (fields per Part 1 API contract; validation per Global Constraints; `departure` normalised to UTC).
- `plan_trip(origin: LonLat, dest: LonLat, departure: datetime, load_lb: int, interval_mi: int) -> dict` — response JSON exactly as Part 1 contract. Route names `"Route A/B/C"` in Mapbox order before ranking; `id` = `"a"/"b"/"c"`; `geometry`/`timeline` from `simplify`; `arrival` = departure + duration; weather window `floor(departure)` … `ceil(arrival)`.
- View: 400 serializer errors; `NoRouteError` → 422 `{"detail": str}`; `UpstreamError` → 502; weather gaps → checkpoint `level:"unknown"` + warning `"Weather unavailable for {n} checkpoint(s); they are excluded from risk scoring."`.

- [x] Step 1: Failing tests (monkeypatch `get_route_options` and `fetch_hourly` with fakes; freeze "now" via a `now()` helper in `plan.py` patched in tests):
  - happy path: 3 routes, exactly one `recommended: true`, ranks 1..3, every checkpoint has `eta` ending in `Z`, coverage sum per route ≈ `distance_mi`, `recommendation.reason` non-empty;
  - route with a 47 mph / 38,000 lb checkpoint is not recommended over a clean route;
  - validation: interval 30 → 400; load 0 → 400; departure yesterday → 400; departure +8 d → 400;
  - `NoRouteError` → 422 with detail (Review Focus 2);
  - `fetch_hourly` returns `{}` → 200, all checkpoints `unknown`, warning present (Review Focus 3);
  - departure `"2026-03-08T01:30:00-06:00"` → first checkpoint eta `"2026-03-08T07:30:00Z"` (Review Focus 5).
- [x] Step 2: Run → FAIL. Step 3: Implement. Step 4: Run full suite `python -m pytest -v` → PASS.
- [ ] Step 5: Manual check with real keys: `python manage.py runserver` then `curl -X POST localhost:8000/api/plan -H "Content-Type: application/json" -d @sample_plan.json` (Chicago→Denver) → 200, 2–3 routes, sane ETAs (~14–16 h).
  - Attempted 2026-12-13 with `backend/sample_plan.json`. Mapbox returned HTTP 401, so the endpoint returned HTTP 502 before routes could be scored.
- [x] Step 6: Commit `feat(api): /api/plan with checkpoint risk and recommendation`.

### Task 9: Corridor heatmap + `/api/heatmap`

**Files:** Create `backend/trucking/services/heatmap.py`; Modify serializers/views/urls; Test `backend/tests/test_heatmap.py`.

**Interfaces:** Produces `corridor_points(origin: LonLat, dest: LonLat, max_points: int = 300) -> list[LonLat]` (band per Part 1, grid step starts at 0.25° and grows ×1.25 until ≤ max_points, points snapped to the step) and `build_heatmap(origin, dest, departure: datetime, load_lb: int) -> dict` (compact format from Part 1; `risk` values are level ints or `null`; uses `apply_load_rules`-aware `assess` per point/hour with rain/snow from the same hour row). `HeatmapRequestSerializer` = plan fields minus `interval_mi`.

- [x] Step 1: Failing tests: Chicago→Denver `corridor_points` length ≤ 300 and ≥ 50, contains a point within 30 mi of origin and of destination; 10-mi trip still ≥ 9 points (band min 50 mi); `build_heatmap` with fake `fetch_hourly` → `len(hours) == 49`, every series length 49, `hours[0]` is departure floored (`…T14:00:00Z` for 14:37 departure); wind 47 + load 38,000 → risk value 4; missing point → row of `null`s; endpoint returns 200 and 400 on bad load.
- [x] Step 2: Run → FAIL. Step 3: Implement. Step 4: Run full suite → PASS.
- [x] Step 5: Commit `feat(api): /api/heatmap 48h corridor grid`.

### Task 10: Frontend skeleton, API client, trip form

**Files:** Create `frontend/` (Vite react-ts template), `src/api/{types,client}.ts`, `src/lib/risk.ts`, `src/components/TripForm.tsx`, `src/App.tsx`, `.env.example`.

**Interfaces — Produces:**
- `types.ts`: `LevelName`, `LonLat = [number, number]`, `Place {lat, lon, label}`, `PlanRequest`, `Checkpoint`, `RouteResult`, `PlanResponse`, `HeatmapRequest`, `HeatmapResponse`, `HeatLayer = 'risk'|'wind'|'rain'|'snow'` — field names identical to Part 1 contract.
- `client.ts`: `postPlan(r: PlanRequest): Promise<PlanResponse>`, `postHeatmap(r: HeatmapRequest): Promise<HeatmapResponse>`, `pingHealth(): Promise<void>`; non-2xx throws `ApiError {status, detail}`.
- `risk.ts`: `LEVEL_COLORS: Record<LevelName,string>` (green/yellow/orange/red/purple/grey), `LEVEL_LABELS`, `formatDuration(s): string` (`"14h 05m"`), `formatEta(iso): string` (local time + tz abbreviation).
- `TripForm` props: `onSubmit(req: PlanRequest): void; busy: boolean` — Mapbox `SearchBox`/`AddressAutofill` with `country: 'us'`; datetime-local default now+1 h rounded; load default 38,000; interval select 10/25/50 default 25; client-side validation mirrors backend.
- `App`: on mount `pingHealth()`; on submit fires `useMutation(postPlan)` and `useMutation(postHeatmap)` concurrently; shows `ApiError.detail` in an alert.

- [x] Step 1: `npm create vite@latest frontend -- --template react-ts`; install deps from Tech Stack; Tailwind init.
- [x] Step 2: Vitest failing test `src/lib/risk.test.ts`: `formatDuration(50700) === "14h 05m"`, `formatDuration(59) === "0h 01m"` (round up minutes).
- [x] Step 3: `npx vitest run` → FAIL. Step 4: Implement files above. Step 5: `npx vitest run` → PASS; `npm run build` → no TS errors.
- [x] Step 6: Manual: `npm run dev` with backend running → submit Chicago→Denver, network tab shows `/api/plan` and `/api/heatmap` started together.
- [x] Step 7: Commit `feat(web): scaffold, api client, trip form`.

### Task 11: Map, routes, checkpoints, route cards

**Files:** Create `src/components/{MapView,RouteCards,CheckpointPopup,Legend}.tsx`; Modify `App.tsx`.

**Interfaces:** Consumes `PlanResponse`, `LEVEL_COLORS`. Produces `MapView` props `{plan?: PlanResponse; selectedId?: string; onSelect(id): void; heatmap?: HeatmapResponse; heatLayer: HeatLayer; hour: number}` and exposes a `mapRef` for Task 12. `RouteCards` props `{plan: PlanResponse; selectedId; onSelect}`.

- [x] Step 1: Routes as one GeoJSON source, line layer with `line-width`/`line-opacity` driven by `['==', ['get','id'], selectedId]`; checkpoints as one circle layer colored by `match` on `level`; layers added once, selection changes only `setPaintProperty`/filter (no re-adding sources). Fit bounds on new plan. Default selection = recommended route.
- [x] Step 2: Click checkpoint → `CheckpointPopup` (mile, ETA, wind/gust/rain/snow, level, reasons). Click route line or card → `onSelect`.
- [x] Step 3: `RouteCards`: recommended first with ★ + `recommendation.reason`; stacked bar from `miles_by_level`; distance, `formatDuration`, arrival, avg risk, ⚠ No Travel badge; `source==='detour'` shows small "alternate via detour" tag; `warnings` listed above cards. Renders correctly with 1 route (Review Focus 4).
- [x] Step 4: Manual check: Chicago→Denver and a short 10-mi trip; selection toggles without map flicker; 1-route case (e.g. Key West → Miami) renders.
- [x] Step 5: `npm run build` passes. Commit `feat(web): map with routes, risk checkpoints and ranked cards`.

### Task 12: Heatmap layer, slider, play, truck marker

**Files:** Create heatmap and truck helpers and their Vitest tests under `src/map/`, plus `src/components/HeatmapControls.tsx`. Wire the controls into the map, legend, and app. Use Motion for the release spring. Match prototype screens 6, 9, and 10.

**Interfaces**
- `toHeatmapGeoJSON(h: HeatmapResponse): FeatureCollection<Point>` flattens the 49 frames of each layer into numeric properties. Keep missing values as -1.
- `LAYER_MAX: Record<HeatLayer, number>` = `{risk: 4, wind: 60, rain: 1, snow: 3}`. For a continuous hour in [0, 48], `weightExpression(layer, hour)` blends readings at floor and ceil with weights (1-f) and f, divides by the layer maximum, and clamps the result to at least zero. Whole hours read one frame.
- `positionAtOffset(coords: LonLat[], timeline: number[], offsetS: number): {pos: LonLat; arrived: boolean}` interpolates by elapsed time. Before departure use the first vertex. At and after arrival keep the marker at the last vertex with an “Arrived <time>” label.
- Hour lives in a ref. A requestAnimationFrame loop updates Mapbox paint, the truck Marker, and slider position directly. Only the text readout re-renders while scrubbing. Route offset (seconds) is hour × 3600 minus the time from hours[0] to departure.
- Capture the pointer, preserve its grab offset, and rubber-band the thumb at both ends. Release to the nearest whole hour with a critically damped Motion spring (bounce 0) seeded with the release velocity. Keyboard arrows step one hour, Shift+arrows six hours, and Space toggles play without a seek animation. Expose slider role and aria-valuetext.
- Play advances one forecast hour per 0.5 s, stops at 48, and restarts from zero on replay. Under reduced motion, skip the spring and play in discrete hourly steps. Reduced transparency uses solid surfaces.
- Switch Risk/Wind/Rain/Snow with a 200 ms crossfade between the prototype ramps, synchronized unit legends, and zoom-dependent radius. Upload one source per response and keep the layers beneath routes.

- [x] Step 1: Write failing Vitest cases for two points through frame 48, fractional weights at 6.0 and 6.25, and truck interpolation before, during, and after the trip.
- [x] Step 2: Run `npx vitest run` and observe failure. Implement the helpers and rerun to pass.
- [x] Step 3: Implement the map, marker, slider, legends, motion preferences, and play behavior above.
- [x] Step 4: Profile a continuous scrub and play in Chromium. Record measured fps (target ≥55 on a midrange laptop), verify zero network requests, and use React Profiler to confirm only the readout renders during scrubbing.
- [x] Step 5: Run the full test suites and `npm run build`. Commit `feat(web): 48h corridor heatmap with slider, play and truck marker`.

**Performance verification.** Chromium at 1440 × 900 rendered the real Mapbox GL layers with local fixtures for the basemap, three Chicago–Denver routes, and 300 corridor points × 49 hours. After the source loaded, a captured mouse drag traversed the slider and returned over four seconds. FPS counts Mapbox render events divided by elapsed time. React Profiler measured commits during the same interval.

| Renderer | Scrub FPS | Play FPS | Components rendered during scrub | Network requests during scrub / play |
| --- | ---: | ---: | --- | ---: |
| Intel UHD Graphics, Direct3D 11 | 142.3 (570 frames / 4.007 s) | 144.3 | ForecastReadout only, 563 commits | 0 / 0 |
| SwiftShader, software WebGL | 39.1 (157 frames / 4.017 s) | 36.8 | ForecastReadout only, 156 commits | 0 / 0 |

### Prototype screen 14: Responsive trip planner

- [x] At 1024 × 768, use a 320 px sidebar and a 704 px map. At widths up to and including 640 px, put the same trip editor and results in a nonmodal Vaul bottom sheet.
- [x] Support peek, half and full snap points with momentum flicks and an accessible handle. Open the editor at full height and show results at half height. At 390 × 844, the visible sheet heights are 150, 444 and 776 px.
- [x] Use a 304 px horizontal scroll-snap carousel at half height and stacked cards at full height. Keep the forecast bar 12 px above peek and provide touch targets of at least 44 px.
- [x] Verify both sizes in Chrome device mode with local provider fixtures. Exercise touch flicks, route selection, forecast layer changes, and draft preservation across the 640 px breakpoint in `frontend/tests/responsive_device.py`.

### Task 13: Deploy, README, release check

**Files:** Create `render.yaml`, `frontend/vercel.json` (SPA rewrite), `README.md`; Modify `backend/config/settings.py` (prod: `DEBUG` from env, `SECURE_PROXY_SSL_HEADER`, CORS from env).

- [ ] Step 1: `render.yaml`: web service, rootDir `backend`, build `pip install -r requirements.txt`, start `gunicorn config.wsgi --workers 2 --threads 4 --timeout 60`, health check `/api/health`, env vars from Global Constraints.
- [ ] Step 2: Push to GitHub (new public repo — confirm name with user first); connect Render + Vercel; set env vars; restrict Mapbox public token to the Vercel domain + localhost.
- [ ] Step 3: README sections: what it does, live URL, screenshots/GIF, architecture diagram (two endpoints), **Interpretations & assumptions** (every call in Part 1: boundaries, No Travel ranking, midpoint coverage, 65 mph cap, tare, sustained wind vs gusts, hour selection, heatmap band, no HOS, US-only, quotas), local setup (backend/frontend commands, env), tests (`python -m pytest`, `npx vitest run`), limitations/future work.
- [ ] Step 4: Release check on the hosted URL: Chicago→Denver 38,000 lb tomorrow 08:00 → 2–3 routes, recommendation with reason, popups, heatmap slider smooth, play works; Dallas→Houston at 10 mi spacing; invalid load shows error; cold-start backend responds after warm-up ping.
- [ ] Step 5: Commit `docs: readme, deployment config`; tag `v1.0`.
- [ ] Step 6 (user, manual): record 5–10 min Loom — problem, demo, risk rules & interpretations, code tour (domain → providers → services → UI), tests, trade-offs.

---

## Verification (end-to-end)
1. `cd backend; python -m pytest -v` — all tests pass (risk boundaries, load rules, checkpoints, ranking, weather client, route options, both endpoints).
2. `cd frontend; npx vitest run; npm run build` — pass with no TS errors.
3. Local run (`runserver` + `npm run dev`) and hosted run: the Task 13 Step 4 checklist.
4. Perf: slider drag/play produce zero network requests and ≥55 fps (DevTools).
