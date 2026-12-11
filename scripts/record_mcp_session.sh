#!/usr/bin/env bash
# Record a Claude Code <-> Relate MCP session into web/public/data/mcp_session.json.
# Needs: claude (Claude Code CLI, signed in), relate CLI on PATH. Run from the repo root.
set -euo pipefail
# Round 3 default: a multi-hop question answered with one quantified path pattern (walk chain).
DEFAULT_PROMPT="Today is Friday 2026-12-11. I'm at the SeMA Seosomun exhibition (event id seoul-159756). Which other events still on this evening can I reach on foot, walking at most 10 minutes from an event to a restaurant licensed at least 30 years ago and at most 10 minutes from there to the next event, with up to 3 such legs? Use one Cypher quantified path pattern for the chain. Give the route to each event with walking minutes and the source and retrieval date for every stop. Keep it short."
# Optional: MODEL=sonnet scripts/record_mcp_session.sh
PROMPT="${1:-$DEFAULT_PROMPT}"
mkdir -p scratch
claude -p "$PROMPT" ${MODEL:+--model "$MODEL"} --mcp-config .mcp.json --strict-mcp-config \
  --allowedTools mcp__golmok__get_schema mcp__golmok__read_cypher \
  --disallowedTools Bash Read Glob Grep Edit Write WebFetch WebSearch Agent \
  --output-format stream-json --verbose < /dev/null > scratch/mcp_session_raw.jsonl
python scripts/session_to_json.py scratch/mcp_session_raw.jsonl "$PROMPT"
