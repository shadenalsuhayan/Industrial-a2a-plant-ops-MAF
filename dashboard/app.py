"""
Plant Ops A2A — Streamlit dashboard.

Design decision: the dashboard talks ONLY to the orchestrator
(Plant Ops Agent), never directly to EquipmentAgent / MaintenanceHistoryAgent
/ SupplierPartsAgent. It's just another A2A client sitting in front of the
same entry point demo_client.py uses — this keeps the "call Supplier only if
a part is needed" branching logic living in exactly one place (the
orchestrator), not duplicated in the UI.

Rewritten for a2a-sdk 1.0.3+: create_client + new_text_message +
protobuf Role/SendMessageRequest, same as demo_client.py and the orchestrator.

Run with:
    streamlit run dashboard/app.py
(after the four agent servers are already running in their own terminals)
"""

import asyncio
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parent.parent))

import httpx
import streamlit as st
from a2a.client import A2ACardResolver, ClientConfig, create_client
from a2a.helpers import new_text_message
from a2a.types.a2a_pb2 import Role, SendMessageRequest

from helpers import agent_url, setup_env

setup_env()

st.set_page_config(page_title="Plant Ops A2A Dashboard", page_icon="\U0001F3ED", layout="wide")

AGENTS = {
    "Equipment Agent": agent_url("EQUIPMENT_AGENT_PORT", "9995"),
    "Maintenance History Agent": agent_url("MAINTENANCE_AGENT_PORT", "9994"),
    "Supplier Parts Agent": agent_url("SUPPLIER_AGENT_PORT", "9993"),
    "Plant Ops Agent (orchestrator)": agent_url("ORCHESTRATOR_PORT", "9990"),
}


def extract_text(chunk) -> list[str]:
    """Pulls plain text out of whatever kind of chunk send_message() yields
    (a Task, a Message, a status update, or an artifact update)."""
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


async def check_status(url: str) -> tuple[bool, str]:
    """Pings an agent's Agent Card to check it's alive and reachable."""
    try:
        async with httpx.AsyncClient(timeout=3) as httpx_client:
            resolver = A2ACardResolver(httpx_client=httpx_client, base_url=url)
            card = await resolver.get_agent_card()
            return True, card.description
    except Exception as e:
        return False, str(e)


async def ask_orchestrator(question: str) -> str:
    """Sends the technician's question to the orchestrator over A2A and
    returns its plain-text reply. Same pattern as demo_client.py."""
    orchestrator_url = AGENTS["Plant Ops Agent (orchestrator)"]
    async with httpx.AsyncClient(timeout=60) as httpx_client:
        resolver = A2ACardResolver(httpx_client=httpx_client, base_url=orchestrator_url)
        card = await resolver.get_agent_card()

        client = await create_client(
            agent=card,
            client_config=ClientConfig(streaming=False, httpx_client=httpx.AsyncClient(timeout=60)),
        )

        message = new_text_message(question, role=Role.ROLE_USER)
        request = SendMessageRequest(message=message)

        collected = []
        async for chunk in client.send_message(request):
            collected += extract_text(chunk)

        return "\n".join(collected) if collected else "(no response)"


def parse_sections(answer: str) -> dict:
    """Splits the orchestrator's '**Heading:**\\ntext' reply into a dict of
    heading -> body, so the dashboard can show each part in its own panel."""
    sections: dict[str, list[str]] = {}
    current_key = None
    for line in answer.splitlines():
        stripped = line.strip()
        if stripped.startswith("**") and ":**" in stripped:
            current_key = stripped.split(":**")[0].strip("* ").strip()
            sections[current_key] = []
        elif current_key is not None:
            sections[current_key].append(line)
    return {k: "\n".join(v).strip() for k, v in sections.items()}


# ---------------- Sidebar: live agent network status ----------------
st.sidebar.title("Agent network")
st.sidebar.caption("Status pulled live from each agent's Agent Card.")

for name, url in AGENTS.items():
    online, detail = asyncio.run(check_status(url))
    icon = "\U0001F7E2" if online else "\U0001F534"
    st.sidebar.markdown(f"{icon} **{name}**")
    st.sidebar.caption(detail if online else f"unreachable — {detail[:80]}")

st.sidebar.divider()
st.sidebar.caption(
    "This dashboard talks only to the orchestrator. "
    "It never calls the three specialist agents directly."
)

# ---------------- Main panel ----------------
st.title("Plant Ops A2A Dashboard")
st.caption("Technician-facing view of the multi-agent maintenance assistant.")

equipment_id = st.selectbox("Equipment", ["C-12", "C-07"], index=0)
question = st.text_area(
    "Describe the issue",
    value=(
        f"Compressor Unit {equipment_id} just threw fault code E45 — what's wrong, "
        "has this happened before, and can we get the part if we need it?"
    ),
    height=100,
)

if st.button("Ask Plant Ops Agent", type="primary"):
    with st.spinner("Orchestrator is diagnosing, checking history, and checking parts..."):
        try:
            answer = asyncio.run(ask_orchestrator(question))
        except Exception as e:
            st.error(f"Could not reach the orchestrator: {e}")
            answer = None

    if answer:
        sections = parse_sections(answer)

        col1, col2, col3 = st.columns(3)
        with col1:
            st.subheader("Diagnosis")
            st.write(sections.get("Diagnosis (Equipment Agent)", "—"))
        with col2:
            st.subheader("Maintenance history")
            st.write(sections.get("Maintenance history", "—"))
        with col3:
            part_key = next((k for k in sections if k.startswith("Part availability")), None)
            part_section = sections.get(part_key, "—") if part_key else "—"
            st.subheader("Part availability")
            if "Not needed" in part_section:
                st.info(part_section)
            else:
                st.warning(part_section)

        with st.expander("Raw orchestrator response"):
            st.text(answer)