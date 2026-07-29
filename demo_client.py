"""
Simulates a technician talking to PlantOpsAgent over A2A.
Run this AFTER equipment_agent_server, maintenance_history_agent_server, and
orchestrator/plant_ops_agent are already running in their own terminals.

Rewritten to use MAF's A2AAgent as the client, replacing the original's
manual A2ACardResolver + create_client + SendMessageRequest + extract_text().
"""

import asyncio

from agent_framework.a2a import A2AAgent

from helpers import agent_url, setup_env

setup_env()


async def main():
    orchestrator_url = agent_url("ORCHESTRATOR_PORT", "9990")

    question = (
        "Compressor Unit C-12 just threw fault code E45 — what's wrong, "
        "has this happened before, and can we get the part if we need it?"
    )
    print(f"\nTechnician asks: {question}\n")

    async with A2AAgent(url=orchestrator_url) as agent:
        response = await agent.run(question)
        print(str(response))


if __name__ == "__main__":
    asyncio.run(main())


# Terminal 1
#python -m a2a_servers.equipment_agent_server

# Terminal 2
#python -m a2a_servers.maintenance_history_agent_server

# Terminal 3
#python -m orchestrator.plant_ops_agent

# Terminal 4
#python demo_client.py