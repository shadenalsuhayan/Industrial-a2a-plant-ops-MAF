"""
PlantOpsAgent — the orchestrator.

This is the piece the course's multi-port .env hinted at but never built:
an agent that is BOTH
  (a) an A2A SERVER — a technician (or demo_client.py) can call it directly, and
  (b) an A2A CLIENT — internally, it calls EquipmentAgent, then conditionally
      calls MaintenanceHistoryAgent and/or SupplierPartsAgent based on what
      EquipmentAgent's diagnosis actually says.

That conditional branching — reading one agent's response before deciding
whether to call the next — is the real "orchestration" logic, not just fan-out.

PlantOpsAgent — the orchestrator.
Rewritten for a2a-sdk 1.0.3+: server side uses route builders + plain
Starlette (like the other three agents); client side uses create_client +
new_text_message + protobuf Role/SendMessageRequest.
"""

import os
import re
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parent.parent))

import httpx
import uvicorn
from a2a.client import A2ACardResolver, ClientConfig, create_client
from a2a.helpers import new_text_message
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill
from a2a.types.a2a_pb2 import Role, SendMessageRequest
from starlette.applications import Starlette

from helpers import agent_url, setup_env
#reads .env file to know the ports of the three agents and the orchestrator itself
setup_env()


def _extract_text(chunk) -> list[str]:
    """Pulls plain text out of whatever kind of chunk send_message() yields
    (a Task, a Message, a status update, or an artifact update)."""
    texts = []
    if chunk.HasField("task"):
        task = chunk.task
        if task.HasField("status") and task.status.HasField("message"):
            texts += [p.text for p in task.status.message.parts if p.text]
        for artifact in task.artifacts:
            texts += [p.text for p in artifact.parts if p.text]
    elif chunk.HasField("message"):
        texts += [p.text for p in chunk.message.parts if p.text]
    elif chunk.HasField("status_update"):
        su = chunk.status_update
        if su.status.HasField("message"):
            texts += [p.text for p in su.status.message.parts if p.text]
    elif chunk.HasField("artifact_update"):
        texts += [p.text for p in chunk.artifact_update.artifact.parts if p.text]
    return texts


async def _call_agent(base_url: str, text: str) -> str:
    """Generic A2A client call: discover the Agent Card, then send a message."""
    async with httpx.AsyncClient(timeout=60) as httpx_client:
        resolver = A2ACardResolver(httpx_client=httpx_client, base_url=base_url)
        card = await resolver.get_agent_card()

        client = await create_client(
            agent=card,
            client_config=ClientConfig(streaming=False, httpx_client=httpx.AsyncClient(timeout=60)),
        )

        message = new_text_message(text, role=Role.ROLE_USER)
        request = SendMessageRequest(message=message)

        collected = []
        async for chunk in client.send_message(request):
            collected += _extract_text(chunk)

        return "\n".join(collected) if collected else "(no response)"


class PlantOpsAgent:
    """Orchestration logic, decoupled from A2A server plumbing."""

    def __init__(self):
        self.equipment_url = agent_url("EQUIPMENT_AGENT_PORT", "9995")
        self.maintenance_url = agent_url("MAINTENANCE_AGENT_PORT", "9994")
        self.supplier_url = agent_url("SUPPLIER_AGENT_PORT", "9993")

    async def handle_query(self, equipment_id: str, question: str) -> str:
        equipment_reply = await _call_agent(self.equipment_url, question)

        part_match = re.search(r"PART_NEEDED:\s*(.+)", equipment_reply)
        part_needed = None
        if part_match and part_match.group(1).strip().lower() != "none":
            part_needed = part_match.group(1).strip()
        diagnosis_text = re.sub(r"PART_NEEDED:.*", "", equipment_reply).strip()

        fault_match = re.search(r"\b(E\d{2})\b", question, re.IGNORECASE)
        fault_code = fault_match.group(1).upper() if fault_match else None

        history_reply = await _call_agent(
            self.maintenance_url,
            f"equipment_id={equipment_id}" + (f" fault_code={fault_code}" if fault_code else ""),
        )

        supplier_reply = None
        if part_needed:
            part_number_match = re.search(r"\(?([A-Z]{2}-[A-Z0-9]+-\d+)\)?", part_needed)
            part_query = part_number_match.group(1) if part_number_match else part_needed
            supplier_reply = await _call_agent(self.supplier_url, part_query)

        sections = [
            f"**Diagnosis (Equipment Agent):**\n{diagnosis_text}",
            f"**Maintenance history:**\n{history_reply}",
        ]
        if supplier_reply:
            sections.append(f"**Part availability ({part_needed}):**\n{supplier_reply}")
        else:
            sections.append("**Part availability:** Not needed — diagnosis did not call for a part replacement.")

        return "\n\n".join(sections)


class PlantOpsAgentExecutor(AgentExecutor):
    def __init__(self):
        self.agent = PlantOpsAgent()

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        prompt = context.get_user_input()
        equip_match = re.search(r"\b([A-Z]-\d{2})\b", prompt)
        equipment_id = equip_match.group(1) if equip_match else "C-12"

        answer = await self.agent.handle_query(equipment_id, prompt)
        await event_queue.enqueue_event(new_text_message(answer))

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        pass


if __name__ == "__main__":
    port = int(os.getenv("ORCHESTRATOR_PORT", "9990"))
    base_url = agent_url("ORCHESTRATOR_PORT", "9990") + "/"

    skill = AgentSkill(
        id="plant_ops_query",
        name="Plant Operations Query",
        description=(
            "Answers a technician's equipment question by orchestrating diagnosis, "
            "maintenance history, and parts availability across specialist agents."
        ),
        tags=["industrial", "orchestrator", "plant-ops"],
        examples=["Compressor Unit C-12 just threw fault code E45, what's going on?"],
    )

    agent_card = AgentCard(
        name="Plant Ops Agent",
        description="Orchestrates EquipmentAgent, MaintenanceHistoryAgent, and SupplierPartsAgent to answer plant maintenance questions.",
        version="1.0.0",
        default_input_modes=["text"],
        default_output_modes=["text"],
        capabilities=AgentCapabilities(streaming=False),
        supported_interfaces=[
            AgentInterface(url=base_url, protocol_binding="JSONRPC", protocol_version="1.0"),
        ],
        skills=[skill],
    )

    request_handler = DefaultRequestHandler(
        agent_card=agent_card,
        agent_executor=PlantOpsAgentExecutor(),
        task_store=InMemoryTaskStore(),
    )

    routes = create_agent_card_routes(agent_card) + create_jsonrpc_routes(request_handler, "/")
    app = Starlette(routes=routes)

    uvicorn.run(app, host="0.0.0.0", port=port)
