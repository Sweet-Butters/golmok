import cytoscape, { type Core, type ElementDefinition } from "cytoscape";
import { type Data, type Question, type Answer, type GEdge, colorOf, hopText, names, walkEdge } from "./data";

const SHAPES: Record<string, string> = {
  Event: "diamond",
  Venue: "round-rectangle",
  Place: "ellipse",
  Source: "round-tag",
  Course: "hexagon",
  Heritage: "star",
};
const CIRCLED = ["①", "②", "③", "④", "⑤", "⑥", "⑦", "⑧", "⑨"];

const short = (s: string, n = 30) => (s.length > n ? s.slice(0, n - 1) + "…" : s);

export type GraphMode = "answers" | "full";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
const GRAPH_STYLE: any[] = [
        {
          selector: "node",
          style: {
            "background-color": "data(color)",
            shape: "data(shape)" as any,
            width: 32,
            height: 32,
            label: "data(short)",
            color: "#e2e8f0",
            "font-size": 14,
            "font-family": "Inter, Segoe UI, system-ui, sans-serif",
            "text-valign": "bottom",
            "text-margin-y": 6,
            "text-wrap": "wrap",
            "text-max-width": "135px",
            "text-outline-color": "#0b1220",
            "text-outline-width": 3,
            "border-width": 2,
            "border-color": "#0b1220",
            "z-index-compare": "manual",
            "z-index": 5,
            "transition-property": "opacity, width, height, border-width",
            "transition-duration": 250,
          } as any,
        },
        { selector: "node.ctx", style: { width: 16, height: 16, label: "", opacity: 0.5 } as any },
        { selector: "node.full", style: { width: 26, height: 26, "font-size": 12 } as any },
        {
          selector: "edge",
          style: {
            width: 1.6,
            "line-color": "#475569",
            "target-arrow-color": "#475569",
            "target-arrow-shape": "triangle",
            "arrow-scale": 0.9,
            "curve-style": "bezier",
            opacity: 0.7,
            "z-index-compare": "manual",
            "z-index": 1,
            "transition-property": "opacity, width, line-color",
            "transition-duration": 250,
          } as any,
        },
        { selector: ".faded", style: { opacity: 0.12 } as any },
        { selector: "edge.simhide", style: { display: "none" } as any },
        { selector: "edge[type = 'SIMILAR_TO']", style: { "line-style": "dotted", "line-color": "#64748b", "target-arrow-shape": "none" } as any },
        { selector: "edge.faded", style: { opacity: 0.08 } as any },
        {
          selector: "node.hl",
          style: { width: 46, height: 46, "border-color": "#f8fafc", "border-width": 4, "font-size": 16, "font-weight": 700, opacity: 1, "z-index": 10 } as any,
        },
        {
          selector: "edge.hl",
          style: {
            width: 5,
            "line-color": "#f8fafc",
            "target-arrow-color": "#f8fafc",
            "line-style": "dashed",
            "line-dash-pattern": [12, 7],
            opacity: 1,
            label: "data(hop)",
            color: "#0b1220",
            "font-size": 14,
            "font-weight": 800,
            "text-background-color": "#fde68a",
            "text-background-opacity": 1,
            "text-background-padding": "5px",
            "text-background-shape": "round-rectangle",
            "text-rotation": "none",
            "z-index": 20,
          } as any,
        },
        { selector: "node.hl[label = 'Event']", style: { "text-valign": "top", "text-margin-y": -12 } as any },
        { selector: "edge.hl.near", style: { "line-color": "#fde68a", "target-arrow-color": "#fde68a", width: 6 } as any },
        { selector: "edge.computed", style: { "line-style": "dashed", "line-dash-pattern": [6, 6], "line-color": "#93c5fd", "target-arrow-shape": "none" } as any },
        { selector: "edge.hl.computed", style: { "line-color": "#93c5fd", "text-background-color": "#bfdbfe", width: 4 } as any },
];


export class GraphView {
  private cy: Core;
  private selected: Answer | null = null;
  private dashTimer = 0;
  private offset = 0;
  private fullPositions: Record<string, { x: number; y: number }> | null = null;
  mode: GraphMode = "answers";
  /** SIMILAR_TO edges are hidden by default so the event → venue → place → source path stands out. */
  showSimilar = false;
  private pathEdges = new Set<string>();
  onNodeClick: (id: string) => void = () => {};

  constructor(private el: HTMLElement, private d: Data) {
    this.cy = cytoscape({
      container: el,
      minZoom: 0.2,
      maxZoom: 2.5,
      style: GRAPH_STYLE,
    });
    this.cy.on("tap", "node", (ev) => this.onNodeClick(ev.target.id()));
    this.cy.on("mouseover", "node", (ev) => {
      const n = ev.target;
      n.style("label", n.data("full"));
    });
    this.cy.on("mouseout", "node", (ev) => ev.target.removeStyle("label"));
  }

  private nodeEl(id: string, extraClass = ""): ElementDefinition | null {
    const n = this.d.nodeById.get(id);
    if (!n) return null;
    return {
      group: "nodes",
      data: { id, label: n.label, color: colorOf(n.label), shape: SHAPES[n.label] ?? "ellipse", short: short(names(n).en), full: names(n).en + (names(n).ko ? `\n${names(n).ko}` : "") },
      classes: extraClass,
    };
  }
  /** computed walks of the current question (extend_course), keyed by id */
  private extra = new Map<string, GEdge>();
  private edgeOf(id: string) { return this.d.edgeById.get(id) ?? this.extra.get(id); }
  private edgeEl(id: string): ElementDefinition | null {
    const e = this.edgeOf(id);
    if (!e) return null;
    return { group: "edges", data: { id, source: e.source, target: e.target, type: e.type, hop: hopText(e) }, classes: e.type === "NEAR" ? "near" : e.type === "WALK" ? "computed" : "" };
  }

  /** Answer subgraph: union of all answer paths + edges among those nodes; columns = hop index. */
  showQuestion(q: Question) {
    this.extra = new Map(q.answers.map(walkEdge).filter((e): e is GEdge => !!e).map((e) => [e.id, e]));
    const col = new Map<string, number>();
    const order: string[] = [];
    for (const a of q.answers)
      a.path.nodeIds.forEach((id, i) => {
        if (!col.has(id)) order.push(id);
        col.set(id, Math.min(col.get(id) ?? i, i));
      });
    if (this.mode === "full") return this.showFull(order);

    const els: ElementDefinition[] = [];
    for (const id of order) {
      const el = this.nodeEl(id);
      if (el) els.push(el);
    }
    const inSet = new Set(order);
    const edgeIds = new Set(q.answers.flatMap((a) => a.path.edgeIds));
    for (const w of this.extra.keys()) edgeIds.add(w);
    for (const e of this.d.graph.edges) if (inSet.has(e.source) && inSet.has(e.target)) edgeIds.add(e.id);
    for (const id of edgeIds) {
      const el = this.edgeEl(id);
      if (el && inSet.has(el.data.source!) && inSet.has(el.data.target!)) els.push(el);
    }
    // preset layout: x by hop column, y by order of first appearance
    const perCol = new Map<number, string[]>();
    for (const id of order) {
      const c = col.get(id)!;
      perCol.set(c, [...(perCol.get(c) ?? []), id]);
    }
    const pos: Record<string, { x: number; y: number }> = {};
    // odd columns are staggered so an edge that skips a column never runs through a node
    const dx = perCol.size >= 6 ? 150 : perCol.size >= 5 ? 175 : 200;
    for (const [c, ids] of perCol) ids.forEach((id, i) => (pos[id] = { x: c * dx, y: (i - (ids.length - 1) / 2) * 115 + (c % 2 ? 80 : 0) }));

    this.cy.elements().remove();
    this.cy.add(els);
    this.cy.layout({ name: "preset", positions: (n: any) => pos[n.id()], fit: true, padding: 60 } as any).run();
  }

  private showFull(focus: string[]) {
    if (this.cy.nodes().length !== this.d.graph.nodes.length) {
      this.cy.elements().remove();
      const els: ElementDefinition[] = [];
      for (const n of this.d.graph.nodes) els.push(this.nodeEl(n.id, focus.includes(n.id) ? "" : "ctx")!);
      for (const e of this.d.graph.edges) els.push(this.edgeEl(e.id)!);
      this.cy.add(els);
      if (this.fullPositions) {
        this.cy.layout({ name: "preset", positions: (n: any) => this.fullPositions![n.id()], fit: true, padding: 30 } as any).run();
      } else {
        const l = this.cy.elements().not("edge[type = 'SIMILAR_TO']").layout({ name: "cose", animate: false, nodeRepulsion: () => 60000, idealEdgeLength: () => 110, nodeOverlap: 40, gravity: 0.6, numIter: 2500, padding: 30, randomize: true } as any);
        l.run();
        this.fullPositions = {};
        this.cy.nodes().forEach((n) => { this.fullPositions![n.id()] = { ...n.position() }; });
      }
    }
    // computed walks (not edges in graph.json) follow the current question
    this.cy.edges(".computed").remove();
    this.cy.add([...this.extra.keys()].map((id) => this.edgeEl(id)).filter((x): x is ElementDefinition => !!x));
    const f = new Set(focus);
    this.cy.nodes().forEach((n) => {
      n.toggleClass("ctx", !f.has(n.id()));
      n.toggleClass("full", f.has(n.id()));
    });
  }

  /** Hide SIMILAR_TO edges unless the toggle is on or the edge is on the selected path. */
  applySimilar() {
    this.cy.edges("[type = 'SIMILAR_TO']").forEach((e) => {
      e.toggleClass("simhide", !this.showSimilar && !this.pathEdges.has(e.id()));
    });
  }

  setShowSimilar(on: boolean) {
    this.showSimilar = on;
    this.applySimilar();
  }

  highlight(a: Answer | null) {
    const cy = this.cy;
    this.selected = a;
    cy.stop();
    this.pathEdges = new Set(a?.path.edgeIds ?? []);
    this.applySimilar();
    cy.elements().removeClass("hl faded");
    cy.edges().forEach((e) => { const x = this.edgeOf(e.id()); if (x) e.data("hop", hopText(x)); });
    window.clearInterval(this.dashTimer);
    if (!a) return;
    cy.elements().addClass("faded");
    const nodes = cy.collection();
    for (const id of a.path.nodeIds) nodes.merge(cy.getElementById(id));
    const edges = cy.collection();
    const w = walkEdge(a);
    [...a.path.edgeIds, ...(w ? [w.id] : [])].forEach((id, i) => {
      const e = cy.getElementById(id);
      if (e.empty()) return;
      e.data("hop", `${CIRCLED[i] ?? i + 1} ${hopText(this.edgeOf(id)!)}`);
      edges.merge(e);
    });
    nodes.removeClass("faded").addClass("hl");
    edges.removeClass("faded").addClass("hl");
    if (this.mode === "full") {
      cy.animate({ fit: { eles: cy.elements(), padding: 30 }, duration: 450 } as any);
      this.animateDash(edges);
      return;
    }
    // fit the path, but clamp zoom so labels stay readable and short paths don't blow up
    const bb = nodes.union(edges).boundingBox({});
    const pad = 60;
    const z = Math.max(0.15, Math.min((cy.width() - 2 * pad) / Math.max(bb.w, 1), (cy.height() - 2 * pad) / Math.max(bb.h, 1), 1.35));
    const pan = { x: cy.width() / 2 - z * (bb.x1 + bb.w / 2), y: cy.height() / 2 - z * (bb.y1 + bb.h / 2) };
    cy.animate({ zoom: z, pan, duration: 450, easing: "ease-in-out-cubic" } as any);
    this.animateDash(edges);
  }

  private animateDash(edges: cytoscape.EdgeCollection) {
    window.clearInterval(this.dashTimer);
    this.dashTimer = window.setInterval(() => {
      this.offset = (this.offset - 2) % 1000;
      edges.style("line-dash-offset", this.offset);
    }, 40);
  }

  setMode(m: GraphMode) {
    this.mode = m;
    this.cy.elements().remove();
  }

  resize() {
    this.cy.resize();
    if (this.selected) this.highlight(this.selected);
  }
}

/** A node or relationship returned by a console query, already mapped to graph.json ids. */
export interface ResultEls {
  nodes: { id: string; label: string; name: string; ko?: string | null }[];
  edges: { id: string; type: string; source: string; target: string; hop: string }[];
  /** node ids of each returned path, in hop order (used for a left-to-right layout) */
  paths: string[][];
}

/** Small graph for "Try your own Cypher": shows the nodes, relationships and paths a query returned. */
export class ResultGraph {
  private cy: Core;
  constructor(el: HTMLElement) {
    this.cy = cytoscape({ container: el, minZoom: 0.15, maxZoom: 2.2, style: GRAPH_STYLE });
    this.cy.on("mouseover", "node", (ev) => ev.target.style("label", ev.target.data("full")));
    this.cy.on("mouseout", "node", (ev) => ev.target.removeStyle("label"));
  }
  show(r: ResultEls) {
    const cy = this.cy;
    cy.resize();
    cy.elements().remove();
    const ids = new Set(r.nodes.map((n) => n.id));
    const small = r.nodes.length <= 40;
    cy.add([
      ...r.nodes.map((n) => ({
        group: "nodes" as const,
        data: { id: n.id, label: n.label, color: colorOf(n.label), shape: SHAPES[n.label] ?? "ellipse", short: small ? short(n.name, 24) : "", full: n.name + (n.ko ? `\n${n.ko}` : "") },
        classes: small ? "hl" : "",
      })),
      ...r.edges.filter((e) => ids.has(e.source) && ids.has(e.target)).map((e) => ({
        group: "edges" as const,
        data: { id: e.id, source: e.source, target: e.target, type: e.type, hop: e.hop },
        classes: (small ? "hl" : "") + (e.type === "NEAR" ? " near" : ""),
      })),
    ]);
    if (r.paths.length && r.paths.length <= 25) {
      // hop columns: a node sits at its earliest position along any returned path
      const col = new Map<string, number>();
      const order: string[] = [];
      for (const p of r.paths) p.forEach((id, i) => { if (!col.has(id)) order.push(id); col.set(id, Math.min(col.get(id) ?? i, i)); });
      for (const n of r.nodes) if (!col.has(n.id)) { col.set(n.id, 0); order.push(n.id); }
      const perCol = new Map<number, string[]>();
      for (const id of order) perCol.set(col.get(id)!, [...(perCol.get(col.get(id)!) ?? []), id]);
      const pos: Record<string, { x: number; y: number }> = {};
      for (const [c, list] of perCol) list.forEach((id, i) => (pos[id] = { x: c * 170, y: (i - (list.length - 1) / 2) * 105 + (c % 2 ? 45 : 0) }));
      cy.layout({ name: "preset", positions: (x: any) => pos[x.id()], fit: true, padding: 45 } as any).run();
    } else {
      cy.layout({ name: "cose", animate: false, randomize: true, nodeRepulsion: () => 90000, idealEdgeLength: () => 110, nodeOverlap: 40, padding: 30, numIter: 1500 } as any).run();
    }
    if (cy.zoom() > 1.3) { cy.zoom(1.3); cy.center(); }
  }
  resize() { this.cy.resize(); this.cy.fit(undefined, 40); if (this.cy.zoom() > 1.3) { this.cy.zoom(1.3); this.cy.center(); } }
}
