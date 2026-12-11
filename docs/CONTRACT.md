# Golmok data contract (core → web UI)

The core (Python + Relate) writes these files; the web UI only reads them.
The UI never talks to Relate directly: it shows results **exported from the real `data/golmok.rl`**.
Both sides must follow this file. Change it only by agreement, and bump `contractVersion`.

contractVersion: 1

## Files (all UTF-8 JSON, written by `python -m golmok export`)

| Path | Purpose |
|---|---|
| `web/public/data/graph.json` | Whole graph (small: ~600 nodes, ~2,000 edges) |
| `web/public/data/questions.json` | The 3 fixed questions with their Cypher, results and paths |
| `web/public/data/meta.json` | Build facts for the "How it uses Relate" panel |
| `web/public/data/mcp_session.json` | Optional: a recorded Claude Code ↔ Relate MCP session |
| `web/public/data/bench.json` | Optional: without-Golmok vs with-Golmok benchmark results (see below) |

## IDs
- Node id: `"<Label>:<sourceId>"`, e.g. `"Event:evt_0123"`, `"Place:p_045"`, `"District:Jongno-gu"`.
- Edge id: `"<TYPE>:<sourceNodeId>-><targetNodeId>"`.

## Labels and relationship types
Labels: `Event, Venue, District, Kind, Place, Area, Heritage, Course, Source`.
Types: `HELD_AT, IN_DISTRICT, OF_KIND, NEAR, IN_AREA, PART_OF, HAS_HERITAGE, HAS_STOP, SOURCED_FROM, SIMILAR_TO`.

## graph.json
```json
{
  "contractVersion": 1,
  "nodes": [
    {"id": "Event:evt_0123", "label": "Event",
     "name": "Gugak Night Concert", "nameKo": "국악 야간 공연",
     "lat": 37.57, "lon": 126.98,
     "props": {"startDate": "2026-12-11", "endDate": "2026-12-20", "free": true, "kind": "traditional music"}}
  ],
  "edges": [
    {"id": "NEAR:Event:evt_0123->Place:p_045", "type": "NEAR",
     "source": "Event:evt_0123", "target": "Place:p_045",
     "props": {"meters": 380, "walkMin": 5}}
  ]
}
```
`name` is English (or romanized) and always present; `nameKo`, `lat`, `lon` are optional.
`props` holds only scalar values (string, number, boolean, null).

## questions.json
```json
{
  "contractVersion": 1,
  "questions": [
    {
      "id": "tonight",
      "title": "Tonight",
      "questionEn": "Free traditional music or exhibitions tonight, plus a 30+ year-old restaurant within a 7-minute walk, with sources",
      "questionKo": "오늘 무료 전통음악/전시 + 걸어서 7분 안의 30년 넘은 식당, 출처 포함",
      "cypher": "<exact text of queries/01_tonight.cypher>",
      "params": {"date": "2026-12-11"},
      "ranAt": "2026-12-11T15:00:00+09:00",
      "elapsedMs": 3.1,
      "answers": [
        {
          "rank": 1,
          "summaryEn": "Gugak Night Concert at X Hall → 5 min walk → Y Restaurant (since 1978)",
          "score": 0.82,
          "path": {
            "nodeIds": ["Event:evt_0123", "Venue:v_010", "Place:p_045", "Source:s_003"],
            "edgeIds": ["HELD_AT:Event:evt_0123->Venue:v_010", "NEAR:Event:evt_0123->Place:p_045", "SOURCED_FROM:Place:p_045->Source:s_003"]
          },
          "sources": [{"url": "https://...", "publisher": "Seoul Open Data", "retrievedOn": "2026-11-05"}]
        }
      ]
    }
  ]
}
```
Question ids: `tonight`, `extend_course`, `trust_audit`. Every id in `path` must exist in `graph.json`.
`path.nodeIds` are listed in hop order. `cypher` starts with a comment line naming its file (`// queries/01_tonight.cypher`).

Optional answer fields (contractVersion stays 1; the UI hides what is missing):
- `sources[].fields` — which facts came from this source (comma-separated), `sources[].retrievedOn` — `YYYY-MM-DD`,
  `sources[].forNode` — the node the source backs, `sources[].recheckDays` — that source's re-check period in days.
- `labelsEn` — English/romanized labels (`kind`, `event`, `venue`, `place`, `course`) to show next to Korean titles.
- `route`, `status` (`ongoing`/`upcoming`) on `extend_course`; `audit {facts, staleFacts, oldestDays, newestDays,
  recheckDays, sourceKind, needsRecheck}` on `trust_audit`.
- Staleness is per source: `Source.props.recheckDays` in `graph.json` (event listings 14, licence records 365,
  tourism data and official pages 180). A fact is stale when `retrievedOn` is older than that before the date.

## meta.json
```json
{
  "contractVersion": 1,
  "relateVersion": "1.6.0",
  "mode": "single file",
  "storePath": "data/golmok.rl",
  "builtAt": "2026-12-11T15:00:00+09:00",
  "counts": {"nodes": 612, "relationships": 1987, "byLabel": {"Event": 209}, "byType": {"NEAR": 233}},
  "indexes": [{"name": "event_embedding", "kind": "vector", "dims": 384}],
  "embeddingModel": "<model name>"
}
```

## bench.json (optional)
```json
{"contractVersion": 1, "ranAt": "...", "model": "...", "date": "2026-12-11",
 "questions": [{"id": "b01", "questionEn": "...",
   "without": {"answerText": "...", "score": 0.25, "checks": {"ongoing": false, "oldRestaurant": false, "publicSource": false, "verified": false}},
   "with":    {"answerText": "...", "score": 1.0,  "checks": {"ongoing": true, "oldRestaurant": true, "publicSource": true, "verified": true}}}],
 "summary": {"withoutAvg": 0.2, "withAvg": 0.9}}
```
`score` is the share of the four checks that pass (0..1). `checks` values are booleans, or `null` when a check
does not apply to that question.

## mcp_session.json (optional)
```json
{"contractVersion": 1, "client": "Claude Code", "steps": [
  {"role": "user", "text": "..."},
  {"role": "tool_call", "tool": "read_cypher", "input": {"query": "..."}},   // Cypher is in input.query
  {"role": "tool_result", "tool": "read_cypher", "output": "..."},
  {"role": "assistant", "text": "..."}
]}
```
