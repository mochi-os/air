// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The signs on this unit's keys that the shared set has none of, and the small mark
// that says what kind of waypoint a name is.

import { box, type Context, craft, D, fall, INK, line, shape, sign, signs, write } from '../paint'
import { style } from '../symbols'
import { fitted, type Widget } from '../touch'
import type { Desk, Spot } from './state'

export const disc = (c: Context, x: number, y: number, r: number, fill: string | CanvasGradient | null, edge: string | null = null, thick = 1): void => {
  c.beginPath()
  c.arc(x, y, r, 0, 7)
  if (fill) { c.fillStyle = fill; c.fill() }
  if (edge) { c.strokeStyle = edge; c.lineWidth = thick; c.stroke() }
}
const bow = (c: Context, x: number, y: number, r: number, from: number, to: number, ink: string, thick: number): void => {
  c.beginPath()
  c.arc(x, y, r, from, to)
  c.strokeStyle = ink
  c.lineWidth = thick
  c.stroke()
}
// tool is the spanner laid over what is to be set.
const tool = (c: Context, r: number): void => {
  c.save()
  c.translate(-r * 0.45, -r * 0.2)
  c.rotate(40 * D)
  box(c, -r * 0.1, -r * 0.4, r * 0.2, r * 1.1, r * 0.08, '#d5dae0', '#767f89', 1)
  disc(c, 0, -r * 0.5, r * 0.28, '#d5dae0', '#767f89', 1)
  shape(c, [[-r * 0.1, -r * 0.85], [r * 0.1, -r * 0.85], [r * 0.1, -r * 0.48], [-r * 0.1, -r * 0.48]], '#10151b')
  c.restore()
}
const sheet = (c: Context, r: number): void => box(c, -r * 0.65, -r * 0.9, r * 1.3, r * 1.8, 2, '#dfe5ea', '#6c757f', 1)
const mast = (c: Context, r: number): void => {
  line(c, [[-r * 0.35, r * 0.9], [0, -r * 0.4], [r * 0.35, r * 0.9]], '#cfd6dd', r * 0.12)
  for (const h of [0.2, 0.55]) line(c, [[-r * 0.35 * (h + 0.3), r * h], [r * 0.35 * (h + 0.3), r * h]], '#cfd6dd', r * 0.08)
  for (const s of [0.35, 0.6]) for (const w of [0, Math.PI]) bow(c, 0, -r * 0.45, r * s, w - 0.7, w + 0.7, '#3fc3e2', r * 0.1)
}
const loop = (c: Context, r: number, ink: string): void => { c.beginPath(); c.arc(r * 0.4, 0, r * 0.38, -Math.PI / 2, Math.PI / 2); c.arc(-r * 0.4, 0, r * 0.38, Math.PI / 2, -Math.PI / 2); c.closePath(); c.strokeStyle = ink; c.lineWidth = r * 0.16; c.stroke() }

const OWN: Record<string, (c: Context, r: number, ink: string) => void> = {
  lens: (c, r) => { line(c, [[-r * 0.85, r * 0.9], [-r * 0.1, r * 0.15]], '#cfd6dd', r * 0.28); disc(c, r * 0.25, -r * 0.2, r * 0.6, '#0b2530', '#dfe6ec', r * 0.16) },
  airport: (c, r) => { for (let k = 0; k < 4; k++) line(c, [[0, 0], [r * 0.95 * Math.cos(k * 90 * D), r * 0.95 * Math.sin(k * 90 * D)]], INK.magenta, r * 0.4); disc(c, 0, 0, r * 0.68, INK.magenta); line(c, [[-r * 0.4, r * 0.4], [r * 0.4, -r * 0.4]], INK.white, r * 0.22) },
  fix: (c, r) => shape(c, [[0, -r * 0.8], [r * 0.85, r * 0.7], [-r * 0.85, r * 0.7]], '#19d3e0'),
  vor: (c, r) => { shape(c, [0, 1, 2, 3, 4, 5].map((k) => [r * 0.8 * Math.cos(k * 60 * D), r * 0.8 * Math.sin(k * 60 * D)] as const), null, '#19d3e0', r * 0.22); disc(c, 0, 0, r * 0.18, '#19d3e0') },
  visual: (c, r) => { for (let k = 0; k < 8; k++) bow(c, 0, 0, r * 0.85, (k * 45 + 8) * D, (k * 45 + 36) * D, '#f08a1c', r * 0.14); shape(c, [[0, -r * 0.5], [r * 0.45, r * 0.35], [-r * 0.45, r * 0.35]], '#f08a1c') },
  ndb: (c, r) => { for (const [q, n] of [[0.25, 6], [0.55, 12], [0.85, 18]]) for (let k = 0; k < n; k++) disc(c, r * q * Math.cos((k * 2 * Math.PI) / n), r * q * Math.sin((k * 2 * Math.PI) / n), r * 0.08, INK.magenta) },
  user: (c, r) => box(c, -r * 0.7, -r * 0.7, r * 1.4, r * 1.4, 1, '#f08a1c', '#7a3f00', 1),
  create: (c, r) => { box(c, -r * 0.75, -r * 0.75, r * 1.2, r * 1.2, 1, '#f08a1c', '#7a3f00', 1); line(c, [[r * 0.9, r * 0.9], [0, 0]], '#8a5a26', r * 0.18); for (let k = 0; k < 8; k++) line(c, [[-r * 0.05, -r * 0.05], [-r * 0.05 + r * 0.45 * Math.cos(k * 45 * D), -r * 0.05 + r * 0.45 * Math.sin(k * 45 * D)]], '#c8f4ff', r * 0.08) },
  city: (c, r) => { for (const [x, h] of [[-0.75, 0.7], [-0.25, 1.4], [0.25, 1]]) { box(c, x * r, (0.8 - h) * r, r * 0.44, h * r, 0, '#aeb9c4', '#5b6670', 1); for (let k = 0; k < h * 3 - 1; k++) line(c, [[(x + 0.1) * r, (0.95 - h + k * 0.33) * r], [(x + 0.34) * r, (0.95 - h + k * 0.33) * r]], '#2b3a48', r * 0.1) } },
  title: (c, r, ink) => { write(c, 'Abc', 0, -r * 0.15, r * 0.95, ink, 'center', 700); line(c, [[-r * 0.8, r * 0.55], [r * 0.8, r * 0.55]], '#3fc3e2', r * 0.12) },
  airspace: (c, r) => { for (const [y, w] of [[-0.6, 0.95], [0, 0.65], [0.6, 0.4]]) { c.beginPath(); c.ellipse(0, y * r, w * r, r * 0.22, 0, 0, 7); c.strokeStyle = '#19d3e0'; c.lineWidth = r * 0.1; c.stroke() } for (const w of [1, -1]) line(c, [[w * r * 0.95, -r * 0.6], [w * r * 0.65, 0], [w * r * 0.4, r * 0.6]], '#19d3e0', r * 0.08) },
  centre: (c, r) => { bow(c, 0, r * 0.7, r * 1.2, -Math.PI * 0.85, -Math.PI * 0.15, '#3fc3e2', r * 0.12); bow(c, 0, r * 0.7, r * 0.7, -Math.PI * 0.85, -Math.PI * 0.15, '#3fc3e2', r * 0.1); shape(c, [[0, r * 0.7], [r * 0.3, -r * 0.8], [r * 0.7, -r * 0.55]], '#dfe5ea') },
  station: (c, r) => { box(c, -r * 0.2, -r * 0.7, r * 1.05, r * 0.8, 2, '#0f55c8', '#cfd6dd', r * 0.1); box(c, -r * 0.05, r * 0.25, r * 0.8, r * 0.2, 1, '#cfd6dd'); sign(c, 'headset', -r * 0.5, r * 0.25, r * 1.1) },
  vane: (c, r) => { line(c, [[0, r * 0.95], [0, -r * 0.6]], '#dfe5ea', r * 0.1); line(c, [[-r * 0.8, -r * 0.35], [r * 0.8, -r * 0.35]], '#dfe5ea', r * 0.1); shape(c, [[r * 0.95, -r * 0.35], [r * 0.55, -r * 0.6], [r * 0.55, -r * 0.1]], '#3fc3e2'); for (const x of [-0.6, 0, 0.6]) disc(c, x * r, r * 0.25, r * 0.16, '#dfe5ea'); line(c, [[-r * 0.6, r * 0.25], [r * 0.6, r * 0.25]], '#dfe5ea', r * 0.08) },
  runway: (c, r) => { shape(c, [[-r * 0.25, -r * 0.9], [r * 0.25, -r * 0.9], [r * 0.6, r * 0.9], [-r * 0.6, r * 0.9]], '#5b6670', '#cfd6dd', 1); for (const y of [-0.65, -0.2, 0.35]) line(c, [[0, y * r], [0, (y + 0.28) * r]], INK.white, r * 0.12) },
  mast: (c, r) => mast(c, r),
  notes: (c, r) => { shape(c, [[0, -r * 0.8], [r * 0.9, r * 0.75], [-r * 0.9, r * 0.75]], '#3f9ed8', '#dff2ff', r * 0.1); write(c, '!', 0, r * 0.25, r * 0.95, INK.white, 'center', 700) },
  services: (c, r) => { sign(c, 'globe', r * 0.2, r * 0.2, r * 1.3); line(c, [[-r * 0.9, -r * 0.9], [-r * 0.35, -r * 0.35]], '#dfe5ea', r * 0.24); for (const q of [0.35, 0.6]) bow(c, -r * 0.35, -r * 0.35, r * q, 0, Math.PI / 2, '#f0e13c', r * 0.09); line(c, [[-r, -r * 0.35], [-r * 0.35, -r]], '#3d74e0', r * 0.2) },
  emergency: (c, r) => { shape(c, [[0, -r * 0.9], [r, r * 0.8], [-r, r * 0.8]], '#d02020', INK.white, r * 0.12); write(c, '!', 0, r * 0.25, r * 1.1, INK.white, 'center', 700) },
  bell: (c, r) => { disc(c, 0, -r * 0.1, r * 0.55, '#8fe6f7'); box(c, -r * 0.55, -r * 0.1, r * 1.1, r * 0.6, 2, '#3fc3e2'); box(c, -r * 0.75, r * 0.45, r * 1.5, r * 0.2, 2, '#8fe6f7'); disc(c, 0, r * 0.8, r * 0.16, '#cfd6dd'); for (const a of [-50, -20, 10]) line(c, [[r * 0.6 * Math.cos(a * D), r * 0.6 * Math.sin(a * D)], [r * Math.cos(a * D), r * Math.sin(a * D)]], INK.lamp, r * 0.1) },
  speaker: (c, r) => { shape(c, [[-r * 0.7, -r * 0.3], [-r * 0.25, -r * 0.3], [r * 0.2, -r * 0.8], [r * 0.2, r * 0.8], [-r * 0.25, r * 0.3], [-r * 0.7, r * 0.3]], '#cfd6dd', '#6c757f', 1); for (const q of [0.35, 0.65]) bow(c, r * 0.25, 0, r * q, -0.8, 0.8, '#3fc3e2', r * 0.11) },
  ruler: (c, r) => { box(c, -r * 0.95, -r * 0.05, r * 1.9, r * 0.6, 1, '#e4d06a', '#8a7a20', 1); for (let k = 0; k < 7; k++) line(c, [[(-0.8 + k * 0.27) * r, -r * 0.05], [(-0.8 + k * 0.27) * r, r * (k % 2 ? 0.15 : 0.28)]], '#3a3410', r * 0.06); disc(c, r * 0.35, -r * 0.5, r * 0.42, '#e8eef2', '#6b7680', r * 0.1); line(c, [[r * 0.35, -r * 0.5], [r * 0.6, -r * 0.7]], '#d02020', r * 0.09) },
  light: (c, r) => { box(c, -r * 0.8, -r * 0.7, r * 1.6, r * 1.3, 3, '#0b0e13', '#cfd6dd', r * 0.1); ['#3fc3e2', '#3d74e0', '#e04fe0'].forEach((k, i) => { c.fillStyle = k; c.fillRect(-r * 0.62, (-0.52 + i * 0.32) * r, r * 1.24, r * 0.3) }); tool(c, r) },
  fields: (c, r) => { box(c, -r * 0.7, -r * 0.7, r * 1.6, r * 1.3, 3, '#0b0e13', '#cfd6dd', r * 0.1); box(c, r * 0.45, -r * 0.5, r * 0.28, r * 0.5, 0, '#3fc3e2'); tool(c, r) },
  slots: (c, r) => { box(c, -r * 0.7, -r * 0.7, r * 1.6, r * 1.3, 3, '#0b0e13', '#cfd6dd', r * 0.1); box(c, r * 0.05, r * 0.25, r * 0.6, r * 0.2, 0, '#3fc3e2'); tool(c, r) },
  chip: (c, r) => { for (let k = 0; k < 4; k++) for (const w of [1, -1]) line(c, [[w * r * 0.5, (-0.45 + k * 0.3) * r], [w * r * 0.9, (-0.45 + k * 0.3) * r]], '#cfd6dd', r * 0.1); box(c, -r * 0.6, -r * 0.7, r * 1.2, r * 1.4, 3, '#20303c', '#8d9aa8', 1.4); write(c, 'i', 0, 0, r, '#3fc3e2', 'center', 700) },
  setup: (c, r) => { sign(c, 'system', r * 0.15, 0, r * 1.7); tool(c, r) },
  phone: (c, r) => { box(c, -r * 0.45, -r * 0.9, r * 0.9, r * 1.8, 5, '#20303c', '#cfd6dd', r * 0.1); c.fillStyle = '#3fc3e2'; c.fillRect(-r * 0.32, -r * 0.6, r * 0.64, r * 0.9); disc(c, 0, r * 0.6, r * 0.12, '#cfd6dd') },
  link: (c, r) => { box(c, -r * 0.85, -r * 0.7, r * 0.75, r * 1.3, 4, '#20303c', '#cfd6dd', r * 0.09); for (const q of [0.3, 0.55, 0.8]) bow(c, r * 0.05, 0, r * q, -0.7, 0.7, '#3fc3e2', r * 0.1) },
  satellite: (c, r) => { c.save(); c.rotate(-40 * D); for (const w of [1, -1]) box(c, w > 0 ? r * 0.3 : -r * 1.0, -r * 0.24, r * 0.7, r * 0.48, 1, '#3d74e0', '#9cc0ff', 1); box(c, -r * 0.24, -r * 0.34, r * 0.48, r * 0.68, 2, '#dfe5ea', '#6c757f', 1); c.restore(); for (const q of [0.35, 0.6]) bow(c, r * 0.2, r * 0.3, r * q, 0.1, 1.3, '#f0e13c', r * 0.09) },
  boxes: (c, r) => { for (const y of [-0.75, -0.2, 0.35]) { box(c, -r * 0.85, y * r, r * 1.7, r * 0.46, 2, '#3a4652', '#aeb9c4', 1); disc(c, r * 0.6, (y + 0.23) * r, r * 0.09, INK.lamp) } },
  voice: (c, r) => { sign(c, 'person', -r * 0.3, r * 0.05, r * 1.5); for (const q of [0.3, 0.55, 0.8]) bow(c, r * 0.1, -r * 0.2, r * q, -0.6, 0.6, '#f0e13c', r * 0.1) },
  date: (c, r) => { box(c, -r * 0.8, -r * 0.7, r * 1.2, r * 1.3, 2, '#dfe5ea', '#6c757f', 1); c.fillStyle = '#d02020'; c.fillRect(-r * 0.8, -r * 0.7, r * 1.2, r * 0.3); sign(c, 'timer', r * 0.4, r * 0.3, r * 1.1) },
  needle: (c, r) => { disc(c, 0, 0, r * 0.85, '#0b0e13', '#cfd6dd', r * 0.08); for (const [x, ink] of [[0, INK.magenta]] as const) { shape(c, [[x, -r * 0.7], [r * 0.16, -r * 0.4], [-r * 0.16, -r * 0.4]], ink); line(c, [[0, -r * 0.45], [0, -r * 0.3]], ink, r * 0.12); line(c, [[r * 0.18, -r * 0.25], [r * 0.18, r * 0.25]], ink, r * 0.12); line(c, [[0, r * 0.3], [0, r * 0.7]], ink, r * 0.12) } for (const x of [-0.5, -0.25, 0.25, 0.5]) disc(c, x * r, 0, r * 0.05, INK.white) },
  keys: (c, r) => { box(c, -r * 0.95, -r * 0.55, r * 1.9, r * 1.1, 3, '#20303c', '#cfd6dd', r * 0.08); for (let y = 0; y < 3; y++) for (let x = 0; x < 6; x++) box(c, (-0.82 + x * 0.28) * r, (-0.42 + y * 0.29) * r, r * 0.2, r * 0.2, 1, '#cfd6dd') },
  power: (c, r) => { bow(c, 0, r * 0.1, r * 0.65, -Math.PI * 0.32, Math.PI * 1.32, INK.lamp, r * 0.18); line(c, [[0, -r * 0.85], [0, r * 0.1]], INK.lamp, r * 0.18) },
  undo: (c, r) => { bow(c, 0, 0, r * 0.6, -Math.PI * 0.35, Math.PI * 1.25, '#3fc3e2', r * 0.2); shape(c, [[-r * 0.85, -r * 0.65], [-r * 0.1, -r * 0.6], [-r * 0.55, -r * 0.05]], '#3fc3e2') },
  note: (c, r) => { box(c, -r * 0.85, -r * 0.6, r * 1.7, r * 1.15, 3, '#dfe5ea', '#6c757f', 1); line(c, [[-r * 0.8, -r * 0.55], [0, r * 0.1], [r * 0.8, -r * 0.55]], '#5b6670', r * 0.1); sign(c, 'timer', r * 0.5, r * 0.45, r) },
  compose: (c, r) => { box(c, -r * 0.85, -r * 0.7, r * 1.3, r * 1.5, 2, '#dfe5ea', '#6c757f', 1); for (let k = 0; k < 4; k++) line(c, [[-r * 0.65, (-0.4 + k * 0.3) * r], [r * 0.25, (-0.4 + k * 0.3) * r]], '#5b6670', r * 0.07); line(c, [[-r * 0.1, r * 0.35], [r * 0.85, -r * 0.7]], '#3fc3e2', r * 0.24); shape(c, [[-r * 0.3, r * 0.6], [-r * 0.2, r * 0.25], [r * 0.02, r * 0.45]], '#f0e13c') },
  demo: (c, r) => { const six = (q: number) => [0, 1, 2, 3, 4, 5].map((k) => [r * q * Math.cos(k * 60 * D), r * q * Math.sin(k * 60 * D)] as const); shape(c, six(0.98), '#2f7fb8', '#8fd0f2', r * 0.12); write(c, 'D', 0, r * 0.05, r * 1.15, '#04070a', 'center', 700) },
  calculator: (c, r) => { box(c, -r * 0.65, -r * 0.9, r * 1.3, r * 1.8, 4, '#3a4652', '#aeb9c4', 1); c.fillStyle = '#9fd8b0'; c.fillRect(-r * 0.48, -r * 0.72, r * 0.96, r * 0.4); for (let y = 0; y < 3; y++) for (let x = 0; x < 3; x++) box(c, (-0.48 + x * 0.35) * r, (-0.12 + y * 0.32) * r, r * 0.26, r * 0.22, 1, '#dfe5ea') },
  pump: (c, r) => { box(c, -r * 0.65, -r * 0.85, r * 0.9, r * 1.7, 3, '#d02020', '#7a1010', 1); c.fillStyle = '#dfe5ea'; c.fillRect(-r * 0.48, -r * 0.65, r * 0.56, r * 0.45); line(c, [[r * 0.25, r * 0.2], [r * 0.55, r * 0.3], [r * 0.6, -r * 0.3], [r * 0.4, -r * 0.65]], '#cfd6dd', r * 0.12) },
  suitcase: (c, r) => { box(c, -r * 0.85, -r * 0.4, r * 1.7, r * 1.15, 4, '#8a5a26', '#e0b070', 1); box(c, -r * 0.3, -r * 0.7, r * 0.6, r * 0.32, 3, null, '#e0b070', r * 0.12); for (const x of [-0.5, 0.5]) line(c, [[x * r, -r * 0.4], [x * r, r * 0.75]], '#e0b070', r * 0.1) },
  profile: (c, r) => { line(c, [[-r * 0.95, -r * 0.45], [-r * 0.2, -r * 0.45], [r * 0.6, r * 0.5], [r * 0.95, r * 0.5]], INK.magenta, r * 0.15); disc(c, -r * 0.2, -r * 0.45, r * 0.14, INK.white); disc(c, r * 0.6, r * 0.5, r * 0.14, INK.white); c.save(); c.translate(-r * 0.55, -r * 0.75); c.rotate(100 * D); craft(c, r * 0.7, false); c.restore() },
  integrity: (c, r) => { sign(c, 'globe', -r * 0.2, r * 0.25, r * 1.2); c.save(); c.translate(r * 0.45, -r * 0.45); c.scale(0.55, 0.55); OWN.satellite(c, r, INK.white); c.restore() },
  log: (c, r) => { sheet(c, r); for (let k = 0; k < 5; k++) line(c, [[-r * 0.45, (-0.6 + k * 0.28) * r], [r * 0.45, (-0.6 + k * 0.28) * r]], '#5b6670', r * 0.07); line(c, [[r * 0.85, -r * 0.7], [0, r * 0.7]], '#e0a030', r * 0.16) },
  gas: (c, r, ink) => { disc(c, -r * 0.1, 0, r * 0.8, '#5b6670', '#aeb9c4', 1); write(c, 'CO', -r * 0.1, 0, r * 0.8, ink, 'center', 700) },
  glide: (c, r) => { line(c, [[-r * 0.9, -r * 0.4], [r * 0.9, r * 0.7]], '#f0e13c', r * 0.12); c.save(); c.translate(-r * 0.15, -r * 0.2); c.rotate(110 * D); craft(c, r * 1.1, false, '#f0e13c'); c.restore(); line(c, [[-r * 0.9, r * 0.85], [r * 0.95, r * 0.85]], '#8a9440', r * 0.14) },
  descent: (c, r) => { shape(c, [[0, r * 0.9], [r * 0.7, r * 0.05], [r * 0.28, r * 0.05], [r * 0.28, -r * 0.85], [-r * 0.28, -r * 0.85], [-r * 0.28, r * 0.05], [-r * 0.7, r * 0.05]], '#d02020', INK.white, r * 0.08) },
  music: (c, r) => { line(c, [[-r * 0.4, r * 0.5], [-r * 0.4, -r * 0.6], [r * 0.6, -r * 0.85], [r * 0.6, r * 0.25]], '#3fc3e2', r * 0.16); disc(c, -r * 0.62, r * 0.55, r * 0.26, '#3fc3e2'); disc(c, r * 0.38, r * 0.3, r * 0.26, '#3fc3e2') },
  mail: (c, r) => { box(c, -r * 0.9, -r * 0.6, r * 1.8, r * 1.2, 3, '#dfe5ea', '#6c757f', 1); line(c, [[-r * 0.85, -r * 0.55], [0, r * 0.15], [r * 0.85, -r * 0.55]], '#5b6670', r * 0.1) },
  report: (c, r) => { sign(c, 'globe', -r * 0.25, r * 0.2, r * 1.3); shape(c, [[r * 0.45, r * 0.35], [r * 0.8, -r * 0.35], [r * 0.1, -r * 0.35]], '#d02020'); disc(c, r * 0.45, -r * 0.45, r * 0.36, '#d02020', INK.white, 1) },
  storm: (c, r) => { sign(c, 'weather', 0, 0, r * 1.9); for (const [x, y] of [[-0.6, 0.55], [0.65, 0.6]]) { line(c, [[(x - 0.16) * r, y * r], [(x + 0.16) * r, y * r]], '#f0e13c', r * 0.1); line(c, [[x * r, (y - 0.16) * r], [x * r, (y + 0.16) * r]], '#f0e13c', r * 0.1) } },
  dish: (c, r) => { c.save(); c.rotate(-35 * D); c.beginPath(); c.ellipse(0, 0, r * 0.75, r * 0.35, 0, 0, Math.PI); c.fillStyle = '#cfd6dd'; c.fill(); c.restore(); line(c, [[0, 0], [r * 0.35, -r * 0.45]], '#cfd6dd', r * 0.1); line(c, [[-r * 0.1, r * 0.3], [-r * 0.3, r * 0.9], [r * 0.25, r * 0.9]], '#cfd6dd', r * 0.12); for (const q of [0.25, 0.45]) bow(c, r * 0.35, -r * 0.45, r * q, -1.4, 0.2, '#f0e13c', r * 0.09) },
  hold: (c, r) => loop(c, r, INK.magenta),
  parallel: (c, r) => { line(c, [[-r * 0.3, r * 0.85], [-r * 0.3, -r * 0.85]], INK.magenta, r * 0.16); c.setLineDash([r * 0.3, r * 0.2]); line(c, [[r * 0.4, r * 0.85], [r * 0.4, -r * 0.85]], INK.grey, r * 0.14); c.setLineDash([]) },
  tracks: (c, r, ink) => line(c, [[-r * 0.8, r * 0.8], [-r * 0.8, -r * 0.8], [-r * 0.27, -r * 0.8], [-r * 0.27, r * 0.8], [r * 0.27, r * 0.8], [r * 0.27, -r * 0.8], [r * 0.8, -r * 0.8], [r * 0.8, r * 0.8]], ink, r * 0.12),
  ladder: (c, r, ink) => line(c, [[-r * 0.8, r * 0.8], [r * 0.8, r * 0.8], [r * 0.8, r * 0.27], [-r * 0.8, r * 0.27], [-r * 0.8, -r * 0.27], [r * 0.8, -r * 0.27], [r * 0.8, -r * 0.8], [-r * 0.8, -r * 0.8]], ink, r * 0.12),
  square: (c, r, ink) => line(c, [[0, 0], [0, -r * 0.3], [r * 0.3, -r * 0.3], [r * 0.3, r * 0.3], [-r * 0.3, r * 0.3], [-r * 0.3, -r * 0.65], [r * 0.65, -r * 0.65], [r * 0.65, r * 0.7], [-r * 0.7, r * 0.7], [-r * 0.7, -r * 0.9]], ink, r * 0.12),
  sector: (c, r, ink) => { for (let k = 0; k < 3; k++) { const a = (k * 120 - 90) * D, b = a + 60 * D; line(c, [[0, 0], [r * 0.9 * Math.cos(a), r * 0.9 * Math.sin(a)], [r * 0.9 * Math.cos(b), r * 0.9 * Math.sin(b)], [0, 0]], ink, r * 0.1) } },
  orbit: (c, r, ink) => { bow(c, 0, 0, r * 0.75, -1.2, 4.7, ink, r * 0.13); disc(c, 0, 0, r * 0.12, ink); shape(c, [[r * 0.35, -r * 0.95], [r * 0.35, -r * 0.4], [-r * 0.1, -r * 0.72]], ink) },
  stop: (c, r) => { disc(c, 0, 0, r * 0.7, null, INK.magenta, r * 0.14); line(c, [[-r * 0.5, r * 0.5], [r * 0.5, -r * 0.5]], INK.magenta, r * 0.14) },
}
export const drawn = (): string[] => [...signs(), ...Object.keys(OWN)]
// picture draws a sign of either set.
export function picture(c: Context, name: string, x: number, y: number, size: number, ink: string = INK.white): void {
  const mine = OWN[name]
  if (!mine) return sign(c, name, x, y, size, ink)
  c.save()
  c.translate(x, y)
  if (ink === INK.dim) c.globalAlpha *= 0.4
  c.lineJoin = 'round'
  mine(c, size / 2, ink)
  c.restore()
}
// icon is a key with a sign of either set over its name.
export function icon(x: number, y: number, w: number, h: number, words: string, name: string, press: (() => void) | null, more: Partial<Widget> = {}): Widget {
  const size = more.size ?? 23, off = press === null
  return {
    kind: 'key', x, y, w, h, words, sign: name, size, press: press ?? undefined, off, ...more,
    paint: (c) => {
      if (!OWN[name]) return
      const foot = more.lamp === undefined ? 0 : 10, high = words ? Math.min((h - foot) * 0.52, w * 0.6) : Math.min(h, w) * 0.62
      const text = words ? fitted(c, words, w - 12, size, Math.max(1, Math.floor((h - foot - high) / (size * 1.05)))) : { lines: [], size }
      picture(c, name, w / 2, (h - foot - high - text.lines.length * text.size * 1.12) / 2 + high / 2, high * 0.92, off ? INK.dim : INK.white)
    },
  }
}
// mark is the small sign beside a waypoint's name that says what it is.
export function mark(c: Context, d: Desk, p: Spot, x: number, y: number, size: number, colour?: string): void {
  if (p.kind === 'user') {
    const field = d.u.own.find((o) => o.name === p.name)?.field
    if (!field) return box(c, x - size * 0.36, y - size * 0.36, size * 0.72, size * 0.72, 1, '#f08a1c', '#7a3f00', 1)
    disc(c, x, y, size * 0.48, '#f08a1c', INK.black, 1)
    return write(c, 'U', x, y, size * 0.7, INK.white, 'center', 700)
  }
  const look = style(d.s.profile.rotor, 12, size), kind = p.kind === 'airport' ? 'large' : p.kind === 'runway' ? 'small' : p.kind, ink = colour ?? look.marks[kind] ?? INK.white
  c.save()
  c.translate(x, y)
  c.strokeStyle = c.fillStyle = ink
  c.lineWidth = 1.5
  look.symbols[kind](c, size, { colour: ink, lit: false, pointed: false, beyond: null })
  c.restore()
}
// way is the arrow that points to a bearing, from the nose.
export function way(c: Context, x: number, y: number, size: number, angle: number, ink: string = INK.cyan): void {
  c.save()
  c.translate(x, y)
  c.rotate(angle)
  line(c, [[0, size * 0.5], [0, -size * 0.2]], ink, size * 0.12)
  shape(c, [[0, -size * 0.55], [size * 0.24, -size * 0.1], [-size * 0.24, -size * 0.1]], ink)
  c.restore()
}
export const glow = (c: Context, y: number, h: number, top: string, foot: string): CanvasGradient => fall(c, y, h, top, foot)
