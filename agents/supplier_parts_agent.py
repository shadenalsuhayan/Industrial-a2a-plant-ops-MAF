"""
SupplierPartsAgent — the "brain" for parts availability lookup.
Only ever gets called when a diagnosis actually implies a replacement part —
this is what gives the orchestrator a real branching decision to make.
"""

from pathlib import Path

import pandas as pd

INVENTORY_PATH = Path(__file__).parent.parent / "data" / "supplier_inventory.csv"


class SupplierPartsAgent:
    """Checks stock, lead time, and vendor for a given part."""

    def __init__(self, inventory_path: Path = INVENTORY_PATH):
        self.inventory = pd.read_csv(inventory_path)

    def check_part(self, part_query: str) -> dict:
        """
        part_query can be a part number (e.g. 'NT-CFB-045') or loosely match
        a part name (e.g. 'cooling fan belt').
        """
        # Search the inventory for a matching part.
        # A match is found if either:
        # 1. the part number exactly matches the user's query, OR
        # 2. the part name contains the user's query (case-insensitive).
        matches = self.inventory[
            self.inventory["part_number"].str.lower().isin([part_query.lower()])
            | self.inventory["part_name"].str.lower().str.contains(part_query.lower(), regex=False)
        ]

        if matches.empty:
            return {"found": False, "summary": f"No supplier record found for '{part_query}'."}
        # takes the first row 
        row = matches.iloc[0]
        #number of items in stock 
        in_stock = int(row["in_stock_qty"]) > 0
        summary = (
            f"{row['part_name']} ({row['part_number']}) — "
            + (f"{int(row['in_stock_qty'])} in stock" if in_stock else "OUT OF STOCK")
            + f", lead time {row['lead_time_days']} day(s) from {row['vendor']}, "
            f"${row['unit_cost_usd']:.2f}/unit."
        )
        return {
            "found": True,
            "in_stock": in_stock,
            "lead_time_days": int(row["lead_time_days"]),
            "vendor": row["vendor"],
            "summary": summary,
        }


if __name__ == "__main__":
    agent = SupplierPartsAgent()
    print(agent.check_part("NT-CFB-045")["summary"])
