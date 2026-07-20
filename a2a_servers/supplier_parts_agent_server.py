"""
Wraps SupplierPartsAgent in the A2A protocol and serves it over HTTP.
"""

import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parent.parent))

import uvicorn
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.apps import A2AStarletteApplication
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import AgentCapabilities, AgentCard, AgentSkill
from a2a.utils import new_agent_text_message

from agents.supplier_parts_agent import SupplierPartsAgent
from helpers import agent_url, setup_env

setup_env()


class SupplierPartsAgentExecutor(AgentExecutor):
    def __init__(self):
        self.agent = SupplierPartsAgent()

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        part_query = context.get_user_input().strip()
        result = self.agent.check_part(part_query)
        await event_queue.enqueue_event(new_agent_text_message(result["summary"]))

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        pass


def build_agent_card() -> AgentCard:
    skill = AgentSkill(
        id="check_part_availability",
        name="Check Part Availability",
        description="Checks stock, lead time, and vendor for a given industrial replacement part.",
        tags=["industrial", "supplier", "inventory"],
        examples=["NT-CFB-045", "cooling fan belt"],
    )
    return AgentCard(
        name="Supplier Parts Agent",
        description="Checks replacement part availability, lead time, and vendor from supplier inventory.",
        url=agent_url("SUPPLIER_AGENT_PORT", "9993") + "/",
        version="1.0.0",
        defaultInputModes=["text"],
        defaultOutputModes=["text"],
        capabilities=AgentCapabilities(streaming=False),
        skills=[skill],
    )


if __name__ == "__main__":
    request_handler = DefaultRequestHandler(
        agent_executor=SupplierPartsAgentExecutor(),
        task_store=InMemoryTaskStore(),
    )
    app = A2AStarletteApplication(agent_card=build_agent_card(), http_handler=request_handler)

    import os

    port = int(os.getenv("SUPPLIER_AGENT_PORT", "9993"))
    uvicorn.run(app.build(), host="0.0.0.0", port=port)
