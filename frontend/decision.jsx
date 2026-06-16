/* Intent Engine — Decision view (hero) + Why panel — dark AI-native redesign */

function DecisionView({ result, source, onConfirm, onBack, confirming, accent, density, showTiming = true }) {
  const { intent_spec: spec, bundle } = result;
  const trace = bundle.trace;
  const cur = (spec.constraints && spec.constraints.currency) || "USD";
  const bySku = {}; bundle.items.forEach(p => { bySku[p.id] = p; });

  const [reveal, setReveal] = useState(0);
  useEffect(() => {
    const t1 = requestAnimationFrame(() => setReveal(1));
    const t2 = setTimeout(() => setReveal(2), 350);
    const t3 = setTimeout(() => setReveal(3), 700);
    return () => { cancelAnimationFrame(t1); clearTimeout(t2); clearTimeout(t3); };
  }, []);

  const pad = density === "compact" ? "p-3" : "p-4";

  return (
    <div className="w-full max-w-[1140px] mx-auto px-4 sm:px-6 pb-24">
      {/* Header row */}
      <div className="flex items-center justify-between gap-3 mb-5">
        <button
          onClick={onBack}
          className="inline-flex items-center gap-1.5 text-[13px] font-semibold text-white/40 hover:text-white/70 transition-colors duration-150"
        >
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d="m15 18-6-6 6-6"/></svg>
          New intent
        </button>
        <div className="flex items-center gap-2.5">
          <SourceBadge source={source} />
          {showTiming && trace.time_ms != null && (
            <span className="hidden sm:inline-flex items-center gap-1.5 text-[11.5px] text-white/30 font-medium">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"><path d="M13 2 4 14h6l-1 8 9-12h-6l1-8Z"/></svg>
              {trace.time_ms.toFixed(2)} ms
            </span>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-[1.35fr_1fr] gap-4 items-start">
        {/* ===== LEFT: the bundle ===== */}
        <div
          className={"rounded-2xl overflow-hidden transition-all duration-500 ease-out " +
            (reveal >= 1 ? "opacity-100 translate-y-0" : "opacity-0 translate-y-5")}
          style={{
            background: "rgba(255,255,255,0.04)",
            border: "1px solid rgba(255,255,255,0.09)",
            backdropFilter: "blur(12px)",
            boxShadow: "0 20px 60px rgba(0,0,0,0.40)",
          }}
        >
          {/* Bundle header */}
          <div className="px-5 pt-5 pb-4" style={{ borderBottom: "1px solid rgba(255,255,255,0.07)" }}>
            <div className="flex items-center gap-2 text-[10.5px] font-bold uppercase tracking-[0.10em] text-white/30">
              <span className="flex items-center justify-center w-5 h-5 rounded-md text-[#0F1013]"
                    style={{ background: accent }}>
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12.5 10 17l9-10"/></svg>
              </span>
              The engine's decision
            </div>
            <h2 className="mt-2 text-[21px] font-bold tracking-[-0.015em] text-white">
              {bundleTitle(spec)}{" "}
              <span className="text-white/35 font-normal text-[18px]">· {bundle.items.length} items</span>
            </h2>
          </div>

          {/* Empty bundle honest-decline */}
          {bundle.items.length === 0 && bundle.explanation && (
            <div className="px-5 py-6 text-center">
              <div className="mx-auto w-10 h-10 rounded-full flex items-center justify-center mb-3"
                   style={{ background: "rgba(251,146,60,0.12)", border: "1px solid rgba(251,146,60,0.20)" }}>
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#FB923C" strokeWidth="2.2" strokeLinecap="round"><path d="M12 8v5"/><circle cx="12" cy="16.5" r="0.6" fill="#FB923C" stroke="none"/><circle cx="12" cy="12" r="9"/></svg>
              </div>
              <p className="text-[14px] text-white/55 leading-relaxed">{bundle.explanation}</p>
            </div>
          )}

          {/* Items */}
          {bundle.items.length > 0 && (
            <div style={{ borderBottom: "1px solid rgba(255,255,255,0.05)" }}>
              {bundle.items.map((p) => (
                <div key={p.id} className={`flex items-start gap-3.5 ${pad}`}
                     style={{ borderBottom: "1px solid rgba(255,255,255,0.05)" }}>
                  <ProductThumb category={p.category} subcategory={p.subcategory} size={density === "compact" ? 52 : 60} />
                  <div className="flex-1 min-w-0">
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="text-[15px] font-semibold text-white leading-snug">{p.title}</span>
                          {p.sponsored && (
                            <span className="text-[10px] font-semibold uppercase tracking-wide text-white/30 border border-white/[0.10] rounded px-1 py-px">Sponsored</span>
                          )}
                        </div>
                        <div className="mt-1 flex items-center gap-1.5 text-[12px] text-white/40">
                          <Stars value={p.rating} size={12} />
                          <span className="font-semibold text-white/60">{p.rating.toFixed(1)}</span>
                          <span className="text-white/25">({fmtCount(p.review_count)})</span>
                        </div>
                      </div>
                      <div className="text-right shrink-0">
                        <div className="text-[15.5px] font-bold text-white">{money(p.price, cur)}</div>
                      </div>
                    </div>
                    <div className="mt-2 flex flex-wrap items-center gap-1.5">
                      <StockBadge ok={p.availability} />
                      <EtaChip min={p.delivery_eta_min} />
                      {(p.dietary_flags || []).map(f => <Chip key={f} tone="green" className="!py-0.5">{f}</Chip>)}
                      {p.provides && Object.entries(p.provides).map(([k, v]) => (
                        <Chip key={k} tone="neutral" className="!py-0.5 font-mono !text-[10.5px]">{k}: {v}</Chip>
                      ))}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}

          {/* Total + confirm */}
          {bundle.items.length > 0 && (
            <div className="px-5 pt-4 pb-5" style={{ background: "rgba(255,255,255,0.02)" }}>
              <div className="flex items-end justify-between gap-4">
                <div>
                  <div className="text-[11px] font-bold uppercase tracking-[0.09em] text-white/30">Total</div>
                  <div className="flex items-baseline gap-2 mt-0.5">
                    <span className="text-[32px] font-bold tracking-[-0.025em] text-white">{money(bundle.total_price, cur)}</span>
                    {trace.totals.budget != null && (
                      <span className="text-[12px] font-semibold text-emerald-400">within {money(trace.totals.budget, cur)}</span>
                    )}
                  </div>
                </div>
                <div className="text-right">
                  <div className="text-[11px] font-bold uppercase tracking-[0.09em] text-white/30">Arrives in</div>
                  <div className="text-[17px] font-bold text-white flex items-center gap-1.5 justify-end mt-0.5">
                    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#60A5FA" strokeWidth="2.2" strokeLinecap="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>
                    {fmtEta(trace.totals.delivery_eta_min)}
                  </div>
                </div>
              </div>
              <button
                onClick={onConfirm}
                disabled={confirming}
                className="mt-4 w-full rounded-full py-3.5 text-[15.5px] font-bold text-[#0F1013] transition-all duration-200 enabled:hover:brightness-[1.06] active:translate-y-px disabled:opacity-60 inline-flex items-center justify-center gap-2 btn-glow"
                style={{ background: `linear-gradient(135deg, ${accent}, #E47911)` }}
              >
                {confirming
                  ? <><ConfirmSpinner />Placing order…</>
                  : <>Confirm · {money(bundle.total_price, cur)}</>
                }
              </button>
              <div className="mt-2.5 flex items-center justify-center gap-1.5 text-[11.5px] text-white/25">
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><rect x="4" y="10" width="16" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/></svg>
                One tap. No browsing, no cart to assemble.
              </div>
            </div>
          )}
        </div>

        {/* ===== RIGHT: why panel ===== */}
        <WhyPanel trace={trace} bySku={bySku} explanation={bundle.explanation} reveal={reveal} accent={accent} hasItems={bundle.items.length > 0} />
      </div>
    </div>
  );
}

function WhyPanel({ trace, bySku, explanation, reveal, accent, hasItems }) {
  const runnersUp = trace.rejected.filter(r => /^outscored by/i.test(r.reason));
  const realRejects = trace.rejected.filter(r => !/^outscored by/i.test(r.reason));
  const [showRunners, setShowRunners] = useState(false);

  return (
    <div
      className={"rounded-2xl overflow-hidden transition-all duration-500 " +
        (reveal >= 2 ? "opacity-100 translate-y-0" : "opacity-0 translate-y-4")}
      style={{
        background: "rgba(255,255,255,0.04)",
        border: "1px solid rgba(255,255,255,0.08)",
        backdropFilter: "blur(12px)",
        boxShadow: "0 8px 32px rgba(0,0,0,0.25)",
      }}
    >
      <div className="px-5 pt-4 pb-3" style={{ borderBottom: "1px solid rgba(255,255,255,0.07)" }}>
        <div className="text-[10.5px] font-bold uppercase tracking-[0.11em] text-white/30">Why this decision</div>
        {explanation && (
          <p className={"mt-2.5 text-[14px] leading-relaxed text-white/60 transition-all duration-500 " +
            (reveal >= 3 ? "opacity-100" : "opacity-0")}>
            {explanation}
          </p>
        )}
      </div>

      <div className="px-5 py-4 space-y-5 max-h-[60vh] overflow-y-auto">
        {/* Why this — selected */}
        {hasItems && trace.selected.length > 0 && (
          <section>
            <h4 className="flex items-center gap-1.5 text-[12px] font-semibold text-emerald-400 mb-2.5">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12.5 10 17l9-10"/></svg>
              Selected
            </h4>
            <div className="space-y-2">
              {trace.selected.map((s) => {
                const p = bySku[s.sku];
                return (
                  <div
                    key={s.sku}
                    className="rounded-xl p-3"
                    style={{ background: "rgba(255,255,255,0.03)", border: "1px solid rgba(255,255,255,0.07)" }}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[10.5px] font-bold uppercase tracking-[0.07em] text-white/30">{s.slot}</span>
                      <span className="font-mono text-[10px] text-white/20">{s.sku}</span>
                    </div>
                    <div className="text-[13px] font-semibold text-white/80 mt-0.5">{p ? p.title : s.sku}</div>
                    <ul className="mt-1.5 flex flex-wrap gap-1.5">
                      {s.reasons.map((r, j) => (
                        <li key={j}><Chip tone="green" className="!py-0.5 !text-[11px]">{r}</Chip></li>
                      ))}
                      {s.personalization_reasons && s.personalization_reasons.map((r, j) => (
                        <li key={"pr-" + j}>
                          <Chip tone="gold" className="!py-0.5 !text-[11px]">
                            <span className="mr-0.5">✦</span>Because you — {r}
                          </Chip>
                        </li>
                      ))}
                    </ul>
                  </div>
                );
              })}
            </div>
          </section>
        )}

        {/* Why not — rejected */}
        {realRejects.length > 0 && (
          <section>
            <h4 className="flex items-center gap-1.5 text-[12px] font-semibold text-red-400 mb-2.5">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round"><path d="M18 6 6 18M6 6l12 12"/></svg>
              Rejected
            </h4>
            <div className="space-y-1.5">
              {realRejects.map((r, i) => (
                <div
                  key={i}
                  className="flex items-start gap-2.5 rounded-lg px-3 py-2"
                  style={{ background: "rgba(239,68,68,0.07)", border: "1px solid rgba(239,68,68,0.14)" }}
                >
                  <span className="mt-[4px] w-1.5 h-1.5 rounded-full bg-red-500/60 shrink-0" />
                  <div className="min-w-0">
                    <span className="font-mono text-[10.5px] text-red-400/60">{r.sku}</span>
                    <div className="text-[12.5px] text-white/45 leading-snug">{r.reason}</div>
                  </div>
                </div>
              ))}
            </div>
            {runnersUp.length > 0 && (
              <button
                onClick={() => setShowRunners(s => !s)}
                className="mt-2 text-[11.5px] font-semibold text-white/30 hover:text-white/50 inline-flex items-center gap-1 transition-colors"
              >
                <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round"
                     style={{ transform: showRunners ? "rotate(90deg)" : "none", transition: ".2s" }}>
                  <path d="m9 6 6 6-6 6"/>
                </svg>
                {runnersUp.length} close runner{runnersUp.length > 1 ? "s" : ""}-up
              </button>
            )}
            {showRunners && (
              <div className="mt-1.5 space-y-1">
                {runnersUp.map((r, i) => (
                  <div key={i} className="flex items-center gap-2 px-3 py-1.5 text-[11.5px] text-white/25">
                    <span className="font-mono text-[10px]">{r.sku}</span>
                    <span className="truncate">{r.reason}</span>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}

        {/* Constraints satisfied */}
        {trace.constraints_satisfied.length > 0 && (
          <section>
            <h4 className="text-[12px] font-semibold text-white/40 mb-2">Constraints satisfied</h4>
            <ul className="space-y-1.5">
              {trace.constraints_satisfied.map((c, i) => (
                <li key={i} className="flex items-start gap-2 text-[13px] text-white/55">
                  <svg className="mt-[3px] shrink-0" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#4ADE80" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12.5 10 17l9-10"/></svg>
                  <span>{c}</span>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
    </div>
  );
}

function SourceBadge({ source }) {
  const map = {
    typed:   { label: "Typed",         tone: "neutral" },
    page:    { label: "From a page",   tone: "blue"    },
    ambient: { label: "Ambient signal", tone: "gold"   },
    link:    { label: "Magic Link",     tone: "blue"   },
  };
  const m = map[source] || map.typed;
  return <Chip tone={m.tone}>{m.label}</Chip>;
}

function bundleTitle(spec) {
  const g = spec.goal_type;
  const cat = spec.category;
  if (g === "recipe") return "Recipe bundle";
  if (g === "replacement") return "Replacement";
  if (cat === "travel") return "Travel kit";
  if (cat === "fitness") return "Starter kit";
  if (cat === "electronics") return "Compatible kit";
  if (cat === "grocery") return "Essentials kit";
  return "Bundle";
}

function ConfirmSpinner() {
  return (
    <svg className="animate-spin" width="16" height="16" viewBox="0 0 24 24" fill="none">
      <circle cx="12" cy="12" r="9" stroke="rgba(15,16,19,0.20)" strokeWidth="3"/>
      <path d="M21 12a9 9 0 0 0-9-9" stroke="#0F1013" strokeWidth="3" strokeLinecap="round"/>
    </svg>
  );
}

Object.assign(window, { DecisionView, WhyPanel, bundleTitle });
