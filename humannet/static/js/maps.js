/* HumanNet.AI — Device GPS Sync, Area-Locked Maps, Captain Directory & Community Hubs */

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
  if (checked !== state.gpsEnabled) toggleMasterGPS();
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
    scheduleMapRender(state.activeRequest);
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
        closeLocationModal();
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
        scheduleMapRender(state.activeRequest);
      }
    },
    () => { /* silent watch fallback */ },
    { enableHighAccuracy: true, maximumAge: 5000, timeout: 15000 }
  );
}

function openLocationModal() {
  state.lastModalTrigger = document.activeElement;
  document.getElementById("upd-country").value = state.country || "India";
  document.getElementById("upd-state").value = state.stateName || "";
  document.getElementById("upd-district").value = state.district || "";
  document.getElementById("upd-city").value = state.city || "";
  document.getElementById("upd-pincode").value = state.pincode || "";
  const modal = document.getElementById("location-modal");
  modal.classList.remove("hidden");
  modal.setAttribute("aria-hidden", "false");
  setBackgroundInert(true);
  document.getElementById("upd-city")?.focus();
}

function closeLocationModal() {
  const modal = document.getElementById("location-modal");
  if (!modal || modal.classList.contains("hidden")) return;
  modal.classList.add("hidden");
  modal.setAttribute("aria-hidden", "true");
  setBackgroundInert(false);
  state.lastModalTrigger?.focus?.();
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
  scheduleMapRender(state.activeRequest);
  showToast(`Area locked to ${state.city}, ${state.district} (${state.pincode})!`);
}

function scheduleMapRender(req) {
  if (state.mapRenderFrameId) cancelAnimationFrame(state.mapRenderFrameId);
  state.mapRenderFrameId = requestAnimationFrame(() => {
    state.mapRenderFrameId = null;
    renderLiveStreetMap(req);
  });
}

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
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", `Offline street map centered at ${userLat.toFixed(4)}, ${userLng.toFixed(4)}`);
  container.appendChild(canvas);

  const ctx = canvas.getContext("2d");
  const w = canvas.width;
  const h = canvas.height;
  ctx.fillStyle = "#060d1c";
  ctx.fillRect(0, 0, w, h);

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
  if (assignedCap) {
    const capPt = proj(assignedCap.lat, assignedCap.lng);
    ctx.setLineDash([6, 5]);
    ctx.strokeStyle = "#10b981";
    ctx.lineWidth = 2.5;
    ctx.beginPath(); ctx.moveTo(capPt.x, capPt.y); ctx.lineTo(me.x, me.y); ctx.stroke();
    ctx.setLineDash([]);
  }

  (resources || []).forEach((r) => {
    const p = proj(r.lat, r.lng);
    ctx.fillStyle = r.category === "clinic" || r.category === "blood_bank" ? "#ef4444" : "#f59e0b";
    ctx.beginPath(); ctx.arc(p.x, p.y, 4.5, 0, Math.PI * 2); ctx.fill();
  });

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

  if (assignedCap) {
    const p = proj(assignedCap.lat, assignedCap.lng);
    ctx.fillStyle = "#f59e0b";
    ctx.beginPath(); ctx.arc(p.x, p.y, 8, 0, Math.PI * 2); ctx.fill();
    ctx.strokeStyle = "#fff"; ctx.lineWidth = 2; ctx.stroke();
  }

  ctx.fillStyle = "rgba(56,189,248,0.28)";
  ctx.beginPath(); ctx.arc(me.x, me.y, 16, 0, Math.PI * 2); ctx.fill();
  ctx.fillStyle = "#0ea5e9";
  ctx.beginPath(); ctx.arc(me.x, me.y, 8, 0, Math.PI * 2); ctx.fill();
  ctx.strokeStyle = "#fff"; ctx.lineWidth = 2.5; ctx.stroke();
  ctx.fillStyle = "#bae6fd";
  ctx.font = "bold 11px Inter, sans-serif";
  ctx.fillText("YOU", me.x + 12, me.y + 4);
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
    renderCanvasStreetFallback(container, myLat, myLng, state.helpers, hasEnRoute ? { lat: hLat, lng: hLng } : null, state.resources);
    return;
  }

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

    state.tripLayers = { reqMarker: fallbackReqMarker, capMarker, trailLine, routeLine, areaCapsGroup, resGroup, lastKey: null };

    if (typeof LiveGpsNavigator !== "undefined") {
      state.tripNavigator = new LiveGpsNavigator({
        map,
        frameEl: container.closest(".map-frame"),
        hudEl: document.getElementById("trip-nav-hud"),
        destSelectEl: document.getElementById("nav-dest-select"),
        onLocationLock: (lat, lng, acc) => {
          if (state.tripMap?.hasLayer(fallbackReqMarker)) state.tripMap.removeLayer(fallbackReqMarker);
          handleNavigatorLocationLock(lat, lng, acc);
        },
        onNotify: (msg, isErr) => showToast(msg, isErr ? 4800 : 3400),
      });
    }
    setTimeout(() => map.invalidateSize(true), 120);
  }

  const layers = state.tripLayers;
  if (!state.tripNavigator?.currentPos) {
    if (!state.tripMap.hasLayer(layers.reqMarker)) layers.reqMarker.addTo(state.tripMap);
    layers.reqMarker.setLatLng([myLat, myLng]).bindPopup(
      `<b>Saved Area Location</b><br>${escapeHtml(state.city)}${state.pincode ? ` (${escapeHtml(state.pincode)})` : ""}<br>Click <b>My Location</b> for exact device GPS.`
    );
  } else if (state.tripMap.hasLayer(layers.reqMarker)) {
    state.tripMap.removeLayer(layers.reqMarker);
  }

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

async function loadCaptainRoster() {
  const { ok, data } = await apiFetch(`/api/helpers?lat=${encodeURIComponent(state.userLat)}&lng=${encodeURIComponent(state.userLng)}`);
  if (!ok) return;
  const helpers = data.helpers || [];
  state.helpers = helpers;
  updateOverviewMetricsFromState();
  scheduleMapRender(state.activeRequest);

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
                ? `<button type="button" class="btn btn-xs ${h.is_available ? "btn-emerald" : "btn-ghost"}" data-action="toggle-availability" data-id="${h.id}" data-next="${!h.is_available}">${h.is_available ? "Online" : "Offline"}</button>`
                : `<span class="mini-badge">${h.is_available ? "Online" : "Offline"} (Locked)</span>`}
            </div>
            <div class="badge-row">
              <span class="mini-badge shield">${escapeHtml(h.verification.badge)}</span>
              <span class="mini-badge">ID: ${escapeHtml(h.verification.gov_id_number_masked || "Verified")}</span>
              <span class="mini-badge">&#9733; ${escapeHtml(h.trust_score)} • ${escapeHtml(h.karma_points)} Karma</span>
            </div>
            <div style="display:flex; justify-content:space-between; align-items:center; margin-top:0.45rem;">
              <small class="muted">Skills: ${escapeHtml((h.skills || []).join(", "))}</small>
              <button type="button" class="btn btn-xs btn-ghost" data-action="inspect-captain" data-id="${h.id}">Inspect Profile</button>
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

      if (!state.communityNavigator?.currentPos) {
        L.marker([state.userLat, state.userLng], { icon: createMyLocationMarkerIcon(), zIndexOffset: 500 })
          .addTo(state.communityLayerGroup)
          .bindPopup(`<b>Saved Area Location</b><br>${escapeHtml(state.city)} (${escapeHtml(state.pincode || "GPS")})<br>Click <b>My Location</b> for exact device GPS.`);
      }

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
