# EASY PARK map integration

## Frontend
- Driver map: `static/driver/index.html` + `static/driver/app.js` + `static/driver/style.css`.
- Host location picker: `static/host/index.html` + `static/host/app.js` + `static/host/style.css`.
- Leaflet 1.9.4 with OpenStreetMap tiles; attribution is displayed by Leaflet.
- Driver location is requested on explicit button click. Permission denial is handled without blocking listing search.
- Host can click/drag the marker, search an address with Nominatim, and reverse-geocode a selected point.

## Backend and data
- `spots.latitude` and `spots.longitude` are nullable WGS84 decimal degrees.
- Existing rows are retained by safe additive SQLite migration.
- `GET /api/parking/map` returns active coordinate-backed listings.
- `GET /api/parking/nearby` accepts latitude, longitude and radius_km and sorts using Haversine distance.
- Existing `/api/spots` and booking endpoints remain the canonical CRUD/booking interfaces; they now accept and return geospatial fields.
- Existing role checks ensure only the owning HOST or ADMIN can modify a listing.

## Routing limitations
OSRM's public demo endpoint supplies a road-route geometry and approximate duration/distance. It does not provide live traffic or full turn-by-turn guidance. A Google Maps directions URL is provided as an external navigation handoff.

## Production operations
Public OSM tiles, Nominatim and OSRM are shared services. Follow their current usage policies, cache geocoding, avoid bulk requests, and use self-hosted/contracted services for high-volume commercial use. For production, proxy geocoding through the backend with a descriptive application User-Agent and rate limiting.
