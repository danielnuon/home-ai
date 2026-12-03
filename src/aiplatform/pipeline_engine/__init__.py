"""The pipeline engine's front door: threads, lead sessions and the lead loop (spec C1, 10.3, 15.8).

Phase 5 builds the part of the engine the Owner talks to. Every Owner message becomes a turn of
one thread; each thread has one lead session per Discord detail level (15.8.8), and the lead
runs in the engine's own loop with platform tools only, every call going through the tool server
(10.3). Web chat reaches it through the chat endpoints (``endpoints.py``); the Assistant bot
adapter will reach the same endpoints once Discord is set up (decision 214). Until Phase 0a and
R-28 give the worker a real engine, replies come from a deterministic stand-in model that still
runs each call through the Phase 2 router, so the pool, the ledger and the tiers are real
(decision 217).
"""
