/* HumanNet.AI — Declarative CSP-Safe Event Delegation (Zero Inline JS) */

(function () {
  "use strict";

  const CLICK_ACTIONS = {
    "switch-portal": (el) => switchAuthPortal(el.dataset.arg),
    "req-submode": (el) => setReqSubmode(el.dataset.arg),
    "cap-submode": (el) => setCapSubmode(el.dataset.arg),
    "fill-demo": (el) => fillDemoCreds(el.dataset.arg),
    "autofill-gps": (el) => autoFillFormGPS(el.dataset.arg),
    "send-signup-otp": (el) => sendSignupOtp(el.dataset.arg, el.dataset.arg2),
    "send-forgot-otp": () => sendForgotOTP(),
    "confirm-reset-pw": () => confirmResetPassword(),
    "close-loc-modal": () => closeLocationModal(),
    "open-loc-modal": () => openLocationModal(),
    "lock-device-gps": () => enableAndLockDeviceGPS(false),
    "switch-tab": (el) => switchTab(el.dataset.arg),
    "mute-siren": () => toggleMuteSiren(),
    "toggle-master-gps": () => toggleMasterGPS(),
    "toggle-large-text": () => toggleLargeText(),
    "toggle-high-contrast": () => toggleHighContrast(),
    "toggle-sms-drawer": () => toggleSmsDrawer(),
    "trigger-global-sos": () => triggerGlobalSOS(),
    "logout": () => logoutUser(),
    "run-demo": () => runElderlyFallDemo(),
    "open-ai-chat": () => toggleAiChat(true),
    "close-ai-chat": () => toggleAiChat(false),
    "toggle-ai-chat": () => toggleAiChat(),
    "ask-ai": (el) => askAiPreset(el.dataset.arg),
    "set-prompt": (el) => setPrompt(el.dataset.arg),
    "toggle-voice": () => toggleVoiceInput(),
    "refresh-missions": () => refreshMissions(),
    "locate-trip": () => (state.tripNavigator ? state.tripNavigator.locateMe() : enableAndLockDeviceGPS(false)),
    "start-nav": (el) => {
      const nav = el.dataset.arg === "community" ? state.communityNavigator : state.tripNavigator;
      nav?.startNavigation();
    },
    "stop-nav": (el) => {
      const nav = el.dataset.arg === "community" ? state.communityNavigator : state.tripNavigator;
      nav?.stopNavigation();
    },
    "toggle-auto-gps": () => toggleAutoGPS(),
    "toggle-watch-gps": () => toggleDeviceWatchGPS(),
    "step-gps": () => simulateHelperStep(),
    "safety-checkin": () => sendSafetyCheckin(),
    "trigger-mission-sos": () => triggerMissionSOS(),
    "resolve-sos": () => resolveMissionSOS(),
    "verify-pin": () => verifyStartPin(),
    "complete-mission": () => completeMission(),
    "chat-preset": (el) => sendChatPreset(el.dataset.arg),
    "set-sms": (el) => setSMS(el.dataset.arg),
    "trigger-iot": (el) => triggerIoT(el.dataset.arg),
    "load-admin": () => loadAdminOverview(),
    "assign-helper": (el) => assignHelper(Number(el.dataset.reqId), Number(el.dataset.helperId)),
    "toggle-availability": (el) => toggleAvailability(Number(el.dataset.id), el.dataset.next === "true"),
    "inspect-captain": (el) => inspectCaptain(Number(el.dataset.id)),
    "accept-duty": (el) => captainAcceptRequest(Number(el.dataset.id)),
    "open-captain-mission": (el) => openCaptainMission(Number(el.dataset.id)),
    "resolve-report": (el) => resolveReport(Number(el.dataset.id)),
  };

  const SUBMIT_ACTIONS = {
    "login": (form, ev) => handleLogin(ev, form.dataset.portal),
    "requester-signup": (_form, ev) => handleRequesterSignup(ev),
    "captain-register": (_form, ev) => registerNewCaptainFromGate(ev),
    "save-manual-loc": (_form, ev) => saveManualLocation(ev),
    "help-request": (_form, ev) => submitHelpRequest(ev),
    "send-chat": (_form, ev) => sendChatMessage(ev),
    "simulate-sms": (_form, ev) => simulateSMS(ev),
    "safety-report": (_form, ev) => submitSafetyReport(ev),
    "ai-chat": (_form, ev) => sendAiAssistantMessage(ev),
  };

  const CHANGE_ACTIONS = {
    "sync-req-gps": () => syncReqGpsCheckbox(),
    "analyze-debounced": () => debouncedAnalyze(),
    "load-mission": (el) => loadMissionDetail(el.value),
    "nav-dest": (el) => onNavDestinationChange(el.dataset.arg),
    "load-resources": () => loadResources(),
  };

  document.addEventListener("click", (ev) => {
    const target = ev.target.closest?.("[data-action]");
    if (!target) return;
    const handler = CLICK_ACTIONS[target.dataset.action];
    if (handler) handler(target, ev);
  });

  document.addEventListener("submit", (ev) => {
    const form = ev.target.closest?.("form[data-submit]");
    if (!form) return;
    const handler = SUBMIT_ACTIONS[form.dataset.submit];
    if (handler) handler(form, ev);
  });

  document.addEventListener("change", (ev) => {
    const target = ev.target.closest?.("[data-change]");
    if (!target) return;
    const handler = CHANGE_ACTIONS[target.dataset.change];
    if (handler) handler(target, ev);
  });

  document.addEventListener("input", (ev) => {
    const target = ev.target.closest?.("[data-input='analyze-debounced']");
    if (target) debouncedAnalyze();
  });

  document.getElementById("brand-home-btn")?.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" || ev.key === " ") {
      ev.preventDefault();
      switchTab("overview");
    }
  });
})();
