# The Twelve — Stage 1 Solo Sprint

One umbrella program, twelve independent agent projects, one interactive performance.

This repository is the **Stage 1 (solo tech)** build. It uses lightweight simulators for external systems and an in-memory event bus so you can run the full crisis performance on a laptop. Everything here upgrades cleanly into the enterprise Stage 2 later.

> **Stage 2 preview:** DeepSeek integration is wired into Penny. Set `DEEPSEEK_API_KEY` and run `scripts/run_deepseek_cost_demo.py` to see real cost-aware model routing.

## What is implemented

### Sprints 1–5 complete

- **Shared studio lot**
  - `shared/contracts/` — versioned Pydantic event schemas and business entities.
  - `shared/bus/` — event bus abstraction with an in-memory implementation (Redis-backed bus interface included).
  - `shared/observability/` — structured tracing used by Iris from day one.
  - `shared/knowledge/` — document store for Paige (TF-IDF in Stage 1, vector DB in Stage 2).
  - `shared/llm/` — optional real LLM client (DeepSeek) for Stage 2 previews.
- **Simulators**
  - `simulators/port_authority.py` — emits port-closure webhooks, including duplicates and malformed payloads.
  - `simulators/carrier_api.py`, `erp.py`, `crm.py` — staged backend stubs.
- **Agents**
  - **Vera** (`agents/vera/`) — The Perfectionist. Validates every event against its registered schema, retries on failure, dead-letters persistent failures.
  - **Sam** (`agents/sam/`) — The First Responder. Receives the port-closure webhook, enforces idempotency, and publishes `crisis.declared`.
  - **Iris** (`agents/iris/`) — The Watchtower. Traces every event, exposes a live dashboard, supports replay by correlation ID, and triggers alerts on anomalies, canary regressions, and rollback conditions.
  - **Paige** (`agents/paige/`) — The Librarian. RAG with citation grounding, confidence flags, and human fallback.
  - **Ellie** (`agents/ellie/`) — The Confidant. Cross-channel conversation memory with compression and relevance scoring.
  - **Penny** (`agents/penny/`) — The Producer. Cost-aware model router with early exit and per-decision analytics. Stage 2 preview: routes real calls to `deepseek-v4-flash` or `deepseek-v4-pro`.
  - **Ray** (`agents/ray/`) — The Detective. ReAct planning loop with iteration limits, self-critique, and fraud detection.
  - **Duke** (`agents/duke/`) — The Conductor. Multi-tool orchestration with parallel execution, permission scoping, and conflict resolution.
  - **Simon** (`agents/simon/`) — The War Room. Multi-agent debate with proposers, critic, voting, and minority report.
  - **Grace** (`agents/grace/`) — The Diplomat. Human-in-the-loop approval with evidence packaging and immutable audit trail.
  - **Echo** (`agents/echo/`) — The Mirror. Self-reflective evaluation agent that scores crisis responses and proposes playbook improvements.
  - **Frank** (`agents/frank/`) — The Archivist. Open-source pattern curator that generalizes proven multi-agent recipes into a reusable catalog.

## Quick start

```bash
# 1. Create a virtual environment and install dependencies
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

# 2. Run the demos
python scripts/run_crisis_demo.py     # Sprint 1: Sam, Vera, Iris
python scripts/run_sprint2_demo.py    # Sprint 2: Paige, Ellie, Penny + ensemble
python scripts/run_sprint3_demo.py    # Sprint 3: Ray, Duke, Simon, Grace + ensemble
python scripts/run_sprint4_demo.py          # Sprint 4: Echo + mature Iris + full ensemble
python scripts/run_opening_night.py         # Sprint 5: all 12 agents in a narrative performance

# Stage 2 preview — requires DEEPSEEK_API_KEY
export DEEPSEEK_API_KEY="sk-..."
python scripts/run_deepseek_cost_demo.py    # real cost-aware DeepSeek routing
```

You will see:
- The port authority sends a closure webhook (plus duplicates and one malformed payload).
- Sam receives it exactly once and publishes a crisis event.
- Vera validates the event and either forwards it or dead-letters failures.
- Paige answers customer questions with citations, and falls back to humans when grounding is weak.
- Ellie remembers the same customer across chat and email.
- Penny routes simple tasks to cheap models and complex tasks to expensive ones.
- Ray investigates a suspicious reroute request with a visible ReAct loop and detects fraud.
- Duke coordinates carrier, customs, and warehouse tools in parallel, resolving priority conflicts.
- Simon runs a war-room debate and recommends a hybrid rerouting strategy.
- Grace pauses on high-stakes decisions, packages evidence, and records approvals in an audit trail.
- Echo evaluates resolved crises, scores the ensemble, and proposes playbook improvements for weak dimensions.
- Iris traces everything, prints a dashboard summary, triggers alerts on anomalies, and monitors canary rollouts/rollbacks.
- Frank catalogs the proven multi-agent recipes into the open-source pattern repo so the ensemble's experience becomes reusable knowledge.

## Project structure

```
the-twelve/
├── shared/
│   ├── contracts/          # Pydantic schemas: envelope, events, entities
│   ├── bus/                # Event bus abstraction + in-memory impl
│   ├── observability/      # Tracing and structured logging
│   ├── knowledge/          # Document store for Paige
│   └── llm/                # Optional real LLM clients (DeepSeek)
├── simulators/             # Staged external systems
├── agents/
│   ├── sam/                # Event-triggered automation agent
│   ├── vera/               # Structured-output validation agent
│   ├── iris/               # Production observability agent
│   ├── paige/              # RAG agent with citations
│   ├── ellie/              # Memory-enabled conversational agent
│   ├── penny/              # Cost-aware model router
│   ├── ray/                # ReAct planning / fraud investigation agent
│   ├── duke/               # Multi-tool orchestrator
│   ├── simon/              # Multi-agent debate system
│   ├── grace/              # Human-in-the-loop approval agent
│   ├── echo/               # Self-reflective evaluation agent
│   └── frank/              # Open-source pattern curator
├── scripts/                # Runners and demos
└── tests/                  # Cross-agent integration tests
```

## Stage 2 preview: DeepSeek cost-aware routing

Penny, Paige, Ray, and Simon can use real DeepSeek LLM calls:

1. Sign up at [platform.deepseek.com](https://platform.deepseek.com/sign_up) and create an API key.
2. Set the environment variable:
   ```bash
   export DEEPSEEK_API_KEY="sk-..."
   ```
3. Run a Stage 2 preview demo:
   ```bash
   python scripts/run_deepseek_cost_demo.py          # cost-aware routing comparison
   python scripts/run_opening_night.py               # full narrative with real LLM text
   ```

With the key set, Paige synthesizes answers from retrieved docs, Ray generates real investigation reasoning, Simon generates war-room pitches and critiques, and Penny routes by cost tier. The opening-night curtain call prints the total real LLM cost and token count. If `DEEPSEEK_API_KEY` is not set, every agent falls back to simulation so all demos still work.

## Design rules

1. **One agent, one project.** Each agent has its own directory, config, and tests.
2. **Contract-first.** Every event has a registered Pydantic schema.
3. **Event-only communication.** Agents never call each other directly; they publish/subscribe on the bus.
4. **Observability from day one.** Iris traces every event; retrofitting later is painful.
5. **Simulators, not integrations.** External systems are staged so the performance runs locally.

## Next sprints

- **Stage 2:** Enterprise hardening — Redis-backed bus, real LLM integrations, LangSmith/Arize observability, and production deployment.
