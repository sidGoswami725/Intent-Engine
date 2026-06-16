/* Intent Engine — App orchestrator
   Auth: email/password only. No guest mode, no dev personas.
*/
const TWEAK_DEFAULTS = /*EDITMODE-BEGIN*/{
  "accent": "#FF9900",
  "engineSpeed": "fast",
  "density": "regular",
  "showTiming": true
}/*EDITMODE-END*/;

const SPEED_MAP = { instant: 0.35, fast: 1, cinematic: 1.7 };

// ── Session persistence ───────────────────────────────────────────────────────
const SESSION_KEY = "intent_engine_session";
function _loadSession() {
  try { const raw = localStorage.getItem(SESSION_KEY); return raw ? JSON.parse(raw) : null; }
  catch { return null; }
}
function _saveSession(userData, token) {
  try { localStorage.setItem(SESSION_KEY, JSON.stringify({ userData, token })); } catch {}
}
function _clearSession() {
  try { localStorage.removeItem(SESSION_KEY); } catch {}
}

function TopBar({ accent, emailUser, onSignOut, page, onSetPage }) {
  return (
    <header
      className="sticky top-0 z-20"
      style={{
        background: "rgba(15,16,19,0.82)",
        borderBottom: "1px solid rgba(255,255,255,0.07)",
        backdropFilter: "blur(20px)",
        WebkitBackdropFilter: "blur(20px)",
      }}
    >
      <div className="max-w-[1200px] mx-auto px-4 sm:px-6 h-[54px] flex items-center justify-between">
        {/* Logo */}
        <button
          onClick={() => onSetPage("home")}
          className="flex items-center gap-2.5 focus:outline-none rounded-lg"
        >
          <span
            className="flex items-center justify-center w-7 h-7 rounded-lg overflow-hidden"
            style={{
              background: `linear-gradient(135deg, ${accent}, #E47911)`,
              boxShadow: `0 0 12px ${accent}44`,
            }}
          >
            <img src="amazon-logo.webp" alt="Amazon" className="w-[18px] h-[18px] object-contain" style={{ filter: "brightness(0)" }} />
          </span>
          <div className="leading-none hidden sm:block">
            <div className="text-[15px] font-bold tracking-[-0.02em] text-white">Intent Engine</div>
            <div className="text-[9.5px] text-white/30 font-medium tracking-[0.04em] mt-0.5">intent-to-commerce</div>
          </div>
        </button>

        {/* Amazon co-brand */}
        <div className="hidden sm:flex items-center gap-1.5 ml-3 pl-3" style={{ borderLeft: "1px solid rgba(255,255,255,0.08)" }}>
          <span className="text-[9.5px] font-medium text-white/25 tracking-[0.04em]">built for</span>
          <img src="amazon-logo.webp" alt="Amazon" className="h-[18px] w-auto" style={{ filter: "brightness(0) invert(1)", opacity: 0.40 }} />
        </div>

        {/* Right side */}
        <div className="flex items-center gap-2">
          <nav className="flex items-center gap-1" aria-label="Main navigation">
            <NavLink label="Profile" active={page === "profile"} onClick={() => onSetPage("profile")} accent={accent} />
            <NavLink label="Orders"  active={page === "orders"}  onClick={() => onSetPage("orders")}  accent={accent} />
          </nav>

          {/* Signed-in user badge */}
          {emailUser && (
            <div className="flex items-center gap-1.5 pl-2" style={{ borderLeft: "1px solid rgba(255,255,255,0.08)" }}>
              <span
                className="flex items-center justify-center w-6 h-6 rounded-full text-[11px] font-bold text-[#0F1013] shrink-0"
                style={{ background: accent }}
              >
                {(emailUser.display_name || "?")[0].toUpperCase()}
              </span>
              <span className="hidden sm:block text-[12.5px] font-medium text-white/55 max-w-[100px] truncate">
                {emailUser.display_name}
              </span>
              <button
                onClick={onSignOut}
                title="Sign out"
                className="text-[11px] font-semibold text-white/25 hover:text-white/55 transition-colors duration-150 ml-0.5"
              >
                ✕
              </button>
            </div>
          )}

          <span className="hidden lg:inline-flex items-center gap-1.5 text-[11.5px] text-white/25 font-medium ml-1">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" style={{ animation: "dotPulse 2.5s ease-in-out infinite" }} />
            online
          </span>
          {window.INTENT_API.FIXTURE_MODE && (
            <span
              className="inline-flex items-center gap-1.5 rounded-full px-2 py-1 text-[10.5px] font-bold text-white/50"
              style={{ background: "rgba(255,255,255,0.06)", border: "1px solid rgba(255,255,255,0.08)" }}
            >
              <span className="font-mono">FIXTURES</span>
            </span>
          )}
        </div>
      </div>
    </header>
  );
}

function NavLink({ label, active, onClick, accent }) {
  return (
    <button
      onClick={onClick}
      className={
        "px-3 py-1.5 rounded-lg text-[13px] font-semibold transition-all duration-150 " +
        (active ? "text-[#0F1013]" : "text-white/40 hover:text-white/70 hover:bg-white/[0.06]")
      }
      style={active ? { background: accent } : {}}
    >
      {label}
    </button>
  );
}

function App() {
  const [t, setTweak] = useTweaks(TWEAK_DEFAULTS);
  const [phase, setPhase] = useState("intent");
  const [page, setPage] = useState("home");
  const [result, setResult] = useState(null);
  const [source, setSource] = useState("typed");
  const [raw, setRaw] = useState("");
  const [err, setErr] = useState("");
  const [order, setOrder] = useState(null);
  const [confirming, setConfirming] = useState(false);
  const [overlay, setOverlay] = useState(null);
  const [calendarEvents, setCalendarEvents] = useState([]);
  const [linkLoading, setLinkLoading] = useState(false);
  const [linkError, setLinkError] = useState("");

  // Email-authenticated user only — no guest mode, no dev personas
  const [emailUser, setEmailUser] = useState(null);
  const [showLogin, setShowLogin] = useState(() => {
    const session = _loadSession();
    if (session && session.userData && session.token) {
      window.INTENT_API.setEmailToken(session.token, session.userData.user_id);
      return false;
    }
    return true;
  });

  useEffect(() => {
    const session = _loadSession();
    if (session && session.userData && session.token) {
      setEmailUser(session.userData);
      window.INTENT_API.setEmailToken(session.token, session.userData.user_id);
    }
  }, []);

  const lastIntentRef = useRef(null);
  const animDone = useRef(false), resolved = useRef(false);
  const resultRef = useRef(null), errRef = useRef("");

  // Active user is whoever is signed in
  const effectiveUser = emailUser
    ? { user_id: emailUser.user_id, display_name: emailUser.display_name }
    : null;
  const effectiveUserId = effectiveUser ? effectiveUser.user_id : null;

  const maybeAdvance = useCallback(() => {
    if (!(animDone.current && resolved.current)) return;
    if (errRef.current) setPhase("error");
    else setPhase("decision");
  }, []);

  const onAnimDone = useCallback(() => { animDone.current = true; maybeAdvance(); }, [maybeAdvance]);

  function begin(srcLabel, rawLabel) {
    animDone.current = false; resolved.current = false;
    resultRef.current = null; errRef.current = "";
    setResult(null); setErr(""); setOrder(null);
    setSource(srcLabel); setRaw(rawLabel || "");
    setOverlay(null);
    setPhase("thinking");
    setPage("home");
  }
  function settle(promise) {
    promise
      .then(r  => { resultRef.current = r; resolved.current = true; setResult(r);                    maybeAdvance(); })
      .catch(e => { errRef.current = e.detail || e.message || "Something went wrong."; resolved.current = true; setErr(errRef.current); maybeAdvance(); });
  }

  const runTyped = (text) => {
    lastIntentRef.current = { type: "typed", text };
    setSource("typed"); begin("typed", text);
    settle(window.INTENT_API.postIntent({ source: "typed", raw_input: text }));
  };

  const runLink = async (url) => {
    setLinkLoading(true); setLinkError("");
    try {
      const data = await window.INTENT_API.postLink(url);
      setLinkLoading(false); setOverlay(null);
      const intent = data.intent;
      begin("link", contextLabel(intent));
      const signalPayload = { ...intent, _linkUrl: (data.metadata || {}).url || url };
      lastIntentRef.current = { type: "link", signalPayload };
      settle(
        window.INTENT_API.postContextSignal(signalPayload).catch(() => {
          const fallback = buildContextQuery(intent);
          return window.INTENT_API.postIntent({ source: "typed", raw_input: fallback });
        })
      );
    } catch (e) {
      setLinkLoading(false);
      setLinkError(e.detail || e.message || "Could not extract intent from that link.");
    }
  };

  const [calSyncing, setCalSyncing] = useState(false);
  const [calSyncMsg, setCalSyncMsg] = useState("");

  const runCalendarSignal = (calEvent) => {
    const pred = calEvent.prediction;
    lastIntentRef.current = { type: "calendar", calEvent };
    begin("ambient", calEvent.event.event_title);
    settle(
      window.INTENT_API.postContextSignal({
        intent: pred.intent, entities: pred.entities || [],
        event_type: pred.event_type || null, people_count: pred.people_count || null,
      }).catch(() => {
        const fallback = buildContextQuery(pred);
        return window.INTENT_API.postIntent({ source: "typed", raw_input: fallback });
      })
    );
  };

  const syncCalendar = async () => {
    setCalSyncing(true); setCalSyncMsg("");
    try {
      const results = await window.INTENT_API.syncCalendar(7, 10);
      setCalendarEvents(results);
      const ok = results.filter(r => r.prediction).length;
      setCalSyncMsg(`Synced ${ok} event${ok !== 1 ? "s" : ""} with shopping intent`);
      setCalSyncing(false);
      setTimeout(() => setCalSyncMsg(""), 6000);
    } catch (e) {
      setCalSyncing(false);
      throw e; // let CalendarConnectModal show its own error message
    }
  };

  const handleEmailSignedIn = useCallback((userData, token) => {
    setEmailUser(userData);
    setShowLogin(false);
    _saveSession(userData, token);
    window.INTENT_API.setEmailToken(token, userData.user_id);
  }, []);

  const handleEmailSignOut = useCallback(() => {
    setEmailUser(null);
    setShowLogin(true);
    _clearSession();
    window.INTENT_API.setEmailToken(null, null);
    window.INTENT_API.setActiveUser(null);
    setPage("home");
    setPhase("intent");
  }, []);

  const [orderVersion, setOrderVersion] = useState(0);

  const confirm = () => {
    if (!result) return;
    setConfirming(true);
    const bundleItems = result.bundle && result.bundle.items ? result.bundle.items : [];
    window.INTENT_API.postConfirm(result.bundle.bundle_id, bundleItems)
      .then(o => { setOrder(o); setConfirming(false); setPhase("confirmed"); setOrderVersion(v => v + 1); })
      .catch(() => { setConfirming(false); setErr("Order could not be placed. Try again."); setPhase("error"); });
  };

  const reset = () => { setPhase("intent"); setResult(null); setOrder(null); setErr(""); setOverlay(null); };

  const accent = t.accent;
  const speed  = SPEED_MAP[t.engineSpeed] || 1;
  const cur    = result && result.intent_spec.constraints ? result.intent_spec.constraints.currency : "USD";

  if (showLogin) {
    return <LoginScreen accent={accent} onSignedIn={handleEmailSignedIn} />;
  }

  const renderPage = () => {
    if (page === "profile") {
      return (
        <main className="flex-1 flex justify-center pt-6 pb-10">
          <ProfilePage activeUser={effectiveUser} accent={accent} emailUser={emailUser} onSignOut={handleEmailSignOut} orderVersion={orderVersion} />
        </main>
      );
    }
    if (page === "orders") {
      return (
        <main className="flex-1 flex justify-center pt-6 pb-10">
          <OrdersPage activeUser={effectiveUser} accent={accent} orderVersion={orderVersion} />
        </main>
      );
    }

    return (
      <main className="flex-1 flex items-start justify-center pt-10 sm:pt-16 pb-10">
        {phase === "intent" && (
          <div className="w-full flex flex-col items-center gap-0">
            <IntentSurface
              accent={accent} onTyped={runTyped}
              onOpenLink={() => { setLinkError(""); setOverlay("link"); }}
              calendarEvents={calendarEvents} onCalendarSignal={runCalendarSignal}
              onSyncCalendar={syncCalendar} calSyncing={calSyncing} calSyncMsg={calSyncMsg}
            />
            {/* No key — component persists across navigations; effect handles user changes */}
            <RecommendationsStrip activeUser={effectiveUser} accent={accent} onTyped={runTyped} />
          </div>
        )}
        {phase === "thinking" && (
          <EngineMoment accent={accent} speed={speed} spec={result && result.intent_spec}
            rawLabel={raw} sourceLabel={sourceLabel(source)} onDone={onAnimDone} />
        )}
        {phase === "decision" && result && (
          <DecisionView result={result} source={source} accent={accent} density={t.density}
            confirming={confirming} onConfirm={confirm} onBack={reset} showTiming={t.showTiming} />
        )}
        {phase === "confirmed" && order && (
          <ConfirmView order={order} total={result ? result.bundle.total_price : null} cur={cur} accent={accent} onRestart={reset} />
        )}
        {phase === "error" && <ErrorView detail={err} onBack={reset} />}
      </main>
    );
  };

  return (
    <div className="min-h-screen flex flex-col" style={{ "--accent": accent }}>
      <TopBar
        accent={accent}
        emailUser={emailUser}
        onSignOut={handleEmailSignOut}
        page={page}
        onSetPage={setPage}
      />

      {renderPage()}

      {overlay === "link" && (
        <MagicLinkScreen accent={accent} onSubmitLink={runLink} onClose={() => { setLinkError(""); setOverlay(null); }}
          linkLoading={linkLoading} linkError={linkError} />
      )}

      <TweaksPanel title="Tweaks">
        <TweakSection label="Brand" />
        <TweakColor label="Action accent" value={t.accent}
          options={["#FF9900", "#FEBD69", "#E47911", "#0F9D58", "#2A6FDB"]}
          onChange={v => setTweak("accent", v)} />
        <TweakSection label="Engine moment" />
        <TweakRadio label="Pace" value={t.engineSpeed} options={["instant", "fast", "cinematic"]}
          onChange={v => setTweak("engineSpeed", v)} />
        <TweakToggle label={'Show "decided in Xms"'} value={t.showTiming} onChange={v => setTweak("showTiming", v)} />
        <TweakSection label="Layout" />
        <TweakRadio label="Card density" value={t.density} options={["compact", "regular"]}
          onChange={v => setTweak("density", v)} />
      </TweaksPanel>
    </div>
  );
}

function sourceLabel(s) {
  return s === "link" ? "Scanning the link" : s === "ambient" ? "Resolving calendar event" : "Resolving your intent";
}
function contextLabel(intent) {
  const parts = [];
  if (intent.intent && intent.intent !== "unknown") parts.push(intent.intent);
  if (intent.entities && intent.entities.length > 0) parts.push(intent.entities.slice(0, 3).join(", "));
  if (intent.event_type) parts.push(intent.event_type.replace(/_/g, " "));
  return parts.length > 0 ? parts.join(" — ") : "Context signal";
}
function buildContextQuery(intent) {
  const parts = [];
  if (intent.intent && intent.intent !== "unknown") parts.push(intent.intent);
  if (intent.event_type) parts.push("for " + intent.event_type.replace(/_/g, " "));
  if (intent.people_count) parts.push("for " + intent.people_count + " people");
  if (intent.entities && intent.entities.length > 0) parts.push("including " + intent.entities.slice(0, 8).join(", "));
  return parts.join(" ") || "shopping";
}

ReactDOM.createRoot(document.getElementById("root")).render(<App />);
