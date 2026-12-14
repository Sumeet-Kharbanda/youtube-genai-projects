"""A job-search agent in plain Python: Claude + tools + a loop. No framework.

Run:
    python agent.py                 # real Claude (needs ANTHROPIC_API_KEY in .env)
    python agent.py --mock          # scripted rehearsal, no API calls
    python agent.py "Find remote GenAI roles for me"
"""
import json
import os
import sys

from dotenv import load_dotenv

from tools import RESUME_TEXT, TOOL_SCHEMAS, TOOLS, load_memory

load_dotenv()  # reads .env in this folder, so the key never lives in your shell profile

MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")

# Colours for a readable trace on screen
BLUE, GREEN, YELLOW, RED, GREY, END = "\033[94m", "\033[92m", "\033[93m", "\033[91m", "\033[90m", "\033[0m"


# %% Client: real Claude, Claude on Amazon Bedrock, or the offline mock
def get_client(mock: bool = False):
    if mock or os.getenv("MOCK") == "1":
        from mock_llm import MockClaude
        return MockClaude()
    import anthropic
    if os.getenv("PROVIDER") == "bedrock":
        # Uses your AWS credentials; set CLAUDE_MODEL to the Bedrock model id from the Bedrock console.
        return anthropic.AnthropicBedrock(aws_region=os.getenv("AWS_REGION", "us-east-1"))
    return anthropic.Anthropic()  # reads ANTHROPIC_API_KEY


# %% System prompt
SYSTEM_PROMPT = """You are a job-search agent working for one candidate.
Use the tools to investigate before answering. Never invent job ids or scores.

Process:
1. Search the job board with broad keywords that fit the candidate's resume.
2. Call score_match on every promising job (up to 8). You may call several tools at once.
3. Save a shortlist of the best 5, best first, with save_shortlist.
4. Reply with a short ranked list: title, company, score, and the 1-2 skills to learn for each.

If the user states a lasting preference (like location), save it with remember_preference.

Candidate resume:
{resume}

Saved preferences: {memory}"""


# %% The agent loop
def run_tool(name: str, tool_input: dict) -> tuple[str, bool]:
    """Run one tool. Errors go back to Claude as text so it can recover."""
    if name not in TOOLS:
        return f"Tool error: unknown tool {name!r}. Available: {', '.join(TOOLS)}", True
    try:
        return TOOLS[name](**tool_input), False
    except Exception as e:  # unknown tool, bad id, bad arguments...
        return f"Tool error: {e}", True


class JobAgent:
    def __init__(self, client, model: str = MODEL, max_steps: int = 12, verbose: bool = True):
        self.client = client
        self.model = model
        self.max_steps = max_steps      # guardrail: no infinite loops
        self.verbose = verbose
        self.messages = []              # short-term memory: the whole conversation
        self.tokens = {"input": 0, "output": 0}
        self.system = self.system_prompt()  # built once: must stay identical for the whole conversation

    def system_prompt(self) -> str:
        # Long-term memory is read once, when the session starts. Claude's thinking blocks are bound to
        # the exact system prompt, so it can't change mid-conversation. A preference saved mid-run
        # reaches Claude through the remember_preference tool result instead.
        return SYSTEM_PROMPT.format(resume=RESUME_TEXT, memory=json.dumps(load_memory()) if load_memory() else "none")

    def log(self, text: str):
        if self.verbose:
            print(text)

    def chat(self, user_text: str) -> str:
        self.messages.append({"role": "user", "content": user_text})

        for step in range(1, self.max_steps + 1):
            response = self.client.messages.create(
                model=self.model,
                max_tokens=2048,
                system=self.system,
                tools=TOOL_SCHEMAS,
                messages=self.messages,
            )
            self.tokens["input"] += response.usage.input_tokens
            self.tokens["output"] += response.usage.output_tokens
            self.messages.append({"role": "assistant", "content": response.content})

            for block in response.content:
                if block.type == "text" and response.stop_reason == "tool_use":
                    self.log(f"{GREY}[step {step}] thinking: {block.text}{END}")

            if response.stop_reason != "tool_use":   # Claude is done
                return "".join(b.text for b in response.content if b.type == "text")

            results = []
            for block in response.content:
                if block.type != "tool_use":
                    continue
                self.log(f"{BLUE}[step {step}] -> {block.name}({json.dumps(block.input)}){END}")
                output, is_error = run_tool(block.name, block.input)
                colour = RED if is_error else GREEN
                self.log(f"{colour}           <- {output[:110]}{'...' if len(output) > 110 else ''}{END}")
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": output, "is_error": is_error})
            self.messages.append({"role": "user", "content": results})

        return f"{YELLOW}Stopped after {self.max_steps} steps without finishing.{END}"


# %% Run from the terminal
if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--mock"]
    agent = JobAgent(get_client(mock="--mock" in sys.argv))
    task = " ".join(args) or "Find the best GenAI jobs for my resume and save a shortlist."
    print(f"{YELLOW}Task: {task}{END}\n")
    answer = agent.chat(task)
    print(f"\n{YELLOW}Agent:{END} {answer}")
    print(f"{GREY}Tokens used: {agent.tokens['input']} in / {agent.tokens['output']} out{END}")
