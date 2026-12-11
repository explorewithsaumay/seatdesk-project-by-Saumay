# SeatDesk — Secured Seat-Booking Desk for Intercity Bus Travel

SeatDesk is a FastAPI + SQLAlchemy backend and plain HTML/CSS/JavaScript browser client for intercity bus seat inventory, holds, payments, boarding lifecycle, cancellations/refunds, operator reporting, algorithm utilities, and offline natural-language trip & advisory search.

## Run

Run these commands from a clean clone at the repository root:

```bash
python -m venv .venv
# Linux / macOS:
source .venv/bin/activate
# Windows PowerShell:
# .venv\Scripts\Activate.ps1

pip install -r requirements.txt
cp .env.example .env
python load_seed.py
```

Start the REST API server (terminal 1):

```bash
uvicorn main:app --port 8000
```

Serve the browser client (terminal 2):

```bash
cd web
python -m http.server 5500
```

Open `http://localhost:5500` in your browser (use `localhost`, not `127.0.0.1`, to match the API CORS origin). Interactive OpenAPI documentation is available at `http://127.0.0.1:8000/docs`.

## Configuration

`.env.example` provides runnable defaults for local evaluation with no external keys or paid services required:

| Variable | Default (`.env.example`) | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./seatdesk.db` | SQLAlchemy connection URL (defaults to local SQLite file). |
| `JWT_SECRET` | `seatdesk-dev-secret-key-at-least-32-chars` | HS256 signing key for JWT tokens (>= 32 characters). |
| `JWT_EXPIRE_MINUTES` | `60` | Access token lifetime in minutes (using UTC wall clock). |
| `LLM_MODE` | `mock` | Assistant mode: `mock` (offline `mock_llm.py`) or `gemini` (optional hosted Gemini API). |
| `GEMINI_API_KEY` | *(blank)* | Optional Google Gemini API key, only used when `LLM_MODE=gemini`. |

### Optional Hosted Database or Model

- **PostgreSQL**: Install `psycopg[binary]` or `psycopg2-binary`, set `DATABASE_URL=postgresql+psycopg://user:password@host:5432/dbname` in `.env`, and run `python load_seed.py`. Because `load_seed.py` inserts explicit primary-key `id` values, PostgreSQL sequences must be advanced after loading (`load_seed.py` runs `SELECT setval(pg_get_serial_sequence('<table>', 'id'), COALESCE((SELECT MAX(id) FROM <table>), 1))` automatically when connected to PostgreSQL).
- **Google Gemini (`LLM_MODE=gemini`)**: Install `google-genai`, set `LLM_MODE=gemini`, and set `GEMINI_API_KEY` in `.env` (never commit `.env`).

## Endpoint Table

| Method & Path | Allowed Roles | Success Status | Failure Statuses |
| --- | --- | --- | --- |
| `GET /health` | Anyone | `200` | — |
| `POST /auth/register` | Anyone | `201` | `400`, `422` |
| `POST /auth/login` | Anyone | `200` | `401`, `422` |
| `GET /auth/me` | Any signed-in user | `200` | `401` |
| `GET /trips` | Anyone | `200` | `422` |
| `GET /trips/{trip_id}` | Anyone | `200` | `404` |
| `POST /bookings` | `passenger` | `201` | `400`, `401`, `403`, `404`, `422` |
| `GET /bookings` | `passenger` (own), `operator` (all) | `200` | `401`, `403`, `422` |
| `POST /bookings/{booking_id}/pay` | `passenger` (owner) | `200` | `400`, `401`, `403`, `404` |
| `PATCH /bookings/{booking_id}/status` | `operator`, `conductor` | `200` | `400`, `401`, `403`, `404`, `422` |
| `POST /bookings/{booking_id}/cancel` | `passenger` (owner) | `200` | `400`, `401`, `403`, `404` |
| `GET /operator/summary` | `operator` | `200` | `401`, `403` |
| `POST /operator/release-stale-holds` | `operator` | `200` | `401`, `403` |
| `GET /routes/{route_id}/timetable` | Anyone | `200` | `404`, `422` |
| `POST /ai/search` | Anyone | `200` | `422`, `502` |
| `GET /advisories/search` | Anyone | `200` | `422` |

## Algorithms

| Function | Time Complexity | Measured Work (50 trips) | Notes |
| --- | --- | --- | --- |
| `merge_sorted(a, b, key)` | `O(n + m)` | — | Two-pointer single pass; ties take from `a` first. |
| `second_highest_fare(fares)` | `O(n)` | — | Single pass tracking largest and second-largest distinct fares. |
| `duplicate_bookings(bookings)` | `O(n + k log k)` | — | One pass with dict counts (`k` duplicated pairs sorted). |
| `pairs_for_budget_nested(fares, budget)` | `O(n^2)` | `1225` comparisons | Nested loop over all `i < j` pairs (`50 * 49 / 2 = 1225`). |
| `pairs_for_budget_hashed(fares, budget)` | `O(n)` pass (+ sort of matches) | `50` lookups | One pass using a complement hash map (`dict`). |

A Python dictionary is backed by a hash table that maps each key directly to its bucket via a hash function, so average-case lookup time is `O(1)` and does not grow with the length of the list.

## Verification Log

### Part B — Walkthrough (`W01`–`W28`) and CORS Evidence

```text
W01: GET /health -> 200 {'status': 'ok'}
W02: POST /auth/login (aarav wrong password) -> 401 {'detail': 'Wrong email or password'}
W03: GET /auth/me (aarav) -> 200 {'id': 5, 'email': 'aarav@mail.test', 'full_name': 'Aarav Rao', 'role': 'passenger'}
W04: GET /auth/me (no token) -> 401 {'detail': 'Invalid or missing authentication token'} | tampered token -> 401 {'detail': 'Invalid or missing authentication token'}
W05: POST /auth/register (new.user@mail.test) -> 201 {'token_type': 'bearer', 'has_access_token': True}
W06: POST /auth/register (duplicate) -> 400 {'detail': 'Email already registered'}
W07: POST /auth/register (short password / >72 bytes) -> 422 / 422
W08: GET /trips -> 200 total=40 ids=[2, 3, 4, 5, 7, 8, 9, 10, 12, 13] X-Process-Time=0.010250 first={'id': 2, 'origin': 'Bengaluru', 'destination': 'Chennai', 'operator': 'Highway Kings', 'departure_at': '2026-12-01 18:00:00', 'bus_type': 'AC Sleeper', 'fare_inr': 920, 'seats_left': 26}
W09: GET /trips?origin=Pune&destination=Goa -> 200 total=4 ids=[42, 43, 44, 45]
W10: GET /trips?max_fare=600 -> 200 total=12 ids=[5, 8, 9, 10, 22, 23, 24, 25, 27, 28]
W11: GET /trips?origin=pune&destination=goa&max_fare=800 -> 200 total=2 ids=[42, 43]
W12: GET /trips?page=2&limit=15 -> 200 total=40 ids=[20, 22, 23, 24, 25, 27, 28, 29, 30, 32, 33, 34, 35, 37, 38]
W13: GET /trips?max_fare=0 / limit=51 -> 422 / 422
W14: GET /trips/22 -> 200 {'id': 22, 'origin': 'Pune', 'destination': 'Mumbai', 'operator': 'Highway Kings', 'departure_at': '2026-12-01 18:00:00', 'bus_type': 'AC Seater', 'fare_inr': 280, 'seats_left': 35} | GET /trips/999 -> 404
W15: GET /operator/summary (aarav) -> 403 {'detail': 'Insufficient permissions'}
W16: GET /operator/summary (ops.manager) -> 200 {'revenue_inr': 182705, 'bookings_by_status': {'cancelled': 18, 'completed': 16, 'confirmed': 62, 'held': 14}, 'busiest_route': 'Goa to Mumbai', 'busiest_route_seats': 38}
W17: POST /operator/release-stale-holds (ops.manager) -> 200 {'released': 12, 'booking_ids': [8, 11, 14, 25, 28, 58, 63, 78, 104, 105, 106, 107]} | repeat -> 200 {'released': 0, 'booking_ids': []}
W18: GET /operator/summary (ops.manager) -> 200 {'revenue_inr': 182705, 'bookings_by_status': {'cancelled': 30, 'completed': 16, 'confirmed': 62, 'held': 2}, 'busiest_route': 'Goa to Mumbai', 'busiest_route_seats': 34}
W19: POST /bookings (trip 22, seats 3, aarav) -> 201 {'id': 111, 'trip_id': 22, 'passenger_id': 5, 'seats': 3, 'amount_inr': 840, 'status': 'held', 'created_at': '2026-12-01 09:00:00'} | notifications.log: booking 111: trip=22 passenger=5 seats=3 | GET /trips/22 seats_left=32
W20: invalid bookings -> (422, 422, 404, 400, 403, 401)
W21: 4x POST /bookings (trip 15, seats 6, aarav) -> ids [112, 113, 114, 115] (amount_inr 8940 each), seats_left=0 | 5th booking -> 400 {'detail': 'Only 0 seats are left'}
W22: POST /bookings/111/pay -> 403 (diya), 200 status=confirmed (aarav), 400 (aarav repeat)
W23: GET /operator/summary (ops.manager) -> 200 {'revenue_inr': 183545, 'bookings_by_status': {'cancelled': 30, 'completed': 16, 'confirmed': 63, 'held': 6}, 'busiest_route': 'Bengaluru to Hyderabad', 'busiest_route_seats': 47}
W24: PATCH /bookings/111/status -> (403, 400, 422, 200 boarded, 400, 200 completed, cancel 400)
W25: cancellations -> booking 3: 200 refund_inr=740; booking 18: 200 refund_inr=2034; booking 1: 200 refund_inr=0, repeat 400; booking 6: 200 refund_inr=0; booking 2: 403
W26: GET /bookings?status=held (ops.manager) -> 200 total=5 ids=[38, 112, 113, 114, 115]
W27: GET /bookings -> aarav: total=15 ids=[22, 27, 28, 35, 41, 62, 72, 82, 91, 106]; conductor.one: 403; ops.manager: total=115
W28: GET /operator/summary (ops.manager) -> 200 {'revenue_inr': 180771, 'bookings_by_status': {'cancelled': 34, 'completed': 17, 'confirmed': 59, 'held': 5}, 'busiest_route': 'Bengaluru to Hyderabad', 'busiest_route_seats': 45}
Post-W28 ledger: total=105, refunds=14
```

**CORS preflight evidence (`OPTIONS /bookings`):**

```text
Origin: http://localhost:5500 -> 200
  access-control-allow-origin: http://localhost:5500
  access-control-allow-methods: DELETE, GET, HEAD, OPTIONS, PATCH, POST, PUT, QUERY

Origin: http://evil.test -> 400
  (no access-control-allow-origin header returned)
```

### Part A — Seed Loader and SQL Reports (`R1`–`R5`)

```text
> python load_seed.py
loaded: users=20 routes=10 trips=50 bookings=110 ledger=102
> python load_seed.py
loaded: users=20 routes=10 trips=50 bookings=110 ledger=102
```

**R1 (10 rows):**

```text
origin     | destination | bookings | seats | amount_inr
Bengaluru  | Chennai     | 6        | 24    | 16440
Bengaluru  | Hyderabad   | 11       | 27    | 33070
Chennai    | Bengaluru   | 9        | 21    | 12230
Goa        | Mumbai      | 16       | 38    | 37440
Hyderabad  | Bengaluru   | 7        | 21    | 27900
Hyderabad  | Pune        | 10       | 18    | 14220
Mumbai     | Goa         | 7        | 17    | 15450
Mumbai     | Pune        | 10       | 29    | 9730
Pune       | Goa         | 8        | 24    | 22100
Pune       | Mumbai      | 8        | 21    | 6620
```

**R2 (2 rows):**

```text
bus_type   | amount_inr
AC Seater  | 67750
AC Sleeper | 70000
```

**R3 (4 rows):**

```text
id | origin    | destination | bookings
13 | Bengaluru | Hyderabad   | 0
17 | Hyderabad | Bengaluru   | 0
20 | Hyderabad | Bengaluru   | 0
50 | Hyderabad | Pune        | 0
```

*R3 interpretation:* An `INNER JOIN` between `trips` and `bookings` would return only the **46** trips that have at least one booking, dropping the 4 trips with zero bookings. Using `COUNT(*)` instead of `COUNT(b.id)` in R3 would report **1** for each of those 4 empty trips, because the `LEFT JOIN` emits one row padded with `NULL`s on the `bookings` side and `COUNT(*)` counts rows rather than non-`NULL` booking ids.

**R4 (12 rows):**

```text
id  | created_at
8   | 2026-12-01 08:40:00
11  | 2026-12-01 08:02:00
14  | 2026-12-01 08:34:00
25  | 2026-12-01 08:02:00
28  | 2026-12-01 08:07:00
58  | 2026-12-01 08:41:00
63  | 2026-12-01 08:44:00
78  | 2026-12-01 08:29:00
104 | 2026-12-01 08:36:00
105 | 2026-12-01 08:09:00
106 | 2026-12-01 08:20:00
107 | 2026-12-01 08:21:00
```

**R5 (2 rows):**

```text
entry_type | entries | amount_inr
charge     | 90      | 195670
refund     | 12      | 12965
```

### Part C — Algorithms & Assistant Checkpoints

```text
C1:
  second_highest_fare(fares) = 1500
  duplicate_bookings(bookings) = [(6, 15), (15, 48), (18, 47), (20, 43)]
  budget=1000: pairs=[(0, 25), (2, 24), (23, 42), (27, 42)], nested comparisons=1225, hashed lookups=50
  budget=1500: 11 pairs=[(0, 34), (2, 33), (17, 29), (20, 30), (20, 43), (25, 40), (35, 45), (35, 47), (42, 44), (45, 46), (46, 47)], nested comparisons=1225, hashed lookups=50

C2 (GET /routes/1/timetable):
  Coastline Express + Highway Kings -> trip_ids [2, 3, 4, 5] (same when swapped)
  Highway Kings + Nobody -> trip_ids [2, 4]
  /routes/999/timetable -> 404

C3 (POST /ai/search):
  "Pune to Goa under 800" -> 200 parsed={'origin': 'Pune', 'destination': 'Goa', 'max_fare_inr': 800, 'bus_type': None}, total=2, ids=[42, 43]
  "I need an AC sleeper from Mumbai to Goa below INR 1,200" -> 200 parsed={'origin': 'Mumbai', 'destination': 'Goa', 'max_fare_inr': 1200, 'bus_type': 'AC Sleeper'}, total=0, ids=[]
  "non ac bus Hyderabad to Pune" -> 200 parsed={'origin': 'Hyderabad', 'destination': 'Pune', 'max_fare_inr': None, 'bus_type': 'Non-AC Seater'}, total=2, ids=[47, 48]
  "anything leaving Chennai" -> 200 parsed={'origin': 'Chennai', 'destination': None, 'max_fare_inr': None, 'bus_type': None}, total=4, ids=[7, 8, 9, 10]
  "cheap bus to Bengaluru within 600 rupees" -> 200 parsed={'origin': None, 'destination': 'Bengaluru', 'max_fare_inr': 600, 'bus_type': None}, total=3, ids=[8, 9, 10]
  "hello there" -> 502
  "Delhi to Jaipur under 500" -> 502

C4 (cosine_similarity & GET /advisories/search):
  cosine_similarity unit checks ([1,0]/[1,0]=1.0, [1,0]/[0,1]=0.0, [0,0]/[1,1]=0.0, [1,2,3]/[2,4,6]=1.0, [1,1,0]/[1,0,1]=0.5) passed within 1e-9.
  "refund for cancelling a ticket" -> [(1, 'Cancellation and refund policy', 0.4042), (3, 'Boarding time', 0.3397), (8, 'Delayed departure', 0.2981)]
  "luggage kg allowance" -> [(2, 'Luggage allowance', 0.6236), (6, 'Rest stops', 0.2722), (3, 'Boarding time', 0.2265)]
  "pay seat hold within minutes" -> [(5, 'Seat hold timer', 0.6025), (7, 'Child fares', 0.2683), (3, 'Boarding time', 0.2631)]
  "child ticket" -> [(7, 'Child fares', 0.4243), (3, 'Boarding time', 0.2774), (8, 'Delayed departure', 0.1826)]
  /advisories/search?q=ab -> 422
```

### Part D — Browser Client Checkpoints (`F1`–`F10`)

Executed in order on `http://localhost:5500` against a freshly seeded database (`http://127.0.0.1:8000`):

```text
F1: Open http://localhost:5500 (signed out) -> 10 .trip-card elements rendered; #message = "40 trips found"
F2: Search origin="Pune", destination="Goa" -> GET http://127.0.0.1:8000/trips?origin=Pune&destination=Goa (200); 4 .trip-card elements; #message = "4 trips found"; first card h3 = "Pune to Goa" (41 seats left)
F3: Search max-fare="abc", then "0" -> #message = "Max fare must be a positive whole number" both times; 0 /trips requests sent
F4: Clear origin/destination, search max-fare="600" -> GET http://127.0.0.1:8000/trips?max_fare=600 (200); #message = "12 trips found"; 10 .trip-card elements rendered
F5: Clear max-fare, search origin="Delhi" -> GET http://127.0.0.1:8000/trips?origin=Delhi (200); 0 .trip-card elements; 1 .empty element reading "No trips found"
F6: Search Pune -> Goa, click .book-btn while signed out -> #message = "Please log in first"; 0 POST /bookings requests sent
F7: Sign in as diya@mail.test with wrong password -> POST /auth/login (401); #message = "Wrong email or password"; Sign out remains hidden (no token stored)
F8: Sign in as diya@mail.test with SeatDesk@2026 -> POST /auth/login (200, access_token + token_type returned and stored under seatdesk_token); #message = "Logged in as diya@mail.test"; Sign out visible
F9: Click .book-btn on first Pune to Goa card (trip 42) -> POST /bookings (201, id=111, amount_inr=620) followed by GET /trips?origin=Pune&destination=Goa (200); after reload finishes, #message = "Seat held: booking #111, INR 620"
F10: Re-inspect first Pune to Goa card -> seats left changed from "41 seats left" to "40 seats left"; #message remains "Seat held: booking #111, INR 620"
```
