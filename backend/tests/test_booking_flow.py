import os
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

_db_dir = tempfile.mkdtemp(prefix="ticketly-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_db_dir) / 'test.db'}"
os.environ["DEMO_SEED_ON_STARTUP"] = "false"
os.environ["PAYMENT_MODE"] = "demo"
os.environ["RAZORPAY_KEY_ID"] = ""
os.environ["RAZORPAY_KEY_SECRET"] = ""
os.environ["SECRET_KEY"] = "test-secret-key-ticketly"
os.environ["DEBUG"] = "true"

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.data.dummy_data import build_seat_map, seed_demo_accounts
from app.db import engine, init_db
from app.main import app
from app.models import Movie, Screen, Showtime, Theatre


@pytest.fixture(scope="module")
def client():
    init_db()
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="module")
def showtime_id():
    with Session(engine) as session:
        movie = Movie(
            title="Test Feature",
            description="A film used by the booking test.",
            genre="Drama",
            language="Hindi",
            duration_mins=120,
            rating=4.2,
            poster_url="https://example.com/poster.jpg",
            tags="test",
        )
        theatre = Theatre(name="Test House", city="Bengaluru", address="MG Road")
        session.add(movie)
        session.add(theatre)
        session.commit()
        session.refresh(movie)
        session.refresh(theatre)
        screen = Screen(theatre_id=theatre.id, name="Screen 1", seat_map=build_seat_map(rows=4, cols=6), capacity=24)
        session.add(screen)
        session.commit()
        session.refresh(screen)
        show = Showtime(
            movie_id=movie.id,
            screen_id=screen.id,
            start_time=datetime.utcnow() + timedelta(days=2),
            base_price=200,
            format="2D",
        )
        session.add(show)
        session.commit()
        session.refresh(show)
        return show.id


def _register(client: TestClient, email: str) -> str:
    response = client.post("/api/v1/auth/register", json={"email": email, "password": "secret123", "full_name": "Tester"})
    assert response.status_code == 200, response.text
    assert "hashed_password" not in response.text
    return response.json()["access_token"]


def test_health(client: TestClient):
    assert client.get("/health").json()["status"] == "ok"


def test_demo_accounts_can_log_in(client: TestClient):
    with Session(engine) as session:
        seed_demo_accounts(session)
    response = client.post("/api/v1/auth/login", json={"email": "admin@ticketly.demo", "password": "admin123"})
    assert response.status_code == 200
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {response.json()['access_token']}"})
    assert me.json()["is_admin"] is True


def test_hold_pay_and_cancel_releases_the_seat(client: TestClient, showtime_id: int):
    token = _register(client, "buyer@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    session_key = "buyer-session"

    hold = client.post(
        f"/api/v1/showtimes/{showtime_id}/holds",
        json={"seats": ["A1", "A2"], "session_key": session_key},
    )
    assert hold.status_code == 200, hold.text
    hold_token = hold.json()["hold_token"]

    order = client.post(
        "/api/v1/payments/create-order",
        json={"showtime_id": showtime_id, "seats": ["A1", "A2"], "hold_token": hold_token, "session_key": session_key},
        headers=headers,
    )
    assert order.status_code == 200, order.text
    assert order.json()["mode"] == "demo"

    confirmed = client.post(
        "/api/v1/payments/demo-confirm",
        json={
            "order_id": order.json()["order_id"],
            "showtime_id": showtime_id,
            "seats": ["A1", "A2"],
            "hold_token": hold_token,
            "session_key": session_key,
        },
        headers=headers,
    )
    assert confirmed.status_code == 200, confirmed.text
    booking_id = confirmed.json()["booking_id"]

    ticket = client.get(f"/api/v1/bookings/{booking_id}/ticket", headers=headers)
    assert ticket.status_code == 200
    assert "Test Feature" in ticket.text

    other = _register(client, "other@example.com")
    conflict = client.post(
        f"/api/v1/showtimes/{showtime_id}/holds",
        json={"seats": ["A1"], "session_key": "other-session"},
        headers={"Authorization": f"Bearer {other}"},
    )
    assert conflict.status_code == 409

    cancelled = client.post(f"/api/v1/bookings/{booking_id}/cancel", headers=headers)
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["refund_status"] == "REFUNDED"

    retry = client.post(
        f"/api/v1/showtimes/{showtime_id}/holds",
        json={"seats": ["A1"], "session_key": "other-session-2"},
    )
    assert retry.status_code == 200, retry.text
