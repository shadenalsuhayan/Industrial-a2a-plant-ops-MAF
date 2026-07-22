"""
MaintenanceHistoryAgent — the "brain" for this-machine service history.
Deliberately a different data shape than EquipmentAgent (structured CSV logs
instead of free-text manual) to practice A2A with non-PDF-grounded agents.
"""

from pathlib import Path

import pandas as pd

LOGS_PATH = Path(__file__).parent.parent / "data" / "maintenance_logs.csv"


class MaintenanceHistoryAgent:
    """Looks up a specific machine's maintenance history, optionally filtered
    to a fault code."""

    def __init__(self, logs_path: Path = LOGS_PATH):
        self.logs = pd.read_csv(logs_path)

    def get_history(self, equipment_id: str, fault_code: str | None = None) -> dict:
        # to get all rows = equipment_id, and optionally filter to a specific fault code
        rows = self.logs[self.logs["equipment_id"] == equipment_id]
        if fault_code:
            filtered = rows[rows["fault_code"] == fault_code]
        else:
            filtered = rows

        if filtered.empty:
            summary = (
                f"No prior record of fault code {fault_code} for {equipment_id}."
                if fault_code
                else f"No maintenance history found for {equipment_id}."
            )
            return {"summary": summary, "occurrences": 0, "last_service_date": None}

        occurrences = len(filtered)
        # order by date and get the last row (most recent)
        last_row = filtered.sort_values("date").iloc[-1]
        summary = (
            f"{equipment_id} has {occurrences} prior occurrence(s)"
            + (f" of {fault_code}" if fault_code else "")
            + f". Most recent: {last_row['date']} — \"{last_row['description']}\", "
            f"resolved by: {last_row['resolution']} ({last_row['technician']})."
        )
        return {
            "summary": summary,
            "occurrences": int(occurrences),
            "last_service_date": str(last_row["date"]),
        }


if __name__ == "__main__":
    agent = MaintenanceHistoryAgent()
    print(agent.get_history("C-12", "E45")["summary"])
