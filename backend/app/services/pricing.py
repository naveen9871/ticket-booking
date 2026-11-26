import json
from datetime import datetime, timedelta

from sqlmodel import Session, select

from app.models import Booking, Screen, Showtime

IST = timedelta(hours=5, minutes=30)
TIER_MULTIPLIER = {"RECLINER": 1.8, "PREMIUM": 1.35, "STANDARD": 1.0, "WHEELCHAIR": 1.0}
CONVENIENCE_FEE_PER_SEAT = 35.0
GST_ON_FEE = 0.18


def compute_dynamic_price(session: Session, showtime_id: int, base_price: float) -> dict:
    showtime = session.exec(select(Showtime).where(Showtime.id == showtime_id)).first()
    if not showtime:
        return {"price": base_price, "surge": 1.0, "reason": "unknown showtime"}

    bookings = session.exec(select(Booking).where(Booking.showtime_id == showtime_id, Booking.status == "CONFIRMED")).all()
    num_bookings = len(bookings)
    screen = session.exec(select(Screen).where(Screen.id == showtime.screen_id)).first()
    capacity = screen.capacity if screen and screen.capacity else 100
    occupancy = min(num_bookings / capacity, 1.0)
    
    now = datetime.utcnow()
    hours_to_show = max((showtime.start_time - now).total_seconds() / 3600, 0)
    local_start = showtime.start_time + IST

    surge = 1.0
    reasons = []

    if occupancy > 0.6:
        surge += 0.2
        reasons.append("high demand")
    if hours_to_show < 4:
        surge += 0.15
        reasons.append("last minute")

    if local_start.weekday() >= 4:
        surge += 0.1
        reasons.append("weekend")

    if 18 <= local_start.hour <= 22:
        surge += 0.1
        reasons.append("peak hour")

    price = round(base_price * surge, 2)
    return {"price": price, "surge": round(surge, 2), "reason": ", ".join(reasons) or "base"}


def _seat_lookup(session: Session, showtime: Showtime) -> dict:
    screen = session.exec(select(Screen).where(Screen.id == showtime.screen_id)).first()
    if not screen:
        return {}
    return {seat["id"]: seat for row in json.loads(screen.seat_map) for seat in row}


def quote_seats(session: Session, showtime: Showtime, seat_ids: list[str]) -> dict:
    pricing = compute_dynamic_price(session, showtime.id, showtime.base_price)
    lookup = _seat_lookup(session, showtime)
    lines = []
    for seat_id in seat_ids:
        seat_type = str(lookup.get(seat_id, {}).get("type", "STANDARD")).upper()
        unit = round(showtime.base_price * pricing["surge"] * TIER_MULTIPLIER.get(seat_type, 1.0), 2)
        lines.append({"id": seat_id, "type": seat_type, "price": unit})
    subtotal = round(sum(line["price"] for line in lines), 2)
    convenience_fee = round(CONVENIENCE_FEE_PER_SEAT * len(seat_ids), 2)
    gst = round(convenience_fee * GST_ON_FEE, 2)
    total = round(subtotal + convenience_fee + gst, 2) if seat_ids else 0
    return {
        **pricing,
        "seats": lines,
        "seat_count": len(seat_ids),
        "subtotal": subtotal,
        "convenience_fee": convenience_fee,
        "gst": gst,
        "total": total if seat_ids else None,
    }
