import json

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlmodel import Session, select

from app.core.config import settings
from app.db import get_session
from app.models import Movie, Screen, Theatre, Showtime
from app.services.pricing import compute_dynamic_price, quote_seats
from app.services.seats import auto_select_seats, create_seat_hold, get_hold, get_seat_map

limiter = Limiter(key_func=get_remote_address)
router = APIRouter(prefix="/showtimes", tags=["showtimes"])


class HoldRequest(BaseModel):
    seats: list[str]
    session_key: str
    user_id: int | None = None


def _utc(value):
    if not value:
        return None
    text = value.isoformat()
    return text if text.endswith("Z") or value.tzinfo else f"{text}Z"


@router.get("")
def list_showtimes(movie_id: int | None = None, city: str | None = None, session: Session = Depends(get_session)):
    import json as _json
    import redis as _redis
    cache_key = f"showtimes:{movie_id}:{city}"
    try:
        r = _redis.from_url(settings.REDIS_URL, decode_responses=True)
        cached = r.get(cache_key)
        if cached:
            return _json.loads(cached)
    except Exception:
        r = None

    query = select(Showtime)
    if movie_id:
        query = query.where(Showtime.movie_id == movie_id)
    showtimes = session.exec(query).all()

    if city:
        theatre_ids = [theatre.id for theatre in session.exec(select(Theatre).where(Theatre.city == city)).all()]
        screen_ids = [screen.id for screen in session.exec(select(Screen).where(Screen.theatre_id.in_(theatre_ids))).all()]
        showtimes = [showtime for showtime in showtimes if showtime.screen_id in screen_ids]

    enriched = []
    for show in showtimes:
        screen = session.exec(select(Screen).where(Screen.id == show.screen_id)).first()
        theatre = session.exec(select(Theatre).where(Theatre.id == screen.theatre_id)).first() if screen else None
        movie = session.exec(select(Movie).where(Movie.id == show.movie_id)).first()
        enriched.append(
            {
                "id": show.id,
                "movie_id": show.movie_id,
                "movie_title": movie.title if movie else None,
                "screen_id": show.screen_id,
                "screen_name": screen.name if screen else None,
                "theatre_id": theatre.id if theatre else None,
                "theatre_name": theatre.name if theatre else None,
                "city": theatre.city if theatre else None,
                "start_time": _utc(show.start_time),
                "base_price": show.base_price,
                "format": show.format,
                "status": show.status,
            }
        )

    try:
        if r:
            r.setex(cache_key, settings.SHOWTIME_CACHE_TTL, _json.dumps(enriched))
    except Exception:
        pass

    return enriched


@router.get("/{showtime_id}")
def get_showtime(showtime_id: int, session: Session = Depends(get_session)):
    show = session.exec(select(Showtime).where(Showtime.id == showtime_id)).first()
    if not show:
        raise HTTPException(status_code=404, detail="Showtime not found")
    screen = session.exec(select(Screen).where(Screen.id == show.screen_id)).first()
    theatre = session.exec(select(Theatre).where(Theatre.id == screen.theatre_id)).first() if screen else None
    movie = session.exec(select(Movie).where(Movie.id == show.movie_id)).first()
    return {
        "id": show.id,
        "movie_id": show.movie_id,
        "movie_title": movie.title if movie else None,
        "screen_id": show.screen_id,
        "screen_name": screen.name if screen else None,
        "theatre_id": theatre.id if theatre else None,
        "theatre_name": theatre.name if theatre else None,
        "city": theatre.city if theatre else None,
        "start_time": _utc(show.start_time),
        "base_price": show.base_price,
        "format": show.format,
        "status": show.status,
    }


@router.get("/{showtime_id}/seats")
def showtime_seats(
    showtime_id: int,
    count: int = 2,
    session_key: str | None = None,
    hold_token: str | None = None,
    session: Session = Depends(get_session),
):
    seat_map = get_seat_map(session, showtime_id, session_key=session_key, hold_token=hold_token)
    showtime = session.exec(select(Showtime).where(Showtime.id == showtime_id)).first()
    if not showtime:
        raise HTTPException(status_code=404, detail="Showtime not found")
    pricing = compute_dynamic_price(session, showtime_id, showtime.base_price)
    for row in seat_map:
        for seat in row:
            seat_type = str(seat.get("type", "STANDARD")).upper()
            multiplier = {"RECLINER": 1.8, "PREMIUM": 1.35, "STANDARD": 1.0, "WHEELCHAIR": 1.0}.get(seat_type, 1.0)
            seat["type"] = seat_type
            seat["price"] = round(pricing["price"] * multiplier, 2)
    suggested = auto_select_seats(seat_map, count)
    return {"seat_map": seat_map, "suggested": suggested, "pricing": pricing}


@router.post("/{showtime_id}/holds")
@limiter.limit(settings.RATE_LIMIT_SEAT_HOLD)
def create_hold(request: Request, showtime_id: int, payload: HoldRequest, session: Session = Depends(get_session)):
    hold = create_seat_hold(
        session,
        showtime_id,
        payload.seats,
        session_key=payload.session_key,
        user_id=payload.user_id,
    )
    return {
        "hold_id": hold.id,
        "hold_token": hold.hold_token,
        "expires_at": hold.expires_at.isoformat(),
        "seats": json.loads(hold.seat_ids),
    }


@router.get("/{showtime_id}/pricing")
def showtime_pricing(showtime_id: int, hold_token: str | None = None, session: Session = Depends(get_session)):
    showtime = session.exec(select(Showtime).where(Showtime.id == showtime_id)).first()
    if not showtime:
        raise HTTPException(status_code=404, detail="Showtime not found")

    if hold_token:
        hold = get_hold(session, hold_token)
        if hold and hold.status == "ACTIVE":
            return quote_seats(session, showtime, json.loads(hold.seat_ids))

    pricing = compute_dynamic_price(session, showtime_id, showtime.base_price)
    return {**pricing, "seat_count": 0, "subtotal": 0, "convenience_fee": 0, "gst": 0, "total": None}
