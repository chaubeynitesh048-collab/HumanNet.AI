/* Live GPS Location & Turn-by-Turn OSRM Navigation Controller for Leaflet Maps */

(function (global) {
  "use strict";

  function toRad(deg) {
    return (deg * Math.PI) / 180;
  }

  function toDeg(rad) {
    return (rad * 180) / Math.PI;
  }

  function haversineMeters(lat1, lng1, lat2, lng2) {
    const R = 6371000;
    const dLat = toRad(lat2 - lat1);
    const dLng = toRad(lng2 - lng1);
    const a =
      Math.sin(dLat / 2) ** 2 +
      Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLng / 2) ** 2;
    return 2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
  }

  function computeBearing(lat1, lng1, lat2, lng2) {
    const phi1 = toRad(lat1);
    const phi2 = toRad(lat2);
    const dLambda = toRad(lng2 - lng1);
    const y = Math.sin(dLambda) * Math.cos(phi2);
    const x =
      Math.cos(phi1) * Math.sin(phi2) -
      Math.sin(phi1) * Math.cos(phi2) * Math.cos(dLambda);
    return (toDeg(Math.atan2(y, x)) + 360) % 360;
  }

  function formatDistance(meters) {
    if (!Number.isFinite(meters)) return "--";
    if (meters < 1000) return `${Math.round(meters)} m`;
    return `${(meters / 1000).toFixed(2)} km`;
  }

  function formatDuration(seconds) {
    if (!Number.isFinite(seconds)) return "--";
    const mins = Math.max(1, Math.round(seconds / 60));
    if (mins < 60) return `${mins} min`;
    const hrs = Math.floor(mins / 60);
    const rem = mins % 60;
    return `${hrs}h ${rem}m`;
  }

  function escapeText(val) {
    return String(val ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function isSecureGpsContext() {
    const host = global.location.hostname;
    return Boolean(
      global.isSecureContext ||
        host === "localhost" ||
        host === "127.0.0.1" ||
        host === "::1"
    );
  }

  function describeGeoError(err) {
    if (!isSecureGpsContext()) {
      return "GPS requires HTTPS or localhost. Open this site over https:// or http://localhost.";
    }
    if (!err) return "Unable to access device GPS.";
    if (err.code === 1) {
      return "Location permission denied. Please allow location access in your browser settings and try again.";
    }
    if (err.code === 2) {
      return "GPS signal unavailable right now. Ensure device Location/GPS is enabled.";
    }
    if (err.code === 3) {
      return "GPS location request timed out. Move near a window/open sky and retry.";
    }
    return err.message || "Unable to fetch GPS location.";
  }

  function createHeadingDotIcon(headingDeg) {
    const angle = Number.isFinite(headingDeg) ? headingDeg : 0;
    const html = `
      <div class="live-gps-dot-wrap" aria-label="My live GPS location">
        <svg class="live-gps-heading-svg" width="44" height="44" viewBox="0 0 44 44" style="transform: rotate(${angle.toFixed(1)}deg);">
          <defs>
            <linearGradient id="gpsConeGrad" x1="22" y1="2" x2="22" y2="22" gradientUnits="userSpaceOnUse">
              <stop offset="0%" stop-color="#38BDF8" stop-opacity="0"/>
              <stop offset="100%" stop-color="#2563EB" stop-opacity="0.65"/>
            </linearGradient>
          </defs>
          <path d="M22 22 L11 5 A19 19 0 0 1 33 5 Z" fill="url(#gpsConeGrad)"/>
        </svg>
        <div class="live-gps-center-dot"></div>
      </div>
    `;
    return global.L.divIcon({
      className: "live-gps-div-icon",
      html,
      iconSize: [44, 44],
      iconAnchor: [22, 22],
    });
  }

  function createDestinationPinIcon(label) {
    const safeLabel = escapeText(label || "Destination");
    const html = `
      <div class="nav-dest-pin-wrap" title="${safeLabel}">
        <svg width="30" height="38" viewBox="0 0 30 38" fill="none" aria-hidden="true">
          <path d="M15 2C8.37 2 3 7.37 3 14C3 23.25 15 36 15 36C15 36 27 23.25 27 14C27 7.37 21.63 2 15 2Z" fill="#EF4444" stroke="#FFFFFF" stroke-width="2.2"/>
          <circle cx="15" cy="14" r="5" fill="#FFFFFF"/>
        </svg>
        <span class="hn-marker-label" style="border-color:#ef4444; color:#fecaca;">${safeLabel}</span>
      </div>
    `;
    return global.L.divIcon({
      className: "nav-dest-div-icon",
      html,
      iconSize: [30, 38],
      iconAnchor: [15, 36],
    });
  }

  class LiveGpsNavigator {
    constructor(options) {
      this.map = options.map;
      this.frameEl = options.frameEl;
      this.hudEl = options.hudEl || null;
      this.destSelectEl = options.destSelectEl || null;
      this.onLocationLock = options.onLocationLock || null;
      this.onNotify = options.onNotify || ((msg) => console.info(msg));

      this.gpsPaneName = "gpsTopPane";
      if (!this.map.getPane(this.gpsPaneName)) {
        const pane = this.map.createPane(this.gpsPaneName);
        pane.style.zIndex = "680";
        pane.style.pointerEvents = "none";
      }
      this.markerPaneName = "gpsMarkerPane";
      if (!this.map.getPane(this.markerPaneName)) {
        const mpane = this.map.createPane(this.markerPaneName);
        mpane.style.zIndex = "690";
      }

      this.userMarker = null;
      this.accuracyCircle = null;
      this.destMarker = null;
      this.routeGlowLine = null;
      this.routeMainLine = null;

      this.currentPos = null; // { lat, lng, accuracy, heading }
      this.destination = null; // { lat, lng, label }
      this.watchId = null;
      this.isNavigating = false;
      this.followUser = true;
      this.animFrameId = null;
      this.lastRouteFetchAt = 0;
      this.lastRouteOrigin = null;
      this.routeTotalDistM = null;
      this.routeTotalDurS = null;
      this.nextInstruction = "";

      this._bindMapEvents();
      this._renderFloatingControls();
      this._updateHud();
    }

    _bindMapEvents() {
      // Stop forced recentering immediately when the user explores/pans the map manually
      this.map.on("dragstart", () => {
        this.followUser = false;
        this._syncControlStates();
      });

      // Allow clicking on map to drop/update custom destination pin
      this.map.on("click", (e) => {
        if (!e?.latlng) return;
        this.setDestination(
          e.latlng.lat,
          e.latlng.lng,
          `Map Pin (${e.latlng.lat.toFixed(4)}, ${e.latlng.lng.toFixed(4)})`,
          false
        );
        this.onNotify("Destination pinned on map! Click 'Start Navigation' to route.");
      });
    }

    _renderFloatingControls() {
      if (!this.frameEl) return;
      const existing = this.frameEl.querySelector(".map-floating-controls");
      if (existing) existing.remove();

      const bar = document.createElement("div");
      bar.className = "map-floating-controls";
      bar.setAttribute("role", "group");
      bar.setAttribute("aria-label", "Map GPS and Navigation Controls");
      bar.innerHTML = `
        <button type="button" class="map-ctrl-btn map-ctrl-gps" data-action="my-location" title="Center on My Exact GPS Location" aria-label="My Location GPS">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <circle cx="12" cy="12" r="3.5" fill="currentColor"/>
            <circle cx="12" cy="12" r="7.5" stroke="currentColor" stroke-width="2"/>
            <path d="M12 2V4.5M12 19.5V22M2 12H4.5M19.5 12H22" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>
          </svg>
          <span>My Location</span>
        </button>
        <div class="map-zoom-stack">
          <button type="button" class="map-ctrl-btn map-ctrl-icon" data-action="zoom-in" title="Zoom In" aria-label="Zoom In">+</button>
          <button type="button" class="map-ctrl-btn map-ctrl-icon" data-action="zoom-out" title="Zoom Out" aria-label="Zoom Out">&minus;</button>
        </div>
        <button type="button" class="map-ctrl-btn map-ctrl-start" data-action="start-nav" title="Start Live GPS Navigation" aria-label="Start Navigation">
          <span>Start Navigation</span>
        </button>
        <button type="button" class="map-ctrl-btn map-ctrl-stop hidden" data-action="stop-nav" title="Stop Live GPS Navigation" aria-label="Stop Navigation">
          <span>Stop Navigation</span>
        </button>
      `;

      // Prevent map click/drag propagation from floating controls
      if (global.L?.DomEvent) {
        global.L.DomEvent.disableClickPropagation(bar);
        global.L.DomEvent.disableScrollPropagation(bar);
      }

      bar.addEventListener("click", (ev) => {
        const btn = ev.target.closest("button[data-action]");
        if (!btn) return;
        const action = btn.dataset.action;
        if (action === "my-location") this.locateMe();
        else if (action === "zoom-in") this.map.zoomIn();
        else if (action === "zoom-out") this.map.zoomOut();
        else if (action === "start-nav") this.startNavigation();
        else if (action === "stop-nav") this.stopNavigation();
      });

      // Insert directly inside the map container's wrapper (.leaflet-box parent or container)
      const mapBox = this.map.getContainer();
      mapBox.style.position = "relative";
      mapBox.appendChild(bar);
      this.controlsEl = bar;
    }

    _syncControlStates() {
      if (!this.controlsEl) return;
      const startBtn = this.controlsEl.querySelector('[data-action="start-nav"]');
      const stopBtn = this.controlsEl.querySelector('[data-action="stop-nav"]');
      const gpsBtn = this.controlsEl.querySelector('[data-action="my-location"]');
      if (startBtn) startBtn.classList.toggle("hidden", this.isNavigating);
      if (stopBtn) stopBtn.classList.toggle("hidden", !this.isNavigating);
      if (gpsBtn) gpsBtn.classList.toggle("following", this.followUser && Boolean(this.currentPos));
    }

    _updateUserLayers(lat, lng, accuracy, heading, recenter = false) {
      const L = global.L;
      const safeAcc = Math.max(6, Number(accuracy || 15));

      if (!this.accuracyCircle) {
        this.accuracyCircle = L.circle([lat, lng], {
          radius: safeAcc,
          pane: this.gpsPaneName,
          color: "#38bdf8",
          weight: 1.5,
          opacity: 0.7,
          fillColor: "#0ea5e9",
          fillOpacity: 0.18,
          className: "gps-accuracy-pulse",
        }).addTo(this.map);
      } else {
        this.accuracyCircle.setLatLng([lat, lng]);
        this.accuracyCircle.setRadius(safeAcc);
      }

      if (!this.userMarker) {
        this.userMarker = L.marker([lat, lng], {
          icon: createHeadingDotIcon(heading),
          pane: this.markerPaneName,
          zIndexOffset: 1000,
        })
          .addTo(this.map)
          .bindPopup(`<b>My Exact GPS Location</b><br>${lat.toFixed(6)}, ${lng.toFixed(6)}<br>Accuracy: &plusmn;${Math.round(safeAcc)} m`);
      } else {
        this.userMarker.setIcon(createHeadingDotIcon(heading));
        this.userMarker.setLatLng([lat, lng]);
        this.userMarker.setPopupContent(
          `<b>My Exact GPS Location</b><br>${lat.toFixed(6)}, ${lng.toFixed(6)}<br>Accuracy: &plusmn;${Math.round(safeAcc)} m`
        );
      }

      this.userMarker.bringToFront?.();

      if (recenter) {
        this.map.setView([lat, lng], Math.max(this.map.getZoom(), 16), { animate: true });
      }
    }

    _smoothMoveUser(targetLat, targetLng, accuracy, heading) {
      if (!this.currentPos || !this.userMarker) {
        this.currentPos = { lat: targetLat, lng: targetLng, accuracy, heading };
        this._updateUserLayers(targetLat, targetLng, accuracy, heading, this.followUser);
        return;
      }

      const startLat = this.currentPos.lat;
      const startLng = this.currentPos.lng;
      const resolvedHeading = Number.isFinite(heading)
        ? heading
        : (haversineMeters(startLat, startLng, targetLat, targetLng) > 2
            ? computeBearing(startLat, startLng, targetLat, targetLng)
            : (this.currentPos.heading || 0));

      this.currentPos = { lat: targetLat, lng: targetLng, accuracy, heading: resolvedHeading };

      if (this.animFrameId) cancelAnimationFrame(this.animFrameId);
      const duration = 450;
      const startTime = performance.now();

      const step = (now) => {
        const t = Math.min(1, (now - startTime) / duration);
        const eased = 1 - Math.pow(1 - t, 3);
        const curLat = startLat + (targetLat - startLat) * eased;
        const curLng = startLng + (targetLng - startLng) * eased;
        this._updateUserLayers(curLat, curLng, accuracy, resolvedHeading, false);
        if (t < 1) {
          this.animFrameId = requestAnimationFrame(step);
        } else if (this.followUser) {
          this.map.panTo([targetLat, targetLng], { animate: true });
        }
      };
      this.animFrameId = requestAnimationFrame(step);
    }

    setDestination(lat, lng, label, syncSelect = true) {
      const nLat = Number(lat);
      const nLng = Number(lng);
      if (!Number.isFinite(nLat) || !Number.isFinite(nLng)) return;
      this.destination = { lat: nLat, lng: nLng, label: label || "Selected Destination" };

      if (!this.destMarker) {
        this.destMarker = global.L.marker([nLat, nLng], {
          icon: createDestinationPinIcon(this.destination.label),
          pane: this.markerPaneName,
          zIndexOffset: 900,
        }).addTo(this.map);
      } else {
        this.destMarker.setLatLng([nLat, nLng]);
        this.destMarker.setIcon(createDestinationPinIcon(this.destination.label));
      }
      this.destMarker.bindPopup(`<b>Destination:</b> ${escapeText(this.destination.label)}<br>${nLat.toFixed(5)}, ${nLng.toFixed(5)}`);

      if (syncSelect && this.destSelectEl) {
        const optVal = `${nLat.toFixed(6)},${nLng.toFixed(6)}`;
        const match = Array.from(this.destSelectEl.options).find((o) => o.value === optVal);
        if (match) this.destSelectEl.value = optVal;
      }

      this._updateHud();
      if (this.isNavigating && this.currentPos) {
        this._fetchAndDrawRoute(this.currentPos.lat, this.currentPos.lng, true);
      }
    }

    locateMe() {
      if (!navigator.geolocation) {
        this.onNotify("Browser Geolocation API is not supported.", true);
        return Promise.resolve(null);
      }
      if (!isSecureGpsContext()) {
        this.onNotify(describeGeoError(null), true);
        return Promise.resolve(null);
      }

      this.followUser = true;
      this._syncControlStates();
      this.onNotify("Requesting high-accuracy device GPS...");

      return new Promise((resolve) => {
        navigator.geolocation.getCurrentPosition(
          (pos) => {
            const { latitude, longitude, accuracy, heading } = pos.coords;
            const resolvedHeading = Number.isFinite(heading) ? heading : (this.currentPos?.heading || 0);
            this.currentPos = { lat: latitude, lng: longitude, accuracy, heading: resolvedHeading };
            this._updateUserLayers(latitude, longitude, accuracy, resolvedHeading, true);
            this._syncControlStates();
            this._updateHud();
            if (this.onLocationLock) this.onLocationLock(latitude, longitude, accuracy, resolvedHeading);
            this.onNotify(`Exact GPS locked (${latitude.toFixed(5)}, ${longitude.toFixed(5)}, ±${Math.round(accuracy)}m)`);
            resolve(this.currentPos);
          },
          (err) => {
            this.onNotify(describeGeoError(err), true);
            this._syncControlStates();
            resolve(null);
          },
          { enableHighAccuracy: true, maximumAge: 0, timeout: 15000 }
        );
      });
    }

    async startNavigation() {
      if (!navigator.geolocation) {
        this.onNotify("Browser Geolocation API is not supported.", true);
        return;
      }
      if (!isSecureGpsContext()) {
        this.onNotify(describeGeoError(null), true);
        return;
      }

      // Resolve destination from select element if not already pinned
      if (!this.destination && this.destSelectEl && this.destSelectEl.value) {
        const [dLat, dLng] = this.destSelectEl.value.split(",").map(Number);
        const label = this.destSelectEl.options[this.destSelectEl.selectedIndex]?.text || "Destination";
        if (Number.isFinite(dLat) && Number.isFinite(dLng)) {
          this.setDestination(dLat, dLng, label, false);
        }
      }
      if (!this.destination) {
        this.onNotify("Select a destination from the dropdown or click anywhere on the map first.", true);
        return;
      }

      const loc = await this.locateMe();
      if (!loc) return;

      this.isNavigating = true;
      this.followUser = true;
      this._syncControlStates();

      await this._fetchAndDrawRoute(loc.lat, loc.lng, true);
      if (this.routeMainLine) {
        const bounds = this.routeMainLine.getBounds();
        if (bounds.isValid()) {
          this.map.fitBounds(bounds.pad(0.22), { maxZoom: 16 });
        }
      }

      // Start continuous watchPosition GPS tracking
      if (this.watchId !== null) {
        navigator.geolocation.clearWatch(this.watchId);
      }
      this.watchId = navigator.geolocation.watchPosition(
        (pos) => {
          if (!this.isNavigating) return;
          const { latitude, longitude, accuracy, heading } = pos.coords;
          this._smoothMoveUser(latitude, longitude, accuracy, heading);
          if (this.onLocationLock) this.onLocationLock(latitude, longitude, accuracy, heading);

          // Re-route when user moves > 45m from last route origin (throttled >= 6s)
          const now = Date.now();
          const movedFromOrigin = this.lastRouteOrigin
            ? haversineMeters(this.lastRouteOrigin.lat, this.lastRouteOrigin.lng, latitude, longitude)
            : 999;
          if (movedFromOrigin >= 45 && now - this.lastRouteFetchAt >= 6000) {
            this._fetchAndDrawRoute(latitude, longitude, false);
          } else {
            this._updateHud();
          }

          const remM = this.destination
            ? haversineMeters(latitude, longitude, this.destination.lat, this.destination.lng)
            : 9999;
          if (remM <= 25) {
            this.onNotify(`You have arrived at ${this.destination.label}!`);
          }
        },
        (err) => {
          this.onNotify(describeGeoError(err), true);
        },
        { enableHighAccuracy: true, maximumAge: 1000, timeout: 15000 }
      );

      this.onNotify(`Live Navigation started to ${this.destination.label}`);
    }

    stopNavigation() {
      if (this.watchId !== null && navigator.geolocation) {
        navigator.geolocation.clearWatch(this.watchId);
        this.watchId = null;
      }
      if (this.animFrameId) {
        cancelAnimationFrame(this.animFrameId);
        this.animFrameId = null;
      }
      this.isNavigating = false;
      this.routeTotalDistM = null;
      this.routeTotalDurS = null;
      this.nextInstruction = "";

      if (this.routeGlowLine) {
        this.map.removeLayer(this.routeGlowLine);
        this.routeGlowLine = null;
      }
      if (this.routeMainLine) {
        this.map.removeLayer(this.routeMainLine);
        this.routeMainLine = null;
      }
      this._syncControlStates();
      this._updateHud();
      this.onNotify("Navigation & live GPS tracking stopped.");
    }

    async _fetchAndDrawRoute(startLat, startLng, showFallbackNotice) {
      if (!this.destination) return;
      this.lastRouteFetchAt = Date.now();
      this.lastRouteOrigin = { lat: startLat, lng: startLng };

      const endLat = this.destination.lat;
      const endLng = this.destination.lng;
      let routeCoords = null;
      let distanceM = null;
      let durationS = null;
      let nextStep = "";

      // 1. Try public OSRM API directly first
      try {
        const osrmUrl =
          `https://router.project-osrm.org/route/v1/driving/` +
          `${startLng.toFixed(6)},${startLat.toFixed(6)};${endLng.toFixed(6)},${endLat.toFixed(6)}` +
          `?overview=full&geometries=geojson&steps=true`;
        const resp = await fetch(osrmUrl);
        if (resp.ok) {
          const json = await resp.json();
          if (json.code === "Ok" && json.routes?.length) {
            const r = json.routes[0];
            routeCoords = (r.geometry?.coordinates || []).map((c) => [c[1], c[0]]);
            distanceM = r.distance;
            durationS = r.duration;
            const st = r.legs?.[0]?.steps?.[0];
            if (st?.maneuver) {
              nextStep = `${(st.maneuver.type || "Continue").replace(/_/g, " ")} ${st.maneuver.modifier || ""} ${st.name ? `onto ${st.name}` : ""}`.trim();
            }
          }
        }
      } catch {
        /* fallback to backend routing endpoint */
      }

      // 2. Fallback to backend /api/navigation/route (OSRM server-side or geodesic fallback)
      if (!routeCoords || !routeCoords.length) {
        try {
          const params = new URLSearchParams({
            start_lat: String(startLat),
            start_lng: String(startLng),
            end_lat: String(endLat),
            end_lng: String(endLng),
            profile: "driving",
          });
          const res = await fetch(`/api/navigation/route?${params.toString()}`, { credentials: "same-origin" });
          if (res.ok) {
            const data = await res.json();
            if (data.ok && data.geometry?.length) {
              routeCoords = data.geometry;
              distanceM = data.distance_m;
              durationS = data.duration_s;
              nextStep = data.steps?.[0]?.instruction || "";
              if (data.provider !== "osrm" && showFallbackNotice) {
                this.onNotify("Offline mode: showing direct route estimate.");
              }
            }
          }
        } catch {
          /* ignore */
        }
      }

      if (!routeCoords || !routeCoords.length) {
        routeCoords = [[startLat, startLng], [endLat, endLng]];
        distanceM = haversineMeters(startLat, startLng, endLat, endLng);
        durationS = (distanceM / 1000 / 28) * 3600;
      }

      this.routeTotalDistM = distanceM;
      this.routeTotalDurS = durationS;
      this.nextInstruction = nextStep || `Head toward ${this.destination.label}`;

      if (!this.routeGlowLine) {
        this.routeGlowLine = global.L.polyline(routeCoords, {
          color: "#1d4ed8",
          weight: 9,
          opacity: 0.45,
          lineCap: "round",
          lineJoin: "round",
        }).addTo(this.map);
      } else {
        this.routeGlowLine.setLatLngs(routeCoords);
      }

      if (!this.routeMainLine) {
        this.routeMainLine = global.L.polyline(routeCoords, {
          color: "#38bdf8",
          weight: 5,
          opacity: 0.95,
          lineCap: "round",
          lineJoin: "round",
        }).addTo(this.map);
      } else {
        this.routeMainLine.setLatLngs(routeCoords);
      }

      this._updateHud();
    }

    _updateHud() {
      if (!this.hudEl) return;
      if (!this.isNavigating && !this.currentPos && !this.destination) {
        this.hudEl.innerHTML = `<span class="muted">Click <strong>My Location</strong> for exact device GPS, or pick/tap a destination and click <strong>Start Navigation</strong>.</span>`;
        return;
      }

      const gpsText = this.currentPos
        ? `GPS: ${this.currentPos.lat.toFixed(5)}, ${this.currentPos.lng.toFixed(5)} (&plusmn;${Math.round(this.currentPos.accuracy || 0)}m)`
        : "GPS: Waiting for My Location";

      let routeText = "";
      if (this.destination) {
        const remM = this.currentPos
          ? haversineMeters(this.currentPos.lat, this.currentPos.lng, this.destination.lat, this.destination.lng)
          : null;
        const estDist = this.routeTotalDistM ?? remM;
        const estDur = this.routeTotalDurS ?? (remM != null ? (remM / 1000 / 28) * 3600 : null);
        routeText = `
          <span><strong>Dest:</strong> ${escapeText(this.destination.label)}</span>
          <span><strong>Est. Distance:</strong> ${formatDistance(estDist)}</span>
          <span><strong>Remaining:</strong> ${formatDistance(remM)}</span>
          <span><strong>Travel Time:</strong> ${formatDuration(estDur)}</span>
        `;
      }

      const turnText = this.isNavigating && this.nextInstruction
        ? `<span class="nav-turn-pill">${escapeText(this.nextInstruction)}</span>`
        : "";

      this.hudEl.innerHTML = `
        <span>${gpsText}</span>
        ${routeText}
        ${turnText}
      `;
    }
  }

  global.HumanNetGeo = {
    haversineMeters,
    escapeText,
    formatDistance,
    formatDuration,
  };
  global.LiveGpsNavigator = LiveGpsNavigator;
})(window);
