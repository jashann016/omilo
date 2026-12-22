"use client";

/**
 * Onboarding — 20 seconds, tap-only, every answer changes what Milo does.
 * City → diet → allergens + budget. Skip is always one tap away.
 */

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowLeft, ArrowRight, Check, MapPin, ShieldCheck, Wallet } from "lucide-react";
import { apiGet, apiPatch, getToken, type Profile } from "@/lib/api";

const CITIES = ["Mohali", "Chandigarh", "Ludhiana", "Amritsar", "Jalandhar", "Delhi"];
const DIETS = [
  { value: "jain", label: "Jain", hint: "No onion, garlic or root vegetables" },
  { value: "veg", label: "Veg", hint: "No meat, no egg" },
  { value: "eggetarian", label: "Eggetarian", hint: "Egg is fine, no meat" },
  { value: "nonveg", label: "Non-veg", hint: "Everything goes" },
];
const ALLERGENS = ["peanut", "milk", "egg", "soy", "wheat", "sesame", "mustard", "tree_nut", "fish", "shellfish"];
const BUDGETS = [300, 500, 800, 1500];

export default function Onboarding() {
  const router = useRouter();
  const [step, setStep] = useState(0);
  const [city, setCity] = useState("Mohali");
  const [diet, setDiet] = useState("veg");
  const [allergens, setAllergens] = useState<string[]>([]);
  const [budget, setBudget] = useState(500);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!getToken()) router.replace("/login");
    apiGet<{ user: Profile }>("/api/profile")
      .then(({ user: p }) => {
        if (p.city) setCity(p.city);
        if (p.diet) setDiet(p.diet);
        setAllergens(p.allergens ?? []);
        if (p.budget_inr) setBudget(Math.round(p.budget_inr));
      })
      .catch(() => {});
  }, [router]);

  async function finish(skip = false) {
    setSaving(true);
    try {
      if (!skip) {
        await apiPatch("/api/profile", { city, diet, allergens, budget });
      }
    } catch {
      /* onboarding must never trap the user */
    }
    localStorage.setItem("oxieats_onboarded", "1");
    router.push("/");
  }

  const toggleAllergen = (a: string) =>
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]));

  const chip = (active: boolean) =>
    `rounded-2xl px-5 py-3.5 text-left font-medium transition ${
      active
        ? "bg-primary text-white shadow-lg shadow-sky-500/25"
        : "border border-sky-100 bg-white text-ink shadow-sm hover:border-sky-300"
    }`;

  return (
    <main className="relative grid min-h-screen place-items-center overflow-hidden bg-cream px-5 py-10">
      <div className="pointer-events-none absolute -top-32 right-0 h-96 w-96 rounded-full bg-sky-200/50 blur-3xl" />
      <div className="pointer-events-none absolute -bottom-32 left-0 h-96 w-96 rounded-full bg-cyan-100/70 blur-3xl" />

      <div className="relative w-full max-w-xl">
        <div className="flex items-center justify-between">
          <div className="flex gap-2">
            {[0, 1, 2].map((i) => (
              <span key={i} className={`h-2 rounded-full transition-all ${
                i === step ? "w-10 bg-primary" : i < step ? "w-2 bg-sky-400" : "w-2 bg-sky-100"
              }`} />
            ))}
          </div>
          <button onClick={() => finish(true)} className="text-sm font-medium text-slate-500 hover:text-deep">
            Skip for now
          </button>
        </div>

        {step === 0 && (
          <section key="city" className="rise mt-10">
            <p className="flex items-center gap-2 font-medium text-primary"><MapPin size={18} /> Step 1 of 3</p>
            <h1 className="mt-3 font-display text-4xl font-semibold text-ink">Where&apos;s dinner tonight?</h1>
            <p className="mt-2 text-slate-500">Milo searches restaurants near you first.</p>
            <div className="mt-8 grid grid-cols-2 gap-3 sm:grid-cols-3">
              {CITIES.map((c) => (
                <button key={c} onClick={() => setCity(c)} className={`${chip(city === c)} text-center`}>
                  {c}
                </button>
              ))}
            </div>
          </section>
        )}

        {step === 1 && (
          <section key="diet" className="rise mt-10">
            <p className="flex items-center gap-2 font-medium text-primary"><ShieldCheck size={18} /> Step 2 of 3</p>
            <h1 className="mt-3 font-display text-4xl font-semibold text-ink">How do you eat?</h1>
            <p className="mt-2 text-slate-500">
              This becomes a hard rule in code — Milo can never add food that breaks it.
            </p>
            <div className="mt-8 grid gap-3 sm:grid-cols-2">
              {DIETS.map((d) => (
                <button key={d.value} onClick={() => setDiet(d.value)} className={chip(diet === d.value)}>
                  <span className="flex items-center justify-between font-semibold">
                    {d.label}
                    {diet === d.value && <Check size={18} />}
                  </span>
                  <span className={`mt-1 block text-sm ${diet === d.value ? "text-sky-100" : "text-slate-500"}`}>
                    {d.hint}
                  </span>
                </button>
              ))}
            </div>
          </section>
        )}

        {step === 2 && (
          <section key="allergens" className="rise mt-10">
            <p className="flex items-center gap-2 font-medium text-primary"><Wallet size={18} /> Step 3 of 3</p>
            <h1 className="mt-3 font-display text-4xl font-semibold text-ink">Anything to keep away?</h1>
            <p className="mt-2 text-slate-500">
              Allergens are blocked in code, not just mentioned to the AI. Tap all that apply.
            </p>
            <div className="mt-6 flex flex-wrap gap-2">
              {ALLERGENS.map((a) => (
                <button key={a} onClick={() => toggleAllergen(a)}
                  className={`rounded-full px-4 py-2 text-sm font-medium capitalize transition ${
                    allergens.includes(a)
                      ? "bg-red-500 text-white shadow-md shadow-red-500/25"
                      : "border border-sky-100 bg-white text-slate-600 hover:border-sky-300"
                  }`}>
                  {a.replace("_", " ")}
                </button>
              ))}
            </div>
            <h2 className="mt-9 font-display text-2xl font-semibold text-ink">Usual budget per order?</h2>
            <div className="mt-4 grid grid-cols-4 gap-3">
              {BUDGETS.map((b) => (
                <button key={b} onClick={() => setBudget(b)} className={`${chip(budget === b)} text-center`}>
                  ₹{b}
                </button>
              ))}
            </div>
            <p className="mt-3 text-sm text-slate-500">Milo flags anything over this and asks first.</p>
          </section>
        )}

        <div className="mt-12 flex items-center justify-between">
          <button
            onClick={() => setStep(Math.max(0, step - 1))}
            className={`flex items-center gap-1.5 font-medium text-slate-500 hover:text-deep ${step === 0 ? "invisible" : ""}`}
          >
            <ArrowLeft size={17} /> Back
          </button>
          {step < 2 ? (
            <button onClick={() => setStep(step + 1)}
              className="flex items-center gap-2 rounded-2xl bg-primary px-7 py-3.5 font-semibold text-white shadow-lg shadow-sky-500/25 transition hover:bg-primary-dark">
              Continue <ArrowRight size={18} />
            </button>
          ) : (
            <button onClick={() => finish()} disabled={saving}
              className="flex items-center gap-2 rounded-2xl bg-gradient-to-r from-primary to-blue-700 px-7 py-3.5 font-semibold text-white shadow-lg shadow-sky-500/25 transition hover:shadow-xl disabled:opacity-60">
              {saving ? "Setting up…" : "Meet Milo"} <ArrowRight size={18} />
            </button>
          )}
        </div>
      </div>
    </main>
  );
}
