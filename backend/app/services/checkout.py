import json
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import update
from sqlmodel import Session, select

from app.models import AuditLog, Booking, Notification, SeatReservation, Showtime
from app.services.pricing import quote_seats
from app.services.seats import create_seat_hold, get_hold


def _matching_booking(session: Session, *, user_id: int, showtime_id: int, seats: list[str]) -> Booking | None:
    wanted = sorted(seats)
    bookings = session.exec(
        select(Booking).where(
            Booking.user_id == user_id,
            Booking.showtime_id == showtime_id,
            Booking.status == "CONFIRMED",
        )
    ).all()
    for booking in bookings:
        current = sorted(json.loads(booking.seats))
        if current == wanted:
            return booking
    return None


def persist_booking(
    session: Session,
    *,
    user_id: int,
    showtime_id: int,
    seats: list[str],
    hold_token: str | None = None,
    session_key: str | None = None,
) -> Booking:
    showtime = session.exec(select(Showtime).where(Showtime.id == showtime_id)).first()
    if not showtime:
        raise HTTPException(status_code=404, detail="Showtime not found")
    if showtime.status not in {"SCHEDULED", "OPEN"}:
        raise HTTPException(status_code=400, detail="This show is not open for booking")

    if not hold_token:
        if not session_key:
            raise HTTPException(status_code=400, detail="Hold seats before confirming a booking")
        created = create_seat_hold(
            session,
            showtime_id,
            seats,
            session_key=session_key,
            user_id=user_id,
        )
        hold_token = created.hold_token

    hold = get_hold(session, hold_token)
    if hold and hold.status == "CONFIRMED":
        existing = _matching_booking(
            session,
            user_id=user_id,
            showtime_id=hold.showtime_id,
            seats=json.loads(hold.seat_ids),
        )
        if existing:
            return existing
        raise HTTPException(status_code=409, detail="This seat hold was already used")
    if not hold or hold.status != "ACTIVE" or hold.expires_at < datetime.utcnow():
        raise HTTPException(status_code=404, detail="Seat hold not found or expired")
    if hold.showtime_id != showtime_id:
        raise HTTPException(status_code=400, detail="Seat hold does not match this showtime")

    seats = json.loads(hold.seat_ids)
    held_rows = session.exec(
        select(SeatReservation).where(
            SeatReservation.hold_id == hold.id,
            SeatReservation.status == "HELD",
        )
    ).all()
    if len(held_rows) != len(seats):
        raise HTTPException(status_code=409, detail="Seat hold is no longer valid")

    quote = quote_seats(session, showtime, seats)
    total = quote["total"] or 0
    booking = Booking(
        user_id=user_id,
        showtime_id=showtime_id,
        seats=json.dumps(seats),
        total_price=total,
        status="CONFIRMED",
    )
    session.add(booking)
    session.flush()

    result = session.execute(
        update(SeatReservation)
        .where(SeatReservation.hold_id == hold.id, SeatReservation.status == "HELD")
        .values(status="BOOKED", booking_id=booking.id, expires_at=None)
    )
    if result.rowcount != len(seats):
        session.rollback()
        existing = _matching_booking(session, user_id=user_id, showtime_id=showtime_id, seats=seats)
        if existing:
            return existing
        raise HTTPException(status_code=409, detail="Seats were just taken. Pick another set.")

    now = datetime.utcnow()
    hold.status = "CONFIRMED"
    hold.user_id = user_id
    hold.updated_at = now
    session.add(hold)
    session.add(
        Notification(
            user_id=user_id,
            channel="PUSH",
            title="Booking confirmed",
            message=f"Booking #{booking.id} is confirmed for {len(seats)} seat(s).",
            status="QUEUED",
            metadata_json=json.dumps({"booking_id": booking.id}),
        )
    )
    session.add(
        AuditLog(
            actor_user_id=user_id,
            action="BOOKING_CONFIRMED",
            resource_type="Booking",
            resource_id=str(booking.id),
            metadata_json=json.dumps({"showtime_id": showtime_id, "seats": seats, "total": total}),
        )
    )
    session.commit()
    session.refresh(booking)
    return booking
