from datetime import date

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth import hash_password
from app.db import Base
from app.models import Booking, Room, User
from app.services import create_booking, month_working_days, monthly_onsite_percentage


def setup_db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    TestingSession = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)
    return TestingSession()


def test_prevent_duplicate_same_day_booking():
    db = setup_db()
    user = User(username="u1", full_name="U One", email="u1@example.com", password_hash=hash_password("x"), role="user")
    room = Room(name="R1", capacity=2, is_active=True)
    db.add_all([user, room])
    db.commit()

    create_booking(db, user, room.id, date(2026, 4, 1), allow_override=True)

    try:
        create_booking(db, user, room.id, date(2026, 4, 1), allow_override=True)
        assert False, "Expected duplicate booking error"
    except ValueError as e:
        assert "already have a booking" in str(e)


def test_prevent_overbooking_room_capacity():
    db = setup_db()
    room = Room(name="R1", capacity=1, is_active=True)
    u1 = User(username="u1", full_name="U1", email="u1@example.com", password_hash=hash_password("x"), role="user")
    u2 = User(username="u2", full_name="U2", email="u2@example.com", password_hash=hash_password("x"), role="user")
    db.add_all([room, u1, u2])
    db.commit()

    create_booking(db, u1, room.id, date(2026, 4, 2), allow_override=True)
    try:
        create_booking(db, u2, room.id, date(2026, 4, 2), allow_override=True)
        assert False, "Expected room full error"
    except ValueError as e:
        assert "Room is full" in str(e)


def test_monthly_percentage_formula_weekdays_only():
    db = setup_db()
    user = User(username="u1", full_name="U1", email="u1@example.com", password_hash=hash_password("x"), role="user")
    room = Room(name="R1", capacity=5, is_active=True)
    db.add_all([user, room])
    db.commit()

    # April 2026 has 22 weekdays. Book 11 = 50%
    weekdays = month_working_days(2026, 4)
    for d in weekdays[:11]:
        db.add(Booking(user_id=user.id, room_id=room.id, booking_date=d, status="active"))
    db.commit()

    pct = monthly_onsite_percentage(db, user.id, 2026, 4)
    assert pct == 50.0
