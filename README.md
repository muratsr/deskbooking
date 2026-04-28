# Desk Booking Web Application

A full-stack desk booking system for contractors and admins.

## Stack
- **Backend**: FastAPI + SQLAlchemy
- **Frontend**: Server-rendered Jinja2 templates + Bootstrap
- **DB**: SQLite (portable dev default)
- **Auth**: Session-based login with hashed passwords

## Features implemented
- Authentication + role-based access (`user`, `admin`)
- Room model with capacity, location/description, active flag
- Booking flow with:
  - one booking per user/day
  - room capacity guard
  - cutoff time enforcement (configurable)
  - cancellation
- Waiting list placeholder when room is full
- User dashboard:
  - upcoming/past bookings
  - monthly onsite percentage
  - calendar overview + occupancy heatmap
- Admin dashboard:
  - occupancy per room/day
  - bookings listing and admin cancellation override
  - room CRUD
  - total office capacity vs booked desks
  - monthly presence table per person
  - CSV export for monthly report
- Audit log table + event logging hooks
- Timezone-aware cut-off evaluation
- Tests for booking constraints + monthly percentage formula
- Seed data:
  - 1 admin
  - 100 contractors
  - 5 rooms, total 50 seats
  - example bookings across multiple months

## Architecture overview
- `app/main.py`: Routes and UI endpoints.
- `app/models.py`: Relational schema + constraints.
- `app/services.py`: Booking and analytics business logic.
- `app/auth.py`: Authentication and role guards.
- `app/seed.py`: Demo data generation.
- `app/tests/test_services.py`: Business rule tests.

This separation keeps rules centralized in services and constraints enforced at DB level.

## Data model
- `users`: identity, role, active flag
- `rooms`: capacity + metadata + active flag
- `bookings`: user-room-date with unique(user, date)
- `waitlist_entries`: waitlist support for full rooms
- `audit_logs`: history of key actions

## Monthly onsite percentage
`onsite_percentage = booked_working_days / total_working_days * 100`

- Working days are Mon-Fri.
- Holidays are abstracted behind a pluggable `HolidayProvider` (default: none).

## Setup
```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
python -m app.seed
uvicorn app.main:app --reload
```

Open: `http://127.0.0.1:8000`

### Demo credentials
- Admin: `admin` / `admin123`
- User: `user001` / `password123`

## Run tests
```bash
pytest
```

## Configuration (environment variables)
- `DESKBOOKING_SECRET_KEY`
- `DESKBOOKING_TIMEZONE` (default `UTC`)
- `DESKBOOKING_BOOKING_CUTOFF_HOUR_LOCAL` (default `8`)
- `DESKBOOKING_DATABASE_URL` (default `sqlite:///./deskbooking.db`)

## Assumptions
- CSV export is used for Excel compatibility in MVP.
- Holidays are not yet configured in UI, only designed for extension.
- For room deletion with historical bookings, app assumes SQLite default behavior in this MVP.

## Future improvements
- XLSX export endpoint.
- Visual monthly calendar and richer charts.
- Email/Slack notification provider.
- API tokens/OAuth SSO.
- Holiday admin UI + region calendars.
