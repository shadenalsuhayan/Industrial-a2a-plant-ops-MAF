"""
Shared utilities used across agents, servers, and the orchestrator.
Mirrors the role of helpers.py in the course project.
"""

import os
from dotenv import load_dotenv


def setup_env():
    """
    Loads .env and patches asyncio so async A2A code can run smoothly
    inside notebooks or nested event-loop contexts. Call this first,
    at the top of every entrypoint (agent servers, orchestrator, demo client).
    """
    load_dotenv()
    try:
        import nest_asyncio
        nest_asyncio.apply()
    except ImportError:
        pass


def agent_url(port_env_var: str, default_port: str) -> str:
    """
    Builds an agent's base URL from AGENT_HOST + a given port env var,
    e.g. agent_url("EQUIPMENT_AGENT_PORT", "9995") -> "http://localhost:9995"
    """
    host = os.getenv("AGENT_HOST", "localhost")
    port = os.getenv(port_env_var, default_port)
    return f"http://{host}:{port}"


def esc(text: str) -> str:
    """Escapes pipe characters so agent-provided text is safe to drop into a
    Markdown table (agent-provided text should always be treated as untrusted
    input, even in a demo project)."""
    return str(text).replace("|", "\\|")


def display_agent_card(card) -> None:
    """Pretty-prints an AgentCard as a small Markdown-style table."""
    print(f"### {esc(card.name)}")
    print(f"- description: {esc(card.description)}")
    for iface in card.supported_interfaces:
        print(f"- interface: {iface.url} ({iface.protocol_binding})")
    print(f"- version: {card.version}")
    skills = getattr(card, "skills", []) or []
    if skills:
        print("- skills:")
        for s in skills:
            print(f"  - {esc(s.name)}: {esc(s.description)}")
