# GenAI Engineer Roadmap 2027

Companion to the video **[GenAI Engineer Roadmap 2027](https://youtu.be/IOfdgXe9WHM)**: what to learn, in what order, and the three portfolio projects that get you shortlisted.

📄 **[Download the one-page roadmap (PDF)](GenAI-Engineer-Roadmap-2027.pdf)**

About 16 weeks at roughly 10 hours a week. One free resource for every skill.

## 1. Foundations (weeks 1–4)

| Skill | What to learn | Free resource |
| --- | --- | --- |
| Python | Functions, classes, virtual environments | [Python for Everybody](https://www.py4e.com/) |
| Calling APIs | Requests, JSON, API keys | [Requests quickstart](https://requests.readthedocs.io/en/latest/user/quickstart/) |
| SQL | Joins, group by, window functions | [SQLBolt](https://sqlbolt.com/) |
| Git and GitHub | Commits, branches, a proper README | [Pro Git book](https://git-scm.com/book/en/v2) |
| Prompting | Roles, examples, structured output | [Claude prompt engineering guide](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/overview) |

**You're done when** a script calls an LLM API, parses JSON output, and lives on GitHub with a README.

## 2. LLM apps (weeks 5–10)

| Skill | What to learn | Free resource |
| --- | --- | --- |
| Embeddings | Text turned into numbers that capture meaning | [Sentence Transformers docs](https://sbert.net/) |
| Chunking and RAG | Split documents, retrieve the right chunks, answer from them | [Hugging Face: Advanced RAG](https://huggingface.co/learn/cookbook/advanced_rag) |
| Vector databases | FAISS, Chroma or pgvector: pick one | [Chroma getting started](https://docs.trychroma.com/) |
| Evals | Retrieval hit rate, faithfulness, correctness | [Ragas documentation](https://docs.ragas.io/) |

**You're done when** your RAG app answers from your documents with citations, and you can quote its score on a 30-question test set.

## 3. Agents and shipping (weeks 11–16)

| Skill | What to learn | Free resource |
| --- | --- | --- |
| Tool calling | The agent loop: the model asks, your code runs the tool | [Claude tool use docs](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview) |
| LangGraph | State, branching, human approval | [LangChain Academy: Intro to LangGraph](https://academy.langchain.com/courses/intro-to-langgraph) |
| MCP | Connecting agents to real tools and data | [Model Context Protocol docs](https://modelcontextprotocol.io/) |
| FastAPI and Docker | One command to run it anywhere | [FastAPI in Containers](https://fastapi.tiangolo.com/deployment/docker/) |
| Cost and latency | Caching, smaller models, streaming | [Claude prompt caching docs](https://platform.claude.com/docs/en/build-with-claude/prompt-caching) |

**You're done when** an agent calls 3 or more tools, stops safely, and runs in Docker behind an API.

## 4. Portfolio: three projects that get interviews (from week 6, ongoing)

1. **Docs Q&A that proves it's right**: RAG over real public documents, such as RBI circulars or your university's syllabus, with an eval score.
2. **An agent that does a real job**: job search, ticket triage or report writing, with tools, memory, guardrails and human approval. See [`video2-job-agent`](../video2-job-agent) for a from-scratch example.
3. **Make it cheaper or better**: fine-tune a small model with LoRA, or cut cost with caching and routing. Show before-and-after numbers.

### What gets a project shortlisted

- README: problem, approach, results
- A 2-minute demo video or GIF at the top
- Numbers: accuracy, latency, cost
- Runs with one command, or a live link
- Clean commit history, no API keys in the code
