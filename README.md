# home-ai

Brain, the Control Center for the home AI platform: one dashboard for the Owner to see what the
AI team is doing, approve what leaves the house, and change any setting safely. It runs on the Mac
mini behind Tailscale and is built to the build spec (sections 7.1 to 7.18).

Until the hardware and the rest of the platform exist, Brain runs on **mock backends**: an
in-memory world with the same data as the design mockup, a simulated team that keeps working, and
the real safety rules (step-up for loosening, hard limits, undo windows). Swapping in the real
services means writing four classes; nothing in the routes or the front end changes.

The platform's core services (Phase 1: secrets broker, audit logger, watchdog, task store and
mount wrapper) are in `src/aiplatform/`, written and tested here and installed on the Mac only
after the Phase 0a hardware tests pass. Phase 2's inference layer (arbiter, MLX worker, model
router and model selector) is in `src/aiplatform/inference/`, tested on a stand-in engine until
Phase 0a has measured the Mac. The Phase 3 isolation layer (policy engine, tool server,
Docker API and egress proxies, Colima config) is there too, with an on-Mac containment suite
(`make containment`). See ARCHITECTURE.md.

## Run it

```sh
make install   # Python (uv) and front-end (pnpm) dependencies, plus the browser for make a11y and make motion
make dev       # server on 127.0.0.1:8406 and the app on http://localhost:5173
make ci        # every check CI runs: lint, types, tests, build, bundle budget, accessibility, motion
```

You need Python 3.12+, [uv](https://docs.astral.sh/uv/), Node 22 and pnpm 10.

## Where to go next

- [ARCHITECTURE.md](ARCHITECTURE.md): how the pieces fit, and where the real backends plug in.
- [docs/engineering/onboarding.md](docs/engineering/onboarding.md): your first hour in the code.
- [docs/architecture/adr/](docs/architecture/adr/): the decisions behind the stack.
- [docs/INFRASTRUCTURE.md](docs/INFRASTRUCTURE.md): how the Mac mini was set up, Phase 0 results and what is deferred.
