# Bench: Claude Code without Golmok, with Golmok, and with the same data as flat files

- Ran: up to 2026-12-11T14:54:00+0900 · model `claude-opus-5-5` via `claude -p` · question date 2026-12-11 · 10 questions (`bench/questions.json`) · one run per question per arm.
- **Without:** no MCP servers, web search and fetch disabled, no file or shell tools, empty working folder.
- **With:** the same, plus the `golmok` MCP server from `.mcp.json` (read-only, `--safe`) and `AGENT_NOTES.md`.
- **Flat:** the same records the graph is built from (`data/source` JSON, plus one-line-per-record CSV), Read/Grep/Glob allowed, no shell, no graph, no precomputed distances; `bench/flat_notes.md` as `CLAUDE.md` (the same citation and "say unknown" rules as `AGENT_NOTES.md`).
- Scored by `bench/score.py` against the immutable snapshot in `data/golmok.rl`, without receipt eligibility. Raw answers: `bench/runs/`. All four b11 prose answers call a two-leg chain “4 legs”; their JSON routes still pass. See the separate [46-answer semantic review](semantic_review.md). This score is not current-world availability or full prose accuracy.

| Check | Without Golmok (no tools) | With Golmok (graph over MCP) | Flat files (same data, Read/Grep) |
|---|---:|---:|---:|
| Event is on that day (in the Seoul Open Data listing, weekday listed in its schedule) | 3/10 | 9/10 | 10/10 |
| Restaurant licence date meets the cut-off (in the licence records) | 3/10 | 9/10 | 9/10 |
| Cites a public-sector URL | 0/10 | 10/10 | 10/10 |
| Structured answer passes graph checks | 3/10 | 8/10 | 8/10 |
| **Average score (0–1)** | **0.225** | **0.9** | **0.925** |

## Per question

| # | Fits in graph | Without: on / old / public / verified | With: on / old / public / verified | Flat: on / old / public / verified |
|---|---:|---|---|---|
| b01 | 19 | no / no / no / no | yes / yes / yes / yes | yes / yes / yes / yes |
| b02 | 12 | no / no / no / no | yes / yes / yes / yes | yes / yes / yes / yes |
| b03 | 15 | no / no / no / no | yes / yes / yes / yes | yes / yes / yes / yes |
| b04 | 9 | no / no / no / no | yes / yes / yes / yes | yes / yes / yes / yes |
| b05 | 5 | no / no / no / no | yes / yes / yes / yes | yes / yes / yes / yes |
| b06 | 0 | yes / yes / no / yes | yes / no / yes / no | yes / no / yes / no |
| b07 | 0 | yes / yes / no / yes | no / yes / yes / no | yes / yes / yes / no |
| b08 | 0 | yes / yes / no / yes | yes / yes / yes / yes | yes / yes / yes / yes |
| b09 | 12 | no / no / no / no | yes / yes / yes / yes | yes / yes / yes / yes |
| b10 | 4 | no / no / no / no | yes / yes / yes / yes | yes / yes / yes / yes |

## How to read this

- The checks ask whether a claim can be traced to a public record held in Golmok. A real event or a genuinely old restaurant that is not in this subset counts as unverified, so the measure favours the Golmok arm by design. It measures checkability, not general knowledge.
- 3 questions (b06, b07, b08) have no fitting event-restaurant pair in the graph. On those, declining to recommend is scored as correct ("abstention credit").
- **Without Golmok, the whole score is abstention credit.** Claude declined to recommend in 10/10 questions (no web access). Its passes are b06, b07, b08: 100% of its score.
- **With Golmok, Claude over-answered 2 of the 3 unanswerable questions** (b06, b07): it recommended something the graph cannot back within the question's limits instead of declining.
- **Flat files:** declined 1/10, over-answered 2 unanswerable question(s) (b06, b07); abstention credit is 11% of its score. The flat arm has the same records but no `NEAR` edges, so it must work out walking distance from coordinates by itself, with no shell to compute.

## Cost and time (totals over the 10 questions, from `bench/runs/*.json`)

| Arm | Score | Cost (USD) | Seconds | Turns |
|---|---:|---:|---:|---:|
| Without Golmok (no tools) | 0.225 | $1.99 | 157.5 | 37 |
| With Golmok (graph over MCP) | 0.9 | $3.86 | 339.3 | 83 |
| Flat files (same data, Read/Grep) | 0.925 | $3.69 | 266.5 | 54 |

When each arm ran, and under which notes:

| Arm | Ran (KST) | Agent notes |
|---|---|---|
| Without Golmok (no tools) | 2026-12-11T11:57 – 11:58 | none (no tools, empty folder) |
| With Golmok (graph over MCP) | 2026-12-11T14:47 – 14:48 | AGENT_NOTES.md at f673314 (round 3: weekday and evening rules, coverage, stop when nothing fits, get_schema on line 1) |
| Flat files (same data, Read/Grep) | 2026-12-11T14:53 – 14:54 | bench/flat_notes.md at 470d3c5 (round 3: the same coverage, date, evening and answer rules as AGENT_NOTES.md, worded for files) |

Caveats: one run per question per arm; the arms ran at different times, so latency and cost include load differences; we did not measure tokens. Treat cost and time as indicative, not a benchmark result.

- "Fits in graph" is how many event–restaurant pairs in the graph satisfy the question.
- One run per question per arm; answers vary between runs. n = 10 is small.
- The with and flat arms both ran in round 3 (2026-12-11 afternoon) against the current graph, under notes with the same rules (`AGENT_NOTES.md` and `bench/flat_notes.md`, which differ only in tools and wording). The with arm ran alongside the multi-hop runs, so its time includes that load. The without arm has no notes; it was recorded in the morning against the first build (same records) and is re-scored with the weekday-aware check. Earlier runs of both data arms are in git history.
- "Event is on that day": flat 10/10 vs graph 9/10 is one question, b07, which the graph cannot answer (no event near a Sinchon restaurant within 10 minutes). The graph arm said no Sinchon event fits but still named a restaurant; a half-answer fails the event check. The flat arm named an event that is on that day but more than 10 minutes from its restaurant, so it passes the event check and fails "structured answer passes graph checks". Neither arm is better at dates; on an unanswerable question this check rewards naming any event that is on.
- All arms ran under the author's normal Claude Code user settings (`claude -p` loads user-level skills and instructions). Some without-arm answers mention a browser skill they could not start; with no shell or web tools allowed, it could not run in any arm.

## Multi-hop mini-bench (round 3)

Four questions (`bench/questions_multihop.json`) that need chains of event → restaurant → event. Graph arm: Golmok over MCP with `AGENT_NOTES.md`; flat arm: the same records as files with `bench/flat_notes.md`, which carries the same coverage, date, evening and answer rules. Both arms ran at the same time (2026-12-11T14:45 – 14:48 KST), same model (`claude-opus-5-5`), 2 run(s) per question per arm. Scored by `score_multihop` in `bench/score.py`: the scorer finds the true answer by brute force over the graph's `NEAR` edges (not with the Cypher queries), then checks every stop and every walk.

| Check | Graph (Golmok over MCP) | Flat files (same data, Read/Grep) |
|---|---:|---:|
| Every stop is a real record (event or restaurant in the data) | 8/8 | 8/8 |
| Every walk is within the limit, every restaurant old enough, every event on (graph's own walkMin; stated minutes within 1 of it) | 8/8 | 8/8 |
| Every stop cites a source of that record | 8/8 | 8/8 |
| JSON answer passes (fewest legs / destinations / pair / declines) | 8/8 | 8/8 |
| **Average score (0–1)** | **1.0** | **1.0** |
| Total cost / time / turns | $2.96 / 280 s / 56 | $4.88 / 416 s / 38 |
| Per answer: cost / time / turns | $0.37 / 35.1 s / 7.0 | $0.61 / 52.1 s / 4.8 |

| # | Kind | What the graph holds | Graph (per run) | Flat (per run) |
|---|---|---|---|---|
| b11 | route | 2 legs | 1.0, 1.0 | 1.0, 1.0 |
| b12 | reach | seoul-157652, seoul-159756, seoul-159960 | 1.0, 1.0 | 1.0, 1.0 |
| b13 | shared | seoul-157652 + seoul-159756 | 1.0, 1.0 | 1.0, 1.0 |
| b14 | reach | nothing | 1.0, 1.0 | 1.0, 1.0 |

### Recorded cost per question (USD, each run)

| Question | Graph | Flat |
|---|---:|---:|
| b11 | $0.467, $0.448 | $0.820, $0.823 |
| b12 | $0.394, $0.329 | $0.670, $0.845 |
| b13 | $0.316, $0.274 | $0.610, $0.531 |
| b14 | $0.381, $0.354 | $0.289, $0.287 |

The graph saved about 39% query-time cost and 33% time in this recorded aggregate only. b14 is cheaper with flat files in both runs. Graph receives derived weekday fields, NEAR distance tables and indexes; flat uses raw records with Read/Grep/Glob and no calculation tools. Preprocessing cost is excluded. n=4 questions × 2 repeats is not 8 independent scenarios. Tokens, cache use and tool payload sizes were not recorded. A baseline with the same derived tables and a calculation tool remains unmeasured. No general graph-versus-SQL claim follows.


- n = 4 questions is tiny. The data is small too: on 2026-12-11 only 5 of the 39 events listed for that Friday have any chain at all, so these questions are close to the whole multi-hop space of this snapshot, and both arms can read all of it.
