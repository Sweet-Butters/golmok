#!/usr/bin/env bash
# Record a Claude Code <-> Relate MCP session into web/public/data/mcp_session.json.
# Needs: claude (Claude Code CLI, signed in), relate CLI on PATH. Run from the repo root.
set -euo pipefail
PROMPT="${1:-I'm near Seoul City Hall tonight (2026-12-11). Find a free event that is on tonight, then a restaurant licensed at least 30 years ago within a 7-minute walk of it. Use only the golmok MCP tools. Cite the source URL and retrieval date for each fact. Keep the answer short.}"
mkdir -p scratch
claude -p "$PROMPT" --mcp-config .mcp.json --strict-mcp-config \
  --allowedTools mcp__golmok__get_schema mcp__golmok__read_cypher \
  --disallowedTools Bash Read Glob Grep Edit Write WebFetch WebSearch Agent \
  --output-format stream-json --verbose > scratch/mcp_session_raw.jsonl
python scripts/session_to_json.py scratch/mcp_session_raw.jsonl "$PROMPT"
