# Agentic Ops Assistant

A support-ops assistant for a small SaaS team. It answers policy questions from the team's own docs (with sources), looks up customers and invoices, opens tickets, and processes refunds, but **any refund over ₹5,000 stops and waits for a human to approve it** before anything changes.

![Refund waiting for approval](docs/approval.png)

I built it to try the main agent frameworks on one real-ish problem instead of five toy demos, and to get the parts that usually go wrong (approvals, grounding, evals, tracing) right.

## What's in it

| Piece | Where | Why it's there |
|---|---|---|
| **LangGraph** workflow | `backend/app/graph.py` | Router → policy / ops / refund / research. Refund approval uses `interrupt()`, so the run is checkpointed and resumed later from the API or UI. |
| **LlamaIndex** RAG | `backend/app/rag.py` | Markdown-aware chunking, **Qdrant** by default (**Chroma** / **Pinecone** via env). Weak matches return "not in the docs" instead of a guess. |
| **MCP server** | `backend/app/mcp_server.py` | The same tools over MCP (stdio or streamable HTTP), with read-only hints. Works in Claude Desktop / Cursor. |
| **OpenAI Agents SDK** | `backend/app/agents_sdk.py` | Triage agent with handoffs to Billing and Support, using the MCP server as its toolset. |
| **CrewAI** | `backend/app/crew.py` | Analyst + writer crew that builds an account brief before a renewal call. |
| **AutoGen** | `backend/app/email_review.py` | Drafter and reviewer agents iterate on a customer email until the reviewer approves. |
| **Evals** | `backend/evals/` | Offline retrieval eval (hit@k, MRR) gates CI; **RAGAS** (faithfulness, relevancy, context recall) when a key is set. |
| **Tracing** | `backend/app/observability.py` | **Langfuse** callback when keys are present; **LangSmith** via env. |
| **API** | `backend/app/main.py` | **FastAPI** REST, **WebSocket** streaming of each graph step, **GraphQL** (Strawberry) for tickets/customers. |
| **UI** | `frontend/` | **Next.js 16** + **Tailwind**, chat history in Postgres (**Supabase**) via **Prisma 7**, deploys to **Vercel**. |

## The refund flow

```mermaid
sequenceDiagram
    participant U as User
    participant G as LangGraph
    participant S as Store
    participant F as Finance lead
    U->>G: "Please issue a refund for INV-1002"
    G->>S: refund_check(INV-1002)
    S-->>G: allowed, ₹48,000, needs approval
    G-->>U: interrupt: approval_required (run checkpointed)
    F->>G: Command(resume={approved: true, approver: "priya"})
    G->>S: mark_refunded(INV-1002)
    G-->>U: "Approved by priya. Refund of ₹48,000 is processing."
```

Refunds are deliberately **not** a tool the LLM can call. The graph decides when a human is needed, so a prompt-injected message can't talk the model into paying out. The MCP server only exposes `check_refund`, which is read-only.

## Run it

```bash
cp backend/.env.example backend/.env   # add OPENAI_API_KEY (or LLM_PROVIDER=ollama)
docker compose up --build
# UI  http://localhost:3000     API docs  http://localhost:8000/docs
```

Without any API key (`LLM_PROVIDER=fake`) everything still runs: routing, ops lookups and answers fall back to deterministic code, and retrieval uses a hashing embedder. That's how CI runs.

```bash
cd backend && pip install -e ".[dev,crew,autogen,stores]"
pytest -q                                  # 21 tests, incl. a real MCP stdio round trip
python -m evals.retrieval_eval             # hit@1 0.91, hit@3 1.00, MRR 0.94 (offline embedder)
python -m app.mcp_server                   # add to Claude Desktop as an MCP server
python -m app.agents_sdk "What has C002 been billed?"
```

The one retrieval miss with the offline embedder is "Is there a discount for paying yearly?" (the doc says "annual"). That's exactly the case real embeddings fix, and it's why the eval set has paraphrased questions in it.

Use it from Claude Desktop:

```json
{ "mcpServers": { "ops-tools": { "command": "python", "args": ["-m", "app.mcp_server"], "cwd": "/path/to/backend" } } }
```

## Deploy

- **Frontend:** import `frontend/` into Vercel and set `DATABASE_URL` (Supabase pooled connection string) and `NEXT_PUBLIC_AGENT_WS_URL`. `vercel.json` runs `prisma migrate deploy` before the build.
- **Backend:** any container host that supports WebSockets (Railway, Fly, ECS). Point `QDRANT_URL` at Qdrant Cloud.

![Conversation](docs/conversation.png)

## What I'd add next

- Swap `InMemorySaver` for the Postgres checkpointer so paused approvals survive restarts.
- Per-tool guardrails in the Agents SDK version (approval on `open_ticket` P1).
- Hybrid BM25 + vector retrieval, and a reranker once the docs grow.
