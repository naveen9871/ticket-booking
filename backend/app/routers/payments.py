"""
Payments.

Razorpay is used when PAYMENT_MODE=razorpay, or when PAYMENT_MODE=auto and both
keys are set. Otherwise checkout confirms the booking through a demo gateway so
the product works before a live merchant account is connected. Demo checkout
never pretends a card was charged.
"""

import json
import uuid
from datetime import datetime

import razorpay
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from app.core.config import settings, uses_razorpay
from app.core.deps import get_current_user
from app.db import get_session
from app.models import Booking, Payment, Showtime, User
from app.services.checkout import persist_booking
from app.services.email_service import send_booking_confirmation
from app.services.pricing import quote_seats
from app.services.seats import get_hold, release_booking_seats
from app.services.tickets import build_ticket
from app.services.websocket_manager import seat_ws_manager

router = APIRouter(prefix="/payments", tags=["payments"])

_rzp_client: razorpay.Client | None = None


def razorpay_client() -> razorpay.Client:
    global _rzp_client
    if _rzp_client is None:
        _rzp_client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
    return _rzp_client


class CreateOrderRequest(BaseModel):
    showtime_id: int
    seats: list[str]
    hold_token: str | None = None
    session_key: str | None = None


class VerifyPaymentRequest(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str
    showtime_id: int
    seats: list[str]
    hold_token: str | None = None
    session_key: str | None = None


class DemoConfirmRequest(BaseModel):
    order_id: str
    showtime_id: int
    seats: list[str]
    hold_token: str | None = None
    session_key: str | None = None


def _quote(session: Session, showtime: Showtime, seats: list[str]) -> float:
    return quote_seats(session, showtime, seats)["total"] or 0


def _active_hold_seats(session: Session, payload: CreateOrderRequest) -> list[str]:
    if not payload.hold_token:
        return payload.seats
    hold = get_hold(session, payload.hold_token)
    if not hold or hold.status != "ACTIVE" or hold.expires_at < datetime.utcnow():
        raise HTTPException(status_code=409, detail="Seat hold expired. Choose seats again.")
    if hold.showtime_id != payload.showtime_id:
        raise HTTPException(status_code=400, detail="Seat hold does not match this showtime")
    return json.loads(hold.seat_ids)


@router.get("/config")
def payment_config():
    mode = "razorpay" if uses_razorpay() else "demo"
    return {
        "mode": mode,
        "provider": "RAZORPAY" if mode == "razorpay" else "DEMO",
        "currency": "INR",
    }


@router.post("/create-order")
def create_order(
    payload: CreateOrderRequest,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    showtime = session.exec(select(Showtime).where(Showtime.id == payload.showtime_id)).first()
    if not showtime:
        raise HTTPException(status_code=404, detail="Showtime not found")
    if not payload.seats and not payload.hold_token:
        raise HTTPException(status_code=400, detail="No seats selected")

    seats = _active_hold_seats(session, payload)
    amount_inr = _quote(session, showtime, seats)
    amount_paise = int(round(amount_inr * 100))
    idempotency_key = str(uuid.uuid4())

    if not uses_razorpay():
        if settings.PAYMENT_MODE.lower() == "razorpay":
            raise HTTPException(status_code=503, detail="Razorpay keys are not configured")
        order_id = f"demo_{idempotency_key}"
        payment = Payment(
            user_id=user.id,
            provider="DEMO",
            amount=amount_inr,
            currency="INR",
            status="INITIATED",
            idempotency_key=idempotency_key,
            provider_reference=order_id,
        )
        session.add(payment)
        session.commit()
        return {
            "mode": "demo",
            "order_id": order_id,
            "amount": amount_paise,
            "amount_inr": amount_inr,
            "currency": "INR",
            "key_id": None,
            "name": "Ticketly",
            "description": f"Movie tickets – {len(seats)} seat(s)",
            "idempotency_key": idempotency_key,
        }

    try:
        order = razorpay_client().order.create({
            "amount": amount_paise,
            "currency": "INR",
            "receipt": idempotency_key[:40],
            "notes": {
                "user_id": str(user.id),
                "showtime_id": str(payload.showtime_id),
                "seats": ",".join(seats),
            },
        })
    except Exception:
        raise HTTPException(status_code=502, detail="Could not start the payment. Try again.")

    payment = Payment(
        user_id=user.id,
        provider="RAZORPAY",
        amount=amount_inr,
        currency="INR",
        status="INITIATED",
        idempotency_key=idempotency_key,
        provider_reference=order["id"],
    )
    session.add(payment)
    session.commit()

    return {
        "mode": "razorpay",
        "order_id": order["id"],
        "amount": amount_paise,
        "amount_inr": amount_inr,
        "currency": "INR",
        "key_id": settings.RAZORPAY_KEY_ID,
        "name": "Ticketly",
        "description": f"Movie tickets – {len(seats)} seat(s)",
        "idempotency_key": idempotency_key,
    }


async def _finalize_booking(
    session: Session,
    user: User,
    *,
    showtime_id: int,
    seats: list[str],
    hold_token: str | None,
    session_key: str | None,
    payment: Payment,
    provider_payment_id: str,
):
    if payment.status == "COMPLETED" and payment.booking_id:
        return {
            "status": "success",
            "booking_id": payment.booking_id,
            "payment_id": payment.provider_payment_id or provider_payment_id,
        }

    booking = persist_booking(
        session,
        user_id=user.id,
        showtime_id=showtime_id,
        seats=seats,
        hold_token=hold_token,
        session_key=session_key,
    )
    payment.booking_id = booking.id
    payment.status = "COMPLETED"
    payment.provider_payment_id = provider_payment_id
    payment.updated_at = datetime.utcnow()
    session.add(payment)
    session.commit()

    booked_seats = json.loads(booking.seats) if isinstance(booking.seats, str) else booking.seats
    await seat_ws_manager.broadcast(showtime_id, {
        "type": "seats_booked",
        "showtime_id": showtime_id,
        "seats": booked_seats,
    })

    try:
        ticket = build_ticket(session, booking.id)
        if user.email and ticket:
            import asyncio
            asyncio.create_task(send_booking_confirmation(user.email, ticket))
    except Exception:
        pass

    return {
        "status": "success",
        "booking_id": booking.id,
        "payment_id": provider_payment_id,
        "booking": booking,
    }


@router.post("/demo-confirm")
async def demo_confirm(
    payload: DemoConfirmRequest,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    if uses_razorpay():
        raise HTTPException(status_code=400, detail="Demo checkout is disabled while Razorpay is active")

    payment = session.exec(
        select(Payment).where(Payment.provider_reference == payload.order_id, Payment.user_id == user.id)
    ).first()
    if not payment or payment.provider != "DEMO":
        raise HTTPException(status_code=404, detail="Payment order not found")

    return await _finalize_booking(
        session,
        user,
        showtime_id=payload.showtime_id,
        seats=payload.seats,
        hold_token=payload.hold_token,
        session_key=payload.session_key,
        payment=payment,
        provider_payment_id=payload.order_id,
    )


@router.post("/verify")
async def verify_payment(
    payload: VerifyPaymentRequest,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    import hashlib
    import hmac

    if not uses_razorpay():
        raise HTTPException(status_code=400, detail="Razorpay is not the active payment provider")

    body = f"{payload.razorpay_order_id}|{payload.razorpay_payment_id}"
    expected = hmac.new(
        settings.RAZORPAY_KEY_SECRET.encode("utf-8"),
        body.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected, payload.razorpay_signature):
        raise HTTPException(status_code=400, detail="Payment signature verification failed")

    payment = session.exec(
        select(Payment).where(Payment.provider_reference == payload.razorpay_order_id, Payment.user_id == user.id)
    ).first()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment order not found")

    return await _finalize_booking(
        session,
        user,
        showtime_id=payload.showtime_id,
        seats=payload.seats,
        hold_token=payload.hold_token,
        session_key=payload.session_key,
        payment=payment,
        provider_payment_id=payload.razorpay_payment_id,
    )


def settle_refund(session: Session, booking: Booking) -> str:
    """Mark the payment refunded. Live Razorpay refunds use the payment id, not the order id."""
    payment = session.exec(
        select(Payment).where(Payment.booking_id == booking.id, Payment.status == "COMPLETED")
    ).first()
    if not payment:
        return "NO_PAYMENT"

    if payment.provider == "DEMO" or not uses_razorpay():
        payment.status = "REFUNDED"
        payment.updated_at = datetime.utcnow()
        session.add(payment)
        return "REFUNDED"

    payment_id = payment.provider_payment_id
    if not payment_id:
        payment.status = "REFUND_PENDING"
        payment.updated_at = datetime.utcnow()
        session.add(payment)
        return "REFUND_PENDING"

    try:
        razorpay_client().payment.refund(payment_id, {"amount": int(round(payment.amount * 100))})
    except Exception:
        payment.status = "REFUND_PENDING"
        payment.updated_at = datetime.utcnow()
        session.add(payment)
        return "REFUND_PENDING"

    payment.status = "REFUNDED"
    payment.updated_at = datetime.utcnow()
    session.add(payment)
    return "REFUNDED"


@router.post("/refund/{booking_id}")
def refund_booking(
    booking_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    booking = session.exec(select(Booking).where(Booking.id == booking_id)).first()
    if not booking or booking.user_id != user.id:
        raise HTTPException(status_code=404, detail="Booking not found")
    if booking.status == "CANCELLED":
        raise HTTPException(status_code=400, detail="Booking is already cancelled")

    booking.status = "CANCELLED"
    session.add(booking)
    release_booking_seats(session, booking)
    refund_status = settle_refund(session, booking)
    session.commit()
    return {"booking_id": booking_id, "refund_status": refund_status, "amount": booking.total_price}
