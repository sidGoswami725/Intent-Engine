/* Intent Engine — Intent surface (home) — dark AI-native redesign */

const DEMO_INPUTS = [
  "pasta dinner for 4 tonight",
  "my MacBook 96W charger broke, need USB-C",
  "vegan pasta recipe for 2",
  "I want to start running",
];

function RotatingPlaceholder({ active }) {
  const [i, setI] = useState(0);
  useEffect(() => {
    if (!active) return;
    const id = setInterval(() => setI(p => (p + 1) % DEMO_INPUTS.length), 2600);
    return () => clearInterval(id);
  }, [active]);
  return DEMO_INPUTS[i];
}

function IntentSurface({ onTyped, onOpenLink, accent, calendarEvents, onCalendarSignal, onSyncCalendar, calSyncing, calSyncMsg }) {
  const [val, setVal] = useState("");
  const [phI, setPhI] = useState(0);
  const inputRef = useRef(null);
  const [showCalModal, setShowCalModal] = useState(false);

  useEffect(() => {
    const id = setInterval(() => setPhI(p => (p + 1) % DEMO_INPUTS.length), 2800);
    return () => clearInterval(id);
  }, []);

  const submit = () => { const t = val.trim(); if (t) onTyped(t); };
  const useDemo = (t) => { setVal(t); onTyped(t); };

  return (
    <div className="w-full max-w-[820px] mx-auto px-6 flex flex-col items-center text-center">
      {/* Status badge */}
      <div
        className="inline-flex items-center gap-2 rounded-full px-3 py-1.5 text-[12px] font-medium text-white/50 mb-8"
        style={{
          background: "rgba(255,255,255,0.05)",
          border: "1px solid rgba(255,255,255,0.08)",
        }}
      >
        <span className="w-1.5 h-1.5 rounded-full" style={{ background: accent, animation: "dotPulse 2s ease-in-out infinite" }} />
        Intent → one explained decision, in seconds
      </div>

      {/* Hero headline */}
      <h1 className="text-[44px] sm:text-[58px] leading-[1.04] font-bold tracking-[-0.025em] text-white">
        What do you{" "}
        <span style={{
          background: `linear-gradient(135deg, ${accent} 0%, #FFBE59 100%)`,
          WebkitBackgroundClip: "text",
          WebkitTextFillColor: "transparent",
          backgroundClip: "text",
        }}>
          need?
        </span>
      </h1>
      <p className="mt-4 text-[17px] text-white/45 max-w-[500px] leading-relaxed font-normal">
        Say it once. The engine turns it into constraints, decides on one complete bundle, and shows its reasoning.
      </p>

      {/* Intent input */}
      <div className="mt-10 w-full">
        <div
          className="input-wrap group relative flex items-center gap-2 rounded-2xl px-3 py-2 transition-all duration-200"
          style={{
            background: "rgba(255,255,255,0.05)",
            border: "1px solid rgba(255,255,255,0.10)",
            "--accent": accent,
          }}
        >
          <svg className="ml-1.5 shrink-0 text-white/25" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
            <circle cx="11" cy="11" r="7"/><path d="m20 20-3.2-3.2"/>
          </svg>
          <input
            ref={inputRef}
            value={val}
            onChange={e => setVal(e.target.value)}
            onKeyDown={e => { if (e.key === "Enter") submit(); }}
            placeholder={val ? "" : DEMO_INPUTS[phI]}
            aria-label="Describe what you need"
            className="flex-1 bg-transparent outline-none text-[18px] text-white placeholder:text-white/25 py-1.5"
          />
          <button
            onClick={submit}
            disabled={!val.trim()}
            className="shrink-0 rounded-xl px-5 py-2.5 text-[14.5px] font-bold text-[#0F1013] transition-all duration-200 disabled:opacity-30 disabled:cursor-not-allowed enabled:hover:brightness-[1.06] active:translate-y-px"
            style={{ background: val.trim() ? `linear-gradient(135deg, ${accent}, #E47911)` : "rgba(255,255,255,0.08)" }}
          >
            <span style={val.trim() ? {} : { color: "rgba(255,255,255,0.30)" }}>Resolve</span>
          </button>
        </div>

        {/* Quick demo chips */}
        <div className="mt-3 flex flex-wrap items-center justify-center gap-2">
          <span className="text-[12px] text-white/25 mr-1">Try</span>
          {DEMO_INPUTS.map(d => (
            <button
              key={d}
              onClick={() => useDemo(d)}
              className="rounded-full px-3 py-1.5 text-[12px] text-white/45 transition-all duration-150 hover:text-white/70"
              style={{ background: "rgba(255,255,255,0.05)", border: "1px solid rgba(255,255,255,0.07)" }}
            >
              {d}
            </button>
          ))}
        </div>
      </div>


      {/* 3-way entry cards */}
      <div className="mt-12 w-full">
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <EntryCard
            tag="Type" title="Free text" desc="Describe the need in your words."
            onClick={() => inputRef.current && inputRef.current.focus()}
            accent={accent}
            icon={<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M4 7V5h16v2M9 19h6M12 5v14"/></svg>}
          />
          <EntryCard
            tag="From a link" title="Magic Link" desc="Paste a URL — video, article — get a bundle."
            onClick={onOpenLink}
            accent={accent}
            icon={<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>}
          />
          <EntryCard
            tag="Calendar" title="Connect Calendar" desc="Sync Google Calendar — engine predicts what you need."
            onClick={() => setShowCalModal(true)}
            loading={calSyncing}
            accent={accent}
            connected={calendarEvents && calendarEvents.length > 0}
            icon={<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18M8 14h.01M12 14h.01M16 14h.01M8 18h.01M12 18h.01"/></svg>}
          />
        </div>
        <div className="mt-5 flex items-center justify-center gap-3 text-[12px] font-medium text-white/25">
          <span className="h-px w-10 bg-white/10" />
          Three ways in — one engine, one decision
          <span className="h-px w-10 bg-white/10" />
        </div>
      </div>

      {showCalModal && (
        <CalendarConnectModal
          accent={accent}
          onClose={() => setShowCalModal(false)}
          onSyncCalendar={onSyncCalendar}
          calSyncing={calSyncing}
          calSyncMsg={calSyncMsg}
          calendarEvents={calendarEvents}
          onCalendarSignal={onCalendarSignal}
        />
      )}
    </div>
  );
}

function EntryCard({ tag, title, desc, icon, onClick, loading, accent, connected }) {
  return (
    <button
      onClick={onClick}
      disabled={loading}
      className={"group text-left rounded-2xl p-4 transition-all duration-200 focus:outline-none" +
        (loading ? " opacity-60 cursor-wait" : " hover:border-white/[0.14]")}
      style={{
        background: "rgba(255,255,255,0.04)",
        border: connected ? `1px solid rgba(34,197,94,0.30)` : "1px solid rgba(255,255,255,0.08)",
      }}
    >
      <div className="flex items-center justify-between">
        <span
          className={"flex items-center justify-center w-9 h-9 rounded-xl text-white/70 transition-all duration-200 group-hover:text-white" +
            (loading ? " animate-pulse" : "")}
          style={{ background: connected ? "rgba(34,197,94,0.12)" : "rgba(255,255,255,0.08)" }}
        >
          {icon}
        </span>
        <div className="flex items-center gap-1.5">
          {connected && (
            <span className="inline-flex items-center gap-1 text-[10.5px] font-bold text-emerald-400">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
              connected
            </span>
          )}
          <span className="text-[10.5px] font-bold uppercase tracking-[0.08em] text-white/25">{tag}</span>
        </div>
      </div>
      <div className="mt-3 text-[15px] font-semibold text-white/85">{title}</div>
      <div className="mt-1 text-[12.5px] leading-snug text-white/40">{desc}</div>
    </button>
  );
}

function CalendarConnectModal({ accent, onClose, onSyncCalendar, calSyncing, calSyncMsg, calendarEvents, onCalendarSignal }) {
  const [syncError, setSyncError] = useState("");
  const [synced, setSynced] = useState(calendarEvents && calendarEvents.length > 0);
  const [showEvents, setShowEvents] = useState(calendarEvents && calendarEvents.length > 0);

  const handleConnect = async () => {
    setSyncError("");
    try {
      await onSyncCalendar();
      setSynced(true);
      setShowEvents(true);
    } catch (e) {
      setSyncError(e.message || "Could not connect calendar.");
    }
  };

  const events = calendarEvents || [];
  const connectedEvents = events.filter(ce => ce.prediction && ce.prediction.intent !== "unknown");

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center px-4"
      style={{ background: "rgba(0,0,0,0.65)", backdropFilter: "blur(6px)" }}
      onClick={e => { if (e.target === e.currentTarget) onClose(); }}
    >
      <div
        className="relative w-full max-w-[480px] rounded-2xl overflow-hidden"
        style={{
          background: "#18181C",
          border: "1px solid rgba(255,255,255,0.10)",
          boxShadow: "0 32px 80px rgba(0,0,0,0.55)",
          animation: "riseIn .3s cubic-bezier(.2,.8,.25,1) both",
        }}
      >
        {/* Header */}
        <div className="flex items-center justify-between px-6 pt-5 pb-4" style={{ borderBottom: "1px solid rgba(255,255,255,0.07)" }}>
          <div className="flex items-center gap-3">
            <span className="flex items-center justify-center w-9 h-9 rounded-xl" style={{ background: "rgba(255,255,255,0.06)" }}>
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke={accent} strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                <rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18M8 14h.01M12 14h.01M16 14h.01M8 18h.01M12 18h.01"/>
              </svg>
            </span>
            <div>
              <div className="text-[15px] font-bold text-white">Google Calendar</div>
              <div className="text-[12px] text-white/40">Ambient shopping intelligence</div>
            </div>
          </div>
          <button onClick={onClose} className="text-white/30 hover:text-white/60 transition-colors text-[18px] leading-none">✕</button>
        </div>

        <div className="px-6 py-5 space-y-5">
          {/* Feature explanation */}
          {!synced && (
            <div className="space-y-3">
              <p className="text-[14px] text-white/60 leading-relaxed">
                Connect your Google Calendar and the engine automatically detects upcoming events — dinner parties, trips, workouts — and predicts what you'll need to buy.
              </p>
              <div className="space-y-2">
                {[
                  ["Birthday party next Saturday", "Gift wrap, candles, party supplies"],
                  ["Team dinner on Friday", "Ingredients for 8 people"],
                  ["Morning run streak", "Protein bars, electrolytes"],
                ].map(([event, needs]) => (
                  <div key={event} className="flex items-start gap-3 rounded-xl px-3.5 py-2.5" style={{ background: "rgba(255,255,255,0.04)", border: "1px solid rgba(255,255,255,0.07)" }}>
                    <svg className="mt-0.5 shrink-0" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke={accent} strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
                      <rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>
                    </svg>
                    <div>
                      <div className="text-[12.5px] font-semibold text-white/80">{event}</div>
                      <div className="text-[11.5px] text-white/35 mt-0.5">→ {needs}</div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Connected state — show events */}
          {synced && showEvents && events.length > 0 && (
            <div className="space-y-2" style={{ animation: "fadeUp .3s cubic-bezier(.2,.8,.25,1) both" }}>
              <div className="flex items-center gap-2 mb-3">
                <span className="w-2 h-2 rounded-full bg-emerald-400" style={{ animation: "dotPulse 2s ease-in-out infinite" }} />
                <span className="text-[13px] font-semibold text-emerald-400">Calendar connected</span>
                <span className="text-[12px] text-white/30">· {connectedEvents.length} event{connectedEvents.length !== 1 ? "s" : ""} with shopping intent</span>
              </div>
              {events.slice(0, 4).map((ce, i) => {
                const pred = ce.prediction;
                const ev = ce.event;
                const hasIntent = pred && pred.intent && pred.intent !== "unknown";
                return (
                  <button
                    key={i}
                    onClick={() => { if (hasIntent) { onCalendarSignal(ce); onClose(); } }}
                    disabled={!hasIntent}
                    className={"w-full text-left rounded-xl p-3 transition-all duration-150 " + (hasIntent ? "hover:border-[color:var(--accent)]" : "opacity-40 cursor-default")}
                    style={{
                      "--accent": accent,
                      background: "rgba(255,255,255,0.04)",
                      border: `1px solid ${hasIntent ? "rgba(255,153,0,0.18)" : "rgba(255,255,255,0.07)"}`,
                    }}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-[10.5px] font-bold uppercase tracking-[0.07em]" style={{ color: hasIntent ? accent : "rgba(255,255,255,0.25)" }}>
                        {hasIntent ? pred.intent : "no intent detected"}
                      </span>
                      {hasIntent && <span className="text-[11px] font-bold" style={{ color: accent }}>Resolve →</span>}
                    </div>
                    <div className="mt-0.5 text-[13px] font-semibold text-white/80 truncate">{ev.event_title}</div>
                    <div className="text-[11.5px] text-white/35 mt-0.5">
                      {ev.start ? new Date(ev.start).toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" }) : ""}
                      {hasIntent && pred.entities && pred.entities.length > 0 && " · " + pred.entities.slice(0,3).join(", ")}
                    </div>
                  </button>
                );
              })}
            </div>
          )}

          {/* Error */}
          {syncError && (
            <div className="rounded-xl px-4 py-3 text-[13px] text-amber-400" style={{ background: "rgba(245,158,11,0.10)", border: "1px solid rgba(245,158,11,0.22)" }}>
              <div className="font-semibold mb-0.5">Calendar access restricted</div>
              <div className="text-white/55 text-[12.5px]">Google Calendar sync is in private beta. Only invited accounts can connect during this demo period.</div>
            </div>
          )}

          {/* CTA */}
          {!synced && (
            <div className="space-y-2.5">
              <button
                onClick={handleConnect}
                disabled={calSyncing}
                className="w-full flex items-center justify-center gap-2.5 rounded-xl py-3 text-[14px] font-bold transition-all duration-200 disabled:opacity-50"
                style={{ background: calSyncing ? "rgba(255,255,255,0.08)" : `linear-gradient(135deg, ${accent}, #E47911)`, color: calSyncing ? "rgba(255,255,255,0.4)" : "#0F1013" }}
              >
                {calSyncing ? (
                  <>
                    <span className="w-4 h-4 rounded-full border-2 border-white/30 border-t-white/80 animate-spin" />
                    Connecting…
                  </>
                ) : (
                  <>
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none">
                      <path d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" fill="#4285F4"/>
                      <path d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" fill="#34A853"/>
                      <path d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l3.66-2.84z" fill="#FBBC05"/>
                      <path d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z" fill="#EA4335"/>
                    </svg>
                    Connect with Google
                  </>
                )}
              </button>

              {/* Test-mode notice */}
              <div className="flex items-start gap-2 rounded-xl px-3.5 py-2.5" style={{ background: "rgba(255,255,255,0.06)", border: "1px solid rgba(255,255,255,0.12)" }}>
                <svg className="mt-0.5 shrink-0" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.60)" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                  <circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/>
                </svg>
                <p className="text-[11.5px] leading-relaxed text-white/60">
                  The live demo above uses the <span className="text-white font-semibold">developer's Google Calendar</span>. This app uses Google's OAuth in <span className="text-white font-semibold">testing mode</span> — only pre-approved Google accounts can connect their own calendar. Full access will be enabled after Google verification.
                </p>
              </div>
            </div>
          )}

          {synced && (
            <button
              onClick={onClose}
              className="w-full rounded-xl py-2.5 text-[13.5px] font-semibold text-white/50 hover:text-white/80 transition-colors"
              style={{ background: "rgba(255,255,255,0.05)", border: "1px solid rgba(255,255,255,0.08)" }}
            >
              Done
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

/* P7: Recommended for you strip */
function RecommendationsStrip({ activeUser, accent, onTyped }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const userId = activeUser ? activeUser.user_id : null;

  useEffect(() => {
    if (window.INTENT_API.FIXTURE_MODE) return;
    if (!userId) { setData(null); setError(""); setLoading(false); return; }
    let cancelled = false;
    setData(null);
    setError("");
    setLoading(true);
    window.INTENT_API.getRecommendations()
      .then(res => { if (!cancelled) { setData(res); setLoading(false); } })
      .catch(e => { if (!cancelled) { setError(e.message || "Could not load recommendations."); setLoading(false); } });
    return () => { cancelled = true; };
  }, [userId]);

  if (window.INTENT_API.FIXTURE_MODE) return null;

  const isPersonalized = activeUser && activeUser.user_id;
  const header = isPersonalized ? "Recommended for you" : "Popular picks";

  let contextLabel = "";
  if (data && isPersonalized) {
    const allPReasons = (data.bundle && data.bundle.trace && data.bundle.trace.selected || [])
      .flatMap(s => s.personalization_reasons || []);
    if (allPReasons.length > 0) contextLabel = allPReasons[0];
    else if (data.intent_spec && data.intent_spec.category && data.intent_spec.category !== "general")
      contextLabel = "Because you frequently buy " + data.intent_spec.category;
  }

  const items = data && data.bundle ? data.bundle.items.slice(0, 4) : [];

  return (
    <div className="w-full max-w-[820px] mx-auto px-6 mt-14">
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2.5">
          <span className="w-1.5 h-1.5 rounded-full" style={{ background: accent }} />
          <h2 className="text-[14px] font-semibold text-white/70">{header}</h2>
          {contextLabel && (
            <span className="hidden sm:inline text-[12px] font-medium text-white/30">· {contextLabel}</span>
          )}
        </div>
        {loading && <span className="text-[12px] font-medium text-white/25 animate-pulse">Loading…</span>}
      </div>

      {error && <div className="text-[12.5px] text-white/30 py-2">{error}</div>}

      {loading && !data && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          {[1,2,3,4].map(i => (
            <div key={i} className="rounded-2xl h-40 shimmer" style={{ border: "1px solid rgba(255,255,255,0.06)" }} />
          ))}
        </div>
      )}

      {!loading && items.length > 0 && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          {items.map(product => (
            <RecommendationCard
              key={product.id}
              product={product}
              trace={data && data.bundle && data.bundle.trace}
            />
          ))}
        </div>
      )}

      {!loading && !error && items.length === 0 && data && (
        <div className="text-center py-6 text-[13px] text-white/30">
          No recommendations available yet.
        </div>
      )}
    </div>
  );
}

function RecommendationCard({ product, trace }) {
  const traceItem = trace
    ? (trace.selected || []).find(s => s.sku === product.id)
    : null;
  const pReasons = traceItem ? (traceItem.personalization_reasons || []) : [];
  const reasons = traceItem ? (traceItem.reasons || []) : [];
  const displayReason = pReasons[0] || reasons[0] || null;
  const isPersonalized = pReasons.length > 0;

  return (
    <div
      className="text-left rounded-2xl p-3.5 flex flex-col"
      style={{ background: "rgba(255,255,255,0.04)", border: "1px solid rgba(255,255,255,0.08)" }}
    >
      <ProductThumb category={product.category} subcategory={product.subcategory} size={52} />
      <div className="mt-2.5 flex flex-col flex-1">
        <div className="text-[13px] font-semibold text-white/85 leading-snug line-clamp-2">{product.title}</div>
        <div className="mt-1.5 flex items-center gap-1.5">
          <Stars value={product.rating} size={11} />
          <span className="text-[11px] font-semibold text-white/55">{product.rating.toFixed(1)}</span>
        </div>
        <div className="mt-1 flex items-center justify-between gap-1">
          <span className="text-[13.5px] font-bold text-white/90">{money(product.price)}</span>
          <Chip tone="neutral" className="!py-0.5 !px-2 !text-[10.5px] capitalize">{product.subcategory || product.category}</Chip>
        </div>

        {/* Why this item is shown */}
        {displayReason && (
          <div
            className="mt-2.5 flex items-start gap-1.5 rounded-lg px-2.5 py-2"
            style={{
              background: isPersonalized ? "rgba(255,153,0,0.08)" : "rgba(255,255,255,0.04)",
              border: isPersonalized ? "1px solid rgba(255,153,0,0.18)" : "1px solid rgba(255,255,255,0.07)",
            }}
          >
            <span className="mt-px shrink-0 text-[10px]" style={{ color: isPersonalized ? "#FF9900" : "rgba(255,255,255,0.30)" }}>
              {isPersonalized ? "✦" : "↑"}
            </span>
            <span
              className="text-[11px] leading-snug"
              style={{ color: isPersonalized ? "rgba(255,200,80,0.90)" : "rgba(255,255,255,0.40)" }}
            >
              {displayReason}
            </span>
          </div>
        )}
      </div>
    </div>
  );
}

Object.assign(window, { IntentSurface, DEMO_INPUTS, RecommendationsStrip });
