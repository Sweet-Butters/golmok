import { esc } from "./data";

const KEYWORDS = new Set(
  ("MATCH OPTIONAL WHERE RETURN WITH ORDER BY LIMIT SKIP AND OR XOR NOT IN AS DESC ASC DESCENDING ASCENDING " +
    "CALL YIELD UNWIND DISTINCT CASE WHEN THEN ELSE END IS NULL TRUE FALSE MERGE CREATE SET DELETE DETACH " +
    "REMOVE ON UNION ALL EXISTS COUNT STARTS ENDS CONTAINS USE").split(" "),
);

// comment | string | param | label/rel-type after ':' | number | word
const TOKEN = /(\/\/[^\n]*)|('(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*")|(\$[A-Za-z_]\w*)|(:\s*`?[A-Z_][A-Za-z0-9_]*`?)|(\b\d+(?:\.\d+)?\b)|([A-Za-z_][A-Za-z0-9_.]*)/g;

/** Minimal Cypher syntax highlighter → HTML. */
export function highlightCypher(src: string): string {
  let out = "";
  let last = 0;
  for (const m of src.matchAll(TOKEN)) {
    const i = m.index!;
    out += esc(src.slice(last, i));
    last = i + m[0].length;
    const [t, comment, str, param, label, num, word] = m;
    if (comment) out += `<span class="cy-c">${esc(comment)}</span>`;
    else if (str) out += `<span class="cy-s">${esc(str)}</span>`;
    else if (param) out += `<span class="cy-p">${esc(param)}</span>`;
    else if (label) out += `<span class="cy-l">${esc(label)}</span>`;
    else if (num) out += `<span class="cy-n">${esc(num)}</span>`;
    else if (word) {
      const next = src[last];
      if (KEYWORDS.has(word.toUpperCase())) out += `<span class="cy-k">${esc(word)}</span>`;
      else if (next === "(") out += `<span class="cy-f">${esc(word)}</span>`;
      else out += esc(word);
    } else out += esc(t);
  }
  return out + esc(src.slice(last));
}
