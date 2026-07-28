"""
EquipmentAgent — the brain for equipment manual diagnosis.
Zero A2A code here, on purpose to mirror policy_agent.py from the course
#Agent built using Microsoft Agent Framework (MAF)
class should be testable and usable completely on its own.
"""

import os #to read env vars
import re #for the PART_NEEDED regex 
from pathlib import Path #to build the path to the manual file
from urllib import response

from dotenv import load_dotenv #loades env vars from .env file
from agent_framework.gemini import GeminiChatClient #Gemini-specific adapter that plugs into ChatAgent

load_dotenv() #reads .env file and loads env vars into os.environ so key is available the moment GeminiChatClient is instantiated
print("Key loaded:", repr(os.getenv("GEMINI_API_KEY")))

#builds the path the manual file
MANUAL_PATH = Path(__file__).parent.parent / "data" / "equipment_manual_c12.txt"

#system prompt template for the Gemini agent, with a placeholder for the manual text
SYSTEM_PROMPT_TEMPLATE = """You are an industrial equipment diagnostic assistant.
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
    #constructor takes the path to the manual file and the model name as optional parameters
    def __init__(
        self,
        manual_path: Path = MANUAL_PATH,
        #model: str = "gemini-3.5-flash",
        #model: str = "gemini-flash-lite-latest",
        model: str = "gemini-2.0-flash",
    ):
        #reads the equipment file into memory once, so every future diagnose() call does not hit disk again
        self.manual_text = manual_path.read_text(encoding="utf-8")
       
        #create Gemini client once - Gemini connetor is created with the API key from the environment variable GEMINI_API_KEY and the model name
        #it sends messages to the Gemini model and receive responses
        self.chat_client = GeminiChatClient(
            api_key = os.getenv("GEMINI_API_KEY"),
            model = model, #The model parameter specifies which Gemini model to use for generating responses
        )

        #create the actual agent object using the Gemini client and the system prompt template, which includes the manual text
        #as_agent() is the method that creates an agent instance that can be used to run the diagnosis
        self.agent = self.chat_client.as_agent(
            name = "equipment-agent",
            instructions = SYSTEM_PROMPT_TEMPLATE.format(manual_text = self.manual_text),
        )
    #MAF agents are async by design, so the diagnose() method must be async too
    #await is used to call the agent's run() method
    async def diagnose(self, prompt: str) -> dict:
        """
        Runs a diagnosis against the manual.
        Returns: {"answer": str, "part_needed": str | None}
        """
        response = await self.agent.run(prompt) #the actual call to the Gemini model happens here - saved in the response variable
        #prompt is the user input

        #pulls the text from the response object and removes leading/trailing whitespace
        full_text = str(response).strip()

        #looks for the PART_NEEDED line in the response using a regex pattern
        part_needed = None
        match = re.search(r"PART_NEEDED:\s*(.+)", full_text)

        #if found, extracts the part name and number, and removes the PART_NEEDED line from the full_text
        #if not found, part_needed remains None and the full_text is unchanged
        if match:
            value = match.group(1).strip()

            if value.lower() != "none":
                part_needed = value
            full_text = full_text[: match.start()].strip()

        #returns a dictionary with the full answer text and the part needed (if any)
        return {
            "answer": full_text,
            "part_needed": part_needed,
        }


if __name__ == "__main__":
    import asyncio
    #since diagnose() is async - need to run it in an async context
    #so defined an async function _demo() to call it
    async def _demo():
        agent = EquipmentAgent() #creates an instance of the EquipmentAgent class

        #the prompt is a question about a fault code, which the agent will use to look up the manual and provide an answer
        result = await agent.diagnose(
            "Compressor Unit C-12 just threw fault code E45. What's wrong?"
        )

        print(result["answer"])
        print("Part needed:", result["part_needed"])

    asyncio.run(_demo()) #runs the _demo() function in an async event loop
    #which allows the async diagnose() method to be called and awaited properly