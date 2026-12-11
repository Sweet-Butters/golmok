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
