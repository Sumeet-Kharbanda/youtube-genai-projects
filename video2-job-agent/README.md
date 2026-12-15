# Job-search AI agent, built from scratch

A tool-using AI agent in plain Python with no framework: Claude + 5 tools + one loop. It reads a resume, searches 30 job postings, scores each one, remembers your preferences, and saves a ranked shortlist.

Companion code for the video **[Build an AI Agent in 150 Lines of Python: No Framework](https://youtu.be/G-XcA-YgfXQ)**.

## Files

| File | What it is |
| --- | --- |
| `video1_recording.ipynb` | The video, chapter by chapter. Build along here. |
| `agent.py` | Finished agent: the loop, memory, step limit, error handling |
| `tools.py` | The 5 tools and their schemas |
| `mock_llm.py` | Scripted fake Claude for rehearsing without API calls |
| `data/jobs.json` | 30 fictional job postings |
| `data/resume.md` | Sample resume (swap in your own) |

## Setup (Anaconda)

```bash
conda create -n job-agent python=3.11 -y
conda activate job-agent
pip install -r requirements.txt
cp .env.example .env        # then paste your API key into .env
```

**API key:** create one at platform.claude.com. Claude Max plans include monthly API credits, which you claim by linking a Console organization under claude.ai > Settings > Billing.

Keep the key in `.env` only. If `ANTHROPIC_API_KEY` is exported in your shell profile, Claude Code will use it and bill the API instead of your subscription.

## Run

```bash
python agent.py                                  # real Claude
python agent.py --mock                           # rehearsal, no API calls
python agent.py "Only remote roles please, remember that"
jupyter lab video1_recording.ipynb
```

Delete `memory.json` to reset saved preferences (the notebook does this for you on each run).

## How it works

1. Send the conversation plus the tool schemas to Claude.
2. If `stop_reason == "tool_use"`, run each requested tool and send back `tool_result` blocks.
3. Repeat until Claude answers in plain text, or the step limit is reached.

## Ideas to extend

- Replace keyword search with embeddings (a vector database)
- Exclude jobs whose experience range doesn't fit instead of just scoring them lower
- Add a human-approval step before `save_shortlist` (next video: LangGraph)
