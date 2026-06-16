/* Intent Engine — Profile page (P5b) — dark redesign */

const { useState, useEffect } = React;

function ProfilePage({ activeUser, accent, emailUser, onSignOut, orderVersion }) {
  const [profile, setProfile] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const userId = activeUser ? activeUser.user_id : null;

  useEffect(() => {
    if (!userId) { setProfile(null); setError(""); return; }
    setLoading(true);
    setError("");
    window.INTENT_API.getProfile()
      .then(data => { setProfile(data.profile); setLoading(false); })
      .catch(e => { setError(e.message || "Could not load profile."); setLoading(false); });
  }, [userId, orderVersion]);

  if (loading) return (
    <div className="w-full max-w-[700px] mx-auto px-6 pt-8"><ProfileSkeleton /></div>
  );

  if (!userId) return (
    <div className="w-full max-w-[700px] mx-auto px-6 pt-8"><GuestProfileState accent={accent} /></div>
  );

  if (error) return (
    <div className="w-full max-w-[700px] mx-auto px-6 pt-8">
      <div className="rounded-2xl p-6 text-center" style={{ background: "rgba(255,255,255,0.04)", border: "1px solid rgba(255,255,255,0.08)" }}>
        <p className="text-[14px] text-red-400">{error}</p>
      </div>
    </div>
  );

  if (!profile) return null;

  const isNeutral = profile.is_neutral;

  return (
    <div className="w-full max-w-[700px] mx-auto px-6 pt-8 pb-16 space-y-4">
      {/* Header */}
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-[26px] font-bold tracking-[-0.02em] text-white">Your Profile</h1>
          <p className="mt-1 text-[13.5px] text-white/40">Derived from your purchase history — no manual setup needed.</p>
        </div>
        {emailUser && onSignOut && (
          <button
            onClick={onSignOut}
            className="shrink-0 mt-1 inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-[13px] font-semibold text-white/40 hover:text-red-400 transition-colors duration-150"
            style={{ background: "rgba(255,255,255,0.05)", border: "1px solid rgba(255,255,255,0.08)" }}
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/>
              <polyline points="16 17 21 12 16 7"/>
              <line x1="21" y1="12" x2="9" y2="12"/>
            </svg>
            Sign out
          </button>
        )}
      </div>

      {isNeutral ? (
        <ColdStartState accent={accent} />
      ) : (
        <>
          {Object.keys(profile.brand_affinity || {}).length > 0 && (
            <ProfileCard title="Brand affinities">
              <div className="flex flex-wrap gap-2">
                {Object.entries(profile.brand_affinity).sort(([,a],[,b]) => b-a).slice(0,10).map(([brand, weight]) => (
                  <BrandPill key={brand} brand={brand} weight={weight} accent={accent} />
                ))}
              </div>
            </ProfileCard>
          )}

          {Object.keys(profile.category_affinity || {}).length > 0 && (
            <ProfileCard title="Category breakdown">
              <div className="space-y-2.5">
                {Object.entries(profile.category_affinity).sort(([,a],[,b]) => b-a).slice(0,8).map(([cat, weight]) => (
                  <CategoryBar key={cat} category={cat} weight={weight} accent={accent} />
                ))}
              </div>
            </ProfileCard>
          )}

          {(profile.price_range || profile.avg_spend != null) && (
            <ProfileCard title="Spend profile">
              <div className="grid grid-cols-3 gap-3">
                {profile.avg_spend != null && <StatTile label="Avg item spend" value={money(profile.avg_spend)} />}
                {profile.price_range && (
                  <>
                    <StatTile label="Price min" value={money(profile.price_range.min)} />
                    <StatTile label="Price max" value={money(profile.price_range.max)} />
                  </>
                )}
              </div>
              {profile.price_range && (
                <div className="mt-4">
                  <div className="flex items-center justify-between text-[11.5px] text-white/30 mb-1.5">
                    <span>{money(profile.price_range.min)}</span>
                    <span className="font-semibold text-white/55">preferred {money(profile.price_range.preferred)}</span>
                    <span>{money(profile.price_range.max)}</span>
                  </div>
                  <PriceBar min={profile.price_range.min} max={profile.price_range.max} preferred={profile.price_range.preferred} accent={accent} />
                </div>
              )}
            </ProfileCard>
          )}

          {profile.rating_range && (
            <ProfileCard title="Quality preference">
              <div className="flex items-center gap-5">
                <div className="text-center">
                  <div className="text-[10.5px] font-semibold uppercase tracking-[0.07em] text-white/30 mb-1">Preferred</div>
                  <Stars value={profile.rating_range.preferred} size={16} />
                  <div className="text-[13px] font-bold text-white mt-0.5">{profile.rating_range.preferred.toFixed(1)}</div>
                </div>
                <div className="flex-1 h-px bg-white/[0.07]" />
                <div className="text-center">
                  <div className="text-[10.5px] font-semibold uppercase tracking-[0.07em] text-white/30 mb-1">Range</div>
                  <div className="text-[13px] font-semibold text-white/55">
                    {profile.rating_range.min.toFixed(1)} – {profile.rating_range.max.toFixed(1)}
                  </div>
                </div>
              </div>
            </ProfileCard>
          )}
        </>
      )}
    </div>
  );
}

function ProfileCard({ title, children }) {
  return (
    <div className="rounded-2xl p-5" style={{ background: "rgba(255,255,255,0.04)", border: "1px solid rgba(255,255,255,0.08)" }}>
      <h3 className="text-[10.5px] font-bold uppercase tracking-[0.09em] text-white/30 mb-4">{title}</h3>
      {children}
    </div>
  );
}

function BrandPill({ brand, weight, accent }) {
  const pct = Math.round(weight * 100);
  return (
    <Chip tone="ink" className="gap-2 !px-3 !py-1.5">
      <span className="font-semibold text-white/80">{brand}</span>
      <span className="text-white/35 font-normal">{pct}%</span>
    </Chip>
  );
}

function CategoryBar({ category, weight, accent }) {
  const pct = Math.round(weight * 100);
  return (
    <div className="flex items-center gap-3">
      <span className="w-24 text-[12.5px] font-semibold text-white/55 truncate capitalize">{category}</span>
      <div className="flex-1 h-1.5 rounded-full overflow-hidden" style={{ background: "rgba(255,255,255,0.07)" }}>
        <div className="h-full rounded-full transition-all duration-500" style={{ width: `${pct}%`, background: accent }} />
      </div>
      <span className="w-8 text-right text-[11.5px] font-semibold text-white/40">{pct}%</span>
    </div>
  );
}

function StatTile({ label, value }) {
  return (
    <div className="rounded-xl px-4 py-3 text-center" style={{ background: "rgba(255,255,255,0.04)", border: "1px solid rgba(255,255,255,0.07)" }}>
      <div className="text-[10.5px] font-semibold uppercase tracking-[0.07em] text-white/30">{label}</div>
      <div className="mt-1 text-[16px] font-bold text-white">{value}</div>
    </div>
  );
}

function PriceBar({ min, max, preferred, accent }) {
  const range = max - min || 1;
  const pct = Math.round(((preferred - min) / range) * 100);
  return (
    <div className="relative h-1.5 rounded-full" style={{ background: "rgba(255,255,255,0.07)" }}>
      <div className="absolute top-0 left-0 h-full rounded-full opacity-20" style={{ width: "100%", background: accent }} />
      <div className="absolute top-1/2 -translate-y-1/2 w-4 h-4 rounded-full border-2 shadow-md"
           style={{ left: `calc(${pct}% - 8px)`, background: accent, borderColor: "#0F1013", boxShadow: `0 0 8px ${accent}55` }} />
    </div>
  );
}

function GuestProfileState({ accent }) {
  return (
    <div className="rounded-2xl p-10 text-center" style={{ background: "rgba(255,255,255,0.04)", border: "1px solid rgba(255,255,255,0.08)" }}>
      <div className="mx-auto flex items-center justify-center w-12 h-12 rounded-full mb-4" style={{ background: "rgba(255,255,255,0.07)" }}>
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.35)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <circle cx="12" cy="8" r="4"/><path d="M4 20c0-4 3.6-7 8-7s8 3 8 7"/>
        </svg>
      </div>
      <h2 className="text-[17px] font-bold text-white">No profile yet</h2>
      <p className="mt-2 text-[13.5px] text-white/40 max-w-[320px] mx-auto">
        Sign in to see your personalized preference profile, built automatically from your purchase history.
      </p>
    </div>
  );
}

function ColdStartState({ accent }) {
  return (
    <div className="rounded-2xl p-8 text-center" style={{ background: "rgba(255,255,255,0.04)", border: "1px solid rgba(255,255,255,0.08)" }}>
      <h2 className="text-[15.5px] font-bold text-white">No purchase history yet</h2>
      <p className="mt-2 text-[13px] text-white/40">
        Your preference profile builds automatically as you make purchases. Try resolving a few intents to get started.
      </p>
    </div>
  );
}

function ProfileSkeleton() {
  return (
    <div className="space-y-4">
      {[1,2,3].map(i => (
        <div key={i} className="rounded-2xl h-32 shimmer" style={{ border: "1px solid rgba(255,255,255,0.06)" }} />
      ))}
    </div>
  );
}

Object.assign(window, { ProfilePage });
