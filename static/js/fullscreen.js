/**
 * Full-screen enforcement for team-facing pages.
 *
 * Browser security rules mean a page can only ever *request* full screen
 * from inside a real user gesture (a click, a key press, a form submit
 * triggered by Enter, etc.) — it can never be forced silently on page
 * load. So the flow here is:
 *
 *   1. Login page: requesting full screen is attached to the login
 *      form's submit event. That submit IS the user's gesture, so the
 *      browser allows it, and the team enters full screen at the exact
 *      moment they log in.
 *   2. Every other team page (waiting room, quiz, round-finished,
 *      thank-you): a full-page reload after the login redirect drops
 *      full screen in some browsers, so on load we try again automatically
 *      (works in browsers that carry activation across same-tab
 *      navigation) and, if that's blocked, show a one-click "Enter Full
 *      Screen" gate that re-requests it. The gate also reappears any time
 *      the team exits full screen (Esc, F11, etc.) while on those pages.
 */
(function () {
  "use strict";

  function requestFS(el) {
    el = el || document.documentElement;
    var req =
      el.requestFullscreen ||
      el.webkitRequestFullscreen ||
      el.mozRequestFullScreen ||
      el.msRequestFullscreen;
    if (!req) return Promise.resolve();
    try {
      var result = req.call(el);
      return result && result.catch ? result.catch(function () {}) : Promise.resolve();
    } catch (e) {
      return Promise.resolve();
    }
  }

  function isFullscreen() {
    return !!(
      document.fullscreenElement ||
      document.webkitFullscreenElement ||
      document.mozFullScreenElement ||
      document.msFullscreenElement
    );
  }

  window.QuizFullscreen = { requestFS: requestFS, isFullscreen: isFullscreen };

  var reqSupport =
    document.documentElement.requestFullscreen ||
    document.documentElement.webkitRequestFullscreen ||
    document.documentElement.mozRequestFullScreen ||
    document.documentElement.msRequestFullscreen;

  if (!reqSupport) {
    // Fullscreen API not supported (e.g. iOS Safari on iPhone)
    return;
  }

  // ---------- Case 1: login page ----------
  var loginForm = document.getElementById("login-form");
  if (loginForm) {
    loginForm.addEventListener("submit", function () {
      // Runs inside the submit gesture, so the browser allows this call.
      requestFS();
      // No preventDefault -- the normal POST + redirect still happens.
    });
    return;
  }

  // ---------- Case 2: every other team-facing page ----------
  var overlay = document.createElement("div");
  overlay.id = "fullscreen-gate";
  overlay.innerHTML =
    '<div class="fullscreen-gate-box">' +
    "<h2>Full Screen Required</h2>" +
    "<p>This quiz competition must be taken in full screen mode.</p>" +
    '<button type="button" id="fullscreen-gate-btn">Enter Full Screen</button>' +
    "</div>";
  document.body.appendChild(overlay);

  var gateBtn = document.getElementById("fullscreen-gate-btn");
  gateBtn.addEventListener("click", function () {
    requestFS().then(refresh);
  });

  function refresh() {
    overlay.classList.toggle("show", !isFullscreen());
  }

  [
    "fullscreenchange",
    "webkitfullscreenchange",
    "mozfullscreenchange",
    "MSFullscreenChange",
  ].forEach(function (evt) {
    document.addEventListener(evt, function () {
      refresh();
      if (!isFullscreen() && typeof window.QuizAntiCheatReportFullscreenExit === "function") {
        window.QuizAntiCheatReportFullscreenExit();
      }
    });
  });

  // Best-effort automatic attempt (succeeds in browsers that carry the
  // login click's activation across the redirect); the gate above catches
  // every case where the browser refuses it.
  requestFS().then(refresh).catch(refresh);
  refresh();
})();
