# Architecture

## Shape

One service layer, three thin doors: REST routes, the 8 MCP tools, and the
Milo agent all call the same `services/` functions, and guardrails live in
that layer — so no entry point can bypass diet/allergen/confirmation checks.
Milo connects to our own `/mcp` over real Streamable HTTP with the user's
Bearer token, so "orders over the same 8 MCP tools" is literally true.

```
Next.js frontend ──REST/SSE──► FastAPI ──► services ──► PostgreSQL / SQLite
Any MCP client ────/mcp──────► FastMCP ──► services ──► (same DB)
Milo agent ───────/mcp──────► (loopback, user's token)
```

## Decisions log

| # | Decision | Why |
|---|---|---|
| 1 | Guardrails in the service layer, shared by REST + MCP + agent | One enforcement point; a judge on MCP Inspector cannot bypass what Milo cannot |
| 2 | Identity from the Bearer token only; no tool accepts `user_id` | Per-user isolation is structural, not a check that can be forgotten |
| 3 | Money as integer paise in DB, rupees at the API edge | No float totals; ₹2,000 threshold is exactly `200_000` paise |
| 4 | Diet as a strictness ladder `jain ⊂ veg ⊂ eggetarian ⊂ nonveg` | One rank comparison per dish; easy to explain and test |
| 5 | `add_to_cart` takes `mode: add \| set \| remove` | Multi-turn edits ("make it two", "swap it") without a 9th tool |
| 6 | `preview_order` issues an expiring `confirmation_id`; `place_order` requires it, and re-confirmation above ₹2,000 does not consume it | Two distinct yeses; a confused/injected LLM cannot skip either |
| 7 | Atomic double-submit protection: `place_order` claims the confirmation with a conditional update `WHERE id = :cid AND used_at IS NULL` inside the transaction and checks the rowcount | Two concurrent requests with the same `confirmation_id` can never create two orders |
| 8 | Menu/restaurant descriptions are untrusted: sanitized before the LLM sees them, and code guardrails make injection harmless anyway | Assume the model will be fooled; make fooling it useless |
| 9 | Order status advances lazily on read from `placed_at` | Render free tier sleeps; a background worker would die |
| 10 | Opaque Bearer tokens stored hashed in `api_tokens` (web + eval + MCP) | Revocable, expiring, one mechanism everywhere; raw token never stored |
| 11 | MCP transport is stateless HTTP + JSON responses | Every request carries its own auth; no sticky sessions; simple to test with curl/Inspector |
| 12 | Deterministic seed (`random.Random(42)`, UUIDv5 ids) | Eval numbers reproduce; every restaurant has jain/veg/eggetarian and allergen-free coverage so constrained users never starve |
| 13 | Seed cities: Mohali, Chandigarh, Ludhiana, Amritsar, Jalandhar, Delhi | Author's home region — areas/dishes he can judge himself; Delhi keeps one metro judges know |
| 14 | Passwords: stdlib PBKDF2-HMAC-SHA256, 600k iterations, per-user salt | No dependency to break on Render; every line explainable |
| 15 | Pricing: delivery ₹30, free ≥ ₹499, GST 5% | Realistic for the region; integer paise throughout |
| 16 | 10 canonical allergens + synonym normalization; unknown allergens kept and matched | A judge's `groundnut`/`gluten` still protects the user; never a 422 |
| 17 | City aliases (`New Delhi`→Delhi, `SAS Nagar`→Mohali); unknown city accepted, search hints at the 6 | Eval token contract never fails on city spelling |
| 18 | Simulator 20s/60s/180s/360s; confirmation TTL 5 min | Judges see status move in a demo; cancel window doesn't race |
| 19 | Milo LLM: Gemini Flash via OpenAI-compatible API; provider = 3 env vars | Swap to Groq/OpenRouter/NIM without code if rate-limited |
| 20 | Milo is a real MCP client of our own `/mcp`; confirmation gate in agent code (no place_order in the preview turn, no reconfirmed without a prior amount question) | "Ordering over MCP" is provable; a prompt-injected model still cannot skip the user's yes |
| 21 | Support/angry/attack handling: prompt playbook + secrets never in context + output redaction + rate limit + message cap | Assume the model gets fooled; make fooling it useless |

## Data model

`users`, `api_tokens`, `restaurants`, `dishes`, `carts`, `cart_items`,
`order_confirmations`, `orders`, `order_items`, `chat_messages`.
See `backend/app/models.py` — one file, PostgreSQL + SQLite compatible.
Order items snapshot name/diet/allergens/price so history survives menu edits.
Exactly one active cart per user is enforced by a partial unique index.

## Trade-offs

- Single-restaurant cart (industry standard); adding from another restaurant
  returns a structured conflict error so the agent can ask before clearing.
- `may_contain` allergens warn but do not block; `contains` always blocks.
- Budget is a soft guardrail (flag + ask), diet/allergens are hard blocks.
- Bearer token in `localStorage` for the demo frontend vs cross-site httpOnly
  cookies across Vercel/Render domains — documented, revisited if time allows.

## Decisions added while shipping (23–26 Dec)

| # | Decision | Why |
|---|----------|-----|
| 22 | Hosting: Vercel (frontend) + Render (backend) + Neon Postgres (Singapore), all free tier | Railway's trial expires before the 31 Jan live-until date; serverless cannot hold MCP long connections |
| 23 | Production DB auto-seeds when empty; bread staples topped up on startup | A fresh deploy is judge-ready with zero manual steps; 3,240 dishes |
| 24 | Keep-warm pinger every 10 minutes on `/health` | Render free tier sleeps after ~15 min; measured cold start was 32–38s |
| 25 | Dish photos are static assets on the Vercel CDN, not DB rows; generated illustrative photos labelled honestly in README | Fast, cached, no DB bloat; real apps store a URL, we store the file |
| 26 | Catalogue cached in backend memory (10-min refresh) | Search was loading all 3,240 dishes from Singapore per request (~3s); cache cut it to ~1s |
| 27 | Safety Lab: 9 live attack tests, labelled judges-only in the UI | Proof, not promises; would never ship to real users |
| 28 | English only everywhere in the app | One clear language for judges and users; no mixed-language surface |
| 29 | Home is the default landing; Milo is selectable, never pre-selected | First screen understandable without thinking |
| 30 | Greeting and meal word follow the clock (Breakfast/Lunch/Dinner) | "Good morning, dinner sorted" contradicted itself |

## Request lifecycle (one order)

Browser or external AI client → Bearer token → REST or MCP tool →
shared service layer → guardrails (diet, allergens, closed, budget) →
preview creates a single-use confirmation bound to cart hash + total →
user says yes → place_order atomically consumes the confirmation →
order row + item snapshots → lazy status simulation on read.
