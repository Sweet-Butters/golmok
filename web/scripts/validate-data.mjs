// Validates web/public/data/*.json against docs/CONTRACT.md (contractVersion 1).
// Runs automatically before `npm run build` (prebuild). Exits 1 on any error.
// Unknown extra fields are accepted, and a new label or relationship type is a warning, not an error,
// so the core can add optional fields without breaking the web build.
import { readFileSync, existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { createHash } from "node:crypto";

const DIR = join(dirname(fileURLToPath(import.meta.url)), "..", "public", "data");
const CONTRACT = 1;
const LABELS = ["Event", "Venue", "District", "Kind", "Place", "Area", "Heritage", "Course", "Source", "Verification"];
const TYPES = ["HELD_AT", "IN_DISTRICT", "OF_KIND", "NEAR", "IN_AREA", "PART_OF", "HAS_HERITAGE", "HAS_STOP", "SOURCED_FROM", "SIMILAR_TO", "VERIFIES", "USED_SOURCE"];
const QIDS = ["tonight", "extend_course", "trust_audit"];

const errors = [];
const warnings = [];
const err = (m) => errors.push(m);
const warnOnce = new Set();
const warn = (m) => { if (!warnOnce.has(m)) { warnOnce.add(m); warnings.push(m); } };
// Deployment needs no CLI: the committed clone must match the committed .rl and every native file.
const STORE = join(DIR, "..", "store", "golmok");
const sha = (p) => createHash("sha256").update(readFileSync(p)).digest("hex");
try {
  const lock = JSON.parse(readFileSync(join(STORE, "store.lock.json"), "utf8"));
  const source = join(DIR, "..", "..", "..", "data", "golmok.rl");
  if (sha(source) !== lock.rl_sha256) err("browser store is stale; run scripts/export_browser_store.sh (or .ps1)");
  if (lock.relate_version !== "1.6.0") err("browser store requires Relate 1.6.0");
  for (const f of [...lock.files, lock.query_export]) {
    if (!/^(manifest\.json|graph\.json|wal\/[\w.-]+\.log|queries\.json)$/.test(f.path)) throw new Error("unexpected store path");
    const bytes = readFileSync(join(STORE, f.path));
    if (sha(join(STORE, f.path)) !== f.sha256 || (f.bytes != null && bytes.length !== f.bytes)) err(`browser store file mismatch: ${f.path}`);
  }
  const manifest = JSON.parse(readFileSync(join(STORE, "manifest.json"), "utf8"));
  if (manifest.codec !== "json" || manifest.checkpoint_lsn !== lock.checkpoint_lsn) err("browser clone codec/LSN mismatch");
} catch (e) { err(`browser store validation failed: ${e.message}; run scripts/export_browser_store.sh (or .ps1)`); }
// The opt-in Seoul subset is self-contained; deployment never needs the uncommitted 100 MB source.
try {
  const subset = join(DIR, "seoul");
  const manifest = JSON.parse(readFileSync(join(subset, "subset.manifest.json"), "utf8"));
  const lock = JSON.parse(readFileSync(join(subset, "store.lock.json"), "utf8"));
  let total = readFileSync(join(subset, "subset.manifest.json")).length;
  for (const f of manifest.files) {
    if (!/^(manifest\.json|graph\.json|wal\/[\w.-]+\.log|queries\.json|store\.lock\.json)$/.test(f.path)) throw new Error("unexpected Seoul subset path");
    const path = join(subset, f.path);
    const bytes = readFileSync(path);
    if (sha(path) !== f.sha256 || bytes.length !== f.bytes) err(`Seoul subset file mismatch: ${f.path}`);
    total += bytes.length;
  }
  if (total > 15 * 1024 * 1024) err("Seoul subset exceeds 15 MB uncompressed");
  if (manifest.counts.byLabel.Event !== 294 || manifest.counts.byLabel.Verification) err("Seoul subset must contain all 294 events and no re-check receipts");
  if (lock.nodes !== manifest.counts.nodes || lock.relationships !== manifest.counts.relationships || lock.rl_sha256 !== manifest.subset.sha256) err("Seoul subset lock/count mismatch");
  const native = JSON.parse(readFileSync(join(subset, "manifest.json"), "utf8"));
  if (native.codec !== "json" || native.checkpoint_lsn !== lock.checkpoint_lsn || lock.relate_version !== "1.6.0") err("Seoul clone codec/version/LSN mismatch");
  for (const f of [...lock.files, lock.query_export]) {
    if (!manifest.files.some(x => x.path === f.path && x.sha256 === f.sha256)) err(`Seoul lock checksum missing from manifest: ${f.path}`);
  }
  if (!manifest.tonightParity.every(p => p.identical)) err("Seoul Tonight parity failed");
} catch (e) { err(`Seoul subset validation failed: ${e.message}; run scripts/build_scale_web_subset.py`); }
const isScalar = (v) => v === null || ["string", "number", "boolean"].includes(typeof v);
const isNum = (v) => typeof v === "number" && Number.isFinite(v);
const isStr = (v) => typeof v === "string" && v.length > 0;

function load(name, optional = false) {
  const p = join(DIR, name);
  if (!existsSync(p)) {
    if (!optional) err(`${name}: missing`);
    return null;
  }
  try {
    const d = JSON.parse(readFileSync(p, "utf8").replace(/^﻿/, ""));
    if (d.contractVersion !== CONTRACT) err(`${name}: contractVersion must be ${CONTRACT}, got ${d.contractVersion}`);
    if (d.mock === true) warnings.push(`${name}: MOCK data (core has not exported real data yet)`);
    return d;
  } catch (e) {
    err(`${name}: invalid JSON (${e.message})`);
    return null;
  }
}

const graph = load("graph.json");
const questions = load("questions.json");
const meta = load("meta.json");
const session = load("mcp_session.json", true);
const verifySession = load("verify_session.json", true);
const bench = load("bench.json", true);
const vectors = load("vectors.json", true);

const nodeIds = new Set();
const edgeIds = new Set();
if (graph) {
  if (!Array.isArray(graph.nodes)) err("graph.json: nodes must be an array");
  if (!Array.isArray(graph.edges)) err("graph.json: edges must be an array");
  for (const [i, n] of [...(graph.nodes || []), ...(graph.verifications?.nodes || [])].entries()) {
    const at = `graph.json nodes[${i}] (${n?.id})`;
    if (!isStr(n.id)) { err(`${at}: id required`); continue; }
    if (nodeIds.has(n.id)) err(`${at}: duplicate id`);
    nodeIds.add(n.id);
    if (!isStr(n.label)) err(`${at}: label required`);
    else {
      if (!LABELS.includes(n.label)) warn(`graph.json: label ${n.label} is not in the contract list (shown with a default colour)`);
      if (!n.id.startsWith(n.label + ":")) err(`${at}: id must start with "${n.label}:"`);
    }
    if (!isStr(n.name)) err(`${at}: name required`);
    if ((n.lat == null) !== (n.lon == null)) err(`${at}: lat and lon must come together`);
    if (n.lat != null && (!isNum(n.lat) || !isNum(n.lon))) err(`${at}: lat/lon must be numbers`);
    if (n.props != null) {
      if (typeof n.props !== "object" || Array.isArray(n.props)) err(`${at}: props must be an object`);
      else for (const [k, v] of Object.entries(n.props)) if (!isScalar(v)) err(`${at}: props.${k} is not scalar`);
    }
  }
  for (const [i, e] of [...(graph.edges || []), ...(graph.verifications?.edges || [])].entries()) {
    const at = `graph.json edges[${i}] (${e?.id})`;
    if (!isStr(e.id)) { err(`${at}: id required`); continue; }
    if (edgeIds.has(e.id)) err(`${at}: duplicate id`);
    edgeIds.add(e.id);
    if (!isStr(e.type)) err(`${at}: type required`);
    else if (!TYPES.includes(e.type)) warn(`graph.json: relationship type ${e.type} is not in the contract list`);
    if (!nodeIds.has(e.source)) err(`${at}: source ${e.source} not in nodes`);
    if (!nodeIds.has(e.target)) err(`${at}: target ${e.target} not in nodes`);
    if (e.id !== `${e.type}:${e.source}->${e.target}`) err(`${at}: id must be "<TYPE>:<source>-><target>"`);
    if (e.props != null) for (const [k, v] of Object.entries(e.props)) if (!isScalar(v)) err(`${at}: props.${k} is not scalar`);
  }
}

if (questions) {
  const qs = questions.questions;
  if (!Array.isArray(qs)) err("questions.json: questions must be an array");
  const ids = (qs || []).map((q) => q.id);
  for (const id of QIDS) if (!ids.includes(id)) err(`questions.json: question "${id}" missing`);
  for (const q of qs || []) {
    const at = `questions.json [${q.id}]`;
    for (const k of ["id", "title", "questionEn", "cypher", "ranAt"]) if (!isStr(q[k])) err(`${at}: ${k} required`);
    if (!isNum(q.elapsedMs)) err(`${at}: elapsedMs must be a number`);
    if (q.params != null && typeof q.params !== "object") err(`${at}: params must be an object`);
    if (!Array.isArray(q.answers)) { err(`${at}: answers must be an array`); continue; }
    if (q.answers.length === 0) warnings.push(`${at}: no answers`);
    for (const a of q.answers) {
      const aat = `${at} answer rank ${a.rank}`;
      if (!isNum(a.rank)) err(`${aat}: rank must be a number`);
      if (!isStr(a.summaryEn)) err(`${aat}: summaryEn required`);
      if (a.score != null && !isNum(a.score)) err(`${aat}: score must be a number`);
      if (!a.path || !Array.isArray(a.path.nodeIds) || !Array.isArray(a.path.edgeIds)) { err(`${aat}: path.nodeIds and path.edgeIds required`); continue; }
      if (graph) {
        for (const id of a.path.nodeIds) if (!nodeIds.has(id)) err(`${aat}: path node ${id} not in graph.json`);
        for (const id of a.path.edgeIds) if (!edgeIds.has(id)) err(`${aat}: path edge ${id} not in graph.json`);
      }
      if (!Array.isArray(a.sources)) err(`${aat}: sources must be an array`);
      for (const s of a.sources || []) {
        if (!isStr(s.url)) err(`${aat}: source url required`);
        if (!isStr(s.publisher)) err(`${aat}: source publisher required`);
        if (!/^\d{4}-\d{2}-\d{2}/.test(s.retrievedOn || "")) err(`${aat}: source retrievedOn must be YYYY-MM-DD`);
        // optional: which facts came from this source ("a, b" string or ["a", "b"])
        if (s.fields != null && typeof s.fields !== "string" && !(Array.isArray(s.fields) && s.fields.every((f) => typeof f === "string")))
          err(`${aat}: source fields must be a string or an array of strings`);
      }
    }
  }
}

if (meta) {
  for (const k of ["relateVersion", "mode", "storePath", "builtAt"]) if (!isStr(meta[k])) err(`meta.json: ${k} required`);
  if (!meta.counts || !isNum(meta.counts.nodes) || !isNum(meta.counts.relationships)) err("meta.json: counts.nodes and counts.relationships required");
  if (meta.indexes != null && !Array.isArray(meta.indexes)) err("meta.json: indexes must be an array");
}

for (const [file, transcript] of [["mcp_session.json", session], ["verify_session.json", verifySession]]) {
  if (!transcript) continue;
  if (!Array.isArray(transcript.steps)) err(`${file}: steps must be an array`);
  for (const [i, s] of (transcript.steps || []).entries()) {
    const at = `${file} steps[${i}]`;
    if (!["user", "assistant", "tool_call", "tool_result"].includes(s.role)) err(`${at}: unknown role ${s.role}`);
    if ((s.role === "user" || s.role === "assistant") && typeof s.text !== "string") err(`${at}: text required`);
    if (s.role === "tool_call" && !isStr(s.tool)) err(`${at}: tool required`);
    if (s.role === "tool_result" && s.output == null) err(`${at}: output required`);
  }
}

if (bench) {
  // shape owned by the core contract: questions[].{id, questionEn, without, with}, each arm {answerText, score, checks}
  if (!Array.isArray(bench.questions) || !bench.questions.length) err("bench.json: questions must be a non-empty array");
  for (const [i, q] of (bench.questions || []).entries()) {
    const at = `bench.json questions[${i}] (${q?.id})`;
    if (!isStr(q.id) || !isStr(q.questionEn)) err(`${at}: id and questionEn required`);
    for (const k of ["without", "with", "flat"]) {
      const a = q[k];
      if (k === "flat" && a == null) continue; // optional third arm: same data as flat files, no graph
      if (!a || typeof a !== "object") { err(`${at}: ${k} required`); continue; }
      if (typeof a.answerText !== "string") err(`${at}: ${k}.answerText required`);
      if (!isNum(a.score) || a.score < 0 || a.score > 1) err(`${at}: ${k}.score must be 0..1`);
      if (!a.checks || typeof a.checks !== "object") err(`${at}: ${k}.checks required`);
      else for (const [c, v] of Object.entries(a.checks)) if (v !== null && typeof v !== "boolean") err(`${at}: ${k}.checks.${c} must be boolean or null`);
    }
  }
}

if (bench?.summary) for (const k of ["withoutAvg", "withAvg", "flatAvg"])
  if (bench.summary[k] != null && !isNum(bench.summary[k])) err(`bench.json: summary.${k} must be a number`);

if (vectors) {
  // optional stored embeddings for in-browser vector SEARCH: {dims?, vectors: {nodeId: number[] | base64} | [{id, embedding}]}
  const v = vectors.vectors;
  const list = Array.isArray(v) ? v.map((x) => [x?.id, x?.embedding ?? x?.vector]) : v && typeof v === "object" ? Object.entries(v) : null;
  if (!list) err("vectors.json: vectors must be an object {nodeId: vector} or an array of {id, embedding}");
  else {
    let dims = vectors.dims ?? null;
    for (const [id, vec] of list.slice(0, 5000)) {
      if (!isStr(id)) { err("vectors.json: every vector needs a node id"); break; }
      if (graph && !nodeIds.has(id)) warn(`vectors.json: ${id} is not in graph.json (ignored in the browser)`);
      const n = Array.isArray(vec) ? vec.length : typeof vec === "string" ? Math.floor((vec.length * 3) / 4 / 4) : -1;
      if (n <= 0) { err(`vectors.json: ${id} has no vector`); break; }
      if (Array.isArray(vec) && dims != null && n !== dims) { err(`vectors.json: ${id} has ${n} dims, expected ${dims}`); break; }
      dims ??= n;
    }
  }
}

for (const w of warnings) console.warn(`warn: ${w}`);
if (errors.length) {
  for (const e of errors.slice(0, 50)) console.error(`error: ${e}`);
  if (errors.length > 50) console.error(`... and ${errors.length - 50} more`);
  console.error(`validate-data: FAILED with ${errors.length} error(s)`);
  process.exit(1);
}
console.log(`validate-data: OK (${nodeIds.size} nodes, ${edgeIds.size} edges, ${questions?.questions?.length ?? 0} questions${session ? ", session" : ""}${bench ? ", bench" : ""}${vectors ? ", vectors" : ""})`);
