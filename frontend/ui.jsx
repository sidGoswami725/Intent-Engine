/* Intent Engine — shared UI primitives (dark AI-native redesign) */
const { useState, useEffect, useRef, useCallback, useMemo } = React;

/* Category-tinted product placeholder — dark glass variants */
const CAT_TINT = {
  electronics:    { bg: "rgba(96,165,250,0.10)",  fg: "#60A5FA", glyph: "bolt"  },
  grocery:        { bg: "rgba(74,222,128,0.10)",  fg: "#4ADE80", glyph: "leaf"  },
  travel:         { bg: "rgba(167,139,250,0.10)", fg: "#A78BFA", glyph: "plane" },
  fitness:        { bg: "rgba(251,146,60,0.10)",  fg: "#FB923C", glyph: "spark" },
  outdoor_sports: { bg: "rgba(251,146,60,0.10)",  fg: "#FB923C", glyph: "spark" },
  home_office:    { bg: "rgba(45,212,191,0.10)",  fg: "#2DD4BF", glyph: "box"   },
  gaming:         { bg: "rgba(232,121,249,0.10)", fg: "#E879F9", glyph: "bolt"  },
  audio:          { bg: "rgba(232,121,249,0.10)", fg: "#E879F9", glyph: "spark" },
  default:        { bg: "rgba(148,163,184,0.10)", fg: "#94A3B8", glyph: "box"   },
};

function Glyph({ name, color, size = 22 }) {
  const sw = 1.6;
  const common = { width: size, height: size, viewBox: "0 0 24 24", fill: "none",
    stroke: color, strokeWidth: sw, strokeLinecap: "round", strokeLinejoin: "round" };
  switch (name) {
    case "bolt":  return <svg {...common}><path d="M13 2 4 14h6l-1 8 9-12h-6l1-8Z" /></svg>;
    case "leaf":  return <svg {...common}><path d="M11 20A7 7 0 0 1 4 13c0-6 7-9 14-9 0 7-3 14-9 14-1 0-3-1-3-3" /><path d="M6 19c2-4 5-6 8-7" /></svg>;
    case "plane": return <svg {...common}><path d="M10.2 14 3 12l2-2 4 .7L15 3l2 1-3 8 6 1 1 2-7 1-2 6-2-1 .2-7Z" /></svg>;
    case "spark": return <svg {...common}><path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M18 6l-2.5 2.5M8.5 15.5 6 18" /></svg>;
    default:      return <svg {...common}><rect x="4" y="4" width="16" height="16" rx="2" /><path d="M4 9h16" /></svg>;
  }
}

function ProductThumb({ category, subcategory, size = 64 }) {
  const t = CAT_TINT[subcategory] || CAT_TINT[category] || CAT_TINT.default;
  return (
    <div className="relative flex items-center justify-center rounded-xl shrink-0 overflow-hidden"
         style={{ width: size, height: size, background: t.bg, border: `1px solid ${t.fg}28` }}>
      <div className="absolute inset-0 pointer-events-none"
           style={{ background: `radial-gradient(circle at 65% 28%, ${t.fg}22 0%, transparent 65%)` }} />
      <Glyph name={t.glyph} color={t.fg} size={Math.round(size * 0.36)} />
      <span className="absolute bottom-[3px] right-[3px] font-mono uppercase tracking-wide"
            style={{ fontSize: 6.5, color: t.fg, opacity: 0.50 }}>
        {(subcategory || category || "item").slice(0, 8)}
      </span>
    </div>
  );
}

/* Star rating — warmer gold on dark */
function Stars({ value, size = 14 }) {
  const pct = Math.max(0, Math.min(100, (value / 5) * 100));
  const star = "M12 2.6l2.9 6 6.5.6-4.9 4.3 1.5 6.4L12 16.9 6 19.9l1.5-6.4L2.6 9.2l6.5-.6L12 2.6Z";
  return (
    <span className="relative inline-block align-middle" style={{ width: size * 5, height: size }} aria-label={value + " out of 5 stars"}>
      <span className="absolute inset-0 flex">
        {[0,1,2,3,4].map(i => <svg key={i} width={size} height={size} viewBox="0 0 24 24"><path d={star} fill="rgba(255,255,255,0.10)" /></svg>)}
      </span>
      <span className="absolute inset-0 flex overflow-hidden" style={{ width: pct + "%" }}>
        {[0,1,2,3,4].map(i => <svg key={i} width={size} height={size} viewBox="0 0 24 24" className="shrink-0"><path d={star} fill="#FBBF24" /></svg>)}
      </span>
    </span>
  );
}

/* Constraint pill chip — dark glass tones */
function Chip({ children, tone = "neutral", className = "", style }) {
  const tones = {
    neutral: "bg-white/[0.07] text-white/65 border-white/[0.09]",
    ink:     "bg-white/[0.10] text-white/90 border-white/[0.12]",
    gold:    "bg-amber-500/[0.14] text-amber-400 border-amber-500/[0.25]",
    green:   "bg-emerald-500/[0.12] text-emerald-400 border-emerald-500/[0.22]",
    blue:    "bg-blue-500/[0.12] text-blue-400 border-blue-500/[0.22]",
  };
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[12.5px] font-medium leading-none ${tones[tone]} ${className}`}
      style={style}
    >
      {children}
    </span>
  );
}

/* Stock + availability */
function StockBadge({ ok }) {
  const inStock = ok === true || ok === "in_stock" || ok === "limited";
  return inStock
    ? <span className="inline-flex items-center gap-1 text-[12px] font-semibold text-emerald-400"><Dot color="#22C55E" />{ok === "limited" ? "Limited" : "In stock"}</span>
    : <span className="inline-flex items-center gap-1 text-[12px] font-semibold text-amber-400"><Dot color="#F59E0B" />Out of stock</span>;
}
function Dot({ color }) {
  return <span className="inline-block w-1.5 h-1.5 rounded-full shrink-0" style={{ background: color }} />;
}

function EtaChip({ min }) {
  return (
    <Chip tone="blue" className="!py-1">
      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>
      {fmtEta(min)}
    </Chip>
  );
}

/* helpers */
function money(n, cur = "USD") {
  try { return new Intl.NumberFormat("en-US", { style: "currency", currency: cur }).format(n); }
  catch (e) { return "$" + Number(n).toFixed(2); }
}
function fmtEta(min) {
  if (min == null) return "—";
  if (min < 60) return min + " min";
  const h = Math.floor(min / 60), m = min % 60;
  return m ? `${h}h ${m}m` : `${h} hr`;
}
function fmtCount(n) { return new Intl.NumberFormat("en-US").format(n); }
function fmtDateTime(iso) {
  if (!iso) return "—";
  try {
    const d = new Date(iso);
    if (isNaN(d.getTime())) return iso;
    return d.toLocaleString("en-US", { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
  } catch (e) { return iso; }
}

Object.assign(window, { ProductThumb, Stars, Chip, StockBadge, EtaChip, Dot, Glyph, money, fmtEta, fmtCount, fmtDateTime, CAT_TINT });

/* =====================================================================
   PersonaSwitcher — compact pill group in the nav
   ===================================================================== */
function PersonaSwitcher({ activeUser, onSwitch, accent }) {
  const personas = (window.INTENT_DATA && window.INTENT_DATA.personas) || [];
  if (!personas.length) return null;

  const active = activeUser ? activeUser.user_id : null;

  return (
    <div
      className="flex items-center gap-0.5 p-0.5 rounded-full border border-white/[0.08]"
      style={{ background: "rgba(255,255,255,0.04)" }}
      role="group"
      aria-label="Active persona"
    >
      {personas.map((p) => {
        const isActive = (p.user_id === null && active === null) || (p.user_id && p.user_id === active);
        return (
          <button
            key={p.user_id ?? "guest"}
            onClick={() => onSwitch(p)}
            title={p.display_name + (p.subtitle ? " · " + p.subtitle : "")}
            aria-pressed={isActive}
            className={
              "relative rounded-full text-[11.5px] font-bold leading-none transition-all duration-150 " +
              (p.user_id === null
                ? "px-2.5 py-1.5 "
                : "w-6 h-6 flex items-center justify-center ") +
              (isActive
                ? "text-[#0F1013] shadow-[0_1px_6px_rgba(0,0,0,0.35)]"
                : "text-white/45 hover:text-white/75 bg-transparent")
            }
            style={isActive ? { background: accent } : {}}
          >
            {p.label}
          </button>
        );
      })}
    </div>
  );
}

Object.assign(window, { PersonaSwitcher });
