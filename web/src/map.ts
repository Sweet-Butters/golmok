import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { type Data, type Question, type Answer, coordsOf, colorOf, hopText, esc, names, walkEdge } from "./data";

const SEOUL: [number, number] = [37.5704, 126.9876];

export class MapView {
  private map: L.Map;
  private base = L.layerGroup();
  private path = L.layerGroup();

  constructor(el: HTMLElement, private d: Data) {
    this.map = L.map(el, { zoomControl: true, attributionControl: true, scrollWheelZoom: true }).setView(SEOUL, 15);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      subdomains: "abc",
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors',
    }).addTo(this.map);
    this.base.addTo(this.map);
    this.path.addTo(this.map);
  }

  /** Faint dots for every located node that appears in any answer of the question. */
  showQuestion(q: Question) {
    this.base.clearLayers();
    const seen = new Set<string>();
    for (const a of q.answers)
      for (const id of a.path.nodeIds) {
        if (seen.has(id)) continue;
        seen.add(id);
        const n = this.d.nodeById.get(id);
        const c = n && coordsOf(this.d, n);
        if (!n || !c) continue;
        L.circleMarker(c, { radius: 6, color: "#0b1220", weight: 1.5, fillColor: colorOf(n.label), fillOpacity: 0.55 })
          .bindTooltip(`${esc(names(n).en)}${names(n).ko ? `<br>${esc(names(n).ko)}` : ""}<br><span class="tt-label">${esc(n.label)}</span>`)
          .addTo(this.base);
      }
  }

  highlight(a: Answer | null) {
    this.path.clearLayers();
    if (!a) return;
    const pts: [number, number][] = [];
    const placed = new Map<string, number>(); // "lat,lon" → stack count (Event and Venue often share coords)
    a.path.nodeIds.forEach((id, i) => {
      const n = this.d.nodeById.get(id);
      const c = n && coordsOf(this.d, n);
      if (!n || !c) return;
      pts.push(c);
      const key = c.join(",");
      const k = placed.get(key) ?? 0;
      placed.set(key, k + 1);
      const icon = L.divIcon({
        className: "hop-marker",
        html: `<div class="hop-pin" style="--c:${colorOf(n.label)};transform:translate(${k * 22}px,${-k * 6}px)">${i + 1}</div>`,
        iconSize: [30, 30],
        iconAnchor: [15, 15],
      });
      L.marker(c, { icon, zIndexOffset: 1000 + i })
        .bindTooltip(`<b>${i + 1}. ${esc(names(n).en)}</b>${names(n).ko ? `<br>${esc(names(n).ko)}` : ""}<br><span class="tt-label">${esc(n.label)}</span>`, {
          direction: "top",
          offset: [0, -14],
          permanent: k === 0 && (n.label === "Event" || n.label === "Place") && a.path.nodeIds.findIndex((x) => this.d.nodeById.get(x)?.label === n.label) === i,
          className: "hop-tt",
        })
        .addTo(this.path);
    });
    // Lines for walks (NEAR edges) on the path
    for (const eid of a.path.edgeIds) {
      const e = this.d.edgeById.get(eid);
      if (!e || e.type !== "NEAR") continue;
      const s = this.d.nodeById.get(e.source), t = this.d.nodeById.get(e.target);
      const cs = s && coordsOf(this.d, s), ct = t && coordsOf(this.d, t);
      if (!cs || !ct) continue;
      L.polyline([cs, ct], { color: "#0b1220", weight: 9, opacity: 0.6 }).addTo(this.path);
      L.polyline([cs, ct], { color: "#fde68a", weight: 5, className: "walk-line" })
        .bindTooltip(hopText(e), { permanent: true, direction: "center", className: "walk-tt" })
        .addTo(this.path);
    }
    // computed walk (extend_course): straight line stop → venue, dashed because it is not an edge
    const w = walkEdge(a);
    const ws = w && this.d.nodeById.get(w.source), wt = w && this.d.nodeById.get(w.target);
    const cws = ws && coordsOf(this.d, ws), cwt = wt && coordsOf(this.d, wt);
    if (w && cws && cwt) {
      L.polyline([cws, cwt], { color: "#93c5fd", weight: 4, dashArray: "6 8" })
        .bindTooltip(hopText(w), { permanent: true, direction: "center", className: "walk-tt computed" })
        .addTo(this.path);
    }
    if (pts.length >= 2) this.map.flyToBounds(L.latLngBounds(pts), { padding: [70, 70], maxZoom: 17, duration: 0.6 });
    else if (pts.length === 1) this.map.flyTo(pts[0], 17, { duration: 0.6 });
  }

  resize() {
    this.map.invalidateSize();
  }
}
