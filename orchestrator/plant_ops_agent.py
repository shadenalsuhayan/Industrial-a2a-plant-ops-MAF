"""
PlantOpsAgent — the orchestrator.

Three roles at once:
  (a) A2A SERVER — technicians (or demo_client.py) call it directly.
  (b) A2A CLIENT — internally calls EquipmentAgent and MaintenanceHistoryAgent
      over the network, via MAF's A2AAgent.
  (c) A tool-using ChatAgent — check_part_availability is attached as a
      local tool; the LLM itself decides whether the diagnosis implies a
      part is needed and calls the tool accordingly (not a Python if-statement).
"""

import os
import re
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parent.parent))

import uvicorn
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill
from a2a.helpers import new_text_message
from starlette.applications import Starlette

from agent_framework import Agent
from agent_framework.a2a import A2AAgent
from agent_framework.gemini import GeminiChatClient
from dotenv import load_dotenv

from agents.supplier_parts_tool import check_part_availability
from helpers import agent_url, setup_env

setup_env()
load_dotenv()

ORCHESTRATOR_SYSTEM_PROMPT = """You are the Plant Ops orchestrator. You are
given a technician's question, an Equipment Agent's diagnosis, and a
Maintenance History Agent's analysis. Your job:

1. If the diagnosis clearly calls for a specific replacement part, call the
   check_part_availability tool with that part's name or number BEFORE
   writing your final answer.
2. Write your final answer using EXACTLY this format, so it can be parsed
   by a dashboard:

**Diagnosis (Equipment Agent):**
<diagnosis text>

**Maintenance history:**
<history text>

**Part availability:**
<tool result, or "Not needed — diagnosis did not call for a part replacement.">
"""

class PlantOpsAgent:
    """Orchestration logic, decoupled from A2A server plumbing."""

    def __init__(self, model: str = "gemini-3.5-flash"):
        self.equipment_url = agent_url("EQUIPMENT_AGENT_PORT", "9995")
        self.maintenance_url = agent_url("MAINTENANCE_AGENT_PORT", "9994")

        self.chat_client = GeminiChatClient(
            api_key=os.getenv("GEMINI_API_KEY"),
            model=model,
        )
        self.agent = Agent(
            client=self.chat_client,
            name="plant-ops-agent",
            instructions=ORCHESTRATOR_SYSTEM_PROMPT,
            tools=[check_part_availability],
        )

    async def handle_query(self, equipment_id: str, question: str) -> str:
        async with A2AAgent(url=self.equipment_url) as equipment_agent:
            equipment_reply = await equipment_agent.run(question)
        equipment_text = str(equipment_reply)

        fault_match = re.search(r"\b(E\d{2})\b", question, re.IGNORECASE)
        fault_code = fault_match.group(1).upper() if fault_match else None

        history_query = f"equipment_id={equipment_id}" + (
            f" fault_code={fault_code}" if fault_code else ""
        )
        async with A2AAgent(url=self.maintenance_url) as maintenance_agent:
            history_reply = await maintenance_agent.run(history_query)
        history_text = str(history_reply)

        combined_prompt = (
            f"Technician question: {question}\n\n"
            f"Equipment Agent diagnosis:\n{equipment_text}\n\n"
            f"Maintenance History Agent analysis:\n{history_text}"
        )

        response = await self.agent.run(combined_prompt)
        return str(response)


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
            "maintenance history, and parts availability across specialist agents/tools."
        ),
        tags=["industrial", "orchestrator", "plant-ops"],
        examples=["Compressor Unit C-12 just threw fault code E45, what's going on?"],
    )

    agent_card = AgentCard(
        name="Plant Ops Agent",
        description="Orchestrates EquipmentAgent, MaintenanceHistoryAgent, and a supplier-check tool to answer plant maintenance questions.",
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