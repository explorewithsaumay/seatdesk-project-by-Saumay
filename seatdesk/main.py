"""SeatDesk FastAPI application (Parts B and C)."""
import logging
import time
from datetime import datetime, timedelta

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from advisories import ADVISORIES
from algo import cosine_similarity, merge_sorted
from db import get_db
from llm_client import embed_text, extract_trip_query
from models import Booking, Ledger, Route, Trip, User
from schemas import (
    AISearchRequest,
    AISearchResponse,
    AdvisoryResult,
    BookingCancelOut,
    BookingCreate,
    BookingOut,
    BookingPage,
    BookingStatusUpdate,
    LoginRequest,
    OperatorSummaryOut,
    RegisterRequest,
    ReleaseStaleHoldsOut,
    TimetableItem,
    TokenResponse,
    TripOut,
    TripPage,
    UserOut,
)
from security import (
    create_access_token,
    get_current_user,
    hash_password,
    require_roles,
    verify_password,
)
from seed_data import DESK_NOW

FMT = "%Y-%m-%d %H:%M:%S"

logger = logging.getLogger("seatdesk")
if not logger.handlers:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


def hours_until(departure_at: str, now: str) -> float:
    """Return hours remaining from `now` until `departure_at`."""
    return (datetime.strptime(departure_at, FMT) - datetime.strptime(now, FMT)).total_seconds() / 3600


def write_notification(booking_id: int, trip_id: int, passenger_id: int, seats: int) -> None:
    """Append a notification line for a newly held booking after the response is sent."""
    with open("notifications.log", "a", encoding="utf-8") as log_file:
        log_file.write(
            f"booking {booking_id}: trip={trip_id} passenger={passenger_id} seats={seats}\n"
        )


def _booked_seats_map(db: Session, trip_ids: list[int]) -> dict[int, int]:
    """Return booked seat counts (non-cancelled) keyed by trip_id."""
    if not trip_ids:
        return {}
    rows = db.execute(
        select(Booking.trip_id, func.coalesce(func.sum(Booking.seats), 0))
        .where(Booking.trip_id.in_(trip_ids), Booking.status != "cancelled")
        .group_by(Booking.trip_id)
    ).all()
    return {trip_id: int(seats_sum) for trip_id, seats_sum in rows}


def _to_trip_out(trip: Trip, route: Route, booked_seats: int) -> TripOut:
    """Build a TripOut schema from ORM Trip, Route, and non-cancelled seat count."""
    return TripOut(
        id=trip.id,
        origin=route.origin,
        destination=route.destination,
        operator=trip.operator,
        departure_at=trip.departure_at,
        bus_type=trip.bus_type,
        fare_inr=trip.fare_inr,
        seats_left=trip.total_seats - booked_seats,
    )


def _query_trips(
    db: Session,
    origin: str | None = None,
    destination: str | None = None,
    bus_type: str | None = None,
    max_fare: int | None = None,
    offset: int = 0,
    limit: int = 10,
) -> tuple[int, list[TripOut]]:
    """Filter upcoming trips (departure_at >= DESK_NOW) and return (total, page_items)."""
    stmt = (
        select(Trip, Route)
        .join(Route, Trip.route_id == Route.id)
        .where(Trip.departure_at >= DESK_NOW)
    )
    if origin:
        stmt = stmt.where(func.lower(Route.origin) == origin.lower())
    if destination:
        stmt = stmt.where(func.lower(Route.destination) == destination.lower())
    if bus_type:
        stmt = stmt.where(func.lower(Trip.bus_type) == bus_type.lower())
    if max_fare is not None:
        stmt = stmt.where(Trip.fare_inr <= max_fare)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(stmt.order_by(Trip.id.asc()).offset(offset).limit(limit)).all()
    booked_map = _booked_seats_map(db, [trip.id for trip, _ in rows])
    items = [_to_trip_out(trip, route, booked_map.get(trip.id, 0)) for trip, route in rows]
    return int(total), items


app = FastAPI(title="SeatDesk API", version="1.0.0")


@app.middleware("http")
async def request_timing_middleware(request: Request, call_next):
    """Measure request processing time, add X-Process-Time header, and log one line."""
    start = time.perf_counter()
    response = await call_next(request)
    elapsed = time.perf_counter() - start
    response.headers["X-Process-Time"] = f"{elapsed:.6f}"
    logger.info("%s %s -> %d (%.6fs)", request.method, request.url.path, response.status_code, elapsed)
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5500"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    """Health check endpoint."""
    return {"status": "ok"}


@app.post("/auth/register", response_model=TokenResponse, status_code=201)
def register(body: RegisterRequest, db: Session = Depends(get_db)):
    """Register a new passenger account and return an access token."""
    existing = db.scalar(select(User).where(User.email == body.email))
    if existing is not None:
        raise HTTPException(status_code=400, detail="Email already registered")

    user = User(
        email=body.email,
        password_hash=hash_password(body.password),
        full_name=body.full_name,
        role="passenger",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return TokenResponse(access_token=create_access_token(user.id, user.role))


@app.post("/auth/login", response_model=TokenResponse)
def login(body: LoginRequest, db: Session = Depends(get_db)):
    """Authenticate an existing user by email and password."""
    user = db.scalar(select(User).where(User.email == body.email))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Wrong email or password")
    return TokenResponse(access_token=create_access_token(user.id, user.role))


@app.get("/auth/me", response_model=UserOut)
def auth_me(current_user: User = Depends(get_current_user)):
    """Return the signed-in user's profile without password_hash."""
    return current_user


@app.get("/trips", response_model=TripPage)
def list_trips(
    origin: str | None = None,
    destination: str | None = None,
    bus_type: str | None = None,
    max_fare: int | None = Query(default=None, gt=0),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
):
    """Search upcoming trips departing at or after DESK_NOW."""
    total, items = _query_trips(
        db,
        origin=origin,
        destination=destination,
        bus_type=bus_type,
        max_fare=max_fare,
        offset=(page - 1) * limit,
        limit=limit,
    )
    return TripPage(items=items, total=total, page=page, limit=limit)


@app.get("/trips/{trip_id}", response_model=TripOut)
def get_trip(trip_id: int, db: Session = Depends(get_db)):
    """Fetch a single trip by id, including departed trips."""
    row = db.execute(
        select(Trip, Route).join(Route, Trip.route_id == Route.id).where(Trip.id == trip_id)
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Trip not found")
    trip, route = row
    booked = _booked_seats_map(db, [trip.id]).get(trip.id, 0)
    return _to_trip_out(trip, route, booked)


@app.post("/bookings", response_model=BookingOut, status_code=201)
def create_booking(
    body: BookingCreate,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_roles("passenger")),
    db: Session = Depends(get_db),
):
    """Hold 1 to 6 seats on an upcoming trip for the signed-in passenger."""
    trip = db.get(Trip, body.trip_id)
    if trip is None:
        raise HTTPException(status_code=404, detail="Trip not found")
    if trip.departure_at < DESK_NOW:
        raise HTTPException(status_code=400, detail="Trip has already departed")

    booked = _booked_seats_map(db, [trip.id]).get(trip.id, 0)
    seats_left = trip.total_seats - booked
    if body.seats > seats_left:
        raise HTTPException(status_code=400, detail=f"Only {seats_left} seats are left")

    booking = Booking(
        trip_id=trip.id,
        passenger_id=current_user.id,
        seats=body.seats,
        amount_inr=body.seats * trip.fare_inr,
        status="held",
        created_at=DESK_NOW,
    )
    db.add(booking)
    db.commit()
    db.refresh(booking)

    background_tasks.add_task(
        write_notification,
        booking.id,
        booking.trip_id,
        booking.passenger_id,
        booking.seats,
    )
    return booking


@app.get("/bookings", response_model=BookingPage)
def list_bookings(
    status: str | None = None,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=10, ge=1, le=50),
    current_user: User = Depends(require_roles("passenger", "operator")),
    db: Session = Depends(get_db),
):
    """List bookings (passenger sees own bookings; operator sees all bookings)."""
    stmt = select(Booking)
    if current_user.role == "passenger":
        stmt = stmt.where(Booking.passenger_id == current_user.id)
    if status is not None:
        stmt = stmt.where(Booking.status == status)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = db.scalars(
        stmt.order_by(Booking.id.asc()).offset((page - 1) * limit).limit(limit)
    ).all()
    return BookingPage(items=items, total=int(total), page=page, limit=limit)


@app.post("/bookings/{booking_id}/pay", response_model=BookingOut)
def pay_booking(
    booking_id: int,
    current_user: User = Depends(require_roles("passenger")),
    db: Session = Depends(get_db),
):
    """Confirm a held booking owned by the passenger and record a charge ledger row."""
    booking = db.get(Booking, booking_id)
    if booking is None:
        raise HTTPException(status_code=404, detail="Booking not found")
    if booking.passenger_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not the booking owner")
    if booking.status != "held":
        raise HTTPException(status_code=400, detail="Only held bookings can be paid")

    booking.status = "confirmed"
    db.add(Ledger(booking_id=booking.id, entry_type="charge", amount_inr=booking.amount_inr))
    db.commit()
    db.refresh(booking)
    return booking


@app.patch("/bookings/{booking_id}/status", response_model=BookingOut)
def update_booking_status(
    booking_id: int,
    body: BookingStatusUpdate,
    current_user: User = Depends(require_roles("operator", "conductor")),
    db: Session = Depends(get_db),
):
    """Advance booking status along confirmed -> boarded -> completed."""
    booking = db.get(Booking, booking_id)
    if booking is None:
        raise HTTPException(status_code=404, detail="Booking not found")

    allowed_transitions = {
        "confirmed": "boarded",
        "boarded": "completed",
    }
    if allowed_transitions.get(booking.status) != body.status:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot move booking from {booking.status} to {body.status}",
        )

    booking.status = body.status
    db.commit()
    db.refresh(booking)
    return booking


@app.post("/bookings/{booking_id}/cancel", response_model=BookingCancelOut)
def cancel_booking(
    booking_id: int,
    current_user: User = Depends(require_roles("passenger")),
    db: Session = Depends(get_db),
):
    """Cancel a held or confirmed booking owned by the passenger and compute any refund."""
    booking = db.get(Booking, booking_id)
    if booking is None:
        raise HTTPException(status_code=404, detail="Booking not found")
    if booking.passenger_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not the booking owner")
    if booking.status not in ("held", "confirmed"):
        raise HTTPException(status_code=400, detail="Booking cannot be cancelled")

    refund_inr = 0
    if booking.status == "confirmed":
        hours = hours_until(booking.trip.departure_at, DESK_NOW)
        pct = 90 if hours >= 24 else (50 if hours >= 12 else 0)
        refund_inr = booking.amount_inr * pct // 100
        if refund_inr > 0:
            db.add(Ledger(booking_id=booking.id, entry_type="refund", amount_inr=refund_inr))

    booking.status = "cancelled"
    db.commit()
    return BookingCancelOut(id=booking.id, status="cancelled", refund_inr=refund_inr)


@app.get("/operator/summary", response_model=OperatorSummaryOut)
def operator_summary(
    current_user: User = Depends(require_roles("operator")),
    db: Session = Depends(get_db),
):
    """Return net revenue, booking counts by status, and busiest route for operators."""
    ledger_rows = db.execute(
        select(Ledger.entry_type, func.coalesce(func.sum(Ledger.amount_inr), 0))
        .group_by(Ledger.entry_type)
    ).all()
    ledger_totals = {entry_type: int(amount) for entry_type, amount in ledger_rows}
    revenue_inr = ledger_totals.get("charge", 0) - ledger_totals.get("refund", 0)

    status_rows = db.execute(
        select(Booking.status, func.count(Booking.id)).group_by(Booking.status)
    ).all()
    bookings_by_status = {status: int(cnt) for status, cnt in status_rows if cnt > 0}

    busiest = db.execute(
        select(Route.origin, Route.destination, func.sum(Booking.seats).label("seat_total"))
        .join(Trip, Trip.route_id == Route.id)
        .join(Booking, Booking.trip_id == Trip.id)
        .where(Booking.status != "cancelled")
        .group_by(Route.id, Route.origin, Route.destination)
        .order_by(func.sum(Booking.seats).desc(), Route.id.asc())
    ).first()

    if busiest is None:
        busiest_route = None
        busiest_route_seats = 0
    else:
        busiest_route = f"{busiest.origin} to {busiest.destination}"
        busiest_route_seats = int(busiest.seat_total)

    return OperatorSummaryOut(
        revenue_inr=revenue_inr,
        bookings_by_status=bookings_by_status,
        busiest_route=busiest_route,
        busiest_route_seats=busiest_route_seats,
    )


@app.post("/operator/release-stale-holds", response_model=ReleaseStaleHoldsOut)
def release_stale_holds(
    current_user: User = Depends(require_roles("operator")),
    db: Session = Depends(get_db),
):
    """Cancel held bookings older than 15 minutes relative to DESK_NOW."""
    cutoff = (datetime.strptime(DESK_NOW, FMT) - timedelta(minutes=15)).strftime(FMT)
    stale_bookings = db.scalars(
        select(Booking)
        .where(Booking.status == "held", Booking.created_at < cutoff)
        .order_by(Booking.id.asc())
    ).all()

    released_ids = []
    for booking in stale_bookings:
        booking.status = "cancelled"
        released_ids.append(booking.id)

    db.commit()
    return ReleaseStaleHoldsOut(released=len(released_ids), booking_ids=released_ids)


@app.get("/routes/{route_id}/timetable", response_model=list[TimetableItem])
def route_timetable(
    route_id: int,
    operator_a: str = Query(...),
    operator_b: str = Query(...),
    db: Session = Depends(get_db),
):
    """Merge upcoming trips for two operators on a route using merge_sorted."""
    route = db.get(Route, route_id)
    if route is None:
        raise HTTPException(status_code=404, detail="Route not found")

    trips = db.scalars(
        select(Trip)
        .where(Trip.route_id == route_id, Trip.departure_at >= DESK_NOW)
        .order_by(Trip.departure_at.asc(), Trip.id.asc())
    ).all()

    list_a = [t for t in trips if t.operator == operator_a]
    list_b = [t for t in trips if t.operator == operator_b]
    merged = merge_sorted(list_a, list_b, key=lambda t: t.departure_at)

    return [
        TimetableItem(trip_id=t.id, operator=t.operator, departure_at=t.departure_at)
        for t in merged
    ]


@app.post("/ai/search", response_model=AISearchResponse)
def ai_search(body: AISearchRequest, db: Session = Depends(get_db)):
    """Extract structured filters from a free-text trip search and return up to 5 trips."""
    try:
        parsed = extract_trip_query(body.query)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"LLM extraction failed: {exc}")

    total, items = _query_trips(
        db,
        origin=parsed.origin,
        destination=parsed.destination,
        bus_type=parsed.bus_type,
        max_fare=parsed.max_fare_inr,
        offset=0,
        limit=5,
    )
    return AISearchResponse(parsed=parsed, total=total, trips=items)


@app.get("/advisories/search", response_model=list[AdvisoryResult])
def advisories_search(
    q: str = Query(..., min_length=3),
    top_k: int = Query(default=3, ge=1, le=8),
):
    """Rank passenger advisories by cosine similarity against the query embedding."""
    q_vec = embed_text(q)
    scored = []
    for adv in ADVISORIES:
        adv_vec = embed_text(f"{adv['title']} {adv['text']}")
        score = round(cosine_similarity(q_vec, adv_vec), 4)
        scored.append(AdvisoryResult(id=adv["id"], title=adv["title"], score=score))

    scored.sort(key=lambda item: (-item.score, item.id))
    return scored[:top_k]
