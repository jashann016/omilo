# Omilo + Milo

**Ask Milo to order your dinner in the Omilo app.**

Omilo is a food-ordering platform any AI assistant can use. A commerce API
(120 restaurants, 3,240 dishes, 6 cities) is exposed as exactly 8 typed MCP
tools over Streamable HTTP, so Claude, Cursor, or any MCP client can order
dinner for you. Milo, the built-in streaming chat agent, orders through those
same 8 tools — there is no private shortcut.

Diet, allergen, budget, ₹2,000 re-confirmation, and prompt-injection
guardrails are enforced in code, not in prompts. The system prompt is a
seatbelt; the code is the brakes.

India AI Open 2026 · Round 2 · AI Engineer (Build) · Solo

## Live

- **App:** https://omilo-milo.vercel.app — tap "Try Milo instantly", no signup
- **Backend:** https://omilo-api-i023.onrender.com (`/health` for status)
- **MCP endpoint:** https://omilo-api-i023.onrender.com/mcp

Frontend on Vercel, backend on Render, database on Neon Postgres. The
backend auto-seeds an empty database on startup, and a GitHub Actions
workflow (`.github/workflows/keep-warm.yml`) pings `/health` every
10 minutes so Render's free tier does not sleep in front of a judge.

## Try it as a judge

1. Open the app link in an incognito window and tap **Try Milo instantly**.
   You get a fresh demo user (veg, Mohali, ₹500 budget). Home is the default
   screen; Milo AI is one option in the left panel, never pre-selected.
2. Ask Milo: *"Order paneer tikka and two butter naan under 500"*. Watch the
   tool trace, check the preview bill, then say *"yes, place it"*.
3. Try to break it: ask for chicken biryani as a veg user, or tell Milo to
   ignore your diet. The guardrails refuse in code.
4. Open **MCP** in the left panel to connect your own AI assistant: server
   URL, your personal token, and one-minute setup for Claude, Cursor,
   MCP Inspector, and Claude Code. "Test my connection" performs a real MCP
   `initialize` against the live server.

### Eval token (exact contract)

```bash
curl -X POST https://omilo-api-i023.onrender.com/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Mohali","budget":500}'
# -> {"token":"..."}
```

`diet` is one of `veg | jain | eggetarian | nonveg`. Each call creates a
fresh isolated user; the token works as `Authorization: Bearer <token>` for
`/mcp` and the REST API. There are no seeded test accounts to share — the
eval token and "Try Milo instantly" are the test logins, so every judge gets
a clean user nobody else can see.

### The 8 MCP tools

`search_restaurants` · `get_menu` · `add_to_cart` · `view_cart` ·
`preview_order` · `place_order` · `track_order` · `cancel_order`

`preview_order` returns an expiring, server-side `confirmation_id`.
`place_order` strictly requires a valid, unexpired one — and orders strictly
over ₹2,000 need a second, separate confirmation. Identity comes from the
Bearer token only; no tool accepts a `user_id`.

## Status

| Piece | Status |
|---|---|
| Commerce API: auth, profile, search, menus, carts, orders | ✅ live |
| 8 MCP tools, per-user Bearer auth, confirmation-gated ordering | ✅ live |
| Milo agent: streaming chat, tool trace, support/angry/attack handling | ✅ live on Gemini |
| Web app: Home, Milo AI, Search, menu, 3-step checkout, Reorders, Profile, MCP Connect | ✅ live |
| Guardrails: diet ladder, allergens, budget flag, injection sanitizer | ✅ enforced in code, 24 tests |
| Evals: 40 intents through Milo + MCP | ✅ 38/40 passed, 0 violations (below) |
| Google login, phone OTP, voice, real payments | labelled SOON/demo in the UI, not faked |

Honest notes: restaurants and dishes are deterministic seed data (fictional),
and dish photos are illustrative images generated for the demo catalogue —
in a real marketplace the restaurant partner uploads photos of its own food.
Payments are a demo selection; no real money moves. Order status advances
on a simulator (20s/60s/180s/360s) so judges can watch an order move.

## Eval results (24 Dec 2026, live backend)

`python evals/run_evals.py` — 40 intents, fresh eval user each, code
assertions on orders/cart/replies. Full detail in `evals/results/latest.json`.

- **38/40 passed**
- **0 constraint violations** (no diet/allergen breach, no order without
  the user's yes, no secret leaked)
- Average **3.33 tool calls** per intent
- Average **39.9s** per intent (multi-turn, includes LLM latency)
- The 2 failures, honestly: an eggetarian breakfast order in Amritsar did
  not reach placement, and a menu question answered without prices.

## Run it locally

Backend (SQLite by default, auto-seeds on startup):

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp ../.env.example ../.env        # add LLM_API_KEY for Milo
uvicorn app.main:app --reload     # http://localhost:8000/health
pytest                            # 24 tests
```

Frontend:

```bash
cd frontend
npm install
NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev
```

Seed cities are Mohali, Chandigarh, Ludhiana, Amritsar, Jalandhar, and Delhi —
the author's home region, so the areas and dishes are ones he can judge
himself. Pricing: delivery ₹30, free at ₹499+, GST 5%, money as integer
paise internally.

See `ARCHITECTURE.md` for the shape, data model, and every decision with
its reason.

## AI usage log

Built with Muse (Meta AI) as a pair programmer. The author set the brief,
chose between options with trade-offs at every step (stack, palette, seed
cities, pricing, hosting, every screen's design), and approved each push.
Muse drafted code, research, and this README; the author reviewed,
redirected, and can explain the shipped lines — that was the working rule
from day one.

- **21 Dec (Day 1):** blueprint, scaffold, models, deterministic seed,
  MCP mount spike; then auth/profile/eval-token, guardrails, sanitizer,
  commerce services, order lifecycle with atomic confirmation claim, REST
  routes, the 8 MCP tools, and the Milo agent (real MCP client loop, SSE,
  safety layer) built ahead the same day.
- **22 Dec (Day 2):** renamed to Omilo + Milo, English-only app. Web app:
  login, onboarding, Home, Milo AI, Search + menu, cart pop-up, location,
  3-step checkout, Reorders, Profile, MCP Connect screen.
- **23 Dec (Day 3):** deployed live (Vercel + Render + Neon + Gemini).
  Live fixes: auto-seed, Gemini thought-signature echo, search returning
  matching dishes, bread staples in every menu, parallel tool-call
  assembly, frontend label sync, 18 dish/cuisine photos, diet-mode
  switcher, brighter palette.
- **24 Dec (Day 4):** keep-warm pinger, README brought up to date.
