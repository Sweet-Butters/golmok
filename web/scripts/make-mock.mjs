// Generates clearly-fictional MOCK data that follows docs/CONTRACT.md (contractVersion 1).
// The real files are written by the Python core (`python -m golmok export`) and replace these.
// Usage: node scripts/make-mock.mjs
import { writeFileSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const OUT = join(dirname(fileURLToPath(import.meta.url)), "..", "public", "data");
mkdirSync(OUT, { recursive: true });

const nodes = [];
const edges = [];
const N = (label, key, name, nameKo, lat, lon, props = {}) => {
  const n = { id: `${label}:${key}`, label, name };
  if (nameKo) n.nameKo = nameKo;
  if (lat != null) { n.lat = lat; n.lon = lon; }
  n.props = props;
  nodes.push(n);
  return n.id;
};
const byId = (id) => nodes.find((n) => n.id === id);
const SF_FIELDS = { Event: "title, start_date, end_date, is_free, venue", Place: "license_date, name_ko, address_ko", Heritage: "designation", Course: "route, stop_order" };
const E = (type, s, t, props = {}) => {
  if (type === "SOURCED_FROM" && !props.fields) {
    const lab = s.slice(0, s.indexOf(":"));
    props = { fields: SF_FIELDS[lab] ?? "name", retrievedOn: byId(t).props.retrievedOn };
  }
  const id = `${type}:${s}->${t}`;
  if (!edges.find((e) => e.id === id)) edges.push({ id, type, source: s, target: t, props });
  return id;
};
const meters = (a, b) => {
  const R = 6371000, r = Math.PI / 180;
  const dLat = (b.lat - a.lat) * r, dLon = (b.lon - a.lon) * r;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.sin(dLon / 2) ** 2;
  return Math.round(2 * R * Math.asin(Math.sqrt(h)) * 1.25); // 1.25 = street detour factor
};
const NEAR = (s, t) => {
  const m = meters(byId(s), byId(t));
  return E("NEAR", s, t, { meters: m, walkMin: Math.max(1, Math.round(m / 55)) });
};

// --- Districts, kinds, areas ---
const dJongno = N("District", "Jongno-gu", "Jongno-gu", "종로구");
const dJung = N("District", "Jung-gu", "Jung-gu", "중구");
const kMusic = N("Kind", "traditional_music", "Korean traditional music", "전통음악");
const kExhib = N("Kind", "exhibition", "exhibition", "전시");
const kCraft = N("Kind", "craft", "craft workshop", "공예");
const aInsa = N("Area", "insadong", "Insadong lanes (mock)", "인사동 골목");
const aIkseon = N("Area", "ikseon", "Ikseon hanok block (mock)", "익선동");
const aEuljiro = N("Area", "euljiro", "Euljiro print alleys (mock)", "을지로");

// --- Sources (fictional publishers, example.org URLs) ---
const S = (key, publisher, retrievedOn, path) =>
  N("Source", key, `${publisher} — ${path}`, null, null, null, {
    url: `https://example.org/mock/${path}`, publisher, retrievedOn,
  });
const sEvt = S("s_001", "Mock City Culture Calendar", "2026-12-10", "events/2026-12");
const sEvt2 = S("s_002", "Mock Arts Council Listings", "2026-12-09", "listings/winter");
const sShop1 = S("s_003", "Mock Long-Running Shops Registry", "2026-11-28", "registry/jongno");
const sShop2 = S("s_004", "Mock Long-Running Shops Registry", "2026-10-02", "registry/jung");
const sHer = S("s_005", "Mock Future Heritage Board", "2026-09-14", "heritage/list");
const sWalk = S("s_006", "Mock Walking Tour Office", "2026-11-20", "courses/old-alleys");
const sNews = S("s_007", "Mock Neighborhood Gazette", "2026-08-30", "stories/noodle-houses");
const sMap = S("s_008", "Mock Open Street Survey", "2026-12-05", "survey/ikseon");

// --- Venues ---
const V = (key, name, nameKo, lat, lon, district) => {
  const id = N("Venue", key, name, nameKo, lat, lon, { capacity: 120 + key.length * 10 });
  E("IN_DISTRICT", id, district);
  return id;
};
const vMoon = V("v_010", "Moonlit Hanok Hall (mock)", "달빛 한옥홀", 37.5745, 126.9862, dJongno);
const vLantern = V("v_011", "Lantern Courtyard Gallery (mock)", "등불 마당 갤러리", 37.5768, 126.9851, dJongno);
const vIkseon = V("v_012", "Ikseon Small Stage (mock)", "익선 작은무대", 37.5739, 126.9905, dJongno);
const vPrint = V("v_013", "Old Press Hall (mock)", "옛 인쇄홀", 37.5662, 126.9915, dJung);
const vRiver = V("v_014", "Streamside Arts Annex (mock)", "물길 예술관", 37.5690, 126.9880, dJung);

// --- Events ---
const Ev = (key, name, nameKo, venue, kind, props, src) => {
  const v = byId(venue);
  const id = N("Event", key, name, nameKo, v.lat, v.lon, props);
  E("HELD_AT", id, venue);
  E("OF_KIND", id, kind);
  E("SOURCED_FROM", id, src);
  return id;
};
const e1 = Ev("evt_0123", "Gugak by Moonlight (mock)", "달빛 국악의 밤", vMoon, kMusic,
  { startDate: "2026-12-11", endDate: "2026-12-20", free: true, kind: "Korean traditional music", startTime: "19:30" }, sEvt);
const e2 = Ev("evt_0124", "Paper Lantern Stories (mock)", "종이등 이야기전", vLantern, kExhib,
  { startDate: "2026-12-01", endDate: "2027-01-15", free: true, kind: "exhibition", startTime: "10:00" }, sEvt2);
const e3 = Ev("evt_0125", "Haegeum Duo Late Set (mock)", "해금 듀오 심야공연", vIkseon, kMusic,
  { startDate: "2026-12-11", endDate: "2026-12-11", free: true, kind: "Korean traditional music", startTime: "20:00" }, sEvt);
const e4 = Ev("evt_0126", "Letterpress Memories (mock)", "활판 기억전", vPrint, kExhib,
  { startDate: "2026-11-20", endDate: "2026-12-31", free: true, kind: "exhibition", startTime: "11:00" }, sEvt2);
const e5 = Ev("evt_0127", "Winter Pansori Sampler (mock)", "겨울 판소리 맛보기", vRiver, kMusic,
  { startDate: "2026-12-11", endDate: "2026-12-13", free: true, kind: "Korean traditional music", startTime: "18:00" }, sEvt);
const e6 = Ev("evt_0128", "Knot & Thread Workshop (mock)", "매듭 공방", vLantern, kCraft,
  { startDate: "2026-12-12", endDate: "2026-12-12", free: false, kind: "craft", startTime: "14:00" }, sEvt2);
const e7 = Ev("evt_0129", "Celadon Shadows (mock)", "청자 그림자전", vMoon, kExhib,
  { startDate: "2026-12-05", endDate: "2026-12-28", free: false, kind: "exhibition", startTime: "10:00" }, sEvt2);
const e8 = Ev("evt_0130", "Daegeum at Dusk (mock)", "해질녘 대금", vIkseon, kMusic,
  { startDate: "2026-12-18", endDate: "2026-12-18", free: true, kind: "Korean traditional music", startTime: "17:30" }, sEvt);
E("SIMILAR_TO", e1, e3, { score: 0.91 });
E("SIMILAR_TO", e3, e5, { score: 0.87 });
E("SIMILAR_TO", e2, e7, { score: 0.84 });

// --- Places: long-running (30+ years) restaurants, all fictional ---
const P = (key, name, nameKo, lat, lon, since, dish, district, area, src) => {
  const id = N("Place", key, name, nameKo, lat, lon, {
    licensedSince: `${since}-03-15`, yearsInBusiness: 2026 - since, signatureDish: dish, category: "restaurant", extraLabels: "Restaurant",
  });
  E("IN_DISTRICT", id, district);
  E("IN_AREA", id, area);
  E("SOURCED_FROM", id, src);
  return id;
};
const p45 = P("p_045", "Grandma Kim's Noodle Corner (mock)", "김할머니 국수집", 37.5751, 126.9876, 1978, "knife-cut noodles", dJongno, aInsa, sShop1);
const p46 = P("p_046", "Three Brothers Dumpling House (mock)", "삼형제 만두집", 37.5733, 126.9893, 1984, "steamed dumplings", dJongno, aIkseon, sShop1);
const p47 = P("p_047", "Old Kettle Ox-Bone Soup (mock)", "옛주전자 곰탕", 37.5729, 126.9918, 1969, "ox-bone soup", dJongno, aIkseon, sShop1);
const p48 = P("p_048", "Inkwell Mung-Bean Pancakes (mock)", "잉크병 빈대떡", 37.5669, 126.9902, 1975, "mung-bean pancakes", dJung, aEuljiro, sShop2);
const p49 = P("p_049", "Pressman's Cold Noodles (mock)", "인쇄공 냉면", 37.5657, 126.9928, 1981, "cold buckwheat noodles", dJung, aEuljiro, sShop2);
const p50 = P("p_050", "Lantern Alley Tofu Stew (mock)", "등불골목 순두부", 37.5761, 126.9840, 1988, "soft tofu stew", dJongno, aInsa, sShop1);
const p51 = P("p_051", "Stone Bridge Rice Soup (mock)", "돌다리 국밥", 37.5698, 126.9866, 1972, "rice soup", dJung, aEuljiro, sNews);
const p52 = P("p_052", "Teahouse of Nine Windows (mock)", "아홉창 찻집", 37.5776, 126.9858, 1983, "jujube tea", dJongno, aInsa, sShop1);
const p53 = P("p_053", "Blue Gate Bibimbap (mock)", "푸른대문 비빔밥", 37.5742, 126.9840, 1979, "brass-bowl bibimbap", dJongno, aInsa, sNews);
const p54 = P("p_054", "Night Market Sundae Stall (mock)", "야시장 순대", 37.5703, 126.9897, 1990, "blood sausage", dJung, aEuljiro, sMap);
const p55 = P("p_055", "Ikseon Courtyard Kalguksu (mock)", "익선마당 칼국수", 37.5744, 126.9912, 1986, "clam noodle soup", dJongno, aIkseon, sMap);
const p56 = P("p_056", "Printer's Rest Pork Bone Stew (mock)", "인쇄쉼터 감자탕", 37.5652, 126.9897, 1977, "pork bone stew", dJung, aEuljiro, sShop2);

// --- Heritage designations (fictional) ---
const h1 = N("Heritage", "fh_0412", "Future Heritage F-0412 (mock)", "미래유산 F-0412", null, null, { designated: 2014, category: "lifestyle" });
const h2 = N("Heritage", "fh_0518", "Future Heritage F-0518 (mock)", "미래유산 F-0518", null, null, { designated: 2016, category: "lifestyle" });
const h3 = N("Heritage", "fh_0733", "Future Heritage F-0733 (mock)", "미래유산 F-0733", null, null, { designated: 2019, category: "industry" });
E("HAS_HERITAGE", p45, h1); E("SOURCED_FROM", h1, sHer);
E("HAS_HERITAGE", p47, h2); E("SOURCED_FROM", h2, sHer);
E("HAS_HERITAGE", p48, h3); E("SOURCED_FROM", h3, sHer);
E("HAS_HERITAGE", p51, h3);

// --- Courses (walking courses) ---
const c1 = N("Course", "c_01", "Old Alleys Walk (mock)", "옛골목 산책", null, null, { lengthKm: 2.4, stops: 4 });
const c2 = N("Course", "c_02", "Print & Pancake Trail (mock)", "인쇄와 빈대떡 길", null, null, { lengthKm: 1.8, stops: 3 });
[p52, p50, p53, vMoon].forEach((s, i) => E("HAS_STOP", c1, s, { order: i + 1 }));
[vPrint, p56, p49].forEach((s, i) => E("HAS_STOP", c2, s, { order: i + 1 }));
E("PART_OF", aInsa, dJongno); E("PART_OF", aIkseon, dJongno); E("PART_OF", aEuljiro, dJung);
E("SOURCED_FROM", c1, sWalk); E("SOURCED_FROM", c2, sWalk);

// --- Background nodes (not in any answer; make the graph realistic) ---
const sExtra = S("s_009", "Mock Market Association", "2026-11-02", "markets/members");
const sExtra2 = S("s_010", "Mock Food Columnists Guild", "2026-12-01", "columns/winter-soups");
const vHill = V("v_015", "Hillside Reading Room (mock)", "언덕 열람실", 37.5800, 126.9875, dJongno);
const bgEvents = [
  Ev("evt_0131", "Folk Song Open Mic (mock)", "민요 오픈마이크", vHill, kMusic, { startDate: "2026-12-14", endDate: "2026-12-14", free: true, kind: "Korean traditional music", startTime: "19:00" }, sEvt),
  Ev("evt_0132", "Hanji Print Fair (mock)", "한지 판화전", vPrint, kExhib, { startDate: "2026-12-02", endDate: "2026-12-09", free: true, kind: "exhibition", startTime: "10:00" }, sEvt2),
  Ev("evt_0133", "Brass Bowl Making Demo (mock)", "유기 만들기 시연", vRiver, kCraft, { startDate: "2026-12-11", endDate: "2026-12-11", free: false, kind: "craft", startTime: "15:00" }, sEvt2),
  Ev("evt_0134", "Gayageum Winter Recital (mock)", "가야금 겨울 독주회", vHill, kMusic, { startDate: "2026-12-19", endDate: "2026-12-19", free: false, kind: "Korean traditional music", startTime: "19:30" }, sEvt),
];
E("SIMILAR_TO", bgEvents[0], e8, { score: 0.82 });
const bgPlaces = [
  P("p_057", "Hilltop Barley Rice Table (mock)", "언덕 보리밥", 37.5805, 126.9866, 1980, "barley rice set", dJongno, aInsa, sExtra),
  P("p_058", "Corner Fish-Cake Stand (mock)", "모퉁이 어묵", 37.5690, 126.9921, 1989, "fish cakes", dJung, aEuljiro, sExtra),
  P("p_059", "Copper Pot Bulgogi (mock)", "구리솥 불고기", 37.5716, 126.9858, 1974, "copper-pot bulgogi", dJongno, aInsa, sExtra2),
  P("p_060", "Midnight Porridge Kitchen (mock)", "자정 죽집", 37.5675, 126.9874, 1985, "pine-nut porridge", dJung, aEuljiro, sExtra2),
];
NEAR(bgEvents[0], bgPlaces[0]); NEAR(bgEvents[1], bgPlaces[1]); NEAR(bgEvents[2], bgPlaces[3]); NEAR(bgEvents[3], bgPlaces[0]);
NEAR(e5, bgPlaces[2]);

// --- NEAR (event→place and place→place walks) ---
const near = {};
for (const [ev, places] of [
  [e1, [p45, p53, p46, p50]], [e2, [p52, p50, p45]], [e3, [p46, p47, p55]],
  [e4, [p48, p49, p56]], [e5, [p51, p54]], [e6, [p52, p50]], [e7, [p45, p53]], [e8, [p55, p47]],
]) for (const p of places) near[`${ev}|${p}`] = NEAR(ev, p);
const nPP1 = NEAR(vMoon, p45); // course c1 last stop → next stop
const nPP2 = NEAR(p49, p48);   // course c2 last stop → next stop
const nPP3 = NEAR(p49, p54);
NEAR(p45, p46);

// --- Questions ---
const src = (id, of) => {
  const p = byId(id).props;
  const e = of && edges.find((x) => x.type === "SOURCED_FROM" && x.source === of && x.target === id);
  return { url: p.url, publisher: p.publisher, retrievedOn: p.retrievedOn, ...(e ? { fields: e.props.fields } : {}) };
};
const walk = (ev, p) => edges.find((e) => e.id === near[`${ev}|${p}`]).props.walkMin;
const tonightAns = [[e1, vMoon, p45, sShop1], [e3, vIkseon, p46, sShop1], [e5, vRiver, p51, sNews], [e1, vMoon, p53, sNews], [e3, vIkseon, p47, sShop1]]
  .map(([ev, v, p, s], i) => ({
    rank: i + 1,
    summaryEn: `${byId(ev).name} at ${byId(v).name} → ${walk(ev, p)} min walk → ${byId(p).name} (since ${byId(p).props.licensedSince.slice(0, 4)})`,
    score: +(0.86 - i * 0.07).toFixed(2),
    path: {
      nodeIds: [ev, v, p, s],
      edgeIds: [`HELD_AT:${ev}->${v}`, near[`${ev}|${p}`], `SOURCED_FROM:${p}->${s}`],
    },
    sources: [src(sEvt, ev), src(s, p)].filter((x, j, a) => a.findIndex((y) => y.url === x.url) === j),
  }));

const extendAns = [
  { c: c1, last: vMoon, next: p45, nedge: nPP1, s: sShop1, h: h1 },
  { c: c2, last: p49, next: p48, nedge: nPP2, s: sShop2, h: h3 },
  { c: c2, last: p49, next: p54, nedge: nPP3, s: sMap, h: null },
].map((x, i) => {
  const ne = edges.find((e) => e.id === x.nedge);
  const nodeIds = [x.c, x.last, x.next, ...(x.h ? [x.h] : []), x.s];
  const edgeIds = [`HAS_STOP:${x.c}->${x.last}`, x.nedge, ...(x.h ? [`HAS_HERITAGE:${x.next}->${x.h}`] : []), `SOURCED_FROM:${x.next}->${x.s}`];
  return {
    rank: i + 1,
    summaryEn: `${byId(x.c).name}: after ${byId(x.last).name}, add ${byId(x.next).name} (since ${byId(x.next).props.licensedSince.slice(0, 4)}) — ${ne.props.walkMin} min walk${x.h ? ", designated heritage" : ""}`,
    score: +(0.79 - i * 0.08).toFixed(2),
    path: { nodeIds, edgeIds },
    sources: [src(sWalk, x.c), src(x.s, x.next), ...(x.h ? [src(sHer, x.h)] : [])],
  };
});

const auditAns = [
  { p: p51, s: sNews, note: "opening year" },
  { p: p48, s: sShop2, note: "long-running status" },
  { p: p49, s: sShop2, note: "long-running status" },
  { p: p56, s: sShop2, note: "long-running status" },
].map((x, i) => {
  const s = byId(x.s).props;
  const age = Math.round((Date.parse("2026-12-11") - Date.parse(s.retrievedOn)) / 864e5);
  return {
    rank: i + 1,
    summaryEn: `${byId(x.p).name}: ${x.note} rests on "${s.publisher}" retrieved ${s.retrievedOn} (${age} days old)`,
    score: +(age / 100).toFixed(2),
    path: { nodeIds: [x.p, x.s], edgeIds: [`SOURCED_FROM:${x.p}->${x.s}`] },
    sources: [src(x.s, x.p)],
  };
});

const CY_TONIGHT = `// queries/01_tonight.cypher  (MOCK — replaced by the real file)
MATCH (k:Kind)<-[:OF_KIND]-(e:Event)-[:HELD_AT]->(v:Venue)
WHERE k.name IN ['Korean traditional music', 'exhibition']
  AND e.free AND e.startDate <= date($date) AND e.endDate >= date($date)
MATCH (e)-[n:NEAR]->(p:Restaurant)
WHERE p.yearsInBusiness >= 30 AND n.walkMin <= 7
MATCH (p)-[psf:SOURCED_FROM]->(ps:Source)
WHERE psf.fields CONTAINS 'license_date'
RETURN e.name AS event, k.name AS kind, v.name AS venue, p.name AS restaurant,
       p.yearsInBusiness AS years, n.walkMin AS walkMin,
       ps.publisher AS placePublisher, toString(psf.retrievedOn) AS placeRetrievedOn
ORDER BY walkMin, years DESC
LIMIT 10;`;
const CY_EXTEND = `// queries/02_extend_course.cypher  (MOCK — replaced by the real file)
MATCH (c:Course)-[hs:HAS_STOP]->(last)
WITH c, last, hs ORDER BY hs.order DESC
WITH c, collect(last)[0] AS last
MATCH (last)-[n:NEAR]->(p:Restaurant)
WHERE p.yearsInBusiness >= 30 AND n.walkMin <= 15
  AND NOT (c)-[:HAS_STOP]->(p)
OPTIONAL MATCH (p)-[:HAS_HERITAGE]->(h:Heritage)
RETURN c.name AS course, last.name AS lastStop, p.name AS addStop,
       h.name AS heritage, n.walkMin AS walkMin
ORDER BY heritage IS NULL, walkMin
LIMIT 3;`;
const CY_AUDIT = `// queries/03_trust_audit.cypher  (MOCK — replaced by the real file)
MATCH (p:Place)-[sf:SOURCED_FROM]->(s:Source)
WITH p, s, sf, duration.inDays(sf.retrievedOn, date($date)).days AS ageDays
WHERE ageDays > $maxAgeDays
RETURN p.name AS place, s.publisher AS publisher, sf.fields AS fields,
       toString(sf.retrievedOn) AS retrievedOn, ageDays
ORDER BY ageDays DESC;`;

const ranAt = "2026-12-11T15:00:00+09:00";
const questions = {
  contractVersion: 1,
  mock: true,
  questions: [
    { id: "tonight", title: "Tonight",
      questionEn: "Free traditional music or exhibitions tonight, plus a 30+ year-old restaurant within a 7-minute walk, with sources",
      questionKo: "오늘 무료 전통음악/전시 + 걸어서 7분 안의 30년 넘은 식당, 출처 포함",
      cypher: CY_TONIGHT, params: { date: "2026-12-11" }, ranAt, elapsedMs: 3.1, answers: tonightAns },
    { id: "extend_course", title: "Extend a walking course",
      questionEn: "Extend an existing walking course with one more 30+ year-old restaurant within a 15-minute walk of its last stop, preferring designated heritage",
      questionKo: "기존 산책 코스의 마지막 지점에서 15분 안의 30년 넘은 식당 하나를 추가, 미래유산 우선",
      cypher: CY_EXTEND, params: {}, ranAt, elapsedMs: 2.4, answers: extendAns },
    { id: "trust_audit", title: "Trust audit",
      questionEn: "Which restaurant facts rely on sources retrieved more than 30 days ago?",
      questionKo: "30일 넘게 갱신되지 않은 출처에 기대는 식당 정보는?",
      cypher: CY_AUDIT, params: { date: "2026-12-11", maxAgeDays: 30 }, ranAt, elapsedMs: 1.7, answers: auditAns },
  ],
};

const count = (arr, k) => arr.reduce((m, x) => ((m[x[k]] = (m[x[k]] || 0) + 1), m), {});
const meta = {
  contractVersion: 1,
  mock: true,
  relateVersion: "1.6.0",
  mode: "single file",
  storePath: "data/golmok.rl",
  builtAt: ranAt,
  counts: { nodes: nodes.length, relationships: edges.length, byLabel: count(nodes, "label"), byType: count(edges, "type") },
  indexes: [
    { name: "event_embedding", kind: "vector", dims: 384 },
    { name: "place_name", kind: "range" },
  ],
  embeddingModel: "mock-embedding-model",
};

const t = tonightAns[0];
const session = {
  contractVersion: 1,
  mock: true,
  client: "Claude Code",
  steps: [
    { role: "user", text: "I'm near Insadong tonight. Is there a free gugak show, and somewhere old-school to eat within a short walk? Give me sources." },
    { role: "assistant", text: "I'll query the Golmok graph through the Relate MCP server: free traditional-music events today, then 30+ year-old restaurants within a 7-minute walk." },
    { role: "tool_call", tool: "read_cypher", input: { query: CY_TONIGHT.split("\n").slice(1).join("\n"), params: { date: "2026-12-11" } } },
    { role: "tool_result", tool: "read_cypher", output: JSON.stringify(tonightAns.slice(0, 3).map((a) => ({
      event: byId(a.path.nodeIds[0]).name, venue: byId(a.path.nodeIds[1]).name,
      place: byId(a.path.nodeIds[2]).name, since: byId(a.path.nodeIds[2]).props.licensedSince.slice(0, 4),
      walkMin: edges.find((e) => e.id === a.path.edgeIds[1]).props.walkMin, score: a.score,
    })), null, 2) },
    { role: "assistant", text: `Best match: **${byId(t.path.nodeIds[0]).name}** at ${byId(t.path.nodeIds[1]).name} (free, 19:30). Afterwards walk ${walk(e1, p45)} minutes to **${byId(p45).name}**, open since 1978. Let me check how fresh those sources are.` },
    { role: "tool_call", tool: "read_cypher", input: { query: "MATCH (p:Place {name: $name})-[:SOURCED_FROM]->(s:Source)\nRETURN s.publisher, s.url, s.retrievedOn", params: { name: byId(p45).name } } },
    { role: "tool_result", tool: "read_cypher", output: JSON.stringify([{ "s.publisher": byId(sShop1).props.publisher, "s.url": byId(sShop1).props.url, "s.retrievedOn": byId(sShop1).props.retrievedOn }], null, 2) },
    { role: "assistant", text: `Source: ${byId(sShop1).props.publisher}, retrieved ${byId(sShop1).props.retrievedOn} (13 days ago — fresh). The event listing comes from ${byId(sEvt).props.publisher}, retrieved yesterday. Both facts came from one local Relate file, data/golmok.rl.` },
  ],
};

// bench.json: "without Golmok" vs "with Golmok", in the core contract's shape (docs/CONTRACT.md).
const CHECKS = ["ongoing", "oldRestaurant", "publicSource", "verified"];
const pattern = [ // [without checks, with checks] per mock question
  [[0, 0, 0, 0], [1, 1, 1, 1]], [[0, 0, 0, 0], [1, 1, 1, 1]], [[1, 1, 0, 1], [1, 1, 1, 1]], [[0, 0, 0, 0], [1, 1, 1, 0]],
  [[0, 0, 0, 0], [1, 1, 1, 1]], [[1, 0, 0, 0], [1, 0, 1, 0]], [[0, 1, 0, 0], [1, 1, 1, 1]], [[0, 0, 0, 0], [1, 1, 1, 1]],
  [[0, 0, 0, 0], [0, 1, 1, 0]], [[0, 0, 0, 0], [1, 1, 1, 1]],
];
const arm = (bits, text) => {
  const checks = Object.fromEntries(CHECKS.map((c, i) => [c, !!bits[i]]));
  return { answerText: text, score: bits.reduce((a, b) => a + b, 0) / 4, checks };
};
const benchQs = pattern.map(([wo, wi], i) => ({
  id: `b${String(i + 1).padStart(2, "0")}`,
  questionEn: i === 0
    ? "I'm near Insadong tonight. Recommend one free event on today, and one restaurant licensed 30+ years ago within a 7-minute walk. Cite your sources."
    : `MOCK benchmark question ${i + 1} about Seoul tonight (placeholder).`,
  without: arm(wo, "MOCK PLACEHOLDER: a fluent answer that names a concert and a famous restaurant from memory, with no date check and no source."),
  with: arm(wi, `MOCK PLACEHOLDER: **${byId(e1).name}** (free, 19:30) at ${byId(vMoon).name}. ${walk(e1, p45)} min walk to **${byId(p45).name}**, licensed 1978-03-15. Sources: ${byId(sEvt).props.url} (retrieved ${byId(sEvt).props.retrievedOn}), ${byId(sShop1).props.url} (retrieved ${byId(sShop1).props.retrievedOn}). Opening hours are not in the data, so they are unknown.`),
}));
const avg = (k) => +(benchQs.reduce((a, q) => a + q[k].score, 0) / benchQs.length).toFixed(3);
const bench = {
  contractVersion: 1,
  mock: true,
  ranAt,
  model: "mock-model",
  date: "2026-12-11",
  client: "Claude Code",
  checks: CHECKS,
  questions: benchQs,
  summary: { withoutAvg: avg("without"), withAvg: avg("with"), n: benchQs.length },
};

const graph = { contractVersion: 1, mock: true, nodes, edges };
for (const [f, d] of Object.entries({ "graph.json": graph, "questions.json": questions, "meta.json": meta, "mcp_session.json": session, "bench.json": bench }))
  writeFileSync(join(OUT, f), JSON.stringify(d, null, 2) + "\n", "utf8");
console.log(`mock data: ${nodes.length} nodes, ${edges.length} edges → ${OUT}`);
