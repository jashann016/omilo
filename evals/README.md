# Evals — Day 6

`run_evals.py` will run ≥25 of the 40 sample intents end-to-end through the
real agent + MCP path with a fresh eval user per intent, and report task
success, constraint violations, average tool calls, latency and cost.
Results are committed under `results/` — honest numbers, reproducible seed.
