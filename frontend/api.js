/* ============================================================
   Intent Engine — API layer (merged)

   From amazon-hackon-mine:
     - Context Engine integration (port 8001)
     - postLink()         POST /extract/link  → extract intent from URL
     - syncCalendar()     GET  /extract/calendar/upcoming → fetch calendar events
     - postContextSignal() POST /intent/context-signal → run context signal bundle
     - SSE stream / polling for ambient context intents

   From amazon-hackon-friend:
     - P5a: activeUser state + setActiveUser()
     - X-User-Id header sent on every /intent, /ambient/simulate, /confirm
     - Guest (user_id === null) sends no header → cold-start path

   P6 additions:
     - _idToken state + setGoogleToken()
     - Authorization: Bearer <token> header when Google token is set
     - postGoogleAuth(id_token) → POST /auth/google
     - getProfile()             → GET /me/profile
     - getOrders()              → GET /me/orders
     - getRecommendations()     → GET /me/recommendations

   Endpoints:
     POST /intent              {source, ...payload}  → IntentResponse
     POST /ambient/simulate    <raw event dict>       → IntentResponse
     POST /confirm             {bundle_id}            → ConfirmResponse
     POST /intent/context-signal {intent, entities, event_type, ...} → IntentResponse
     POST /auth/google         {id_token}             → GoogleAuthResponse
     GET  /me/profile                                 → ProfileResponse
     GET  /me/orders                                  → OrdersResponse
     GET  /me/recommendations                         → IntentResponse
     POST http://localhost:8001/extract/link {url}    → LinkExtraction
     GET  http://localhost:8001/extract/calendar/upcoming → CalendarEvents[]
   ============================================================ */
(function () {
  const qs = new URLSearchParams(location.search);
  const BASE = qs.get("api") || window.VITE_API_BASE_URL || "http://localhost:8000";
  const FIXTURE_MODE = qs.get("fixtures") === "1";
  const CONTEXT_ENGINE_URL = qs.get("context_api") || "http://localhost:8001";

  const D = window.INTENT_DATA;

  // ---- Active user state (P5a, from friend) ----
  // null → Guest / cold-start (no X-User-Id header sent)
  let _activeUser = null;   // { user_id: string, display_name: string } | null

  // ---- Email auth token state (P8) ----
  // When set, Authorization: Bearer <demo_token> is sent on all live requests.
  // This also satisfies the same header used by Google tokens in the old P6 path.
  let _idToken = null;        // string | null
  let _emailUserId = null;    // string | null — used for getActiveUser

  function setEmailToken(token, userId) {
    _idToken = token || null;
    _emailUserId = userId || null;
    // If an email token is set, clear the persona user so there's no conflict
    if (_idToken) {
      _activeUser = null;
    }
  }

  // Backward compat alias (old P6 callers)
  function setGoogleToken(token, userId) {
    return setEmailToken(token, userId);
  }

  function setActiveUser(persona) {
    _activeUser = (persona && persona.user_id) ? persona : null;
    // When switching to a dev persona, clear the email/Google token
    if (_activeUser) {
      _idToken = null;
      _emailUserId = null;
    }
  }

  function getActiveUser() {
    if (_emailUserId) return { user_id: _emailUserId };
    return _activeUser;
  }

  function _authHeaders() {
    // Priority: Google Bearer token > X-User-Id dev switcher
    if (_idToken) {
      return { "Authorization": "Bearer " + _idToken };
    }
    if (_activeUser && _activeUser.user_id) {
      return { "X-User-Id": _activeUser.user_id };
    }
    return {};
  }

  // Keep backward compat alias used by older callers
  function _personaHeaders() {
    return _authHeaders();
  }

  function unassembled(detail) {
    const e = new Error(detail);
    e.status = 422;
    e.detail = detail;
    return e;
  }

  async function liveFetch(path, body) {
    const res = await fetch(BASE + path, {
      method: "POST",
      headers: { "Content-Type": "application/json", ..._personaHeaders() },
      body: JSON.stringify(body)
    });
    const data = await res.json().catch(() => ({}));
    if (res.status === 422) throw unassembled(data.detail || "Could not assemble a bundle for that.");
    if (!res.ok) { const e = new Error("Engine error (" + res.status + ")"); e.status = res.status; throw e; }
    return data;
  }

  async function postIntent(request) {
    if (!FIXTURE_MODE) {
      try { return await liveFetch("/intent", request); }
      catch (e) { if (e.status === 422) throw e; }
    }
    let r = null;
    if (request.source === "typed") r = D.matchTyped(request.raw_input);
    else if (request.source === "page") r = D.pageFixture();
    else if (request.source === "ambient") r = D.ambientByEvent(request.event);
    if (!r) throw unassembled("The engine couldn't assemble a confident bundle for that yet. Try one of the demo intents.");
    return r;
  }

  async function postIntentDirect(request) {
    return liveFetch("/intent", request);
  }

  async function postAmbient(event) {
    if (!FIXTURE_MODE) {
      try { return await liveFetch("/ambient/simulate", event); }
      catch (e) { if (e.status === 422) throw e; }
    }
    const r = D.ambientByEvent(event);
    if (!r) throw unassembled("Unsupported signal type.");
    return r;
  }

  async function postConfirm(bundle_id, bundle_items) {
    if (!FIXTURE_MODE) {
      try { return await liveFetch("/confirm", { bundle_id, bundle_items: bundle_items || [] }); }
      catch (e) { if (e.status === 422) throw e; }
    }
    const eta = new Date(Date.now() + 90 * 60 * 1000);
    eta.setSeconds(0, 0);
    const oid = "ORD-" + (bundle_id || "").replace(/-/g, "").slice(0, 8).toUpperCase();
    return { order_id: oid || "ORD-3F9A1C2B", status: "confirmed", eta: eta.toISOString() };
  }

  // ── Context Engine: link extraction (from mine) ───────────────────────────

  async function postLink(url) {
    const res = await fetch(`${CONTEXT_ENGINE_URL}/extract/link`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url }),
    });
    const data = await res.json().catch(() => ({}));
    if (res.status === 422) throw unassembled(
      (data.detail && data.detail.message) || "Could not extract intent from that link."
    );
    if (!res.ok) {
      const e = new Error("Link extraction error (" + res.status + ")");
      e.status = res.status;
      throw e;
    }
    return data;
  }

  async function syncCalendar(days, maxEvents) {
    const params = new URLSearchParams();
    if (days) params.set("days", days);
    if (maxEvents) params.set("max_events", maxEvents);
    const res = await fetch(`${CONTEXT_ENGINE_URL}/extract/calendar/upcoming?${params}`);
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(data.detail || "Calendar sync failed");
    }
    return res.json();
  }

  async function postContextSignal(signal) {
    // Sends structured context signal to dedicated endpoint.
    // Auth headers are included so the backend personalizes based on persona.
    const body = {
      intent: signal.intent || "unknown",
      entities: signal.entities || [],
      event_type: signal.event_type || null,
      people_count: signal.people_count || null,
      source_url: signal._linkUrl || null,
      budget_total: null,
    };
    const res = await fetch(BASE + "/intent/context-signal", {
      method: "POST",
      headers: { "Content-Type": "application/json", ..._authHeaders() },
      body: JSON.stringify(body),
    });
    const data = await res.json().catch(() => ({}));
    if (res.status === 422) throw unassembled(data.detail || "Could not assemble a bundle for that signal.");
    if (!res.ok) { const e = new Error("Engine error (" + res.status + ")"); e.status = res.status; throw e; }
    return data;
  }

  // ── P6: Google Sign-In (kept as stub for backward compat) ─────────────────

  async function postGoogleAuth(id_token) {
    const res = await fetch(BASE + "/auth/google", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id_token }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const e = new Error(data.detail || "Google authentication failed (" + res.status + ")");
      e.status = res.status;
      throw e;
    }
    return data;
  }

  // ── P8: Email/password auth ───────────────────────────────────────────────

  async function postEmailSignup({ email, password, display_name }) {
    const res = await fetch(BASE + "/auth/signup", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password, display_name }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const e = new Error(data.detail || "Signup failed (" + res.status + ")");
      e.status = res.status;
      throw e;
    }
    return data;
  }

  async function postEmailLogin({ email, password }) {
    const res = await fetch(BASE + "/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const e = new Error(data.detail || "Login failed (" + res.status + ")");
      e.status = res.status;
      throw e;
    }
    return data;
  }

  /** Route to signup or login based on mode ("signup" | "signin" | "login"). */
  async function postEmailAuth(mode, body) {
    if (mode === "signup") return postEmailSignup(body);
    return postEmailLogin(body);
  }

  // ── P5b: Profile + Orders ─────────────────────────────────────────────────

  async function getProfile() {
    const res = await fetch(BASE + "/me/profile", {
      method: "GET",
      headers: { "Content-Type": "application/json", ..._authHeaders() },
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const e = new Error(data.detail || "Could not load profile (" + res.status + ")");
      e.status = res.status;
      throw e;
    }
    return data;
  }

  async function getOrders() {
    const res = await fetch(BASE + "/me/orders", {
      method: "GET",
      headers: { "Content-Type": "application/json", ..._authHeaders() },
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const e = new Error(data.detail || "Could not load orders (" + res.status + ")");
      e.status = res.status;
      throw e;
    }
    return data;
  }

  // ── P7: Recommendations ───────────────────────────────────────────────────

  async function getRecommendations() {
    const res = await fetch(BASE + "/me/recommendations", {
      method: "GET",
      headers: { "Content-Type": "application/json", ..._authHeaders() },
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const e = new Error(data.detail || "Could not load recommendations (" + res.status + ")");
      e.status = res.status;
      throw e;
    }
    return data;
  }

  // ── Context Engine polling (from mine) ───────────────────────────────────

  let _lastSeenId = 0;
  let _contextListeners = [];

  function onContextIntent(callback) {
    _contextListeners.push(callback);
    return () => { _contextListeners = _contextListeners.filter(cb => cb !== callback); };
  }

  async function pollContextEngine() {
    try {
      const res = await fetch(`${CONTEXT_ENGINE_URL}/intent/latest?since_id=${_lastSeenId}`);
      if (!res.ok) return;
      const data = await res.json();
      if (data.intents && data.intents.length > 0) {
        for (const entry of data.intents) {
          _lastSeenId = Math.max(_lastSeenId, entry.id);
          _contextListeners.forEach(cb => cb(entry));
        }
      }
    } catch (e) {
      // Context Engine unreachable — silent fail
    }
  }

  let _pollInterval = null;
  function startContextPolling(intervalMs) {
    if (_pollInterval) return;
    pollContextEngine();
    _pollInterval = setInterval(pollContextEngine, intervalMs || 5000);
  }
  function stopContextPolling() {
    if (_pollInterval) { clearInterval(_pollInterval); _pollInterval = null; }
  }

  // ── SSE stream (from mine) ────────────────────────────────────────────────

  let _eventSource = null;
  function startContextStream() {
    if (_eventSource) return;
    try {
      _eventSource = new EventSource(`${CONTEXT_ENGINE_URL}/intent/stream?since_id=${_lastSeenId}`);
      _eventSource.addEventListener("intent", (e) => {
        const entry = JSON.parse(e.data);
        _lastSeenId = Math.max(_lastSeenId, entry.id);
        _contextListeners.forEach(cb => cb(entry));
      });
      _eventSource.onerror = () => {
        stopContextStream();
        startContextPolling(5000);
      };
    } catch (e) {
      startContextPolling(5000);
    }
  }
  function stopContextStream() {
    if (_eventSource) { _eventSource.close(); _eventSource = null; }
  }

  window.INTENT_API = {
    // Core intent calls
    postIntent, postIntentDirect, postAmbient, postConfirm,
    // Context engine (magic link + calendar)
    postLink, syncCalendar, postContextSignal,
    // Ambient intent stream
    onContextIntent, startContextStream, stopContextStream,
    startContextPolling, stopContextPolling,
    // Persona / identity (P5a)
    setActiveUser, getActiveUser,
    // Email auth (P8)
    setEmailToken, postEmailAuth, postEmailSignup, postEmailLogin,
    // Google Sign-In backward compat aliases (P6 — kept as stubs)
    setGoogleToken, postGoogleAuth,
    // Profile + Orders (P5b)
    getProfile, getOrders,
    // Recommendations (P7)
    getRecommendations,
    // Config
    BASE, FIXTURE_MODE, CONTEXT_ENGINE_URL,
  };
})();
