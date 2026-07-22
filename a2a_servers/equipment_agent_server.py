"""
Wraps EquipmentAgent in the A2A protocol and serves it over HTTP.
Rewritten for a2a-sdk 1.0.3+, which replaced the old A2AStarletteApplication
class with separate route builders you mount onto a plain Starlette app.
"""

import os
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

from agents.equipment_agent import EquipmentAgent
from helpers import agent_url, setup_env

setup_env()


class EquipmentAgentExecutor(AgentExecutor):
    def __init__(self):
        self.agent = EquipmentAgent()

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        prompt = context.get_user_input()
        result = self.agent.diagnose(prompt)
        reply_text = result["answer"] + f"\n\nPART_NEEDED: {result['part_needed'] or 'none'}"
        await event_queue.enqueue_event(new_text_message(reply_text))

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        pass


if __name__ == "__main__":
    port = int(os.getenv("EQUIPMENT_AGENT_PORT", "9995"))
    base_url = agent_url("EQUIPMENT_AGENT_PORT", "9995") + "/"

    skill = AgentSkill(
        id="diagnose_fault",
        name="Diagnose Equipment Fault",
        description="Diagnoses an industrial equipment fault code against the official manual.",
        tags=["industrial", "equipment", "diagnostics"],
        examples=["Compressor C-12 threw fault code E45, what's wrong?"],
    )

    agent_card = AgentCard(
        name="Equipment Agent",
        description="Diagnoses equipment faults using the official manual for Compressor Unit C-12.",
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
        agent_executor=EquipmentAgentExecutor(),
        task_store=InMemoryTaskStore(),
    )

    routes = create_agent_card_routes(agent_card) + create_jsonrpc_routes(request_handler, "/")
    app = Starlette(routes=routes)

    uvicorn.run(app, host="0.0.0.0", port=port)