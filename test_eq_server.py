import asyncio
from agent_framework.a2a import A2AAgent

async def main():
    async with A2AAgent(url="http://localhost:9995/") as agent:
        response = await agent.run("Compressor Unit C-12 just threw fault code E45. What's wrong?")
        for m in response.messages:
            print("role:", getattr(m, "role", None))
            print("text:", getattr(m, "text", None))
            print("contents:", getattr(m, "contents", None))
            print("full dir:", dir(m))

asyncio.run(main())