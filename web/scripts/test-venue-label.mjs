// node scripts/test-venue-label.mjs — presentation-only venue labels for All of Seoul (Node 24 strips TS types).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { displayEventName, districtOf } from '../src/venue-label.ts';

const addr = '서울특별시 종로구 인사동길 32 (관훈동) 통인화랑 3F, 5F갤러리';
assert.equal(districtOf(addr), 'Jongno-gu');
assert.equal(displayEventName('Exhibition at Seoulteukbyeolsi Jongrogu Insadonggil 32 (gwanhundong) Tonginhwarang 3F, 5Fgaelreori', addr), 'Exhibition in Jongno-gu');
assert.equal(displayEventName('Exhibition at Seoulsi Junggu Sejongdaero 1', '서울시 중구 세종대로 1'), 'Exhibition in Jung-gu');
assert.equal(displayEventName('Theatre at Seoulteukbyeolsi Eopneungu 1', '서울특별시 없는구 1'), 'Theatre in Seoul');
// A place name followed by its address keeps the name.
assert.equal(displayEventName('Theatre at Nangmangeukjang (seoulteukbyeolsi Jongrogu Samildaero 428, 4cheung (nakwondong, Nakwonsangga))', '낭만극장 (서울특별시 종로구 삼일대로 428, 4층 (낙원동, 낙원상가))'), 'Theatre at Nangmangeukjang (Jongno-gu)');
assert.equal(displayEventName('Exhibition at Dusangaelreori, Seoul Jongrogu Jongro33gil 15 Dusanateusenteo 1cheung', '두산갤러리, 서울 종로구 종로33길 15 두산아트센터 1층'), 'Exhibition at Dusangaelreori (Jongno-gu)');
assert.equal(displayEventName('Exhibition at Seoulromidieokaenbeoseu(seoulteukbyeolsi Junggu Manrijaero 215, Urieunhaeng Jungrimdongjijeom)', '서울로미디어캔버스(서울특별시 중구 만리재로 215, 우리은행 중림동지점)'), 'Exhibition at Seoulromidieokaenbeoseu (Jung-gu)');
// Names that merely start with Seoul are not addresses.
assert.equal(displayEventName('Exhibition at Seoulsirip Sajinmisulgwan 1cheung Robi', '서울시립 사진미술관 1층 로비'), 'Exhibition at Seoulsirip Sajinmisulgwan 1cheung Robi');
assert.equal(displayEventName('Festival at Seoul Bosingak Ildae', '서울 보신각 일대'), 'Festival at Seoul Bosingak Ildae');
// Place names stay as they are.
assert.equal(displayEventName('Theatre at Areukokkumbatgeukjang', '아르코꿈밭극장'), 'Theatre at Areukokkumbatgeukjang');
assert.equal(displayEventName('Exhibition at Seoulsaenghwalmunhwasenteo Chebu Chebuhol', '서울생활문화센터 체부 체부홀'), 'Exhibition at Seoulsaenghwalmunhwasenteo Chebu Chebuhol');
assert.equal(displayEventName(undefined, addr), null);

// No shown title in the saved Seoul export still romanizes a Seoul street address.
const { queries } = JSON.parse(readFileSync(new URL('../public/data/seoul/queries.json', import.meta.url)));
let checked = 0;
for (const q of queries) for (const r of q.rows) {
  const shown = displayEventName(r.eventName, r.venue);
  if (shown !== null) { assert.doesNotMatch(shown, /Seoulteukbyeolsi|Seoulsi /, shown); checked++; }
}
const graph = JSON.parse(readFileSync(new URL('../public/data/seoul/graph.json', import.meta.url)));
for (const n of graph.nodes) if (n.labels.includes('Venue')) {
  const v = n.properties ?? n;
  const shown = displayEventName(`Event at ${v.name}`, v.nameKo);
  assert.doesNotMatch(shown, /seoul(teukbyeolsi|si)?\s+[a-z]+gu\b/i, `${v.nameKo} -> ${shown}`);
  checked++;
}
console.log(`venue labels OK (${checked} exported titles checked)`);

// Every district and area in the data has a short plain-English blurb (presentation only).
const { DISTRICT_BLURBS, AREA_BLURBS, placeBlurb } = await import('../src/places.ts');
const { SEOUL_VENUE_DISTRICT } = await import('../src/seoul-venue-districts.ts');
for (const [k, v] of Object.entries({ ...DISTRICT_BLURBS, ...AREA_BLURBS })) {
  assert.ok(v.split(/\s+/).length <= 10, `blurb over 10 words: ${k}`);
  assert.doesNotMatch(v, /safe|cheap|expensive|price|best|rated|dangerous/i, `blurb makes a claim: ${k}`);
}
assert.equal(Object.keys(DISTRICT_BLURBS).length, 25);
const demo = JSON.parse(readFileSync(new URL('../public/data/graph.json', import.meta.url)));
const places = [
  ...demo.nodes.filter(n => n.label === 'District' || n.label === 'Area').map(n => n.name),
  ...graph.nodes.filter(n => n.labels.includes('District') || n.labels.includes('Area')).map(n => n.properties.name),
  ...Object.values(SEOUL_VENUE_DISTRICT), 'Hongdae',
];
for (const p of places) assert.ok(placeBlurb(p), `no blurb for ${p}`);
// The venue → district map matches the Seoul export.
const byId = new Map(graph.nodes.map(n => [n.id, n]));
const fromExport = {};
for (const r of graph.relationships) if (r.type === 'IN_DISTRICT') fromExport[byId.get(r.start_node).properties.id] = byId.get(r.end_node).properties.name;
assert.deepEqual({ ...SEOUL_VENUE_DISTRICT }, fromExport);
for (const q of queries) for (const r of q.rows) {
  const d = districtOf(r.venue) ?? SEOUL_VENUE_DISTRICT[r.venueId] ?? (typeof r.metersFromHongdae === 'number' ? 'Hongdae' : null);
  assert.ok(placeBlurb(d), `Seoul row without a where line: ${r.venue}`);
}
console.log(`place blurbs OK (${new Set(places).size} districts and areas)`);
