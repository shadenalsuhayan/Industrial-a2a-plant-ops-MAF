"""
Wraps MaintenanceHistoryAgent in the A2A protocol and serves it over HTTP.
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

from agents.maintenance_history_agent import MaintenanceHistoryAgent
from helpers import agent_url, setup_env

setup_env()

QUERY_PATTERN = re.compile(r"equipment_id=(\S+)(?:\s+fault_code=(\S+))?")


class MaintenanceHistoryAgentExecutor(AgentExecutor):
    def __init__(self):
        self.agent = MaintenanceHistoryAgent()

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        prompt = context.get_user_input()
        match = QUERY_PATTERN.search(prompt)
        if not match:
            await event_queue.enqueue_event(
                new_text_message(
                    "Could not parse request. Expected format: "
                    "'equipment_id=<id> fault_code=<code>' (fault_code optional)."
                )
            )
            return

        equipment_id, fault_code = match.group(1), match.group(2)
        result = await self.agent.get_history(
            equipment_id,
            fault_code,
        )
        await event_queue.enqueue_event(new_text_message(result["summary"]))

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        pass


if __name__ == "__main__":
    port = int(os.getenv("MAINTENANCE_AGENT_PORT", "9994"))
    base_url = agent_url("MAINTENANCE_AGENT_PORT", "9994") + "/"

    skill = AgentSkill(
        id="get_maintenance_history",
        name="Get Maintenance History",
        description="Looks up a piece of equipment's prior maintenance history, optionally filtered by fault code.",
        tags=["industrial", "maintenance", "history"],
        examples=["equipment_id=C-12 fault_code=E45"],
    )

    agent_card = AgentCard(
        name="Maintenance History Agent",
        description="Looks up prior maintenance history for a piece of equipment from service logs.",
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
        agent_executor=MaintenanceHistoryAgentExecutor(),
        task_store=InMemoryTaskStore(),
    )

    routes = create_agent_card_routes(agent_card) + create_jsonrpc_routes(request_handler, "/")
    app = Starlette(routes=routes)

    uvicorn.run(app, host="0.0.0.0", port=port)