from __future__ import annotations

import calendar
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from sqlalchemy import and_, func
from sqlalchemy.orm import Session

from app.config import settings
from app.models import AuditLog, Booking, Room, User, WaitlistEntry


@dataclass
class HolidayProvider:
    """Pluggable holiday provider (future extension)."""

    def is_holiday(self, dt: date) -> bool:
        return False


holiday_provider = HolidayProvider()


def is_working_day(dt: date) -> bool:
    return dt.weekday() < 5 and not holiday_provider.is_holiday(dt)


def month_working_days(year: int, month: int) -> list[date]:
    _, last = calendar.monthrange(year, month)
    days = [date(year, month, d) for d in range(1, last + 1)]
    return [d for d in days if is_working_day(d)]


def monthly_onsite_percentage(db: Session, user_id: int, year: int, month: int) -> float:
    working_days = month_working_days(year, month)
    if not working_days:
        return 0.0
    start = date(year, month, 1)
    _, last = calendar.monthrange(year, month)
    end = date(year, month, last)
    booked_days = (
        db.query(func.count(Booking.id))
        .filter(
            Booking.user_id == user_id,
            Booking.status == "active",
            Booking.booking_date >= start,
            Booking.booking_date <= end,
        )
        .scalar()
    )
    return round((booked_days / len(working_days)) * 100, 2)


def cutoff_passed(target_date: date) -> bool:
    now = datetime.now(ZoneInfo(settings.timezone))
    cutoff_dt = datetime.combine(target_date, time(settings.booking_cutoff_hour_local, 0), tzinfo=ZoneInfo(settings.timezone))
    return now >= cutoff_dt


def room_remaining_capacity(db: Session, room_id: int, booking_date: date) -> int:
    room = db.query(Room).filter(Room.id == room_id, Room.is_active.is_(True)).first()
    if not room:
        return 0
    booked = (
        db.query(func.count(Booking.id))
        .filter(Booking.room_id == room_id, Booking.booking_date == booking_date, Booking.status == "active")
        .scalar()
    )
    return room.capacity - booked


def create_booking(db: Session, user: User, room_id: int, booking_date: date, allow_override: bool = False) -> Booking:
    if not allow_override and cutoff_passed(booking_date):
        raise ValueError("Booking cutoff has passed")

    room = db.query(Room).filter(Room.id == room_id, Room.is_active.is_(True)).first()
    if not room:
        raise ValueError("Room not found or inactive")

    duplicate = db.query(Booking).filter(
        Booking.user_id == user.id,
        Booking.booking_date == booking_date,
        Booking.status == "active",
    ).first()
    if duplicate:
        raise ValueError("You already have a booking for this day")

    remaining = room_remaining_capacity(db, room_id, booking_date)
    if remaining <= 0:
        wait = WaitlistEntry(user_id=user.id, room_id=room_id, booking_date=booking_date)
        db.add(wait)
        db.add(AuditLog(actor_user_id=user.id, action="waitlisted", target_type="room_day", target_id=room_id, details=str(booking_date)))
        db.commit()
        raise ValueError("Room is full; you have been added to waiting list")

    booking = Booking(user_id=user.id, room_id=room_id, booking_date=booking_date, status="active")
    db.add(booking)
    db.add(AuditLog(actor_user_id=user.id, action="booking_created", target_type="booking", details=str(booking_date)))
    db.commit()
    db.refresh(booking)
    return booking


def cancel_booking(db: Session, actor: User, booking_id: int, allow_admin_override: bool = False) -> None:
    booking = db.query(Booking).filter(Booking.id == booking_id, Booking.status == "active").first()
    if not booking:
        raise ValueError("Booking not found")

    owner_or_admin = booking.user_id == actor.id or (allow_admin_override and actor.role == "admin")
    if not owner_or_admin:
        raise ValueError("Not allowed")

    if booking.user_id == actor.id and not allow_admin_override and cutoff_passed(booking.booking_date):
        raise ValueError("Cancellation cutoff has passed")

    booking.status = "cancelled"
    db.add(AuditLog(actor_user_id=actor.id, action="booking_cancelled", target_type="booking", target_id=booking.id, details=str(booking.booking_date)))
    db.commit()


def daily_room_occupancy(db: Session, target_date: date):
    rows = (
        db.query(Room.id, Room.name, Room.capacity, func.count(Booking.id).label("booked"))
        .outerjoin(
            Booking,
            and_(Booking.room_id == Room.id, Booking.booking_date == target_date, Booking.status == "active"),
        )
        .filter(Room.is_active.is_(True))
        .group_by(Room.id)
        .all()
    )
    return [
        {
            "room_id": r.id,
            "room_name": r.name,
            "capacity": r.capacity,
            "booked": r.booked,
            "free": r.capacity - r.booked,
            "pct": round((r.booked / r.capacity) * 100, 1) if r.capacity else 0,
        }
        for r in rows
    ]


def monthly_presence_table(db: Session, year: int, month: int):
    users = db.query(User).filter(User.role == "user", User.is_active.is_(True)).order_by(User.full_name).all()
    table = []
    for user in users:
        table.append({
            "user": user,
            "onsite_percentage": monthly_onsite_percentage(db, user.id, year, month),
        })
    return table


def calendar_booked_dates(db: Session, user_id: int, year: int, month: int):
    start = date(year, month, 1)
    _, last = calendar.monthrange(year, month)
    end = date(year, month, last)
    rows = db.query(Booking.booking_date).filter(
        Booking.user_id == user_id,
        Booking.status == "active",
        Booking.booking_date >= start,
        Booking.booking_date <= end,
    ).all()
    return {r.booking_date.day for r in rows}


def occupancy_heatmap(db: Session, year: int, month: int):
    start = date(year, month, 1)
    _, last = calendar.monthrange(year, month)
    end = date(year, month, last)
    totals = db.query(func.sum(Room.capacity)).filter(Room.is_active.is_(True)).scalar() or 0
    rows = db.query(Booking.booking_date, func.count(Booking.id)).filter(
        Booking.status == "active",
        Booking.booking_date >= start,
        Booking.booking_date <= end,
    ).group_by(Booking.booking_date).all()
    mapping = defaultdict(int)
    for d, c in rows:
        mapping[d.day] = round((c / totals) * 100, 1) if totals else 0
    return mapping
