// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Terrain page: the ground, masts and wires against the aircraft's own height, and
// what the helicopter's terrain system is set to (5-107 to 5-152).

import { geodesic } from '../../earth'
import { CALLS, TEST } from '../suite'
import { box, type Context, D, FOOT, INK, KNOT, MILE, put, write } from '../paint'
import { RANGES, scale, tag } from '../chart'
import { near } from '../symbols'
import { zone } from '../touch'
import * as units from '../units'
import { disc, picture } from './icons'
import { item, PAGE, type Sheet, slide } from './frame'
import { type Area, type Badge, badges, chart, hand } from './mapping'
import { ask, type Desk, type Page } from './state'

export interface Ground extends Area { key: string; ring: number; middle: { x: number; y: number }; size: number }
// land draws it, on the page or in the window an alert brings up.
export function land(c: Context, d: Desk, a: Ground, arc = false): void {
  const { u, s } = d, m = u.charts.terrain, sight = chart(c, d, { ...m, up: 'heading', terrain: true, topography: false, extended: false, motion: 'none', detail: 0, vector: 0, shown: { terrain: true, obstacles: true, lines: true, runways: true, plan: m.shown.plan !== false, missed: false } }, { ...a, compass: 'off', range: false, north: { x: 34, y: a.size * 3.4, bare: a.key === 'terrain' }, arc })
  if (!sight) return
  const v = sight.view, panned = m.middle !== null
  c.save()
  c.translate(a.x, a.y)
  if (!panned) for (const share of [1, 0.5]) {
    c.beginPath(); c.arc(v.x, v.y, v.ring * share, arc ? -150 * D : 0, arc ? -30 * D : 2 * Math.PI); c.strokeStyle = INK.white; c.lineWidth = 2; c.stroke()
    const angle = arc ? -52 * D : -45 * D
    tag(c, v.range * share, v.x + v.ring * share * Math.sin(angle), v.y - v.ring * share * Math.cos(angle), a.size * 0.95, u.settings.units)
  }
  if (!d.w.relief) write(c, 'Terrain data not available', a.w / 2, a.h * 0.3, a.size * 1.3, INK.white, 'center')
  if (s.time - s.terrain.tested < TEST) write(c, 'TERRAIN TEST', a.w / 2, a.h * 0.16, a.size * 1.4, INK.white, 'center')
  c.restore()
}
// legend says what the colours of the ground and of what stands on it mean (5-110).
function legend(c: Context, d: Desk): void {
  const bands = near(d.s.profile.rotor), rows = bands.ground.map((b) => [b.colour, `${b.above < 0 ? '-' : '+'}${Math.abs(Math.round(b.above / FOOT))}`] as const)
  box(c, 0, 0, 176, 214, 6, 'rgba(6,8,12,0.92)', INK.edge, 1)
  write(c, 'Terrain  FT', 88, 18, 18, INK.label, 'center')
  rows.forEach(([ink, words], i) => { c.fillStyle = ink; c.fillRect(12, 34 + i * 24, 36, 22); write(c, words, 164, 45 + i * 24, 19, INK.white, 'right') })
  write(c, 'OBST / Wires  FT', 88, 144, 18, INK.label, 'center')
  bands.obstacles.forEach((b, i) => { disc(c, 28, 164 + i * 19, 7, b.colour); write(c, `${b.above < 0 ? '-' : '+'}${Math.abs(Math.round(b.above / FOOT))}`, 164, 164 + i * 19, 18, INK.white, 'right') })
}
// drawn draws in on an alert, once for each (5-108).
export function drawn(d: Desk): void {
  const { u, s } = d, worst = s.alerts[0], name = worst ? `${worst.threat} ${worst.level}` : ''
  if (name === u.watched.zoomed) return
  u.watched.zoomed = name
  const far = worst && s.danger ? Math.min(...s.danger.places.map((p) => geodesic(s.flight.place, p).distance)) : null
  if (far !== null && Number.isFinite(far)) { u.charts.terrain.range = RANGES.find((r) => r >= far * 1.15 && r >= 0.5 * MILE) ?? u.charts.terrain.range; u.charts.terrain.middle = null }
}
export function terrain(d: Desk, p: Page): Sheet {
  const { u, s } = d, m = u.charts.terrain, arc = !!u.arcs.terrain, o = s.terrain, slow = !s.flight.grounded && s.flight.speed < 30 * KNOT, shown = m.shown.plan !== false, panned = m.middle !== null
  const heights = (list: readonly number[]) => list.map((h) => item(`${h} ft`, h >= 100 || s.flight.height !== null ? () => { o.calls = o.calls.includes(h) ? o.calls.filter((n) => n !== h) : [...o.calls, h] } : null, { lamp: o.calls.includes(h) }))
  const marks: Badge[] = m.range <= 10 * MILE ? [{ sign: 'mast', out: !d.w.database }, { sign: 'wire', out: !d.w.database }] : [], plate: Ground = { x: PAGE.x, y: 0, w: PAGE.w, h: PAGE.h, key: 'terrain', size: 20, ...(arc ? { ring: 400, middle: { x: PAGE.w / 2, y: 442 } } : { ring: 206, middle: { x: PAGE.w / 2, y: 250 } }) }
  return {
    ground: 'black', picture: (c) => land(c, d, plate, arc), zoom: (way) => scale(m, s, way), back: panned ? () => { m.middle = null } : undefined, menu: () => ask(d, 'menu'),
    over: p.ask === 'menu' ? slide(d, 'Terrain Menu', [
      { name: 'View', columns: 2, high: 58, items: [item('360°', () => { u.arcs.terrain = false }, { chosen: !arc }), item('Arc', () => { u.arcs.terrain = true }, { chosen: arc })] },
      { name: 'Layers', columns: 2, high: 58, items: [item('Flight Plan', () => { m.shown.plan = !shown }, { lamp: shown }), item('Legend', () => { u.legend.terrain = !u.legend.terrain }, { lamp: !!u.legend.terrain })] },
      { name: 'HTerrain Alerting', columns: 4, high: 74, items: [item('Test HTerrain', s.flight.grounded && d.w.relief ? () => { o.tested = s.time; p.ask = '' } : null), item('HTerrain Inhibit', slow ? null : () => { o.inhibited = !o.inhibited }, { lamp: o.inhibited || slow }), item('RP Mode', () => { o.reduced = !o.reduced }, { lamp: o.reduced }), item('ALT Callouts', () => ask(d, 'calls'))] },
    ]) : p.ask === 'calls' ? slide(d, 'ALT Callouts', [{ columns: 5, high: 90, items: heights(CALLS) }]) : null,
    widgets: [
      hand(d, m, 'terrain', { x: PAGE.x, y: 0, w: PAGE.w, h: PAGE.h }),
      zone(PAGE.x + 4, 4, 128, 34, { name: 'title', paint: (c) => { box(c, 0, 0, 128, 34, 5, 'rgba(6,8,12,0.9)', INK.edge, 1); picture(c, 'terrain', 20, 17, 25); write(c, 'Terrain', 42, 17, 22, INK.white) } }),
      zone(PAGE.x + PAGE.w - 138, 4, 134, 98, { name: 'height', paint: (c) => { box(c, 26, 0, 108, 30, 5, 'rgba(6,8,12,0.9)', INK.edge, 1); write(c, 'HDG UP', 80, 15, 19, INK.white, 'center'); box(c, 0, 34, 134, 62, 5, 'rgba(6,8,12,0.9)', INK.edge, 1); write(c, 'GSL', 124, 49, 18, INK.label, 'right'); put(c, units.altitude(s.flight.place.altitude, u.settings.units), 126, 76, 28, INK.white, 'right') } }),
      zone(PAGE.x + 200, PAGE.h - 36, 80, 30, { name: 'overlays', paint: (c) => badges(c, marks, 0, 0) }), zone(PAGE.x + PAGE.w - 128, PAGE.h - 34, 124, 30, { name: 'system', paint: (c) => { box(c, 0, 0, 124, 30, 5, 'rgba(6,8,12,0.9)', INK.edge, 1); write(c, 'HTerrain', 62, 15, 20, INK.white, 'center') } }),
      ...(u.legend.terrain ? [zone(PAGE.x + 6, 232, 176, 214, { name: 'legend', paint: (c) => legend(c, d) })] : []),
    ],
  }
}
