// Rebuilds the exported graph.json inside an in-memory Relate database (WASM),
// so the page can re-run the exported Cypher live. Pure: no DOM, no imports.

export interface ExecDb {
  execute(query: string, params_json?: string | null, options?: unknown): string;
}
interface GNodeLite { id: string; label: string; name: string; nameKo?: string; lat?: number; lon?: number; props?: Record<string, unknown> }
interface GEdgeLite { id: string; type: string; source: string; target: string; props?: Record<string, unknown> }
export interface GraphLite { nodes: GNodeLite[]; edges: GEdgeLite[] }

const IDENT = /^[A-Za-z_][A-Za-z0-9_]*$/;
const DATE = /^\d{4}-\d{2}-\d{2}$/;
const q = (s: string) => (IDENT.test(s) ? s : "`" + s.replace(/`/g, "``") + "`");

function run(db: ExecDb, query: string, params?: unknown) {
  const env = JSON.parse(db.execute(query, params === undefined ? null : JSON.stringify(params)));
  if (env.error) throw new Error(`${env.error}\n-- while running: ${query.slice(0, 160)}`);
  return env;
}

/** Load nodes and relationships; returns counts. Date-shaped strings (YYYY-MM-DD) become Cypher dates. */
export function loadGraph(db: ExecDb, g: GraphLite): { nodes: number; relationships: number } {
  // nodes, grouped by label set (primary label + props.extraLabels)
  const groups = new Map<string, Record<string, unknown>[]>();
  const nodeDateKeys = new Map<string, Set<string>>(); // label set → keys with date values
  for (const n of g.nodes) {
    const props: Record<string, unknown> = { ...(n.props ?? {}) };
    const extra = String(props.extraLabels ?? "").split(",").map((s) => s.trim()).filter(Boolean);
    delete props.extraLabels;
    const labels = [n.label, ...extra].map(q).join(":");
    const dates: Record<string, string> = {};
    for (const [k, v] of Object.entries(props)) if (typeof v === "string" && DATE.test(v)) { dates[k] = v; delete props[k]; }
    if (!nodeDateKeys.has(labels)) nodeDateKeys.set(labels, new Set());
    Object.keys(dates).forEach((k) => nodeDateKeys.get(labels)!.add(k));
    const row = {
      gid: n.id,
      core: { ...props, id: n.id.slice(n.id.indexOf(":") + 1), name: n.name, nameKo: n.nameKo ?? null, lat: n.lat ?? null, lon: n.lon ?? null },
      dates,
    };
    if (!groups.has(labels)) groups.set(labels, []);
    groups.get(labels)!.push(row);
  }
  for (const [labels, rows] of groups) {
    const dateSets = [...(nodeDateKeys.get(labels) ?? [])].map((k) => `n.${q(k)} = CASE WHEN r.dates.${q(k)} IS NULL THEN null ELSE date(r.dates.${q(k)}) END`);
    run(db, `UNWIND $rows AS r CREATE (n:${labels}) SET n = r.core, n.gid = r.gid${dateSets.length ? ", " + dateSets.join(", ") : ""}`, { rows });
  }
  for (const L of new Set(g.nodes.map((n) => n.label))) {
    try { run(db, `CREATE INDEX ${q("gid_" + L)} IF NOT EXISTS FOR (n:${q(L)}) ON (n.gid)`); } catch { /* index is an optimisation only */ }
  }
  // relationships, grouped by (source label, type, target label) so lookups use the label index
  const lab = (id: string) => id.slice(0, id.indexOf(":"));
  const rels = new Map<string, Record<string, unknown>[]>();
  const relDateKeys = new Map<string, Set<string>>();
  for (const e of g.edges) {
    const key = `${lab(e.source)}|${e.type}|${lab(e.target)}`;
    const props: Record<string, unknown> = { ...(e.props ?? {}) };
    const dates: Record<string, string> = {};
    for (const [k, v] of Object.entries(props)) if (typeof v === "string" && DATE.test(v)) { dates[k] = v; delete props[k]; }
    if (!relDateKeys.has(key)) relDateKeys.set(key, new Set());
    Object.keys(dates).forEach((k) => relDateKeys.get(key)!.add(k));
    if (!rels.has(key)) rels.set(key, []);
    rels.get(key)!.push({ s: e.source, t: e.target, props, dates });
  }
  for (const [key, rows] of rels) {
    const [sl, type, tl] = key.split("|");
    const dateSets = [...(relDateKeys.get(key) ?? [])].map((k) => `x.${q(k)} = CASE WHEN r.dates.${q(k)} IS NULL THEN null ELSE date(r.dates.${q(k)}) END`);
    run(db, `UNWIND $rows AS r MATCH (a:${q(sl)} {gid: r.s}) MATCH (b:${q(tl)} {gid: r.t}) CREATE (a)-[x:${q(type)}]->(b) SET x = r.props${dateSets.length ? ", " + dateSets.join(", ") : ""}`, { rows });
  }
  const nodes = run(db, "MATCH (n) RETURN count(n) AS c").rows[0].c;
  const relationships = run(db, "MATCH ()-[r]->() RETURN count(r) AS c").rows[0].c;
  return { nodes, relationships };
}

/**
 * The same full-text indexes the core builds (golmok/build.py), plus a `location` point on every node with
 * lat/lon so `point.distance(a.location, b.location)` works as it does on data/golmok.rl.
 */
export function addSearchIndexes(db: ExecDb) {
  run(db, "MATCH (n) WHERE n.lat IS NOT NULL AND n.lon IS NOT NULL SET n.location = point({latitude: n.lat, longitude: n.lon})");
  for (const ddl of [
    "CREATE FULLTEXT INDEX event_text IF NOT EXISTS FOR (e:Event) ON EACH [e.name, e.nameKo, e.nameRomanized, e.kind, e.kindKo, e.venueKo, e.schedule]",
    "CREATE FULLTEXT INDEX place_text IF NOT EXISTS FOR (p:Place) ON EACH [p.name, p.nameKo, p.category, p.addressKo]",
  ]) {
    try { run(db, ddl); } catch { /* full-text is optional for the fixed queries */ }
  }
}

/**
 * Optional web/public/data/vectors.json: stored embeddings exported by the core. Accepted shapes:
 *   {"dims": 384, "vectors": {"Event:seoul-1": [0.1, …], …}}
 *   {"dims": 384, "vectors": [{"id": "Event:seoul-1", "embedding": [0.1, …]}, …]}
 * A vector may also be a base64 string of little-endian float32 values. Ids are graph.json node ids.
 */
export interface VectorFile {
  dims?: number;
  model?: string;
  vectors: Record<string, number[] | string> | { id: string; embedding?: number[] | string; vector?: number[] | string }[];
}
function decodeVec(v: number[] | string | undefined): number[] | null {
  if (Array.isArray(v)) return v;
  if (typeof v !== "string") return null;
  const bin = atob(v);
  const buf = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) buf[i] = bin.charCodeAt(i);
  return Array.from(new Float32Array(buf.buffer, 0, Math.floor(buf.length / 4)));
}
const VECTOR_INDEXES: Record<string, { name: string; filter: string }> = {
  Event: { name: "event_embedding", filter: "WITH [n.free, n.startDate, n.endDate]" },
  Place: { name: "place_embedding", filter: "WITH [n.type, n.yearsInBusiness]" },
};
export function loadVectors(db: ExecDb, f: VectorFile): { loaded: number; indexes: string[] } {
  const entries: [string, number[]][] = [];
  if (Array.isArray(f.vectors)) {
    for (const x of f.vectors) { const v = decodeVec(x.embedding ?? x.vector); if (x.id && v) entries.push([x.id, v]); }
  } else if (f.vectors && typeof f.vectors === "object") {
    for (const [id, x] of Object.entries(f.vectors)) { const v = decodeVec(x); if (v) entries.push([id, v]); }
  }
  const byLabel = new Map<string, { g: string; v: number[] }[]>();
  for (const [g, v] of entries) {
    const L = g.slice(0, g.indexOf(":"));
    if (!IDENT.test(L)) continue;
    if (!byLabel.has(L)) byLabel.set(L, []);
    byLabel.get(L)!.push({ g, v });
  }
  const indexes: string[] = [];
  let loaded = 0;
  for (const [L, rows] of byLabel) {
    const dims = f.dims ?? rows[0].v.length;
    for (let i = 0; i < rows.length; i += 200)
      run(db, `UNWIND $rows AS r MATCH (n:${q(L)} {gid: r.g}) SET n.embedding = r.v`, { rows: rows.slice(i, i + 200) });
    loaded += rows.length;
    const spec = VECTOR_INDEXES[L] ?? { name: L.toLowerCase() + "_embedding", filter: "" };
    const opts = `OPTIONS {indexConfig: {\`vector.dimensions\`: ${dims}, \`vector.similarity_function\`: 'cosine'}}`;
    try {
      run(db, `CREATE VECTOR INDEX ${q(spec.name)} IF NOT EXISTS FOR (n:${q(L)}) ON (n.embedding) ${spec.filter} ${opts}`);
    } catch {
      run(db, `CREATE VECTOR INDEX ${q(spec.name)} IF NOT EXISTS FOR (n:${q(L)}) ON (n.embedding) ${opts}`);
    }
    indexes.push(spec.name);
  }
  return { loaded, indexes };
}
