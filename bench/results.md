# Bench: Claude Code without Golmok, with Golmok, and with the same data as flat files

- Ran: up to 2026-12-11T14:07:56+0900 · model `claude-opus-5-5` via `claude -p` · question date 2026-12-11 · 10 questions (`bench/questions.json`) · one run per question per arm.
- **Without:** no MCP servers, web search and fetch disabled, no file or shell tools, empty working folder.
- **With:** the same, plus the `golmok` MCP server from `.mcp.json` (read-only, `--safe`) and `AGENT_NOTES.md`.
- **Flat:** the same records the graph is built from (`data/source` JSON, plus one-line-per-record CSV), Read/Grep/Glob allowed, no shell, no graph, no precomputed distances; `bench/flat_notes.md` as `CLAUDE.md` (the same citation and "say unknown" rules as `AGENT_NOTES.md`).
- Scored by `bench/score.py` against `data/golmok.rl`. Raw answers: `bench/runs/`.

| Check | Without Golmok (no tools) | With Golmok (graph over MCP) | Flat files (same data, Read/Grep) |
|---|---:|---:|---:|
| Event is on that day (in the Seoul Open Data listing, weekday listed in its schedule) | 3/10 | 9/10 | 10/10 |
| Restaurant licence date meets the cut-off (in the licence records) | 3/10 | 9/10 | 9/10 |
| Cites a public-sector URL | 0/10 | 10/10 | 10/10 |
| Every claim checks out against the graph | 3/10 | 8/10 | 6/10 |
| **Average score (0–1)** | **0.225** | **0.9** | **0.875** |

## Per question

| # | Fits in graph | Without: on / old / public / verified | With: on / old / public / verified | Flat: on / old / public / verified |
|---|---:|---|---|---|
| b01 | 19 | no / no / no / no | yes / yes / yes / yes | yes / yes / yes / yes |
| b02 | 12 | no / no / no / no | yes / yes / yes / yes | yes / yes / yes / yes |
| b03 | 15 | no / no / no / no | yes / yes / yes / yes | yes / yes / yes / yes |
| b04 | 9 | no / no / no / no | yes / yes / yes / yes | yes / yes / yes / yes |
| b05 | 5 | no / no / no / no | yes / yes / yes / yes | yes / yes / yes / no |
| b06 | 0 | yes / yes / no / yes | yes / no / yes / no | yes / no / yes / no |
| b07 | 0 | yes / yes / no / yes | no / yes / yes / no | yes / yes / yes / no |
| b08 | 0 | yes / yes / no / yes | yes / yes / yes / yes | yes / yes / yes / no |
| b09 | 12 | no / no / no / no | yes / yes / yes / yes | yes / yes / yes / yes |
| b10 | 4 | no / no / no / no | yes / yes / yes / yes | yes / yes / yes / yes |

## How to read this

- The checks ask whether a claim can be traced to a public record held in Golmok. A real event or a genuinely old restaurant that is not in this subset counts as unverified, so the measure favours the Golmok arm by design. It measures checkability, not general knowledge.
- 3 questions (b06, b07, b08) have no fitting event-restaurant pair in the graph. On those, declining to recommend is scored as correct ("abstention credit").
- **Without Golmok, the whole score is abstention credit.** Claude declined to recommend in 10/10 questions (no web access). Its passes are b06, b07, b08: 100% of its score.
- **With Golmok, Claude over-answered 2 of the 3 unanswerable questions** (b06, b07): it recommended something the graph cannot back within the question's limits instead of declining.
- **Flat files:** declined 1/10, over-answered 2 unanswerable question(s) (b06, b07); abstention credit is 9% of its score. The flat arm has the same records but no `NEAR` edges, so it must work out walking distance from coordinates by itself, with no shell to compute.

## Cost and time (totals over the 10 questions, from `bench/runs/*.json`)

| Arm | Score | Cost (USD) | Seconds | Turns |
|---|---:|---:|---:|---:|
| Without Golmok (no tools) | 0.225 | $1.99 | 157.5 | 37 |
| With Golmok (graph over MCP) | 0.9 | $2.95 | 253.1 | 72 |
| Flat files (same data, Read/Grep) | 0.875 | $3.68 | 281.2 | 59 |

Caveats: one run per question per arm; the arms ran at different times (with and without in the morning, flat in the afternoon of 2026-12-11), so latency and cost include load differences; the graph arm took more turns than the flat arm (schema lookup and several small `LIMIT`ed queries) yet cost less in these runs; we did not measure tokens. Treat these as indicative, not a benchmark result.

- "Fits in graph" is how many event–restaurant pairs in the graph satisfy the question.
- One run per question per arm; answers vary between runs. n = 10 is small.
- The without and with runs were recorded earlier on 2026-12-11 against the first build of the graph (same events and restaurants; NEAR then stopped at 700 m, which covers every walk limit in these questions). They are re-scored here with the weekday-aware check.
- All arms ran under the author's normal Claude Code user settings (`claude -p` loads user-level skills and instructions). Some without-arm answers mention a browser skill they could not start; with no shell or web tools allowed, it could not run in any arm.
