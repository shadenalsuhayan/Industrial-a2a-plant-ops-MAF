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
"""

import re
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parent.parent))

import httpx
import uvicorn
from a2a.client import A2ACardResolver, ClientConfig, ClientFactory
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.apps import A2AStarletteApplication
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import AgentCapabilities, AgentCard, AgentSkill, Message, Part, Role, TextPart
from a2a.utils import new_agent_text_message

from helpers import agent_url, setup_env
#reads .env file to know the ports of the three agents and the orchestrator itself
setup_env()


async def _call_agent(base_url: str, text: str) -> str:
    """
    Generic A2A client call: discover the Agent Card, then send a message.
    Extracts and returns the plain-text response.
    """
    async with httpx.AsyncClient() as httpx_client:
        resolver = A2ACardResolver(httpx_client=httpx_client, base_url=base_url)
        card = await resolver.get_agent_card()

        factory = ClientFactory(config=ClientConfig(streaming=False))
        client = factory.create(card)

        message = Message(
            role=Role.user,
            parts=[Part(root=TextPart(text=text))],
        )

        response_text_parts = []
        async for event in client.send_message(message):
            # event is either a Message or a (Task, update) tuple depending
            # on how the remote agent chose to respond — same branching
            # noted in the client-side lesson.
            if isinstance(event, tuple):
                task, _update = event
                if task.status and task.status.message:
                    for part in task.status.message.parts:
                        if hasattr(part.root, "text"):
                            response_text_parts.append(part.root.text)
            else:
                for part in event.parts:
                    if hasattr(part.root, "text"):
                        response_text_parts.append(part.root.text)

        return "\n".join(response_text_parts) if response_text_parts else "(no response)"


class PlantOpsAgent:
    """The orchestration logic, decoupled from A2A server plumbing so it's
    independently testable — same principle as the leaf agents."""

    def __init__(self):
        self.equipment_url = agent_url("EQUIPMENT_AGENT_PORT", "9995")
        self.maintenance_url = agent_url("MAINTENANCE_AGENT_PORT", "9994")
        self.supplier_url = agent_url("SUPPLIER_AGENT_PORT", "9993")

    async def handle_query(self, equipment_id: str, question: str) -> str:
        # 1. Always ask EquipmentAgent first — this is the diagnosis step
        #    every request needs.
        equipment_reply = await _call_agent(self.equipment_url, question)

        part_match = re.search(r"PART_NEEDED:\s*(.+)", equipment_reply)
        part_needed = None
        if part_match and part_match.group(1).strip().lower() != "none":
            part_needed = part_match.group(1).strip()
        diagnosis_text = re.sub(r"PART_NEEDED:.*", "", equipment_reply).strip()

        # 2. Extract a fault code from the question, if present, so we can
        #    ask MaintenanceHistoryAgent something meaningful.
        fault_match = re.search(r"\b(E\d{2})\b", question, re.IGNORECASE)
        fault_code = fault_match.group(1).upper() if fault_match else None

        history_reply = await _call_agent(
            self.maintenance_url,
            f"equipment_id={equipment_id}" + (f" fault_code={fault_code}" if fault_code else ""),
        )

        # 3. Only call SupplierPartsAgent if the diagnosis actually implied
        #    a part replacement — the real branching decision.
        supplier_reply = None
        if part_needed:
            part_number_match = re.search(r"\(?([A-Z]{2}-[A-Z0-9]+-\d+)\)?", part_needed)
            part_query = part_number_match.group(1) if part_number_match else part_needed
            supplier_reply = await _call_agent(self.supplier_url, part_query)

        # 4. Synthesize one final answer.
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
    """Exposes PlantOpsAgent itself as an A2A server, so any A2A-compatible
    client (a chat UI, demo_client.py, etc.) can talk to it directly without
    knowing the three agents behind it exist."""

    def __init__(self):
        self.agent = PlantOpsAgent()

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        prompt = context.get_user_input()

        equip_match = re.search(r"\b([A-Z]-\d{2})\b", prompt)
        equipment_id = equip_match.group(1) if equip_match else "C-12"

        answer = await self.agent.handle_query(equipment_id, prompt)
        await event_queue.enqueue_event(new_agent_text_message(answer))

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        pass


def build_agent_card() -> AgentCard:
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
    return AgentCard(
        name="Plant Ops Agent",
        description="Orchestrates EquipmentAgent, MaintenanceHistoryAgent, and SupplierPartsAgent to answer plant maintenance questions.",
        url=agent_url("ORCHESTRATOR_PORT", "9990") + "/",
        version="1.0.0",
        defaultInputModes=["text"],
        defaultOutputModes=["text"],
        capabilities=AgentCapabilities(streaming=False),
        skills=[skill],
    )


if __name__ == "__main__":
    request_handler = DefaultRequestHandler(
        agent_executor=PlantOpsAgentExecutor(),
        task_store=InMemoryTaskStore(),
    )
    app = A2AStarletteApplication(agent_card=build_agent_card(), http_handler=request_handler)

    import os

    port = int(os.getenv("ORCHESTRATOR_PORT", "9990"))
    uvicorn.run(app.build(), host="0.0.0.0", port=port)
