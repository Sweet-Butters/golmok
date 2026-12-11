// Presentation only: a short plain-English hint of where a Seoul district (gu) or neighbourhood is, for visitors
// who have never heard of "Jongno-gu". Well-known landmarks only; no claims about safety, prices or ratings.
// The stored data and the queries are unchanged.

export const DISTRICT_BLURBS: Record<string, string> = {
  "Dobong-gu": "far north: Dobongsan peaks of Bukhansan National Park",
  "Dongdaemun-gu": "east: Gyeongdong herbal medicine market, Kyung Hee University",
  "Dongjak-gu": "south bank: Noryangjin Fish Market, Seoul National Cemetery",
  "Eunpyeong-gu": "northwest: Eunpyeong Hanok Village and Jingwansa Temple",
  "Gangbuk-gu": "north: foothills of Bukhansan National Park",
  "Gangdong-gu": "far east: Amsa-dong prehistoric settlement site",
  "Gangnam-gu": "south of the river: Gangnam Station, COEX, Bongeunsa Temple",
  "Gangseo-gu": "west: Gimpo Airport and Seoul Botanic Park",
  "Geumcheon-gu": "southwest: Gasan Digital Complex and outlet malls",
  "Guro-gu": "southwest: Guro Digital Complex office district",
  "Gwanak-gu": "south: Seoul National University and Gwanaksan mountain",
  "Gwangjin-gu": "east: Konkuk University, Children's Grand Park, Ttukseom",
  "Jongno-gu": "historic centre: palaces, Insadong, Gwanghwamun",
  "Jung-gu": "downtown: Myeongdong shopping, Namdaemun Market, Euljiro",
  "Jungnang-gu": "northeast: Jungnangcheon stream and Mangu Park",
  "Mapo-gu": "Hongdae nightlife, cafés and the Han River",
  "Nowon-gu": "northeast: Buramsan mountain, Gyeongchun Line Forest Park",
  "Seocho-gu": "south of the river: Seoul Arts Center, Express Bus Terminal",
  "Seodaemun-gu": "west of centre: Sinchon, Yonsei University, Seodaemun Prison",
  "Seongbuk-gu": "north of centre: Korea University, Gilsangsa Temple",
  "Seongdong-gu": "Seongsu cafés and Seoul Forest park",
  "Songpa-gu": "southeast: Lotte World Tower, Olympic Park, Seokchon Lake",
  "Yangcheon-gu": "southwest: Mokdong residential area and baseball stadium",
  "Yeongdeungpo-gu": "Yeouido: National Assembly, 63 Building, Han River parks",
  "Yongsan-gu": "Itaewon, N Seoul Tower, National Museum of Korea",
};

export const AREA_BLURBS: Record<string, string> = {
  "Euljiro": "downtown alleys: old print shops and Nogari Alley bars",
  "Hongdae": "Hongik University area: indie music, street art, nightlife",
  "Myeongdong": "downtown shopping streets and Myeongdong Cathedral",
  "Namdaemun": "Namdaemun Market and Sungnyemun Gate, near Seoul Station",
  "Sinchon": "university area near Yonsei: cafés and student bars",
};

/** Blurb for a district ("Jongno-gu"), a named area ("Hongdae") or a Seoul-subset area ("Gildong (Gangdong-gu)"). */
export function placeBlurb(name: unknown): string | null {
  if (typeof name !== "string" || !name) return null;
  if (DISTRICT_BLURBS[name]) return DISTRICT_BLURBS[name];
  if (AREA_BLURBS[name]) return AREA_BLURBS[name];
  const gu = name.match(/\(([A-Za-z]+-gu)\)$/);
  return gu ? DISTRICT_BLURBS[gu[1]] ?? null : null;
}

/** "Jongno-gu · historic centre: palaces, Insadong, Gwanghwamun", or just the name when no blurb is known. */
export function whereLine(name: unknown): string | null {
  if (typeof name !== "string" || !name) return null;
  const b = placeBlurb(name);
  return b ? `${name} · ${b}` : name;
}
