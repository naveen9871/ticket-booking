from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from app.agents.admin_agent import handle_admin_message
from app.core.config import settings
from app.core.deps import get_current_user
from app.data.dummy_data import seed_data
from app.db import get_session
from app.models import AuditLog, Booking, Movie, Screen, Showtime, Theatre, TheatreProfile, User
from app.services.catalog import create_showtime, ensure_movie, ensure_screen, ensure_theatre, import_catalog

router = APIRouter(prefix="/admin", tags=["admin"])


class AdminChatRequest(BaseModel):
    message: str


class MovieUpsertRequest(BaseModel):
    id: int | None = None
    title: str
    description: str = ""
    genre: str
    language: str
    duration_mins: int
    rating: float = 0.0
    poster_url: str = ""
    tags: str = ""


class TheatreUpsertRequest(BaseModel):
    id: int | None = None
    name: str
    city: str
    address: str = ""
    latitude: float | None = None
    longitude: float | None = None


class ScreenUpsertRequest(BaseModel):
    id: int | None = None
    theatre_id: int
    name: str
    seat_map: str
    capacity: int


class ShowtimeCreateRequest(BaseModel):
    movie_id: int
    screen_id: int
    start_time: datetime
    base_price: float
    format: str = "2D"
    status: str = "SCHEDULED"


class CatalogImportRequest(BaseModel):
    movies: list[dict[str, Any]] = Field(default_factory=list)
    theatres: list[dict[str, Any]] = Field(default_factory=list)
    screens: list[dict[str, Any]] = Field(default_factory=list)
    showtimes: list[dict[str, Any]] = Field(default_factory=list)


def require_admin(user):
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="Admin access required")


@router.post("/chat")
def admin_chat(payload: AdminChatRequest, session: Session = Depends(get_session), user=Depends(get_current_user)):
    require_admin(user)
    return handle_admin_message(session, payload.message)


@router.get("/catalog/summary")
def catalog_summary(session: Session = Depends(get_session), user=Depends(get_current_user)):
    require_admin(user)
    return {
        "movies": len(session.exec(select(Movie)).all()),
        "theatres": len(session.exec(select(Theatre)).all()),
        "screens": len(session.exec(select(Screen)).all()),
        "showtimes": len(session.exec(select(Showtime)).all()),
        "demo_seed_on_startup": settings.DEMO_SEED_ON_STARTUP,
    }


@router.post("/catalog/movies")
def upsert_movie(payload: MovieUpsertRequest, session: Session = Depends(get_session), user=Depends(get_current_user)):
    require_admin(user)
    movie = ensure_movie(session, payload.model_dump())
    return movie


@router.post("/catalog/theatres")
def upsert_theatre(payload: TheatreUpsertRequest, session: Session = Depends(get_session), user=Depends(get_current_user)):
    require_admin(user)
    theatre = ensure_theatre(session, payload.model_dump())
    return theatre


@router.post("/catalog/screens")
def upsert_screen(payload: ScreenUpsertRequest, session: Session = Depends(get_session), user=Depends(get_current_user)):
    require_admin(user)
    screen = ensure_screen(session, payload.model_dump())
    return screen


@router.post("/catalog/showtimes")
def add_showtime(payload: ShowtimeCreateRequest, session: Session = Depends(get_session), user=Depends(get_current_user)):
    require_admin(user)
    showtime = create_showtime(session, payload.model_dump())
    return showtime


@router.post("/catalog/import")
def bulk_import_catalog(payload: CatalogImportRequest, session: Session = Depends(get_session), user=Depends(get_current_user)):
    require_admin(user)
    return import_catalog(session, payload.model_dump())


@router.post("/catalog/bootstrap-demo")
def bootstrap_demo_catalog(session: Session = Depends(get_session), user=Depends(get_current_user)):
    require_admin(user)
    seed_data(session)
    return {"message": "Demo catalog seeded into the database"}


@router.get("/audit-log")
def get_audit_log(
    limit: int = Query(default=50, le=200),
    session: Session = Depends(get_session),
    user=Depends(get_current_user),
):
    require_admin(user)
    logs = session.exec(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)).all()
    return {"logs": [
        {
            "id": log.id,
            "actor_user_id": log.actor_user_id,
            "action": log.action,
            "resource_type": log.resource_type,
            "resource_id": log.resource_id,
            "created_at": log.created_at,
        }
        for log in logs
    ]}


@router.get("/bookings/recent")
def get_recent_bookings(
    limit: int = Query(default=20, le=100),
    session: Session = Depends(get_session),
    user=Depends(get_current_user),
):
    require_admin(user)
    bookings = session.exec(select(Booking).order_by(Booking.created_at.desc()).limit(limit)).all()
    return {"bookings": bookings}


class ApprovalRequest(BaseModel):
    status: str


@router.post("/theatres/{theatre_id}/approval")
def set_theatre_approval(
    theatre_id: int,
    payload: ApprovalRequest,
    session: Session = Depends(get_session),
    user=Depends(get_current_user),
):
    require_admin(user)
    status = payload.status.upper()
    if status not in {"APPROVED", "REJECTED", "PENDING"}:
        raise HTTPException(status_code=400, detail="Status must be APPROVED, REJECTED, or PENDING")
    theatre = session.exec(select(Theatre).where(Theatre.id == theatre_id)).first()
    if not theatre:
        raise HTTPException(status_code=404, detail="Theatre not found")
    profile = session.exec(select(TheatreProfile).where(TheatreProfile.theatre_id == theatre_id)).first()
    if not profile:
        profile = TheatreProfile(theatre_id=theatre_id, approval_status=status)
    profile.approval_status = status
    profile.updated_at = datetime.utcnow()
    session.add(profile)
    session.add(
        AuditLog(
            actor_user_id=user.id,
            action=f"THEATRE_{status}",
            resource_type="Theatre",
            resource_id=str(theatre_id),
            metadata_json="{}",
        )
    )
    session.commit()
    return {"theatre_id": theatre_id, "approval_status": status, "name": theatre.name}
