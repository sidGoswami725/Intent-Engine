/* Intent Engine — Email/Password Auth (P8) — dark AI-native redesign */

const { useState, useEffect, useRef, useCallback } = React;

function useEmailAuth() {
  const [emailUser, setEmailUser] = useState(null);

  const signIn = useCallback((userData, token) => {
    window.INTENT_API.setEmailToken(token, userData.user_id);
    setEmailUser(userData);
  }, []);

  const signOut = useCallback(() => {
    window.INTENT_API.setEmailToken(null, null);
    setEmailUser(null);
  }, []);

  return { emailUser, signIn, signOut };
}

function LoginScreen({ onSignedIn, accent }) {
  const [mode, setMode] = useState("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      let data;
      if (mode === "signup") {
        data = await window.INTENT_API.postEmailAuth("signup", { email, password, display_name: displayName });
      } else {
        data = await window.INTENT_API.postEmailAuth("signin", { email, password });
      }
      window.INTENT_API.setEmailToken(data.token, data.user_id);
      if (onSignedIn) onSignedIn(data, data.token);
    } catch (err) {
      setError(err.message || "Authentication failed. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  const inputCls =
    "w-full rounded-xl border border-white/[0.10] bg-white/[0.05] px-4 py-2.5 text-[15px] text-white placeholder:text-white/30 outline-none transition-all duration-200 focus:border-[color:var(--accent)] focus:bg-white/[0.07] focus:shadow-[0_0_0_3px_rgba(255,153,0,0.14)]";

  return (
    <div
      className="min-h-screen flex items-center justify-center px-4"
      style={{ "--accent": accent || "#FF9900" }}
    >
      {/* Ambient glow */}
      <div className="pointer-events-none fixed inset-0 overflow-hidden">
        <div className="absolute top-[-20%] left-[-10%] w-[600px] h-[600px] rounded-full opacity-[0.06]"
             style={{ background: "radial-gradient(circle, #FF9900, transparent 65%)", animation: "glowPulse 6s ease-in-out infinite" }} />
        <div className="absolute bottom-[-20%] right-[-10%] w-[500px] h-[500px] rounded-full opacity-[0.04]"
             style={{ background: "radial-gradient(circle, #60A5FA, transparent 65%)", animation: "glowPulse 8s ease-in-out infinite 2s" }} />
      </div>

      <div className="relative w-full max-w-[400px]" style={{ animation: "riseIn .55s cubic-bezier(.2,.8,.25,1) both" }}>
        {/* Logo */}
        <div className="flex flex-col items-center gap-4 mb-8">
          <div className="flex items-center gap-3">
            <span
              className="flex items-center justify-center w-10 h-10 rounded-xl overflow-hidden shadow-[0_0_20px_rgba(255,153,0,0.30)]"
              style={{ background: `linear-gradient(135deg, ${accent || "#FF9900"}, #E47911)` }}
            >
              <img src="amazon-logo.webp" alt="Amazon" className="w-[26px] h-[26px] object-contain" style={{ filter: "brightness(0)" }} />
            </span>
            <div className="leading-none">
              <div className="text-[18px] font-bold tracking-[-0.02em] text-white">Intent Engine</div>
              <div className="text-[11px] text-white/35 font-medium tracking-[0.04em] mt-0.5">intent-to-commerce</div>
            </div>
          </div>
          <div className="flex items-center gap-2 rounded-full px-3 py-1.5" style={{ background: "rgba(255,255,255,0.05)", border: "1px solid rgba(255,255,255,0.08)" }}>
            <span className="text-[10px] font-medium text-white/35 tracking-[0.04em]">built for</span>
            <img src="amazon-logo.webp" alt="Amazon" className="h-[16px] w-auto" style={{ filter: "brightness(0) invert(1)", opacity: 0.50 }} />
            <span className="text-[10px] font-medium text-white/35 tracking-[0.04em]">HackOn</span>
          </div>
        </div>

        {/* Card */}
        <div
          className="rounded-2xl overflow-hidden"
          style={{
            background: "rgba(255,255,255,0.04)",
            border: "1px solid rgba(255,255,255,0.09)",
            backdropFilter: "blur(20px)",
            boxShadow: "0 24px 64px rgba(0,0,0,0.40), 0 1px 0 rgba(255,255,255,0.07) inset",
          }}
        >
          {/* Tabs */}
          <div className="flex border-b border-white/[0.07]">
            {["signin", "signup"].map(m => (
              <button
                key={m}
                onClick={() => { setMode(m); setError(""); }}
                className={
                  "flex-1 py-3.5 text-[13.5px] font-semibold transition-colors duration-150 " +
                  (mode === m ? "text-white border-b-2" : "text-white/40 hover:text-white/65")
                }
                style={mode === m ? { borderColor: accent || "#FF9900" } : {}}
              >
                {m === "signin" ? "Sign in" : "Sign up"}
              </button>
            ))}
          </div>

          {/* Form */}
          <form onSubmit={handleSubmit} className="p-6 flex flex-col gap-4">
            {mode === "signup" && (
              <div className="flex flex-col gap-1.5">
                <label className="text-[12px] font-semibold text-white/45 tracking-[0.02em]">Display name</label>
                <input type="text" value={displayName} onChange={e => setDisplayName(e.target.value)}
                  placeholder="Your name" autoComplete="name" required className={inputCls} />
              </div>
            )}
            <div className="flex flex-col gap-1.5">
              <label className="text-[12px] font-semibold text-white/45 tracking-[0.02em]">Email</label>
              <input type="email" value={email} onChange={e => setEmail(e.target.value)}
                placeholder="you@example.com" autoComplete="email" required className={inputCls} />
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-[12px] font-semibold text-white/45 tracking-[0.02em]">Password</label>
              <input type="password" value={password} onChange={e => setPassword(e.target.value)}
                placeholder="••••••••" autoComplete={mode === "signup" ? "new-password" : "current-password"}
                required minLength={6} className={inputCls} />
            </div>

            {error && (
              <div className="rounded-xl bg-red-500/[0.12] border border-red-500/[0.22] px-4 py-2.5 text-[13px] font-medium text-red-400">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-xl py-3 text-[15px] font-bold text-[#0F1013] transition-all duration-200 disabled:opacity-50 disabled:cursor-not-allowed enabled:hover:brightness-[1.06] active:translate-y-px btn-glow"
              style={{ background: `linear-gradient(135deg, ${accent || "#FF9900"}, #E47911)` }}
            >
              {loading ? "Please wait…" : mode === "signup" ? "Create Account" : "Sign In"}
            </button>
          </form>
        </div>

      </div>
    </div>
  );
}

function SignedInUserBadge({ emailUser, onSignOut, accent }) {
  if (!emailUser) return null;
  const initial = (emailUser.display_name || emailUser.email || "?")[0].toUpperCase();
  return (
    <div className="flex items-center gap-2">
      <span className="flex items-center justify-center w-7 h-7 rounded-full text-[12px] font-bold text-[#0F1013]"
            style={{ background: accent }}>
        {initial}
      </span>
      <span className="hidden sm:inline text-[12.5px] font-semibold text-white/70 max-w-[120px] truncate">
        {emailUser.display_name || emailUser.email}
      </span>
      <button onClick={onSignOut} className="text-[11.5px] font-semibold text-white/35 hover:text-white/65 transition-colors" title="Sign out">
        Sign out
      </button>
    </div>
  );
}

function GoogleSignInButton() { return null; }

Object.assign(window, { useEmailAuth, LoginScreen, SignedInUserBadge, GoogleSignInButton });
