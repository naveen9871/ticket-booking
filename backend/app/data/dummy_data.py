from datetime import datetime, timedelta
import json

from sqlmodel import Session, select

from app.core.security import get_password_hash
from app.models import (
    Booking,
    Movie,
    Screen,
    SeatHold,
    SeatReservation,
    Showtime,
    Theatre,
    TheatreProfile,
    User,
    UserRole,
)

IST = timedelta(hours=5, minutes=30)
# Distinct cinema stills, not studio key art.
POSTERS = [
    "https://images.unsplash.com/photo-1489599849927-2ee91cede3ba?auto=format&fit=crop&w=600&q=80",
    "https://images.unsplash.com/photo-1536440136628-849c177e76a1?auto=format&fit=crop&w=600&q=80",
    "https://images.unsplash.com/photo-1440404653325-ab127d49abc1?auto=format&fit=crop&w=600&q=80",
    "https://images.unsplash.com/photo-1478720568477-152d9b164e26?auto=format&fit=crop&w=600&q=80",
    "https://images.unsplash.com/photo-1517604931442-7e0c8ed2963c?auto=format&fit=crop&w=600&q=80",
    "https://images.unsplash.com/photo-1485846234645-a62644f84728?auto=format&fit=crop&w=600&q=80",
    "https://images.unsplash.com/photo-1594909122845-11baa439b7bf?auto=format&fit=crop&w=600&q=80",
    "https://images.unsplash.com/photo-1505686994434-e3cc5abf1330?auto=format&fit=crop&w=600&q=80",
    "https://images.unsplash.com/photo-1542204165-65bf26472b9b?auto=format&fit=crop&w=600&q=80",
    "https://images.unsplash.com/photo-1460881680858-30d872d5b530?auto=format&fit=crop&w=600&q=80",
]


def build_seat_map(rows: int = 8, cols: int = 14) -> str:
    """Front rows are standard, the middle is premium, the back is recliner. An aisle is implied in the UI."""
    seat_map = []
    for r in range(rows):
        row_label = chr(65 + r)
        if r >= rows - 2:
            seat_type = "RECLINER"
        elif r >= 3:
            seat_type = "PREMIUM"
        else:
            seat_type = "STANDARD"
        row = []
        for c in range(1, cols + 1):
            kind = seat_type
            if r == 0 and c in {1, cols}:
                kind = "WHEELCHAIR"
            row.append({"id": f"{row_label}{c}", "type": kind, "status": "AVAILABLE"})
        seat_map.append(row)
    return json.dumps(seat_map)


def _clear_catalog(session: Session) -> None:
    for model in (SeatReservation, SeatHold, Booking, Showtime, Screen, TheatreProfile, UserRole, Theatre, Movie):
        for row in session.exec(select(model)).all():
            session.delete(row)
    session.commit()


def _ist_to_utc(day_offset: int, hour: int, minute: int) -> datetime:
    local_now = datetime.utcnow() + IST
    day = datetime(local_now.year, local_now.month, local_now.day) + timedelta(days=day_offset)
    return day.replace(hour=hour, minute=minute, second=0, microsecond=0) - IST


def seed_data(session: Session) -> None:
    current = session.exec(select(Movie).where(Movie.tags.contains("poc-v1"))).first()
    if current:
        seed_demo_accounts(session)
        return
    if session.exec(select(Booking)).first():
        seed_demo_accounts(session)
        return
    if session.exec(select(Movie)).first():
        _clear_catalog(session)

    catalog = [
        ("RRR", "Two revolutionaries take on an empire in a roaring period drama.", "Action", "Telugu", 187, 8.8, 280),
        ("Pushpa 2", "The red sanders syndicate tightens its grip.", "Action", "Telugu", 200, 8.4, 260),
        ("Salaar", "A violent reunion of brothers in a walled city.", "Action", "Telugu", 175, 7.6, 240),
        ("Coolie", "A harbour worker is pulled into a city-wide score.", "Action", "Tamil", 168, 8.1, 250),
        ("Jailer", "A retired jailer steps back in when his family is threatened.", "Action", "Tamil", 168, 7.9, 230),
        ("Leo", "A cafe owner is forced to face the life he left behind.", "Action", "Tamil", 164, 7.4, 240),
        ("Jawan", "A masked vigilante holds a corrupt system to account.", "Action", "Hindi", 169, 7.5, 270),
        ("3 Idiots", "Three friends rewrite what success is supposed to look like.", "Drama", "Hindi", 171, 8.4, 180),
        ("KGF Chapter 2", "Rocky defends the empire he built in the gold fields.", "Action", "Kannada", 168, 8.3, 260),
        ("Drishyam", "A family man builds an alibi the police cannot crack.", "Thriller", "Malayalam", 160, 8.6, 190),
    ]
    home_city = {
        "Telugu": "Hyderabad",
        "Tamil": "Chennai",
        "Hindi": "Mumbai",
        "Kannada": "Bengaluru",
        "Malayalam": "Chennai",
    }
    movies = []
    for index, (title, description, genre, language, mins, rating, price) in enumerate(catalog):
        movie = Movie(
            title=title,
            description=description,
            genre=genre,
            language=language,
            duration_mins=mins,
            rating=rating,
            poster_url=POSTERS[index % len(POSTERS)],
            tags=f"poc-v1,{language.lower()}",
        )
        session.add(movie)
        movies.append((movie, price, home_city[language]))
    session.flush()

    theatre_rows = [
        ("PVR Orion Mall", "Bengaluru", "Rajajinagar, Bengaluru"),
        ("INOX Garuda Mall", "Bengaluru", "Magrath Road, Bengaluru"),
        ("AMB Cinemas", "Hyderabad", "Gachibowli, Hyderabad"),
        ("Prasads Multiplex", "Hyderabad", "NTR Gardens, Hyderabad"),
        ("Sathyam Cinemas", "Chennai", "Royapettah, Chennai"),
        ("PVR VR Mall", "Chennai", "Anna Nagar, Chennai"),
        ("PVR Phoenix Palladium", "Mumbai", "Lower Parel, Mumbai"),
        ("INOX Nariman Point", "Mumbai", "Nariman Point, Mumbai"),
    ]
    screens_by_city: dict[str, list[tuple[Screen, str, float]]] = {}
    for name, city, address in theatre_rows:
        theatre = Theatre(name=name, city=city, address=address)
        session.add(theatre)
        session.flush()
        audi = Screen(theatre_id=theatre.id, name="Audi 1", seat_map=build_seat_map(), capacity=112)
        imax = Screen(theatre_id=theatre.id, name="IMAX", seat_map=build_seat_map(rows=8, cols=16), capacity=128)
        session.add(audi)
        session.add(imax)
        session.flush()
        screens_by_city.setdefault(city, []).append((audi, "2D", 1.0))
        screens_by_city.setdefault(city, []).append((imax, "IMAX", 1.6))
    session.commit()

    slots = [(14, 15), (18, 20), (21, 30)]
    now_utc = datetime.utcnow()
    for movie, price, origin in movies:
        cities = [origin] if origin == "Bengaluru" else [origin, "Bengaluru"]
        for city in cities:
            for screen, fmt, multiplier in screens_by_city[city]:
                for day in range(4):
                    for hour, minute in slots:
                        start = _ist_to_utc(day, hour, minute)
                        if start <= now_utc:
                            continue
                        session.add(
                            Showtime(
                                movie_id=movie.id,
                                screen_id=screen.id,
                                start_time=start,
                                base_price=round(price * multiplier),
                                format=fmt,
                                status="SCHEDULED",
                            )
                        )
    session.commit()
    seed_demo_accounts(session)
    _sell_opening_night(session)


def _sell_opening_night(session: Session) -> None:
    """A few seats already taken, so the first map looks like a real show."""
    user = session.exec(select(User).where(User.email == "user@ticketly.demo")).first()
    movie = session.exec(select(Movie).where(Movie.title == "Coolie")).first()
    if not user or not movie:
        return
    show = session.exec(select(Showtime).where(Showtime.movie_id == movie.id).order_by(Showtime.start_time)).first()
    if not show or session.exec(select(Booking).where(Booking.showtime_id == show.id)).first():
        return
    seats = ["C5", "C6", "D5", "D6"]
    booking = Booking(
        user_id=user.id,
        showtime_id=show.id,
        seats=json.dumps(seats),
        total_price=1480,
        status="CONFIRMED",
    )
    session.add(booking)
    session.flush()
    for seat_id in seats:
        session.add(
            SeatReservation(
                showtime_id=show.id,
                seat_id=seat_id,
                lock_key=f"{show.id}:{seat_id}",
                status="BOOKED",
                booking_id=booking.id,
            )
        )
    session.commit()


def seed_demo_accounts(session: Session) -> None:
    """Accounts the login screen offers. Passwords are hashed; they are demo-only."""
    specs = [
        ("user@ticketly.demo", "demo123", "Asha Rao", False),
        ("admin@ticketly.demo", "admin123", "Ticketly Admin", True),
        ("owner@ticketly.demo", "owner123", "Kiran Shah", False),
    ]
    users: dict[str, User] = {}
    for email, password, name, is_admin in specs:
        user = session.exec(select(User).where(User.email == email)).first()
        if not user:
            user = User(
                email=email,
                full_name=name,
                hashed_password=get_password_hash(password),
                is_admin=is_admin,
            )
            session.add(user)
            session.flush()
        else:
            user.full_name = user.full_name or name
            user.is_admin = is_admin
            if not user.hashed_password:
                user.hashed_password = get_password_hash(password)
            session.add(user)
        users[email] = user
    session.commit()

    owner = users["owner@ticketly.demo"]
    theatre = session.exec(
        select(Theatre).where(Theatre.name == "PVR Orion Mall", Theatre.city == "Bengaluru")
    ).first()
    if theatre:
        profile = session.exec(select(TheatreProfile).where(TheatreProfile.theatre_id == theatre.id)).first()
        if not profile:
            profile = TheatreProfile(
                theatre_id=theatre.id,
                owner_user_id=owner.id,
                approval_status="APPROVED",
                amenities='["Parking","Food","Recliners"]',
                supported_formats='["2D","3D","IMAX"]',
            )
            session.add(profile)
        else:
            profile.owner_user_id = owner.id
            profile.approval_status = "APPROVED"
            session.add(profile)
        role = session.exec(
            select(UserRole).where(UserRole.user_id == owner.id, UserRole.role == "THEATRE_OWNER")
        ).first()
        if not role:
            session.add(
                UserRole(user_id=owner.id, role="THEATRE_OWNER", scope_type="THEATRE", scope_id=theatre.id)
            )

    pending = session.exec(select(Theatre).where(Theatre.name == "INOX Nariman Point", Theatre.city == "Mumbai")).first()
    if pending:
        pending_profile = session.exec(select(TheatreProfile).where(TheatreProfile.theatre_id == pending.id)).first()
        if not pending_profile:
            session.add(
                TheatreProfile(
                    theatre_id=pending.id,
                    approval_status="PENDING",
                    amenities="[]",
                    supported_formats='["2D"]',
                )
            )
    session.commit()
