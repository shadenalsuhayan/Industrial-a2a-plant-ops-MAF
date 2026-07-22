"""
Wraps SupplierPartsAgent in the A2A protocol and serves it over HTTP.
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

from agents.supplier_parts_agent import SupplierPartsAgent
from helpers import agent_url, setup_env

setup_env()


class SupplierPartsAgentExecutor(AgentExecutor):
    def __init__(self):
        self.agent = SupplierPartsAgent()

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        part_query = context.get_user_input().strip()
        result = self.agent.check_part(part_query)
        await event_queue.enqueue_event(new_text_message(result["summary"]))

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        pass


if __name__ == "__main__":
    port = int(os.getenv("SUPPLIER_AGENT_PORT", "9993"))
    base_url = agent_url("SUPPLIER_AGENT_PORT", "9993") + "/"

    skill = AgentSkill(
        id="check_part_availability",
        name="Check Part Availability",
        description="Checks stock, lead time, and vendor for a given industrial replacement part.",
        tags=["industrial", "supplier", "inventory"],
        examples=["NT-CFB-045", "cooling fan belt"],
    )

    agent_card = AgentCard(
        name="Supplier Parts Agent",
        description="Checks replacement part availability, lead time, and vendor from supplier inventory.",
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
        agent_executor=SupplierPartsAgentExecutor(),
        task_store=InMemoryTaskStore(),
    )

    routes = create_agent_card_routes(agent_card) + create_jsonrpc_routes(request_handler, "/")
    app = Starlette(routes=routes)

    uvicorn.run(app, host="0.0.0.0", port=port)