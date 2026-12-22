# Milo + Milo

**Ask Milo to order your dinner in the Omilo app.** Omilo is a food-ordering platform any AI
assistant can use: a commerce API (120 restaurants, 3,000 dishes, 6 cities)
exposed as 8 typed MCP tools over Streamable HTTP, plus Milo, a streaming chat
agent that orders through those same tools. Diet, allergen, ₹2,000
re-confirmation and prompt-injection guardrails are enforced in code, not prompts.

India AI Open 2026 · Round 2 · AI Engineer (Build) · Solo

## Status

| Piece | Status |
|---|---|
| Repo scaffold, DB models, deterministic seed | ✅ Day 1 |
| FastAPI + MCP Streamable HTTP mount at `/mcp` with Bearer auth | ✅ Day 1 spike |
| Auth, profile, commerce API, guardrails | ✅ Day 2 |
| 8 MCP tools (verified end-to-end in tests; Inspector/Cursor/Claude check next) | ✅ tools built |
| Milo agent backend (SSE streaming, tool trace, live cart events, safety layer) | ✅ built; real-LLM smoke test pending author's API key |
| Frontend (chat first, then browse/menu, login/profile, orders, `/connect`) | 🔜 Day 5 |
| Evals (≥25/40 intents), deploy, docs | 🔜 Day 6 |

## Run the backend (Day 1)

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp ../.env.example ../.env        # defaults use local SQLite
python -m app.seed.generate       # 120 restaurants, 3,000 dishes
uvicorn app.main:app --reload     # http://localhost:8000/health
pytest
```

## AI usage log

- Day 1 (21 Dec 2026): Design blueprint, scaffold, models, seed generator and
  MCP mount spike drafted with Muse (Meta AI) from the author's brief;
  architecture decisions reviewed and approved by the author before building.
  Seed cities chosen by the author (Mohali, Chandigarh, Ludhiana, Amritsar,
  Jalandhar, Delhi). See `ARCHITECTURE.md` for the decisions log.
- Day 2 (21 Dec 2026, built ahead): auth/profile/eval-token, guardrails,
  sanitizer, commerce services, order lifecycle with atomic confirmation
  claim, REST routes and the 8 MCP tools, drafted with Muse; the six
  Day 2 decisions (hashing, pricing, allergens, city aliases, simulator
  speed, confirmation TTL) were proposed with trade-offs and approved by
  the author before building.
- Milo (21 Dec 2026, built ahead): agent loop over real MCP, SSE chat,
  support/angry-user/attack handling designed with the author (his
  requirement: think one step ahead of a "mad user"), drafted with Muse
  and tested with a scripted fake LLM; real-provider smoke test by author.

## Test logins, eval token, live link

Coming with Day 2/6 — this section will document `POST /api/eval/token`,
seeded test accounts, honest eval numbers and the live URL.
