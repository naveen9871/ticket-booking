import json
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.core.deps import get_current_user
from app.db import get_session
from app.models import Booking, Movie, Screen, Showtime, Theatre, TheatreProfile, User

router = APIRouter(prefix="/owner", tags=["owner"])


def _owned_profiles(session: Session, user: User) -> list[TheatreProfile]:
    return session.exec(select(TheatreProfile).where(TheatreProfile.owner_user_id == user.id)).all()


@router.get("/dashboard")
def owner_dashboard(session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    profiles = _owned_profiles(session, user)
    if not profiles:
        raise HTTPException(status_code=403, detail="No theatre is linked to this account")

    profile = profiles[0]
    theatre = session.exec(select(Theatre).where(Theatre.id == profile.theatre_id)).first()
    if not theatre:
        raise HTTPException(status_code=404, detail="Theatre not found")

    screens = session.exec(select(Screen).where(Screen.theatre_id == theatre.id)).all()
    screen_ids = [screen.id for screen in screens]
    showtimes = []
    if screen_ids:
        showtimes = session.exec(
            select(Showtime).where(Showtime.screen_id.in_(screen_ids)).order_by(Showtime.start_time)
        ).all()

    now = datetime.utcnow()
    today_start = datetime(now.year, now.month, now.day)
    tomorrow = today_start + timedelta(days=1)
    show_ids = [show.id for show in showtimes]
    bookings = []
    if show_ids:
        bookings = session.exec(
            select(Booking).where(Booking.showtime_id.in_(show_ids), Booking.status == "CONFIRMED")
        ).all()

    seats_by_show: dict[int, int] = {}
    revenue_by_show: dict[int, float] = {}
    for booking in bookings:
        count = len(json.loads(booking.seats))
        seats_by_show[booking.showtime_id] = seats_by_show.get(booking.showtime_id, 0) + count
        revenue_by_show[booking.showtime_id] = revenue_by_show.get(booking.showtime_id, 0) + booking.total_price

    screen_by_id = {screen.id: screen for screen in screens}
    shows = []
    for show in showtimes:
        if show.start_time < now - timedelta(hours=3):
            continue
        movie = session.exec(select(Movie).where(Movie.id == show.movie_id)).first()
        screen = screen_by_id.get(show.screen_id)
        capacity = screen.capacity if screen else 0
        sold = seats_by_show.get(show.id, 0)
        shows.append({
            "id": show.id,
            "movie": movie.title if movie else "Untitled",
            "start_time": show.start_time.isoformat(),
            "format": show.format,
            "screen_name": screen.name if screen else None,
            "seats_sold": sold,
            "capacity": capacity,
            "revenue": round(revenue_by_show.get(show.id, 0), 2),
            "base_price": show.base_price,
            "status": show.status,
        })

    today_shows = [show for show in showtimes if today_start <= show.start_time < tomorrow]
    today_ids = {show.id for show in today_shows}
    seats_today = sum(seats_by_show.get(show_id, 0) for show_id in today_ids)
    revenue_today = round(sum(revenue_by_show.get(show_id, 0) for show_id in today_ids), 2)
    capacity_today = sum(screen_by_id[show.screen_id].capacity for show in today_shows if show.screen_id in screen_by_id)
    occupancy = round((seats_today / capacity_today) * 100, 1) if capacity_today else 0

    week = []
    for offset in range(6, -1, -1):
        day = today_start - timedelta(days=offset)
        nxt = day + timedelta(days=1)
        day_shows = [show for show in showtimes if day <= show.start_time < nxt]
        day_ids = {show.id for show in day_shows}
        sold = sum(seats_by_show.get(show_id, 0) for show_id in day_ids)
        cap = sum(screen_by_id[show.screen_id].capacity for show in day_shows if show.screen_id in screen_by_id)
        week.append({
            "day": day.strftime("%a"),
            "pct": round((sold / cap) * 100, 1) if cap else 0,
        })

    return {
        "theatre": {
            "id": theatre.id,
            "name": theatre.name,
            "city": theatre.city,
            "address": theatre.address,
            "approval_status": profile.approval_status,
            "screen_count": len(screens),
        },
        "screens": [
            {
                "id": screen.id,
                "name": screen.name,
                "capacity": screen.capacity,
                "status": "Active",
            }
            for screen in screens
        ],
        "shows": shows[:40],
        "stats": {
            "revenue_today": revenue_today,
            "seats_sold_today": seats_today,
            "occupancy": occupancy,
            "active_shows": len(today_shows),
        },
        "occupancy_week": week,
    }
