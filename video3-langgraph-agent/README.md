# Job-search agent in LangGraph: human approval, state, checkpoints

The job-search agent from [Part 1 (no framework)](https://youtu.be/G-XcA-YgfXQ), rebuilt as a LangGraph graph. It keeps the same 5 tools and the same Anthropic SDK; LangGraph adds the structure around them.

```
START -> agent <-> tools -> filter -> review (pauses for you) -> save -> END
```

| File | What it is |
| --- | --- |
| `video3_langgraph_recording.ipynb` | The notebook from the video, chapter by chapter |
| `graph_agent.py` | The finished graph. Run it in a terminal and approve the shortlist yourself |
| `tools.py`, `data/` | Unchanged from Part 1 |
| `mock_llm.py` | A scripted fake Claude, for trying the graph without API calls |

## What changed from Part 1

| Part 1 (plain Python) | LangGraph |
| --- | --- |
| `for` loop with `max_steps` | conditional edge + `recursion_limit` |
| `self.messages` list | typed state with an append reducer (`operator.add`) |
| agent saves on its own | `interrupt()` pauses for human approval, `Command(resume=...)` continues |
| intern job could rank high | a plain-Python `filter` node drops jobs outside the experience range |
| lost when the script ends | `InMemorySaver` checkpointer + `thread_id` |

## Setup

Python 3.10+ (the video uses Anaconda with Python 3.11):

```bash
conda create -n lg-agent python=3.11 -y
conda activate lg-agent
pip install -r requirements.txt
cp .env.example .env        # paste your Anthropic API key
```

Keep the key in `.env` only. `.env` is git-ignored; never commit it.

## Run

```bash
python graph_agent.py --mock     # no API calls: type yes, no, or "drop J005" at the prompt
python graph_agent.py            # real Claude
jupyter lab video3_langgraph_recording.ipynb
```

The notebook asks for your approval with `input()` while the graph runs. Type `yes` to save, `no` to skip, or `drop J020` to remove a job.

`PROVIDER=bedrock` in `.env` (plus `AWS_REGION` and a Bedrock model id) runs the agent on Amazon Bedrock instead.

## Notes

- `InMemorySaver` forgets everything when Python exits. For production, use a database-backed checkpointer (SQLite or Postgres).
- `recursion_limit` counts node runs, not agent loops: each agent → tools round trip uses 2 steps.
- The shortlist is written to `output/shortlist.csv`, and preferences to `memory.json`. Both are git-ignored; delete `memory.json` to reset.
