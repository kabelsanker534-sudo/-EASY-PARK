const { $, esc, money, range, toast } = Core;
const C = Core.make({ key: "host", role: "HOST", onLoggedOut: () => render() });

let registering = false, tab = "requests", spots = [], editing = null, timer, hostMap, hostMarker;

/* ---------- screens ---------- */
function render() {
  const on = C.signedIn;
  $("auth").hidden = on; $("main").hidden = !on;
  clearInterval(timer);
  if (!on) return;
  $("meName").textContent = C.user.name; $("meEmail").textContent = C.user.email;
  setTab(tab);
  timer = setInterval(() => { if (!document.hidden && tab === "requests") loadRequests(); }, 30000);
}
function setTab(t) {
  tab = t;
  for (const id of ["requests", "spots", "me"]) $("tab-" + id).hidden = id !== t;
  document.querySelectorAll(".tabs button").forEach(b => b.classList.toggle("on", b.dataset.tab === t));
  if (t === "requests") loadRequests(); else { if (t === "spots") loadSpots(); updateBadge(); }
  window.scrollTo(0, 0);
}
document.querySelectorAll(".tabs button").forEach(b => b.onclick = () => setTab(b.dataset.tab));

/* ---------- auth ---------- */
$("switchAuth").onclick = () => {
  registering = !registering;
  $("nameWrap").hidden = !registering; $("name").required = registering;
  $("authBtn").textContent = registering ? "Create account" : "Log in";
  $("password").autocomplete = registering ? "new-password" : "current-password";
  $("switchAuth").textContent = registering ? "Have an account? Log in" : "New host? Create an account";
};
$("authForm").onsubmit = async ev => {
  ev.preventDefault(); const btn = $("authBtn"); btn.disabled = true;
  try {
    await C.auth(registering ? "register" : "login", { name: $("name").value, email: $("email").value, password: $("password").value });
    $("password").value = ""; tab = registering ? "spots" : "requests"; render();
  } catch (e) { toast(e.message); } finally { btn.disabled = false; }
};
$("logout").onclick = () => { C.signOut(); tab = "requests"; };

/* ---------- bookings ---------- */
let bookings = [];
const upcoming = b => b.status !== "CANCELLED" && new Date(b.end_time) > new Date();
function card(b) {
  const pending = b.status === "PENDING" && upcoming(b);
  return `<div class="card req ${b.status}">
    <div class="head"><div><strong>${esc(b.spot_title)}</strong><div class="mute">${esc(b.renter_name)}</div></div><span class="price">${money(b.total_price)}</span></div>
    <div class="mute" style="margin-top:6px">${range(b.start_time, b.end_time)}</div>
    ${pending ? `<div class="actions"><button class="decline" data-s="CANCELLED" data-id="${b.id}">Decline</button><button class="accept" data-s="CONFIRMED" data-id="${b.id}">Accept</button></div>`
      : upcoming(b) ? `<div class="actions"><button class="decline" data-s="CANCELLED" data-id="${b.id}">Cancel booking</button></div>`
      : `<div class="status ${b.status}" style="margin-top:8px">${b.status === "CANCELLED" ? "Cancelled" : "Completed"}</div>`}
  </div>`;
}
function section(title, list) { return list.length ? `<h3>${title}</h3>${list.map(card).join("")}` : ""; }

async function loadRequests() {
  try { bookings = await C.call("/bookings/host"); } catch (e) { return toast(e.message); }
  const asc = (a, b) => new Date(a.start_time) - new Date(b.start_time);
  const pend = bookings.filter(b => b.status === "PENDING" && upcoming(b)).sort(asc);
  const conf = bookings.filter(b => b.status === "CONFIRMED" && upcoming(b)).sort(asc);
  const past = bookings.filter(b => !upcoming(b)).sort((a, b) => asc(b, a)).slice(0, 15);
  $("sumUp").textContent = money(conf.reduce((t, b) => t + b.total_price, 0));
  $("sumDone").textContent = money(bookings.filter(b => b.status === "CONFIRMED" && !upcoming(b)).reduce((t, b) => t + b.total_price, 0));
  $("requests").innerHTML = bookings.length
    ? section("Needs your answer", pend) + section("Confirmed", conf) + section("Earlier", past)
      + (!pend.length && !conf.length ? `<div class="empty">Nothing coming up. New requests show here.</div>` : "")
    : `<div class="empty">No bookings yet. Once a driver requests one of your spots, it appears here.</div>`;
  $("requests").querySelectorAll("[data-s]").forEach(el => el.onclick = async () => {
    const decline = el.dataset.s === "CANCELLED";
    if (decline && !confirm("Cancel this booking? The driver will see it as cancelled.")) return;
    el.disabled = true;
    try { await C.call(`/bookings/${el.dataset.id}/status`, "PATCH", { status: el.dataset.s }); toast(decline ? "Booking cancelled" : "Booking confirmed"); loadRequests(); }
    catch (e) { toast(e.message); el.disabled = false; }
  });
  updateBadge(pend.length);
}
async function updateBadge(n) {
  if (n === undefined) { try { n = (await C.call("/bookings/host")).filter(b => b.status === "PENDING" && upcoming(b)).length; } catch (_) { return; } }
  $("pendCount").hidden = !n; $("pendCount").textContent = n;
}

/* ---------- spots ---------- */
async function loadSpots() {
  try { spots = await C.call("/spots/mine"); } catch (e) { return toast(e.message); }
  $("spots").innerHTML = spots.length ? spots.map(s => `
    <div class="card spot">
      <div class="head"><div><strong>${esc(s.title)}</strong>${s.active ? "" : '<span class="tag">Not listed</span>'}<div class="mute">${esc(s.address)}</div></div>
        <span class="price">${money(s.price_per_hour)}/h</span></div>
      <div class="row"><button class="switch ${s.active ? "on" : ""}" data-t="${s.id}"><i></i>${s.active ? "Listed" : "Hidden"}</button>
        <button data-e="${s.id}">Edit</button><button class="del" data-d="${s.id}">Delete</button></div>
    </div>`).join("")
    : `<div class="empty">No spots yet. Add your first spot so drivers can find and book it.</div>`;
  const find = id => spots.find(s => s.id == id);
  $("spots").querySelectorAll("[data-t]").forEach(el => el.onclick = async () => {
    const s = find(el.dataset.t);
    try { await C.call("/spots/" + s.id, "PUT", { active: !s.active }); loadSpots(); } catch (e) { toast(e.message); }
  });
  $("spots").querySelectorAll("[data-e]").forEach(el => el.onclick = () => openSheet(find(el.dataset.e)));
  $("spots").querySelectorAll("[data-d]").forEach(el => el.onclick = async () => {
    if (!confirm("Delete this spot permanently?")) return;
    try { await C.call("/spots/" + el.dataset.d, "DELETE"); toast("Spot deleted"); loadSpots(); } catch (e) { toast(e.message); }
  });
}

/* ---------- add / edit sheet ---------- */
function initHostMap(lat,lng) {
 if(!window.L) return;
 const center=[Number(lat)||11.0168,Number(lng)||76.9558];
 if(!hostMap) {
  hostMap=L.map("hostMap").setView(center,13);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",{maxZoom:19,attribution:'&copy; OpenStreetMap contributors'}).addTo(hostMap);
  hostMap.on("click",e=>selectHostPoint(e.latlng.lat,e.latlng.lng,true));
 } else hostMap.setView(center,15);
 if(hostMarker) hostMap.removeLayer(hostMarker);
 if(lat!=null && lng!=null) hostMarker=L.marker(center,{draggable:true}).addTo(hostMap);
 if(hostMarker) hostMarker.on("dragend",e=>{const p=e.target.getLatLng();selectHostPoint(p.lat,p.lng,false);});
 setTimeout(()=>hostMap.invalidateSize(),100);
}
async function selectHostPoint(lat,lng,reverse) {
 $("spLat").value=lat.toFixed(7); $("spLng").value=lng.toFixed(7);
 if(hostMarker) hostMap.removeLayer(hostMarker);
 hostMarker=L.marker([lat,lng],{draggable:true}).addTo(hostMap);
 hostMarker.on("dragend",e=>{const p=e.target.getLatLng();selectHostPoint(p.lat,p.lng,false);});
 if(reverse) {
  try {const r=await fetch(`/api/geocode/reverse?latitude=${lat}&longitude=${lng}`);
   if(!r.ok) throw new Error("Reverse geocoding failed");
   const d=await r.json(); if(d.display_name) $("spAddr").value=d.display_name;
  } catch(_){}
 }
}
$("spSearchBtn").onclick=async()=>{
 const q=$("spSearch").value.trim(); if(!q)return;
 try{
  const r=await fetch(`/api/geocode/search?q=${encodeURIComponent(q)}`);
  if(!r.ok) throw new Error("Geocoding request failed");
  const a=await r.json(); if(!a.length)return toast("Address not found. Try a nearby landmark or select a point on the map.");
  const p=a[0]; $("spAddr").value=p.display_name; hostMap.setView([+p.lat,+p.lon],16); selectHostPoint(+p.lat,+p.lon,false);
 }catch(e){toast(e.message || "Address search is temporarily unavailable. You can select the location directly on the map.");}
};
function openSheet(s) {
  editing = s || null;
  $("shHead").textContent = s ? "Edit spot" : "Add a spot";
  $("spSave").textContent = s ? "Save changes" : "Add spot";
  $("spTitle").value = s?.title || ""; $("spAddr").value = s?.address || "";
  $("spPrice").value = s?.price_per_hour ?? ""; $("spDesc").value = s?.description || "";
  $("scrim").hidden = false; $("sheet").hidden = false;
}
function closeSheet() { $("scrim").hidden = true; $("sheet").hidden = true; editing = null; }
$("addSpot").onclick = () => openSheet();
$("scrim").onclick = $("shClose").onclick = closeSheet;
$("spotForm").onsubmit = async ev => {
  ev.preventDefault(); const btn = $("spSave"); btn.disabled = true;
  const body = { title: $("spTitle").value, address: $("spAddr").value, description: $("spDesc").value,
    price_per_hour: parseFloat($("spPrice").value), latitude: $("spLat").value===""?null:parseFloat($("spLat").value),
    longitude: $("spLng").value===""?null:parseFloat($("spLng").value), parking_type:$("spType").value,
    total_slots:parseInt($("spSlots").value||"1",10), available_slots:editing?.available_slots ?? parseInt($("spSlots").value||"1",10),
    vehicle_type:$("spVehicle").value };
  try {
    await C.call(editing ? "/spots/" + editing.id : "/spots", editing ? "PUT" : "POST", body);
    toast(editing ? "Changes saved" : "Spot added. Drivers can book it now."); closeSheet(); loadSpots();
  } catch (e) { toast(e.message); } finally { btn.disabled = false; }
};

/* ---------- lifecycle ---------- */
document.addEventListener("visibilitychange", () => { if (!document.hidden && C.signedIn) setTab(tab); });
if ("serviceWorker" in navigator && location.protocol.startsWith("http")) navigator.serviceWorker.register("sw.js").catch(() => {});
render();
