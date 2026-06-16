/* Intent Engine — Overlays: MagicLink, Signals, Confirm, Error — dark redesign */

/* ---------- Magic Link Resolver overlay ---------- */
function MagicLinkScreen({ onSubmitLink, onClose, accent, linkLoading, linkError }) {
  const [url, setUrl] = React.useState("");
  const inputRef = React.useRef(null);

  React.useEffect(() => { if (inputRef.current) inputRef.current.focus(); }, []);

  const submit = () => { const u = url.trim(); if (u) onSubmitLink(u); };

  const EXAMPLES = [
    { label: "YouTube recipe", hint: "youtube.com/watch?v=..." },
    { label: "DIY blog", hint: "any article or how-to page" },
    { label: "Fitness guide", hint: "workout routines, gear lists" },
  ];

  return (
    <div className="fixed inset-0 z-30 overflow-y-auto" style={{ background: "#0F1013", animation: "fadeIn .25s ease" }}>
      {/* Ambient glow */}
      <div className="pointer-events-none fixed inset-0 overflow-hidden">
        <div className="absolute top-[-10%] right-[-5%] w-[400px] h-[400px] rounded-full opacity-[0.06]"
             style={{ background: `radial-gradient(circle, ${accent}, transparent 65%)` }} />
      </div>

      {/* Header */}
      <div
        className="sticky top-0 z-10 backdrop-blur-xl"
        style={{ background: "rgba(15,16,19,0.88)", borderBottom: "1px solid rgba(255,255,255,0.07)" }}
      >
        <div className="max-w-[760px] mx-auto px-6 h-14 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <span
              className="flex items-center justify-center w-8 h-8 rounded-lg"
              style={{ background: `linear-gradient(135deg, ${accent}, #E47911)` }}
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#0F1013" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round">
                <path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/>
                <path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>
              </svg>
            </span>
            <span className="text-[15.5px] font-bold text-white tracking-[-0.01em]">Magic Link</span>
          </div>
          <button onClick={onClose} className="text-[13px] font-semibold text-white/35 hover:text-white/65 transition-colors">
            Close ✕
          </button>
        </div>
      </div>

      <div className="max-w-[620px] mx-auto px-6 pt-14 pb-12">
        <div className="text-center">
          <h1 className="text-[32px] sm:text-[40px] font-bold tracking-[-0.025em] text-white leading-[1.1]">
            Paste any link
          </h1>
          <p className="mt-3 text-[16px] text-white/45 max-w-[440px] mx-auto leading-relaxed">
            YouTube video, recipe blog, DIY article — engine scrapes it, extracts intent, builds a bundle.
          </p>
        </div>

        {/* URL input */}
        <div className="mt-10">
          <div
            className={"input-wrap relative flex items-center gap-2 rounded-2xl px-3 py-2.5 transition-all duration-200 " +
              (linkLoading ? "" : "")}
            style={{
              background: "rgba(255,255,255,0.05)",
              border: `1px solid ${linkLoading ? `${accent}55` : "rgba(255,255,255,0.10)"}`,
            }}
          >
            {linkLoading ? (
              <svg className="ml-1.5 shrink-0 animate-spin" width="20" height="20" viewBox="0 0 24 24" fill="none">
                <circle cx="12" cy="12" r="9" stroke={`${accent}30`} strokeWidth="3"/>
                <path d="M21 12a9 9 0 0 0-9-9" stroke={accent} strokeWidth="3" strokeLinecap="round"/>
              </svg>
            ) : (
              <svg className="ml-1.5 shrink-0 text-white/25" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/>
                <path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>
              </svg>
            )}
            <input
              ref={inputRef}
              value={url}
              onChange={e => setUrl(e.target.value)}
              onKeyDown={e => { if (e.key === "Enter" && !linkLoading) submit(); }}
              placeholder="https://www.youtube.com/watch?v=..."
              disabled={linkLoading}
              aria-label="Paste a URL"
              className="flex-1 bg-transparent outline-none text-[16px] text-white placeholder:text-white/25 py-1.5 disabled:opacity-50"
            />
            <button
              onClick={submit}
              disabled={!url.trim() || linkLoading}
              className="shrink-0 rounded-xl px-5 py-2.5 text-[14.5px] font-bold text-[#0F1013] transition-all duration-200 disabled:opacity-30 disabled:cursor-not-allowed enabled:hover:brightness-[1.06] active:translate-y-px"
              style={{ background: url.trim() && !linkLoading ? `linear-gradient(135deg, ${accent}, #E47911)` : "rgba(255,255,255,0.08)" }}
            >
              <span style={url.trim() && !linkLoading ? { color: "#0F1013" } : { color: "rgba(255,255,255,0.25)" }}>
                {linkLoading ? "Scanning…" : "Scan Link"}
              </span>
            </button>
          </div>

          {linkLoading && (
            <div className="mt-4 flex items-center justify-center gap-2 text-[13.5px] font-medium text-white/40 animate-pulse">
              <svg className="animate-spin" width="15" height="15" viewBox="0 0 24 24" fill="none">
                <circle cx="12" cy="12" r="9" stroke="rgba(255,255,255,0.10)" strokeWidth="3"/>
                <path d="M21 12a9 9 0 0 0-9-9" stroke={accent} strokeWidth="3" strokeLinecap="round"/>
              </svg>
              Scraping content and extracting intent…
            </div>
          )}

          {linkError && (
            <div className="mt-4 rounded-xl px-4 py-3 text-[13.5px] font-medium text-red-400"
                 style={{ background: "rgba(239,68,68,0.10)", border: "1px solid rgba(239,68,68,0.20)" }}>
              {linkError}
            </div>
          )}
        </div>

        {/* How it works */}
        <div className="mt-12">
          <div className="text-[10.5px] font-bold uppercase tracking-[0.11em] text-white/25 mb-4 text-center">How it works</div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            {[
              { step: "1", title: "Paste", desc: "Drop any URL — YouTube, blog, recipe page, DIY guide." },
              { step: "2", title: "Scrape", desc: "Engine reads structured data from the page in milliseconds." },
              { step: "3", title: "Resolve", desc: "LLM extracts intent and entities → one ready bundle." },
            ].map(s => (
              <div
                key={s.step}
                className="rounded-xl p-4 text-center"
                style={{ background: "rgba(255,255,255,0.04)", border: "1px solid rgba(255,255,255,0.08)" }}
              >
                <span
                  className="inline-flex items-center justify-center w-8 h-8 rounded-full text-[12.5px] font-bold text-[#0F1013] mb-2"
                  style={{ background: `linear-gradient(135deg, ${accent}, #E47911)` }}
                >{s.step}</span>
                <div className="text-[14.5px] font-semibold text-white/80">{s.title}</div>
                <div className="mt-1 text-[12.5px] text-white/40 leading-snug">{s.desc}</div>
              </div>
            ))}
          </div>
        </div>

        {/* Works with */}
        <div className="mt-8 flex flex-wrap items-center justify-center gap-2">
          <span className="text-[12px] text-white/25 font-medium">Works with</span>
          {EXAMPLES.map(ex => (
            <span
              key={ex.label}
              className="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-[12px] text-white/45 font-medium"
              style={{ background: "rgba(255,255,255,0.05)", border: "1px solid rgba(255,255,255,0.08)" }}
            >
              <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"><path d="M5 12.5 10 17l9-10"/></svg>
              {ex.label}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}

/* ---------- Ambient Signals panel ---------- */
function SignalsPanel({ events, onSignal, onClose, accent }) {
  return (
    <div className="fixed inset-0 z-30 flex justify-end" style={{ animation: "fadeIn .25s ease" }} onClick={onClose}>
      <div className="absolute inset-0" style={{ background: "rgba(15,16,19,0.65)", backdropFilter: "blur(4px)" }} />
      <div
        onClick={e => e.stopPropagation()}
        className="relative w-full max-w-[420px] h-full flex flex-col"
        style={{
          background: "#18181C",
          border: "1px solid rgba(255,255,255,0.08)",
          borderRight: "none",
          animation: "slideLeft .30s cubic-bezier(.2,.8,.25,1)",
          boxShadow: "-20px 0 60px rgba(0,0,0,0.50)",
        }}
      >
        <div className="px-5 py-4 flex items-center justify-between" style={{ borderBottom: "1px solid rgba(255,255,255,0.07)" }}>
          <div>
            <div className="flex items-center gap-2">
              <span className="relative flex h-2.5 w-2.5">
                <span className="absolute inline-flex h-full w-full rounded-full opacity-50 animate-ping" style={{ background: accent }} />
                <span className="relative inline-flex rounded-full h-2.5 w-2.5" style={{ background: accent }} />
              </span>
              <h3 className="text-[15.5px] font-bold text-white">Ambient signals</h3>
            </div>
            <p className="text-[12px] text-white/35 mt-0.5">Detected needs from your context.</p>
          </div>
          <button onClick={onClose} className="text-white/30 hover:text-white/60 p-1 transition-colors">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"><path d="M18 6 6 18M6 6l12 12"/></svg>
          </button>
        </div>
        <div className="p-4 space-y-3 overflow-y-auto flex-1">
          {events.map((e, i) => (
            <button
              key={e.key}
              onClick={() => onSignal(e)}
              className={"w-full text-left rounded-2xl p-4 transition-all duration-200 group " +
                (e._isContext ? "hover:border-amber-500/30" : "hover:border-white/[0.14]")}
              style={{
                background: e._isContext ? "rgba(255,153,0,0.05)" : "rgba(255,255,255,0.04)",
                border: `1px solid ${e._isContext ? "rgba(255,153,0,0.14)" : "rgba(255,255,255,0.08)"}`,
              }}
            >
              <div className="flex items-center justify-between">
                <span className={"text-[10.5px] font-bold uppercase tracking-[0.08em] " +
                  (e._isContext ? "text-amber-400" : "text-white/30")}>
                  {e._isContext ? "context · " + (e._signal.intent.source || "auto") : (e.event.event_type || "").replace("_", " ")}
                </span>
                <span className="text-[11.5px] font-bold opacity-0 group-hover:opacity-100 transition-opacity inline-flex items-center gap-1"
                      style={{ color: e._isContext ? accent : "rgba(255,255,255,0.55)" }}>
                  Resolve <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round"><path d="m9 6 6 6-6 6"/></svg>
                </span>
              </div>
              <div className="mt-1.5 text-[15px] font-semibold text-white">{e.label}</div>
              <div className="text-[12px] text-white/40 mt-0.5">{e.sub}</div>
              {e._isContext && e._signal.intent.entities && e._signal.intent.entities.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1">
                  {e._signal.intent.entities.slice(0, 5).map(ent => (
                    <span key={ent} className="inline-block rounded-full px-2 py-0.5 text-[11px] font-medium bg-amber-500/[0.12] border border-amber-500/[0.22] text-amber-400">{ent}</span>
                  ))}
                </div>
              )}
            </button>
          ))}
        </div>
        <div className="px-5 py-3 text-[10.5px] text-white/20 font-mono" style={{ borderTop: "1px solid rgba(255,255,255,0.06)" }}>
          POST /ambient/simulate · raw event dict
        </div>
      </div>
    </div>
  );
}

/* ---------- Confirm / done ---------- */
function ConfirmView({ order, total, cur, onRestart, accent }) {
  return (
    <div className="w-full max-w-[440px] mx-auto px-6 text-center" style={{ animation: "riseIn .5s cubic-bezier(.2,.8,.25,1) both" }}>
      {/* Success icon */}
      <div
        className="mx-auto flex items-center justify-center w-16 h-16 rounded-full mb-5"
        style={{
          background: "rgba(34,197,94,0.12)",
          border: "1px solid rgba(34,197,94,0.22)",
          boxShadow: "0 0 30px rgba(34,197,94,0.15)",
        }}
      >
        <svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="#22C55E" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
          <path d="M5 12.5 10 17l9-10"/>
        </svg>
      </div>
      <h2 className="text-[26px] font-bold tracking-[-0.015em] text-white">That was one tap.</h2>
      <p className="mt-2 text-[15px] text-white/45">Order placed. No cart, no checkout — the engine handled it.</p>

      <div
        className="mt-7 rounded-2xl overflow-hidden text-left"
        style={{
          background: "rgba(255,255,255,0.04)",
          border: "1px solid rgba(255,255,255,0.08)",
          boxShadow: "0 16px 48px rgba(0,0,0,0.30)",
        }}
      >
        <ConfirmRow label="Order" value={<span className="font-mono font-bold text-white">{order.order_id}</span>} />
        <ConfirmRow label="Status" value={<span className="inline-flex items-center gap-1.5 font-semibold text-emerald-400"><Dot color="#22C55E" />{order.status}</span>} />
        <ConfirmRow label="Arrives" value={<span className="font-semibold text-white">{fmtDateTime(order.eta)}</span>} />
        {total != null && <ConfirmRow label="Charged" value={<span className="font-bold text-white">{money(total, cur)}</span>} />}
      </div>

      <button
        onClick={onRestart}
        className="mt-6 inline-flex items-center gap-2 rounded-full px-5 py-2.5 text-[14px] font-semibold text-white/70 hover:text-white transition-colors duration-150"
        style={{ background: "rgba(255,255,255,0.07)", border: "1px solid rgba(255,255,255,0.10)" }}
      >
        Resolve another need
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12h14M13 6l6 6-6 6"/></svg>
      </button>
    </div>
  );
}

function ConfirmRow({ label, value }) {
  return (
    <div className="flex items-center justify-between px-5 py-3.5" style={{ borderBottom: "1px solid rgba(255,255,255,0.06)" }}>
      <span className="text-[12px] font-semibold uppercase tracking-[0.07em] text-white/30">{label}</span>
      <span className="text-[14px]">{value}</span>
    </div>
  );
}

/* ---------- Error view ---------- */
function ErrorView({ detail, onBack }) {
  return (
    <div className="w-full max-w-[440px] mx-auto px-6 text-center" style={{ animation: "riseIn .45s cubic-bezier(.2,.8,.25,1) both" }}>
      <div
        className="mx-auto flex items-center justify-center w-13 h-13 rounded-full mb-4"
        style={{ width: 52, height: 52, background: "rgba(251,146,60,0.10)", border: "1px solid rgba(251,146,60,0.20)" }}
      >
        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#FB923C" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M12 8v5"/>
          <circle cx="12" cy="16.5" r="0.6" fill="#FB923C" stroke="none"/>
          <circle cx="12" cy="12" r="9"/>
        </svg>
      </div>
      <h2 className="text-[20px] font-bold text-white tracking-[-0.01em]">Couldn't assemble a bundle</h2>
      <p className="mt-2 text-[14px] text-white/45 leading-relaxed">{detail}</p>
      <button
        onClick={onBack}
        className="mt-6 inline-flex items-center gap-2 rounded-full px-5 py-2.5 text-[14px] font-semibold text-white/65 hover:text-white transition-colors duration-150"
        style={{ background: "rgba(255,255,255,0.07)", border: "1px solid rgba(255,255,255,0.10)" }}
      >
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round"><path d="m15 18-6-6 6-6"/></svg>
        Back to start
      </button>
    </div>
  );
}

Object.assign(window, { MagicLinkScreen, SignalsPanel, ConfirmView, ErrorView });
