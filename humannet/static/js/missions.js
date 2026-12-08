/* HumanNet.AI — Missions, Live GPS Trip, PIN, SOS, Masked Chat, SMS/IoT, AI Assistant & Admin */

async function refreshMissions(selectId = null, silent = false) {
  const { ok, data } = await apiFetch("/api/requests");
  if (!ok) return;
  const list = data.requests || [];
  const missionsSig = list.map((r) => `${r.id}:${r.status}:${r.updated_at}`).join("|");
  if (silent && !selectId && state._lastMissionsSig === missionsSig) {
    return;
  }
  state._lastMissionsSig = missionsSig;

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
    scheduleMapRender(null);
  }
  renderIncomingCaptainDuties(list);
}

async function loadMissionDetail(requestId, silent = false) {
  if (!requestId) {
    scheduleMapRender(null);
    return;
  }
  state.activeRequestId = Number(requestId);
  const { ok, data } = await apiFetch(`/api/requests/${requestId}`);
  if (!ok) {
    scheduleMapRender(null);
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
    const sosBanner = document.getElementById("sos-banner");
    sosBanner.classList.add("hidden");
    sosBanner.setAttribute("aria-hidden", "true");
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

  scheduleMapRender(req);
  if (!silent) loadChatMessages(requestId);
}

function toggleAutoGPS() {
  const btn = document.getElementById("auto-gps-btn");
  if (!state.activeRequest) {
    showToast("Create or select a mission to simulate Captain route movement, or use 'My Location' for your GPS.");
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
  const banner = document.getElementById("sos-banner");
  banner.classList.remove("hidden");
  banner.setAttribute("aria-hidden", "false");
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
  const btn = document.getElementById("mute-siren-btn");
  btn.textContent = state.sirenMuted ? "Unmute" : "Mute Alert";
  btn.setAttribute("aria-pressed", state.sirenMuted ? "true" : "false");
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
    const banner = document.getElementById("sos-banner");
    banner.classList.add("hidden");
    banner.setAttribute("aria-hidden", "true");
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
          ? `<button type="button" class="btn btn-primary btn-xs" data-action="accept-duty" data-id="${r.id}">Accept Duty (Send PIN SMS to Requester)</button>`
          : `<button type="button" class="btn btn-emerald btn-xs" data-action="open-captain-mission" data-id="${r.id}">Open Live GPS &amp; Enter PIN</button>`}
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

function toggleSmsDrawer() {
  const drawer = document.getElementById("sms-drawer");
  const isHidden = drawer.classList.toggle("hidden");
  drawer.setAttribute("aria-hidden", isHidden ? "true" : "false");
  document.getElementById("sms-drawer-btn")?.setAttribute("aria-expanded", !isHidden ? "true" : "false");
  if (!isHidden) loadSmsInbox();
}

async function loadSmsInbox() {
  const { ok, data } = await apiFetch("/api/sms/logs");
  if (!ok) return;
  const logs = data.logs || [];
  const smsSig = `${logs.length}:${logs[0]?.id || 0}`;
  if (state._lastSmsSig === smsSig) return;
  state._lastSmsSig = smsSig;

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

function toggleAiChat(forceOpen) {
  const box = document.getElementById("ai-chat-box");
  const fab = document.getElementById("ai-chat-fab");
  if (!box || !fab) return;
  const shouldOpen = typeof forceOpen === "boolean" ? forceOpen : box.classList.contains("hidden");
  box.classList.toggle("hidden", !shouldOpen);
  box.setAttribute("aria-hidden", shouldOpen ? "false" : "true");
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
        <button type="button" class="btn btn-xs ${r.status === "RESOLVED" ? "btn-ghost" : "btn-emerald"}" data-action="resolve-report" data-id="${r.id}">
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
