# Bench: Claude Code without vs with Golmok

- Ran: 2026-12-11T11:58:58+0900 · model `claude-opus-5-5` via `claude -p` · question date 2026-12-11 · 10 questions (`bench/questions.json`).
- **Without:** no MCP servers, web search and fetch disabled, no file or shell tools, empty working folder.
- **With:** the same, plus the `golmok` MCP server from `.mcp.json` (read-only, `--safe`) and `AGENT_NOTES.md`.
- Scored by `bench/score.py` against `data/golmok.rl`. Raw answers: `bench/runs/`.

| Check | Without Golmok | With Golmok |
|---|---:|---:|
| Event is on that day (in the Seoul Open Data listing) | 3/10 | 9/10 |
| Restaurant licence date meets the cut-off (in the licence records) | 3/10 | 9/10 |
| Cites a public-sector URL | 0/10 | 10/10 |
| Every claim checks out against the graph | 3/10 | 8/10 |
| **Average score (0–1)** | **0.225** | **0.9** |

## Per question

| # | Fits in graph | Without: on / old / public / verified | With: on / old / public / verified |
|---|---:|---|---|
| b01 | 19 | no / no / no / no | yes / yes / yes / yes |
| b02 | 12 | no / no / no / no | yes / yes / yes / yes |
| b03 | 15 | no / no / no / no | yes / yes / yes / yes |
| b04 | 9 | no / no / no / no | yes / yes / yes / yes |
| b05 | 5 | no / no / no / no | yes / yes / yes / yes |
| b06 | 0 | yes / yes / no / yes | yes / no / yes / no |
| b07 | 0 | yes / yes / no / yes | no / yes / yes / no |
| b08 | 0 | yes / yes / no / yes | yes / yes / yes / yes |
| b09 | 12 | no / no / no / no | yes / yes / yes / yes |
| b10 | 4 | no / no / no / no | yes / yes / yes / yes |

## How to read this

- The checks ask whether a claim can be traced to a public record held in Golmok. A real event or a genuinely old restaurant that is not in this subset counts as unverified, so the measure favours the Golmok arm by design. It measures checkability, not general knowledge.
- Without Golmok, Claude declined to recommend in 10/10 questions (no web access). That is honest; its passes come only from questions the graph cannot answer either, where declining is scored as correct.
- "Fits in graph" is how many event–restaurant pairs in the graph satisfy the question. When it is 0, declining to recommend is scored as correct.
- One run per question per arm; answers vary between runs.
- Both arms ran under the author's normal Claude Code user settings (`claude -p` loads user-level skills and instructions). Some without-arm answers mention a browser skill they could not start; with no shell or web tools allowed, it could not run in either arm.
