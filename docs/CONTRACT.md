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

## mcp_session.json (optional)
```json
{"contractVersion": 1, "client": "Claude Code", "steps": [
  {"role": "user", "text": "..."},
  {"role": "tool_call", "tool": "read_cypher", "input": {"query": "..."}},
  {"role": "tool_result", "tool": "read_cypher", "output": "..."},
  {"role": "assistant", "text": "..."}
]}
```
