/* HumanNet.AI — Core State, Accessibility Navigation, API Client & Request Orchestrator */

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
  mapRenderFrameId: null,
  lastModalTrigger: null,
};

function escapeHtml(val) {
  if (window.HumanNetGeo?.escapeText) {
    return window.HumanNetGeo.escapeText(val);
  }
  return String(val ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function haversineMeters(lat1, lng1, lat2, lng2) {
  if (window.HumanNetGeo?.haversineMeters) {
    return window.HumanNetGeo.haversineMeters(lat1, lng1, lat2, lng2);
  }
  const R = 6371000;
  const toRad = (d) => (d * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLng = toRad(lng2 - lng1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLng / 2) ** 2;
  return 2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

function setBackgroundInert(isInert) {
  const header = document.querySelector(".topbar");
  const main = document.getElementById("main-content");
  [header, main].forEach((el) => {
    if (!el) return;
    if (isInert) {
      el.setAttribute("inert", "");
      el.setAttribute("aria-hidden", "true");
    } else {
      el.removeAttribute("inert");
      el.removeAttribute("aria-hidden");
    }
  });
}

function toggleHighContrast() {
  const active = document.body.classList.toggle("high-contrast");
  document.getElementById("a11y-contrast-btn")?.setAttribute("aria-pressed", active ? "true" : "false");
  try { localStorage.setItem("hn_high_contrast", active ? "1" : "0"); } catch { /* ignore */ }
  showToast(active ? "High-contrast mode enabled." : "Standard contrast restored.");
}

function toggleLargeText() {
  const active = document.body.classList.toggle("large-text");
  document.getElementById("a11y-text-btn")?.setAttribute("aria-pressed", active ? "true" : "false");
  try { localStorage.setItem("hn_large_text", active ? "1" : "0"); } catch { /* ignore */ }
  showToast(active ? "Larger readable text enabled." : "Default text size restored.");
}

function initAccessibilityPreferences() {
  try {
    if (localStorage.getItem("hn_high_contrast") === "1") {
      document.body.classList.add("high-contrast");
      document.getElementById("a11y-contrast-btn")?.setAttribute("aria-pressed", "true");
    }
    if (localStorage.getItem("hn_large_text") === "1") {
      document.body.classList.add("large-text");
      document.getElementById("a11y-text-btn")?.setAttribute("aria-pressed", "true");
    }
  } catch { /* ignore */ }

  document.querySelectorAll('[role="tablist"]').forEach((tablist) => {
    tablist.addEventListener("keydown", (e) => {
      if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
      const tabs = Array.from(tablist.querySelectorAll('[role="tab"]')).filter((t) => !t.classList.contains("hidden"));
      if (!tabs.length) return;
      const idx = tabs.indexOf(document.activeElement);
      if (idx === -1) return;
      e.preventDefault();
      let nextIdx = idx;
      if (e.key === "ArrowRight") nextIdx = (idx + 1) % tabs.length;
      else if (e.key === "ArrowLeft") nextIdx = (idx - 1 + tabs.length) % tabs.length;
      else if (e.key === "Home") nextIdx = 0;
      else if (e.key === "End") nextIdx = tabs.length - 1;
      tabs[nextIdx].focus();
      tabs[nextIdx].click();
    });
  });
}

document.addEventListener("DOMContentLoaded", () => {
  initAccessibilityPreferences();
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
      const smsDrawer = document.getElementById("sms-drawer");
      if (smsDrawer && !smsDrawer.classList.contains("hidden")) {
        smsDrawer.classList.add("hidden");
        smsDrawer.setAttribute("aria-hidden", "true");
        document.getElementById("sms-drawer-btn")?.setAttribute("aria-expanded", "false");
      }
      closeLocationModal();
      toggleAiChat(false);
    }
  });

  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && state.user) {
      loadSmsInbox();
      refreshMissions(state.activeRequestId, true);
    }
  });
});

function showToast(msg, duration = 3800) {
  const el = document.getElementById("toast");
  if (!el) return;
  el.textContent = msg;
  el.classList.remove("hidden");
  el.setAttribute("aria-hidden", "false");
  clearTimeout(el._timer);
  el._timer = setTimeout(() => {
    el.classList.add("hidden");
    el.setAttribute("aria-hidden", "true");
  }, duration);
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
  } catch {
    return { ok: false, status: 0, data: { error: "Network error — please check server connection." } };
  }
}

function onAuthenticated(user) {
  state.user = user;
  applyUserLocationToState(user);

  const authGate = document.getElementById("auth-gate");
  authGate.classList.add("hidden");
  authGate.setAttribute("aria-hidden", "true");
  setBackgroundInert(false);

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

  if (state.gpsEnabled) {
    startMasterGPSWatch(true);
  }

  clearInterval(state.livePollTimer);
  state.livePollTimer = setInterval(() => {
    if (!state.user || document.hidden) return;
    loadSmsInbox();
    refreshMissions(state.activeRequestId, true);
  }, 8000);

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

function switchTab(tabName) {
  document.querySelectorAll(".tab-panel").forEach((p) => {
    const active = p.id === `tab-${tabName}`;
    p.classList.toggle("active", active);
    p.setAttribute("aria-hidden", active ? "false" : "true");
  });
  document.querySelectorAll(".nav-btn").forEach((b) => {
    const active = b.dataset.tab === tabName;
    b.classList.toggle("active", active);
    b.setAttribute("aria-selected", active ? "true" : "false");
    b.setAttribute("tabindex", active ? "0" : "-1");
  });

  if (tabName === "mission") {
    scheduleMapRender(state.activeRequest);
    refreshMissions(state.activeRequestId);
    setTimeout(() => state.tripMap?.invalidateSize(true), 220);
  }
  if (tabName === "helper") {
    loadCaptainRoster();
    refreshMissions(state.activeRequestId, true);
  }
  if (tabName === "community") {
    loadResources();
    setTimeout(() => state.communityMap?.invalidateSize(true), 220);
  }
  if (tabName === "admin" && state.user?.role === "community_admin") {
    loadAdminOverview();
  }
}

/* -------------------- REQUEST CREATION, AI PREVIEW & MATCHMAKING -------------------- */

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
    btn.setAttribute("aria-pressed", "true");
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
    btn.setAttribute("aria-pressed", "false");
  };
  state.recognition = rec;
  rec.start();
}

async function submitHelpRequest(e) {
  e.preventDefault();
  const submitBtn = e.target?.querySelector('button[type="submit"]');
  if (submitBtn) submitBtn.setAttribute("aria-busy", "true");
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
  if (submitBtn) submitBtn.removeAttribute("aria-busy");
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
        <button type="button" class="btn btn-primary btn-sm" data-action="assign-helper" data-req-id="${req.id}" data-helper-id="${m.helper_id}">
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
