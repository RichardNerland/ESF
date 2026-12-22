# ESF repo notes for Claude

- Spec: `docs/PRD.md` (Africa export-boom tree search & slippage DB, four phases; status at its end).
- Working unattended (e.g. overnight): follow `docs/AGENT_RUNBOOK.md`.
- Before touching any loader in `esf/etl/` or running a large pull, read
  `.claude/skills/esf-data-apis/SKILL.md`: rate limits, row caps, quotas and pagination for every
  data API, and how the pipeline guarantees complete pulls.
- All HTTP goes through `esf/http.py` (pacing, daily budgets, cache). Limits live in
  `config/pipeline.yaml` → `api_limits`.
- Keys live only in the gitignored `.env` (see `.env.example`). The repo is public.
- Agent-made data (attempt searches, report extractions, plans) never goes in this repo: publish it
  to the private data repo as `docs/HANDOFF.md` says, so other machines can pull it.
- Checks: `make test` and `make lint`.
