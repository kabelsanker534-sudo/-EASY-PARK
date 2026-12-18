/* Shared client core: API calls, session, formatting. One copy lives in each app folder. */
window.Core = (function () {
  const BASE = ((window.APP_CONFIG && window.APP_CONFIG.API_BASE) || "").replace(/\/$/, "");
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const money = n => "₹" + Number(n).toFixed(2);
  const pad = n => String(n).padStart(2, "0");
  const toLocalInput = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
  const dayFmt = new Intl.DateTimeFormat(undefined, { weekday: "short", day: "numeric", month: "short" });
  const timeFmt = new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit" });
  function range(a, b) {
    const s = new Date(a), e = new Date(b);
    return s.toDateString() === e.toDateString()
      ? `${dayFmt.format(s)}, ${timeFmt.format(s)}–${timeFmt.format(e)}`
      : `${dayFmt.format(s)} ${timeFmt.format(s)} – ${dayFmt.format(e)} ${timeFmt.format(e)}`;
  }
  let toastTimer;
  function toast(msg) {
    const t = $("toast"); t.textContent = msg; t.classList.add("show");
    clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove("show"), 3200);
  }

  function make({ key, role, onLoggedOut }) {
    let token = localStorage.getItem(key + ".token");
    let user = JSON.parse(localStorage.getItem(key + ".user") || "null");
    const wrongApp = role === "RENTER"
      ? "This is a host account. Open the Host app instead."
      : "This is a driver account. Open the Driver app instead.";

    function signOut() {
      token = null; user = null;
      localStorage.removeItem(key + ".token"); localStorage.removeItem(key + ".user");
      onLoggedOut && onLoggedOut();
    }

    async function call(path, method = "GET", body) {
      let res;
      try {
        res = await fetch(BASE + "/api" + path, {
          method,
          headers: { "Content-Type": "application/json", ...(token ? { Authorization: "Bearer " + token } : {}) },
          body: body ? JSON.stringify(body) : undefined,
        });
      } catch (e) { throw new Error("Can't reach the server. Check your connection and try again."); }
      if (res.status === 204) return null;
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        if (res.status === 401 && token) signOut();
        const d = data.detail;
        throw new Error(Array.isArray(d) ? d.map(e => (e.msg || "").replace(/^Value error, /, "")).join("; ") : d || "Something went wrong");
      }
      return data;
    }

    async function auth(mode, f) {
      const body = { email: f.email.trim(), password: f.password };
      if (mode === "register") { body.name = f.name.trim(); body.role = role; }
      const data = await call(mode === "register" ? "/auth/register" : "/auth/login", "POST", body);
      if (data.user.role !== role) throw new Error(data.user.role === "ADMIN" ? "Admins use the web dashboard." : wrongApp);
      token = data.token; user = data.user;
      localStorage.setItem(key + ".token", token); localStorage.setItem(key + ".user", JSON.stringify(user));
      return user;
    }

    return { call, auth, signOut, get user() { return user; }, get signedIn() { return !!(token && user); } };
  }

  return { make, $, esc, money, range, toLocalInput, toast };
})();
