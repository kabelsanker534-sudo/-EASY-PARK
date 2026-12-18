"""Parking Booking App - FastAPI backend (Python port of the Express + Prisma design).

Roles:           HOST, RENTER, ADMIN
Booking status:  PENDING, CONFIRMED, CANCELLED
API prefix:      /api   (default port 5000, same as the original frontend api.js)
"""
import hashlib
import hmac
import os
import secrets
import sqlite3
import time
import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
from contextlib import contextmanager
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Optional

import jwt
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field, field_validator

BASE_DIR = Path(__file__).parent
DB_PATH = os.environ.get("DB_PATH", str(BASE_DIR / "parking.db"))
def _load_secret() -> str:
    """Use JWT_SECRET if set; otherwise generate one once and keep it next to the database."""
    env = os.environ.get("JWT_SECRET")
    if env:
        return env
    path = Path(DB_PATH).with_name(".jwt_secret")
    if path.exists():
        return path.read_text().strip()
    secret = secrets.token_hex(32)
    path.write_text(secret)
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return secret


JWT_SECRET = _load_secret()
JWT_TTL_SECONDS = 60 * 60 * 24 * 7
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@parkingapp.com")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")


# ---------- enums (mirror schema.prisma) ----------
class Role(str, Enum):
    HOST = "HOST"
    RENTER = "RENTER"
    ADMIN = "ADMIN"


class BookingStatus(str, Enum):
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"


# ---------- database ----------
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('HOST','RENTER','ADMIN')),
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS spots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    host_id INTEGER NOT NULL REFERENCES users(id),
    title TEXT NOT NULL,
    address TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    price_per_hour REAL NOT NULL CHECK (price_per_hour > 0),
    latitude REAL,
    longitude REAL,
    parking_type TEXT NOT NULL DEFAULT 'OPEN',
    total_slots INTEGER NOT NULL DEFAULT 1,
    available_slots INTEGER NOT NULL DEFAULT 1,
    vehicle_type TEXT NOT NULL DEFAULT 'Car/Bike',
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    spot_id INTEGER NOT NULL REFERENCES spots(id),
    renter_id INTEGER NOT NULL REFERENCES users(id),
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    total_price REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING','CONFIRMED','CANCELLED')),
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_bookings_spot ON bookings(spot_id, start_time, end_time);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def hash_password(password: str, salt: Optional[str] = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200_000).hex()
    return f"{salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    salt, _ = stored.split("$", 1)
    return hmac.compare_digest(hash_password(password, salt), stored)


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(SCHEMA)
        # Additive migration for databases created by earlier EASY PARK/parking-app versions.
        existing = {r["name"] for r in conn.execute("PRAGMA table_info(spots)").fetchall()}
        migrations = {
            "latitude": "ALTER TABLE spots ADD COLUMN latitude REAL",
            "longitude": "ALTER TABLE spots ADD COLUMN longitude REAL",
            "parking_type": "ALTER TABLE spots ADD COLUMN parking_type TEXT NOT NULL DEFAULT 'OPEN'",
            "total_slots": "ALTER TABLE spots ADD COLUMN total_slots INTEGER NOT NULL DEFAULT 1",
            "available_slots": "ALTER TABLE spots ADD COLUMN available_slots INTEGER NOT NULL DEFAULT 1",
            "vehicle_type": "ALTER TABLE spots ADD COLUMN vehicle_type TEXT NOT NULL DEFAULT 'Car/Bike'",
        }
        for column, statement in migrations.items():
            if column not in existing:
                conn.execute(statement)
        row = conn.execute("SELECT id FROM users WHERE role='ADMIN' LIMIT 1").fetchone()
        if not row:
            conn.execute(
                "INSERT INTO users (name, email, password_hash, role, created_at) VALUES (?,?,?,?,?)",
                ("Admin", ADMIN_EMAIL, hash_password(ADMIN_PASSWORD), "ADMIN", now_iso()),
            )


# ---------- auth ----------
bearer = HTTPBearer(auto_error=False)


def make_token(user_id: int, role: str) -> str:
    payload = {"sub": str(user_id), "role": role, "exp": int(time.time()) + JWT_TTL_SECONDS}
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")


def current_user(creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer)) -> dict:
    if not creds:
        raise HTTPException(401, "Authentication required")
    try:
        data = jwt.decode(creds.credentials, JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Invalid or expired token")
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE id=?", (int(data["sub"]),)).fetchone()
    if not row:
        raise HTTPException(401, "User no longer exists")
    return dict(row)


def require_roles(*roles: Role):
    allowed = {r.value for r in roles}

    def dep(user: dict = Depends(current_user)) -> dict:
        if user["role"] not in allowed:
            raise HTTPException(403, "You do not have permission to do that")
        return user

    return dep


def public_user(u: dict) -> dict:
    return {"id": u["id"], "name": u["name"], "email": u["email"], "role": u["role"]}


# ---------- schemas ----------
class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    role: Role = Role.RENTER

    @field_validator("role")
    @classmethod
    def no_self_admin(cls, v):
        if v == Role.ADMIN:
            raise ValueError("Cannot self-register as ADMIN")
        return v


class LoginIn(BaseModel):
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class SpotIn(BaseModel):
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    parking_type: str = Field(default="OPEN", max_length=40)
    total_slots: int = Field(default=1, ge=1, le=10000)
    available_slots: int = Field(default=1, ge=0, le=10000)
    vehicle_type: str = Field(default="Car/Bike", max_length=40)
    title: str = Field(min_length=1, max_length=120)
    address: str = Field(min_length=1, max_length=250)
    description: str = Field(default="", max_length=1000)
    price_per_hour: float = Field(gt=0, le=100000)


class SpotUpdate(BaseModel):
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    parking_type: Optional[str] = Field(default=None, max_length=40)
    total_slots: Optional[int] = Field(default=None, ge=1, le=10000)
    available_slots: Optional[int] = Field(default=None, ge=0, le=10000)
    vehicle_type: Optional[str] = Field(default=None, max_length=40)
    title: Optional[str] = Field(default=None, min_length=1, max_length=120)
    address: Optional[str] = Field(default=None, min_length=1, max_length=250)
    description: Optional[str] = Field(default=None, max_length=1000)
    price_per_hour: Optional[float] = Field(default=None, gt=0, le=100000)
    active: Optional[bool] = None


class BookingIn(BaseModel):
    spot_id: int
    start_time: datetime
    end_time: datetime


class StatusIn(BaseModel):
    status: BookingStatus


def to_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def spot_out(row) -> dict:
    d = dict(row)
    d["active"] = bool(d["active"])
    return d


def booking_out(row) -> dict:
    return dict(row)


# ---------- routes ----------
api = APIRouter(prefix="/api")

def haversine_km(lat1, lon1, lat2, lon2):
    from math import radians, sin, cos, asin, sqrt
    dlat, dlon = radians(lat2-lat1), radians(lon2-lon1)
    h = sin(dlat/2)**2 + cos(radians(lat1))*cos(radians(lat2))*sin(dlon/2)**2
    return 6371.0088 * 2 * asin(sqrt(h))


@api.get("/parking/map")
def parking_map(q: Optional[str] = Query(default=None, max_length=100)):
    sql = ("SELECT s.*,u.name AS host_name FROM spots s JOIN users u ON u.id=s.host_id "
           "WHERE s.active=1 AND s.latitude IS NOT NULL AND s.longitude IS NOT NULL")
    params = []
    if q:
        sql += " AND (s.title LIKE ? OR s.address LIKE ?)"
        params = [f"%{q}%", f"%{q}%"]
    with get_conn() as conn:
        rows = conn.execute(sql + " ORDER BY s.id DESC", params).fetchall()
    return [spot_out(row) for row in rows]


@api.get("/parking/nearby")
def nearby_parking(latitude: float = Query(ge=-90, le=90),
                   longitude: float = Query(ge=-180, le=180),
                   radius_km: float = Query(default=10, gt=0, le=100)):
    found = []
    for item in parking_map(q=None):
        distance = haversine_km(latitude, longitude, item["latitude"], item["longitude"])
        if distance <= radius_km:
            item["distance_km"] = round(distance, 2)
            found.append(item)
    return sorted(found, key=lambda item: item["distance_km"])




@api.get("/geocode/search")
def geocode_search(q: str = Query(min_length=2, max_length=200)):
    """Server-side Nominatim proxy avoids browser CORS issues and identifies the app."""
    params = urlencode({"format": "jsonv2", "limit": 5, "addressdetails": 1, "q": q})
    request = Request(
        f"https://nominatim.openstreetmap.org/search?{params}",
        headers={"User-Agent": "EASYPARK/1.0 (local parking marketplace)", "Accept": "application/json"},
    )
    try:
        with urlopen(request, timeout=10) as response:
            data = json.loads(response.read().decode("utf-8"))
        return [{"lat": item["lat"], "lon": item["lon"], "display_name": item.get("display_name", "")} for item in data]
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        raise HTTPException(502, "Address search provider is temporarily unavailable. You can still select the location directly on the map.") from exc


@api.get("/geocode/reverse")
def geocode_reverse(latitude: float = Query(ge=-90, le=90), longitude: float = Query(ge=-180, le=180)):
    params = urlencode({"format": "jsonv2", "lat": latitude, "lon": longitude})
    request = Request(
        f"https://nominatim.openstreetmap.org/reverse?{params}",
        headers={"User-Agent": "EASYPARK/1.0 (local parking marketplace)", "Accept": "application/json"},
    )
    try:
        with urlopen(request, timeout=10) as response:
            data = json.loads(response.read().decode("utf-8"))
        return {"display_name": data.get("display_name", "")}
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        raise HTTPException(502, "Address lookup provider is temporarily unavailable.") from exc


@api.get("/health")
def health():
    return {"status": "ok"}


# auth
@api.post("/auth/register", status_code=201)
def register(body: RegisterIn):
    with get_conn() as conn:
        if conn.execute("SELECT 1 FROM users WHERE email=?", (body.email.lower(),)).fetchone():
            raise HTTPException(409, "Email already registered")
        cur = conn.execute(
            "INSERT INTO users (name, email, password_hash, role, created_at) VALUES (?,?,?,?,?)",
            (body.name.strip(), body.email.lower(), hash_password(body.password), body.role.value, now_iso()),
        )
        user = dict(conn.execute("SELECT * FROM users WHERE id=?", (cur.lastrowid,)).fetchone())
    return {"token": make_token(user["id"], user["role"]), "user": public_user(user)}


@api.post("/auth/login")
def login(body: LoginIn):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE email=?", (body.email.lower(),)).fetchone()
    if not row or not verify_password(body.password, row["password_hash"]):
        raise HTTPException(401, "Invalid email or password")
    user = dict(row)
    return {"token": make_token(user["id"], user["role"]), "user": public_user(user)}


@api.get("/auth/me")
def me(user: dict = Depends(current_user)):
    return public_user(user)


# spots
@api.get("/spots")
def list_spots(q: Optional[str] = Query(default=None, max_length=100)):
    sql = (
        "SELECT s.*, u.name AS host_name FROM spots s JOIN users u ON u.id=s.host_id "
        "WHERE s.active=1"
    )
    params: list = []
    if q:
        sql += " AND (s.title LIKE ? OR s.address LIKE ?)"
        params += [f"%{q}%", f"%{q}%"]
    sql += " ORDER BY s.id DESC"
    with get_conn() as conn:
        return [spot_out(r) for r in conn.execute(sql, params).fetchall()]


@api.get("/spots/mine")
def my_spots(user: dict = Depends(require_roles(Role.HOST))):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT s.*, u.name AS host_name FROM spots s JOIN users u ON u.id=s.host_id "
            "WHERE s.host_id=? ORDER BY s.id DESC",
            (user["id"],),
        ).fetchall()
    return [spot_out(r) for r in rows]


@api.get("/spots/{spot_id}")
def get_spot(spot_id: int):
    with get_conn() as conn:
        row = conn.execute(
            "SELECT s.*, u.name AS host_name FROM spots s JOIN users u ON u.id=s.host_id WHERE s.id=?",
            (spot_id,),
        ).fetchone()
    if not row:
        raise HTTPException(404, "Spot not found")
    return spot_out(row)


@api.post("/spots", status_code=201)
def create_spot(body: SpotIn, user: dict = Depends(require_roles(Role.HOST))):
    with get_conn() as conn:
        cur = conn.execute(
            """INSERT INTO spots
            (host_id,title,address,description,price_per_hour,latitude,longitude,parking_type,total_slots,available_slots,vehicle_type,created_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (user["id"], body.title.strip(), body.address.strip(), body.description, body.price_per_hour,
             body.latitude, body.longitude, body.parking_type, body.total_slots,
             min(body.available_slots, body.total_slots), body.vehicle_type, now_iso()),
        )
        row = conn.execute("SELECT * FROM spots WHERE id=?", (cur.lastrowid,)).fetchone()
    return spot_out(row)


def _own_spot_or_404(conn, spot_id: int, user: dict):
    row = conn.execute("SELECT * FROM spots WHERE id=?", (spot_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Spot not found")
    if user["role"] != Role.ADMIN.value and row["host_id"] != user["id"]:
        raise HTTPException(403, "Not your spot")
    return row


@api.put("/spots/{spot_id}")
def update_spot(spot_id: int, body: SpotUpdate, user: dict = Depends(require_roles(Role.HOST, Role.ADMIN))):
    changes = body.model_dump(exclude_none=True)
    with get_conn() as conn:
        _own_spot_or_404(conn, spot_id, user)
        if changes:
            if "active" in changes:
                changes["active"] = int(changes["active"])
            sets = ", ".join(f"{k}=?" for k in changes)
            conn.execute(f"UPDATE spots SET {sets} WHERE id=?", [*changes.values(), spot_id])
        row = conn.execute("SELECT * FROM spots WHERE id=?", (spot_id,)).fetchone()
    return spot_out(row)


@api.delete("/spots/{spot_id}", status_code=204)
def delete_spot(spot_id: int, user: dict = Depends(require_roles(Role.HOST, Role.ADMIN))):
    with get_conn() as conn:
        _own_spot_or_404(conn, spot_id, user)
        active = conn.execute(
            "SELECT 1 FROM bookings WHERE spot_id=? AND status IN ('PENDING','CONFIRMED') AND end_time > ?",
            (spot_id, now_iso()),
        ).fetchone()
        if active:
            raise HTTPException(409, "Spot has upcoming bookings; cancel them first")
        conn.execute("DELETE FROM bookings WHERE spot_id=?", (spot_id,))
        conn.execute("DELETE FROM spots WHERE id=?", (spot_id,))


# bookings
BOOKING_SELECT = (
    "SELECT b.*, s.title AS spot_title, s.address AS spot_address, s.host_id AS host_id, "
    "u.name AS renter_name FROM bookings b "
    "JOIN spots s ON s.id=b.spot_id JOIN users u ON u.id=b.renter_id "
)


@api.post("/bookings", status_code=201)
def create_booking(body: BookingIn, user: dict = Depends(require_roles(Role.RENTER))):
    start, end = to_utc(body.start_time), to_utc(body.end_time)
    if end <= start:
        raise HTTPException(422, "end_time must be after start_time")
    if start < datetime.now(timezone.utc):
        raise HTTPException(422, "start_time must be in the future")
    with get_conn() as conn:
        # take the write lock first so two concurrent bookings cannot both pass the overlap check
        conn.execute("BEGIN IMMEDIATE")
        spot = conn.execute("SELECT * FROM spots WHERE id=? AND active=1", (body.spot_id,)).fetchone()
        if not spot:
            raise HTTPException(404, "Spot not found or not available")
        if spot["host_id"] == user["id"]:
            raise HTTPException(400, "You cannot book your own spot")
        clash = conn.execute(
            "SELECT 1 FROM bookings WHERE spot_id=? AND status IN ('PENDING','CONFIRMED') "
            "AND start_time < ? AND end_time > ?",
            (body.spot_id, end.isoformat(), start.isoformat()),
        ).fetchone()
        if clash:
            raise HTTPException(409, "Spot is already booked for that time")
        hours = (end - start).total_seconds() / 3600
        total = round(hours * spot["price_per_hour"], 2)
        cur = conn.execute(
            "INSERT INTO bookings (spot_id, renter_id, start_time, end_time, total_price, status, created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (body.spot_id, user["id"], start.isoformat(), end.isoformat(), total, "PENDING", now_iso()),
        )
        row = conn.execute(BOOKING_SELECT + "WHERE b.id=?", (cur.lastrowid,)).fetchone()
    return booking_out(row)


@api.get("/bookings/mine")
def my_bookings(user: dict = Depends(require_roles(Role.RENTER))):
    with get_conn() as conn:
        rows = conn.execute(BOOKING_SELECT + "WHERE b.renter_id=? ORDER BY b.start_time DESC", (user["id"],)).fetchall()
    return [booking_out(r) for r in rows]


@api.get("/bookings/host")
def host_bookings(user: dict = Depends(require_roles(Role.HOST))):
    with get_conn() as conn:
        rows = conn.execute(BOOKING_SELECT + "WHERE s.host_id=? ORDER BY b.start_time DESC", (user["id"],)).fetchall()
    return [booking_out(r) for r in rows]


@api.patch("/bookings/{booking_id}/status")
def set_booking_status(booking_id: int, body: StatusIn, user: dict = Depends(current_user)):
    with get_conn() as conn:
        b = conn.execute(BOOKING_SELECT + "WHERE b.id=?", (booking_id,)).fetchone()
        if not b:
            raise HTTPException(404, "Booking not found")
        role = user["role"]
        is_host = b["host_id"] == user["id"]
        is_renter = b["renter_id"] == user["id"]
        if role != Role.ADMIN.value and not (is_host or is_renter):
            raise HTTPException(403, "Not your booking")
        if b["status"] == BookingStatus.CANCELLED.value:
            raise HTTPException(409, "Booking is already cancelled")
        if body.status == BookingStatus.PENDING:
            raise HTTPException(400, "Cannot move a booking back to PENDING")
        if body.status == BookingStatus.CONFIRMED:
            if role != Role.ADMIN.value and not is_host:
                raise HTTPException(403, "Only the host can confirm a booking")
            if b["status"] == BookingStatus.CONFIRMED.value:
                raise HTTPException(409, "Booking is already confirmed")
        conn.execute("UPDATE bookings SET status=? WHERE id=?", (body.status.value, booking_id))
        row = conn.execute(BOOKING_SELECT + "WHERE b.id=?", (booking_id,)).fetchone()
    return booking_out(row)


# admin
@api.get("/admin/users")
def admin_users(user: dict = Depends(require_roles(Role.ADMIN))):
    with get_conn() as conn:
        rows = conn.execute("SELECT id, name, email, role, created_at FROM users ORDER BY id").fetchall()
    return [dict(r) for r in rows]


@api.get("/admin/bookings")
def admin_bookings(user: dict = Depends(require_roles(Role.ADMIN))):
    with get_conn() as conn:
        rows = conn.execute(BOOKING_SELECT + "ORDER BY b.id DESC").fetchall()
    return [booking_out(r) for r in rows]


# ---------- app ----------
def create_app() -> FastAPI:
    init_db()
    app = FastAPI(title="EASY PARK API", description="Find. Book. Park. — GPS-enabled parking marketplace.")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:3000", "http://localhost:5000", "http://127.0.0.1:5000",
            # native wrappers (Capacitor): Android uses http(s)://localhost, iOS uses capacitor://localhost
            "http://localhost", "https://localhost", "capacitor://localhost", "ionic://localhost",
            *[o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()],
        ],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(api)

    static_dir = BASE_DIR / "static"
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

    # the two mobile apps (installable PWAs, also the web roots for the native builds)
    app.mount("/driver", StaticFiles(directory=static_dir / "driver", html=True), name="driver")
    app.mount("/host", StaticFiles(directory=static_dir / "host", html=True), name="host")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(static_dir / "index.html")

    return app


app = create_app()
