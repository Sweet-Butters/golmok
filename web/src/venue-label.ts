// Presentation only: some listings give a street address as the venue, and the machine-romanized
// English title then reads "Exhibition at Seoulteukbyeolsi Jongrogu …". Show the district instead.
// The stored data and the queries are unchanged.

const DISTRICTS: Record<string, string> = {
  "강남구": "Gangnam-gu", "강동구": "Gangdong-gu", "강북구": "Gangbuk-gu", "강서구": "Gangseo-gu",
  "관악구": "Gwanak-gu", "광진구": "Gwangjin-gu", "구로구": "Guro-gu", "금천구": "Geumcheon-gu",
  "노원구": "Nowon-gu", "도봉구": "Dobong-gu", "동대문구": "Dongdaemun-gu", "동작구": "Dongjak-gu",
  "마포구": "Mapo-gu", "서대문구": "Seodaemun-gu", "서초구": "Seocho-gu", "성동구": "Seongdong-gu",
  "성북구": "Seongbuk-gu", "송파구": "Songpa-gu", "양천구": "Yangcheon-gu", "영등포구": "Yeongdeungpo-gu",
  "용산구": "Yongsan-gu", "은평구": "Eunpyeong-gu", "종로구": "Jongno-gu", "중구": "Jung-gu", "중랑구": "Jungnang-gu",
};

const ADDRESS_KO = /서울(?:특별시|시)?\s*(\S+?구)(?=\s|$)/;
const ADDRESS_EN = /\s*[,(]?\s*seoul(?:teukbyeolsi|si)?\s+[a-z]+gu\b.*$/i;

/** Official romanized district of a Seoul street address in the Korean venue, e.g. "Jongno-gu", or null. */
export function districtOf(venueKo: unknown): string | null {
  if (typeof venueKo !== "string") return null;
  const m = venueKo.match(ADDRESS_KO);
  return m ? DISTRICTS[m[1]] ?? null : null;
}

/**
 * English title to show. Unchanged unless the venue holds a Seoul street address: then the romanized
 * address is dropped, keeping the place name ("Theatre at Nangmangeukjang (Jongno-gu)"), or, when the
 * venue is only an address, "<Kind> in <District>".
 */
export function displayEventName(eventName: unknown, venueKo: unknown): string | null {
  if (typeof eventName !== "string" || !eventName) return null;
  if (typeof venueKo !== "string" || !ADDRESS_KO.test(venueKo)) return eventName;
  const at = eventName.indexOf(" at ");
  if (at <= 0) return eventName;
  const kind = eventName.slice(0, at);
  const place = eventName.slice(at + 4);
  const address = place.match(ADDRESS_EN);
  if (!address) return eventName;
  const name = place.slice(0, address.index).replace(/[\s,(]+$/, "");
  const district = districtOf(venueKo);
  if (name) return district ? `${kind} at ${name} (${district})` : `${kind} at ${name}`;
  return `${kind} in ${district ?? "Seoul"}`;
}
