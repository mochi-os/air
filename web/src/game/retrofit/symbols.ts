// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// How these units draw a map: its symbols, its lines and the colours of its ground, by
// the tables of the GTN Xi's guide (190-02327-03 Rev H, 3-22 to 3-26 and 5-110 to 5-112), which
// the G500H TXi and the GI 275 share.

import { box, craft, D, FONT, FOOT, INK, line, shape, write } from './paint'
import type { Context, Style, Symbols } from '../garmin/map'
import type { Band } from '../garmin/terrain'

const BLUE = '#2f9bff', PINK = '#e04fe0', RING = '#7fd4ff'
const disc = (c: Context, r: number, fill: string | null, edge: string | null = null, thick = 1.4): void => {
  c.beginPath()
  c.arc(0, 0, r, 0, 7)
  if (fill) { c.fillStyle = fill; c.fill() }
  if (edge) { c.strokeStyle = edge; c.lineWidth = thick; c.stroke() }
}
// a field: a disc with its longest runway across it, and the four ticks of one with services
const field = (ticks: boolean) => (c: Context, s: number, how: { colour: string }) => {
  const r = s * 0.42
  if (ticks) for (let k = 0; k < 4; k++) line(c, [[r * 0.7 * Math.cos(k * 90 * D), r * 0.7 * Math.sin(k * 90 * D)], [r * 1.42 * Math.cos(k * 90 * D), r * 1.42 * Math.sin(k * 90 * D)]], how.colour, r * 0.55)
  disc(c, r, how.colour)
  line(c, [[-r * 0.5, r * 0.5], [r * 0.5, -r * 0.5]], INK.white, r * 0.34)
}
const mast = (tall: boolean) => (c: Context, s: number, how: { colour: string; lit: boolean }) => {
  const h = tall ? s * 1.15 : s * 0.72, w = s * (tall ? 0.2 : 0.34)
  line(c, [[-w, 0], [0, -h], [w, 0]], how.colour, 1.7)
  disc(c, 1.6, how.colour)
  if (how.lit) for (const a of [-70, -35, 0, 35, 70]) line(c, [[s * 0.2 * Math.sin(a * D), -h - s * 0.2 * Math.cos(a * D)], [s * 0.42 * Math.sin(a * D), -h - s * 0.42 * Math.cos(a * D)]], how.colour, 1.2)
}
// traffic: an arrowhead where its track is known, else a diamond
const other = (fill: boolean) => (c: Context, s: number, how: { colour: string; pointed: boolean }) => {
  const r = s * 0.55
  shape(c, how.pointed ? [[0, -r * 1.15], [r * 0.85, r], [0, r * 0.5], [-r * 0.85, r]] : [[0, -r], [r, 0], [0, r], [-r, 0]], fill ? how.colour : INK.black, how.colour, 1.6)
}
export const symbols = (rotor: boolean): Symbols => ({
  large: field(true), medium: field(true), small: field(false),
  heliport: (c, s, how) => { disc(c, s * 0.46, how.colour, INK.white, 1); write(c, 'H', 0, 0, s * 0.66, INK.white, 'center', 700) },
  vor: (c, s, how) => { const r = s * 0.5; shape(c, [0, 1, 2, 3, 4, 5].map((k) => [r * Math.cos(k * 60 * D), r * Math.sin(k * 60 * D)] as const), null, how.colour, 1.8); disc(c, 1.7, how.colour) },
  dme: (c, s, how) => { c.strokeRect(-s * 0.42, -s * 0.42, s * 0.84, s * 0.84); disc(c, 1.7, how.colour) },
  ndb: (c, s, how) => { for (const [r, n] of [[0.2, 6], [0.38, 11], [0.56, 16]]) for (let k = 0; k < n; k++) { c.beginPath(); c.arc(s * r * Math.cos((k * 2 * Math.PI) / n), s * r * Math.sin((k * 2 * Math.PI) / n), 0.9, 0, 7); c.fillStyle = how.colour; c.fill() } },
  fix: (c, s, how) => shape(c, [[0, -s * 0.4], [s * 0.38, s * 0.28], [-s * 0.38, s * 0.28]], how.colour),
  point: (c, s, how) => { box(c, -s * 0.32, -s * 0.32, s * 0.64, s * 0.64, 1, how.colour, INK.black, 1) },
  obstacle: mast(false), mast: mast(true),
  aircraft: (c, s) => craft(c, s * 2.3, rotor),
  advisory: (c, s, how) => {
    // off the scale only the half on the near side is drawn
    if (how.beyond !== null) { const at = how.beyond + Math.PI / 2; c.beginPath(); c.arc(0, 0, s * 0.8, at, at + Math.PI); c.closePath(); c.clip() }
    disc(c, s * 0.7, how.colour)
    if (how.pointed) shape(c, [[0, -s * 0.46], [s * 0.34, s * 0.36], [0, s * 0.16], [-s * 0.34, s * 0.36]], INK.black)
  },
  near: other(true), other: other(false),
})
export const style = (rotor: boolean, size = 15, mark = 17): Style => ({
  font: FONT, size, mark, background: INK.black, outline: INK.black, label: INK.white,
  marks: { large: BLUE, medium: BLUE, small: PINK, heliport: '#3f7fd0', vor: '#35c0d8', dme: '#35c0d8', ndb: PINK, fix: INK.cyan, point: '#e8862f', aircraft: INK.white, advisory: INK.yellow, near: INK.white, other: INK.white },
  symbols: symbols(rotor),
  legs: { active: { colour: INK.magenta, width: 5, edge: INK.black }, other: { colour: INK.white, width: 3, edge: INK.black }, heading: [10, 7] },
  airspaces: {
    B: { colour: '#3d74e0', width: 2.4 }, C: { colour: '#b04fc0', width: 2.4 }, D: { colour: '#3d74e0', width: 2.2, dash: [6, 5] }, restricted: { colour: '#5f8fe8', width: 3, dash: [2, 3] },
    prohibited: { colour: '#5f8fe8', width: 3, dash: [2, 3] }, military: { colour: '#b0662f', width: 3, dash: [2, 3] }, '': { colour: RING, width: 1.6 },
  },
  airway: { colour: '#8d959c', width: 1.4 }, runway: '#e6e9ec', water: '#0a1aa8', unknown: null,
  danger: { warning: 'rgba(255,26,26,0.9)', caution: 'rgba(255,255,0,0.9)' },
  motion: null, grid: { colour: '#4f7fc0', width: 1, dash: [2, 4] }, sight: { colour: '#e6c9dd', width: 1.4, dash: [4, 3] },
  vector: { colour: INK.cyan, width: 3, dash: [9, 4] }, intercept: { colour: INK.cyan, width: 3 },
  fuel: { reserve: { colour: INK.green, width: 2, dash: [6, 5] }, total: { colour: INK.yellow, width: 2 }, low: { colour: INK.amber, width: 2 } },
  glide: { colour: INK.cyan, width: 2.4, dash: [7, 5] }, ring: { colour: INK.white, width: 2 }, wind: { colour: INK.white, width: 2 },
  grades: { large: 8100 * FOOT, medium: 5000 * FOOT }, tall: 1000 * FOOT,
})
const feet = (rows: readonly (readonly [number, string])[]): readonly Band[] => rows.map(([above, colour]) => ({ above: above * FOOT, colour }))
// The ground by its height above the sea, as the topographic scale runs.
export const LAND = feet([[12000, '#e8e4e0'], [9000, '#b9a08c'], [7000, '#a8663c'], [5000, '#b98540'], [3000, '#c2a04a'], [2000, '#a89c48'], [1000, '#8a9440'], [500, '#73862d'], [-1500, '#5a7430']])
export interface Bands { ground: readonly Band[]; obstacles: readonly Band[]; lines: readonly Band[] }
// near is the ground and the obstacles against the aircraft: a helicopter's bands are closer than an aeroplane's.
export const near = (rotor: boolean): Bands => rotor
  ? { ground: feet([[250, '#e00000'], [0, '#ff8c00'], [-250, '#f2e600'], [-500, '#1d9b1d']]), obstacles: feet([[0, INK.red], [-250, INK.yellow], [-500, INK.white]]), lines: feet([[0, INK.red], [-250, INK.yellow], [-500, INK.white]]) }
  : { ground: feet([[-100, '#e00000'], [-1000, '#f2e600'], [-2000, '#1d9b1d']]), obstacles: feet([[-100, INK.red], [-1000, INK.yellow], [-2000, INK.white]]), lines: feet([[-100, INK.red], [-1000, INK.yellow], [-2000, INK.white]]) }
