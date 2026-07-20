# Plant Ops A2A — Industrial Equipment Maintenance & Operations Assistant

A hands-on A2A (Agent2Agent) protocol project, structured the same way as the course
project (single-responsibility "brain" class → A2A wrapper → Agent Card/Skill → server),
but built around a scenario where multiple agents are genuinely required.

## The scenario

A plant technician asks a question about a piece of equipment, e.g.:

> "Compressor Unit C-12 just threw fault code E45 — what's wrong, has this happened
> before, and can we get the part if we need it?"

Answering that well requires three independently-maintained knowledge sources. That's
the actual justification for going multi-agent here — not padding for its own sake.

## Agents

| Agent | File(s) | Data it's grounded in | Role |
|---|---|---|---|
| **EquipmentAgent** | `agents/equipment_agent.py` | Equipment manual (`data/equipment_manual_c12.txt`) | Diagnoses the fault code against official documentation. Static reference knowledge. |
| **MaintenanceHistoryAgent** | `agents/maintenance_history_agent.py` | Maintenance logs (`data/maintenance_logs.csv`) | Looks up *this specific machine's* service history — has this fault happened before, when was it last serviced. |
| **SupplierPartsAgent** | `agents/supplier_parts_agent.py` | Supplier inventory (`data/supplier_inventory.csv`) | Checks stock, lead time, and vendor for a specific replacement part. Only called if the diagnosis says a part is actually needed. |
| **PlantOpsAgent (orchestrator)** | `orchestrator/plant_ops_agent.py` | None directly — it's a coordinator | Receives the technician's question, calls EquipmentAgent first, reads the diagnosis, and *decides* whether to also call MaintenanceHistoryAgent and/or SupplierPartsAgent based on what the diagnosis actually says. Then synthesizes one final answer. |

The orchestrator is the piece that mirrors the course project's unused multi-port
`.env` setup, except here it actually exercises real **agent-to-agent** A2A calls with
conditional branching logic — it isn't just a router that fans out to everyone every time.

## Folder structure

```
industrial-a2a-plant-ops/
├── README.md
├── requirements.txt
├── .env.example
├── data/
│   ├── equipment_manual_c12.txt      # mock equipment manual (stand-in for a PDF)
│   ├── maintenance_logs.csv          # mock maintenance history log
│   └── supplier_inventory.csv        # mock parts/supplier inventory
├── helpers.py                        # env setup + small shared utilities
├── agents/                           # the "brains" — zero A2A code, like Lesson 1
│   ├── equipment_agent.py
│   ├── maintenance_history_agent.py
│   └── supplier_parts_agent.py
├── a2a_servers/                      # A2A wrapping — like Lesson 2/3
│   ├── equipment_agent_server.py
│   ├── maintenance_history_agent_server.py
│   └── supplier_parts_agent_server.py
├── orchestrator/
│   └── plant_ops_agent.py            # A2A client (calls the 3 agents) AND A2A server (itself callable)
└── demo_client.py                    # simulates the technician talking to PlantOpsAgent
```

This deliberately follows the same pattern as the course: each "brain" file
(`agents/*.py`) has **zero A2A code** — it's plain Python, unit-testable on its own.
The `a2a_servers/*.py` files wrap each brain in an `AgentExecutor`, define its
`AgentCard`/`AgentSkill`, and run it as its own Starlette/uvicorn server on its own
port — exactly like `a2a_policy_agent.py` did for the Policy Agent.

## Setup

```bash
python -m venv venv
source venv/bin/activate      # or venv\Scripts\activate on Windows
pip install -r requirements.txt
cp .env.example .env          # then fill in your GEMINI_API_KEY
```

## Running it

Each agent is its own long-running server, so each needs **its own terminal**
(this is exactly like the course's multi-port `.env` — now actually being used).

```bash
# Terminal 1
python -m a2a_servers.equipment_agent_server

# Terminal 2
python -m a2a_servers.maintenance_history_agent_server

# Terminal 3
python -m a2a_servers.supplier_parts_agent_server

# Terminal 4 — the orchestrator itself is also an A2A server,
# and internally acts as an A2A client to the three above
python -m orchestrator.plant_ops_agent

# Terminal 5 — simulates the technician asking a question
python demo_client.py
```

## A2A concepts this project deliberately exercises

- **Agent Card discovery** — each server publishes `.well-known/agent-card.json`;
  the orchestrator fetches it before calling.
- **AgentExecutor as the bridge** — every `a2a_servers/*.py` file has the same
  shape: an `Executor.execute(context, event_queue)` that pulls the incoming
  message out of `context`, calls the plain-Python "brain," and enqueues the
  A2A response.
- **Agent-to-agent calls, not just client-to-agent** — the orchestrator is a
  full A2A client to three other servers, which the course's Lesson 1–3 material
  doesn't cover.
- **Conditional orchestration** — SupplierPartsAgent is only called if
  EquipmentAgent's diagnosis actually flags a part replacement. This is a real
  branching decision made *after* reading another agent's response, not a fixed
  fan-out.
- **Different data shapes per agent** — PDF/manual text (Equipment), tabular CSV
  history (Maintenance), tabular CSV lookup (Supplier) — good practice for the
  fact that A2A doesn't care what's behind the Agent Card.

## Note on the A2A SDK API

The A2A Python SDK's exact import paths (`a2a.client`, `a2a.server.*`) have moved
around across versions. The code here follows the current official pattern
(`AgentExecutor`, `A2ACardResolver`, `ClientFactory`/`create_client`,
`A2AStarletteApplication`, `DefaultRequestHandler`), but if something doesn't
import cleanly on your installed version, check `pip show a2a-sdk` and compare
against the examples in `a2aproject/a2a-samples` on GitHub — this is genuinely a
fast-moving SDK, so a small import fix here and there is expected and is itself
good hands-on practice.
