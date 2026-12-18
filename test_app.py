import os
import tempfile
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["JWT_SECRET"] = "test-secret"

import app as appmod  # noqa: E402

client = TestClient(appmod.app)


def reg(name, email, role):
    r = client.post("/api/auth/register", json={"name": name, "email": email, "password": "secret1", "role": role})
    assert r.status_code == 201, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}


def future(hours_from_now, length=2):
    s = datetime.now(timezone.utc) + timedelta(hours=hours_from_now)
    return s.isoformat(), (s + timedelta(hours=length)).isoformat()


@pytest.fixture(scope="module")
def ctx():
    host = reg("Hana", "host@x.com", "HOST")
    renter = reg("Rick", "renter@x.com", "RENTER")
    renter2 = reg("Rita", "renter2@x.com", "RENTER")
    login = client.post("/api/auth/login", json={"email": appmod.ADMIN_EMAIL, "password": appmod.ADMIN_PASSWORD})
    assert login.status_code == 200
    admin = {"Authorization": "Bearer " + login.json()["token"]}
    spot = client.post("/api/spots", headers=host,
                       json={"title": "Garage A", "address": "1 Main St", "price_per_hour": 5}).json()
    return dict(host=host, renter=renter, renter2=renter2, admin=admin, spot=spot)


def test_health():
    assert client.get("/api/health").json() == {"status": "ok"}


def test_ui_served():
    r = client.get("/")
    assert r.status_code == 200 and "EASY PARK" in r.text


def test_register_rules():
    r = client.post("/api/auth/register", json={"name": "A", "email": "a@x.com", "password": "secret1", "role": "ADMIN"})
    assert r.status_code == 422  # cannot self-register as admin
    reg("Dup", "dup@x.com", "RENTER")
    r = client.post("/api/auth/register", json={"name": "Dup", "email": "DUP@x.com", "password": "secret1", "role": "RENTER"})
    assert r.status_code == 409


def test_login_and_me(ctx):
    assert client.post("/api/auth/login", json={"email": "host@x.com", "password": "wrong!!"}).status_code == 401
    me = client.get("/api/auth/me", headers=ctx["host"]).json()
    assert me["role"] == "HOST" and "password_hash" not in me
    assert client.get("/api/auth/me").status_code == 401


def test_role_enforcement(ctx):
    body = {"title": "X", "address": "Y", "price_per_hour": 1}
    assert client.post("/api/spots", headers=ctx["renter"], json=body).status_code == 403
    s, e = future(5)
    r = client.post("/api/bookings", headers=ctx["host"], json={"spot_id": ctx["spot"]["id"], "start_time": s, "end_time": e})
    assert r.status_code == 403
    assert client.get("/api/admin/users", headers=ctx["renter"]).status_code == 403


def test_spot_search_and_get(ctx):
    assert any(s["id"] == ctx["spot"]["id"] for s in client.get("/api/spots?q=garage").json())
    assert client.get("/api/spots?q=zzzz").json() == []
    assert client.get(f"/api/spots/{ctx['spot']['id']}").json()["host_name"] == "Hana"
    assert client.get("/api/spots/9999").status_code == 404


def test_booking_flow(ctx):
    s, e = future(10, 3)
    r = client.post("/api/bookings", headers=ctx["renter"], json={"spot_id": ctx["spot"]["id"], "start_time": s, "end_time": e})
    assert r.status_code == 201, r.text
    b = r.json()
    assert b["status"] == "PENDING" and b["total_price"] == 15.0

    # overlap rejected, adjacent allowed
    assert client.post("/api/bookings", headers=ctx["renter2"],
                       json={"spot_id": ctx["spot"]["id"], "start_time": future(11, 1)[0], "end_time": future(12, 1)[0]}).status_code == 409
    s2, e2 = future(13, 1)
    assert client.post("/api/bookings", headers=ctx["renter2"],
                       json={"spot_id": ctx["spot"]["id"], "start_time": s2, "end_time": e2}).status_code == 201

    # renter cannot confirm; host can; stranger cannot touch
    assert client.patch(f"/api/bookings/{b['id']}/status", headers=ctx["renter"], json={"status": "CONFIRMED"}).status_code == 403
    assert client.patch(f"/api/bookings/{b['id']}/status", headers=ctx["renter2"], json={"status": "CANCELLED"}).status_code == 403
    ok = client.patch(f"/api/bookings/{b['id']}/status", headers=ctx["host"], json={"status": "CONFIRMED"})
    assert ok.status_code == 200 and ok.json()["status"] == "CONFIRMED"

    assert len(client.get("/api/bookings/mine", headers=ctx["renter"]).json()) == 1
    assert len(client.get("/api/bookings/host", headers=ctx["host"]).json()) == 2
    assert len(client.get("/api/admin/bookings", headers=ctx["admin"]).json()) == 2

    # cancel frees the slot
    assert client.patch(f"/api/bookings/{b['id']}/status", headers=ctx["renter"], json={"status": "CANCELLED"}).status_code == 200
    assert client.patch(f"/api/bookings/{b['id']}/status", headers=ctx["renter"], json={"status": "CANCELLED"}).status_code == 409
    assert client.post("/api/bookings", headers=ctx["renter2"],
                       json={"spot_id": ctx["spot"]["id"], "start_time": s, "end_time": e}).status_code == 201


def test_booking_validation(ctx):
    s, e = future(30)
    assert client.post("/api/bookings", headers=ctx["renter"], json={"spot_id": ctx["spot"]["id"], "start_time": e, "end_time": s}).status_code == 422
    past = (datetime.now(timezone.utc) - timedelta(hours=3)).isoformat()
    assert client.post("/api/bookings", headers=ctx["renter"], json={"spot_id": ctx["spot"]["id"], "start_time": past, "end_time": s}).status_code == 422
    assert client.post("/api/bookings", headers=ctx["renter"], json={"spot_id": 9999, "start_time": s, "end_time": e}).status_code == 404


def test_spot_ownership_and_delete(ctx):
    other_host = reg("Oscar", "oscar@x.com", "HOST")
    sid = ctx["spot"]["id"]
    assert client.put(f"/api/spots/{sid}", headers=other_host, json={"title": "Hacked"}).status_code == 403
    assert client.put(f"/api/spots/{sid}", headers=ctx["host"], json={"price_per_hour": 6}).json()["price_per_hour"] == 6
    # hidden spots disappear from the public list
    client.put(f"/api/spots/{sid}", headers=ctx["host"], json={"active": False})
    assert all(s["id"] != sid for s in client.get("/api/spots").json())
    client.put(f"/api/spots/{sid}", headers=ctx["host"], json={"active": True})
    # upcoming bookings block deletion
    assert client.delete(f"/api/spots/{sid}", headers=ctx["host"]).status_code == 409
    fresh = client.post("/api/spots", headers=ctx["host"], json={"title": "Tmp", "address": "Z", "price_per_hour": 2}).json()
    assert client.delete(f"/api/spots/{fresh['id']}", headers=ctx["host"]).status_code == 204
    assert client.get(f"/api/spots/{fresh['id']}").status_code == 404


def test_admin_users(ctx):
    users = client.get("/api/admin/users", headers=ctx["admin"]).json()
    assert {u["role"] for u in users} >= {"ADMIN", "HOST", "RENTER"}
    assert all("password_hash" not in u for u in users)


def test_mobile_apps_served():
    for name in ("driver", "host"):
        assert client.get(f"/{name}/").status_code == 200
        for f in ("app.js", "core.js", "config.js", "style.css", "sw.js", "icon-192.png", "icon-512.png"):
            assert client.get(f"/{name}/{f}").status_code == 200, (name, f)
        m = client.get(f"/{name}/manifest.webmanifest").json()
        assert m["display"] == "standalone" and len(m["icons"]) == 2
    assert "Driver" in client.get("/driver/").text and "Host" in client.get("/host/").text


def test_each_app_role_is_enforced_by_api(ctx):
    # the Driver app registers RENTER, the Host app registers HOST; the API keeps them apart
    assert client.get("/api/bookings/mine", headers=ctx["host"]).status_code == 403
    assert client.get("/api/spots/mine", headers=ctx["renter"]).status_code == 403


def test_geospatial_listing_and_nearby(ctx):
    created = client.post("/api/spots", headers=ctx["host"], json={
        "title": "Map Garage", "address": "Coimbatore", "price_per_hour": 25,
        "latitude": 11.0168, "longitude": 76.9558, "parking_type": "COVERED",
        "total_slots": 4, "available_slots": 3, "vehicle_type": "Car"
    })
    assert created.status_code == 201, created.text
    item = created.json()
    assert item["latitude"] == 11.0168 and item["available_slots"] == 3
    assert any(s["id"] == item["id"] for s in client.get("/api/parking/map").json())
    nearby = client.get("/api/parking/nearby?latitude=11.0169&longitude=76.9559&radius_km=2")
    assert nearby.status_code == 200
    assert nearby.json()[0]["id"] == item["id"]
    assert nearby.json()[0]["distance_km"] < 1


def test_legacy_database_migration_preserves_spots():
    legacy_path = os.path.join(tempfile.mkdtemp(), "legacy.db")
    import sqlite3
    db = sqlite3.connect(legacy_path)
    db.executescript("""
      CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,email TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,role TEXT NOT NULL,created_at TEXT NOT NULL);
      CREATE TABLE spots (id INTEGER PRIMARY KEY AUTOINCREMENT,host_id INTEGER NOT NULL,title TEXT NOT NULL,
        address TEXT NOT NULL,description TEXT NOT NULL DEFAULT '',price_per_hour REAL NOT NULL,
        active INTEGER NOT NULL DEFAULT 1,created_at TEXT NOT NULL);
      CREATE TABLE bookings (id INTEGER PRIMARY KEY AUTOINCREMENT,spot_id INTEGER NOT NULL,renter_id INTEGER NOT NULL,
        start_time TEXT NOT NULL,end_time TEXT NOT NULL,total_price REAL NOT NULL,status TEXT NOT NULL DEFAULT 'PENDING',
        created_at TEXT NOT NULL);
      INSERT INTO users VALUES (1,'Legacy Host','legacy@example.com','salt$hash','HOST','2025-01-01');
      INSERT INTO spots (id,host_id,title,address,description,price_per_hour,active,created_at)
        VALUES (7,1,'Legacy Garage','Old address','kept',10,1,'2025-01-01');
    """)
    db.commit(); db.close()
    original = appmod.DB_PATH
    try:
        appmod.DB_PATH = legacy_path
        appmod.init_db()
        with sqlite3.connect(legacy_path) as migrated:
            cols = {r[1] for r in migrated.execute("PRAGMA table_info(spots)")}
            row = migrated.execute("SELECT title,address,latitude,total_slots,available_slots FROM spots WHERE id=7").fetchone()
        assert {"latitude","longitude","parking_type","total_slots","available_slots","vehicle_type"} <= cols
        assert row == ("Legacy Garage","Old address",None,1,1)
    finally:
        appmod.DB_PATH = original
