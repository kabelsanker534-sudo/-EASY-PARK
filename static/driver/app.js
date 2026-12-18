const { $, esc, money, range, toLocalInput, toast } = Core;
const C = Core.make({ key: "driver", role: "RENTER", onLoggedOut: () => render() });

let registering = false, tab = "find", tripFilter = "upcoming", trips = [], spot = null;

/* ---------- screens ---------- */
function render() {
  const on = C.signedIn;
  $("auth").hidden = on; $("main").hidden = !on;
  if (!on) return;
  $("meName").textContent = C.user.name; $("meEmail").textContent = C.user.email;
  setTab(tab);
}
function setTab(t) {
  tab = t;
  for (const id of ["find", "trips", "me"]) $("tab-" + id).hidden = id !== t;
  document.querySelectorAll(".tabs button").forEach(b => b.classList.toggle("on", b.dataset.tab === t));
  if (t === "find") { loadSpots(); setTimeout(()=>{initDriverMap();driverMap?.invalidateSize();},100); } if (t === "trips") loadTrips();
  if (t !== "trips") refreshDot();
  window.scrollTo(0, 0);
}
document.querySelectorAll(".tabs button").forEach(b => b.onclick = () => setTab(b.dataset.tab));

/* ---------- auth ---------- */
$("switchAuth").onclick = () => {
  registering = !registering;
  $("nameWrap").hidden = !registering; $("name").required = registering;
  $("authBtn").textContent = registering ? "Create account" : "Log in";
  $("password").autocomplete = registering ? "new-password" : "current-password";
  $("switchAuth").textContent = registering ? "Have an account? Log in" : "New here? Create an account";
};
$("authForm").onsubmit = async ev => {
  ev.preventDefault(); const btn = $("authBtn"); btn.disabled = true;
  try {
    await C.auth(registering ? "register" : "login", { name: $("name").value, email: $("email").value, password: $("password").value });
    $("password").value = ""; render();
  } catch (e) { toast(e.message); } finally { btn.disabled = false; }
};
$("logout").onclick = () => { C.signOut(); tab = "find"; };

/* ---------- find ---------- */
let driverMap, parkingLayer, driverPosition = null, routeLayer = null, mapList = [];
function initDriverMap() {
  if (driverMap || !window.L) return;
  driverMap = L.map("driverMap").setView([11.0168, 76.9558], 12);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19, attribution: '&copy; OpenStreetMap contributors'
  }).addTo(driverMap);
  parkingLayer = L.layerGroup().addTo(driverMap);
}
function pinIcon(available) {
  return L.divIcon({className:"parking-pin",html:`<span class="${available ? "available" : "full"}"></span>`,iconSize:[32,38],iconAnchor:[16,34]});
}
function drawParkingMap(spots) {
  initDriverMap(); if (!driverMap) return;
  parkingLayer.clearLayers();
  spots.filter(s => s.latitude != null && s.longitude != null).forEach(s => {
    const m = L.marker([s.latitude,s.longitude],{icon:pinIcon((s.available_slots ?? 1)>0)}).addTo(parkingLayer);
    m.bindPopup(`<b>${esc(s.title)}</b><br>${esc(s.address)}<br>₹${Number(s.price_per_hour).toFixed(2)}/hour<br>${s.available_slots ?? 1} slots available`);
    m.on("click",()=>openSheet(s));
  });
}
async function loadSpots() {
  const q = $("search").value.trim();
  try {
    const spots = await C.call("/spots" + (q ? "?q=" + encodeURIComponent(q) : ""));
    mapList = spots.filter(s => s.host_id !== C.user.id);
    const maxPrice = Number($("maxPrice")?.value || 0), maxDistance = Number($("maxDistance")?.value || 100);
    let shown = mapList.filter(s => (!maxPrice || s.price_per_hour <= maxPrice) &&
      (!driverPosition || s.latitude == null || s.longitude == null || haversine(driverPosition.lat,driverPosition.lng,s.latitude,s.longitude) <= maxDistance))
      .map(s => ({...s, distance_km: driverPosition && s.latitude != null && s.longitude != null
        ? haversine(driverPosition.lat,driverPosition.lng,s.latitude,s.longitude).toFixed(1) : null}));
    drawParkingMap(shown);
    $("spots").innerHTML = shown.length ? shown.map(s => `
      <button class="spot" data-id="${s.id}">
        <div class="info"><strong>${esc(s.title)}</strong><div class="mute">${esc(s.address)}</div>
          ${s.description ? `<div class="mute">${esc(s.description)}</div>` : ""}
          <small>${s.available_slots ?? 1} slots · ${esc(s.vehicle_type || "Car/Bike")}${s.distance_km ? " · "+s.distance_km+" km away":""}</small></div>
        <div class="bay"><b>${money(s.price_per_hour)}</b><small>per hour</small></div>
      </button>`).join("")
      : `<div class="empty">${q ? "No spots match your search." : "No spots listed yet. Check back soon."}</div>`;
    $("spots").querySelectorAll(".spot").forEach(el => el.onclick = () => openSheet(shown.find(s => s.id == el.dataset.id)));
    if (!driverMap) initDriverMap();
  } catch (e) { toast(e.message); }
}
function haversine(a,b,c,d) {
 const r=Math.PI/180, x=(c-a)*r, y=(d-b)*r;
 const h=Math.sin(x/2)**2+Math.cos(a*r)*Math.cos(c*r)*Math.sin(y/2)**2;
 return 6371.0088*2*Math.asin(Math.sqrt(h));
}
$("locateMe").onclick = () => {
 if (!navigator.geolocation) return toast("Geolocation is not supported by this browser.");
 navigator.geolocation.getCurrentPosition(pos => {
   driverPosition={lat:pos.coords.latitude,lng:pos.coords.longitude};
   initDriverMap(); driverMap.setView([driverPosition.lat,driverPosition.lng],14);
   L.circleMarker([driverPosition.lat,driverPosition.lng],{radius:8,color:"#1677ff",fillColor:"#1677ff",fillOpacity:1}).addTo(driverMap).bindPopup("Your location");
   loadSpots();
 },()=>toast("Location permission denied or unavailable."),{enableHighAccuracy:true,timeout:12000});
};
$("mapMode").onclick=()=>{ $("driverMap").classList.toggle("map-hidden"); $("mapMode").textContent=$("driverMap").classList.contains("map-hidden")?"Map view":"Hide map"; if(driverMap)setTimeout(()=>driverMap.invalidateSize(),100); };
$("maxPrice").oninput=$("maxDistance").oninput=()=>loadSpots();
let st; $("search").oninput = () => { clearTimeout(st); st = setTimeout(loadSpots, 250); };

/* ---------- booking sheet ---------- */
const startEl = $("shStart"), endEl = $("shEnd");
function openSheet(s) {
  spot = s;
  $("shTitle").textContent = s.title; $("shAddr").textContent = s.address + " · host " + s.host_name;
  $("shDesc").textContent = s.description || ""; $("shDesc").hidden = !s.description;
  const d = new Date(); d.setMinutes(0, 0, 0); d.setHours(d.getHours() + 1);
  startEl.min = toLocalInput(new Date()); startEl.value = toLocalInput(d);
  setDuration(1);
  $("scrim").hidden = false; $("sheet").hidden = false;
}
function closeSheet() { $("scrim").hidden = true; $("sheet").hidden = true; spot = null; }
function setDuration(h) {
  const e = new Date(new Date(startEl.value).getTime() + h * 3600e3);
  endEl.value = toLocalInput(e);
  document.querySelectorAll("#chips button").forEach(b => b.classList.toggle("on", +b.dataset.h === h));
  estimate();
}
function estimate() {
  const hrs = (new Date(endEl.value) - new Date(startEl.value)) / 3600e3;
  const ok = spot && hrs > 0;
  $("shHours").textContent = ok ? `${+hrs.toFixed(2)} h × ${money(spot.price_per_hour)}` : "Leave must be after arrive";
  $("shTotal").textContent = ok ? money(hrs * spot.price_per_hour) : "–";
  $("shBook").disabled = !ok;
}
document.querySelectorAll("#chips button").forEach(b => b.onclick = () => setDuration(+b.dataset.h));
startEl.onchange = () => { const h = [...document.querySelectorAll("#chips button.on")][0]; h ? setDuration(+h.dataset.h) : estimate(); };
endEl.oninput = () => { document.querySelectorAll("#chips button").forEach(b => b.classList.remove("on")); estimate(); };
$("scrim").onclick = $("shClose").onclick = closeSheet;
$("showRoute").onclick = async () => {
 if (!driverPosition || !spot?.latitude || !spot?.longitude) return toast("Enable location and choose a geocoded parking spot first.");
 try {
  const url=`https://router.project-osrm.org/route/v1/driving/${driverPosition.lng},${driverPosition.lat};${spot.longitude},${spot.latitude}?overview=full&geometries=geojson`;
  const data=await (await fetch(url)).json(); if(!data.routes?.length) throw new Error("No route found");
  if(routeLayer) driverMap.removeLayer(routeLayer);
  routeLayer=L.geoJSON(data.routes[0].geometry,{style:{color:"#087f73",weight:5}}).addTo(driverMap);
  driverMap.fitBounds(routeLayer.getBounds(),{padding:[30,30]});
  const r=data.routes[0]; $("routeInfo").textContent=`Route: ${(r.distance/1000).toFixed(1)} km · about ${Math.round(r.duration/60)} min.`;
  window.open(`https://www.google.com/maps/dir/?api=1&origin=${driverPosition.lat},${driverPosition.lng}&destination=${spot.latitude},${spot.longitude}&travelmode=driving}`,"_blank","noopener");
 } catch(e){toast("Routing service unavailable. Try Google Maps directions.");}
};
$("shBook").onclick = async () => {
  const btn = $("shBook"); btn.disabled = true;
  try {
    await C.call("/bookings", "POST", { spot_id: spot.id, start_time: new Date(startEl.value).toISOString(), end_time: new Date(endEl.value).toISOString() });
    closeSheet(); toast("Requested. The host will confirm shortly."); tripFilter = "upcoming"; syncSeg(); setTab("trips");
  } catch (e) { toast(e.message); btn.disabled = false; }
};

/* ---------- bookings ---------- */
const LABEL = { PENDING: "Waiting for host", CONFIRMED: "Confirmed", CANCELLED: "Cancelled" };
function syncSeg() { document.querySelectorAll(".seg button").forEach(b => b.classList.toggle("on", b.dataset.f === tripFilter)); }
document.querySelectorAll(".seg button").forEach(b => b.onclick = () => { tripFilter = b.dataset.f; syncSeg(); renderTrips(); });

async function loadTrips() { try { trips = await C.call("/bookings/mine"); renderTrips(); refreshDot(); } catch (e) { toast(e.message); } }
const isUpcoming = b => b.status !== "CANCELLED" && new Date(b.end_time) > new Date();
function renderTrips() {
  const list = trips.filter(b => (tripFilter === "upcoming") === isUpcoming(b));
  if (tripFilter === "upcoming") list.sort((a, b) => new Date(a.start_time) - new Date(b.start_time));
  $("trips").innerHTML = list.length ? list.map(b => `
    <div class="card trip">
      <div class="head"><div><strong>${esc(b.spot_title)}</strong><div class="mute">${esc(b.spot_address)}</div></div>
        <span class="status ${b.status}">${LABEL[b.status]}</span></div>
      <div class="mute" style="margin-top:8px">${range(b.start_time, b.end_time)} · ${money(b.total_price)}</div>
      <div class="row">
        ${b.status === "CONFIRMED" && isUpcoming(b) ? `<a target="_blank" rel="noopener" href="https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(b.spot_address)}">Get directions</a>` : "<span></span>"}
        ${isUpcoming(b) ? `<button class="bad" data-cancel="${b.id}">Cancel</button>` : ""}
      </div></div>`).join("")
    : `<div class="empty">${tripFilter === "upcoming" ? "No upcoming bookings. Find a spot to get started." : "No past bookings yet."}</div>`;
  $("trips").querySelectorAll("[data-cancel]").forEach(el => el.onclick = async () => {
    if (!confirm("Cancel this booking?")) return;
    try { await C.call(`/bookings/${el.dataset.cancel}/status`, "PATCH", { status: "CANCELLED" }); toast("Booking cancelled"); loadTrips(); } catch (e) { toast(e.message); }
  });
}
async function refreshDot() {
  if (!C.signedIn) return;
  try { const t = await C.call("/bookings/mine"); $("tripDot").hidden = !t.some(b => b.status === "CONFIRMED" && isUpcoming(b)); } catch (_) {}
}

/* ---------- lifecycle ---------- */
document.addEventListener("visibilitychange", () => { if (!document.hidden && C.signedIn) setTab(tab); });
if ("serviceWorker" in navigator && location.protocol.startsWith("http")) navigator.serviceWorker.register("sw.js").catch(() => {});
render();
