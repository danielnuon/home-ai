# home-ai

A private AI platform on one Mac mini: local models, a security and routing layer that keeps
private data compartmentalized, a Markdown vault for life and project data, and **Brain**, the
command center web app the Owner uses from a phone or desk over Tailscale.

- **Where the build stands:** [docs/STATUS.md](docs/STATUS.md)
- **What is being built:** [docs/spec/build-spec-v2.md](docs/spec/build-spec-v2.md) and the
  [pivot plan](docs/spec/pivot-plan.md)
- **New here, or an AI assistant?** Start with [AGENTS.md](AGENTS.md)

Brain's server and app are in `src/control_center/`; the platform's services (secrets broker,
audit log, inference, isolation, approval gate, operations, personal and finance data, vault) are
in `src/aiplatform/`. For development Brain runs on mock backends with the real safety rules; the
installed Brain on the Mac uses the real services and shows no mock data.

## Run it

```sh
make install   # Python (uv) and front-end (pnpm) dependencies, plus the browser for make a11y and make motion
make dev       # server on 127.0.0.1:8406 and the app on http://localhost:5173
make ci        # every check CI runs: lint, types, tests, build, bundle budget, accessibility, motion
```

You need Python 3.12+, [uv](https://docs.astral.sh/uv/), Node 22 and pnpm 10.

## Where to go next

- [AGENTS.md](AGENTS.md): architecture, conventions, the local queue and review rules.
- [docs/STATUS.md](docs/STATUS.md): what's built, installed, queued, blocked and next.
- [ARCHITECTURE.md](ARCHITECTURE.md): how the pieces fit, and where the real backends plug in.
- [docs/engineering/onboarding.md](docs/engineering/onboarding.md): your first hour in the code.
- [docs/architecture/adr/](docs/architecture/adr/): the decisions behind the stack.
- [docs/INFRASTRUCTURE.md](docs/INFRASTRUCTURE.md): how the Mac mini was set up, Phase 0 results and what is deferred.
