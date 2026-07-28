"""
Wraps EquipmentAgent in the A2A protocol and serves it over HTTP.
Using MAF's A2AExecutor - replaces the hand-written AgentExecutor/execute() method in original version of this file
with MAF's pre-built adapter
"""

import os
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parent.parent))

import uvicorn
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill
from agent_framework.a2a import A2AExecutor
from starlette.applications import Starlette

from agents.equipment_agent import EquipmentAgent
from helpers import agent_url, setup_env

setup_env()

if __name__ == "__main__":
    port = int(os.getenv("EQUIPMENT_AGENT_PORT", "9995"))
    base_url = agent_url("EQUIPMENT_AGENT_PORT", "9995") + "/"

    equipment_agent = EquipmentAgent()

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

    
    executor = A2AExecutor(agent=equipment_agent.agent)

    request_handler = DefaultRequestHandler(
        agent_card=agent_card,
        agent_executor=executor,
        task_store=InMemoryTaskStore(),
    )

    routes = create_agent_card_routes(agent_card) + create_jsonrpc_routes(request_handler, "/")
    app = Starlette(routes=routes)

    uvicorn.run(app, host="0.0.0.0", port=port)