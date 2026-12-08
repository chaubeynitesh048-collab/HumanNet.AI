/* HumanNet.AI — Persistent Auth, Pan-India/Global GPS, Area-Only Captains, Map Symbols & Fast AI Assistant */

const state = {
  user: null,
  activePortal: "requester",
  activeRequestId: null,
  activeRequest: null,
  helpers: [],
  resources: [],
  country: "India",
  stateName: "Uttar Pradesh",
  district: "Varanasi",
  city: "Banaras",
  pincode: "221001",
  areaName: "Godowlia / Sigra, Banaras",
  gpsEnabled: true,
  userLat: 25.3025,
  userLng: 82.9945,
  gpsAccuracyM: null,
  analyzeTimer: null,
  recognition: null,
  isRecording: false,
  tripMap: null,
  tripLayers: null,
  tripNavigator: null,
  communityMap: null,
  communityLayerGroup: null,
  communityNavigator: null,
  lastServerGpsSyncAt: 0,
  autoGpsTimer: null,
  deviceWatchId: null,
  masterWatchId: null,
  livePollTimer: null,
  sirenMuted: false,
  sirenAudioCtx: null,
};

function escapeHtml(val) {
  return String(val ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function haversineMeters(lat1, lng1, lat2, lng2) {
  const R = 6371000;
  const toRad = (d) => (d * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLng = toRad(lng2 - lng1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLng / 2) ** 2;
  return 2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

document.addEventListener("DOMContentLoaded", () => {
  checkSessionAndBoot();
  document.addEventListener("click", (e) => {
    const navBtn = e.target.closest?.(".js-nav-here-btn");
    if (!navBtn) return;
    navigateToPoint(
      navBtn.dataset.which || "trip",
      parseFloat(navBtn.dataset.lat),
      parseFloat(navBtn.dataset.lng),
      navBtn.dataset.label || "Destination"
    );
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      document.getElementById("sms-drawer")?.classList.add("hidden");
      document.getElementById("location-modal")?.classList.add("hidden");
      toggleAiChat(false);
    }
  });
});

function showToast(msg, duration = 3800) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(el._timer);
  el._timer = setTimeout(() => el.classList.add("hidden"), duration);
}

async function apiFetch(url, options = {}) {
  try {
    const res = await fetch(url, {
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    const data = await res.json();
    return { ok: res.ok, status: res.status, data };
  } catch (err) {
    return { ok: false, status: 0, data: { error: "Network error — please check server connection." } };
  }
}

/* -------------------- AUTH GATE, PERMANENT PERSISTENCE & FULL LOCATION -------------------- */

async function checkSessionAndBoot() {
  const { ok, data } = await apiFetch("/api/auth/me");
  if (ok && data.authenticated && data.user) {
    onAuthenticated(data.user);
  } else {
    document.getElementById("auth-gate").classList.remove("hidden");
  }
}

function switchAuthPortal(portal) {
  state.activePortal = portal;
  document.querySelectorAll(".portal-tab").forEach((b) => {
    const active = b.dataset.portal === portal;
    b.classList.toggle("active", active);
    b.setAttribute("aria-selected", active ? "true" : "false");
  });
  document.querySelectorAll(".portal-pane").forEach((p) => p.classList.remove("active"));
  document.getElementById(`portal-${portal}`).classList.add("active");
  document.getElementById("auth-error").classList.add("hidden");
}

function setReqSubmode(mode) {
  document.getElementById("req-login-form").classList.toggle("hidden", mode !== "login");
  document.getElementById("req-signup-form").classList.toggle("hidden", mode !== "signup");
  document.getElementById("req-forgot-box").classList.toggle("hidden", mode !== "forgot");
  document.getElementById("fp-code-wrap").classList.add("hidden");
  document.getElementById("req-tab-login")?.classList.toggle("active-chip", mode === "login");
  document.getElementById("req-tab-signup")?.classList.toggle("active-chip", mode === "signup");
  document.getElementById("req-tab-forgot")?.classList.toggle("active-chip", mode === "forgot");
}

function setCapSubmode(mode) {
  if (mode === "forgot") {
    switchAuthPortal("requester");
    setReqSubmode("forgot");
    document.getElementById("fp-code-wrap").classList.remove("hidden");
    return;
  }
  document.getElementById("cap-login-form").classList.toggle("hidden", mode !== "login");
  document.getElementById("cap-register-form").classList.toggle("hidden", mode !== "register");
  document.getElementById("cap-tab-login")?.classList.toggle("active-chip", mode === "login");
  document.getElementById("cap-tab-register")?.classList.toggle("active-chip", mode === "register");
}

function fillDemoCreds(preset) {
  if (preset === "requester_banaras") {
    setReqSubmode("login");
    document.getElementById("req-login-phone").value = "9811009910";
    document.getElementById("req-login-pw").value = "User@123";
  } else if (preset === "requester_delhi") {
    setReqSubmode("login");
    document.getElementById("req-login-phone").value = "9811004102";
    document.getElementById("req-login-pw").value = "User@123";
  } else if (preset === "captain_banaras") {
    setCapSubmode("login");
    document.getElementById("cap-login-code").value = "HN-CAP-907";
    document.getElementById("cap-login-phone").value = "9811009901";
    document.getElementById("cap-login-pw").value = "Captain@123";
  } else if (preset === "captain_delhi") {
    setCapSubmode("login");
    document.getElementById("cap-login-code").value = "HN-CAP-901";
    document.getElementById("cap-login-phone").value = "9811003011";
    document.getElementById("cap-login-pw").value = "Captain@123";
  } else {
    document.getElementById("adm-login-code").value = "HN-ADM-001";
    document.getElementById("adm-login-phone").value = "9811000001";
    document.getElementById("adm-login-pw").value = "Admin@123";
  }
}

function showAuthError(msg) {
  const el = document.getElementById("auth-error");
  el.textContent = msg;
  el.classList.remove("hidden");
}

function autoFillFormGPS(prefix) {
  const statusEl = document.getElementById(`${prefix}-gps-status`);
  if (!navigator.geolocation) {
    if (statusEl) statusEl.textContent = "Browser GPS unavailable. Please enter Country, State, District, City & Pincode manually.";
    return;
  }
  if (statusEl) statusEl.textContent = "Detecting exact device GPS coordinates...";
  navigator.geolocation.getCurrentPosition(
    async (pos) => {
      const lat = Number(pos.coords.latitude.toFixed(6));
      const lng = Number(pos.coords.longitude.toFixed(6));
      document.getElementById(`${prefix}-lat`).value = lat;
      document.getElementById(`${prefix}-lng`).value = lng;
      const { ok, data } = await apiFetch("/api/location/reverse", {
        method: "POST",
        body: JSON.stringify({ lat, lng }),
      });
      if (ok) {
        document.getElementById(`${prefix}-country`).value = data.country || "India";
        document.getElementById(`${prefix}-state`).value = data.state || "";
        document.getElementById(`${prefix}-district`).value = data.district || "";
        document.getElementById(`${prefix}-city`).value = data.city || "";
        document.getElementById(`${prefix}-pincode`).value = data.pincode || "";
        if (statusEl) {
          statusEl.textContent = `Exact GPS Locked (${lat.toFixed(4)}, ${lng.toFixed(4)} • ±${Math.round(pos.coords.accuracy || 15)}m)`;
        }
      }
    },
    () => {
      if (statusEl) statusEl.textContent = "GPS permission denied. Please enter Country, State, District, City & Pincode.";
    },
    { enableHighAccuracy: true, maximumAge: 0, timeout: 12000 }
  );
}

async function sendSignupOtp(phoneInputId, bannerId) {
  document.getElementById("auth-error").classList.add("hidden");
  const phone = document.getElementById(phoneInputId).value.trim();
  const { ok, data } = await apiFetch("/api/auth/send-mobile-otp", {
    method: "POST",
    body: JSON.stringify({ phone, check_unique: true }),
  });
  if (!ok) {
    showAuthError(data.error || "Could not send OTP");
    return;
  }
  const banner = document.getElementById(bannerId);
  banner.classList.remove("hidden");
  banner.textContent = `SMS OTP Delivered (${data.phone_masked}): ${data.demo_otp}`;
  showToast(`Mobile OTP sent via SMS: ${data.demo_otp}`);
}

async function handleLogin(e, portal) {
  e.preventDefault();
  document.getElementById("auth-error").classList.add("hidden");
  const payload = { portal };
  if (portal === "requester") {
    payload.phone = document.getElementById("req-login-phone").value.trim();
    payload.password = document.getElementById("req-login-pw").value;
  } else if (portal === "captain") {
    const codeVal = document.getElementById("cap-login-code").value.trim();
    if (codeVal) payload.humannet_code = codeVal;
    payload.phone = document.getElementById("cap-login-phone").value.trim();
    payload.password = document.getElementById("cap-login-pw").value;
  } else {
    payload.humannet_code = document.getElementById("adm-login-code").value.trim();
    payload.phone = document.getElementById("adm-login-phone").value.trim();
    payload.password = document.getElementById("adm-login-pw").value;
  }

  const { ok, data } = await apiFetch("/api/auth/login", { method: "POST", body: JSON.stringify(payload) });
  if (!ok) {
    showAuthError(data.error || "Sign in failed");
    return;
  }
  onAuthenticated(data.user);
}

async function handleRequesterSignup(e) {
  e.preventDefault();
  document.getElementById("auth-error").classList.add("hidden");
  const latVal = document.getElementById("req-su-lat").value;
  const lngVal = document.getElementById("req-su-lng").value;
  const payload = {
    name: document.getElementById("req-su-name").value.trim(),
    country: document.getElementById("req-su-country").value.trim(),
    state: document.getElementById("req-su-state").value.trim(),
    district: document.getElementById("req-su-district").value.trim(),
    city: document.getElementById("req-su-city").value.trim(),
    pincode: document.getElementById("req-su-pincode").value.trim(),
    phone: document.getElementById("req-su-phone").value.trim(),
    otp_code: document.getElementById("req-su-otp").value.trim(),
    role: document.getElementById("req-su-role").value,
    password: document.getElementById("req-su-pw").value,
  };
  if (latVal && lngVal) {
    payload.lat = parseFloat(latVal);
    payload.lng = parseFloat(lngVal);
  }
  const { ok, data } = await apiFetch("/api/auth/signup", { method: "POST", body: JSON.stringify(payload) });
  if (!ok) {
    showAuthError(data.error || "Signup failed");
    return;
  }
  showToast(`Account saved permanently! Welcome ${data.user.name} (${data.user.humannet_code})`);
  onAuthenticated(data.user);
}

async function registerNewCaptainFromGate(e) {
  e.preventDefault();
  document.getElementById("auth-error").classList.add("hidden");
  const docInput = document.getElementById("cg-id-doc");
  const docName = docInput.files?.[0]?.name || "";
  const latVal = document.getElementById("cg-lat").value;
  const lngVal = document.getElementById("cg-lng").value;

  const payload = {
    name: document.getElementById("cg-name").value.trim(),
    country: document.getElementById("cg-country").value.trim(),
    state: document.getElementById("cg-state").value.trim(),
    district: document.getElementById("cg-district").value.trim(),
    city: document.getElementById("cg-city").value.trim(),
    pincode: document.getElementById("cg-pincode").value.trim(),
    phone: document.getElementById("cg-phone").value.trim(),
    otp_code: document.getElementById("cg-otp").value.trim(),
    password: document.getElementById("cg-pw").value,
    gender: document.getElementById("cg-gender").value,
    role: "responder",
    gov_id_type: document.getElementById("cg-id-type").value,
    gov_id_number: document.getElementById("cg-id-num").value.trim(),
    gov_id_doc_name: docName,
    selfie_verified: document.getElementById("cg-selfie").checked,
    police_verified: document.getElementById("cg-police").checked,
    skills: document.getElementById("cg-skills").value.split(",").map((s) => s.trim()).filter(Boolean),
  };
  if (latVal && lngVal) {
    payload.lat = parseFloat(latVal);
    payload.lng = parseFloat(lngVal);
  }

  const { ok, data } = await apiFetch("/api/helpers/register", { method: "POST", body: JSON.stringify(payload) });
  if (!ok) {
    showAuthError(data.error || "Captain registration failed");
    return;
  }
  const box = document.getElementById("cg-result");
  box.classList.remove("hidden");
  box.innerHTML = `Saved Permanently (${escapeHtml(data.gov_id_number_masked)})! Captain Code: <strong>${escapeHtml(data.humannet_code)}</strong>. Signing you in...`;
  document.getElementById("cap-login-code").value = data.humannet_code;
  document.getElementById("cap-login-phone").value = payload.phone;
  document.getElementById("cap-login-pw").value = payload.password;

  // Automatically log the newly verified Captain in so they can use the app immediately
  const loginRes = await apiFetch("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({
      portal: "captain",
      humannet_code: data.humannet_code,
      phone: payload.phone,
      password: payload.password,
    }),
  });
  if (loginRes.ok && loginRes.data.user) {
    showToast(`Captain verified & signed in (${data.humannet_code})!`);
    onAuthenticated(loginRes.data.user);
  }
}

async function sendForgotOTP() {
  const phone = document.getElementById("fp-phone").value.trim();
  const humannet_code = document.getElementById("fp-code").value.trim();
  const { ok, data } = await apiFetch("/api/auth/forgot-password", {
    method: "POST",
    body: JSON.stringify({ phone, humannet_code }),
  });
  if (!ok) {
    showAuthError(data.error || "Could not generate reset OTP");
    return;
  }
  document.getElementById("fp-otp-step").classList.remove("hidden");
  document.getElementById("fp-otp-banner").textContent = `SMS OTP Delivered (${data.phone_masked}): ${data.demo_otp}`;
}

async function confirmResetPassword() {
  const phone = document.getElementById("fp-phone").value.trim();
  const humannet_code = document.getElementById("fp-code").value.trim();
  const otp = document.getElementById("fp-otp-input").value.trim();
  const new_password = document.getElementById("fp-new-pw").value;
  const { ok, data } = await apiFetch("/api/auth/reset-password", {
    method: "POST",
    body: JSON.stringify({ phone, humannet_code, otp, new_password }),
  });
  if (!ok) {
    showAuthError(data.error || "Password reset failed");
    return;
  }
  showToast("Password updated permanently! Sign in with your new password.");
  setReqSubmode("login");
}

async function logoutUser() {
  await apiFetch("/api/auth/logout", { method: "POST" });
  state.user = null;
  state.activeRequestId = null;
  state.activeRequest = null;
  clearInterval(state.autoGpsTimer);
  clearInterval(state.livePollTimer);
  stopMasterGPSWatch();
  state.tripNavigator?.stopNavigation();
  state.communityNavigator?.stopNavigation();
  if (state.deviceWatchId !== null && navigator.geolocation) {
    navigator.geolocation.clearWatch(state.deviceWatchId);
    state.deviceWatchId = null;
  }
  document.getElementById("auth-gate").classList.remove("hidden");
  showToast("Signed out safely.");
}

function applyUserLocationToState(user) {
  state.country = user.country || "India";
  state.stateName = user.state || "";
  state.district = user.district || "";
  state.city = user.city || "Local GPS Zone";
  state.pincode = user.pincode || "";
  state.areaName = user.area_name || state.city;
  state.userLat = Number(user.lat || 25.3025);
  state.userLng = Number(user.lng || 82.9945);
  state.gpsEnabled = user.gps_enabled !== false;
}

function onAuthenticated(user) {
  state.user = user;
  applyUserLocationToState(user);

  document.getElementById("auth-gate").classList.add("hidden");
  updateGpsUiControls();
  updateAreaReadout();

  const isCaptain = user.role === "helper" || user.role === "responder";
  const isAdmin = user.role === "community_admin";
  const roleLabel = isAdmin ? "Authority Admin" : isCaptain ? "Verified Captain" : "Requester";
  document.getElementById("current-user-label").textContent = `${user.name} (${user.humannet_code} • ${roleLabel})`;

  document.getElementById("nav-admin").classList.toggle("hidden", !isAdmin);
  document.getElementById("nav-request").classList.toggle("hidden", isCaptain);
  document.getElementById("hero-req-btn").classList.toggle("hidden", isCaptain);
  document.getElementById("hero-demo-btn").classList.toggle("hidden", isCaptain);
  document.getElementById("complete-mission-box").classList.toggle("hidden", isCaptain);
  document.getElementById("pin-captain-entry").classList.toggle("hidden", !isCaptain);

  refreshAllAreaData();
  if (isAdmin) loadAdminOverview();

  // Start background live GPS watcher if GPS is ON
  if (state.gpsEnabled) {
    startMasterGPSWatch(true);
  }

  clearInterval(state.livePollTimer);
  state.livePollTimer = setInterval(() => {
    if (!state.user) return;
    loadSmsInbox();
    refreshMissions(state.activeRequestId, true);
  }, 6000);

  switchTab(isCaptain ? "helper" : "overview");
}

async function refreshAllAreaData() {
  await Promise.all([
    loadCaptainRoster(),
    loadResources(),
    refreshMissions(state.activeRequestId, true),
    loadSmsInbox(),
  ]);
  updateOverviewMetricsFromState();
}

function updateOverviewMetricsFromState() {
  document.getElementById("m-helpers").textContent = state.helpers.length;
  document.getElementById("m-resources").textContent = state.resources.length;
  document.getElementById("m-active-city").textContent = state.pincode ? `${state.city} (${state.pincode})` : state.city;
  populateNavigationDestinations();
}

function populateNavigationDestinations() {
  const options = ['<option value="">Select destination (or tap anywhere on map)...</option>'];
  const req = state.activeRequest;
  if (req) {
    if (req.helper_lat != null && req.helper_lng != null) {
      options.push(`<option value="${Number(req.helper_lat).toFixed(6)},${Number(req.helper_lng).toFixed(6)}">Assigned Captain (#${req.id})</option>`);
    }
    if (req.lat != null && req.lng != null) {
      options.push(`<option value="${Number(req.lat).toFixed(6)},${Number(req.lng).toFixed(6)}">Mission #${req.id}: ${escapeHtml(req.beneficiary_name || req.area_name)}</option>`);
    }
  }
  (state.helpers || []).forEach((h) => {
    options.push(`<option value="${Number(h.lat).toFixed(6)},${Number(h.lng).toFixed(6)}">Captain: ${escapeHtml(h.name)} (${escapeHtml(h.area_name)})</option>`);
  });
  (state.resources || []).forEach((r) => {
    options.push(`<option value="${Number(r.lat).toFixed(6)},${Number(r.lng).toFixed(6)}">${escapeHtml(r.name)} [${escapeHtml(r.category.replace("_", " "))}]</option>`);
  });
  const html = options.join("");
  ["nav-dest-select", "community-nav-dest-select"].forEach((id) => {
    const sel = document.getElementById(id);
    if (!sel) return;
    const prev = sel.value;
    sel.innerHTML = html;
    if (prev && Array.from(sel.options).some((o) => o.value === prev)) {
      sel.value = prev;
    }
  });
}

function onNavDestinationChange(which) {
  const selId = which === "community" ? "community-nav-dest-select" : "nav-dest-select";
  const nav = which === "community" ? state.communityNavigator : state.tripNavigator;
  const sel = document.getElementById(selId);
  if (!sel || !nav || !sel.value) return;
  const [lat, lng] = sel.value.split(",").map(Number);
  const label = sel.options[sel.selectedIndex]?.text || "Destination";
  nav.setDestination(lat, lng, label, false);
}

function navigateToPoint(which, lat, lng, label) {
  const nav = which === "community" ? state.communityNavigator : state.tripNavigator;
  if (!nav) return;
  nav.setDestination(lat, lng, label, true);
  nav.startNavigation();
}

function handleNavigatorLocationLock(lat, lng, accuracy) {
  state.userLat = Number(lat.toFixed(6));
  state.userLng = Number(lng.toFixed(6));
  state.gpsAccuracyM = accuracy ? Math.round(accuracy) : null;
  state.gpsEnabled = true;
  updateGpsUiControls();
  updateAreaReadout();

  const now = Date.now();
  if (state.user && now - state.lastServerGpsSyncAt >= 12000) {
    state.lastServerGpsSyncAt = now;
    apiFetch("/api/users/gps", {
      method: "POST",
      body: JSON.stringify({ gps_enabled: true, lat: state.userLat, lng: state.userLng }),
    }).then(({ ok, data }) => {
      if (ok && data.user) {
        const cityChanged = state.city !== data.user.city;
        state.user = data.user;
        applyUserLocationToState(data.user);
        updateAreaReadout();
        if (cityChanged) refreshAllAreaData();
      }
    });
  }
}

function updateGpsUiControls() {
  const btn = document.getElementById("gps-power-btn");
  const lbl = document.getElementById("gps-power-label");
  if (btn && lbl) {
    btn.classList.toggle("on", state.gpsEnabled);
    btn.setAttribute("aria-pressed", state.gpsEnabled ? "true" : "false");
    lbl.textContent = state.gpsEnabled ? "GPS: ON" : "GPS: OFF";
  }
  const reqChk = document.getElementById("req-gps-enable");
  if (reqChk) reqChk.checked = state.gpsEnabled;
}

function updateAreaReadout() {
  const parts = [state.city, state.district !== state.city ? state.district : "", state.stateName, state.pincode].filter(Boolean);
  const fullLoc = parts.join(", ");

  const lockedPill = document.getElementById("locked-location-pill");
  if (lockedPill) {
    lockedPill.textContent = state.pincode ? `${state.city} • ${state.pincode}` : state.city;
    lockedPill.title = fullLoc;
  }

  const areaEl = document.getElementById("area-name");
  if (areaEl && !areaEl.value) areaEl.value = state.areaName || fullLoc;

  const readout = document.getElementById("gps-coord-readout");
  if (readout) {
    const accTxt = state.gpsAccuracyM ? ` • ±${state.gpsAccuracyM}m` : "";
    readout.textContent = state.gpsEnabled
      ? `GPS ON (${fullLoc}): ${state.userLat.toFixed(5)}, ${state.userLng.toFixed(5)}${accTxt}`
      : `GPS OFF (Locked Area: ${fullLoc})`;
  }

  const activeCityMetric = document.getElementById("m-active-city");
  if (activeCityMetric) activeCityMetric.textContent = state.pincode ? `${state.city} (${state.pincode})` : state.city;
  const mapCityLabel = document.getElementById("map-city-label");
  if (mapCityLabel) mapCityLabel.textContent = fullLoc;
  const rosterCityLabel = document.getElementById("roster-city-label");
  if (rosterCityLabel) rosterCityLabel.textContent = fullLoc;
}

/* -------------------- MASTER DEVICE GPS BUTTON & AUTO-CITY TRACKING -------------------- */

async function toggleMasterGPS() {
  state.gpsEnabled = !state.gpsEnabled;
  updateGpsUiControls();
  if (state.gpsEnabled) {
    showToast("GPS ON — starting exact device location tracking...");
    await enableAndLockDeviceGPS(false);
  } else {
    stopMasterGPSWatch();
    await apiFetch("/api/users/gps", {
      method: "POST",
      body: JSON.stringify({ gps_enabled: false }),
    });
    updateAreaReadout();
    showToast("GPS turned OFF (locked to last saved area).");
  }
}

function syncReqGpsCheckbox() {
  const checked = document.getElementById("req-gps-enable").checked;
  if (checked !== state.gpsEnabled) {
    toggleMasterGPS();
  }
}

function stopMasterGPSWatch() {
  if (state.masterWatchId !== null && navigator.geolocation) {
    navigator.geolocation.clearWatch(state.masterWatchId);
    state.masterWatchId = null;
  }
}

async function applyExactGpsCoords(lat, lng, accuracy, silent = false) {
  const prevCity = state.city;
  const movedMeters = haversineMeters(state.userLat, state.userLng, lat, lng);
  state.userLat = Number(lat.toFixed(6));
  state.userLng = Number(lng.toFixed(6));
  state.gpsAccuracyM = accuracy ? Math.round(accuracy) : null;
  state.gpsEnabled = true;
  updateGpsUiControls();

  const { ok, data } = await apiFetch("/api/users/gps", {
    method: "POST",
    body: JSON.stringify({ gps_enabled: true, lat: state.userLat, lng: state.userLng }),
  });

  if (ok && data.user) {
    state.user = data.user;
    applyUserLocationToState(data.user);
    updateAreaReadout();
    // Always re-render maps immediately with exact user coordinates
    renderLiveStreetMap(state.activeRequest);
    if (movedMeters > 150 || prevCity !== state.city || !silent) {
      await refreshAllAreaData();
    }
    if (!silent) {
      const cityChangedNote = prevCity && prevCity !== state.city ? ` (City auto-updated to ${state.city}!)` : "";
      showToast(`Exact GPS Locked: ${state.city} (${state.userLat.toFixed(5)}, ${state.userLng.toFixed(5)})${cityChangedNote}`);
    }
  }
}

function enableAndLockDeviceGPS(silent = false) {
  return new Promise((resolve) => {
    if (!navigator.geolocation) {
      if (!silent) showToast("Device GPS not supported by this browser.");
      resolve(false);
      return;
    }
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        await applyExactGpsCoords(pos.coords.latitude, pos.coords.longitude, pos.coords.accuracy, silent);
        startMasterGPSWatch(true);
        document.getElementById("location-modal")?.classList.add("hidden");
        resolve(true);
      },
      (err) => {
        if (!silent) {
          const msg = err?.code === 1
            ? "Location permission denied. Please allow GPS access in your browser or update address manually."
            : `Unable to lock satellite GPS right now; using ${state.city} coordinates.`;
          showToast(msg, 4500);
        }
        resolve(false);
      },
      { enableHighAccuracy: true, maximumAge: 0, timeout: 15000 }
    );
  });
}

function startMasterGPSWatch(silent = true) {
  if (!navigator.geolocation || state.masterWatchId !== null) return;
  state.masterWatchId = navigator.geolocation.watchPosition(
    async (pos) => {
      if (!state.gpsEnabled || !state.user) return;
      const lat = pos.coords.latitude;
      const lng = pos.coords.longitude;
      const movedM = haversineMeters(state.userLat, state.userLng, lat, lng);
      if (movedM >= 80) {
        await applyExactGpsCoords(lat, lng, pos.coords.accuracy, silent);
      } else {
        state.userLat = Number(lat.toFixed(6));
        state.userLng = Number(lng.toFixed(6));
        state.gpsAccuracyM = pos.coords.accuracy ? Math.round(pos.coords.accuracy) : null;
        updateAreaReadout();
        renderLiveStreetMap(state.activeRequest);
      }
    },
    () => { /* silent watch fallback */ },
    { enableHighAccuracy: true, maximumAge: 5000, timeout: 15000 }
  );
}

function openLocationModal() {
  document.getElementById("upd-country").value = state.country || "India";
  document.getElementById("upd-state").value = state.stateName || "";
  document.getElementById("upd-district").value = state.district || "";
  document.getElementById("upd-city").value = state.city || "";
  document.getElementById("upd-pincode").value = state.pincode || "";
  document.getElementById("location-modal").classList.remove("hidden");
}

function closeLocationModal() {
  document.getElementById("location-modal").classList.add("hidden");
}

async function saveManualLocation(e) {
  e.preventDefault();
  const payload = {
    gps_enabled: state.gpsEnabled,
    country: document.getElementById("upd-country").value.trim(),
    state: document.getElementById("upd-state").value.trim(),
    district: document.getElementById("upd-district").value.trim(),
    city: document.getElementById("upd-city").value.trim(),
    pincode: document.getElementById("upd-pincode").value.trim(),
  };
  const { ok, data } = await apiFetch("/api/users/gps", { method: "POST", body: JSON.stringify(payload) });
  if (!ok) {
    showToast(data.error || "Could not update location");
    return;
  }
  state.user = data.user;
  applyUserLocationToState(data.user);
  closeLocationModal();
  updateAreaReadout();
  await refreshAllAreaData();
  renderLiveStreetMap(state.activeRequest);
  showToast(`Area locked to ${state.city}, ${state.district} (${state.pincode})!`);
}

function switchTab(tabName) {
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
  document.querySelectorAll(".nav-btn").forEach((b) => {
    const active = b.dataset.tab === tabName;
    b.classList.toggle("active", active);
    b.setAttribute("aria-selected", active ? "true" : "false");
  });
  const panel = document.getElementById(`tab-${tabName}`);
  if (panel) panel.classList.add("active");

  if (tabName === "mission") {
    renderLiveStreetMap(state.activeRequest);
    refreshMissions(state.activeRequestId);
    setTimeout(() => {
      if (state.tripMap) state.tripMap.invalidateSize(true);
    }, 220);
  }
  if (tabName === "helper") {
    loadCaptainRoster();
    refreshMissions(state.activeRequestId, true);
  }
  if (tabName === "community") {
    loadResources();
    setTimeout(() => {
      if (state.communityMap) state.communityMap.invalidateSize(true);
    }, 220);
  }
  if (tabName === "admin" && state.user?.role === "community_admin") loadAdminOverview();
}

/* -------------------- OVERVIEW & REQUEST FLOW -------------------- */

function setPrompt(text) {
  document.getElementById("raw-text").value = text;
  analyzePreview();
}

function debouncedAnalyze() {
  clearTimeout(state.analyzeTimer);
  state.analyzeTimer = setTimeout(analyzePreview, 320);
}

async function analyzePreview() {
  const raw_text = document.getElementById("raw-text").value.trim();
  if (!raw_text) return;
  const { ok, data } = await apiFetch("/api/requests/analyze", {
    method: "POST",
    body: JSON.stringify({
      raw_text,
      need_type: document.getElementById("need-category").value || null,
      female_helper_preferred: document.getElementById("female-pref").checked,
      channel: document.getElementById("channel-select").value,
    }),
  });
  if (!ok) return;

  const interp = data.ai_interpretation;
  const risk = data.risk_assessment;
  const badge = document.getElementById("preview-risk-badge");
  badge.textContent = `${risk.risk_tier} (${risk.risk_score})`;
  badge.className = `risk-badge ${risk.risk_tier.toLowerCase()}`;

  document.getElementById("preview-details").innerHTML = `
    <div><strong>Need:</strong> ${escapeHtml(interp.need_type.replace("_", " "))}</div>
    <div><strong>Confidence:</strong> ${Math.round(interp.confidence * 100)}%</div>
    <div><strong>Skills:</strong> ${escapeHtml(interp.skills_required.join(", "))}</div>
    <div><strong>Language:</strong> ${escapeHtml(interp.language_preference)}</div>
    <div><strong>Tasks:</strong> ${escapeHtml(interp.tasks.join(" • "))}</div>
    <div><strong>Engine:</strong> ${escapeHtml(interp.provider)}</div>
  `;
}

function toggleVoiceInput() {
  const statusEl = document.getElementById("voice-status");
  const btn = document.getElementById("voice-btn");
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;

  if (!SpeechRecognition) {
    setPrompt("Mujhe madad chahiye, mere papa gir gaye hain!");
    statusEl.textContent = "Simulated Hinglish voice transcript loaded.";
    return;
  }

  if (state.isRecording && state.recognition) {
    state.recognition.stop();
    return;
  }

  const rec = new SpeechRecognition();
  rec.lang = "en-IN";
  rec.onstart = () => {
    state.isRecording = true;
    btn.classList.add("recording");
    statusEl.textContent = "Listening...";
  };
  rec.onresult = (e) => {
    const transcript = e.results[0][0].transcript;
    document.getElementById("channel-select").value = "voice";
    setPrompt(transcript);
    statusEl.textContent = `Voice captured: "${transcript}"`;
  };
  rec.onend = () => {
    state.isRecording = false;
    btn.classList.remove("recording");
  };
  state.recognition = rec;
  rec.start();
}

async function submitHelpRequest(e) {
  e.preventDefault();
  const payload = {
    guardian_id: document.getElementById("family-circle").checked ? state.user?.id : null,
    beneficiary_name: document.getElementById("beneficiary-name").value.trim(),
    country: state.country,
    state: state.stateName,
    district: state.district,
    city: state.city,
    pincode: state.pincode,
    gps_enabled: state.gpsEnabled,
    area_name: document.getElementById("area-name").value.trim() || state.areaName,
    lat: state.userLat,
    lng: state.userLng,
    raw_text: document.getElementById("raw-text").value.trim(),
    need_type: document.getElementById("need-category").value || null,
    radius_km: parseFloat(document.getElementById("radius-km").value),
    channel: document.getElementById("channel-select").value,
    female_helper_preferred: document.getElementById("female-pref").checked,
    force_emergency: document.getElementById("force-emergency").checked,
  };

  const { ok, data } = await apiFetch("/api/requests", { method: "POST", body: JSON.stringify(payload) });
  if (!ok) {
    showToast(data.error || "Request blocked by Safety Guardian AI", 4500);
    return;
  }

  const notifiedNames = (data.captain_sms_alerts || []).map((a) => a.captain).join(", ");
  showToast(`Request #${data.request.id} live in ${state.city}! SMS sent to: ${notifiedNames || "Area Captains"}`);
  renderMatchResults(data);
  refreshMissions(data.request.id);
  loadSmsInbox();
}

function renderMatchResults(data) {
  const req = data.request;
  const risk = data.risk_assessment;
  const matches = data.matches || [];
  const smsAlerts = data.captain_sms_alerts || [];

  state.activeRequestId = req.id;
  state.activeRequest = req;
  document.getElementById("active-request-badge").textContent = `Request #${req.id} • ${req.city} • ${risk.risk_tier}`;

  const summary = document.getElementById("match-summary");
  summary.classList.remove("hidden");
  summary.innerHTML = `
    <div class="ai-preview-box" style="margin-top:0; margin-bottom:0.85rem;">
      <div class="preview-title">
        <span>AI Plan (${escapeHtml(req.city)}): ${escapeHtml(req.need_type.replace("_", " ").toUpperCase())}</span>
        <span class="risk-badge ${escapeHtml(risk.risk_tier.toLowerCase())}">${escapeHtml(risk.risk_tier)}</span>
      </div>
      <div class="muted">${escapeHtml(risk.risk_reasons.join(" • "))}</div>
      ${smsAlerts.length ? `<div style="margin-top:0.45rem; color:#38bdf8; font-size:0.78rem;"><strong>SMS Dispatched ONLY to ${escapeHtml(req.city)} Captains:</strong> ${escapeHtml(smsAlerts.map((s) => `${s.captain} (${s.distance_km}km)`).join(", "))}</div>` : ""}
      ${req.start_pin ? `<div style="margin-top:0.45rem; color:#fcd34d;"><strong>Your Secret 4-Digit Start-Help PIN:</strong> ${escapeHtml(req.start_pin)}</div>` : ""}
    </div>
  `;

  if (risk.risk_tier === "RED" || req.status === "SOS_ESCALATED") {
    activateSOSVisuals(`Request #${req.id} (${req.city} • ${req.beneficiary_name}): Area Responders & 112 alerted!`);
  }

  const list = document.getElementById("matched-helpers-list");
  if (!matches.length) {
    list.innerHTML = `<div class="empty-state">No available Captains found in ${escapeHtml(req.city)} within ${escapeHtml(req.radius_km)} km. Try increasing radius or onboarding a Captain in your area.</div>`;
    return;
  }

  list.innerHTML = matches.map((m) => `
    <div class="helper-card">
      <div class="helper-card-top">
        <div>
          <div class="helper-name">${escapeHtml(m.name)}</div>
          <div class="muted">${escapeHtml(m.area_name)} • ${escapeHtml(m.distance_km)} km away • ~${escapeHtml(m.eta_minutes)} min ETA</div>
        </div>
        <span class="match-score-pill">${escapeHtml(m.match_score)}% Match</span>
      </div>
      <div class="badge-row">
        <span class="mini-badge shield">&#128737; ${escapeHtml(m.verification.gov_id_type || "Govt ID")} ${m.verification.police_verified ? "+ Police Check" : ""}</span>
        <span class="mini-badge">&#9733; ${escapeHtml(m.trust_score)}/5 (${escapeHtml(m.completed_requests)} helped)</span>
        <span class="mini-badge">Relay: ${escapeHtml(m.phone_masked)}</span>
        <span class="mini-badge">Code: ${escapeHtml(m.humannet_code || m.safety_tag_id)}</span>
      </div>
      <div class="factor-bars">
        <div>Distance ${escapeHtml(m.factor_breakdown.distance)}%<div class="bar-track"><div class="bar-fill" style="width:${Number(m.factor_breakdown.distance)}%"></div></div></div>
        <div>Skill ${escapeHtml(m.factor_breakdown.skill)}%<div class="bar-track"><div class="bar-fill" style="width:${Number(m.factor_breakdown.skill)}%"></div></div></div>
        <div>Safety ${escapeHtml(m.factor_breakdown.safety)}%<div class="bar-track"><div class="bar-fill" style="width:${Number(m.factor_breakdown.safety)}%"></div></div></div>
      </div>
      <div style="display:flex; justify-content:space-between; align-items:center; gap:0.5rem;">
        <small class="muted">${escapeHtml(m.rationale)}</small>
        <button type="button" class="btn btn-primary btn-sm" onclick="assignHelper(${req.id}, ${m.helper_id})">
          ${req.assigned_helper_id === m.helper_id ? "Assigned" : "Dispatch & Send PIN"}
        </button>
      </div>
    </div>
  `).join("");
}

async function assignHelper(requestId, helperId) {
  const { ok, data } = await apiFetch(`/api/requests/${requestId}/assign`, {
    method: "POST",
    body: JSON.stringify({ helper_id: helperId }),
  });
  if (!ok) {
    showToast(data.error || "Unable to assign Captain");
    return;
  }
  showToast(`Captain dispatched! SMS sent with 4-digit Start-Help PIN: ${data.request.start_pin}`, 5000);
  await loadSmsInbox();
  await loadMissionDetail(requestId);
  switchTab("mission");
}

async function runElderlyFallDemo() {
  switchTab("request");
  const demoText = `70 saal ki dadi ${state.city} mein ghar par gir gayi hain! Akeeli hain aur turant first-aid help chahiye.`;
  setPrompt(demoText);
  document.getElementById("beneficiary-name").value = "Kamla Devi (Dadi, 70 yrs)";
  document.getElementById("female-pref").checked = true;
  document.getElementById("family-circle").checked = true;

  const { ok, data } = await apiFetch("/api/requests", {
    method: "POST",
    body: JSON.stringify({
      guardian_id: state.user?.id,
      beneficiary_name: "Kamla Devi (Dadi, 70 yrs)",
      raw_text: demoText,
      channel: "web",
      country: state.country,
      state: state.stateName,
      district: state.district,
      city: state.city,
      pincode: state.pincode,
      gps_enabled: true,
      lat: state.userLat,
      lng: state.userLng,
      female_helper_preferred: true,
      auto_assign_emergency: true,
    }),
  });
  if (ok) {
    renderMatchResults(data);
    await refreshMissions(data.request.id);
    await loadSmsInbox();
    showToast(`Red Emergency Demo active in ${state.city}: Local responders alerted via SMS & 4-digit PIN issued!`);
  }
}

/* -------------------- DISTINCT MAP MARKERS, STREET GPS & CANVAS FALLBACK -------------------- */

function createMyLocationMarkerIcon() {
  const html = `
    <div class="hn-marker-wrap" title="Your Exact Location">
      <svg width="32" height="32" viewBox="0 0 32 32" fill="none" aria-hidden="true">
        <circle cx="16" cy="16" r="14" fill="rgba(14,165,233,0.24)" stroke="#38BDF8" stroke-width="2"/>
        <circle cx="16" cy="16" r="8" fill="#0EA5E9" stroke="#FFFFFF" stroke-width="2.5"/>
        <circle cx="16" cy="13.5" r="2.2" fill="#FFFFFF"/>
        <path d="M12.2 19.5C12.8 17.6 14.2 16.8 16 16.8C17.8 16.8 19.2 17.6 19.8 19.5" stroke="#FFFFFF" stroke-width="1.8" stroke-linecap="round"/>
      </svg>
      <span class="hn-marker-label" style="border-color:#38bdf8; color:#bae6fd;">YOU</span>
    </div>
  `;
  return L.divIcon({ className: "", html, iconSize: [44, 44], iconAnchor: [22, 22] });
}

function createAreaCaptainMarkerIcon(labelText, isEnRoute = false) {
  const fill = isEnRoute ? "#F59E0B" : "#10B981";
  const ring = isEnRoute ? "rgba(245,158,11,0.30)" : "rgba(16,185,129,0.26)";
  const shortName = escapeHtml((labelText || "Captain").split(" ").slice(0, 2).join(" "));
  const html = `
    <div class="hn-marker-wrap">
      <svg width="28" height="28" viewBox="0 0 28 28" fill="none" aria-hidden="true">
        <circle cx="14" cy="14" r="12" fill="${ring}"/>
        <path d="M14 3L22 6.8V13.4C22 18.4 18.6 22.8 14 24.5C9.4 22.8 6 18.4 6 13.4V6.8L14 3Z" fill="${fill}" stroke="#FFFFFF" stroke-width="2"/>
        <path d="M10.8 14L13 16.2L17.4 11.8" stroke="#FFFFFF" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
      </svg>
      <span class="hn-marker-label" style="border-color:${fill};">${shortName}</span>
    </div>
  `;
  return L.divIcon({ className: "", html, iconSize: [52, 42], iconAnchor: [26, 20] });
}

function attachTileLayerWithFallback(map) {
  const osm = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: "&copy; OpenStreetMap contributors",
    maxZoom: 19,
  });
  let switched = false;
  osm.on("tileerror", () => {
    if (switched) return;
    switched = true;
    L.tileLayer("https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png", {
      attribution: "&copy; OpenStreetMap &copy; CARTO",
      maxZoom: 19,
    }).addTo(map);
  });
  osm.addTo(map);
}

function renderCanvasStreetFallback(container, userLat, userLng, captains, assignedCap, resources) {
  container.innerHTML = "";
  const canvas = document.createElement("canvas");
  canvas.width = container.clientWidth || 540;
  canvas.height = 310;
  canvas.style.width = "100%";
  canvas.style.height = "100%";
  canvas.style.display = "block";
  canvas.style.borderRadius = "10px";
  container.appendChild(canvas);

  const ctx = canvas.getContext("2d");
  const w = canvas.width;
  const h = canvas.height;
  ctx.fillStyle = "#060d1c";
  ctx.fillRect(0, 0, w, h);

  // Street grid background
  ctx.strokeStyle = "rgba(56,189,248,0.12)";
  ctx.lineWidth = 1;
  for (let x = 20; x < w; x += 36) {
    ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke();
  }
  for (let y = 20; y < h; y += 36) {
    ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke();
  }

  const pts = [{ lat: userLat, lng: userLng }];
  (captains || []).forEach((c) => pts.push({ lat: Number(c.lat), lng: Number(c.lng) }));
  if (assignedCap) pts.push({ lat: Number(assignedCap.lat), lng: Number(assignedCap.lng) });
  (resources || []).forEach((r) => pts.push({ lat: Number(r.lat), lng: Number(r.lng) }));

  const lats = pts.map((p) => p.lat);
  const lngs = pts.map((p) => p.lng);
  const minLat = Math.min(...lats) - 0.008;
  const maxLat = Math.max(...lats) + 0.008;
  const minLng = Math.min(...lngs) - 0.008;
  const maxLng = Math.max(...lngs) + 0.008;
  const proj = (lat, lng) => ({
    x: 40 + ((lng - minLng) / Math.max(0.001, maxLng - minLng)) * (w - 80),
    y: h - 36 - ((lat - minLat) / Math.max(0.001, maxLat - minLat)) * (h - 72),
  });

  const me = proj(userLat, userLng);
  // Route line to assigned captain
  if (assignedCap) {
    const capPt = proj(assignedCap.lat, assignedCap.lng);
    ctx.setLineDash([6, 5]);
    ctx.strokeStyle = "#10b981";
    ctx.lineWidth = 2.5;
    ctx.beginPath(); ctx.moveTo(capPt.x, capPt.y); ctx.lineTo(me.x, me.y); ctx.stroke();
    ctx.setLineDash([]);
  }

  // Resources
  (resources || []).forEach((r) => {
    const p = proj(r.lat, r.lng);
    ctx.fillStyle = r.category === "clinic" || r.category === "blood_bank" ? "#ef4444" : "#f59e0b";
    ctx.beginPath(); ctx.arc(p.x, p.y, 4.5, 0, Math.PI * 2); ctx.fill();
  });

  // Area Captains (Green Diamond Shields)
  (captains || []).forEach((c) => {
    const p = proj(c.lat, c.lng);
    ctx.fillStyle = "#10b981";
    ctx.strokeStyle = "#fff";
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(p.x, p.y - 7); ctx.lineTo(p.x + 7, p.y); ctx.lineTo(p.x, p.y + 7); ctx.lineTo(p.x - 7, p.y);
    ctx.closePath(); ctx.fill(); ctx.stroke();
    ctx.fillStyle = "#cbd5e1";
    ctx.font = "10px Inter, sans-serif";
    ctx.fillText(c.name.split(" ")[0], p.x + 9, p.y + 3);
  });

  // Assigned En-Route Captain (Amber Pulse)
  if (assignedCap) {
    const p = proj(assignedCap.lat, assignedCap.lng);
    ctx.fillStyle = "#f59e0b";
    ctx.beginPath(); ctx.arc(p.x, p.y, 8, 0, Math.PI * 2); ctx.fill();
    ctx.strokeStyle = "#fff"; ctx.lineWidth = 2; ctx.stroke();
  }

  // My Exact Location (Cyan User Pin)
  ctx.fillStyle = "rgba(56,189,248,0.28)";
  ctx.beginPath(); ctx.arc(me.x, me.y, 16, 0, Math.PI * 2); ctx.fill();
  ctx.fillStyle = "#0ea5e9";
  ctx.beginPath(); ctx.arc(me.x, me.y, 8, 0, Math.PI * 2); ctx.fill();
  ctx.strokeStyle = "#fff"; ctx.lineWidth = 2.5; ctx.stroke();
  ctx.fillStyle = "#bae6fd";
  ctx.font = "bold 11px Inter, sans-serif";
  ctx.fillText("YOU", me.x + 12, me.y + 4);
}

/* -------------------- LIVE STREET GPS TRACKING, PIN & SOS -------------------- */

async function refreshMissions(selectId = null, silent = false) {
  const { ok, data } = await apiFetch("/api/requests");
  if (!ok) return;
  const list = data.requests || [];
  const select = document.getElementById("mission-select");
  const prevVal = select.value;
  select.innerHTML = list.length
    ? list.map((r) => `<option value="${r.id}">#${r.id} [${escapeHtml(r.city)} • ${escapeHtml(r.risk_tier)}] ${escapeHtml(r.need_type)} — ${escapeHtml(r.status)}</option>`).join("")
    : `<option value="">No missions yet (Live GPS Map Active)</option>`;

  const targetId = selectId || state.activeRequestId || (list[0] && list[0].id);
  if (targetId && list.some((r) => r.id === Number(targetId))) {
    select.value = String(targetId);
    await loadMissionDetail(targetId, silent);
  } else {
    state.activeRequest = null;
    if (prevVal && list.some((r) => r.id === Number(prevVal))) {
      select.value = prevVal;
    }
    renderLiveStreetMap(null);
  }
  renderIncomingCaptainDuties(list);
}

async function loadMissionDetail(requestId, silent = false) {
  if (!requestId) {
    renderLiveStreetMap(null);
    return;
  }
  state.activeRequestId = Number(requestId);
  const { ok, data } = await apiFetch(`/api/requests/${requestId}`);
  if (!ok) {
    renderLiveStreetMap(null);
    return;
  }

  const req = data.request;
  state.activeRequest = req;
  const isCaptain = state.user && (state.user.role === "helper" || state.user.role === "responder");

  const statusPill = document.getElementById("mission-status-pill");
  statusPill.textContent = `${req.status} (${req.city} • ${req.risk_tier})`;
  statusPill.className = `status-pill ${req.risk_tier === "RED" || req.status === "SOS_ESCALATED" ? "red" : "green"}`;

  const pinDisplay = document.getElementById("display-start-pin");
  const roleHint = document.getElementById("pin-role-hint");
  if (isCaptain) {
    roleHint.textContent = "Hidden from Captain — ask Requester for their 4-digit PIN at doorstep:";
    pinDisplay.textContent = req.pin_verified ? "VERIFIED" : "****";
  } else {
    roleHint.textContent = "Your Secret 4-Digit PIN (also sent via SMS):";
    pinDisplay.textContent = req.start_pin || "WAIT";
  }
  document.getElementById("share-token-text").textContent = `Family Live Token: ${req.live_share_token || "--"}`;

  const pinStatus = document.getElementById("pin-status-badge");
  pinStatus.textContent = req.pin_verified ? "WORK ENABLED" : (req.assigned_helper_id ? "AWAITING DOORSTEP PIN" : "AWAITING CAPTAIN");

  const sosPanel = document.getElementById("sos-dispatch-panel");
  if (req.status === "SOS_ESCALATED" && data.emergency_alerts?.length) {
    const latest = data.emergency_alerts[0];
    sosPanel.classList.remove("hidden");
    const respondersHtml = (latest.notified_responders || [])
      .map((r) => `${escapeHtml(r.name)} (${escapeHtml(r.distance_km)} km, ~${escapeHtml(r.eta_minutes)}m)`)
      .join(" • ");
    const servicesHtml = (latest.official_services || []).map((s) => escapeHtml(s.service)).join(" • ");
    document.getElementById("sos-dispatch-details").innerHTML = `
      <div><strong>Responders Alerted:</strong> ${respondersHtml || "Nearest team"}</div>
      <div><strong>Official Services:</strong> ${servicesHtml}</div>
    `;
    document.getElementById("resolve-sos-btn").classList.toggle("hidden", isCaptain);
    if (!silent) activateSOSVisuals(`Request #${req.id} (${req.city}) SOS ACTIVE — Responders & 112 notified.`);
  } else {
    sosPanel.classList.add("hidden");
    document.getElementById("sos-banner").classList.add("hidden");
  }

  const shieldEl = document.getElementById("assigned-helper-shield");
  if (data.assigned_helper) {
    const h = data.assigned_helper;
    shieldEl.innerHTML = `
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:0.5rem;">
        <div>
          <strong>${escapeHtml(h.name)}</strong> <span class="mini-badge shield">${escapeHtml(h.verification.badge)}</span>
          <div class="muted">Code: ${escapeHtml(h.humannet_code)} • ID: ${escapeHtml(h.verification.gov_id_number_masked || "Verified")} • Relay: ${escapeHtml(h.phone_masked)}</div>
        </div>
        <span class="mini-badge">Check-In: ${escapeHtml(req.checkin_status)}</span>
      </div>
    `;
  } else {
    shieldEl.innerHTML = `<span class="muted">Waiting for Captain to accept request #${req.id}.</span>`;
  }

  renderLiveStreetMap(req);
  if (!silent) loadChatMessages(requestId);
}

function renderLiveStreetMap(req) {
  const container = document.getElementById("trip-leaflet-map");
  if (!container) return;

  const myLat = Number(req?.lat || state.userLat);
  const myLng = Number(req?.lng || state.userLng);
  const hasEnRoute = Boolean(req && req.assigned_helper_id && req.helper_lat != null && req.helper_lng != null);
  const hLat = hasEnRoute ? Number(req.helper_lat) : null;
  const hLng = hasEnRoute ? Number(req.helper_lng) : null;

  let telemetryHtml = `
    <span>Area: ${escapeHtml(req?.city || state.city)}</span>
    <span>My Exact GPS: ${myLat.toFixed(5)}, ${myLng.toFixed(5)}</span>
    <span>Area Captains: ${state.helpers.length}</span>
  `;
  if (hasEnRoute) {
    const distKm = haversineMeters(myLat, myLng, hLat, hLng) / 1000;
    const distDisplay = distKm < 1 ? `${Math.round(distKm * 1000)} m` : `${distKm.toFixed(2)} km`;
    const eta = Math.max(1, Math.round(distKm * 3));
    telemetryHtml += `<span>En-Route Distance: ${distDisplay} (~${eta} min ETA)</span><span>Check-In: ${escapeHtml(req.checkin_status)}</span>`;
  } else {
    telemetryHtml += `<span>GPS Status: ${state.gpsEnabled ? "LIVE LOCKED" : "MANUAL ZONE"}</span>`;
  }
  document.getElementById("gps-telemetry-strip").innerHTML = telemetryHtml;

  if (typeof L === "undefined") {
    renderCanvasStreetFallback(
      container,
      myLat,
      myLng,
      state.helpers,
      hasEnRoute ? { lat: hLat, lng: hLng } : null,
      state.resources
    );
    return;
  }

  // Initialize Leaflet map once cleanly with floating LiveGpsNavigator controls
  if (!state.tripMap) {
    const map = L.map(container, { zoomControl: false }).setView([myLat, myLng], 15);
    state.tripMap = map;
    attachTileLayerWithFallback(map);

    const areaCapsGroup = L.layerGroup().addTo(map);
    const resGroup = L.layerGroup().addTo(map);
    const capMarker = L.marker([myLat, myLng], { icon: createAreaCaptainMarkerIcon("Assigned Captain", true), zIndexOffset: 400 });
    const trailLine = L.polyline([], { color: "#38bdf8", weight: 4, opacity: 0.9 }).addTo(map);
    const routeLine = L.polyline([], { color: "#10b981", weight: 3, dashArray: "7 6" }).addTo(map);
    const fallbackReqMarker = L.marker([myLat, myLng], { icon: createMyLocationMarkerIcon(), zIndexOffset: 500 }).addTo(map);

    state.tripLayers = {
      reqMarker: fallbackReqMarker,
      capMarker,
      trailLine,
      routeLine,
      areaCapsGroup,
      resGroup,
      lastKey: null,
    };

    if (typeof LiveGpsNavigator !== "undefined") {
      state.tripNavigator = new LiveGpsNavigator({
        map,
        frameEl: container.closest(".map-frame"),
        hudEl: document.getElementById("trip-nav-hud"),
        destSelectEl: document.getElementById("nav-dest-select"),
        onLocationLock: (lat, lng, acc) => {
          if (state.tripMap?.hasLayer(fallbackReqMarker)) {
            state.tripMap.removeLayer(fallbackReqMarker);
          }
          handleNavigatorLocationLock(lat, lng, acc);
        },
        onNotify: (msg, isErr) => showToast(msg, isErr ? 4800 : 3400),
      });
    }
    setTimeout(() => map.invalidateSize(true), 120);
  }

  const layers = state.tripLayers;
  // Only show fallback saved-profile marker if LiveGpsNavigator hasn't locked exact device GPS yet
  if (!state.tripNavigator?.currentPos) {
    if (!state.tripMap.hasLayer(layers.reqMarker)) layers.reqMarker.addTo(state.tripMap);
    layers.reqMarker.setLatLng([myLat, myLng]).bindPopup(
      `<b>Saved Area Location</b><br>${escapeHtml(state.city)}${state.pincode ? ` (${escapeHtml(state.pincode)})` : ""}<br>Click <b>My Location</b> for exact device GPS.`
    );
  } else if (state.tripMap.hasLayer(layers.reqMarker)) {
    state.tripMap.removeLayer(layers.reqMarker);
  }

  // Render ONLY Captains in user's locked area with distinct Captain Shield symbol
  layers.areaCapsGroup.clearLayers();
  const boundsPts = [[myLat, myLng]];
  (state.helpers || []).forEach((cap) => {
    if (req && cap.id === req.assigned_helper_id && hasEnRoute) return;
    const cLat = Number(cap.lat);
    const cLng = Number(cap.lng);
    boundsPts.push([cLat, cLng]);
    const safeCapName = escapeHtml(cap.name);
    L.marker([cLat, cLng], { icon: createAreaCaptainMarkerIcon(cap.name, false) })
      .addTo(layers.areaCapsGroup)
      .bindPopup(
        `<b>Captain: ${safeCapName}</b><br>Code: ${escapeHtml(cap.humannet_code)}<br>${escapeHtml(cap.area_name)}<br>Skills: ${escapeHtml((cap.skills || []).join(", "))}<br>` +
        `<button type="button" class="btn btn-xs btn-primary js-nav-here-btn" style="margin-top:6px;" data-which="trip" data-lat="${cLat}" data-lng="${cLng}" data-label="${safeCapName}">Navigate Here</button>`
      );
  });

  if (hasEnRoute) {
    const trail = (req.captain_gps_history && req.captain_gps_history.length) ? req.captain_gps_history : [[hLat, hLng]];
    if (!state.tripMap.hasLayer(layers.capMarker)) layers.capMarker.addTo(state.tripMap);
    layers.capMarker.setIcon(createAreaCaptainMarkerIcon("Assigned Captain", true));
    layers.capMarker.setLatLng([hLat, hLng]).bindPopup(
      `<b>Assigned En-Route Captain</b><br>GPS: ${hLat.toFixed(5)}, ${hLng.toFixed(5)}<br>` +
      `<button type="button" class="btn btn-xs btn-primary js-nav-here-btn" style="margin-top:6px;" data-which="trip" data-lat="${hLat}" data-lng="${hLng}" data-label="Assigned Captain">Navigate Here</button>`
    );
    layers.trailLine.setLatLngs(trail);
    layers.routeLine.setLatLngs([[hLat, hLng], [myLat, myLng]]);
    boundsPts.push([hLat, hLng]);
  } else {
    if (state.tripMap.hasLayer(layers.capMarker)) state.tripMap.removeLayer(layers.capMarker);
    layers.trailLine.setLatLngs([]);
    layers.routeLine.setLatLngs([]);
  }

  // Render nearby clinics & police
  layers.resGroup.clearLayers();
  (state.resources || [])
    .filter((r) => r.category === "clinic" || r.category === "police")
    .forEach((res) => {
      const rLat = Number(res.lat);
      const rLng = Number(res.lng);
      const safeResName = escapeHtml(res.name);
      L.circleMarker([rLat, rLng], { radius: 6, color: res.category === "clinic" ? "#ef4444" : "#f59e0b", fillOpacity: 0.9 })
        .addTo(layers.resGroup)
        .bindPopup(
          `<b>${safeResName}</b><br>${escapeHtml(res.category.toUpperCase())} • ${escapeHtml(res.phone)}<br>` +
          `<button type="button" class="btn btn-xs btn-primary js-nav-here-btn" style="margin-top:6px;" data-which="trip" data-lat="${rLat}" data-lng="${rLng}" data-label="${safeResName}">Navigate Here</button>`
        );
    });

  // Respect user's manual map exploration & active navigation: only fitBounds if user hasn't dragged away
  const viewKey = `${req?.id || "none"}:${myLat.toFixed(3)}:${myLng.toFixed(3)}:${state.helpers.length}`;
  const canAutoFit = !state.tripNavigator || (state.tripNavigator.followUser && !state.tripNavigator.isNavigating);
  if (canAutoFit && layers.lastKey !== viewKey) {
    layers.lastKey = viewKey;
    if (boundsPts.length > 1) {
      state.tripMap.fitBounds(L.latLngBounds(boundsPts).pad(0.28), { maxZoom: 15 });
    } else {
      state.tripMap.setView([myLat, myLng], 15);
    }
  }
}

function toggleAutoGPS() {
  const btn = document.getElementById("auto-gps-btn");
  if (!state.activeRequest) {
    showToast("Create or select a mission to simulate Captain route movement, or use 'Center My Exact GPS' for your location.");
    return;
  }
  if (state.autoGpsTimer) {
    clearInterval(state.autoGpsTimer);
    state.autoGpsTimer = null;
    btn.textContent = "Start Live GPS Tracking";
    showToast("Live GPS simulation paused.");
    return;
  }
  btn.textContent = "Pause Live GPS";
  showToast("Live GPS tracking active — Captain moving smoothly along route!");
  simulateHelperStep();
  state.autoGpsTimer = setInterval(simulateHelperStep, 1800);
}

function toggleDeviceWatchGPS() {
  const btn = document.getElementById("watch-device-gps-btn");
  if (!navigator.geolocation) {
    showToast("Browser GPS watch unavailable; use Start Live GPS Tracking.");
    return;
  }
  if (state.deviceWatchId !== null) {
    navigator.geolocation.clearWatch(state.deviceWatchId);
    state.deviceWatchId = null;
    btn.textContent = "Stream My Device GPS";
    showToast("Device GPS watch stopped.");
    return;
  }
  btn.textContent = "Stop Device GPS";
  state.deviceWatchId = navigator.geolocation.watchPosition(
    async (pos) => {
      await applyExactGpsCoords(pos.coords.latitude, pos.coords.longitude, pos.coords.accuracy, true);
      if (state.activeRequestId) {
        await apiFetch(`/api/requests/${state.activeRequestId}/live-trip`, {
          method: "POST",
          body: JSON.stringify({ lat: pos.coords.latitude, lng: pos.coords.longitude, checkin_status: "OK" }),
        });
        loadMissionDetail(state.activeRequestId, true);
      }
    },
    () => showToast("GPS signal unavailable; falling back to saved GPS."),
    { enableHighAccuracy: true, maximumAge: 3000 }
  );
  showToast("Streaming real device GPS coordinates!");
}

async function simulateHelperStep() {
  const req = state.activeRequest;
  if (!req) return;
  const curLat = req.helper_lat ?? (req.lat + 0.0065);
  const curLng = req.helper_lng ?? (req.lng + 0.0065);
  const nextLat = curLat + (req.lat - curLat) * 0.35;
  const nextLng = curLng + (req.lng - curLng) * 0.35;

  const { ok, data } = await apiFetch(`/api/requests/${req.id}/live-trip`, {
    method: "POST",
    body: JSON.stringify({ lat: nextLat, lng: nextLng, checkin_status: "OK" }),
  });
  if (ok) {
    if (data.remaining_meters < 45 && state.autoGpsTimer) {
      toggleAutoGPS();
      showToast("Captain has arrived! Ask Requester for 4-digit Start-Help PIN.");
    }
    loadMissionDetail(req.id, true);
  }
}

async function sendSafetyCheckin() {
  const req = state.activeRequest;
  if (!req) {
    showToast("Safety Check-In logged for your current GPS location.");
    return;
  }
  const { ok } = await apiFetch(`/api/requests/${req.id}/live-trip`, {
    method: "POST",
    body: JSON.stringify({ lat: req.helper_lat ?? req.lat, lng: req.helper_lng ?? req.lng, checkin_status: "OK" }),
  });
  if (ok) {
    showToast("Safety Check-In confirmed! Family Circle updated.");
    loadMissionDetail(req.id, true);
  }
}

async function verifyStartPin() {
  const req = state.activeRequest;
  if (!req || !req.assigned_helper_id) {
    showToast("Accept or assign a Captain first.");
    return;
  }
  const pin = document.getElementById("helper-pin-input").value.trim();
  const { ok, data } = await apiFetch(`/api/requests/${req.id}/verify-pin`, {
    method: "POST",
    body: JSON.stringify({ pin }),
  });
  const fb = document.getElementById("pin-feedback");
  if (ok) {
    fb.textContent = data.message;
    fb.style.color = "#6ee7b7";
    showToast("4-Digit PIN Verified! Active help enabled.");
    await loadSmsInbox();
    loadMissionDetail(req.id);
  } else {
    fb.textContent = `${data.error} (${data.attempts_remaining ?? 0} attempts left)`;
    fb.style.color = "#fca5a5";
    showToast(data.error);
  }
}

function activateSOSVisuals(msg) {
  document.getElementById("sos-banner-text").textContent = msg;
  document.getElementById("sos-banner").classList.remove("hidden");
  playEmergencyTone();
}

function playEmergencyTone() {
  if (state.sirenMuted) return;
  try {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return;
    const ctx = state.sirenAudioCtx || new Ctx();
    state.sirenAudioCtx = ctx;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "sine";
    osc.frequency.setValueAtTime(740, ctx.currentTime);
    osc.frequency.linearRampToValueAtTime(520, ctx.currentTime + 0.35);
    gain.gain.setValueAtTime(0.08, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.45);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.45);
  } catch { /* ignore */ }
}

function toggleMuteSiren() {
  state.sirenMuted = !state.sirenMuted;
  document.getElementById("mute-siren-btn").textContent = state.sirenMuted ? "Unmute" : "Mute Alert";
}

async function triggerMissionSOS() {
  if (!state.activeRequestId) {
    triggerGlobalSOS();
    return;
  }
  const { ok, data } = await apiFetch(`/api/requests/${state.activeRequestId}/sos`, {
    method: "POST",
    body: JSON.stringify({ trigger_source: "user_sos_button", lat: state.userLat, lng: state.userLng }),
  });
  if (ok) {
    activateSOSVisuals(`SOS PANIC on #${data.request_id}: ${data.notified_responders.length} responders, SMS & 112 alerted!`);
    await loadSmsInbox();
    loadMissionDetail(state.activeRequestId);
  }
}

async function resolveMissionSOS() {
  if (!state.activeRequestId) return;
  const { ok } = await apiFetch(`/api/requests/${state.activeRequestId}/sos/resolve`, { method: "POST" });
  if (ok) {
    document.getElementById("sos-banner").classList.add("hidden");
    showToast("SOS Emergency marked safe & de-escalated.");
    loadMissionDetail(state.activeRequestId);
  }
}

function triggerGlobalSOS() {
  if (!state.user) return;
  if (state.activeRequestId) {
    switchTab("mission");
    triggerMissionSOS();
  } else {
    triggerIoT("sos_band");
  }
}

/* -------------------- CHAT & SAFETY GUARDIAN AI -------------------- */

async function loadChatMessages(requestId) {
  const { ok, data } = await apiFetch(`/api/requests/${requestId}/messages`);
  if (!ok) return;
  const box = document.getElementById("chat-messages");
  const msgs = data.messages || [];
  if (!msgs.length) {
    box.innerHTML = `<div class="muted">Masked chat ready. Personal numbers stay hidden and Safety Guardian AI monitors every message.</div>`;
    return;
  }
  box.innerHTML = msgs.map((m) => `
    <div class="chat-msg ${escapeHtml(m.sender_role)} ${m.safety_verdict !== "SAFE" ? "warning" : ""}">
      <div class="chat-meta">${escapeHtml(m.sender_name)} (${escapeHtml(m.sender_role)}) • ${escapeHtml(m.safety_verdict)}</div>
      <div>${escapeHtml(m.text)}</div>
    </div>
  `).join("");
  box.scrollTop = box.scrollHeight;
}

function sendChatPreset(txt) {
  document.getElementById("chat-input").value = txt;
  sendChatMessage(new Event("submit"));
}

async function sendChatMessage(e) {
  e.preventDefault();
  if (!state.activeRequestId) return;
  const input = document.getElementById("chat-input");
  const content = input.value.trim();
  if (!content) return;

  const { ok, data } = await apiFetch(`/api/requests/${state.activeRequestId}/messages`, {
    method: "POST",
    body: JSON.stringify({ content }),
  });
  input.value = "";
  const alertBox = document.getElementById("safety-guardian-alert");
  if (!ok || data.safety_scan?.verdict !== "SAFE") {
    alertBox.classList.remove("hidden");
    alertBox.textContent = `Safety Guardian AI (${data.safety_scan.verdict}): ${data.safety_scan.explanation}`;
  } else {
    alertBox.classList.add("hidden");
  }
  loadChatMessages(state.activeRequestId);
}

async function completeMission() {
  if (!state.activeRequestId) return;
  const { ok, data } = await apiFetch(`/api/requests/${state.activeRequestId}/complete`, {
    method: "POST",
    body: JSON.stringify({
      stars: parseInt(document.getElementById("rating-stars").value, 10),
      safety_rating: 5,
      thank_you_note: document.getElementById("thank-you-note").value,
    }),
  });
  if (ok) {
    showToast(`Completed! Captain Trust Score: ${data.new_trust_score} (+${data.karma_earned} Karma)`);
    loadMissionDetail(state.activeRequestId);
    loadCaptainRoster();
  } else {
    showToast(data.error || "Could not complete mission");
  }
}

/* -------------------- AREA-ONLY CAPTAIN ROSTER -------------------- */

async function loadCaptainRoster() {
  const { ok, data } = await apiFetch(`/api/helpers?lat=${encodeURIComponent(state.userLat)}&lng=${encodeURIComponent(state.userLng)}`);
  if (!ok) return;
  const helpers = data.helpers || [];
  state.helpers = helpers;
  updateOverviewMetricsFromState();
  renderLiveStreetMap(state.activeRequest);

  const el = document.getElementById("captain-roster");
  if (!el) return;
  el.innerHTML = helpers.length
    ? helpers.map((h) => {
        const isSelf = state.user && state.user.id === h.id;
        const isAdmin = state.user && state.user.role === "community_admin";
        const canToggle = isSelf || isAdmin;
        const distLabel = h.distance_km != null ? ` • ${h.distance_km} km away` : "";
        return `
          <div class="helper-card">
            <div class="helper-card-top">
              <div>
                <div class="helper-name">${escapeHtml(h.name)} ${isSelf ? '<span class="mini-badge shield">YOU</span>' : ""}</div>
                <div class="muted">${escapeHtml(h.city)}${h.pincode ? ` (${escapeHtml(h.pincode)})` : ""} • ${escapeHtml(h.area_name)}${escapeHtml(distLabel)} • Code: <code>${escapeHtml(h.humannet_code)}</code></div>
              </div>
              ${canToggle
                ? `<button type="button" class="btn btn-xs ${h.is_available ? "btn-emerald" : "btn-ghost"}" onclick="toggleAvailability(${h.id}, ${!h.is_available})">${h.is_available ? "Online" : "Offline"}</button>`
                : `<span class="mini-badge">${h.is_available ? "Online" : "Offline"} (Locked)</span>`}
            </div>
            <div class="badge-row">
              <span class="mini-badge shield">${escapeHtml(h.verification.badge)}</span>
              <span class="mini-badge">ID: ${escapeHtml(h.verification.gov_id_number_masked || "Verified")}</span>
              <span class="mini-badge">&#9733; ${escapeHtml(h.trust_score)} • ${escapeHtml(h.karma_points)} Karma</span>
            </div>
            <div style="display:flex; justify-content:space-between; align-items:center; margin-top:0.45rem;">
              <small class="muted">Skills: ${escapeHtml((h.skills || []).join(", "))}</small>
              <button type="button" class="btn btn-xs btn-ghost" onclick="inspectCaptain(${h.id})">Inspect Profile</button>
            </div>
          </div>
        `;
      }).join("")
    : `<div class="empty-state">No Captains registered in ${escapeHtml(state.city)} (${escapeHtml(state.district)}) yet. Only Captains inside your local area are shown here.</div>`;
}

function inspectCaptain(id) {
  const h = state.helpers.find((item) => item.id === id);
  if (!h) return;
  document.getElementById("captain-inspector-body").innerHTML = `
    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.5rem;">
      <strong style="font-size:1.05rem;">${escapeHtml(h.name)}</strong>
      <span class="mini-badge shield">${escapeHtml(h.verification.tier)}</span>
    </div>
    <p style="margin:0 0 0.5rem; color:#cbd5e1;">${escapeHtml(h.bio || "Verified HumanNet Community Captain.")}</p>
    <div class="preview-grid" style="margin-bottom:0.6rem;">
      <div><strong>HumanNet Code:</strong> ${escapeHtml(h.humannet_code)}</div>
      <div><strong>Area / District:</strong> ${escapeHtml(h.city)}, ${escapeHtml(h.district || "")} (${escapeHtml(h.pincode || "")})</div>
      <div><strong>Govt ID Proof:</strong> ${escapeHtml(h.verification.gov_id_type)} (${escapeHtml(h.verification.gov_id_number_masked)})</div>
      <div><strong>Trust &amp; Reliability:</strong> ${escapeHtml(h.trust_score)}/5 (${escapeHtml(h.reliability_pct)}%)</div>
      <div><strong>Languages:</strong> ${escapeHtml((h.languages || []).join(", "))}</div>
      <div><strong>Masked Relay:</strong> ${escapeHtml(h.phone_masked)}</div>
    </div>
    <div class="badge-row">
      ${(h.certifications || []).map((c) => `<span class="mini-badge shield">&#10003; ${escapeHtml(c)}</span>`).join("")}
    </div>
  `;
}

function renderIncomingCaptainDuties(requests) {
  const box = document.getElementById("incoming-requests-list");
  if (!box) return;
  const isCaptain = state.user && (state.user.role === "helper" || state.user.role === "responder");
  if (!isCaptain) {
    box.innerHTML = `<div class="empty-state">Captain Duty Desk is locked to verified Captain logins.</div>`;
    return;
  }
  const relevant = (requests || []).filter((r) => r.status === "OPEN" || r.assigned_helper_id === state.user.id);
  if (!relevant.length) {
    box.innerHTML = `<div class="empty-state">No open requests in your local GPS area (${escapeHtml(state.city)}) right now.</div>`;
    return;
  }
  box.innerHTML = relevant.map((r) => `
    <div class="helper-card">
      <div class="helper-card-top">
        <div>
          <div class="helper-name">#${r.id} ${escapeHtml(r.beneficiary_name)} (${escapeHtml(r.city)})</div>
          <div class="muted">${escapeHtml(r.need_type.replace("_", " "))} • ${escapeHtml(r.area_name)}</div>
        </div>
        <span class="risk-badge ${escapeHtml(r.risk_tier.toLowerCase())}">${escapeHtml(r.risk_tier)}</span>
      </div>
      <p style="font-size:0.82rem; margin:0.35rem 0 0.6rem;">${escapeHtml(r.raw_text)}</p>
      <div style="display:flex; justify-content:space-between; align-items:center;">
        <span class="mini-badge">Status: ${escapeHtml(r.status)}</span>
        ${r.status === "OPEN"
          ? `<button type="button" class="btn btn-primary btn-xs" onclick="captainAcceptRequest(${r.id})">Accept Duty (Send PIN SMS to Requester)</button>`
          : `<button type="button" class="btn btn-emerald btn-xs" onclick="openCaptainMission(${r.id})">Open Live GPS &amp; Enter PIN</button>`}
      </div>
    </div>
  `).join("");
}

async function captainAcceptRequest(requestId) {
  const { ok, data } = await apiFetch(`/api/requests/${requestId}/accept`, { method: "POST" });
  if (!ok) {
    showToast(data.error || "Could not accept request");
    return;
  }
  showToast("Duty accepted! 4-digit Start-Help PIN sent via SMS to Requester.");
  await loadSmsInbox();
  await refreshMissions(requestId);
  switchTab("mission");
}

function openCaptainMission(requestId) {
  state.activeRequestId = requestId;
  switchTab("mission");
  loadMissionDetail(requestId);
}

async function toggleAvailability(id, nextState) {
  const { ok, data } = await apiFetch(`/api/helpers/${id}/availability`, {
    method: "PATCH",
    body: JSON.stringify({ is_available: nextState }),
  });
  if (ok) {
    loadCaptainRoster();
    showToast(`Captain availability updated to ${nextState ? "Online" : "Offline"}`);
  } else {
    showToast(data.error || "Locked");
  }
}

/* -------------------- AREA-LOCKED COMMUNITY MAP, SMS INBOX & IOT -------------------- */

async function loadResources() {
  const cat = document.getElementById("resource-filter")?.value || "";
  const params = new URLSearchParams();
  if (cat) params.set("category", cat);
  params.set("lat", String(state.userLat));
  params.set("lng", String(state.userLng));

  const { ok, data } = await apiFetch(`/api/resources?${params.toString()}`);
  if (!ok) return;
  const list = data.resources || [];
  state.resources = list;
  updateOverviewMetricsFromState();

  const container = document.getElementById("community-leaflet-map");
  if (container) {
    if (typeof L !== "undefined") {
      if (!state.communityMap) {
        const map = L.map(container, { zoomControl: false }).setView([state.userLat, state.userLng], 14);
        state.communityMap = map;
        attachTileLayerWithFallback(map);
        state.communityLayerGroup = L.layerGroup().addTo(map);

        if (typeof LiveGpsNavigator !== "undefined") {
          state.communityNavigator = new LiveGpsNavigator({
            map,
            frameEl: container.closest(".map-frame"),
            hudEl: document.getElementById("community-nav-hud"),
            destSelectEl: document.getElementById("community-nav-dest-select"),
            onLocationLock: (lat, lng, acc) => handleNavigatorLocationLock(lat, lng, acc),
            onNotify: (msg, isErr) => showToast(msg, isErr ? 4800 : 3400),
          });
        }
        setTimeout(() => map.invalidateSize(true), 120);
      }

      if (!state.communityNavigator || (state.communityNavigator.followUser && !state.communityNavigator.isNavigating)) {
        state.communityMap.setView([state.userLat, state.userLng], 14);
      }
      state.communityLayerGroup.clearLayers();

      // Saved area marker only when exact device GPS isn't locked yet
      if (!state.communityNavigator?.currentPos) {
        L.marker([state.userLat, state.userLng], { icon: createMyLocationMarkerIcon(), zIndexOffset: 500 })
          .addTo(state.communityLayerGroup)
          .bindPopup(`<b>Saved Area Location</b><br>${escapeHtml(state.city)} (${escapeHtml(state.pincode || "GPS")})<br>Click <b>My Location</b> for exact device GPS.`);
      }

      // Area Captains with distinct Captain Shield Symbol
      (state.helpers || []).forEach((cap) => {
        const cLat = Number(cap.lat);
        const cLng = Number(cap.lng);
        const safeCap = escapeHtml(cap.name);
        L.marker([cLat, cLng], { icon: createAreaCaptainMarkerIcon(cap.name, false) })
          .addTo(state.communityLayerGroup)
          .bindPopup(
            `<b>Captain: ${safeCap}</b><br>${escapeHtml(cap.humannet_code)} • ${escapeHtml(cap.area_name)}<br>` +
            `<button type="button" class="btn btn-xs btn-primary js-nav-here-btn" style="margin-top:6px;" data-which="community" data-lat="${cLat}" data-lng="${cLng}" data-label="${safeCap}">Navigate Here</button>`
          );
      });

      // Community Hubs
      list.forEach((r) => {
        const color = r.category === "clinic" || r.category === "blood_bank" ? "#ef4444" : (r.category === "police" ? "#f59e0b" : "#38bdf8");
        const rLat = Number(r.lat);
        const rLng = Number(r.lng);
        const safeRes = escapeHtml(r.name);
        L.circleMarker([rLat, rLng], { radius: 8, color, fillOpacity: 0.9 })
          .addTo(state.communityLayerGroup)
          .bindPopup(
            `<b>${safeRes}</b><br>${escapeHtml(r.category.replace("_", " "))}<br>${escapeHtml(r.address)}<br>${escapeHtml(r.phone)}<br>` +
            `<button type="button" class="btn btn-xs btn-primary js-nav-here-btn" style="margin-top:6px;" data-which="community" data-lat="${rLat}" data-lng="${rLng}" data-label="${safeRes}">Navigate Here</button>`
          );
      });
    } else {
      renderCanvasStreetFallback(container, state.userLat, state.userLng, state.helpers, null, list);
    }
  }

  document.getElementById("resource-list").innerHTML = list.length
    ? list.map((r) => `
      <div class="resource-item">
        <div>
          <strong>${escapeHtml(r.name)}</strong> <span class="mini-badge">${escapeHtml(r.category.replace("_", " "))}</span>
          <div class="muted">${escapeHtml(r.address)} • ${escapeHtml(r.phone)}</div>
        </div>
        <span class="mini-badge shield">${escapeHtml(r.capacity_status)}</span>
      </div>
    `).join("")
    : `<div class="empty-state">No pre-seeded hubs within 30 km of ${escapeHtml(state.city)}. Emergency dispatch 112 / 108 is always active.</div>`;
}

function toggleSmsDrawer() {
  const drawer = document.getElementById("sms-drawer");
  const isHidden = drawer.classList.toggle("hidden");
  document.getElementById("sms-drawer-btn")?.setAttribute("aria-expanded", !isHidden ? "true" : "false");
  loadSmsInbox();
}

async function loadSmsInbox() {
  const { ok, data } = await apiFetch("/api/sms/logs");
  if (!ok) return;
  const logs = data.logs || [];
  document.getElementById("sms-count-badge").textContent = logs.length;
  const listEl = document.getElementById("sms-inbox-list");
  if (!logs.length) {
    listEl.innerHTML = `<div class="muted">No SMS notifications for your account yet.</div>`;
    return;
  }
  listEl.innerHTML = logs.map((l) => `
    <div class="sms-bubble">
      <div class="sms-bubble-meta">${escapeHtml(l.direction)} • ${escapeHtml(l.recipient_role.toUpperCase())} (${escapeHtml(l.recipient_name || l.sender_phone_masked)})</div>
      <div>${escapeHtml(l.reply_sms)}</div>
    </div>
  `).join("");
}

function setSMS(text) {
  document.getElementById("sms-input").value = text;
}

async function simulateSMS(e) {
  e.preventDefault();
  const raw_sms = document.getElementById("sms-input").value.trim();
  const { ok, data } = await apiFetch("/api/sms/simulate", {
    method: "POST",
    body: JSON.stringify({ raw_sms, lat: state.userLat, lng: state.userLng }),
  });
  document.getElementById("sms-reply-box").innerHTML = `
    <div>&gt; INBOUND (${escapeHtml(data.sender_phone_masked || "SMS")}): ${escapeHtml(raw_sms)}</div>
    <div style="margin-top:0.4rem; color:#38bdf8;">&lt; REPLY (160-char GSM): ${escapeHtml(data.reply_sms)}</div>
  `;
  if (ok && data.request_id) {
    refreshMissions(data.request_id);
    loadSmsInbox();
  }
}

async function triggerIoT(device_type) {
  const { ok, data } = await apiFetch("/api/hardware/iot-trigger", {
    method: "POST",
    body: JSON.stringify({
      device_type,
      country: state.country,
      state: state.stateName,
      district: state.district,
      city: state.city,
      pincode: state.pincode,
      lat: state.userLat,
      lng: state.userLng,
    }),
  });
  if (ok) {
    activateSOSVisuals(`Hardware IoT (${state.city} • ${device_type.replace("_", " ")}): Red SOS #${data.request.id} dispatched!`);
    showToast(`Edge IoT triggered Request #${data.request.id} in ${state.city}!`);
    await loadSmsInbox();
    await refreshMissions(data.request.id);
    switchTab("mission");
  }
}

/* -------------------- FAST AI HELP ASSISTANT CHAT BOX -------------------- */

function toggleAiChat(forceOpen) {
  const box = document.getElementById("ai-chat-box");
  const fab = document.getElementById("ai-chat-fab");
  if (!box || !fab) return;
  const shouldOpen = typeof forceOpen === "boolean" ? forceOpen : box.classList.contains("hidden");
  box.classList.toggle("hidden", !shouldOpen);
  fab.setAttribute("aria-expanded", shouldOpen ? "true" : "false");
  if (shouldOpen) {
    setTimeout(() => document.getElementById("ai-chat-input")?.focus(), 80);
  }
}

function appendAiBubble(text, who) {
  const wrap = document.getElementById("ai-chat-messages");
  if (!wrap) return;
  const div = document.createElement("div");
  div.className = `ai-msg ${who}`;
  div.textContent = text;
  wrap.appendChild(div);
  wrap.scrollTop = wrap.scrollHeight;
}

function askAiPreset(text) {
  document.getElementById("ai-chat-input").value = text;
  sendAiAssistantMessage(new Event("submit"));
}

async function sendAiAssistantMessage(e) {
  e.preventDefault();
  const input = document.getElementById("ai-chat-input");
  const msg = input.value.trim();
  if (!msg) return;
  input.value = "";
  appendAiBubble(msg, "user");

  if (!state.user) {
    appendAiBubble("Please sign in first so I can check live Captains, hubs, and GPS status in your exact area.", "bot");
    return;
  }

  const { ok, data } = await apiFetch("/api/ai/assistant", {
    method: "POST",
    body: JSON.stringify({ message: msg }),
  });
  if (ok && data.reply) {
    appendAiBubble(data.reply, "bot");
  } else {
    appendAiBubble(data.error || "Sorry, could not process your request right now.", "bot");
  }
}

/* -------------------- AUTHORITY ADMIN DASHBOARD -------------------- */

async function loadAdminOverview() {
  const { ok, data } = await apiFetch("/api/admin/overview");
  if (!ok) return;
  const s = data.summary;
  document.getElementById("admin-kpis").innerHTML = `
    <div class="kpi-card"><div class="val">${escapeHtml(s.total_requests)}</div><div class="lbl">Total Requests</div></div>
    <div class="kpi-card"><div class="val">${escapeHtml(s.active_sos_alerts)}</div><div class="lbl">SOS Escalations</div></div>
    <div class="kpi-card"><div class="val">${escapeHtml(s.verified_helpers)}/${escapeHtml(s.total_helpers)}</div><div class="lbl">Verified Captains</div></div>
    <div class="kpi-card"><div class="val">${escapeHtml(s.open_safety_reports)}</div><div class="lbl">Open Safety Reports</div></div>
    <div class="kpi-card"><div class="val">${escapeHtml(s.completed_requests)}</div><div class="lbl">Completed Missions</div></div>
  `;

  document.getElementById("admin-gaps").innerHTML = (data.resource_gaps || [])
    .map((g) => `<div class="report-item"><span>${escapeHtml(g)}</span><span class="mini-badge">Telemetry</span></div>`)
    .join("");

  const reps = data.safety_reports || [];
  document.getElementById("admin-reports").innerHTML = reps.length
    ? reps.map((r) => `
      <div class="report-item">
        <div>
          <strong>[${escapeHtml(r.severity)}] ${escapeHtml(r.category)}</strong>
          <div class="muted">${escapeHtml(r.description)}</div>
        </div>
        <button type="button" class="btn btn-xs ${r.status === "RESOLVED" ? "btn-ghost" : "btn-emerald"}" onclick="resolveReport(${r.id})">
          ${r.status === "RESOLVED" ? "Resolved" : "Resolve"}
        </button>
      </div>
    `).join("")
    : `<div class="empty-state">No safety incidents logged yet.</div>`;
}

async function resolveReport(id) {
  const { ok } = await apiFetch(`/api/admin/reports/${id}`, {
    method: "PATCH",
    body: JSON.stringify({ status: "RESOLVED" }),
  });
  if (ok) {
    loadAdminOverview();
    showToast(`Safety report #${id} marked resolved.`);
  }
}

async function submitSafetyReport(e) {
  e.preventDefault();
  const desc = document.getElementById("rep-desc").value.trim();
  if (!desc) return;
  const { ok, data } = await apiFetch("/api/safety/report", {
    method: "POST",
    body: JSON.stringify({
      category: document.getElementById("rep-category").value,
      description: desc,
      anonymous: document.getElementById("rep-anon").checked,
      request_id: state.activeRequestId,
    }),
  });
  if (ok) {
    document.getElementById("rep-desc").value = "";
    document.getElementById("report-feedback").textContent = `Report #${data.report_id} logged securely.`;
    if (state.user?.role === "community_admin") loadAdminOverview();
    showToast("Safety report submitted.");
  }
}
