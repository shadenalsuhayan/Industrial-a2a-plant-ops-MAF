"""
MaintenanceHistoryAgent — the brain for machine service history
MAF ChatAgent with genuinely different job than EquipmentAgent, instead of
diagnosing the fault against the manual, this agent resaon ACROSS multiple
past incidents (maintenance logs) for the same machine and flags whether a
pattern (for example recurrence) suggests escalation is needed - noy just
reporting the most recent occurrenc
"""

import os
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from agent_framework.gemini import GeminiChatClient

load_dotenv()

LOGS_PATH = Path(__file__).parent.parent / "data" / "maintenance_logs.csv"

SYSTEM_PROMPT = """You are a plant reliability analyst. You are given a
machine's past maintenance incidents as structured data. Your job is to spot
PATTERNS across these incidents — not just report the most recent one.

Specifically:
- If the same fault code has occurred 2+ times, call this out as a recurring
  issue and recommend escalation (e.g. deeper root-cause inspection) instead
  of just repeating the same fix.
- If this is the first occurrence, say so plainly — no pattern to report yet.
- Be concise: 2-4 sentences.
"""

class MaintenanceHistoryAgent:
    """Looks up a machine's maintenance history and reason about patterns
    across incidents, optionally filtered to a fault code."""

    def __init__(
        self,
        logs_path: Path = LOGS_PATH,
        model: str = "gemini-3.5-flash",
    ):
        
        self.logs = pd.read_csv(logs_path)

        self.chat_client = GeminiChatClient(
            api_key=os.getenv("GEMINI_API_KEY"),
            model=model,
        )

        self.agent = self.chat_client.as_agent(
            name="maintenance-history-agent",
            instructions=SYSTEM_PROMPT,
        )

    async def get_history(self, equipment_id: str, fault_code: str | None = None) -> dict:
        rows = self.logs[self.logs["equipment_id"] == equipment_id]
        filtered = rows[rows["fault_code"] == fault_code] if fault_code else rows

        if filtered.empty:
            summary = (
                f"No prior record of fault code {fault_code} for equipment {equipment_id}."
                if fault_code
                else f"No maintenance history found for equipment {equipment_id}."
            )
            return {"summary": summary, "occurrences": 0, "last_service_date": None}

        occurrences = len(filtered)
        sorted_rows = filtered.sort_values("date")
        last_row = sorted_rows.iloc[-1]

        incident_lines = "\n".join(
            f"- {r['date']}: fault {r['fault_code']} — \"{r['description']}\", "
            f"resolved by: {r['resolution']} ({r['technician']})"
            for _, r in sorted_rows.iterrows()
        )

        prompt = (
            f"Equipment: {equipment_id}"
            + (f", filtered to fault code {fault_code}" if fault_code else "")
            + f"\nTotal past incidents: {occurrences}\n\nIncidents (oldest to newest):\n{incident_lines}"
        )

        response = await self.agent.run(prompt)
        summary = str(response).strip()

        return {
            "summary": summary,
            "occurrences": occurrences,
            "last_service_date": str(last_row["date"]),
        }


if __name__ == "__main__":
    import asyncio

    async def _demo():
        agent = MaintenanceHistoryAgent()
        result = await agent.get_history("C-12", "E45")
        print(result["summary"])
        print("Occurrences:", result["occurrences"])

    asyncio.run(_demo())
