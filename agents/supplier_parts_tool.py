"""
check_part_availability - a MAF tool function , NOT an agent

It was originally SupplierPartsAgent - that's why it is located in agents/ however per MAD's own guidance it is
now a plain function that gets attached to the orchestrator's tools=[]
"""

from pathlib import Path
from typing import Annotated #to attach extra metadata to function parameters
#such as descriptions

import pandas as pd
from pydantic import Field #Field is how to attach that desription

#path to the supplier inventory CSV file, which contains part numbers, names, stock quantities, lead times, vendors, and unit costs
INVENTORY_PATH = Path(__file__).parent.parent / "data" / "supplier_inventory.csv"
_inventory = pd.read_csv(INVENTORY_PATH)  #reads the CSV file into a pandas DataFrame

def check_part_availability(
        part_query: Annotated[
        str,
        Field(description="A part number (e.g. 'NT-CFB-045') or a loose part name (e.g. 'cooling fan belt') to look up."),
        ],
) -> str: #MAF reads the parameter type (str) and its Field(description) - becomes the tool's input scheme 
    """Checks stock quantity, lead time, and vendor for a given industrial replacement part in the supplier inventory."""
    #Docstring is used by MAF to generate the tool's description in the orchestrator
    
    #searches the inventory DataFrame for rows where the part number matches exactly (case-insensitive) or the part name contains the query string (case-insensitive)
    matches = _inventory[
        _inventory["part_number"].str.lower().isin([part_query.lower()])
        | _inventory["part_name"].str.lower().str.contains(part_query.lower(), regex=False)
    ]

    if matches.empty:
        return f"No supplier record found for '{part_query}'."

    #summarizes the first matching row's part name, number, stock quantity, lead time, vendor, and unit cost into a human-readable string
    row = matches.iloc[0]
    in_stock = int(row["in_stock_qty"]) > 0
    return (
        f"{row['part_name']} ({row['part_number']}) — "
        + (f"{int(row['in_stock_qty'])} in stock" if in_stock else "OUT OF STOCK")
        + f", lead time {row['lead_time_days']} day(s) from {row['vendor']}, "
        f"${row['unit_cost_usd']:.2f}/unit."
    )

if __name__ == "__main__":
    print(check_part_availability("NT-CFB-045"))