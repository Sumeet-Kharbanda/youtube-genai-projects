"""Tools for the job-search agent.

Each tool is a plain Python function. The agent never runs code itself:
Claude asks for a tool by name, and *our* code runs it and returns the result.
"""
import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent if "__file__" in globals() else Path.cwd()
DATA = ROOT / "data"
OUTPUT = ROOT / "output"
MEMORY_FILE = ROOT / "memory.json"

JOBS = json.loads((DATA / "jobs.json").read_text(encoding="utf-8"))
JOBS_BY_ID = {job["id"]: job for job in JOBS}
RESUME_TEXT = (DATA / "resume.md").read_text(encoding="utf-8")


def parse_resume(text: str) -> dict:
    """Pull skills and years of experience out of the markdown resume."""
    skills_block = text.split("## Skills", 1)[1].strip().split("\n", 1)[0]
    skills = {s.strip().lower() for s in skills_block.split(",") if s.strip()}
    years = re.search(r"(\d+(?:\.\d+)?)\s+years", text)
    return {"skills": skills, "years": float(years.group(1)) if years else 0.0}


RESUME = parse_resume(RESUME_TEXT)


def load_memory() -> dict:
    """Long-term memory: preferences saved across runs."""
    if MEMORY_FILE.exists():
        return json.loads(MEMORY_FILE.read_text(encoding="utf-8"))
    return {}


# %% Tool 1: search_jobs
def search_jobs(query: str, location: str | None = None, remote_only: bool = False) -> str:
    """Keyword search over titles, skills and descriptions. Returns up to 10 summaries."""
    words = [w for w in re.findall(r"[a-z0-9+#/-]+", query.lower()) if len(w) > 1]
    results = []
    for job in JOBS:
        if remote_only and not job["remote"]:
            continue
        if location and location.lower() not in job["location"].lower() and not job["remote"]:
            continue
        haystack = " ".join([job["title"], " ".join(job["skills"]), job["description"]]).lower()
        hits = sum(haystack.count(w) for w in words)
        if hits:
            results.append((hits, job))
    results.sort(key=lambda pair: pair[0], reverse=True)
    summaries = [
        {
            "id": job["id"],
            "title": job["title"],
            "company": job["company"],
            "location": job["location"],
            "experience_years": job["experience_years"],
            "salary_lpa": job["salary_lpa"],
        }
        for _, job in results[:10]
    ]
    return json.dumps({"count": len(summaries), "jobs": summaries})


# %% Tool 2: get_job_details
def get_job_details(job_id: str) -> str:
    """Full record for one job."""
    if job_id not in JOBS_BY_ID:
        raise ValueError(f"No job with id {job_id!r}. Use an id returned by search_jobs.")
    return json.dumps(JOBS_BY_ID[job_id])


# %% Tool 3: score_match
def score_match(job_id: str) -> str:
    """Score 0-100: skills 70 pts, experience 20 pts, location preference 10 pts."""
    job = JOBS_BY_ID.get(job_id)
    if job is None:
        raise ValueError(f"No job with id {job_id!r}.")
    required = [s.lower() for s in job["skills"]]
    matched = [s for s in required if s in RESUME["skills"]]
    missing = [s for s in required if s not in RESUME["skills"]]
    skill_pts = round(70 * len(matched) / len(required))

    low, high = job["experience_years"]
    years = RESUME["years"]
    if low <= years <= high:
        exp_pts, exp_note = 20, "experience fits"
    elif low - 1 <= years < low:
        exp_pts, exp_note = 10, "slightly under the experience range"
    else:
        exp_pts, exp_note = 0, "experience outside the range"

    preferred = [p.lower() for p in load_memory().get("preferred_locations", [])]
    if not preferred:
        loc_pts, loc_note = 5, "no location preference saved"
    elif (job["remote"] and "remote" in preferred) or job["location"].lower() in preferred:
        loc_pts, loc_note = 10, "matches preferred location"
    else:
        loc_pts, loc_note = 0, "not a preferred location"

    return json.dumps({
        "job_id": job_id,
        "title": job["title"],
        "company": job["company"],
        "score": skill_pts + exp_pts + loc_pts,
        "matched_skills": matched,
        "missing_skills": missing,
        "reasons": [f"{len(matched)}/{len(required)} skills", exp_note, loc_note],
    })


# %% Tool 4: save_shortlist
def save_shortlist(job_ids: list[str], filename: str = "shortlist.csv") -> str:
    """Write the ranked shortlist to output/<filename>. job_ids must be best-first."""
    OUTPUT.mkdir(exist_ok=True)
    path = OUTPUT / Path(filename).name  # never write outside output/
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["rank", "id", "title", "company", "location", "score", "missing_skills"])
        for rank, job_id in enumerate(job_ids, 1):
            s = json.loads(score_match(job_id))
            job = JOBS_BY_ID[job_id]
            writer.writerow([rank, job_id, job["title"], job["company"], job["location"],
                             s["score"], "; ".join(s["missing_skills"])])
    return json.dumps({"saved": str(path.relative_to(ROOT)), "rows": len(job_ids)})


# %% Tool 5: remember_preference (long-term memory)
def remember_preference(key: str, value: list[str]) -> str:
    """Save a preference (e.g. preferred_locations) so future runs use it."""
    memory = load_memory()
    memory[key] = value
    MEMORY_FILE.write_text(json.dumps(memory, indent=2), encoding="utf-8")
    return json.dumps({"remembered": {key: value}})


# %% Tool schemas: how Claude knows what it can call
TOOL_SCHEMAS = [
    {
        "name": "search_jobs",
        "description": "Search the job board by keywords. Returns up to 10 job summaries with ids. "
                       "Use broad role and skill keywords, e.g. 'GenAI LLM RAG engineer'.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Keywords for role and skills"},
                "location": {"type": "string", "description": "City filter, e.g. 'Bengaluru'. Remote jobs always pass."},
                "remote_only": {"type": "boolean", "description": "Only return remote jobs"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_job_details",
        "description": "Get the full description, skills, salary and experience range for one job id.",
        "input_schema": {
            "type": "object",
            "properties": {"job_id": {"type": "string", "description": "Id like 'J007'"}},
            "required": ["job_id"],
        },
    },
    {
        "name": "score_match",
        "description": "Score how well the candidate's resume matches one job (0-100), "
                       "with matched skills, missing skills and reasons. Call once per job you consider.",
        "input_schema": {
            "type": "object",
            "properties": {"job_id": {"type": "string"}},
            "required": ["job_id"],
        },
    },
    {
        "name": "save_shortlist",
        "description": "Save the final ranked shortlist as a CSV. Pass job ids best-first. Call once at the end.",
        "input_schema": {
            "type": "object",
            "properties": {
                "job_ids": {"type": "array", "items": {"type": "string"}, "description": "Best match first"},
                "filename": {"type": "string", "description": "Defaults to shortlist.csv"},
            },
            "required": ["job_ids"],
        },
    },
    {
        "name": "remember_preference",
        "description": "Save a lasting user preference, e.g. key 'preferred_locations' with value ['Remote', 'Bengaluru']. "
                       "Only call when the user states a preference.",
        "input_schema": {
            "type": "object",
            "properties": {
                "key": {"type": "string"},
                "value": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["key", "value"],
        },
    },
]

TOOLS = {
    "search_jobs": search_jobs,
    "get_job_details": get_job_details,
    "score_match": score_match,
    "save_shortlist": save_shortlist,
    "remember_preference": remember_preference,
}
