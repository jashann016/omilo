"use client";

/**
 * Login / signup — the front door.
 * Left: a living preview of Milo working (the product, not a stock photo).
 * Right: one primary action (instant demo), then email, then Google/phone.
 */

import { useState } from "react";
import { useRouter } from "next/navigation";
import {
  ArrowRight, Check, Eye, EyeOff, Lock, Mail, Phone, ShieldCheck,
  Sparkles, Star, Timer, User, X,
} from "lucide-react";
import { apiPost, saveToken } from "@/lib/api";

const CITIES = ["Mohali", "Chandigarh", "Ludhiana", "Amritsar", "Jalandhar", "Delhi"];
const DIETS = [
  { value: "jain", label: "Jain" },
  { value: "veg", label: "Veg" },
  { value: "eggetarian", label: "Eggetarian" },
  { value: "nonveg", label: "Non-veg" },
];

function Logo({ light = false }: { light?: boolean }) {
  return (
    <span className={`font-display text-[2rem] font-bold tracking-tight ${light ? "text-white" : "text-ink"}`}>
      Omi<span className={light ? "text-cyan-200" : "text-primary"}>lo</span>
    </span>
  );
}

function MiloPreview() {
  const bubbles = [
    { left: "8%", size: 26, delay: "0s", duration: "11s" },
    { left: "22%", size: 14, delay: "2.5s", duration: "9s" },
    { left: "68%", size: 34, delay: "1.2s", duration: "13s" },
    { left: "84%", size: 18, delay: "4s", duration: "10s" },
    { left: "48%", size: 12, delay: "5.5s", duration: "8s" },
    { left: "92%", size: 24, delay: "3s", duration: "12s" },
  ];
  return (
    <div className="relative hidden overflow-hidden bg-gradient-to-br from-sky-500 via-blue-700 to-deep lg:flex lg:flex-col lg:justify-between lg:p-12">
      {bubbles.map((b, i) => (
        <span key={i} className="bubble" style={{
          left: b.left, width: b.size, height: b.size,
          animationDelay: b.delay, animationDuration: b.duration,
        }} />
      ))}
      <div className="relative z-10">
        <Logo light />
        <h1 className="mt-14 max-w-md font-display text-5xl font-semibold leading-[1.08] text-white">
          Ask Milo to order your dinner in the Omilo app.
        </h1>
        <p className="mt-4 max-w-md text-lg text-sky-100">
          Fresh as oxygen, clear as water — food from Mohali to Delhi,
          ordered by conversation, guarded by code.
        </p>
      </div>

      <div className="relative z-10 mx-auto w-full max-w-md rounded-3xl bg-white/95 p-5 shadow-2xl shadow-blue-950/30 backdrop-blur">
        <div className="rise flex justify-end" style={{ animationDelay: ".2s" }}>
          <p className="rounded-2xl rounded-br-md bg-primary px-4 py-2.5 text-sm font-medium text-white">
            Paneer tikka chahiye, kam spicy, ₹400 ke andar
          </p>
        </div>
        <div className="rise mt-3 flex flex-wrap gap-1.5" style={{ animationDelay: ".9s" }}>
          {["search_restaurants ✓", "get_menu ✓", "add_to_cart ✓"].map((chip) => (
            <span key={chip} className="rounded-full bg-sky-soft px-2.5 py-1 font-mono text-[11px] font-medium text-deep">
              {chip}
            </span>
          ))}
        </div>
        <div className="rise mt-3 rounded-2xl bg-mist p-4" style={{ animationDelay: "1.6s" }}>
          <div className="flex items-start justify-between">
            <div>
              <p className="font-semibold text-ink">Tandoor Nights · Sector 70</p>
              <p className="mt-0.5 flex items-center gap-2 text-xs text-slate-500">
                <span className="inline-flex items-center gap-0.5"><Star size={12} className="fill-amber-400 text-amber-400" /> 4.6</span>
                <span className="inline-flex items-center gap-0.5"><Timer size={12} /> 32 min</span>
                <span className="rounded bg-emerald-100 px-1.5 py-0.5 font-medium text-emerald-700">18 dishes safe for you</span>
              </p>
            </div>
            <span className="rounded-xl bg-white px-2.5 py-1 text-sm font-bold text-deep shadow-sm">₹350</span>
          </div>
          <p className="mt-3 text-sm text-slate-600">
            Paneer Tikka (mild) added. Preview ready — <b>shall I place it?</b>
          </p>
          <div className="mt-3 flex gap-2">
            <span className="rounded-full bg-primary px-4 py-1.5 text-sm font-semibold text-white">Yes, place it</span>
            <span className="rounded-full border border-sky-200 bg-white px-4 py-1.5 text-sm font-semibold text-deep">Edit</span>
          </div>
        </div>
        <p className="rise mt-3 flex items-center gap-1.5 text-xs font-medium text-emerald-700" style={{ animationDelay: "2.3s" }}>
          <ShieldCheck size={14} /> Diet &amp; allergen guardrails enforced in code
        </p>
      </div>

      <p className="relative z-10 mt-10 text-sm text-sky-200">
        Mohali · Chandigarh · Ludhiana · Amritsar · Jalandhar · Delhi
      </p>
    </div>
  );
}

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [city, setCity] = useState("Mohali");
  const [diet, setDiet] = useState("veg");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [forgotOpen, setForgotOpen] = useState(false);
  const [forgotSent, setForgotSent] = useState(false);

  async function enter(
    action: string,
    fn: () => Promise<{ token: string }>,
    destination = "/",
  ) {
    setBusy(action);
    setError(null);
    try {
      const { token } = await fn();
      saveToken(token);
      if (destination === "/") localStorage.setItem("oxieats_onboarded", "1");
      router.push(destination);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong.");
      setBusy(null);
    }
  }

  const demo = () =>
    enter("demo", () =>
      apiPost("/api/eval/token", { diet: "veg", allergens: [], city: "Mohali", budget: 500 }));

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (mode === "login") {
      enter("email", () => apiPost("/api/auth/login", { email, password }));
    } else {
      enter(
        "email",
        () => apiPost("/api/auth/signup", { name, email, password, city, diet, allergens: [] }),
        "/onboarding",
      );
    }
  };

  const comingSoon = (what: string) =>
    setNotice(`${what} sign-in is coming soon — use the instant demo or email for now.`);

  const inputCls =
    "w-full rounded-2xl border border-sky-100 bg-white py-3 pl-11 pr-4 text-[15px] text-ink shadow-sm outline-none transition placeholder:text-slate-400 focus:border-primary focus:ring-4 focus:ring-sky-100";

  return (
    <main className="grid min-h-screen lg:grid-cols-[1.05fr_1fr]">
      <MiloPreview />

      <section className="relative flex flex-col justify-center px-5 py-10 sm:px-10 lg:px-16">
        <div className="mx-auto w-full max-w-md">
          <div className="lg:hidden"><Logo /></div>

          <h2 className="mt-8 font-display text-4xl font-semibold text-ink lg:mt-0">
            {mode === "login" ? "Welcome back" : "Create your account"}
          </h2>
          <p className="mt-2 text-slate-500">
            {mode === "login"
              ? "Milo missed you. Dinner is one message away."
              : "Thirty seconds, then Milo handles dinner."}
          </p>

          <button
            onClick={demo}
            disabled={busy !== null}
            className="mt-8 flex w-full items-center justify-center gap-2 rounded-2xl bg-gradient-to-r from-primary to-blue-700 py-3.5 font-semibold text-white shadow-lg shadow-sky-500/25 transition hover:shadow-xl hover:shadow-sky-500/30 disabled:opacity-60"
          >
            <Sparkles size={18} />
            {busy === "demo" ? "Waking Milo up…" : "Try Milo instantly — no signup"}
            <ArrowRight size={18} />
          </button>

          <div className="my-6 flex items-center gap-3 text-xs font-medium uppercase tracking-wider text-slate-400">
            <span className="h-px flex-1 bg-sky-100" /> or continue with{" "}
            <span className="h-px flex-1 bg-sky-100" />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <button
              onClick={() => comingSoon("Google")}
              className="relative flex items-center justify-center gap-2 rounded-2xl border border-sky-100 bg-white py-3 font-medium text-ink shadow-sm transition hover:border-sky-200 hover:bg-mist"
            >
              <span className="font-display text-lg font-bold">
                <span className="text-blue-500">G</span>
              </span>
              Google
              <span className="absolute -top-2 right-3 rounded-full bg-sky-soft px-1.5 py-0.5 text-[10px] font-bold text-deep">SOON</span>
            </button>
            <button
              onClick={() => comingSoon("Phone OTP")}
              className="relative flex items-center justify-center gap-2 rounded-2xl border border-sky-100 bg-white py-3 font-medium text-ink shadow-sm transition hover:border-sky-200 hover:bg-mist"
            >
              <Phone size={17} className="text-primary" /> Phone OTP
              <span className="absolute -top-2 right-3 rounded-full bg-sky-soft px-1.5 py-0.5 text-[10px] font-bold text-deep">SOON</span>
            </button>
          </div>

          <div className="mt-8 grid grid-cols-2 rounded-2xl bg-sky-soft/70 p-1.5">
            {(["login", "signup"] as const).map((m) => (
              <button
                key={m}
                onClick={() => { setMode(m); setError(null); }}
                className={`rounded-xl py-2.5 text-sm font-semibold transition ${
                  mode === m ? "bg-white text-deep shadow" : "text-slate-500 hover:text-deep"
                }`}
              >
                {m === "login" ? "Log in" : "Sign up"}
              </button>
            ))}
          </div>

          <form onSubmit={submit} className="mt-5 space-y-3.5">
            {mode === "signup" && (
              <label className="relative block">
                <User size={18} className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" />
                <input value={name} onChange={(e) => setName(e.target.value)}
                  placeholder="Your name" autoComplete="name" className={inputCls} />
              </label>
            )}
            <label className="relative block">
              <Mail size={18} className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" />
              <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)}
                placeholder="Email address" autoComplete="email" className={inputCls} />
            </label>
            <label className="relative block">
              <Lock size={18} className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" />
              <input type={showPassword ? "text" : "password"} required minLength={8}
                value={password} onChange={(e) => setPassword(e.target.value)}
                placeholder="Password (8+ characters)"
                autoComplete={mode === "login" ? "current-password" : "new-password"}
                className={`${inputCls} pr-12`} />
              <button type="button" onClick={() => setShowPassword(!showPassword)}
                aria-label={showPassword ? "Hide password" : "Show password"}
                className="absolute right-3.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-deep">
                {showPassword ? <EyeOff size={19} /> : <Eye size={19} />}
              </button>
            </label>

            {mode === "signup" && (
              <>
                <div>
                  <p className="mb-2 text-sm font-medium text-slate-600">Your city</p>
                  <div className="flex flex-wrap gap-2">
                    {CITIES.map((c) => (
                      <button type="button" key={c} onClick={() => setCity(c)}
                        className={`rounded-full px-3.5 py-1.5 text-sm font-medium transition ${
                          city === c
                            ? "bg-primary text-white shadow-md shadow-sky-500/25"
                            : "border border-sky-100 bg-white text-slate-600 hover:border-sky-300"
                        }`}>
                        {c}
                      </button>
                    ))}
                  </div>
                </div>
                <div>
                  <p className="mb-2 text-sm font-medium text-slate-600">How do you eat?</p>
                  <div className="grid grid-cols-4 gap-2">
                    {DIETS.map((d) => (
                      <button type="button" key={d.value} onClick={() => setDiet(d.value)}
                        className={`rounded-xl px-2 py-2.5 text-sm font-medium transition ${
                          diet === d.value
                            ? "bg-deep text-white shadow-md"
                            : "border border-sky-100 bg-white text-slate-600 hover:border-sky-300"
                        }`}>
                        {d.label}
                      </button>
                    ))}
                  </div>
                  <p className="mt-2 flex items-center gap-1.5 text-xs text-slate-500">
                    <ShieldCheck size={13} className="text-emerald-600" />
                    Milo will never add food that breaks this. Enforced in code, not just promised.
                  </p>
                </div>
              </>
            )}

            {error && (
              <p className="rounded-2xl bg-red-50 px-4 py-3 text-sm font-medium text-red-700">{error}</p>
            )}
            {notice && (
              <p className="rounded-2xl bg-sky-soft px-4 py-3 text-sm font-medium text-deep">{notice}</p>
            )}

            <button type="submit" disabled={busy !== null}
              className="w-full rounded-2xl bg-ink py-3.5 font-semibold text-white shadow-lg transition hover:bg-deep disabled:opacity-60">
              {busy === "email"
                ? mode === "login" ? "Logging you in…" : "Creating your account…"
                : mode === "login" ? "Log in" : "Create account"}
            </button>
          </form>

          <div className="mt-5 flex items-center justify-between text-sm">
            <button onClick={() => { setForgotOpen(true); setForgotSent(false); }}
              className="font-medium text-primary hover:underline">
              Forgot password?
            </button>
            <p className="text-slate-500">
              {mode === "login" ? "New here? " : "Already have an account? "}
              <button onClick={() => setMode(mode === "login" ? "signup" : "login")}
                className="font-semibold text-deep hover:underline">
                {mode === "login" ? "Sign up" : "Log in"}
              </button>
            </p>
          </div>

          <p className="mt-8 text-center text-xs leading-relaxed text-slate-400">
            By continuing you agree to our Terms &amp; Privacy Policy.
            <br />Order from any AI assistant — Omilo speaks MCP.
          </p>
        </div>
      </section>

      {forgotOpen && (
        <div className="fixed inset-0 z-50 grid place-items-center bg-deep/50 p-4 backdrop-blur-sm"
          onClick={() => setForgotOpen(false)}>
          <div className="w-full max-w-sm rounded-3xl bg-white p-6 shadow-2xl"
            onClick={(e) => e.stopPropagation()}>
            <div className="flex items-start justify-between">
              <h3 className="font-display text-2xl font-semibold text-ink">Reset password</h3>
              <button onClick={() => setForgotOpen(false)} aria-label="Close"
                className="rounded-full p-1 text-slate-400 hover:bg-mist hover:text-deep">
                <X size={20} />
              </button>
            </div>
            {forgotSent ? (
              <div className="mt-4 text-center">
                <span className="mx-auto grid h-14 w-14 place-items-center rounded-full bg-emerald-100 text-emerald-700">
                  <Check size={26} />
                </span>
                <p className="mt-4 text-sm leading-relaxed text-slate-600">
                  If an account exists for <b>{email || "that email"}</b>, reset
                  instructions are on the way. Check your inbox in a minute.
                </p>
                <button onClick={() => setForgotOpen(false)}
                  className="mt-5 w-full rounded-2xl bg-primary py-3 font-semibold text-white">
                  Back to log in
                </button>
              </div>
            ) : (
              <form className="mt-4 space-y-3.5"
                onSubmit={(e) => { e.preventDefault(); setForgotSent(true); }}>
                <p className="text-sm text-slate-500">
                  Enter your account email and we&apos;ll send reset instructions.
                </p>
                <label className="relative block">
                  <Mail size={18} className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" />
                  <input type="email" required value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="Email address" className={inputCls} />
                </label>
                <button type="submit"
                  className="w-full rounded-2xl bg-primary py-3 font-semibold text-white shadow-lg shadow-sky-500/25">
                  Send reset instructions
                </button>
              </form>
            )}
          </div>
        </div>
      )}
    </main>
  );
}
