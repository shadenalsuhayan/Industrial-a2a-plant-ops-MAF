"""
Simulates a technician talking to PlantOpsAgent over A2A.
Run this AFTER all four servers (equipment, maintenance, supplier, orchestrator)
are already running in their own terminals.
"""

import asyncio

import httpx
from a2a.client import A2ACardResolver, ClientConfig, create_client
from a2a.helpers import new_text_message
from a2a.types.a2a_pb2 import Role, SendMessageRequest

from helpers import agent_url, display_agent_card, setup_env

setup_env()


def extract_text(chunk) -> list[str]:
    texts = []
    if chunk.HasField("task"):
        task = chunk.task
        if task.HasField("status") and task.status.HasField("message"):
            texts += [p.text for p in task.status.message.parts if p.text]
        for artifact in task.artifacts:
            texts += [p.text for p in artifact.parts if p.text]
    elif chunk.HasField("message"):
        texts += [p.text for p in chunk.message.parts if p.text]
    elif chunk.HasField("status_update"):
        su = chunk.status_update
        if su.status.HasField("message"):
            texts += [p.text for p in su.status.message.parts if p.text]
    elif chunk.HasField("artifact_update"):
        texts += [p.text for p in chunk.artifact_update.artifact.parts if p.text]
    return texts


async def main():
    orchestrator_url = agent_url("ORCHESTRATOR_PORT", "9990")

    async with httpx.AsyncClient(timeout=60) as httpx_client:
        resolver = A2ACardResolver(httpx_client=httpx_client, base_url=orchestrator_url)
        card = await resolver.get_agent_card()
        display_agent_card(card)

        client = await create_client(
            agent=card,
            client_config=ClientConfig(streaming=False, httpx_client=httpx.AsyncClient(timeout=60)),
        )

        question = "Compressor Unit C-12 just threw fault code E45 — what's wrong, has this happened before, and can we get the part if we need it?"
        print(f"\nTechnician asks: {question}\n")

        message = new_text_message(question, role=Role.ROLE_USER)
        request = SendMessageRequest(message=message)

        async for chunk in client.send_message(request):
            for text in extract_text(chunk):
                print(text)


if __name__ == "__main__":
    asyncio.run(main())