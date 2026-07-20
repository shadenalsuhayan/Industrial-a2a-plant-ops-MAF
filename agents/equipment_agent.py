"""
EquipmentAgent — the "brain" for equipment manual diagnosis.
Zero A2A code here, on purpose (mirrors policy_agent.py from the course):
this class should be testable and usable completely on its own.
"""

import os
import re
from pathlib import Path

from litellm import completion

MANUAL_PATH = Path(__file__).parent.parent / "data" / "equipment_manual_c12.txt"

SYSTEM_PROMPT = """You are an industrial equipment diagnostic assistant.
You answer ONLY using the equipment manual excerpt provided below. If the
manual doesn't cover something, say so plainly instead of guessing.

After your explanation, on its own final line, output exactly one of:
PART_NEEDED: <part name and part number>
PART_NEEDED: none

Only output a part name if the manual's recommended action clearly calls for
replacing a specific part to resolve the fault.

MANUAL EXCERPT:
{manual_text}
"""


class EquipmentAgent:
    """Answers questions grounded in the equipment manual, and flags whether
    the diagnosis implies a specific replacement part is needed."""

    def __init__(self, manual_path: Path = MANUAL_PATH, model: str = "gemini/gemini-2.0-flash"):
        self.manual_text = manual_path.read_text()
        self.model = model

    def diagnose(self, prompt: str) -> dict:
        """
        Runs a diagnosis against the manual.
        Returns: {"answer": str, "part_needed": str | None}
        """
        response = completion(
            model=self.model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT.format(manual_text=self.manual_text)},
                {"role": "user", "content": prompt},
            ],
        )
        full_text = response["choices"][0]["message"]["content"]

        part_needed = None
        match = re.search(r"PART_NEEDED:\s*(.+)", full_text)
        if match:
            value = match.group(1).strip()
            if value.lower() != "none":
                part_needed = value
            # strip the marker line out of the human-facing answer
            full_text = full_text[: match.start()].strip()

        return {"answer": full_text, "part_needed": part_needed}


if __name__ == "__main__":
    # quick standalone sanity check, no A2A involved
    agent = EquipmentAgent()
    result = agent.diagnose("Compressor Unit C-12 just threw fault code E45. What's wrong?")
    print(result["answer"])
    print("Part needed:", result["part_needed"])
