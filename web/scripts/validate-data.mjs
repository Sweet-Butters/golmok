// Validates web/public/data/*.json against docs/CONTRACT.md (contractVersion 1).
// Runs automatically before `npm run build` (prebuild). Exits 1 on any error.
import { readFileSync, existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const DIR = join(dirname(fileURLToPath(import.meta.url)), "..", "public", "data");
const CONTRACT = 1;
const LABELS = ["Event", "Venue", "District", "Kind", "Place", "Area", "Heritage", "Course", "Source"];
const TYPES = ["HELD_AT", "IN_DISTRICT", "OF_KIND", "NEAR", "IN_AREA", "PART_OF", "HAS_HERITAGE", "HAS_STOP", "SOURCED_FROM", "SIMILAR_TO"];
const QIDS = ["tonight", "extend_course", "trust_audit"];

const errors = [];
const warnings = [];
const err = (m) => errors.push(m);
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
const bench = load("bench.json", true);

const nodeIds = new Set();
const edgeIds = new Set();
if (graph) {
  if (!Array.isArray(graph.nodes)) err("graph.json: nodes must be an array");
  if (!Array.isArray(graph.edges)) err("graph.json: edges must be an array");
  for (const [i, n] of (graph.nodes || []).entries()) {
    const at = `graph.json nodes[${i}] (${n?.id})`;
    if (!isStr(n.id)) { err(`${at}: id required`); continue; }
    if (nodeIds.has(n.id)) err(`${at}: duplicate id`);
    nodeIds.add(n.id);
    if (!LABELS.includes(n.label)) err(`${at}: unknown label ${n.label}`);
    else if (!n.id.startsWith(n.label + ":")) err(`${at}: id must start with "${n.label}:"`);
    if (!isStr(n.name)) err(`${at}: name required`);
    if ((n.lat == null) !== (n.lon == null)) err(`${at}: lat and lon must come together`);
    if (n.lat != null && (!isNum(n.lat) || !isNum(n.lon))) err(`${at}: lat/lon must be numbers`);
    if (n.props != null) {
      if (typeof n.props !== "object" || Array.isArray(n.props)) err(`${at}: props must be an object`);
      else for (const [k, v] of Object.entries(n.props)) if (!isScalar(v)) err(`${at}: props.${k} is not scalar`);
    }
  }
  for (const [i, e] of (graph.edges || []).entries()) {
    const at = `graph.json edges[${i}] (${e?.id})`;
    if (!isStr(e.id)) { err(`${at}: id required`); continue; }
    if (edgeIds.has(e.id)) err(`${at}: duplicate id`);
    edgeIds.add(e.id);
    if (!TYPES.includes(e.type)) err(`${at}: unknown type ${e.type}`);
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

if (session) {
  if (!Array.isArray(session.steps)) err("mcp_session.json: steps must be an array");
  for (const [i, s] of (session.steps || []).entries()) {
    const at = `mcp_session.json steps[${i}]`;
    if (!["user", "assistant", "tool_call", "tool_result"].includes(s.role)) err(`${at}: unknown role ${s.role}`);
    if ((s.role === "user" || s.role === "assistant") && typeof s.text !== "string") err(`${at}: text required`);
    if (s.role === "tool_call" && !isStr(s.tool)) err(`${at}: tool required`);
    if (s.role === "tool_result" && s.output == null) err(`${at}: output required`);
  }
}

if (bench) {
  if (!isNum(bench.questions) || bench.questions <= 0) err("bench.json: questions must be a positive number");
  if (!bench.conditions || !isStr(bench.conditions.without) || !isStr(bench.conditions.with)) err("bench.json: conditions.without and conditions.with required");
  if (!Array.isArray(bench.metrics) || !bench.metrics.length) err("bench.json: metrics must be a non-empty array");
  for (const [i, m] of (bench.metrics || []).entries()) {
    const at = `bench.json metrics[${i}]`;
    if (!isStr(m.id) || !isStr(m.label)) err(`${at}: id and label required`);
    for (const k of ["without", "with"]) if (!isNum(m[k]) || m[k] < 0 || m[k] > bench.questions) err(`${at}: ${k} must be a number between 0 and questions`);
  }
  if (bench.example != null) {
    const ex = bench.example;
    if (!isStr(ex.question) || !isStr(ex.without) || !isStr(ex.with)) err("bench.json: example needs question, without, with");
    if (ex.withSources != null && !Array.isArray(ex.withSources)) err("bench.json: example.withSources must be an array");
  }
}

for (const w of warnings) console.warn(`warn: ${w}`);
if (errors.length) {
  for (const e of errors.slice(0, 50)) console.error(`error: ${e}`);
  if (errors.length > 50) console.error(`... and ${errors.length - 50} more`);
  console.error(`validate-data: FAILED with ${errors.length} error(s)`);
  process.exit(1);
}
console.log(`validate-data: OK (${nodeIds.size} nodes, ${edgeIds.size} edges, ${questions?.questions?.length ?? 0} questions${session ? ", session" : ""}${bench ? ", bench" : ""})`);
