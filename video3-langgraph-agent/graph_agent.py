"""The Video 1 job agent, rebuilt as a LangGraph graph.

What changes: the hand-written loop becomes a graph with state, a plain-Python
filter step, a human approval pause before saving, and checkpoints.
What stays: the same 5 tools and the Anthropic SDK. LangGraph doesn't need LangChain.

Run:
    python graph_agent.py           # real Claude (ANTHROPIC_API_KEY in .env)
    python graph_agent.py --mock    # scripted rehearsal, no API calls
"""
import json
import operator
import os
import sys
from typing import Annotated, TypedDict

from dotenv import load_dotenv
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from tools import JOBS_BY_ID, RESUME, RESUME_TEXT, TOOL_SCHEMAS, TOOLS, load_memory, save_shortlist

load_dotenv()
MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")
BLUE, GREEN, YELLOW, RED, GREY, END_C = "\033[94m", "\033[92m", "\033[93m", "\033[91m", "\033[90m", "\033[0m"
client = None  # set by build_graph()


# %% Client: same as Video 1
def get_client(mock: bool = False):
    if mock or os.getenv("MOCK") == "1":
        from mock_llm import MockClaude
        return MockClaude()
    import anthropic
    if os.getenv("PROVIDER") == "bedrock":
        return anthropic.AnthropicBedrock(aws_region=os.getenv("AWS_REGION", "us-east-1"))
    return anthropic.Anthropic()


# %% State: everything the graph remembers
class AgentState(TypedDict):
    messages: Annotated[list, operator.add]  # new messages are appended, never overwritten
    shortlist: list[dict]                    # ranked jobs that passed the filter
    removed: list[dict]                      # jobs the filter dropped, with the reason
    approved: list[str]                      # ids a human approved
    saved: str                               # where the CSV was written
    system: str                              # system prompt, frozen for the whole thread


# %% Prompt and tools: the agent can no longer save. A human decides that.
AGENT_TOOLS = [t for t in TOOL_SCHEMAS if t["name"] != "save_shortlist"]

SYSTEM_PROMPT = """You are a job-search agent working for one candidate.
Use the tools to investigate. Never invent job ids or scores.

1. Search the job board with broad keywords that fit the resume.
2. Call score_match on every promising job (up to 8). You may call several tools at once.
3. Then reply in one or two sentences with what you found. Do not save anything:
   a human reviews the shortlist next.

If the user states a lasting preference (like location), save it with remember_preference.

Candidate resume:
{resume}

Saved preferences: {memory}"""


def as_dict(block) -> dict:
    """SDK content blocks -> plain dicts, so checkpoints store simple JSON."""
    if hasattr(block, "model_dump"):
        return block.model_dump(exclude_none=True)
    return dict(vars(block))  # the mock's blocks


# %% Node 1: agent (Claude decides what to do next)
def agent(state: AgentState) -> dict:
    # Built once per thread, then reused: Claude's thinking blocks are bound to the exact
    # system prompt, so changing it mid-thread (e.g. after remember_preference) is rejected.
    system = state.get("system")
    if not system:
        memory = load_memory()
        system = SYSTEM_PROMPT.format(resume=RESUME_TEXT, memory=json.dumps(memory) if memory else "none")
    response = client.messages.create(
        model=MODEL,
        max_tokens=2048,
        system=system,
        tools=AGENT_TOOLS,
        messages=state["messages"],
    )
    for b in response.content:
        if b.type == "text":
            print(f"{GREY}[agent] {b.text}{END_C}")
    return {"system": system,
            "messages": [{"role": "assistant", "content": [as_dict(b) for b in response.content]}]}


# %% Node 2: tools (our code runs what Claude asked for)
def run_tool(name: str, tool_input: dict) -> tuple[str, bool]:
    if name not in TOOLS:
        return f"Tool error: unknown tool {name!r}", True
    try:
        return TOOLS[name](**tool_input), False
    except Exception as e:
        return f"Tool error: {e}", True


def tools(state: AgentState) -> dict:
    results = []
    for block in state["messages"][-1]["content"]:
        if block["type"] != "tool_use":
            continue
        output, is_error = run_tool(block["name"], block["input"])
        print(f"{BLUE}[tools] {block['name']}({json.dumps(block['input'])}){END_C}")
        results.append({"type": "tool_result", "tool_use_id": block["id"], "content": output, "is_error": is_error})
    return {"messages": [{"role": "user", "content": results}]}


# %% The old for-loop is now one conditional edge
def route_after_agent(state: AgentState) -> str:
    last = state["messages"][-1]["content"]
    return "tools" if any(b["type"] == "tool_use" for b in last) else "filter"


# %% Node 3: filter (plain Python, no LLM: fixes the intern bug from Video 1)
def current_turn_start(messages: list) -> int:
    """Index of the latest message the user typed (not a tool result)."""
    for i in range(len(messages) - 1, -1, -1):
        if messages[i]["role"] == "user" and isinstance(messages[i]["content"], str):
            return i
    return 0


def filter_jobs(state: AgentState) -> dict:
    scores = {}
    for m in state["messages"][current_turn_start(state["messages"]):]:
        if m["role"] == "user" and isinstance(m["content"], list):
            for r in m["content"]:
                if r.get("type") == "tool_result" and not r.get("is_error"):
                    data = json.loads(r["content"])
                    if "score" in data:
                        scores[data["job_id"]] = data

    keep, removed = [], []
    for s in sorted(scores.values(), key=lambda s: s["score"], reverse=True):
        low, high = JOBS_BY_ID[s["job_id"]]["experience_years"]
        if low - 1 <= RESUME["years"] <= high + 1:  # allow one year either side
            keep.append(s)
        else:
            removed.append({**s, "reason": f"needs {low}-{high} years, candidate has {RESUME['years']:g}"})
    for r in removed:
        print(f"{RED}[filter] dropped {r['job_id']} {r['title']}: {r['reason']}{END_C}")
    return {"shortlist": keep[:5], "removed": removed}


# %% Node 4: review (the graph pauses here for a human)
def review(state: AgentState) -> dict:
    shortlist = state.get("shortlist", [])
    if not shortlist:
        return {"approved": []}
    # Code above interrupt() runs again on resume, so keep it free of side effects.
    answer = interrupt({
        "question": "Save this shortlist? Reply 'yes', 'no', or ids to drop, e.g. 'drop J020'.",
        "shortlist": [{"id": s["job_id"], "title": s["title"], "company": s["company"], "score": s["score"]}
                      for s in shortlist],
    })
    answer = str(answer).strip().lower()
    ids = [s["job_id"] for s in shortlist]
    if answer in ("no", "n", "cancel"):
        return {"approved": []}
    drop = {w.upper() for w in answer.replace(",", " ").split() if w.upper() in ids}
    return {"approved": [i for i in ids if i not in drop]}


def route_after_review(state: AgentState) -> str:
    return "save" if state.get("approved") else END


# %% Node 5: save (only runs after approval)
def save(state: AgentState) -> dict:
    result = json.loads(save_shortlist(state["approved"]))
    print(f"{GREEN}[save] {result['saved']} ({result['rows']} rows){END_C}")
    return {"saved": result["saved"]}


# %% Wire up the graph
def build_graph(llm_client, checkpointer=None):
    global client
    client = llm_client
    g = StateGraph(AgentState)
    g.add_node("agent", agent)
    g.add_node("tools", tools)
    g.add_node("filter", filter_jobs)
    g.add_node("review", review)
    g.add_node("save", save)

    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", route_after_agent, ["tools", "filter"])
    g.add_edge("tools", "agent")
    g.add_edge("filter", "review")
    g.add_conditional_edges("review", route_after_review, ["save", END])
    g.add_edge("save", END)
    return g.compile(checkpointer=checkpointer or InMemorySaver())  # checkpoints make pause/resume possible


# %% Run from the terminal, with you as the reviewer
def show_shortlist(payload: dict):
    print(f"\n{YELLOW}{payload['question']}{END_C}")
    for s in payload["shortlist"]:
        print(f"  {s['id']}  {s['score']:>3}/100  {s['title']} at {s['company']}")


if __name__ == "__main__":
    graph = build_graph(get_client(mock="--mock" in sys.argv))
    config = {"configurable": {"thread_id": "demo-1"}, "recursion_limit": 30}  # recursion_limit = our old max_steps
    args = [a for a in sys.argv[1:] if a != "--mock"]
    task = " ".join(args) or "Find the best GenAI jobs for my resume."
    print(f"{YELLOW}Task: {task}{END_C}\n")

    result = graph.invoke({"messages": [{"role": "user", "content": task}]}, config, version="v2")
    while result.interrupts:                       # paused at the review node
        show_shortlist(result.interrupts[0].value)
        answer = input("> ")
        result = graph.invoke(Command(resume=answer), config, version="v2")

    saved = result.value.get("saved")
    print(f"\n{GREEN}Saved to {saved}{END_C}" if saved else f"\n{YELLOW}Nothing saved.{END_C}")
