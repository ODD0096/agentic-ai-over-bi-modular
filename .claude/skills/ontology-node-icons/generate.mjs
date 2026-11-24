#!/usr/bin/env node
// Generates the Ontology explorer's node library: one self-contained isometric tile SVG per node kind,
// written to frontend/public/nodes/<kind>.svg. Run from the repo root:
//   node .claude/skills/ontology-node-icons/generate.mjs
// Add a new kind by adding an entry to ICONS below (see SKILL.md for the recipe), then register it in
// frontend/components/explorationPage/nodes/nodeLibrary.ts.
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const OUT = resolve(HERE, "../../../frontend/public/nodes");

// ---------------------------------------------------------------------------------------------------------------
// Geometry. True isometric (30°): a ground point (x, y) at height z lands on screen at
//   sx = CX + (x - y) · cos30     sy = CY + (x + y) · sin30 − z
// x runs to the lower right, y to the lower left, z up. The tile's top face is the ground (z = 0), centred on
// (CX, CY); every object stands on it. Light comes from the top left: top faces brightest, left faces (normal +y)
// light grey, right faces (normal +x) the darkest.
// ---------------------------------------------------------------------------------------------------------------
export const VIEW = { w: 240, h: 200 };
export const CX = 120;
export const CY = 118;
const C30 = Math.cos(Math.PI / 6); // 0.866
const S30 = 0.5;
export const TILE = { half: 58, thick: 12, round: 7 }; // half = half the tile's side length in iso units

const f = (n) => Math.round(n * 100) / 100;
export const P = (x, y, z = 0) => [CX + (x - y) * C30, CY + (x + y) * S30 - z];
const pts = (list) => list.map(([a, b]) => `${f(a)},${f(b)}`).join(" ");
const poly = (list, cls, extra = "") =>
  `<polygon class="${cls}" points="${pts(list)}"${extra}/>`;

/** An axis-aligned box: ground corner (x, y), size (w along x, d along y), from z to z + h. */
export const box = (
  x,
  y,
  z,
  w,
  d,
  h,
  { top = "a", left = "b", right = "c" } = {},
) => {
  const t = [
    P(x, y, z + h),
    P(x + w, y, z + h),
    P(x + w, y + d, z + h),
    P(x, y + d, z + h),
  ];
  const l = [
    P(x, y + d, z + h),
    P(x + w, y + d, z + h),
    P(x + w, y + d, z),
    P(x, y + d, z),
  ];
  const r = [
    P(x + w, y, z + h),
    P(x + w, y + d, z + h),
    P(x + w, y + d, z),
    P(x + w, y, z),
  ];
  return poly(l, `${left} k`) + poly(r, `${right} k`) + poly(t, `${top} k`);
};

/** A vertical cylinder standing at ground point (x, y), radius r, from z to z + h. */
export const cyl = (
  x,
  y,
  z,
  r,
  h,
  { top = "a", body = "url(#cylBody)", ring = null } = {},
) => {
  const rx = r * Math.SQRT2 * C30;
  const ry = r * Math.SQRT2 * S30;
  const [bx, by] = P(x, y, z);
  const ty = by - h;
  const side = `M${f(bx - rx)},${f(ty)} L${f(bx - rx)},${f(by)} A${f(rx)},${f(ry)} 0 0 0 ${f(bx + rx)},${f(by)} L${f(bx + rx)},${f(ty)} Z`;
  let out = `<path class="k" fill="${body}" d="${side}"/>`;
  if (ring) {
    // a coloured band around the middle of the body
    const m = by - h / 2;
    const bh = Math.min(5, h / 3);
    out += `<path class="${ring}" d="M${f(bx - rx)},${f(m - bh / 2)} A${f(rx)},${f(ry)} 0 0 0 ${f(bx + rx)},${f(m - bh / 2)} L${f(bx + rx)},${f(m + bh / 2)} A${f(rx)},${f(ry)} 0 0 1 ${f(bx - rx)},${f(m + bh / 2)} Z"/>`;
  }
  out += `<ellipse class="${top} k" cx="${f(bx)}" cy="${f(ty)}" rx="${f(rx)}" ry="${f(ry)}"/>`;
  return out;
};

/** A flat quad on the left face plane (constant y): u runs along x, v up along z. */
export const leftFace = (x, y, z, w, h, cls) =>
  poly([P(x, y, z + h), P(x + w, y, z + h), P(x + w, y, z), P(x, y, z)], cls);
/** A flat quad on the right face plane (constant x): u runs along y, v up along z. */
export const rightFace = (x, y, z, d, h, cls) =>
  poly([P(x, y, z + h), P(x, y + d, z + h), P(x, y + d, z), P(x, y, z)], cls);
/** A flat quad on the ground plane at height z. */
export const ground = (x, y, z, w, d, cls) =>
  poly([P(x, y, z), P(x + w, y, z), P(x + w, y + d, z), P(x, y + d, z)], cls);
/** A line between two iso points. */
export const line = (a, b, cls = "k") =>
  `<line class="${cls}" x1="${f(a[0])}" y1="${f(a[1])}" x2="${f(b[0])}" y2="${f(b[1])}"/>`;

/** SVG transform mapping a flat 2-D drawing (u right, v down) onto a face plane, origin at the iso point o. */
export const onLeftFace = (o) =>
  `matrix(${f(C30)},${f(S30)},0,1,${f(o[0])},${f(o[1])})`; // u along +x
export const onRightFace = (o) =>
  `matrix(${f(-C30)},${f(S30)},0,1,${f(o[0])},${f(o[1])})`; // u along +y
export const onGround = (o) =>
  `matrix(${f(C30)},${f(S30)},${f(-C30)},${f(S30)},${f(o[0])},${f(o[1])})`; // u +x, v +y

/** A shape drawn in a face plane and extruded toward the viewer: back silhouette (dark) then the front face. */
export const slabLeft = (o, depth, d, cls = "a") => {
  // o = iso point of the drawing origin on the BACK plane; the front plane is `depth` closer along +y
  const back = P(0, 0, 0);
  const front = P(0, depth, 0);
  const dx = front[0] - back[0];
  const dy = front[1] - back[1];
  let out = "";
  for (let i = 0; i <= 4; i += 1) {
    const k = i / 4;
    out += `<path class="${i === 4 ? `${cls} k` : "c k"}" transform="${onLeftFace([o[0] + dx * k, o[1] + dy * k])}" d="${d}"/>`;
  }
  return out;
};

// ---------------------------------------------------------------------------------------------------------------
// The tile (every node shares it). A rounded isometric slab: the silhouette and the top face are drawn with a
// round-joined stroke in their own fill colour, which rounds every corner by TILE.round.
// ---------------------------------------------------------------------------------------------------------------
export const tile = () => {
  const h = TILE.half;
  const tt = TILE.thick;
  const L = P(-h, h);
  const T = P(-h, -h);
  const R = P(h, -h);
  const B = P(h, h);
  const down = (p) => [p[0], p[1] + tt];
  const r2 = TILE.round * 2;
  const sil = [L, T, R, down(R), down(B), down(L)];
  return [
    // soft shadow, down and to the right of the slab
    `<polygon class="sh" filter="url(#soft)" points="${pts([L, T, R, down(R), down(B), down(L)].map(([a, b]) => [a + 5, b + 8]))}"/>`,
    // focus halo (hidden unless the focused style shows it)
    `<polygon class="halo" filter="url(#glow)" points="${pts(sil)}" stroke-width="${r2 + 18}"/>`,
    `<polygon class="tl" points="${pts(sil)}" stroke-width="${r2}"/>`,
    // the right side: the same rounded silhouette, kept only right of the front corner
    `<polygon class="tr" clip-path="url(#rightHalf)" points="${pts(sil)}" stroke-width="${r2}"/>`,
    `<polygon class="tt" points="${pts([L, T, R, B])}" stroke-width="${r2}"/>`,
    // a hairline where the top face meets the sides
    `<polyline class="te" points="${pts([
      [L[0] - TILE.round, L[1]],
      [B[0], B[1] + TILE.round],
      [R[0] + TILE.round, R[1]],
    ])}"/>`,
  ].join("");
};

// One style block per file. The classes are the contract nodeLibrary.ts restyles for dark, focused and dimmed.
export const STYLE = `
.root{opacity:1}
.sh{fill:#1c1c22;opacity:.16}
.halo{fill:#F2DC3B;stroke:#F2DC3B;stroke-linejoin:round;opacity:0}
.tt{fill:#ffffff;stroke:#ffffff;stroke-linejoin:round}
.tl{fill:#eceef1;stroke:#eceef1;stroke-linejoin:round}
.tr{fill:#dfe2e7;stroke:#dfe2e7;stroke-linejoin:round}
.te{fill:none;stroke:#e6e8ec;stroke-width:1;stroke-linecap:round}
.k{stroke:#c4c9d1;stroke-width:1.1;stroke-linejoin:round;stroke-linecap:round}
.a{fill:#ffffff}.b{fill:#eff1f4}.c{fill:#dde0e6}
.d{fill:#a3a9b3}.ds{fill:none;stroke:#a3a9b3;stroke-width:2.2;stroke-linecap:round;stroke-linejoin:round}
.ln{fill:none;stroke:#c4c9d1;stroke-width:1.6;stroke-linecap:round}
.y{fill:#F2DC3B}.yk{fill:#F2DC3B;stroke:#d8c12d;stroke-width:1;stroke-linejoin:round}
.cb0{stop-color:#f3f4f6}.cb1{stop-color:#d9dce2}
`;

const defs = `<defs>
<filter id="soft" x="-20%" y="-20%" width="140%" height="160%"><feGaussianBlur stdDeviation="7"/></filter>
<filter id="glow" x="-30%" y="-30%" width="160%" height="170%"><feGaussianBlur stdDeviation="9"/></filter>
<clipPath id="rightHalf"><rect x="${CX}" y="0" width="${VIEW.w}" height="${VIEW.h}"/></clipPath>
<linearGradient id="cylBody" x1="0" x2="1" y1="0" y2="0"><stop offset="0" class="cb0"/><stop offset="1" class="cb1"/></linearGradient>
</defs>`;

export const svg = (kind, body) =>
  `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${VIEW.w} ${VIEW.h}" width="${VIEW.w * 2}" height="${VIEW.h * 2}" data-kind="${kind}">
<style>${STYLE.trim()}</style>
${defs}
<g class="root">${tile()}<g class="obj">${body}</g></g>
</svg>
`;

// ---------------------------------------------------------------------------------------------------------------
// The icons. Each draws on the tile's top face (ground z = 0, usable square about −46…46 in x and y), back to
// front: objects further back (smaller x + y) first.
// ---------------------------------------------------------------------------------------------------------------
const coinStack = (x, y, n, r = 16, t = 6, ring = null) => {
  let s = "";
  for (let i = 0; i < n; i += 1)
    s += cyl(x, y, i * t, r, t, { ring: ring && i % 2 === 0 ? ring : null });
  return s;
};

const windows = (x, y, z, w, d, h, rows, cols) => {
  // small windows on the left face (constant y + d) and the right face (constant x + w)
  let s = "";
  const pad = 4;
  const ww = (w - pad * (cols + 1)) / cols;
  const wh = (h - pad * (rows + 1)) / rows;
  const dw = (d - pad * (cols + 1)) / cols;
  for (let r = 0; r < rows; r += 1) {
    for (let c = 0; c < cols; c += 1) {
      const zz = z + h - pad - (r + 1) * wh - r * pad;
      s += leftFace(x + pad + c * (ww + pad), y + d, zz, ww, wh * 0.8, "c");
      s += rightFace(x + w, y + pad + c * (dw + pad), zz, dw, wh * 0.8, "d");
    }
  }
  return s;
};

export const ICONS = {
  generic: {
    title: "Generic data object",
    draw: () =>
      cyl(0, 0, 0, 30, 18) + cyl(0, 0, 21, 30, 18) + cyl(0, 0, 42, 30, 18),
  },
  cost_center: {
    title: "Cost center (stacked coins)",
    draw: () =>
      coinStack(-22, -14, 4) +
      coinStack(14, -20, 6) +
      coinStack(-14, 18, 3) +
      coinStack(20, 16, 8),
  },
  business_unit: {
    title: "Business unit (office buildings)",
    draw: () =>
      box(-40, -40, 0, 34, 30, 70) +
      windows(-40, -40, 0, 34, 30, 70, 5, 2) +
      box(6, -30, 0, 32, 30, 48) +
      windows(6, -30, 0, 32, 30, 48, 3, 2) +
      box(-30, 10, 0, 28, 30, 34) +
      windows(-30, 10, 0, 28, 30, 34, 2, 2),
  },
  budget_control: {
    title: "Budget control (desk calendar)",
    draw: () => {
      // an A-frame desk calendar: a sloped back stand and a tilted front page with a grid and a yellow check
      const x0 = -36;
      const w = 72;
      let s = box(x0, -6, 0, w, 30, 4);
      // back stand
      s += poly(
        [P(x0, -6, 4), P(x0 + w, -6, 4), P(x0 + w, 6, 62), P(x0, 6, 62)],
        "c k",
      );
      // front page, leaning back from its foot at y = 22
      const foot = (u) => P(x0 + u, 22, 4);
      const head = (u) => P(x0 + u, 6, 62);
      s += poly([head(0), head(w), foot(w), foot(0)], "a k");
      // header band
      const lerp = (a, b, t) => [
        a[0] + (b[0] - a[0]) * t,
        a[1] + (b[1] - a[1]) * t,
      ];
      const at = (u, t) => lerp(head(u), foot(u), t);
      s += poly([at(0, 0), at(w, 0), at(w, 0.22), at(0, 0.22)], "b k");
      // grid of days
      for (let r = 0; r < 3; r += 1) {
        for (let c = 0; c < 4; c += 1) {
          const u0 = 8 + c * 15;
          const t0 = 0.32 + r * 0.21;
          const cls = r === 1 && c === 2 ? "yk" : "d";
          s += poly(
            [
              at(u0, t0),
              at(u0 + 9, t0),
              at(u0 + 9, t0 + 0.12),
              at(u0, t0 + 0.12),
            ],
            cls,
          );
        }
      }
      // two rings on top
      s +=
        cyl(x0 + 18, 6, 62, 3, 6, { top: "d" }) +
        cyl(x0 + 54, 6, 62, 3, 6, { top: "d" });
      return s;
    },
  },
  general_ledger: {
    title: "General ledger (stacked ledger sheets with a bar chart)",
    draw: () => {
      let s = "";
      for (let i = 0; i < 4; i += 1)
        s += box(-44 + i * 2, -30 - i * 2, i * 5, 70, 60, 5);
      // ruled lines on the top sheet
      for (let i = 0; i < 4; i += 1)
        s += line(P(-30, -24 + i * 12, 20), P(20, -24 + i * 12, 20), "ln");
      // a small bar chart standing on the sheets
      s +=
        box(-14, 4, 20, 9, 9, 18, { top: "a" }) +
        box(0, 4, 20, 9, 9, 30) +
        box(14, 4, 20, 9, 9, 44, { top: "y" });
      return s;
    },
  },
  balance: {
    title: "Balance (scales)",
    draw: () => {
      let s = cyl(0, 0, 0, 22, 6) + cyl(0, 0, 6, 5, 64);
      // the beam, along x
      s += box(-46, -2, 70, 92, 4, 4);
      s += cyl(0, 0, 74, 6, 4, { top: "y" });
      // the pans hang from the beam ends
      const pan = (x) => {
        const [bx, by] = P(x, 0, 70);
        const [px, py] = P(x, 0, 26);
        return (
          `<path class="ln" d="M${f(bx)},${f(by)} L${f(px - 14)},${f(py)} M${f(bx)},${f(by)} L${f(px + 14)},${f(py)}"/>` +
          cyl(x, 0, 22, 14, 4)
        );
      };
      s = pan(-44) + s + pan(44);
      return s;
    },
  },
  journal: {
    title: "Journal (closed book with a yellow bookmark)",
    draw: () => {
      let s = box(-40, -30, 0, 74, 56, 4, { top: "c", left: "c", right: "c" }); // back cover
      s += box(-38, -28, 4, 70, 52, 14, { top: "a", left: "b", right: "b" }); // pages
      // page edges
      for (let i = 1; i < 4; i += 1)
        s += line(P(-38, 24, 4 + i * 3.5), P(32, 24, 4 + i * 3.5), "ln");
      s += box(-40, -30, 18, 74, 56, 4); // front cover
      s += ground(-30, -18, 22.1, 40, 14, "b k"); // a title label on the cover
      // the bookmark ribbon hangs over the front (left) edge
      s += poly(
        [
          P(14, 26, 22),
          P(22, 26, 22),
          P(22, 26, -4),
          P(18, 26, 2),
          P(14, 26, -4),
        ],
        "yk",
      );
      s += ground(14, 10, 22.2, 8, 16, "yk");
      return s;
    },
  },
  purchase_order: {
    title: "Purchase order (stacked discs with yellow rings)",
    draw: () =>
      coinStack(-18, -16, 4, 20, 9, "y") +
      coinStack(22, 14, 3, 20, 9, "y") +
      coinStack(-16, 24, 2, 16, 9, "y"),
  },
  purchase_requisition: {
    title: "Purchase requisition (a card with a $ sign)",
    draw: () => {
      let s = box(-42, -30, 0, 84, 58, 8);
      s += box(-36, -24, 8, 84, 58, 0.01, { top: "b" });
      // a $ printed on the card's face, flat on the top
      s += `<text class="d" transform="${onGround(P(-14, -16, 8))}" x="0" y="34" font-family="Helvetica, Arial, sans-serif" font-size="44" font-weight="700">$</text>`;
      s +=
        line(P(14, -18, 8), P(34, -18, 8), "ln") +
        line(P(14, -4, 8), P(34, -4, 8), "ln") +
        line(P(14, 10, 8), P(28, 10, 8), "ln");
      return s;
    },
  },
  invoice: {
    title: "Invoice (a standing document with lines)",
    draw: () => {
      // a sheet standing in the left face plane, slightly thick, with a folded corner
      const w = 64;
      const h = 84;
      const o = P(-34, -4, h);
      const d = `M0,0 L${w - 16},0 L${w},16 L${w},${h} L0,${h} Z`;
      let s = slabLeft(o, 8, d);
      const front = P(-34, 4, h);
      s += `<path class="c k" transform="${onLeftFace(front)}" d="M${w - 16},0 L${w - 16},16 L${w},16 Z"/>`;
      let lines = "";
      for (let i = 0; i < 6; i += 1)
        lines += `<line class="ln" x1="10" x2="${i === 5 ? 30 : 54}" y1="${26 + i * 9}" y2="${26 + i * 9}"/>`;
      s += `<g transform="${onLeftFace(front)}">${lines}<rect class="y" x="10" y="9" width="18" height="6" rx="1.5"/></g>`;
      return s;
    },
  },
  goods_material: {
    title: "Goods / material (stacked cubes)",
    draw: () =>
      box(-40, -6, 0, 32, 32, 32) +
      box(-6, -40, 0, 32, 32, 32) +
      box(0, 0, 0, 32, 32, 32) +
      box(-20, -20, 32, 32, 32, 32),
  },
  people: {
    title: "People (customers, vendors, employees)",
    draw: () => {
      const person = (x, y, s = 1) => {
        const [hx, hy] = P(x, y, 62 * s);
        return (
          cyl(x, y, 0, 15 * s, 40 * s) +
          `<circle class="k" fill="url(#head)" cx="${f(hx)}" cy="${f(hy)}" r="${f(13 * s)}"/>`
        );
      };
      return (
        `<defs><radialGradient id="head" cx=".35" cy=".35" r=".75"><stop offset="0" class="cb0"/><stop offset="1" class="cb1"/></radialGradient></defs>` +
        person(16, -16, 0.9) +
        person(-14, 14)
      );
    },
  },
  account: {
    title: "Account (a safe with a dial)",
    draw: () => {
      let s = box(-36, -34, 0, 66, 64, 62);
      // door and dial on the left face
      const face = P(-36, 30, 62);
      s += `<g transform="${onLeftFace(face)}"><rect class="b k" x="7" y="7" width="52" height="48" rx="3"/><circle class="a k" cx="33" cy="31" r="13"/><circle class="d" cx="33" cy="31" r="3"/><line class="ds" x1="33" y1="31" x2="40" y2="24"/><rect class="y" x="49" y="27" width="4" height="9" rx="1"/></g>`;
      return s;
    },
  },
  currency: {
    title: "Currency / FX (two coins and an exchange arrow)",
    draw: () => {
      let s = coinStack(24, 18, 3, 18, 6);
      // an upright coin in the left face plane
      const c = P(-30, 0, 46);
      for (let i = 0; i <= 4; i += 1) {
        const k = i * 2;
        const p = P(-30, k, 46);
        s += `<circle class="${i === 4 ? "a k" : "c k"}" transform="${onLeftFace(p)}" cx="20" cy="0" r="28"/>`;
      }
      const front = P(-30, 8, 46);
      s += `<g transform="${onLeftFace(front)}"><circle class="b k" cx="20" cy="0" r="20"/><text class="d" x="20" y="9" text-anchor="middle" font-family="Helvetica, Arial, sans-serif" font-size="26" font-weight="700">€</text></g>`;
      // a curved exchange arrow over the pair, flat in the ground plane above them
      s += `<g transform="${onGround(P(-6, -36, 66))}"><path class="ds" d="M0,0 C20,-14 44,-6 50,14"/><path class="ds" d="M42,10 L50,14 L53,5"/></g>`;
      void c;
      return s;
    },
  },
  calendar: {
    title: "Calendar / period (a tear-off date block)",
    draw: () => {
      let s = box(-34, -30, 0, 62, 54, 52);
      const face = P(-34, 24, 52);
      s += `<g transform="${onLeftFace(face)}"><rect class="y" x="0" y="0" width="62" height="13"/><text class="d" x="31" y="44" text-anchor="middle" font-family="Helvetica, Arial, sans-serif" font-size="28" font-weight="700">31</text></g>`;
      s +=
        cyl(-20, -2, 52, 3, 7, { top: "d" }) +
        cyl(8, -2, 52, 3, 7, { top: "d" });
      return s;
    },
  },
  term: {
    title: "Business term (a speech bubble with a tag)",
    draw: () => {
      const w = 76;
      const h = 52;
      const d = `M8,0 L${w - 8},0 Q${w},0 ${w},8 L${w},${h - 8} Q${w},${h} ${w - 8},${h} L28,${h} L14,${h + 16} L16,${h} L8,${h} Q0,${h} 0,${h - 8} L0,8 Q0,0 8,0 Z`;
      const o = P(-38, -6, 86);
      let s = slabLeft(o, 10, d);
      const front = P(-38, 4, 86);
      s += `<g transform="${onLeftFace(front)}"><line class="ln" x1="14" y1="18" x2="62" y2="18"/><line class="ln" x1="14" y1="30" x2="48" y2="30"/><circle class="y" cx="60" cy="31" r="4"/></g>`;
      return s;
    },
  },
  schema: {
    title: "Schema (stacked layers)",
    draw: () =>
      box(-38, -38, 0, 76, 76, 10) +
      box(-38, -38, 18, 76, 76, 10) +
      box(-38, -38, 36, 76, 76, 10, { top: "a" }) +
      line(P(-38, 38, 10), P(-38, 38, 18), "ln"),
  },
  column: {
    title: "Column (a single pillar of cells)",
    draw: () => {
      let s = "";
      for (let i = 0; i < 4; i += 1)
        s += box(-14, -14, i * 18, 28, 28, 16, { top: i === 3 ? "a" : "a" });
      return s;
    },
  },
  sql: {
    title: "SQL / query (a code card)",
    draw: () => {
      const w = 72;
      const h = 60;
      const o = P(-36, -4, 74);
      let s = slabLeft(
        o,
        8,
        `M6,0 L${w - 6},0 Q${w},0 ${w},6 L${w},${h - 6} Q${w},${h} ${w - 6},${h} L6,${h} Q0,${h} 0,${h - 6} L0,6 Q0,0 6,0 Z`,
      );
      const front = P(-36, 4, 74);
      s += `<g transform="${onLeftFace(front)}"><path class="ds" d="M24,20 L14,30 L24,40 M48,20 L58,30 L48,40 M40,16 L32,44"/></g>`;
      return s;
    },
  },
};

const isMain =
  process.argv[1] &&
  resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMain) {
  mkdirSync(OUT, { recursive: true });
  const only = process.argv.slice(2);
  for (const [kind, icon] of Object.entries(ICONS)) {
    if (only.length && !only.includes(kind)) continue;
    writeFileSync(join(OUT, `${kind}.svg`), svg(kind, icon.draw()));
  }
  // the empty tile, for drawing a new icon by hand
  writeFileSync(
    join(HERE, "template.svg"),
    svg(
      "template",
      "<!-- draw the object here, on the top face centred on (120,118) -->",
    ),
  );
  console.log(`wrote ${Object.keys(ICONS).length} node SVGs to ${OUT}`);
}
