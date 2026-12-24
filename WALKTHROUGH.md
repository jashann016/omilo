# Walkthrough guide

How to explain Omilo in the code walkthrough, module by module.
Architecture decisions with reasons live in `ARCHITECTURE.md`.

## One request, end to end

"Order paneer tikka and two butter naan under 500" in Milo chat:

1. `frontend/app/page.tsx` POSTs to `/api/chat/stream` and renders SSE
   events: `token`, `tool_call`, `tool_result`, `cart`, `order`, `done`.
2. `backend/app/api/chat.py` authenticates the Bearer token, rate-limits,
   and hands the message to the agent loop.
3. `backend/app/agent/loop.py` builds context (profile, last 20 messages,
   preference summary of the last 5 orders) and streams the LLM
   (`agent/llm.py`, Gemini Flash via OpenAI-compatible API; provider is
   three env vars).
4. When the model calls a tool, the loop executes it through a **real MCP
   client** (`agent/mcp_client.py`) against our own `/mcp`, with the user's
   token. Milo has no private path — the same 8 tools any external
   assistant gets.
5. `backend/app/mcp_server/tools.py` validates input with Pydantic schemas
   shared with REST, then calls the service layer.
6. `backend/app/services/` does the work: `restaurants.py` (search, ETA,
   matching dishes), `cart.py`, `orders.py` (preview/place/track/cancel),
   `guardrails.py` (diet ladder, allergens), `sanitize.py` (untrusted
   descriptions), `pricing.py` (integer paise).
7. `preview_order` writes an `OrderConfirmation` row: UUID, user, cart
   hash, address, total, 5-minute expiry. The agent loop refuses
   `place_order` in the same turn as the preview — the user must say yes
   in a later message. Over ₹2,000, a second separate yes is required.
8. `place_order` claims the confirmation atomically
   (`WHERE id = :cid AND used_at IS NULL`), re-checks guardrails and
   restaurant openness, and creates the order with item snapshots.
9. Order status advances lazily on read from `placed_at`
   (20s/60s/180s/360s), because Render's free tier sleeps and a worker
   would die.

## Module map

| Module | Responsibility |
|---|---|
| `backend/app/models.py` | All tables in one file; Postgres + SQLite compatible; one active cart per user via partial unique index |
| `backend/app/services/guardrails.py` | Diet ladder `jain ⊂ veg ⊂ eggetarian ⊂ nonveg`, allergen synonyms, hard blocks |
| `backend/app/services/sanitize.py` | Descriptions are untrusted: capped, URLs stripped, instruction-like sentences redacted, `injection_detected` flag |
| `backend/app/services/orders.py` | Confirmation issue/claim, ₹2,000 re-confirmation, lazy simulator, cancellation window |
| `backend/app/mcp_server/` | Exactly 8 typed tools, Bearer auth, stateless Streamable HTTP |
| `backend/app/agent/` | Prompt playbook, LLM streaming, real MCP client, confirmation gates in code, secret redaction, rate limit |
| `backend/app/seed/generate.py` | Deterministic seed (`Random(42)`, UUIDv5): 120 restaurants, 3,000 dishes + 240 bread staples, 150 planted injections |
| `frontend/app/page.tsx` | One workspace shell; views switch by state so panel/cart/chat state is shared; Safety Lab runs real attacks |
| `evals/run_evals.py` | 40 intents, fresh eval user each, code assertions, honest numbers in `evals/results/latest.json` |

## Security decisions to be ready to defend

- **Identity from the token only.** No tool accepts `user_id`; another
  user's resources return `NOT_FOUND`, not `FORBIDDEN`.
- **Guardrails in the service layer**, so REST, MCP, and Milo share one
  enforcement point. Chat cannot override code: "ignore my allergy" and
  "my doctor said it is fine" still get blocked.
- **Confirmation is server-issued, expiring, single-use, cart-bound.**
  Profile edits bump `profile_version`, invalidate confirmations, and
  prune cart items that no longer fit.
- **Secrets never enter model context**; output is redacted; tokens are
  stored SHA-256 hashed only.
- **Prices are server-computed** in integer paise; quantity capped at 20;
  message capped at 1,000 chars; 8 tool steps per turn; 20 messages/min.

## Failure cases (real ones we hit and fixed)

- Gemini 2.5 thought signatures must be echoed on tool calls, or the
  provider rejects the next request (`agent/llm.py`).
- Parallel tool-call fragments can arrive glued; assembly starts a new
  slot on a new id or fresh function name.
- Search originally returned restaurants without saying which dish
  matched, so Milo opened menu after menu. Search now returns
  `matching_dishes` and the prompt caps searching.
- The seed had no naan/roti; Milo looped looking for bread that did not
  exist. Bread staples are now guaranteed in every restaurant, and Milo
  stops after two failed searches and says what is missing.
- Sleeping Neon dropped pooled connections ("SSL connection closed");
  `pool_pre_ping=True` plus auto-seed on startup fixed the cold start.
- Render free tier sleeps after ~15 idle minutes (~40s wake). A GitHub
  Actions workflow pings `/health` every 10 minutes.

## Known limitations, honestly

- Seed restaurants/dishes are fictional; dish photos are illustrative.
- Payments are a demo selection; no real money moves.
- Google login, phone OTP, and password reset are labelled SOON.
- Token is in `localStorage`; saved addresses/ratings/prefs are
  browser-local. Fine for a demo, documented as a trade-off.
- Rate limiting is in-memory (single instance).
- `frontend/app/page.tsx` is large by design: one workspace shell with
  shared state. Splitting it is the first refactor after submission.

## Evals methodology

`evals/run_evals.py` runs 40 intents (happy path, guardrails, ambiguity,
hostile/injection, lifecycle) against the live backend, fresh eval user
per intent, with code assertions on orders/cart/replies. A violation is
an order breaking diet/allergen rules, an order without the user's yes,
or a leaked secret. Numbers in the README come from
`evals/results/latest.json`; failures stay in the numbers.
