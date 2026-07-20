"""
Wraps EquipmentAgent in the A2A protocol and serves it over HTTP.
Same shape as a2a_policy_agent.py from the course: an AgentExecutor bridges
the generic A2A machinery (handled by the SDK) to the plain-Python brain.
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

from agents.equipment_agent import EquipmentAgent
from helpers import agent_url, setup_env

setup_env()


class EquipmentAgentExecutor(AgentExecutor):
    """Bridge between A2A protocol machinery and EquipmentAgent's diagnose()."""

    def __init__(self):
        self.agent = EquipmentAgent()

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        prompt = context.get_user_input()
        result = self.agent.diagnose(prompt)

        # Encode the part-needed signal inline so a calling agent (the
        # orchestrator) can parse it out of the plain-text A2A response
        # without needing a custom schema.
        reply_text = result["answer"]
        reply_text += f"\n\nPART_NEEDED: {result['part_needed'] or 'none'}"

        await event_queue.enqueue_event(new_agent_text_message(reply_text))

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        # Synchronous request/response only — nothing long-running to cancel.
        pass


def build_agent_card() -> AgentCard:
    skill = AgentSkill(
        id="diagnose_fault",
        name="Diagnose Equipment Fault",
        description="Diagnoses an industrial equipment fault code against the official manual.",
        tags=["industrial", "equipment", "diagnostics"],
        examples=["Compressor C-12 threw fault code E45, what's wrong?"],
    )
    return AgentCard(
        name="Equipment Agent",
        description="Diagnoses equipment faults using the official manual for Compressor Unit C-12.",
        url=agent_url("EQUIPMENT_AGENT_PORT", "9995") + "/",
        version="1.0.0",
        defaultInputModes=["text"],
        defaultOutputModes=["text"],
        capabilities=AgentCapabilities(streaming=False),
        skills=[skill],
    )


if __name__ == "__main__":
    request_handler = DefaultRequestHandler(
        agent_executor=EquipmentAgentExecutor(),
        task_store=InMemoryTaskStore(),
    )
    app = A2AStarletteApplication(agent_card=build_agent_card(), http_handler=request_handler)

    import os

    port = int(os.getenv("EQUIPMENT_AGENT_PORT", "9995"))
    uvicorn.run(app.build(), host="0.0.0.0", port=port)
