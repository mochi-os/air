// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Direct To (3-130 to 3-138): the window behind the bezel's key, with a waypoint entered,
// taken from the plan or from the nearest airports, and a course, a hold or a search to
// go with it.

import { geodesic } from '../../earth'
import { route } from '../../garmin/plan'
import { found } from '../chart'
import { box, fall, INK, write } from '../paint'
import { key, type Widget, words, zone } from '../touch'
import * as units from '../units'
import { headed, planned, undirect } from './editing'
import { pick, rows } from './finder'
import { confirm, identity, list, off, PAGE, quit, setting, type Sheet, tabs, trimmed } from './frame'
import { position } from './grid'
import { picture, way } from './icons'
import { spotted as mapped } from './map'
import { DIRECT } from './mapping'
import { airfields } from './near'
import { bearing, degrees } from './patterns'
import { board, spotted } from './plans'
import { airport, ask, type Desk, go, leave, open, type Page, type Spot, top } from './state'

// straight opens it on what the page beneath is about: a leg touched, a place put on the map, or the waypoint looked at.
export function straight(d: Desk): void {
  const { u, s } = d, p = top(u), m = u.chart
  let spot: Spot | null = null, leg: number | null = null
  if (p.name === 'plan' && p.about.key != null && ['leg', 'activate'].includes(p.ask)) { const l = route(board(d, p).plan).find((o) => o.key === p.about.key); if (l && l.path[0] !== 'H') { spot = spotted(d, l); leg = spot && l.key } }
  else if (p.name === 'map' && m.pointer) spot = mapped(d, found(m, d.k?.sights.map)[0]) ?? { kind: 'point', name: 'MAPWPT', title: '', region: '', place: { ...m.pointer, altitude: 0 } }
  else if (p.about.spot && ['waypoint', 'near'].includes(p.name)) spot = p.about.spot
  if (!spot && u.direct) { const l = s.navigator.legs.find((o) => o.key === u.direct!.key); if (l) { spot = spotted(d, l); leg = l.key } }
  p.ask = ''
  open(d, 'direct', { spot, key: leg, course: null, hold: null, search: null }, 'Waypoint')
}
export function direct(d: Desk, p: Page): Sheet {
  const { u, s } = d, a = p.about, spot = a.spot ?? null, set = u.settings, take = (o: Spot, leg: number | null = null): void => { p.about = { spot: o, key: leg, course: null, hold: null, search: null }; p.tab = 'Waypoint'; p.ask = '' }
  if (p.ask === 'spot') return pick(d, { done: (o) => take(o), leave: quit(d) })
  if (p.ask === 'course') return bearing(d, 'Course To', (v) => { a.course = v }, quit(d), [{ words: 'Direct Course', press: () => { a.course = null; quit(d)() } }])
  const tab = p.tab || 'Waypoint', x = PAGE.x + 6, y = 6, w = PAGE.w - 12, h = PAGE.h - 12, head = 44, side = 128, inner = { x: x + side + 12, y: y + head + 10, w: w - side - 24, h: h - head - 20 }
  const activate = spot ? (): void => { headed(d, spot, { key: a.key, course: a.course, hold: a.hold, search: a.search }); leave(d); go(d, 'map') } : null
  const out: Widget[] = [
    { kind: 'panel', x, y, w, h, tint: '#05070a', name: 'window', paint: (c) => { box(c, 2, 2, w - 4, head - 4, 6, fall(c, 0, head, '#39424e', '#0b0e13')); DIRECT(c, w / 2 - 78, 22, INK.white, 20); write(c, 'Direct To', w / 2 - 36, 22, 26, INK.white) } },
    zone(x + side, y + head, w - side - 4, h - head - 4, { paint: (c) => box(c, 0, 0, w - side - 4, h - head - 4, 8, INK.black, '#b9d3ee', 5) }), ...tabs([{ name: 'Waypoint', sign: 'waypoint' }, { name: 'FPL', sign: 'plan' }, { name: 'NRST APT', sign: 'nearest' }], tab, (name) => { p.tab = name }, x + 2, y + head + 2, side, h - head - 8),
  ]
  const sheet: Sheet = { widgets: out, back: () => leave(d), push: activate ?? undefined, hint: tab === 'Waypoint' && spot ? 'Edit Wpt / Psh Activate' : undefined, turn: () => ask(d, 'spot') }
  if (tab !== 'Waypoint') {
    const legs = route(planned(d)).filter((l) => l.place && l.path[0] !== 'H' && l.path !== 'PI')
    const body = tab === 'FPL' ? legs.flatMap((l, i): Widget[] => { const o = spotted(d, l)!, g = geodesic(s.flight.place, o.place); return [identity(d, 2, i * 80 + 2, inner.w - 260, 74, o, () => take(o, l.key)), ...off(d, inner.w - 248, i * 80 + 39, g.distance, g.bearing, 23, 100)] }) : rows(d, airfields(d), inner.w - 12, (o) => take(o))
    if (!body.length) out.push(words(inner.x + inner.w / 2, 230, tab === 'FPL' ? 'No Flight Plan' : 'None within 200 NM', 25, { align: 'center', ink: INK.grey }))
    return { ...sheet, lists: [list(d, `direct ${tab}`, inner.x, inner.y, inner.w, inner.h, body)] }
  }
  const g = spot ? geodesic(s.flight.place, spot.place) : null, field = airport(d, spot), half = inner.w * 0.54, right = inner.x + half + 18, at = spot ? position(spot.place, set.form) : ['_ __°__.__\'', '____°__.__\''], third = (inner.w - 16) / 3, foot = inner.y + inner.h
  const hold = spot && a.hold ? units.joined(units.angle(a.hold.course, s.variation, set.units)) : '___°'
  out.push(
    identity(d, inner.x, inner.y, half, 92, spot, () => ask(d, 'spot'), { none: 'Select Waypoint' }),
    words(inner.x + 8, inner.y + 116, field ? trimmed(field.city, 30) : '', 22), words(inner.x + 8, inner.y + 146, spot?.region ?? '', 22),
    words(right, inner.y + 20, 'Bearing:', 19, { ink: INK.label }), { ...words(right + 210, inner.y + 20, '', 25, { align: 'right' }), value: units.angle(g?.bearing ?? null, s.variation, set.units) }, zone(right + 96, inner.y + 6, 28, 28, { paint: (c) => { if (g) way(c, 14, 14, 26, g.bearing - s.flight.track) } }),
    words(right, inner.y + 60, 'Distance:', 19, { ink: INK.label }), { ...words(right + 210, inner.y + 60, '', 25, { align: 'right' }), value: units.distance(g?.distance ?? null, set.units) },
    words(right, inner.y + 100, 'Position:', 19, { ink: INK.label }), ...at.map((r, i) => words(right + 262, inner.y + 126 + i * 30, r, 23, { align: 'right' })),
    setting(inner.x, foot - 214, third, 92, 'Course To', units.angle(a.course ?? g?.bearing ?? null, s.variation, set.units), spot ? () => ask(d, 'course', a.course != null ? degrees(d, a.course) : '') : null, { chosen: a.course != null }), setting(inner.x + third + 8, foot - 214, third, 92, 'Hold', hold, spot ? () => open(d, 'hold', { spot, name: 'direct', key: a.key, hold: a.hold ?? undefined }) : null),
    key(inner.x + 2 * (third + 8), foot - 214, third, 92, 'SAR', spot ? () => open(d, 'pattern', { spot, name: 'direct', key: a.key, search: a.search ?? undefined }) : null, { value: a.search ? ' ' : '___', size: 20, large: 26, name: 'SAR', paint: a.search ? (c) => picture(c, a.search!.kind, third / 2, 56, 44) : undefined }),
    key(inner.x, foot - 112, third, 110, 'Remove', u.direct ? () => ask(d, 'remove') : null, { size: 25 }), key(inner.x + third + 8, foot - 112, third * 2 + 8, 110, a.search ? 'SAR Activate' : a.hold ? 'Hold Activate' : 'Activate', activate, { size: 29, name: 'Activate', align: 'center', paint: (c) => DIRECT(c, 60, 55, activate ? INK.cyan : INK.dim, 30) }),
  )
  return { ...sheet, over: p.ask === 'remove' ? confirm(d, 'Remove Direct To?', () => { undirect(d); leave(d) }) : null }
}
