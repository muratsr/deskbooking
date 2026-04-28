from __future__ import annotations

import calendar
import csv
from datetime import date, datetime
from io import StringIO

from fastapi import Depends, FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

from app.auth import get_current_user, hash_password, require_admin, verify_password
from app.config import settings
from app.db import Base, engine, get_db
from app.models import AuditLog, Booking, Room, User
from app.services import (
    calendar_booked_dates,
    cancel_booking,
    create_booking,
    daily_room_occupancy,
    month_working_days,
    monthly_onsite_percentage,
    monthly_presence_table,
    occupancy_heatmap,
    room_remaining_capacity,
)

Base.metadata.create_all(bind=engine)

app = FastAPI(title=settings.app_name)
app.add_middleware(SessionMiddleware, secret_key=settings.secret_key)
app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")


def redirect(path: str) -> RedirectResponse:
    return RedirectResponse(path, status_code=303)


@app.get("/", response_class=HTMLResponse)
def root(request: Request):
    if request.session.get("user_id"):
        return redirect("/dashboard")
    return redirect("/login")


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request, "error": None})


@app.post("/login", response_class=HTMLResponse)
def login(request: Request, username: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == username, User.is_active.is_(True)).first()
    if not user or not verify_password(password, user.password_hash):
        return templates.TemplateResponse("login.html", {"request": request, "error": "Invalid credentials"})
    request.session["user_id"] = user.id
    return redirect("/dashboard")


@app.post("/logout")
def logout(request: Request):
    request.session.clear()
    return redirect("/login")


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    today = date.today()
    month = today.month
    year = today.year
    upcoming = db.query(Booking).filter(Booking.user_id == user.id, Booking.status == "active", Booking.booking_date >= today).order_by(Booking.booking_date.asc()).all()
    past = db.query(Booking).filter(Booking.user_id == user.id, Booking.status == "active", Booking.booking_date < today).order_by(Booking.booking_date.desc()).limit(20).all()
    onsite_percentage = monthly_onsite_percentage(db, user.id, year, month)
    calendar_days = calendar_booked_dates(db, user.id, year, month)
    heatmap = occupancy_heatmap(db, year, month)

    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "user": user,
        "today": today,
        "upcoming": upcoming,
        "past": past,
        "onsite_percentage": onsite_percentage,
        "calendar_days": calendar_days,
        "heatmap": heatmap,
        "year": year,
        "month": month,
        "month_label": f"{calendar.month_name[month]} {year}",
        "month_last": calendar.monthrange(year, month)[1],
    })


@app.get("/book", response_class=HTMLResponse)
def book_page(request: Request, booking_date: date | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    target = booking_date or date.today()
    rooms = db.query(Room).filter(Room.is_active.is_(True)).order_by(Room.name).all()
    room_data = [{"room": r, "remaining": room_remaining_capacity(db, r.id, target)} for r in rooms]
    return templates.TemplateResponse("book.html", {"request": request, "user": user, "target": target, "room_data": room_data})


@app.post("/book")
def create_booking_route(room_id: int = Form(...), booking_date: date = Form(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        create_booking(db, user, room_id, booking_date)
    except ValueError:
        return redirect(f"/book?booking_date={booking_date.isoformat()}")
    return redirect("/dashboard")


@app.post("/booking/{booking_id}/cancel")
def cancel_own_booking(booking_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        cancel_booking(db, user, booking_id, allow_admin_override=False)
    except ValueError:
        pass
    return redirect("/dashboard")


@app.get("/admin", response_class=HTMLResponse)
def admin_dashboard(
    request: Request,
    target_date: date | None = None,
    year: int | None = None,
    month: int | None = None,
    person: int | None = None,
    room: int | None = None,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    today = date.today()
    target_date = target_date or today
    year = year or today.year
    month = month or today.month

    occupancy = daily_room_occupancy(db, target_date)
    bookings_query = db.query(Booking).filter(Booking.status == "active")
    if person:
        bookings_query = bookings_query.filter(Booking.user_id == person)
    if room:
        bookings_query = bookings_query.filter(Booking.room_id == room)
    bookings = bookings_query.order_by(Booking.booking_date.desc()).limit(200).all()

    monthly_table = monthly_presence_table(db, year, month)
    users = db.query(User).filter(User.is_active.is_(True)).order_by(User.full_name).all()
    rooms = db.query(Room).order_by(Room.name).all()
    total_capacity = sum(r.capacity for r in rooms if r.is_active)
    booked_today = sum(o["booked"] for o in occupancy)

    return templates.TemplateResponse("admin.html", {
        "request": request,
        "admin": admin,
        "target_date": target_date,
        "year": year,
        "month": month,
        "occupancy": occupancy,
        "bookings": bookings,
        "monthly_table": monthly_table,
        "users": users,
        "rooms": rooms,
        "total_capacity": total_capacity,
        "booked_today": booked_today,
    })


@app.post("/admin/booking/{booking_id}/cancel")
def admin_cancel_booking(booking_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    try:
        cancel_booking(db, admin, booking_id, allow_admin_override=True)
    except ValueError:
        pass
    return redirect("/admin")


@app.post("/admin/rooms")
def create_room(name: str = Form(...), capacity: int = Form(...), description: str = Form(""), location: str = Form(""), db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    room = Room(name=name, capacity=capacity, description=description or None, location=location or None, is_active=True)
    db.add(room)
    db.add(AuditLog(actor_user_id=admin.id, action="room_created", target_type="room", details=name))
    db.commit()
    return redirect("/admin")


@app.post("/admin/rooms/{room_id}/update")
def update_room(room_id: int, name: str = Form(...), capacity: int = Form(...), is_active: bool = Form(False), description: str = Form(""), location: str = Form(""), db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    room = db.query(Room).filter(Room.id == room_id).first()
    if room:
        room.name = name
        room.capacity = capacity
        room.is_active = is_active
        room.description = description or None
        room.location = location or None
        db.add(AuditLog(actor_user_id=admin.id, action="room_updated", target_type="room", target_id=room.id, details=name))
        db.commit()
    return redirect("/admin")


@app.post("/admin/rooms/{room_id}/delete")
def delete_room(room_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    room = db.query(Room).filter(Room.id == room_id).first()
    if room:
        db.delete(room)
        db.add(AuditLog(actor_user_id=admin.id, action="room_deleted", target_type="room", target_id=room_id, details=room.name))
        db.commit()
    return redirect("/admin")


@app.get("/admin/export/monthly.csv")
def export_monthly_csv(year: int, month: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(["user_id", "full_name", "username", "onsite_percentage", "month", "year"])
    for row in monthly_presence_table(db, year, month):
        u = row["user"]
        writer.writerow([u.id, u.full_name, u.username, row["onsite_percentage"], month, year])
    return StreamingResponse(iter([output.getvalue()]), media_type="text/csv", headers={"Content-Disposition": f"attachment; filename=monthly_presence_{year}_{month}.csv"})


@app.get("/health")
def healthcheck():
    return {"status": "ok", "timestamp": datetime.utcnow().isoformat()}
