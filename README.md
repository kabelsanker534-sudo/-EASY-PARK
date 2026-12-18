# 🚗 EASY PARK – Find. Book. Park.

### GPS-Enabled Smart Parking Marketplace

EASY PARK is a smart parking marketplace designed to connect drivers looking for parking spaces with parking owners offering available spaces for rent.

The platform provides interactive maps, GPS-based parking discovery, location search, distance calculation and parking booking management through a responsive web application.

---

## 🌟 Project Overview

Finding available parking in busy cities is time-consuming.

EASY PARK aims to simplify this process by providing a location-based parking discovery and booking platform.

Drivers can discover parking spaces, view their locations on an interactive map and book available spaces.

Parking owners can register their parking locations, manage listings and handle booking requests.

---

## ✨ Key Features

### 🚘 Driver Module
- Interactive parking discovery map.
- GPS-based current location detection.
- Search parking by address or location.
- View nearby parking spaces.
- Distance-based parking discovery.
- Parking price and availability information.
- Map and list views.
- Route visualization.
- External Google Maps navigation.

### 🏢 Parking Owner Module
- Register parking spaces.
- Select locations using an interactive map.
- Draggable map markers.
- Automatic latitude and longitude detection.
- Address search and reverse geocoding.
- Manage parking prices.
- Manage parking slots.
- Accept or reject booking requests.
- Update and manage parking listings.

### 🗺️ Mapping and Navigation
- Interactive maps using Leaflet.js.
- OpenStreetMap integration.
- Browser GPS functionality.
- Nominatim address search.
- OSRM route calculation.
- Haversine distance calculation.
- Route distance and estimated travel time.

### 🔐 Backend
- FastAPI REST API.
- SQLite database.
- User authentication.
- Owner-based listing permissions.
- Parking management APIs.
- Booking management.
- Database migration support.

---

## 🛠️ Technology Stack

| Component | Technology |
|---|---|
| Backend | Python |
| API Framework | FastAPI |
| Database | SQLite |
| Frontend | HTML, CSS, JavaScript |
| Interactive Maps | Leaflet.js |
| Map Data | OpenStreetMap |
| GPS | Browser Geolocation API |
| Address Search | Nominatim |
| Routing | OSRM |
| Distance Calculation | Haversine Formula |
| Testing | Pytest |
| Version Control | Git and GitHub |

---

## 🏗️ System Architecture

```text
             EASY PARK
                 |
       ---------------------
       |                   |
   DRIVER MODULE       OWNER MODULE
       |                   |
       ---------------------
                 |
          FRONTEND LAYER
       HTML / CSS / JavaScript
                 |
          LEAFLET MAP ENGINE
                 |
       ---------------------
       |         |         |
      GPS      OSM       OSRM
       |         |         |
       ---------------------
                 |
           FASTAPI BACKEND
                 |
          SQLITE DATABASE
                 |
       Authentication
       Parking Management
       Booking Management
```

---

## 📍 Mapping Technology

EASY PARK uses open-source mapping technologies instead of requiring paid Google Maps APIs.

- Leaflet.js renders interactive maps.
- OpenStreetMap provides geographical map data.
- Nominatim provides address search and reverse geocoding.
- OSRM calculates road routes.
- Browser Geolocation API detects the driver's current location.

**Note:** Route calculations provide estimates and do not include live traffic or full turn-by-turn navigation.

---

## ⚙️ Installation and Setup

### Prerequisites

- Python 3.11 or later.
- Git.
- Visual Studio Code.
- Internet connection.

### Step 1: Clone Repository

```bash
git clone https://github.com/kabelsanker534-sudo/-EASY-PARK.git
```

### Step 2: Open Project

```bash
cd -EASY-PARK
```

### Step 3: Create Virtual Environment

```bash
py -m venv .venv
```

### Step 4: Activate Environment

Windows PowerShell:

```powershell
.venv\Scripts\activate
```

### Step 5: Install Dependencies

```bash
pip install -r requirements.txt
```

### Step 6: Start Application

```bash
python server.py
```

---

## 🌐 Application URLs

| Module | URL |
|---|---|
| Homepage | http://localhost:5000/ |
| Driver Dashboard | http://localhost:5000/driver/ |
| Owner Dashboard | http://localhost:5000/host/ |
| API Documentation | http://localhost:5000/docs |
| Backend Health | http://localhost:5000/api/health |

---

## 🔌 Important API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/parking/map` | Retrieve parking locations |
| GET | `/api/parking/nearby` | Find nearby parking |
| GET | `/api/parking/{id}` | Retrieve parking details |
| POST | `/api/spots` | Create parking listing |
| PUT | `/api/spots/{id}` | Update parking listing |

Additional authentication and booking endpoints are available in the API documentation.

---

## 🧪 Testing

Run the automated test suite:

```bash
python -m pytest -q
```

The project includes tests for authentication, parking management, booking functionality and geospatial operations.

---

## 🔮 Future Enhancements

- Real-time parking availability.
- Advanced parking recommendations.
- Online payment integration.
- Live traffic integration.
- Mobile application.
- AI-powered parking prediction.
- Advanced navigation features.

---

## 🎯 Project Vision

To make parking easier, faster and smarter through location-based technology.

**EASY PARK – Find. Book. Park.**

---

## 👨‍💻 Developer

Developed as a smart parking marketplace project.

GitHub: https://github.com/kabelsanker534-sudo

---

## 📄 License

This project is available for educational and development purposes.
