# Architecture

## Request flow
1. The user asks the shopping agent for something ("dinner for 2 under $100").
2. The agent (LangGraph: `model` node ⇄ `tools` node, max 10 steps) calls Claude with the MCP tools.
3. `purchase` builds a `PurchaseRequest`, signs it with HMAC-SHA256 and posts it to `POST /authorize`.
4. The guard:
   - returns the stored decision if `request_id` was seen before (idempotent retries);
   - verifies agent registration, signature and cardholder link;
   - checks the cardholder's rules (category, per-purchase limit, daily limit, confirm-above);
   - if no hard rule failed, builds ML features from history (new merchant, purchases last hour)
     and calls the scorer with a 300 ms timeout;
   - decides (`guard/decision.py`), saves the decision to SQLite and returns it;
   - for STEP_UP and DECLINE, schedules the investigator as a background task.
5. The agent reports the outcome. On STEP_UP the cardholder confirms or rejects it in the UI
   (`POST /decisions/{id}/respond`). Confirmed amounts count toward the daily limit.

## Components
| Component | Tech | Notes |
|---|---|---|
| Shopping agent | LangGraph, Anthropic SDK (`claude-opus-5-5`, server-side refusal fallback) | Tools come from MCP; merchant text treated as data |
| MCP tools server | `mcp` FastMCP, stdio | The same tools work from any MCP client |
| Guard API | FastAPI, SQLite | Pure-function rules and decision, so they're easy to unit test |
| ML scorer | FastAPI, scikit-learn, MLflow | Loads the `production` alias; `/reload` for zero-downtime promotion |
| Investigator | Anthropic SDK, Chroma (MiniLM embeddings) | RAG over `docs/policies/*.md`, best-effort |
| UI | Streamlit | Chat, confirmation buttons, live dashboard |

## Why these choices
- **HMAC-signed requests**: the guard can tell a registered agent from anything else on the network.
- **Rules before ML**: cheaper and clearer. A category violation doesn't need a model to explain it.
- **SQLite audit**: zero setup for a demo. The `AuditStore` class is the seam for switching to Postgres.
- **PSI for drift**: the standard drift measure in credit risk and easy to explain. (Evidently was
  tried first but doesn't support pandas 3.)
- **Kafka not used yet**: the agent flow is request/response. A Kafka topic of decisions would be the
  next step for streaming them into case management and model retraining.

## Next steps
- Postgres + Kafka decision stream; Kubernetes manifests; Prometheus metrics.
- Shadow-mode deployment of a challenger model and comparison against the production model.
- Per-merchant reputation from investigator findings (block injected merchants for all agents).
