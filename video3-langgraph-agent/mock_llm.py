"""A scripted stand-in for Claude, for rehearsing the video without spending API credits.

It returns the same shapes as the real SDK (stop_reason, content blocks of type
'text' / 'tool_use', usage), so agent.py runs unchanged. It is NOT intelligent:
it follows one fixed plan. Switch to the real client before you record the demo.
"""
import itertools
import json
from types import SimpleNamespace as NS

_ids = itertools.count(1)


def _tool(name, **inputs):
    return NS(type="tool_use", id=f"toolu_mock_{next(_ids):03d}", name=name, input=inputs)


def _text(text):
    return NS(type="text", text=text)


def _reply(blocks, stop):
    return NS(content=blocks, stop_reason=stop, usage=NS(input_tokens=0, output_tokens=0))


def _tool_results(message):
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, list):
        return [c for c in content if isinstance(c, dict) and c.get("type") == "tool_result"]
    return []


class _Messages:
    def create(self, *, messages, tools=None, **_):
        last = messages[-1]
        results = _tool_results(last)

        # A new instruction from the user starts a fresh plan.
        if not results:
            task = last["content"] if isinstance(last["content"], str) else ""
            if "remote" in task.lower():
                return _reply([_text("Saving your preference, then searching remote roles."),
                               _tool("remember_preference", key="preferred_locations", value=["Remote"]),
                               _tool("search_jobs", query="GenAI LLM RAG agents engineer", remote_only=True)],
                              "tool_use")
            return _reply([_text("I'll search for GenAI roles first."),
                           _tool("search_jobs", query="GenAI LLM RAG agents engineer")], "tool_use")

        parsed = [json.loads(r["content"]) for r in results if not r.get("is_error")]
        kinds = {next(iter(p)) for p in parsed}

        if any("jobs" in p for p in parsed):  # search came back: score the top 6 in parallel
            jobs = next(p for p in parsed if "jobs" in p)["jobs"][:6]
            return _reply([_text(f"Found {len(jobs)} candidates. Scoring each against the resume.")]
                          + [_tool("score_match", job_id=j["id"]) for j in jobs], "tool_use")

        if any("score" in p for p in parsed):  # scores came back
            ranked = sorted((p for p in parsed if "score" in p), key=lambda p: p["score"], reverse=True)[:5]
            self._ranked = ranked
            can_save = tools is None or any(t["name"] == "save_shortlist" for t in tools)
            if not can_save:  # LangGraph version: a human reviews before anything is saved
                return _reply([_text(f"Scored {len(parsed)} jobs. Best raw score: {ranked[0]['title']} at "
                                     f"{ranked[0]['company']} ({ranked[0]['score']}/100). Sending the list for review.")],
                              "end_turn")
            return _reply([_tool("save_shortlist", job_ids=[p["job_id"] for p in ranked])], "tool_use")

        if "saved" in kinds:
            lines = [f"{i}. {p['title']} at {p['company']}: {p['score']}/100, missing {', '.join(p['missing_skills']) or 'nothing'}"
                     for i, p in enumerate(self._ranked, 1)]
            return _reply([_text("Shortlist saved to output/shortlist.csv.\n\n" + "\n".join(lines))], "end_turn")

        return _reply([_text("Done.")], "end_turn")


class MockClaude:
    def __init__(self):
        self.messages = _Messages()
