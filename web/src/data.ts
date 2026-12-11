// Types and loading for the files described in docs/CONTRACT.md (contractVersion 1).
// The UI only reads these files; it never computes answers itself.

export type Scalar = string | number | boolean | null;

export interface GNode {
  id: string;
  label: string;
  name: string;
  nameKo?: string;
  lat?: number;
  lon?: number;
  props?: Record<string, Scalar>;
}
export interface GEdge {
  id: string;
  type: string;
  source: string;
  target: string;
  props?: Record<string, Scalar>;
}
export interface Graph {
  contractVersion: number;
  mock?: boolean;
  nodes: GNode[];
  edges: GEdge[];
  verifications?: { nodes: GNode[]; edges: GEdge[] };
}
export interface Verification {
  id: string; factId: string; outcome: "confirmed" | "changed" | "unreachable";
  checkedAt: string; checker: string; method?: string; note: string; url: string;
  fieldsChecked?: string;
}
export interface SourceRef {
  url: string;
  publisher: string;
  retrievedOn: string;
  /** Optional: which facts came from this source, "a, b" or ["a", "b"]. */
  fields?: string | string[];
}
/** bench.json, shape owned by the core contract (docs/CONTRACT.md "bench.json"). */
export interface BenchArm {
  answerText: string;
  score: number;
  checks: Record<string, boolean | null>;
  [k: string]: unknown;
}
export interface Bench {
  contractVersion: number;
  mock?: boolean;
  ranAt?: string;
  model?: string;
  date?: string;
  client?: string;
  checks?: string[];
  /** `flat` (optional): the same data as flat files, no graph. Unknown extra fields are ignored. */
  questions: { id: string; questionEn: string; without: BenchArm; with: BenchArm; flat?: BenchArm; [k: string]: unknown }[];
  summary?: { withoutAvg?: number; withAvg?: number; flatAvg?: number; n?: number; [k: string]: unknown };
  /** optional honest footnotes from the core (string or list) */
  notes?: string | string[];
  arms?: Record<string, { label?: string; description?: string; [k: string]: unknown }>;
  /** optional (round 3): multi-hop questions, graph vs flat; an object {questions, summary, notes} or a list of questions */
  multihop?: unknown;
  [k: string]: unknown;
}
export interface Answer {
  rank: number;
  summaryEn: string;
  score?: number;
  path: { nodeIds: string[]; edgeIds: string[] };
  sources: SourceRef[];
  verifications?: Verification[];
}
export interface Question {
  id: string;
  title: string;
  questionEn: string;
  questionKo?: string;
  cypher: string;
  params?: Record<string, unknown>;
  ranAt: string;
  elapsedMs: number;
  answers: Answer[];
}
export interface Questions {
  contractVersion: number;
  mock?: boolean;
  questions: Question[];
  verifications?: Verification[];
}
export interface Meta {
  contractVersion: number;
  mock?: boolean;
  relateVersion: string;
  mode: string;
  storePath: string;
  builtAt: string;
  counts: { nodes: number; relationships: number; byLabel?: Record<string, number>; byType?: Record<string, number> };
  indexes?: { name: string; kind: string; dims?: number }[];
  embeddingModel?: string;
  /** the date the questions are asked for (a query parameter) */
  asOfDate?: string;
  /** optional: when the source records were retrieved */
  snapshotDate?: string;
  [k: string]: unknown;
}
export interface SessionStep {
  role: "user" | "assistant" | "tool_call" | "tool_result";
  text?: string;
  tool?: string;
  input?: unknown;
  output?: unknown;
}
export interface Session {
  contractVersion: number;
  mock?: boolean;
  client?: string;
  steps: SessionStep[];
}

export interface Data {
  graph: Graph;
  questions: Questions;
  meta: Meta;
  session: Session | null;
  verifySession: Session | null;
  bench: Bench | null;
  /** The native store has a vector index, so offer the vector SEARCH example. */
  hasVectors: boolean;
  nodeById: Map<string, GNode>;
  edgeById: Map<string, GEdge>;
  isMock: boolean;
}

async function getJson<T>(name: string, optional = false): Promise<T | null> {
  const res = await fetch(`./data/${name}`, { cache: "no-cache" });
  if (!res.ok) {
    if (optional) return null;
    throw new Error(`Could not load data/${name} (HTTP ${res.status})`);
  }
  return (await res.json()) as T;
}

export async function loadData(): Promise<Data> {
  const [graph, questions, meta, session, bench, verifySession] = await Promise.all([
    getJson<Graph>("graph.json"),
    getJson<Questions>("questions.json"),
    getJson<Meta>("meta.json"),
    getJson<Session>("mcp_session.json", true).catch(() => null),
    getJson<Bench>("bench.json", true).catch(() => null),
    getJson<Session>("verify_session.json", true).catch(() => null),
  ]);
  const g = graph!;
  // The native clone already contains embeddings; vectors.json is only used by the OPFS-unavailable fallback.
  const hasVectors = (meta!.indexes ?? []).some((i) => i.kind === "vector");
  return {
    hasVectors,
    graph: g,
    questions: questions!,
    meta: meta!,
    session,
    verifySession,
    bench,
    nodeById: new Map(g.nodes.map((n) => [n.id, n])),
    edgeById: new Map(g.edges.map((e) => [e.id, e])),
    isMock: !!(g.mock || questions!.mock || meta!.mock || session?.mock),
  };
}

/** Coordinates of a node; an Event without its own lat/lon falls back to its HELD_AT venue. */
export function coordsOf(d: Data, n: GNode): [number, number] | null {
  if (typeof n.lat === "number" && typeof n.lon === "number") return [n.lat, n.lon];
  const held = d.graph.edges.find((e) => e.source === n.id && e.type === "HELD_AT");
  const v = held && d.nodeById.get(held.target);
  if (v && typeof v.lat === "number" && typeof v.lon === "number") return [v.lat, v.lon];
  return null;
}

/** Whole days between a YYYY-MM-DD date and the reference ISO timestamp (the query's ranAt). */
export function ageDays(retrievedOn: string, ref: string): number {
  const a = Date.parse(retrievedOn.slice(0, 10) + "T00:00:00Z");
  const b = Date.parse(ref.slice(0, 10) + "T00:00:00Z");
  return Math.round((b - a) / 864e5);
}

export const STALE_DAYS = 30;

export const LABEL_COLORS: Record<string, string> = {
  Event: "#fbbf24",
  Venue: "#a78bfa",
  Place: "#fb7185",
  Source: "#38bdf8",
  Course: "#34d399",
  Heritage: "#2dd4bf",
  Area: "#a3e635",
  District: "#94a3b8",
  Kind: "#f0abfc",
};
export const LABEL_ORDER = ["Event", "Venue", "Place", "Source", "Course", "Heritage", "Area", "District", "Kind"];
export const colorOf = (label: string) => LABEL_COLORS[label] ?? "#cbd5e1";

/** Short human text for a hop, e.g. "5 min walk". */
export function hopText(e: GEdge): string {
  const p = e.props ?? {};
  switch (e.type) {
    case "NEAR":
      if (typeof p.walkMin === "number") return `${p.walkMin} min est. walk`;
      if (typeof p.meters === "number") return `${p.meters} m straight-line`;
      return "nearby";
    case "HELD_AT": return "held at";
    case "WALK": return typeof p.walkMin === "number" ? `${p.walkMin} min est. walk (computed)` : "walk (computed)";
    case "SOURCED_FROM": return "sourced from";
    case "HAS_STOP": return typeof p.order === "number" ? `stop ${p.order}` : "has stop";
    case "HAS_HERITAGE": return "heritage";
    case "OF_KIND": return "kind";
    case "IN_DISTRICT": return "in district";
    case "IN_AREA": return "in area";
    case "PART_OF": return "part of";
    case "SIMILAR_TO": return typeof p.score === "number" ? `similar ${p.score}` : "similar";
    default: return e.type.toLowerCase();
  }
}

export const esc = (s: unknown) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);

/** Public licence dataset page for the LOCALDATA files (data.go.kr 15045016, general restaurants). */
export const LICENCE_DATASET = "https://www.data.go.kr/data/15045016/fileData.do";
/** Source pages known to fail for visitors (checked 2026-12-12). The stored Source nodes keep the original URL. */
const DEAD_VISITSEOUL = ["/48932", "/48933"];

/** Official pages that exist only in Korean (Seoul culture portal, Seoul Open Data Plaza). */
const koreanPage = (url: string) => /^https?:\/\/(culture\.seoul\.go\.kr|data\.seoul\.go\.kr)\//.test(url);

/** A short note to show next to a source link that does not open for visitors, or "" when the link works. */
export function linkNote(url: string): string {
  if (/^https?:\/\/file\.localdata\.go\.kr\//.test(url))
    return ` <span class="link-note">LOCALDATA blocks direct links; the same licence dataset: <a href="${LICENCE_DATASET}" target="_blank" rel="noopener noreferrer">data.go.kr/data/15045016</a></span>`;
  if (/^https?:\/\/english\.visitseoul\.net\//.test(url) && DEAD_VISITSEOUL.some((id) => url.endsWith(id)))
    return ` <span class="link-note">This Visit Seoul page now returns 404 (checked 2026-12-12); the place name was taken from it on the retrieval date.</span>`;
  return koreanPage(url) ? ` <span class="lang-hint">(page in Korean)</span>` : "";
}

/** "license_date, name_ko" | ["license_date"] → ["license date", "name ko"]; [] when absent. */
export function fieldList(f: SourceRef["fields"]): string[] {
  if (f == null) return [];
  const arr = Array.isArray(f) ? f : String(f).split(",");
  return arr.map((x) => x.trim()).filter(Boolean);
}
export const prettyField = (f: string) => f.replace(/_/g, " ").replace(/([a-z])([A-Z])/g, "$1 $2").toLowerCase();

const str = (v: unknown) => (typeof v === "string" && v.trim() ? v.trim() : null);

/**
 * English-first display name, plus the Korean original when it differs.
 * `how` says where the English came from: props.nameEnSource (or the older props.nameSource),
 * e.g. "machine-translated" → "mt", "romanized by Golmok" → "rom", "public source" / official → null.
 */
export function names(n: GNode): { en: string; ko: string | null; how: "mt" | "rom" | null } {
  const p = n.props ?? {};
  // strip a trailing "[한국어]" some exports append to the English name
  const en = (str(p.nameEn) ?? n.name).replace(/\s*\[[^\]]*[\uac00-\ud7a3][^\]]*\]\s*$/, "") || n.name;
  const ko = str(n.nameKo);
  const src = (str(p.nameEnSource) ?? str(p.nameSource) ?? "").toLowerCase();
  const how = /machine|\bmt\b|translat/.test(src) ? "mt" : /romani[sz]/.test(src) ? "rom" : null;
  return { en, ko: ko && ko !== en ? ko : null, how };
}

/** Years in business if the node carries it (optional, display only). */
export function yearsOf(n: GNode): number | null {
  const p = n.props ?? {};
  for (const k of ["yearsInBusiness", "yearsOpen"]) if (typeof p[k] === "number") return p[k] as number;
  return null;
}
export function sinceOf(n: GNode): string | null {
  const p = n.props ?? {};
  return str(p.licensedSince) ?? (typeof p.since === "number" ? String(p.since) : null);
}

/** extend_course: the stop → venue walk the query computed (answers[].walk), drawn dashed because it is not an edge. */
export function walkOf(a: Answer): { fromNodeId: string; toNodeId: string; meters: number | null; walkMin: number | null } | null {
  const w = (a as unknown as Record<string, unknown>).walk as Record<string, unknown> | undefined;
  if (!w || typeof w.fromNodeId !== "string" || typeof w.toNodeId !== "string") return null;
  return { fromNodeId: w.fromNodeId, toNodeId: w.toNodeId, meters: typeof w.meters === "number" ? w.meters : null, walkMin: typeof w.walkMin === "number" ? w.walkMin : null };
}

/** The computed walk as an edge-like object, id "WALK:<from>-><to>" (not in graph.json). */
export function walkEdge(a: Answer): GEdge | null {
  const w = walkOf(a);
  if (!w) return null;
  return { id: `WALK:${w.fromNodeId}->${w.toNodeId}`, type: "WALK", source: w.fromNodeId, target: w.toNodeId, props: { meters: w.meters, walkMin: w.walkMin } };
}
