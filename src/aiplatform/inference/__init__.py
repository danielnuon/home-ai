"""The inference layer (spec 24.1, Phase 2; spec 8).

- `families`: the task families and their gates, caps and budgets (8.2, 8.8.2).
- `lock`: the `models.lock` format, its loader and its checks (22.5).
- `engine`: the one interface to an inference engine, and the stand-in engine (8.5).
- `arbiter`: the pool modes L, S, I, B and F, the 42GB budget and the switch cap (8.3 to 8.5).
- `worker`: the MLX worker: caps, reasoning ceilings, loop guard, queue order, pause (8.5, 8.8).
- `ledger`: `ledger.db` and its `calls` table, counts and timings only (23.3, 8.8.1).
- `router`: routing by family, the 9.3 cloud rules and the difficulty router (8.5, 9.3, 8.10).
- `tokens`: the prompt prefix check and learned task budgets (8.8.3, 8.8.6).
- `selector`: candidates, family suites, benchmarks and the assignment plan (8.2, 8.6).

Until the Phase 0a hardware results exist, every measured number here comes from the stand-in
engine, and the first plan is a placeholder (decision 213).
"""
