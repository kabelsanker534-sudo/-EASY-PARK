# Two apps: Driver and Host

| App | Who | URL (same server) | Account type |
|---|---|---|---|
| **Driver** | people who need parking | `/driver/` | `RENTER` |
| **Host** | people renting out a spot | `/host/` | `HOST` |

Each app only accepts its own account type, so a host can't log into the Driver app and the other way round.
The old all-in-one page is still at `/` (it also has the admin view). The API did not change.

## 1. Try it on your phone (installable, no app store)

```bash
pip install -r requirements.txt
python server.py                      # http://localhost:5000
```
Open `http://<your-computer-ip>:5000/driver/` or `/host/` on your phone (same Wi‑Fi), then
**Add to Home Screen** (Android Chrome: menu → *Install app*; iPhone Safari: Share → *Add to Home Screen*).
Each one gets its own icon and opens full-screen like a normal app.
Installing from a non-localhost address needs **HTTPS**, so for real use put the server behind HTTPS (see step 3).

## 2. Make real Android / iPhone apps (store-ready)

Each folder (`static/driver`, `static/host`) is a complete app, so you wrap each one with [Capacitor](https://capacitorjs.com).
You need Node.js, plus Android Studio (Android) or a Mac with Xcode (iPhone).

1. Host the backend somewhere with HTTPS (step 3), e.g. `https://parking.example.com`.
2. In **both** `static/driver/config.js` and `static/host/config.js` set `API_BASE: "https://parking.example.com"`.
3. Build each app (shown for Driver; repeat for Host with `static/host`, name "Parking Host", id `com.yourname.parking.host`):

```bash
mkdir driver-native && cd driver-native
npm init -y
npm i @capacitor/core @capacitor/cli @capacitor/android @capacitor/ios
npx cap init "Parking Driver" com.yourname.parking.driver --web-dir=../static/driver
npx cap add android        # and/or: npx cap add ios
npx cap sync
npx cap open android       # opens Android Studio → Build → Build APK / Bundle
```
After any change to the web files run `npx cap sync` again.
Replace the default launcher icons with `icon-512.png` (Android Studio: *Image Asset*).

## 3. Deploy the backend

Anything that runs Python works (Render, Railway, Fly.io, a VPS). Set these environment variables:
`JWT_SECRET` (long random string), `ADMIN_EMAIL`, `ADMIN_PASSWORD` (change the default!), `DB_PATH` (on a persistent disk).
The server already allows the native app origins (`capacitor://localhost`, `https://localhost`).
SQLite is fine for a small launch; move to Postgres if you grow.

## Layout
```
app.py  server.py  test_app.py  requirements.txt
static/index.html        old combined web page + admin
static/driver/           Driver app (index.html, app.js, style.css, manifest, sw.js, icons)
static/host/             Host app
```
`core.js` (API + login code) is identical in both app folders on purpose, so each folder is self-contained.
