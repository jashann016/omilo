"use client";

/**
 * Milo workspace — chat discovers, UI commits.
 * Left rail · centre streaming chat with tool trace · right live cart.
 */

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Bike, Check, ChevronDown, ChevronLeft, ChevronRight, Compass, Flame, House, IceCreamCone, Leaf, Link2, Menu,
  LogOut, MapPin, MessageCircle, Mic, Pizza, Receipt, Salad, Search, Send, Settings, ShieldCheck,
  ShoppingBag, Soup, Sparkles, Star, Timer, User, UtensilsCrossed, X,
} from "lucide-react";
import {
  API_URL, apiGet, apiPatch, apiPost, clearToken, getToken, type Cart, type Profile,
} from "@/lib/api";

interface ToolStep {
  name: string;
  done: boolean;
  isError?: boolean;
  detail?: string;
}

interface Message {
  role: "user" | "assistant";
  text: string;
  tools?: ToolStep[];
}

// Seed areas per city + rough city centres for "use current location".
const CITY_AREAS: Record<string, string[]> = {
  Mohali: ["Phase 7", "Phase 3B2", "Sector 70", "Kharar", "Aerocity"],
  Chandigarh: ["Sector 17", "Sector 35", "Sector 43", "Sector 8", "Sector 22"],
  Ludhiana: ["Model Town", "Sarabha Nagar", "Civil Lines", "Dugri", "BRS Nagar"],
  Amritsar: ["Ranjit Avenue", "Lawrence Road", "Hall Bazaar", "Green Avenue", "Putlighar"],
  Jalandhar: ["Model Town", "GT Road", "Urban Estate", "Defence Colony", "Nakodar Road"],
  Delhi: ["Connaught Place", "Hauz Khas", "Karol Bagh", "Lajpat Nagar", "Rajouri Garden"],
};
const CITY_COORDS: Record<string, [number, number]> = {
  Mohali: [30.7046, 76.7179], Chandigarh: [30.7333, 76.7794],
  Ludhiana: [30.901, 75.8573], Amritsar: [31.6345, 74.8723],
  Jalandhar: [31.326, 75.5762], Delhi: [28.6139, 77.209],
};

const SUGGESTIONS = [
  "Paneer tikka, kam spicy, under ₹400",
  "Jain dinner near Sector 17",
  "Something light and healthy tonight",
  "Track my order",
];

interface Restaurant {
  id: string; name: string; cuisines: string[]; rating: number;
  is_open: boolean; eta_minutes: number; compatible_dish_count: number;
  min_compatible_price_inr: number;
}
interface SafeDish {
  id: string; name: string; price_inr: number; restaurant: string;
  spice_level: number; diet_category: string;
}

const CUISINES = [
  { label: "Punjabi", icon: <UtensilsCrossed size={24} />, img: "/food/punjabi.jpg" },
  { label: "Biryani", icon: <Soup size={24} />, img: "/food/biryani.jpg" },
  { label: "Chinese", icon: <Flame size={24} />, img: "/food/chinese.jpg" },
  { label: "South Indian", icon: <Leaf size={24} />, img: "/food/south-indian.jpg" },
  { label: "Street Food", icon: <Salad size={24} />, img: "/food/punjabi.jpg" },
  { label: "Italian", icon: <Pizza size={24} />, img: "/food/chinese.jpg" },
];
const FOOD_PHOTOS = ["/food/biryani.jpg", "/food/chinese.jpg", "/food/punjabi.jpg", "/food/south-indian.jpg"];

function greeting() {
  const h = new Date().getHours();
  if (h < 12) return "Good morning";
  if (h < 17) return "Good afternoon";
  return "Good evening";
}

export default function Workspace() {
  const router = useRouter();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [cart, setCart] = useState<Cart | null>(null);
  const [order, setOrder] = useState<Record<string, unknown> | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [cartOpen, setCartOpen] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [restaurants, setRestaurants] = useState<Restaurant[]>([]);
  const [safeDishes, setSafeDishes] = useState<SafeDish[]>([]);
  const [filter, setFilter] = useState<string | null>(null);
  // Home (discovery) is the default landing. Milo is an option the user
  // selects — never pre-selected.
  const [view, setView] = useState<"home" | "milo">("home");
  // Floating Ask Milo: collapsed by default, opens only when tapped.
  const [miloOpen, setMiloOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [locationOpen, setLocationOpen] = useState(false);
  const [locCity, setLocCity] = useState("Mohali");
  const [locAddress, setLocAddress] = useState("");
  const [locLabel, setLocLabel] = useState<"Home" | "Work" | "Other">("Home");
  const [locMsg, setLocMsg] = useState("");
  const [locHouse, setLocHouse] = useState("");
  const [locLandmark, setLocLandmark] = useState("");
  const [locPin, setLocPin] = useState("");
  // Saved addresses list (this browser): pick one, or delete it.
  const [savedAddrs, setSavedAddrs] = useState<{ label: string; address: string; city: string }[]>(() => {
    try { return JSON.parse(localStorage.getItem("omilo_addresses") ?? "[]"); } catch { return []; }
  });
  // Milo popup nudges once while scrolling Home — never on landing,
  // and never again after the user closes it.
  const [miloNudged, setMiloNudged] = useState(false);
  // After the popup is closed, a small hint sits above the Ask Milo pill.
  const [miloHint, setMiloHint] = useState(false);
  const [railOpen, setRailOpen] = useState(false); // panel opens when Omilo box is clicked
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!getToken()) {
      router.replace("/login");
      return;
    }
    apiGet<{ user: Profile }>("/api/profile")
      .then(async (r) => {
        setProfile(r.user);
        const city = r.user.city ?? "Mohali";
        const data = await apiGet<{ restaurants: Restaurant[] }>(
          `/api/restaurants?city=${encodeURIComponent(city)}`,
        ).catch(() => ({ restaurants: [] as Restaurant[] }));
        setRestaurants(data.restaurants);
        const picks: SafeDish[] = [];
        for (const rest of data.restaurants.slice(0, 3)) {
          const menu = await apiGet<{ dishes: (SafeDish & { compatible: boolean })[] }>(
            `/api/restaurants/${rest.id}/menu`,
          ).catch(() => ({ dishes: [] }));
          for (const d of menu.dishes.filter((x) => x.compatible).slice(0, 2)) {
            picks.push({ ...d, restaurant: rest.name });
          }
        }
        setSafeDishes(picks.slice(0, 6));
      })
      .catch(() => {});
    apiGet<Cart>("/api/cart").then(setCart).catch(() => {});
    apiGet<{ messages: { role: string; content: string | null }[] }>("/api/chat/history")
      .then((h) =>
        setMessages(
          h.messages
            .filter((m) => (m.role === "user" || m.role === "assistant") && m.content)
            .map((m) => ({ role: m.role as Message["role"], text: m.content! })),
        ),
      )
      .catch(() => {});
  }, [router]);

  useEffect(() => {
    if (messages.length > 0) {
      scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
    }
  }, [messages, busy]);

  // Delivery location: saved to profile; restaurants reload for the city.
  function detectLocation() {
    if (!navigator.geolocation) { setLocMsg("Is browser mein location nahi milti."); return; }
    setLocMsg("Location dhundh raha hoon…");
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        let best = "Mohali"; let bestDist = Infinity;
        for (const [city, [lat, lng]] of Object.entries(CITY_COORDS)) {
          const d = (lat - pos.coords.latitude) ** 2 + (lng - pos.coords.longitude) ** 2;
          if (d < bestDist) { bestDist = d; best = city; }
        }
        setLocCity(best);
        setLocMsg(`Tum ${best} ke paas ho — area chuno ya address likho.`);
      },
      () => setLocMsg("Location permission nahi mili. City khud chuno."),
      { timeout: 8000 },
    );
  }

  async function saveLocation() {
    try {
      const r = await apiPatch<{ user: Profile }>("/api/profile", {
        city: locCity,
        address: [locLabel, locHouse.trim(), locAddress.trim(),
          locLandmark.trim() && `near ${locLandmark.trim()}`,
          locPin.trim()].filter(Boolean).join(" · ") || undefined,
      });
      setProfile(r.user);
      const data = await apiGet<{ restaurants: Restaurant[] }>(
        `/api/restaurants?city=${encodeURIComponent(locCity)}`,
      ).catch(() => ({ restaurants: [] as Restaurant[] }));
      setRestaurants(data.restaurants);
      const picks: SafeDish[] = [];
      for (const rest of data.restaurants.slice(0, 3)) {
        const menu = await apiGet<{ dishes: (SafeDish & { compatible: boolean })[] }>(
          `/api/restaurants/${rest.id}/menu`,
        ).catch(() => ({ dishes: [] }));
        for (const d of menu.dishes.filter((x) => x.compatible).slice(0, 2)) {
          picks.push({ ...d, restaurant: rest.name });
        }
      }
      setSafeDishes(picks.slice(0, 6));
      const full = [locLabel, locHouse.trim(), locAddress.trim(),
        locLandmark.trim() && `near ${locLandmark.trim()}`, locPin.trim()]
        .filter(Boolean).join(" · ");
      if (full) {
        const next = [{ label: locLabel, address: full, city: locCity },
          ...savedAddrs.filter((a) => a.address !== full)].slice(0, 5);
        setSavedAddrs(next);
        localStorage.setItem("omilo_addresses", JSON.stringify(next));
      }
      setNotice(`Delivering to ${locCity}.`);
    } catch {
      setNotice("Location save nahi hua, dobara try karo.");
    }
    setLocationOpen(false);
  }

  async function send(text: string) {
    const message = text.trim();
    if (!message || busy) return;
    setInput("");
    setBusy(true);
    setMessages((prev) => [
      ...prev,
      { role: "user", text: message },
      { role: "assistant", text: "", tools: [] },
    ]);

    const patchLast = (fn: (m: Message) => Message) =>
      setMessages((prev) => prev.map((m, i) => (i === prev.length - 1 ? fn(m) : m)));

    try {
      const response = await fetch(`${API_URL}/api/chat/stream`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${getToken()}`,
        },
        body: JSON.stringify({ message }),
      });
      if (!response.body) throw new Error("No stream");
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const chunks = buffer.split("\n\n");
        buffer = chunks.pop() ?? "";
        for (const chunk of chunks) {
          const line = chunk.split("\n").find((l) => l.startsWith("data:"));
          if (!line) continue;
          const event = JSON.parse(line.slice(5).trim());
          if (event.type === "token") {
            patchLast((m) => ({ ...m, text: m.text + event.text }));
          } else if (event.type === "tool_call") {
            patchLast((m) => ({
              ...m,
              tools: [...(m.tools ?? []), { name: event.name, done: false }],
            }));
          } else if (event.type === "tool_result") {
            patchLast((m) => ({
              ...m,
              tools: (m.tools ?? []).map((t) =>
                t.name === event.name && !t.done
                  ? { ...t, done: true, isError: event.is_error, detail: JSON.stringify(event.result, null, 2) }
                  : t,
              ),
            }));
          } else if (event.type === "cart") {
            setCart(event.cart);
          } else if (event.type === "order") {
            setOrder(event.order);
          } else if (event.type === "error") {
            patchLast((m) => ({
              ...m,
              text: m.text || event.message || "Milo is unavailable right now. You can still browse and order manually.",
            }));
          }
        }
      }
    } catch {
      patchLast((m) => ({
        ...m,
        text: m.text || "I couldn't reach the kitchen just now. Check your connection and try again.",
      }));
    } finally {
      setBusy(false);
      apiGet<Cart>("/api/cart").then(setCart).catch(() => {});
    }
  }

  async function addDish(dish: SafeDish) {
    try {
      const updated = await apiPost<Cart>("/api/cart/items", {
        dish_id: dish.id, quantity: 1, mode: "add",
      });
      setCart(updated);
      setNotice(`${dish.name} added — Milo checked it against your guardrails.`);
    } catch (e) {
      setNotice(e instanceof Error ? e.message : "Could not add that dish.");
    }
  }

  const shownRestaurants = restaurants.filter((r) => {
    if (filter === "rating") return r.rating >= 4.5;
    if (filter === "fast") return r.eta_minutes <= 30;
    if (filter === "budget") return r.min_compatible_price_inr <= 300;
    return true;
  });

  const stage = order ? 3 : cart && cart.items.length > 0 ? 1 : messages.length > 0 ? 0 : -1;
  const stages = ["Find", "Cart", "Preview", "Placed"];

  const railItem = (icon: React.ReactNode, label: string, active = false, onClick?: () => void) => (
    <button
      onClick={onClick ?? (() => !active && setNotice(`${label} lands in the next checkpoint.`))}
      className={`relative flex w-full flex-col items-center gap-1 rounded-2xl py-3 text-[11px] font-medium transition ${
        active ? "bg-white text-deep shadow-xl shadow-black/20" : "text-sky-100/80 hover:bg-white/10 hover:text-white"
      }`}
    >
      {icon}
      {label}
    </button>
  );

  const cartPanel = (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between">
        <h2 className="flex items-center gap-2 font-display text-xl font-semibold text-ink">
          <ShoppingBag size={19} className="text-primary" /> Your cart
        </h2>
        <button onClick={() => setCartOpen(false)} className="rounded-full p-1 text-slate-400 hover:bg-mist" aria-label="Close cart">
          <X size={19} />
        </button>
      </div>

      {order && (
        <div className="mt-4 rounded-2xl bg-gradient-to-br from-primary to-blue-700 p-4 text-white shadow-lg shadow-sky-500/25">
          <p className="flex items-center gap-2 font-semibold"><Bike size={18} /> Order {String(order.status ?? "PLACED").replaceAll("_", " ")}</p>
          <p className="mt-1 text-sm text-sky-100">
            {order.eta_minutes ? `Arriving in about ${String(order.eta_minutes)} min` : "Milo will keep you posted here."}
          </p>
        </div>
      )}

      {!cart || cart.items.length === 0 ? (
        <div className="mt-8 rounded-3xl border border-dashed border-sky-200 bg-mist/60 p-6 text-center">
          <span className="flex justify-center text-primary"><ShoppingBag size={34} /></span>
          <p className="mt-3 font-medium text-ink">Nothing here yet</p>
          <p className="mt-1 text-sm text-slate-500">
            Tell Milo what you&apos;re craving and watch this fill up live.
          </p>
        </div>
      ) : (
        <>
          <p className="mt-4 text-sm font-medium text-slate-500">{cart.restaurant?.name}</p>
          <ul className="mt-2 space-y-2.5">
            {cart.items.map((item) => (
              <li key={item.dish_id} className="flex items-center justify-between rounded-2xl bg-mist px-4 py-3">
                <div>
                  <p className="font-medium text-ink">{item.name}</p>
                  <p className="text-xs text-slate-500">₹{item.unit_price_inr} × {item.quantity}</p>
                </div>
                <span className="font-semibold text-deep">₹{item.line_total_inr}</span>
              </li>
            ))}
          </ul>
          {cart.warnings.map((w) => (
            <p key={w} className="mt-3 rounded-2xl bg-amber-50 px-4 py-2.5 text-sm font-medium text-amber-800">{w}</p>
          ))}
          <div className="mt-auto border-t border-sky-100 pt-4">
            <div className="flex justify-between text-slate-600">
              <span>Subtotal</span>
              <span className="font-semibold text-ink">₹{cart.subtotal_inr}</span>
            </div>
            <p className="mt-1 text-xs text-slate-400">Delivery &amp; GST shown at preview. Nothing is ordered until you say yes.</p>
            <button onClick={() => { setView("milo"); send("Preview my order"); }}
              className="mt-4 w-full rounded-2xl bg-gradient-to-r from-primary to-blue-700 py-3.5 font-semibold text-white shadow-lg shadow-sky-500/25 transition hover:shadow-xl">
              Ask Milo to preview
            </button>
          </div>
        </>
      )}

      {profile && (
        <p className="mt-5 flex items-start gap-1.5 text-xs leading-relaxed text-slate-500">
          <ShieldCheck size={14} className="mt-0.5 shrink-0 text-emerald-600" />
          Guardrails on: {profile.diet}
          {(profile.allergens ?? []).length > 0 && ` · no ${profile.allergens!.join(", ")}`}
          {profile.budget_inr && ` · budget ₹${Math.round(profile.budget_inr)}`}
        </p>
      )}
    </div>
  );

  return (
    <main className="relative flex h-screen bg-gradient-to-br from-mist via-cream to-sky-soft/60">
      {/* Left rail */}
      {railOpen ? (
      <nav className="hidden w-24 shrink-0 flex-col items-center gap-1.5 bg-gradient-to-b from-deep via-[#0a4a7d] to-primary-dark px-3 py-6 shadow-2xl shadow-sky-900/20 md:flex">
        <button onClick={() => setRailOpen(false)} aria-label="Close panel"
          className="mb-7 font-display text-xl font-bold tracking-tight text-white transition hover:text-sky-200">Omilo</button>
        {railItem(<House size={21} />, "Home", view === "home", () => setView("home"))}
        {railItem(<MessageCircle size={21} />, "Milo", view === "milo", () => setView("milo"))}
        {railItem(<Compass size={20} />, "Browse")}
        {railItem(<Receipt size={20} />, "Orders")}
        {railItem(<Link2 size={20} />, "Connect")}
        {railItem(<User size={20} />, "Profile")}
        <button
          onClick={() => setSettingsOpen(true)}
          className="mt-auto flex w-full flex-col items-center gap-1 rounded-2xl py-3 text-[11px] font-medium text-sky-100/80 transition hover:bg-white/10 hover:text-white"
        >
          <Settings size={20} /> Settings
        </button>
      </nav>
      ) : (
        /* Panel closed: only the blue Omilo box floats; content runs to the extreme left */
        <button onClick={() => setRailOpen(true)} aria-label="Open panel"
          className="group absolute left-4 top-4 z-40 hidden items-center rounded-2xl bg-gradient-to-br from-deep via-[#0a4a7d] to-primary px-5 py-2.5 shadow-xl shadow-sky-900/30 ring-1 ring-white/20 transition duration-200 hover:-translate-y-0.5 hover:shadow-2xl hover:shadow-sky-900/40 md:flex">
          <span className="font-display text-lg font-bold leading-none tracking-tight text-white">Omilo</span>
        </button>
      )}

      {/* Centre chat */}
      <section className="relative flex min-w-0 flex-1 flex-col">
        <header className={`flex items-center justify-between border-b border-sky-100/80 bg-white/80 py-4 pr-7 shadow-sm backdrop-blur transition-all ${railOpen ? "pl-7" : "pl-40"}`}>
          <div>
            <h1 className="flex items-center gap-2 font-display text-lg font-semibold text-ink">
              <button onClick={() => { setLocCity(profile?.city ?? "Mohali"); setLocAddress(profile?.address ?? ""); setLocationOpen(true); }}
                className="flex items-center gap-1.5 rounded-full py-1 pr-2 text-left transition hover:text-primary"
                aria-label="Change delivery location">
                <MapPin size={18} className="shrink-0 text-primary" />
                <span className="max-w-56 truncate">
                  {profile?.address ? `${profile.address}, ${profile.city ?? ""}` : `Home · ${profile?.city ?? "Mohali"}`}
                </span>
                <ChevronDown size={16} className="shrink-0 text-slate-400" />
              </button>
              {profile && (
                <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 font-sans text-[11px] font-bold capitalize text-emerald-800">
                  {profile.diet} mode
                </span>
              )}
            </h1>
            <div className="mt-1 flex items-center gap-1.5">
              {stages.map((s, i) => (
                <span key={s} className="flex items-center gap-1.5">
                  <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                    i <= stage ? "bg-primary text-white" : "bg-sky-soft text-slate-500"
                  }`}>{s}</span>
                  {i < stages.length - 1 && <span className="h-px w-3 bg-sky-200" />}
                </span>
              ))}
            </div>
          </div>
          <div className="hidden items-center gap-3 lg:flex">
            <button onClick={() => setView("milo")}
              className="flex w-72 items-center gap-2.5 rounded-full border border-sky-200 bg-mist/70 px-5 py-2.5 text-sm text-slate-500 transition hover:border-primary hover:bg-white">
              <Search size={16} className="text-primary" />
              Search dishes, restaurants…
            </button>
            <button onClick={() => setCartOpen(true)} aria-label="Open cart"
              className="relative flex items-center gap-2 rounded-full bg-gradient-to-br from-primary to-blue-700 px-5 py-2.5 font-semibold text-white shadow-md shadow-sky-500/25 transition hover:-translate-y-0.5">
              <ShoppingBag size={17} /> Cart
              {cart && cart.item_count > 0 && (
                <span className="absolute -right-1.5 -top-1.5 grid h-5 min-w-5 place-items-center rounded-full bg-red-500 px-1 text-[11px] font-bold">
                  {cart.item_count}
                </span>
              )}
            </button>
          </div>
          <button onClick={() => setCartOpen(true)}
            className="relative rounded-2xl bg-primary px-4 py-2.5 font-semibold text-white shadow-md shadow-sky-500/25 lg:hidden">
            <ShoppingBag size={18} />
            {cart && cart.item_count > 0 && (
              <span className="absolute -right-1.5 -top-1.5 grid h-5 w-5 place-items-center rounded-full bg-red-500 text-[11px] font-bold">
                {cart.item_count}
              </span>
            )}
          </button>
        </header>

        {notice && (
          <p className="mx-5 mt-3 rounded-2xl bg-sky-soft px-4 py-2.5 text-sm font-medium text-deep">{notice}</p>
        )}

        <div ref={scrollRef} className="flex-1 overflow-y-auto px-7 py-7"
          onScroll={(e) => {
            if (view === "home" && !miloNudged && e.currentTarget.scrollTop > 650) {
              setMiloNudged(true);
              setMiloOpen(true);
            }
          }}>
          <div className="mx-auto max-w-6xl px-2">
            {view === "home" && (
              <div className="rise">
                <div className="relative overflow-hidden rounded-[2rem] border border-white bg-gradient-to-br from-sky-soft via-white to-cream-deep/70 p-8 shadow-xl shadow-sky-900/[0.08]">
                <span aria-hidden className="pointer-events-none absolute -right-10 -top-14 h-48 w-48 rounded-full bg-sky-200/50 blur-2xl" />
                <span aria-hidden className="pointer-events-none absolute -bottom-16 right-32 h-36 w-36 rounded-full bg-cyan-200/40 blur-2xl" />
                <div className="relative">
                <div>
                  <div>
                    <h2 className="font-display text-4xl font-semibold leading-[1.12] text-ink sm:text-[2.6rem]">
                      {greeting()}{profile?.name ? `, ${profile.name.split(" ")[0]}` : ""}.
                      Dinner in {profile?.city ?? "Mohali"}, sorted safely.
                    </h2>
                    <p className="mt-1.5 text-slate-500">
                      Tap something tasty, or just tell Milo — Hinglish works.
                    </p>
                  </div>
                </div>

                <div className="mt-6 flex flex-wrap gap-2.5">
                  {SUGGESTIONS.map((s) => (
                    <button key={s} onClick={() => { setView("milo"); send(s); }}
                      className="rounded-full border border-sky-200 bg-white px-4 py-2.5 text-sm font-medium text-deep shadow-sm transition hover:border-primary hover:shadow-md">
                      {s}
                    </button>
                  ))}
                </div>
                <div className="mt-7 flex flex-wrap gap-x-8 gap-y-2 border-t border-sky-100 pt-5 text-sm">
                  <span><b className="font-display text-lg text-deep">120</b> <span className="text-slate-500">restaurants</span></span>
                  <span><b className="font-display text-lg text-deep">6</b> <span className="text-slate-500">cities</span></span>
                  <span><b className="font-display text-lg text-deep">3,000</b> <span className="text-slate-500">dishes checked</span></span>
                  <span className="font-semibold text-emerald-700">🛡 Guardrails enforced in code</span>
                </div>
                </div>
                </div>

                <h3 className="mt-12 flex items-center gap-3 font-display text-[1.7rem] font-semibold text-ink"><span className="h-7 w-1.5 rounded-full bg-gradient-to-b from-primary to-cyan-400" />What are you craving?</h3>
                <p className="mt-1 text-sm text-slate-500">One tap — Milo does the searching.</p>
                <div className="mt-4 grid grid-cols-3 gap-3 sm:grid-cols-6">
                  {CUISINES.map((c) => (
                    <button key={c.label}
                      onClick={() => { setView("milo"); send(`Show me ${c.label} places in ${profile?.city ?? "Mohali"}`); }}
                      style={{ backgroundImage: `linear-gradient(to top, rgba(12,20,32,.82), rgba(12,20,32,.05) 55%), url(${c.img})` }}
                      className="flex min-h-32 flex-col items-start justify-between rounded-[1.6rem] bg-cover bg-center p-3.5 text-left text-white shadow-lg shadow-black/15 transition duration-200 hover:-translate-y-1 hover:shadow-2xl">
                      <span className="grid h-11 w-11 place-items-center rounded-2xl bg-white/20 ring-1 ring-white/30 backdrop-blur">{c.icon}</span>
                      <span className="text-sm font-bold leading-tight">{c.label}</span>
                    </button>
                  ))}
                </div>

                {safeDishes.length > 0 && (
                  <>
                    <h3 className="mt-12 flex items-center gap-3 font-display text-[1.7rem] font-semibold text-ink"><span className="h-7 w-1.5 rounded-full bg-gradient-to-b from-emerald-500 to-teal-400" />Safe picks for you</h3>
                    <p className="mt-1 text-sm text-slate-500">
                      {profile?.diet}
                      {(profile?.allergens ?? []).length > 0 && ` · no ${profile!.allergens.join(", ")}`}
                      {profile?.budget_inr && ` · within ₹${Math.round(profile.budget_inr)}`}
                      {" "}— checked in code, not promised by AI.
                    </p>
                    <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
                      {safeDishes.map((d, di) => (
                        <div key={d.id} className="flex items-center gap-4 rounded-[1.6rem] border border-sky-100 bg-white p-5 shadow-md shadow-sky-900/[0.04] transition duration-200 hover:-translate-y-0.5 hover:shadow-xl">
                          <img src={FOOD_PHOTOS[di % FOOD_PHOTOS.length]} alt={d.name}
                            className="h-16 w-16 shrink-0 rounded-[1.15rem] object-cover shadow-md shadow-orange-500/25" />
                          <div className="min-w-0 flex-1">
                            <p className="flex items-center gap-2 truncate font-bold text-ink">
                              <span className="grid h-4 w-4 shrink-0 place-items-center rounded-[4px] border-2 border-emerald-600"><span className="h-1.5 w-1.5 rounded-full bg-emerald-600" /></span>
                              {d.name}
                            </p>
                            <p className="truncate text-xs text-slate-500">{d.restaurant}</p>
                            <p className="mt-0.5 text-sm font-bold text-amber-700">
                              ₹{d.price_inr}
                              {d.spice_level > 0 && (
                                <span className="ml-2 font-medium text-red-500">
                                  {"🌶".repeat(Math.min(d.spice_level, 3))}
                                </span>
                              )}
                            </p>
                          </div>
                          <button onClick={() => addDish(d)}
                            className="shrink-0 rounded-xl bg-sky-soft px-4 py-2.5 text-sm font-extrabold text-primary-dark transition hover:bg-primary hover:text-white">
                            ADD +
                          </button>
                        </div>
                      ))}
                    </div>
                  </>
                )}

                {restaurants.length > 0 && (
                  <>
                    <h3 className="mt-12 flex items-center gap-3 font-display text-[1.7rem] font-semibold text-ink"><span className="h-7 w-1.5 rounded-full bg-gradient-to-b from-amber-500 to-orange-600" />Popular near you</h3>
                    <p className="mt-1 text-sm text-slate-500">
                      Rated by {profile?.city ?? "Mohali"}, filtered for your guardrails.
                    </p>
                    <div className="mt-4 flex flex-wrap gap-2">
                      {[
                        { key: null, label: "All" },
                        { key: "rating", label: "Rating 4.5+" },
                        { key: "fast", label: "Under 30 min" },
                        { key: "budget", label: "Dishes under ₹300" },
                      ].map((f) => (
                        <button key={f.label} onClick={() => setFilter(f.key)}
                          className={`rounded-full px-4 py-2 text-sm font-semibold transition ${
                            filter === f.key
                              ? "bg-gradient-to-r from-deep to-primary text-white shadow-lg shadow-sky-500/25"
                              : "border border-sky-200 bg-white text-slate-600 hover:border-primary"
                          }`}>
                          {f.label}
                        </button>
                      ))}
                    </div>
                    <div className="mt-4 grid gap-4 pb-4 sm:grid-cols-2 xl:grid-cols-3">
                      {shownRestaurants.slice(0, 6).map((r, i) => (
                        <button key={r.id}
                          onClick={() => { setView("milo"); send(`Show me the menu of ${r.name}`); }}
                          className="overflow-hidden rounded-[1.6rem] border border-sky-100 bg-white text-left shadow-md shadow-sky-900/[0.04] transition duration-200 hover:-translate-y-1 hover:shadow-2xl">
                          <span className="relative flex h-40 items-end bg-cover bg-center p-5"
                            style={{ backgroundImage: `linear-gradient(to top, rgba(12,20,32,.55), transparent 55%), url(${FOOD_PHOTOS[i % FOOD_PHOTOS.length]})` }}>
                            <span className="font-display text-2xl font-bold text-white drop-shadow">
                              {r.cuisines[0]}
                            </span>
                            <span className="absolute right-3 top-3 rounded-full bg-emerald-100 px-2.5 py-1 text-[11px] font-extrabold text-emerald-800">
                              ✓ {r.compatible_dish_count} dishes safe for you
                            </span>
                            <span className="absolute bottom-3 right-3 rounded-full bg-white/95 px-2.5 py-1 text-[11px] font-extrabold text-ink shadow">
                              {r.eta_minutes} min
                            </span>
                            {!r.is_open && (
                              <span className="absolute left-3 top-3 rounded-full bg-ink/70 px-2.5 py-1 text-[11px] font-bold text-white">
                                Closed now
                              </span>
                            )}
                          </span>
                          <span className="block p-4">
                            <span className="block truncate font-extrabold text-ink">{r.name}</span>
                            <span className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px] text-slate-500">
                              <span className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-2 py-0.5 font-extrabold text-white">
                                {r.rating} <Star size={11} className="fill-white" />
                              </span>
                              <span className="inline-flex items-center gap-1"><Timer size={13} /> {r.eta_minutes} min</span>
                              <span>· {r.cuisines.join(", ")}</span>
                              <span className="font-semibold text-amber-700">· from ₹{r.min_compatible_price_inr}</span>
                            </span>
                          </span>
                        </button>
                      ))}
                    </div>
                  </>
                )}
                <p className="pb-6 pt-10 text-center text-sm text-slate-400">
                  Omilo · Fresh as oxygen, clear as water · Mohali — Chandigarh — Ludhiana — Amritsar — Jalandhar — Delhi
                </p>
              </div>
            )}

            {view === "milo" && messages.length === 0 && (
              <div className="rise pt-16 text-center">
                <span className="inline-grid h-20 w-20 place-items-center rounded-[1.6rem] bg-gradient-to-br from-primary to-blue-700 text-white shadow-xl shadow-sky-500/30"><MessageCircle size={38} /></span>
                <h2 className="mt-5 font-display text-4xl font-semibold text-ink">Hi, I&apos;m Milo.</h2>
                <p className="mx-auto mt-3 max-w-md text-slate-500">
                  Tell me what you feel like eating — Hinglish works.
                  I check your diet &amp; allergens in code and never order without your yes.
                </p>
                <div className="mt-8 flex flex-wrap justify-center gap-2.5">
                  {SUGGESTIONS.map((s) => (
                    <button key={s} onClick={() => send(s)}
                      className="rounded-full border border-sky-200 bg-white px-4 py-2.5 text-sm font-medium text-deep shadow-sm transition hover:border-primary hover:shadow-md">
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {view === "milo" && (<div className="space-y-5">
              {messages.map((m, i) =>
                m.role === "user" ? (
                  <div key={i} className="flex justify-end">
                    <p className="max-w-[85%] rounded-3xl rounded-br-md bg-primary px-5 py-3 font-medium text-white shadow-md shadow-sky-500/20">
                      {m.text}
                    </p>
                  </div>
                ) : (
                  <div key={i} className="flex gap-3">
                    <span className="mt-1 grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-primary to-blue-700 text-white"><MessageCircle size={17} /></span>
                    <div className="min-w-0 max-w-[88%]">
                      {m.tools && m.tools.length > 0 && (
                        <div className="mb-2 flex flex-wrap gap-1.5">
                          {m.tools.map((t, j) => (
                            <details key={j} className="group">
                              <summary className={`flex cursor-pointer list-none items-center gap-1 rounded-full px-2.5 py-1 font-mono text-[11px] font-medium ${
                                t.isError ? "bg-red-100 text-red-700" : "bg-sky-soft text-deep"
                              }`}>
                                {t.done ? (t.isError ? "✕" : <Check size={11} />) : (
                                  <span className="typing-dot inline-block h-1.5 w-1.5 rounded-full bg-primary" />
                                )}
                                {t.name}
                                <ChevronDown size={11} className="transition group-open:rotate-180" />
                              </summary>
                              {t.detail && (
                                <pre className="mt-1.5 max-h-56 overflow-auto rounded-2xl bg-ink p-3 font-mono text-[11px] leading-relaxed text-sky-100">
                                  {t.detail}
                                </pre>
                              )}
                            </details>
                          ))}
                        </div>
                      )}
                      {m.text ? (
                        <p className="whitespace-pre-wrap rounded-3xl rounded-tl-md bg-white px-5 py-3.5 leading-relaxed text-ink shadow-sm ring-1 ring-sky-100">
                          {m.text}
                        </p>
                      ) : (
                        <p className="flex gap-1 rounded-3xl rounded-tl-md bg-white px-5 py-4 shadow-sm ring-1 ring-sky-100">
                          {[0, 1, 2].map((d) => (
                            <span key={d} className="typing-dot h-2 w-2 rounded-full bg-primary" style={{ animationDelay: `${d * 0.18}s` }} />
                          ))}
                        </p>
                      )}
                    </div>
                  </div>
                ),
              )}
            </div>)}
          </div>
        </div>

        {view === "milo" ? (
        <form
          onSubmit={(e) => { e.preventDefault(); send(input); }}
          className="border-t border-sky-100 bg-white/80 px-5 py-4 backdrop-blur"
        >
          <div className="mx-auto flex max-w-3xl items-center gap-2 rounded-[1.75rem] border border-sky-200 bg-white p-2.5 shadow-2xl shadow-sky-900/10 focus-within:border-primary focus-within:ring-4 focus-within:ring-sky-100">
            <button type="button" aria-label="Voice (coming soon)"
              onClick={() => setNotice("Voice ordering is coming soon — type for now, Hinglish is fine.")}
              className="grid h-11 w-11 shrink-0 place-items-center rounded-2xl text-slate-400 transition hover:bg-mist hover:text-primary">
              <Mic size={20} />
            </button>
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask Milo… “do butter naan aur dal makhani”"
              className="min-w-0 flex-1 bg-transparent text-[15px] text-ink outline-none placeholder:text-slate-400"
            />
            <button type="submit" disabled={busy || !input.trim()} aria-label="Send"
              className="grid h-11 w-11 shrink-0 place-items-center rounded-2xl bg-gradient-to-br from-primary to-blue-700 text-white shadow-md shadow-sky-500/25 transition disabled:opacity-40">
              <Send size={19} />
            </button>
          </div>
          <p className="mx-auto mt-2.5 max-w-2xl text-center text-xs text-slate-400">
            Milo orders over MCP — the same 8 tools any AI assistant can use.
          </p>
        </form>
        ) : null}

        {/* Floating Ask Milo — collapsed by default, opens on tap */}
        {view === "home" && !miloOpen && miloHint && (
          <div className="rise absolute bottom-24 right-4 z-40 w-[19rem]">
            {/* Real cloud shape (SVG) with thought-dots trailing to the pill */}
            <div className="relative">
              <svg viewBox="0 0 320 170" className="w-full drop-shadow-2xl" aria-hidden>
                <path
                  fill="#ffffff" stroke="#E0F2FE" strokeWidth="2"
                  d="M78 138
                     a34 30 0 0 1 -6 -66
                     a40 38 0 0 1 34 -34
                     a46 42 0 0 1 78 -18
                     a42 40 0 0 1 62 22
                     a36 34 0 0 1 20 58
                     a34 30 0 0 1 -30 38
                     Z" />
              </svg>
              <p className="absolute inset-0 flex items-center justify-center px-14 pt-4 text-center text-[15px] font-semibold leading-snug text-deep">
                You can use Milo for finding your dish.
              </p>
            </div>
            <span aria-hidden className="absolute -bottom-3 right-16 h-4 w-4 rounded-full bg-white shadow-lg ring-1 ring-sky-100" />
            <span aria-hidden className="absolute -bottom-7 right-12 h-2.5 w-2.5 rounded-full bg-white shadow ring-1 ring-sky-100" />
          </div>
        )}
        {view === "home" && !miloOpen && (
          <button onClick={() => { setMiloOpen(true); setMiloHint(false); }}
            className={`absolute bottom-7 z-40 flex items-center gap-2.5 rounded-full transition-all duration-300 ${cartOpen ? "right-[26.5rem]" : "right-7"} bg-gradient-to-br from-primary to-blue-700 py-3.5 pl-5 pr-6 font-bold text-white shadow-2xl shadow-sky-600/40 transition duration-200 hover:-translate-y-0.5 hover:shadow-sky-600/50`}>
            <MessageCircle size={20} /> Ask Milo
          </button>
        )}
        {view === "home" && miloOpen && (
          <div className="rise absolute bottom-7 right-7 z-40 w-[24rem] max-w-[calc(100%-3.5rem)] rounded-[1.75rem] border border-sky-100 bg-white p-6 shadow-2xl shadow-sky-900/25">
            <div className="flex items-start justify-between">
              <div>
                <p className="font-display text-2xl font-semibold text-ink">Ask Milo</p>
                <p className="mt-1 text-sm text-slate-500">
                  Bolo kya khana hai — Hinglish chalega.
                </p>
              </div>
              <button onClick={() => { setMiloOpen(false); setMiloHint(true); setTimeout(() => setMiloHint(false), 7000); }} aria-label="Close"
                className="rounded-full p-1.5 text-slate-400 transition hover:bg-mist hover:text-ink">
                <X size={18} />
              </button>
            </div>
            <form className="mt-5 flex items-center gap-2 rounded-2xl border-2 border-sky-200 bg-white p-1.5 focus-within:border-primary"
              onSubmit={(e) => { e.preventDefault(); if (!input.trim()) return; setMiloOpen(false); setView("milo"); send(input); }}>
              <input value={input} onChange={(e) => setInput(e.target.value)}
                placeholder="“Paneer tikka, kam spicy, ₹400 ke andar”"
                className="min-w-0 flex-1 bg-transparent px-3 text-[15px] text-ink outline-none placeholder:text-slate-400" />
              <button type="submit" disabled={!input.trim()} aria-label="Send"
                className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-primary to-blue-700 text-white shadow-md shadow-sky-500/25 transition disabled:opacity-40">
                <Send size={17} />
              </button>
            </form>
            <p className="mt-4 flex items-center gap-1.5 text-[13px] font-medium text-emerald-700">
              <ShieldCheck size={15} /> Guardrails on. Milo never orders without your yes.
            </p>
          </div>
        )}
      </section>

      {/* Cart popup — opens from the top-right Cart button */}
      {cartOpen && (
        <div className="fixed inset-0 z-40 bg-deep/30 backdrop-blur-[2px]" onClick={() => setCartOpen(false)}>
          <div className="rise absolute right-6 top-20 max-h-[80vh] w-[24rem] max-w-[calc(100vw-3rem)] overflow-y-auto rounded-[1.75rem] bg-cream p-6 shadow-2xl ring-1 ring-sky-100"
            onClick={(e) => e.stopPropagation()}>
            {cartPanel}
          </div>
        </div>
      )}
      {/* Delivery location popup */}
      {locationOpen && (
        <div className="fixed inset-0 z-50 grid place-items-center bg-deep/50 p-5 backdrop-blur-sm"
          onClick={() => setLocationOpen(false)}>
          <div className="rise w-full max-w-md rounded-[1.75rem] bg-white p-7 shadow-2xl"
            onClick={(e) => e.stopPropagation()}>
            <div className="flex items-start justify-between">
              <div>
                <h2 className="font-display text-2xl font-semibold text-ink">Delivery location</h2>
                <p className="mt-1 text-sm text-slate-500">Milo isi jagah ke restaurants dikhayega.</p>
              </div>
              <button onClick={() => setLocationOpen(false)} aria-label="Close location"
                className="rounded-full p-1.5 text-slate-400 transition hover:bg-mist hover:text-ink">
                <X size={19} />
              </button>
            </div>
            <button onClick={detectLocation}
              className="mt-5 flex w-full items-center gap-3 rounded-2xl border border-sky-200 bg-mist/60 px-4 py-3 text-left transition hover:border-primary hover:bg-white">
              <span className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-sky-soft text-primary">
                <MapPin size={17} />
              </span>
              <span>
                <span className="block text-sm font-bold text-ink">Use my current location</span>
                <span className="block text-xs text-slate-500">Sabse paas wala shehar khud chun lega</span>
              </span>
            </button>
            {locMsg && <p className="mt-2.5 text-sm font-medium text-primary-dark">{locMsg}</p>}
            {profile?.address && (
              <button onClick={() => setLocationOpen(false)}
                className="mt-3 flex w-full items-center gap-3 rounded-2xl border border-sky-100 px-4 py-3 text-left transition hover:border-primary">
                <House size={17} className="shrink-0 text-primary" />
                <span className="min-w-0">
                  <span className="block text-sm font-bold text-ink">Saved address</span>
                  <span className="block truncate text-xs text-slate-500">{profile.address}, {profile.city}</span>
                </span>
                <Check size={16} className="ml-auto shrink-0 text-emerald-600" />
              </button>
            )}
            {savedAddrs.length > 0 && (
              <>
                <p className="mt-5 text-xs font-extrabold uppercase tracking-wider text-slate-400">Saved addresses</p>
                <div className="mt-2.5 space-y-2">
                  {savedAddrs.map((a) => (
                    <div key={a.address} className="flex items-center gap-3 rounded-2xl border border-sky-100 px-4 py-3">
                      <button className="min-w-0 flex-1 text-left"
                        onClick={() => { setLocCity(a.city); setLocAddress(a.address); }}>
                        <span className="block text-sm font-bold text-ink">{a.label} · {a.city}</span>
                        <span className="block truncate text-xs text-slate-500">{a.address}</span>
                      </button>
                      <button aria-label="Delete saved address"
                        onClick={() => {
                          const next = savedAddrs.filter((x) => x.address !== a.address);
                          setSavedAddrs(next);
                          localStorage.setItem("omilo_addresses", JSON.stringify(next));
                        }}
                        className="shrink-0 rounded-full p-1.5 text-slate-400 transition hover:bg-red-50 hover:text-red-500">
                        <X size={15} />
                      </button>
                    </div>
                  ))}
                </div>
              </>
            )}
            <p className="mt-5 text-xs font-extrabold uppercase tracking-wider text-slate-400">City</p>
            <div className="mt-2.5 flex flex-wrap gap-2">
              {Object.keys(CITY_AREAS).map((c) => (
                <button key={c} onClick={() => setLocCity(c)}
                  className={`rounded-full px-4 py-2 text-sm font-semibold transition ${
                    locCity === c
                      ? "bg-gradient-to-br from-primary to-blue-700 text-white shadow-md shadow-sky-500/25"
                      : "border border-sky-200 bg-mist/60 text-deep hover:border-primary"
                  }`}>
                  {c}
                </button>
              ))}
            </div>
            <p className="mt-5 text-xs font-extrabold uppercase tracking-wider text-slate-400">Area in {locCity}</p>
            <div className="mt-2.5 flex flex-wrap gap-2">
              {CITY_AREAS[locCity].map((a) => (
                <button key={a} onClick={() => setLocAddress(a)}
                  className={`rounded-full px-3.5 py-1.5 text-[13px] font-medium transition ${
                    locAddress === a
                      ? "bg-sky-soft text-primary-dark ring-1 ring-primary"
                      : "border border-sky-100 text-slate-600 hover:border-primary"
                  }`}>
                  {a}
                </button>
              ))}
            </div>
            <p className="mt-5 text-xs font-extrabold uppercase tracking-wider text-slate-400">Save as</p>
            <div className="mt-2.5 flex gap-2">
              {(["Home", "Work", "Other"] as const).map((l) => (
                <button key={l} onClick={() => setLocLabel(l)}
                  className={`flex items-center gap-1.5 rounded-full px-4 py-2 text-sm font-semibold transition ${
                    locLabel === l
                      ? "bg-deep text-white"
                      : "border border-sky-200 text-deep hover:border-primary"
                  }`}>
                  {l === "Home" ? <House size={14} /> : l === "Work" ? <Receipt size={14} /> : <MapPin size={14} />}
                  {l}
                </button>
              ))}
            </div>
            <p className="mt-5 text-xs font-extrabold uppercase tracking-wider text-slate-400">Address</p>
            <div className="mt-2.5 flex items-center gap-2.5 rounded-2xl border-2 border-sky-200 bg-white px-4 py-3 focus-within:border-primary">
              <MapPin size={18} className="shrink-0 text-primary" />
              <input value={locAddress} onChange={(e) => setLocAddress(e.target.value)}
                placeholder="Enter your delivery location"
                className="min-w-0 flex-1 bg-transparent text-[15px] text-ink outline-none placeholder:text-slate-400" />
            </div>
            <p className="mt-4 text-xs font-extrabold uppercase tracking-wider text-slate-400">Manually add karo</p>
            <div className="mt-2.5 grid grid-cols-2 gap-2.5">
              <input value={locHouse} onChange={(e) => setLocHouse(e.target.value)}
                placeholder="House / flat no."
                className="rounded-2xl border-2 border-sky-200 px-4 py-3 text-[15px] text-ink outline-none placeholder:text-slate-400 focus:border-primary" />
              <input value={locPin} onChange={(e) => setLocPin(e.target.value.replace(/[^0-9]/g, "").slice(0, 6))}
                placeholder="Pincode" inputMode="numeric"
                className="rounded-2xl border-2 border-sky-200 px-4 py-3 text-[15px] text-ink outline-none placeholder:text-slate-400 focus:border-primary" />
            </div>
            <input value={locLandmark} onChange={(e) => setLocLandmark(e.target.value)}
              placeholder="Landmark (optional) — e.g. near Gurudwara"
              className="mt-2.5 w-full rounded-2xl border-2 border-sky-200 px-4 py-3 text-[15px] text-ink outline-none placeholder:text-slate-400 focus:border-primary" />
            <button onClick={saveLocation}
              className="mt-6 w-full rounded-2xl bg-gradient-to-br from-primary to-blue-700 py-3.5 font-bold text-white shadow-lg shadow-sky-500/25 transition hover:shadow-xl">
              Deliver here
            </button>
          </div>
        </div>
      )}
      {/* Settings — everything account-related lives here */}
      {settingsOpen && (
        <div className="fixed inset-0 z-50 grid place-items-center bg-deep/50 p-5 backdrop-blur-sm"
          onClick={() => setSettingsOpen(false)}>
          <div className="rise w-full max-w-md rounded-[1.75rem] bg-white p-7 shadow-2xl"
            onClick={(e) => e.stopPropagation()}>
            <div className="flex items-start justify-between">
              <h2 className="font-display text-2xl font-semibold text-ink">Settings</h2>
              <button onClick={() => setSettingsOpen(false)} aria-label="Close settings"
                className="rounded-full p-1.5 text-slate-400 transition hover:bg-mist hover:text-ink">
                <X size={19} />
              </button>
            </div>
            <div className="mt-5 space-y-1 text-[15px]">
              {[
                ["Name", profile?.name ?? "Guest"],
                ["Email", profile?.email ?? "—"],
                ["City", profile?.city ?? "Mohali"],
                ["Diet", profile?.diet ?? "veg"],
                ["Allergens", (profile?.allergens ?? []).join(", ") || "None"],
                ["Budget", profile?.budget_inr ? `₹${Math.round(profile.budget_inr)}` : "—"],
                ["Address", profile?.address ?? "Not set"],
              ].map(([k, v]) => (
                <div key={k} className="flex items-center justify-between gap-6 border-b border-sky-50 py-3">
                  <span className="font-medium text-slate-500">{k}</span>
                  <span className="truncate font-semibold capitalize text-ink">{v}</span>
                </div>
              ))}
            </div>
            <p className="mt-4 rounded-2xl bg-mist px-4 py-3 text-sm text-slate-500">
              Diet, allergens and budget are enforced in code on every order.
              Full profile editing lands in the next checkpoint.
            </p>
            <button onClick={() => { clearToken(); router.push("/login"); }}
              className="mt-5 flex w-full items-center justify-center gap-2 rounded-2xl bg-red-50 py-3.5 font-bold text-red-600 transition hover:bg-red-100">
              <LogOut size={18} /> Log out
            </button>
          </div>
        </div>
      )}
    </main>
  );
}
