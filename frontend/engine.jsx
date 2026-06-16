/* Intent Engine — Engine moment (thinking state) — dark AI-native redesign */

function deriveChips(spec) {
  if (!spec) return [];
  const c = spec.constraints || {};
  const chips = [];
  if (spec.category) chips.push({ tone: "blue", label: spec.category });
  if (spec.goal_type) chips.push({ tone: "neutral", label: spec.goal_type.replace("_", " ") });
  if (c.compatibility_target) {
    const t = c.compatibility_target;
    if (t.connector && t.min_wattage) chips.push({ tone: "ink", label: `needs ${t.connector} ≥${t.min_wattage}W` });
    else if (t.plug) chips.push({ tone: "ink", label: `plug ${t.plug}` });
    else chips.push({ tone: "ink", label: Object.entries(t).map(([k, v]) => `${k}=${v}`).join(" · ") });
  }
  if (c.servings) chips.push({ tone: "neutral", label: `serves ${c.servings}` });
  (c.dietary || []).forEach(d => chips.push({ tone: "green", label: d }));
  if (c.budget_total != null) chips.push({ tone: "neutral", label: `budget ≤ ${money(c.budget_total, c.currency)}` });
  if (spec.urgency && spec.urgency !== "standard" && spec.urgency !== "low") chips.push({ tone: "gold", label: spec.urgency });
  if (spec.attributes && spec.attributes.destination) chips.push({ tone: "neutral", label: `→ ${spec.attributes.destination}` });
  if (spec.attributes && spec.attributes.attendees) chips.push({ tone: "neutral", label: `${spec.attributes.attendees} attendees` });
  return chips;
}

const PIPELINE = ["Intent", "Constraints", "Deciding", "Bundle"];

function EngineMoment({ spec, rawLabel, sourceLabel, accent, onDone, speed = 1 }) {
  const [step, setStep] = useState(0);
  const [chipsRevealed, setChipsRevealed] = useState(0);
  const chips = deriveChips(spec);
  const base = 360 * speed;

  useEffect(() => {
    const ts = [];
    PIPELINE.forEach((_, i) => { if (i > 0) ts.push(setTimeout(() => setStep(i), base * i)); });
    ts.push(setTimeout(() => onDone && onDone(), base * (PIPELINE.length - 0.2)));
    chips.forEach((_, i) => {
      ts.push(setTimeout(() => setChipsRevealed(i + 1), base * 0.6 + i * 80));
    });
    return () => ts.forEach(clearTimeout);
  }, []);

  return (
    <div className="w-full max-w-[680px] mx-auto px-6 text-center relative">
      {/* Ambient glow orbs */}
      <div className="pointer-events-none absolute inset-0 overflow-hidden -z-10">
        <div
          className="absolute top-[-60px] left-1/2 -translate-x-1/2 w-[380px] h-[380px] rounded-full opacity-[0.08]"
          style={{ background: `radial-gradient(circle, ${accent}, transparent 65%)`, animation: "glowPulse 3s ease-in-out infinite" }}
        />
      </div>

      {/* Source label */}
      <div
        className="inline-flex items-center gap-2 rounded-full px-3.5 py-1.5 text-[12px] font-semibold text-white/75"
        style={{ background: "rgba(255,255,255,0.07)", border: "1px solid rgba(255,255,255,0.10)" }}
      >
        <ThinkingSpinner accent={accent} /> {sourceLabel}
      </div>

      {/* Query text */}
      {rawLabel ? (
        <p className="mt-6 text-[22px] sm:text-[27px] font-bold tracking-[-0.015em] text-white leading-snug">
          "{rawLabel}"
        </p>
      ) : (
        <p className="mt-6 text-[22px] sm:text-[27px] font-bold tracking-[-0.015em] text-white/70 leading-snug">
          Reading the signal…
        </p>
      )}

      {/* Pipeline stepper */}
      <div className="mt-10 flex items-center justify-center gap-0">
        {PIPELINE.map((p, i) => (
          <React.Fragment key={p}>
            <div className="flex flex-col items-center gap-2" style={{ minWidth: 80 }}>
              <span
                className={"flex items-center justify-center w-8 h-8 rounded-full text-[12px] font-bold transition-all duration-400 " +
                  (i < step ? "text-[#0F1013]" : i === step ? "text-[#0F1013] scale-110" : "text-white/25")}
                style={
                  i < step
                    ? { background: "rgba(255,255,255,0.20)", color: "rgba(255,255,255,0.75)" }
                    : i === step
                    ? { background: accent, boxShadow: `0 0 16px ${accent}55` }
                    : { background: "rgba(255,255,255,0.05)", border: "1px solid rgba(255,255,255,0.08)" }
                }
              >
                {i < step
                  ? <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12.5 10 17l9-10"/></svg>
                  : i + 1
                }
              </span>
              <span className={"text-[11.5px] font-semibold transition-colors duration-300 " +
                (i <= step ? "text-white/75" : "text-white/25")}
              >
                {p}
              </span>
            </div>
            {i < PIPELINE.length - 1 && (
              <div className="h-[1.5px] w-8 sm:w-10 rounded-full overflow-hidden -mt-5" style={{ background: "rgba(255,255,255,0.07)" }}>
                <div
                  className="h-full rounded-full transition-all duration-500"
                  style={{ width: i < step ? "100%" : "0%", background: accent }}
                />
              </div>
            )}
          </React.Fragment>
        ))}
      </div>

      {/* IntentSpec chips crystallizing in */}
      {chips.length > 0 && (
        <div className="mt-10 min-h-[52px]">
          <div className="text-[10.5px] font-bold uppercase tracking-[0.12em] text-white/25 mb-3">
            Resolved IntentSpec
          </div>
          <div className="flex flex-wrap items-center justify-center gap-2">
            {chips.map((c, i) => (
              <span
                key={i}
                className="inline-block transition-all duration-300"
                style={{
                  opacity: i < chipsRevealed ? 1 : 0,
                  transform: i < chipsRevealed ? "scale(1)" : "scale(0.7)",
                  transitionTimingFunction: "cubic-bezier(.2,.9,.3,1.2)",
                }}
              >
                <Chip tone={c.tone}>{c.label}</Chip>
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function ThinkingSpinner({ accent }) {
  return (
    <svg className="animate-spin" width="13" height="13" viewBox="0 0 24 24" fill="none">
      <circle cx="12" cy="12" r="9" stroke="rgba(255,255,255,0.12)" strokeWidth="3"/>
      <path d="M21 12a9 9 0 0 0-9-9" stroke={accent || "white"} strokeWidth="3" strokeLinecap="round"/>
    </svg>
  );
}

function Spinner() {
  return (
    <svg className="animate-spin" width="13" height="13" viewBox="0 0 24 24" fill="none">
      <circle cx="12" cy="12" r="9" stroke="rgba(255,255,255,0.15)" strokeWidth="3"/>
      <path d="M21 12a9 9 0 0 0-9-9" stroke="white" strokeWidth="3" strokeLinecap="round"/>
    </svg>
  );
}
function Check() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
      <path d="M5 12.5 10 17l9-10"/>
    </svg>
  );
}

Object.assign(window, { EngineMoment, deriveChips });
