# EASY PARK — Find. Book. Park.

A mobile-responsive parking marketplace built with FastAPI, SQLite, HTML/CSS/JavaScript, Leaflet and OpenStreetMap.

## Run on Windows

```powershell
cd parking-app
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python server.py
```

Open:
- EASY PARK landing/admin portal: http://localhost:5000/
- Driver app: http://localhost:5000/driver/
- Parking owner app: http://localhost:5000/host/
- Interactive API docs: http://localhost:5000/docs
- Health: http://localhost:5000/api/health

## Default administrator

On a fresh database only, the app creates `admin@parkingapp.com` / `admin123`. Change these before deployment with `ADMIN_EMAIL` and `ADMIN_PASSWORD`. Set a persistent random `JWT_SECRET` in production. Existing databases/users/bookings are preserved.

## Maps and external services

- Leaflet 1.9.4 renders the interactive map.
- OpenStreetMap provides map tiles (visible attribution is included).
- Browser Geolocation API obtains the driver's position only after browser permission.
- Nominatim provides owner address search and reverse geocoding. Use a descriptive User-Agent through a backend proxy for production, cache results, and obey its usage policy/rate limits; the browser integration is intended for low-volume demonstration use.
- OSRM public demo routing draws a road route and estimates distance/time. It is not live traffic or turn-by-turn navigation. The app also opens Google Maps directions as an optional external navigation handoff.
- No Google Maps API key or paid map API is required.

Public OSM/Nominatim/OSRM endpoints are shared community services and are not an SLA-backed production dependency. For commercial scale, configure self-hosted or contracted providers.

## Geospatial API

- `GET /api/parking/map?q=...` returns active listings with coordinates.
- `GET /api/parking/nearby?latitude=11.01&longitude=76.95&radius_km=10` returns nearby coordinate-enabled listings sorted by Haversine distance.
- Existing `/api/spots`, `/api/spots/{id}`, `/api/spots/mine`, `POST /api/spots`, `PUT /api/spots/{id}` and booking routes remain available. Spot create/update supports `latitude`, `longitude`, `parking_type`, `total_slots`, `available_slots`, and `vehicle_type`.

## Database migration

Startup performs additive SQLite migrations for latitude, longitude, parking type, slot counts and vehicle type. Existing rows are retained; legacy spots remain visible in list search but do not appear as map markers until an owner edits them and selects coordinates.

## Tests

```powershell
python -m pytest -q
```

## Notes

Bookings retain the original PENDING → CONFIRMED/CANCELLED workflow and overlap protection. Listing ownership checks remain enforced. Route estimates are approximate; availability counts are listing metadata and are not yet a per-time-slot inventory engine.
