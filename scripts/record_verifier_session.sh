#!/usr/bin/env bash
# Record a verifier-agent session (Claude Code re-checks stale facts and writes Verification receipts over MCP)
# into web/public/data/verify_session.json. Needs: claude (signed in), relate CLI on PATH, python on PATH.
# Run from the repo root, with no other process holding data/golmok.rl (the verifier is the single writer).
set -euo pipefail
PROMPT="${1:-Re-check 3 stale event facts in the golmok graph and write receipts, following VERIFIER_NOTES.md exactly. Today is Friday 2026-12-11.}"
MODEL="${MODEL:-sonnet}"
BUDGET="${BUDGET:-0.50}"
mkdir -p scratch
claude -p "$PROMPT" --model "$MODEL" --max-budget-usd "$BUDGET" \
  --mcp-config .mcp.verifier.json --strict-mcp-config \
  --settings scripts/verifier_settings.json \
  --append-system-prompt "$(cat VERIFIER_NOTES.md)" \
  --allowedTools mcp__golmok_verifier__get_schema mcp__golmok_verifier__read_cypher \
                 mcp__golmok_verifier__write_cypher "Bash(python -m golmok probe:*)" \
  --disallowedTools Read Glob Grep Edit Write WebFetch WebSearch Agent \
  --output-format stream-json --verbose < /dev/null > scratch/verify_session_raw.jsonl
python scripts/session_to_json.py scratch/verify_session_raw.jsonl "$PROMPT" --out web/public/data/verify_session.json \
  --server "relate serve --mcp stdio --database data/golmok.rl --safe (verifier: not read-only; writes limited to CREATE of Verification receipts by scripts/verifier_guard.py)" \
  --keep-bash-prefix "python -m golmok probe"
python -m golmok facts-check --against HEAD
