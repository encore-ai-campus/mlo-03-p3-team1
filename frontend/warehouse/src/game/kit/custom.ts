import { PICK_GRID, STORAGE_GRID, type RackGridDef } from '../world/layoutData';
import { KitBuilder, type Hex } from './builder';
import { registerKitModel } from './kitAssets';
import { C } from './palette';

/**
 * Models the kit does not have, built with the kit's own vocabulary (KitBuilder = its Builder port,
 * its palette, flat shading): the PRD's 5-level storage racks, pick shelves, workstations and the
 * office / rest / lobby furniture. Local frame: origin at the floor center of the footprint, front
 * (where a person stands or sits) towards +z, unless noted.
 */

const PI = Math.PI;
const b = () => new KitBuilder();

// ------------------------------------------------------------------ racks

/**
 * Selective pallet rack in the kit's rackShelf style (white perforated uprights, yellow beams, grey
 * decks), generalized to any number of sections and levels. Runs along z; depth along x.
 */
function palletRack(grid: RackGridDef, style: { beam: Hex; deck: Hex; post: Hex; braces: boolean; holeStep: number }) {
  const k = b();
  const L = grid.bays * grid.bayWidth;
  const sections = Math.max(1, Math.round(grid.bays / 2));
  const D = grid.depth;
  const levels = Array.from({ length: grid.levels }, (_, i) => grid.firstLevelY + i * grid.levelHeight);
  const h = grid.firstLevelY + grid.levels * grid.levelHeight - 0.1;
  const postW = grid.levels > 3 ? 0.1 : 0.07;
  const lines = Array.from({ length: sections + 1 }, (_, i) => -L / 2 + (i * L) / sections);
  for (const z of lines)
    for (const sx of [-1, 1]) {
      const x = sx * (D / 2);
      k.box(0.08, h, postW, style.post, x, h / 2 + 0.03, z);
      // Punched holes on the two aisle faces (quads, not boxes: there are thousands of them).
      for (let y = 0.45; y < h - 0.1; y += style.holeStep) hole(k, x + sx * 0.0405, y, z, sx);
      k.at(x, 0, z, 0, (f) => f.lathe([[0.17, 0], [0.16, 0.05], [0.08, 0.2], [0.07, 0.27]], 4, C.yellow));
      for (const y of levels) if (y > 0.2) k.box(0.14, 0.15, 0.16, style.beam, x, y - 0.06, z);
    }
  for (const y of levels) {
    for (let s = 0; s < sections; s += 1) {
      const z0 = lines[s];
      const z1 = lines[s + 1];
      const len = z1 - z0 - postW;
      const zc = (z0 + z1) / 2;
      k.box(D, 0.05, len, style.deck, 0, y - 0.025, zc);
      for (const sx of [-1, 1]) k.box(0.05, 0.1, len + 0.02, style.beam, sx * (D / 2 + 0.01), y - 0.05, zc);
    }
    for (const z of lines) k.box(D, 0.1, 0.05, style.beam, 0, y - 0.05, z);
  }
  if (style.braces)
    for (const z of lines)
      for (let i = 0; i < levels.length; i += 1) {
        const y0 = i === 0 ? 0.5 : levels[i] + 0.15;
        const y1 = i === levels.length - 1 ? h - 0.1 : levels[i + 1] - 0.2;
        const s = i % 2 ? 1 : -1;
        k.beam([-s * (D / 2), y0, z], [s * (D / 2), y1, z], 0.04, 0.04, C.grey);
      }
  return k.build();
}

/** Dark punched hole on an upright face looking along +x (side 1) or -x (side -1). */
function hole(k: KitBuilder, x: number, y: number, z: number, side: number) {
  const h = 0.06;
  const d = 0.025;
  if (side > 0) k.quad([x, y - h, z + d], [x, y - h, z - d], [x, y + h, z - d], [x, y + h, z + d], C.dark);
  else k.quad([x, y - h, z - d], [x, y - h, z + d], [x, y + h, z + d], [x, y + h, z - d], C.dark);
}

/**
 * The kit pallet (참고/src/props.js) with each runner's blocks and boards as one block: identical from
 * the aisles, 108 instead of 252 triangles, for the ~400 pallets on the racks.
 */
registerKitModel('rackPallet', () => {
  const k = b();
  const w = 1.5;
  const d = 1.1;
  for (let i = 0; i < 6; i += 1) k.box(w, 0.025, 0.15, i % 2 ? C.wood : 0xc2733a, 0, 0.158, -d / 2 + 0.075 + (i * (d - 0.15)) / 5);
  for (const x of [-w / 2 + 0.07, 0, w / 2 - 0.07]) k.box(0.14, 0.145, d, C.woodDark, x, 0.0725, 0);
  return k.build();
});

registerKitModel('storageRack', () => palletRack(STORAGE_GRID, { beam: C.yellow, deck: C.light, post: C.white, braces: true, holeStep: 0.22 }));
registerKitModel('pickShelf', () => palletRack(PICK_GRID, { beam: C.blue, deck: C.panel, post: C.white, braces: false, holeStep: 0.12 }));

// ------------------------------------------------------------------ workstations

/** Steel work table: blue frame, light top, lower shelf. Width along x, front +z. */
function table(k: KitBuilder, w: number, d: number, h: number, top: Hex = C.panel, frame: Hex = C.frame) {
  k.box(w, 0.05, d, top, 0, h - 0.025, 0);
  k.box(w + 0.02, 0.04, d + 0.02, C.mid, 0, h - 0.07, 0);
  for (const sx of [-1, 1])
    for (const sz of [-1, 1]) {
      k.box(0.06, h - 0.09, 0.06, frame, sx * (w / 2 - 0.06), (h - 0.09) / 2, sz * (d / 2 - 0.06));
      k.box(0.1, 0.02, 0.1, C.dark, sx * (w / 2 - 0.06), 0.01, sz * (d / 2 - 0.06));
    }
  k.box(w - 0.12, 0.03, d - 0.12, C.light, 0, 0.22, 0);
  for (const sz of [-1, 1]) k.box(w - 0.12, 0.05, 0.04, frame, 0, 0.2, sz * (d / 2 - 0.06));
}

function monitor(k: KitBuilder, x: number, y: number, z: number, w = 0.5, screen: Hex = 0x5d8fd1) {
  k.box(0.06, 0.18, 0.06, C.dark, x, y + 0.09, z - 0.02);
  k.box(0.22, 0.02, 0.16, C.dark, x, y + 0.01, z - 0.02);
  k.box(w, w * 0.62, 0.04, C.black, x, y + 0.18 + w * 0.31, z);
  k.box(w - 0.05, w * 0.62 - 0.05, 0.005, screen, x, y + 0.18 + w * 0.31, z + 0.022, 0, 0, 0, 'glow');
}

function workTable(variant: 'receiving' | 'inspection' | 'shipping', w: number, d: number) {
  const k = b();
  const h = 0.9;
  table(k, w, d, h);
  monitor(k, -w / 2 + 0.4, h, -d / 2 + 0.2, 0.42);
  k.box(0.36, 0.02, 0.14, C.mid, -w / 2 + 0.4, h + 0.01, -d / 2 + 0.45); // keyboard
  if (variant === 'inspection') {
    k.box(0.5, 0.05, 0.5, C.light, w / 2 - 0.45, h + 0.025, 0); // scale
    k.box(0.42, 0.01, 0.42, C.mid, w / 2 - 0.45, h + 0.055, 0);
    k.box(0.18, 0.08, 0.06, C.black, w / 2 - 0.45, h + 0.04, d / 2 - 0.12);
    k.box(0.14, 0.04, 0.01, 0x9ee37d, w / 2 - 0.45, h + 0.05, d / 2 - 0.088, 0, 0, 0, 'glow');
    k.beam([w / 2 - 0.1, h, -d / 2 + 0.1], [w / 2 - 0.1, h + 0.7, -d / 2 + 0.1], 0.03, 0.03, C.dark); // lamp arm
    k.beam([w / 2 - 0.1, h + 0.7, -d / 2 + 0.1], [w / 2 - 0.4, h + 0.6, -0.05], 0.03, 0.03, C.dark);
    k.cyl(0.06, 0.12, 0.1, 8, C.safety, w / 2 - 0.42, h + 0.56, -0.04);
  } else {
    k.box(0.3, 0.2, 0.3, C.white, w / 2 - 0.35, h + 0.1, -d / 2 + 0.25); // label printer
    k.box(0.2, 0.01, 0.12, C.dark, w / 2 - 0.35, h + 0.205, -d / 2 + 0.2);
    k.box(0.18, 0.06, 0.02, C.white, w / 2 - 0.35, h + 0.09, -d / 2 + 0.41);
    k.box(0.12, 0.04, 0.2, C.black, 0.1, h + 0.02, 0.15, 0, 0.4); // hand scanner
  }
  return k.build();
}

registerKitModel('workTable', () => workTable('receiving', 2.2, 1.0));
registerKitModel('inspectionTable', () => workTable('inspection', 2.4, 1.2));
registerKitModel('shippingDesk', () => workTable('shipping', 2.0, 0.9));

registerKitModel('packingTable', () => {
  const k = b();
  const w = 2.4;
  const d = 1.0;
  const h = 0.9;
  table(k, w, d, h, C.panel, C.blue);
  // Overhead frame with a monitor, tape and film rolls.
  for (const sx of [-1, 1]) k.box(0.05, 1.0, 0.05, C.blue, sx * (w / 2 - 0.08), h + 0.5, -d / 2 + 0.08);
  k.box(w - 0.1, 0.05, 0.3, C.blue, 0, h + 1.0, -d / 2 + 0.18);
  k.box(w - 0.2, 0.03, 0.26, C.light, 0, h + 0.55, -d / 2 + 0.18);
  monitor(k, 0.5, h + 0.565, -d / 2 + 0.2, 0.4);
  k.cyl(0.12, 0.12, 0.22, 10, C.light, -0.6, h + 0.72, -d / 2 + 0.18, 0, 0, PI / 2); // film roll
  k.cyl(0.05, 0.05, 0.24, 8, C.mid, -0.6, h + 0.72, -d / 2 + 0.18, 0, 0, PI / 2);
  k.box(0.2, 0.08, 0.1, C.red, -0.15, h + 0.04, 0.25); // tape dispenser
  k.cyl(0.05, 0.05, 0.06, 10, C.cream, -0.15, h + 0.12, 0.25, 0, 0, PI / 2);
  k.box(0.34, 0.02, 0.14, C.mid, 0.55, h + 0.01, 0.0); // keyboard
  return k.build();
});

/** Two-shelf rack for totes waiting at PACK-IN. Length along x, open front +z. */
export const TOTE_RACK = { length: 1.8, depth: 0.6, decks: [0.2, 0.78], height: 1.4 };
registerKitModel('toteRack', () => {
  const k = b();
  const { length: w, depth: d, decks, height: h } = TOTE_RACK;
  for (const sx of [-1, 1])
    for (const sz of [-1, 1]) k.box(0.05, h, 0.05, C.frame, sx * (w / 2 - 0.03), h / 2, sz * (d / 2 - 0.03));
  for (const y of [...decks, h - 0.03]) {
    k.box(w, 0.04, d, C.light, 0, y - 0.02, 0);
    k.box(w, 0.06, 0.03, C.yellow, 0, y - 0.04, d / 2);
  }
  // Roller lanes on the decks, sloping towards the packer.
  for (const y of decks) for (let x = -w / 2 + 0.15; x < w / 2; x += 0.3) k.box(0.02, 0.015, d - 0.06, C.mid, x, y + 0.008, 0);
  k.box(0.9, 0.25, 0.02, C.frame, 0, h - 0.18, d / 2 + 0.01);
  k.box(0.8, 0.17, 0.01, C.white, 0, h - 0.18, d / 2 + 0.022);
  return k.build();
});

registerKitModel('boxShelf', () => {
  const k = b();
  const w = 2.0;
  const d = 0.6;
  const h = 1.6;
  for (const sx of [-1, 1])
    for (const sz of [-1, 1]) k.box(0.05, h, 0.05, C.white, sx * (w / 2 - 0.03), h / 2, sz * (d / 2 - 0.03));
  [0.1, 0.62, 1.14].forEach((y, level) => {
    k.box(w, 0.04, d, C.light, 0, y, 0);
    k.box(w, 0.07, 0.03, C.yellow, 0, y - 0.02, d / 2);
    // Flat-packed cartons of three sizes.
    for (let i = 0; i < 3; i += 1) {
      const n = 4 + ((i + level) % 3) * 2;
      for (let j = 0; j < n; j += 1) k.box(0.55 - level * 0.08, 0.035, d - 0.1, j % 2 ? C.carton : C.cartonDark, -0.62 + i * 0.62, y + 0.04 + j * 0.037, 0);
    }
  });
  return k.build();
});

/** Hand-pushed picking cart: handle at -z, two decks for totes. */
export const PICK_CART = { width: 0.6, length: 1.0, decks: [0.22, 0.62] };
registerKitModel('pickCart', () => {
  const k = b();
  const { width: w, length: l, decks } = PICK_CART;
  for (const y of decks) {
    k.box(w, 0.03, l, C.light, 0, y, 0);
    for (const sx of [-1, 1]) k.box(0.03, 0.05, l, C.frame, sx * (w / 2), y + 0.02, 0);
  }
  for (const sx of [-1, 1])
    for (const sz of [-1, 1]) {
      k.box(0.035, sz < 0 ? 1.0 : 0.66, 0.035, C.frame, sx * (w / 2), (sz < 0 ? 1.0 : 0.66) / 2 + 0.08, sz * (l / 2 - 0.02));
      k.cyl(0.055, 0.055, 0.04, 8, C.dark, sx * (w / 2 - 0.02), 0.055, sz * (l / 2 - 0.05), 0, 0, PI / 2);
      k.box(0.05, 0.03, 0.05, C.mid, sx * (w / 2 - 0.02), 0.11, sz * (l / 2 - 0.05));
    }
  k.cyl(0.022, 0.022, w + 0.04, 6, C.dark, 0, 1.06, -l / 2 + 0.02, 0, 0, PI / 2);
  k.box(0.16, 0.1, 0.03, C.orange, 0, 0.9, -l / 2 + 0.005);
  return k.build();
});

registerKitModel('scanner', () => {
  const k = b();
  k.box(0.07, 0.04, 0.17, C.black, 0, 0, 0);
  k.box(0.06, 0.12, 0.05, C.dark, 0, -0.07, -0.05, 0.3);
  k.box(0.05, 0.02, 0.005, C.redLight, 0, 0, 0.086, 0, 0, 0, 'glow');
  k.box(0.05, 0.004, 0.07, 0x7fb8ff, 0, 0.021, -0.02, 0, 0, 0, 'glow');
  return k.build();
});

// ------------------------------------------------------------------ office

registerKitModel('desk', () => {
  const k = b();
  const w = 1.8;
  const d = 0.9;
  const h = 0.75;
  k.box(w, 0.04, d, C.white, 0, h - 0.02, 0);
  for (const sx of [-1, 1]) k.box(0.04, h - 0.04, d - 0.1, C.dark, sx * (w / 2 - 0.05), (h - 0.04) / 2, 0);
  k.box(w - 0.1, 0.35, 0.02, C.light, 0, h - 0.25, -d / 2 + 0.06);
  k.box(0.4, 0.55, d - 0.15, C.panel, w / 2 - 0.3, 0.3, 0); // drawers
  for (const y of [0.12, 0.3, 0.48]) k.box(0.12, 0.02, 0.01, C.mid, w / 2 - 0.3, y, d / 2 - 0.07);
  monitor(k, -0.15, h, -d / 2 + 0.22, 0.55);
  k.box(0.42, 0.02, 0.15, C.mid, -0.15, h + 0.01, 0.12);
  k.box(0.07, 0.02, 0.1, C.mid, 0.25, h + 0.01, 0.12);
  k.cyl(0.04, 0.04, 0.1, 8, C.red, 0.6, h + 0.05, -0.1);
  return k.build();
});

registerKitModel('managerDesk', () => {
  const k = b();
  const w = 2.4;
  const d = 1.1;
  const h = 0.78;
  k.box(w, 0.05, d, C.woodDark, 0, h - 0.025, 0);
  for (const sx of [-1, 1]) k.box(0.5, h - 0.05, d - 0.08, C.wood, sx * (w / 2 - 0.27), (h - 0.05) / 2, 0);
  k.box(w - 1.04, 0.45, 0.03, C.wood, 0, h - 0.3, -d / 2 + 0.06);
  monitor(k, -0.35, h, -d / 2 + 0.25, 0.55);
  monitor(k, 0.35, h, -d / 2 + 0.25, 0.55, 0x7ed3a5);
  k.box(0.45, 0.02, 0.15, C.mid, 0, h + 0.01, 0.15);
  k.box(0.3, 0.06, 0.22, C.white, -0.85, h + 0.03, 0.1); // papers
  k.box(0.08, 0.1, 0.08, C.green, 0.95, h + 0.05, -0.3);
  return k.build();
});

registerKitModel('meetingTable', () => {
  const k = b();
  k.box(3.0, 0.05, 1.4, C.wood, 0, 0.725, 0);
  for (const sx of [-1, 1]) {
    k.box(0.08, 0.7, 0.9, C.dark, sx * 1.1, 0.35, 0);
    k.box(0.12, 0.03, 1.1, C.dark, sx * 1.1, 0.015, 0);
  }
  k.box(0.36, 0.02, 0.26, C.dark, -0.6, 0.76, 0.1, 0, 0.3); // laptop
  k.box(0.34, 0.22, 0.015, C.mid, -0.62, 0.87, -0.02, -0.2, 0.3);
  k.box(0.22, 0.01, 0.3, C.white, 0.5, 0.755, -0.2, 0, -0.2);
  return k.build();
});

registerKitModel('officeChair', () => {
  const k = b();
  k.box(0.5, 0.08, 0.48, C.navy, 0, 0.47, 0.02);
  k.box(0.46, 0.55, 0.07, C.navy, 0, 0.82, -0.22, -0.12);
  k.box(0.06, 0.2, 0.06, C.dark, 0, 0.62, -0.2);
  k.cyl(0.03, 0.03, 0.3, 6, C.mid, 0, 0.29, 0);
  for (let i = 0; i < 5; i += 1) {
    const a = (i / 5) * PI * 2;
    k.beam([0, 0.08, 0], [Math.sin(a) * 0.3, 0.06, Math.cos(a) * 0.3], 0.05, 0.04, C.black);
    k.cyl(0.035, 0.035, 0.04, 6, C.black, Math.sin(a) * 0.3, 0.035, Math.cos(a) * 0.3, 0, a, PI / 2);
  }
  for (const sx of [-1, 1]) k.box(0.04, 0.04, 0.3, C.dark, sx * 0.27, 0.62, 0.02);
  return k.build();
});

registerKitModel('restChair', () => {
  const k = b();
  k.box(0.44, 0.04, 0.42, C.sky, 0, 0.45, 0.02);
  k.box(0.42, 0.34, 0.04, C.sky, 0, 0.7, -0.2, -0.1);
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) k.box(0.03, 0.45, 0.03, C.grey, sx * 0.19, 0.225, sz * 0.18);
  return k.build();
});

registerKitModel('restTable', () => {
  const k = b();
  k.cyl(0.7, 0.7, 0.04, 14, C.white, 0, 0.73, 0);
  k.cyl(0.71, 0.71, 0.02, 14, C.light, 0, 0.705, 0);
  k.cyl(0.05, 0.05, 0.7, 8, C.grey, 0, 0.36, 0);
  k.cyl(0.32, 0.36, 0.04, 10, C.dark, 0, 0.02, 0);
  k.cyl(0.05, 0.045, 0.1, 8, C.white, 0.2, 0.8, 0.1); // cups
  k.cyl(0.05, 0.045, 0.1, 8, C.red, -0.25, 0.8, -0.15);
  return k.build();
});

function vending(body: Hex, items: Hex[]) {
  const k = b();
  const w = 1.4;
  const h = 1.9;
  const d = 0.9;
  k.box(w, h, d, body, 0, h / 2, 0);
  k.box(w - 0.5, h - 0.55, 0.02, null, -0.2, h / 2 + 0.12, d / 2 + 0.005, 0, 0, 0, 'glass');
  for (let row = 0; row < 5; row += 1) {
    const y = 0.62 + row * 0.24;
    k.box(w - 0.55, 0.02, 0.5, C.light, -0.2, y, d / 2 - 0.27);
    for (let i = 0; i < 6; i += 1) k.box(0.1, 0.16, 0.12, items[(i + row) % items.length], -0.58 + i * 0.15, y + 0.09, d / 2 - 0.1);
  }
  k.box(0.38, 0.95, 0.03, C.dark, w / 2 - 0.22, 1.1, d / 2 + 0.01);
  k.box(0.26, 0.12, 0.01, 0x9ee37d, w / 2 - 0.22, 1.42, d / 2 + 0.03, 0, 0, 0, 'glow');
  for (let i = 0; i < 6; i += 1) k.box(0.06, 0.06, 0.01, C.light, w / 2 - 0.3 + (i % 3) * 0.08, 1.2 - Math.floor(i / 3) * 0.08, d / 2 + 0.03);
  k.box(w - 0.55, 0.22, 0.04, C.black, -0.2, 0.25, d / 2 + 0.01);
  k.box(w - 0.1, 0.22, 0.02, C.white, 0, h - 0.13, d / 2 + 0.005, 0, 0, 0, 'glow');
  return k.build();
}
registerKitModel('vendingDrink', () => vending(C.red, [C.sky, C.orange, C.green, C.white, C.yellow]));
registerKitModel('vendingSnack', () => vending(C.blue, [C.yellow, C.orange, C.red, C.cream, C.pink]));

registerKitModel('waterCooler', () => {
  const k = b();
  k.box(0.36, 0.86, 0.36, C.white, 0, 0.43, 0);
  k.box(0.3, 0.2, 0.02, C.light, 0, 0.62, 0.19);
  for (const [x, c] of [
    [-0.07, C.sky],
    [0.07, C.red],
  ] as const)
    k.box(0.04, 0.06, 0.05, c, x, 0.66, 0.21);
  k.lathe([[0.15, 0.86], [0.16, 0.9], [0.16, 1.12], [0.1, 1.2], [0.05, 1.22]], 10, C.tealGlass, 'gloss');
  return k.build();
});

registerKitModel('sofa', () => {
  const k = b();
  const w = 2.4;
  k.box(w, 0.25, 0.86, C.navy, 0, 0.25, 0);
  for (let i = 0; i < 3; i += 1) k.box(0.74, 0.14, 0.62, C.blue, -0.76 + i * 0.76, 0.44, 0.08);
  k.box(w, 0.55, 0.2, C.navy, 0, 0.62, -0.33);
  for (const sx of [-1, 1]) k.box(0.18, 0.35, 0.86, C.navy, sx * (w / 2 - 0.09), 0.52, 0);
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) k.box(0.06, 0.12, 0.06, C.dark, sx * (w / 2 - 0.1), 0.06, sz * 0.35);
  return k.build();
});

registerKitModel('coffeeTable', () => {
  const k = b();
  k.box(0.6, 0.05, 1.2, C.wood, 0, 0.38, 0);
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) k.box(0.05, 0.36, 0.05, C.dark, sx * 0.25, 0.18, sz * 0.55);
  k.box(0.22, 0.02, 0.3, C.white, 0, 0.415, 0.2, 0, 0.3);
  return k.build();
});

registerKitModel('locker', () => {
  const k = b();
  const w = 3.6;
  const h = 1.9;
  const d = 0.6;
  k.box(w, h, d - 0.04, C.blue, 0, h / 2, -0.02);
  k.box(w, 0.08, d, C.dark, 0, 0.04, 0);
  const cols = 6;
  for (let i = 0; i < cols; i += 1) {
    const x = -w / 2 + (i + 0.5) * (w / cols);
    for (const [y, hh] of [
      [0.12, 0.86],
      [1.0, 0.86],
    ] as const) {
      k.box(w / cols - 0.04, hh - 0.04, 0.02, C.sky, x, y + hh / 2, d / 2 - 0.01);
      for (let v = 0; v < 3; v += 1) k.box(0.3, 0.015, 0.01, C.navy, x, y + hh - 0.12 - v * 0.04, d / 2 + 0.002);
      k.box(0.03, 0.12, 0.02, C.light, x + w / cols / 2 - 0.08, y + hh / 2, d / 2 + 0.01);
      k.box(0.1, 0.05, 0.005, C.white, x - 0.12, y + hh - 0.28, d / 2 + 0.003);
    }
  }
  return k.build();
});

registerKitModel('gearRack', () => {
  const k = b();
  const w = 2.0;
  const h = 1.8;
  for (const sx of [-1, 1]) {
    k.box(0.05, h, 0.05, C.dark, sx * (w / 2 - 0.03), h / 2, -0.18);
    k.box(0.08, 0.03, 0.45, C.dark, sx * (w / 2 - 0.03), 0.015, 0);
  }
  k.box(w, 0.04, 0.4, C.light, 0, 1.45, -0.02); // helmet shelf
  k.box(w, 0.03, 0.03, C.mid, 0, 1.2, 0.05); // hanger bar
  [C.vest, C.vest, C.orange, C.vest, C.orange].forEach((c, i) => {
    const x = -0.72 + i * 0.36;
    k.box(0.3, 0.5, 0.06, c, x, 0.93, 0.05);
    k.box(0.3, 0.03, 0.062, C.white, x, 0.86, 0.05);
    k.box(0.3, 0.03, 0.062, C.white, x, 1.0, 0.05);
  });
  k.box(w, 0.3, 0.35, C.mid, 0, 0.15, -0.02); // boot bench
  for (let i = 0; i < 4; i += 1) k.box(0.14, 0.1, 0.26, C.black, -0.6 + i * 0.4, 0.35, 0);
  return k.build();
});

registerKitModel('bench', () => {
  const k = b();
  for (let i = 0; i < 3; i += 1) k.box(2.0, 0.04, 0.13, C.wood, 0, 0.43, -0.15 + i * 0.15);
  for (const sx of [-1, 1]) {
    k.box(0.05, 0.42, 0.4, C.dark, sx * 0.85, 0.21, 0);
  }
  return k.build();
});

registerKitModel('plant', () => {
  const k = b();
  k.lathe([[0.16, 0], [0.22, 0.38], [0.24, 0.42], [0.2, 0.42]], 8, C.white);
  k.cyl(0.2, 0.2, 0.02, 8, C.brown, 0, 0.405, 0);
  k.cyl(0.03, 0.03, 0.5, 5, C.greenDark, 0, 0.62, 0);
  const leaves: [number, number, number, number][] = [
    [0, 0.9, 0, 0],
    [0.15, 0.75, 0.05, 0.6],
    [-0.14, 0.8, -0.06, -0.6],
    [0.05, 1.05, -0.12, 2.2],
    [-0.06, 1.15, 0.1, -2.4],
    [0.12, 1.2, 0.02, 1.2],
  ];
  leaves.forEach(([x, y, z, r], i) => k.cyl(0.0, 0.17, 0.42, 4, i % 2 ? C.green : C.greenDark, x, y + 0.1, z, 0.3, r, 0.4));
  return k.build();
});

registerKitModel('printer', () => {
  const k = b();
  k.box(0.75, 0.55, 0.55, C.dark, 0, 0.275, 0);
  k.box(0.7, 0.4, 0.55, C.panel, 0, 0.75, 0);
  k.box(0.5, 0.03, 0.3, C.white, 0, 0.96, 0.05);
  k.box(0.2, 0.06, 0.12, C.mid, 0.2, 0.92, 0.22);
  k.box(0.12, 0.04, 0.005, 0x7fb8ff, 0.2, 0.93, 0.283, 0, 0, 0, 'glow');
  k.box(0.5, 0.05, 0.12, C.light, 0, 0.62, 0.3);
  return k.build();
});

registerKitModel('noticeBoard', () => {
  const k = b();
  k.box(2.4, 1.2, 0.04, C.cream, 0, 0.6, 0);
  for (const sy of [-1, 1]) k.box(2.46, 0.05, 0.06, C.wood, 0, 0.6 + sy * 0.6, 0.01);
  for (const sx of [-1, 1]) k.box(0.05, 1.25, 0.06, C.wood, sx * 1.21, 0.6, 0.01);
  return k.build();
});

/** Glass office partition of a given length (along x): white base panel, glass, blue frame. */
export function partitionId(length: number, height: number): string {
  const id = `partition:${length.toFixed(2)}x${height.toFixed(2)}`;
  try {
    registerKitModel(id, () => {
      const k = b();
      const base = 0.9;
      k.box(length, base, 0.08, C.panel, 0, base / 2, 0);
      k.box(length, height - base, 0.02, null, 0, base + (height - base) / 2, 0, 0, 0, 0, 'glass');
      k.box(length, 0.06, 0.1, C.frame, 0, height - 0.03, 0);
      k.box(length, 0.05, 0.1, C.frame, 0, base, 0);
      const n = Math.max(1, Math.round(length / 1.25));
      for (let i = 0; i <= n; i += 1) k.box(0.06, height, 0.1, C.frame, -length / 2 + (i * length) / n, height / 2, 0);
      return k.build();
    });
  } catch {
    /* already registered */
  }
  return id;
}

/** Plain painted block (door lintels, plinths) in a kit color. */
export function blockId(w: number, h: number, d: number, color: Hex): string {
  const id = `block:${w.toFixed(2)}x${h.toFixed(2)}x${d.toFixed(2)}:${color.toString(16)}`;
  try {
    registerKitModel(id, () => {
      const k = b();
      k.box(w, h, d, color, 0, 0, 0);
      return k.build();
    });
  } catch {
    /* already registered */
  }
  return id;
}
