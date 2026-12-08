/* HumanNet.AI — Authentication Gate, Mobile OTP, Captain Onboarding & Password Recovery */

async function checkSessionAndBoot() {
  const { ok, data } = await apiFetch("/api/auth/me");
  if (ok && data.authenticated && data.user) {
    onAuthenticated(data.user);
  } else {
    const authGate = document.getElementById("auth-gate");
    authGate.classList.remove("hidden");
    authGate.setAttribute("aria-hidden", "false");
    setBackgroundInert(true);
    document.getElementById("req-login-phone")?.focus();
  }
}

function switchAuthPortal(portal) {
  state.activePortal = portal;
  document.querySelectorAll(".portal-tab").forEach((b) => {
    const active = b.dataset.portal === portal;
    b.classList.toggle("active", active);
    b.setAttribute("aria-selected", active ? "true" : "false");
    b.setAttribute("tabindex", active ? "0" : "-1");
  });
  document.querySelectorAll(".portal-pane").forEach((p) => {
    const active = p.id === `portal-${portal}`;
    p.classList.toggle("active", active);
    p.setAttribute("aria-hidden", active ? "false" : "true");
  });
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
  const authGate = document.getElementById("auth-gate");
  authGate.classList.remove("hidden");
  authGate.setAttribute("aria-hidden", "false");
  setBackgroundInert(true);
  document.getElementById("req-login-phone")?.focus();
  showToast("Signed out safely.");
}
