"""
Simulates a technician talking to PlantOpsAgent over A2A.
Run this AFTER all four servers (equipment, maintenance, supplier, orchestrator)
are already running in their own terminals.
"""

import asyncio

import httpx
from a2a.client import A2ACardResolver, ClientConfig, ClientFactory
from a2a.types import Message, Part, Role, TextPart

from helpers import agent_url, display_agent_card, setup_env

setup_env()


async def main():
    orchestrator_url = agent_url("ORCHESTRATOR_PORT", "9990")

    async with httpx.AsyncClient() as httpx_client:
        resolver = A2ACardResolver(httpx_client=httpx_client, base_url=orchestrator_url)
        card = await resolver.get_agent_card()
        display_agent_card(card)

        factory = ClientFactory(config=ClientConfig(streaming=False))
        client = factory.create(card)

        question = "Compressor Unit C-12 just threw fault code E45 — what's wrong, has this happened before, and can we get the part if we need it?"
        print(f"\nTechnician asks: {question}\n")

        message = Message(role=Role.user, parts=[Part(root=TextPart(text=question))])

        async for event in client.send_message(message):
            if isinstance(event, tuple):
                task, _ = event
                if task.status and task.status.message:
                    for part in task.status.message.parts:
                        if hasattr(part.root, "text"):
                            print(part.root.text)
            else:
                for part in event.parts:
                    if hasattr(part.root, "text"):
                        print(part.root.text)


if __name__ == "__main__":
    asyncio.run(main())
