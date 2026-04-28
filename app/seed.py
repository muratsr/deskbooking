from __future__ import annotations

import random
from datetime import date, timedelta

from app.auth import hash_password
from app.db import Base, SessionLocal, engine
from app.models import Booking, Room, User


random.seed(42)


def seed():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    if db.query(User).count() > 0:
        print("Seed already applied.")
        return

    admin = User(
        username="admin",
        full_name="System Admin",
        email="admin@example.com",
        password_hash=hash_password("admin123"),
        role="admin",
        is_active=True,
    )
    db.add(admin)

    contractors = []
    for i in range(1, 101):
        contractors.append(
            User(
                username=f"user{i:03d}",
                full_name=f"Contractor {i:03d}",
                email=f"contractor{i:03d}@example.com",
                password_hash=hash_password("password123"),
                role="user",
                is_active=True,
            )
        )
    db.add_all(contractors)

    rooms = [
        Room(name="Atlas", capacity=8, location="1st Floor", description="Near reception", is_active=True),
        Room(name="Borealis", capacity=8, location="1st Floor", description="Window side", is_active=True),
        Room(name="Comet", capacity=10, location="2nd Floor", description="Large room", is_active=True),
        Room(name="Delta", capacity=12, location="2nd Floor", description="Quiet zone", is_active=True),
        Room(name="Echo", capacity=12, location="3rd Floor", description="Project pod", is_active=True),
    ]
    db.add_all(rooms)
    db.commit()

    users = db.query(User).filter(User.role == "user").all()
    rooms = db.query(Room).all()

    start = date.today().replace(day=1) - timedelta(days=75)
    end = date.today() + timedelta(days=45)
    cur = start
    while cur <= end:
        if cur.weekday() < 5:
            selected_users = random.sample(users, k=random.randint(20, 40))
            room_slots = {r.id: r.capacity for r in rooms}
            for u in selected_users:
                options = [rid for rid, cap in room_slots.items() if cap > 0]
                if not options:
                    break
                rid = random.choice(options)
                room_slots[rid] -= 1
                db.add(Booking(user_id=u.id, room_id=rid, booking_date=cur, status="active"))
        cur += timedelta(days=1)

    db.commit()
    db.close()
    print("Seed completed. admin/admin123 or user001/password123")


if __name__ == "__main__":
    seed()
