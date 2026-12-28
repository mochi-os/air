// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The flight plan changed by hand on the map (3-32 to 3-36): waypoints are touched to
// add them, a leg is dragged to a new one, and a waypoint dragged off is left out.
// Nothing of it is flown until Done.

import { geodesic, type Place } from '../../earth'
import type { Way } from '../../garmin/database'
import { type Item, pick, project, under, type View } from '../../garmin/map'
import { DESTINATION, type Leg, ORIGIN, type Plan, remove, route } from '../../garmin/plan'
import { scale as zoom } from '../chart'
import { box, type Context, INK, line, width, write } from '../paint'
import { key, type Layout, type Widget, zone } from '../touch'
import { parallel, planned, put, revise } from './editing'
import type { Sheet } from './frame'
import { mark, picture } from './icons'
import { type Area, chart } from './mapping'
import { type Desk, owned, type Spot, spot } from './state'

const KEPT = 9 // changes that may be undone
const NEAR = 24 // dots
export const sketched = (d: Desk): void => { d.u.chart.pointer = null; d.u.sketch = { plan: planned(d), past: [], dragged: null, near: [], before: null, over: null } }
// flown is the leg being flown, by its ends: a parallel track is given up when it is itself moved (3-104).
const flown = (d: Desk, plan: Plan): string => { const legs = route(plan), i = legs.findIndex((l) => l.key === d.s.navigator.active); return `${legs[i - 1]?.name} ${legs[i]?.name}` }
const view = (d: Desk): View | undefined => d.k?.sights.map?.view
function become(d: Desk, plan: Plan): void {
  const k = d.u.sketch
  if (!k) return
  d.u.sketch = { ...k, past: [...k.past, k.plan].slice(-KEPT), plan, near: [], before: null, over: null, dragged: null }
}
// meant is the waypoints about a touch, the closest first, each once.
function meant(d: Desk, x: number, y: number): Spot[] {
  const out: Spot[] = [], all: Item[] = d.k?.sights.map?.items ?? []
  for (const i of pick(all.filter((o) => o.points.length === 1), x, y, NEAR)) {
    const r = i.record as { own?: string; kind?: string; segment?: string }, own = r.own === undefined ? undefined : d.u.own.find((o) => o.name === r.own)
    const p = own ? owned(own) : ['airport', 'heliport', 'vor', 'dme', 'ndb', 'fix'].includes(i.kind) && r.segment === undefined ? spot(i.record as Parameters<typeof spot>[0]) : null
    if (p && !out.some((o) => o.name === p.name && o.kind === p.kind)) out.push(p)
  }
  return out.slice(0, 4)
}
const settle = (d: Desk, spots: Spot[], before: number | null, over: number | null): void => {
  const k = d.u.sketch!
  if (spots.length > 1) { k.near = spots; k.before = before; k.over = over; return }
  if (spots.length) place(d, spots[0], before, over)
}
function place(d: Desk, p: Spot, before: number | null, over: number | null): void {
  const k = d.u.sketch!, legs = route(k.plan), last = legs[legs.length - 1]
  if (over === null) { if (last?.name === p.name && before === null) return; become(d, put(d, k.plan, p, before)); return }
  const next = legs[legs.findIndex((l) => l.key === over) + 1]?.key ?? null
  become(d, put(d, remove(k.plan, over), p, next))
}
const movable = (l: Leg | undefined): boolean => !!l && (l.key === ORIGIN || l.key === DESTINATION || l.segment === 'enroute')
// dragging begins with what lies under the finger - a waypoint of the plan, or a leg - and then follows it.
function dragging(d: Desk, dx: number, dy: number): void {
  const k = d.u.sketch!, v = view(d), f = d.u.touching.finger
  if (!v || !f) return
  if (!k.dragged) {
    const x = f.from.x - 132, y = f.from.y, legs = route(k.plan).filter((l) => l.place), at = legs.map((l) => project(v, l.place!))
    const on = legs.findIndex((l, i) => movable(l) && Math.hypot(at[i].x - x, at[i].y - y) < NEAR)
    if (on >= 0) k.dragged = { key: legs[on].key, whole: true, x, y }
    else for (let i = 1; i < legs.length; i++) {
      const a = at[i - 1], b = at[i], ex = b.x - a.x, ey = b.y - a.y, t = Math.max(0, Math.min(1, ((x - a.x) * ex + (y - a.y) * ey) / (ex * ex + ey * ey || 1)))
      if (movable(legs[i]) && Math.hypot(a.x + ex * t - x, a.y + ey * t - y) < NEAR) { k.dragged = { key: legs[i].key, whole: false, x, y }; break }
    }
    if (!k.dragged) { d.u.chart.middle = under(v, v.x - dx, v.y - dy); return }
  }
  k.dragged.x += dx
  k.dragged.y += dy
}
// released is the finger lifted from what it dragged: on a waypoint, on an airway, or on nothing.
export function released(d: Desk): void {
  const k = d.u.sketch, drag = k?.dragged
  if (!k || !drag || d.u.touching.finger) return
  k.dragged = null
  let to = meant(d, drag.x, drag.y).filter((p) => !drag.whole || p.name !== route(k.plan).find((l) => l.key === drag.key)?.name)
  if (!to.length) {
    const way = pick((d.k?.sights.map?.items ?? []).filter((i) => i.kind === 'airway'), drag.x, drag.y, NEAR)[0]?.record as Way | undefined, v = view(d)
    if (way && v) { const at = under(v, drag.x, drag.y), end: Place = geodesic(at, way.from).distance < geodesic(at, way.to).distance ? way.from : way.to; to = (d.w.database?.within(end, 1000) ?? []).slice(0, 1).map((o) => spot(o.record)) }
  }
  if (to.length) settle(d, to, drag.whole ? null : drag.key, drag.whole ? drag.key : null)
  else if (drag.whole) become(d, remove(k.plan, drag.key))
}
export function sketching(d: Desk, a: Area): Sheet {
  const { u } = d, k = u.sketch!, legs = route(k.plan).filter((l) => l.place), names = legs.map((l) => l.name), shown = names.length > 5 ? [names[0], '…', ...names.slice(-4)] : names
  const close = (): void => { u.sketch = null; u.chart.middle = null }
  const v = view(d), at = k.near.map((p) => (v ? project(v, p.place) : { x: 0, y: 0 }))
  const over: Layout | null = k.near.length ? {
    clear: true, shut: () => { k.near = [] },
    widgets: k.near.map((p, i): Widget => key(Math.max(a.x + 6, Math.min(a.x + a.w - 6 - k.near.length * 150, a.x + at[0].x - k.near.length * 75)) + i * 150, Math.max(90, Math.min(330, at[0].y - 34)), 144, 68, '', () => place(d, p, k.before, k.over), { name: `mean ${p.name}`, paint: (c) => { write(c, p.name, 12, 34, 26, INK.white); mark(c, d, p, 122, 34, 24) } })),
  } : null
  return {
    ground: 'black', over, zoom: (way) => zoom(u.chart, d.s, way), first: { words: 'Cancel', sign: 'cancel', press: close }, back: close,
    widgets: [
      zone(a.x, a.y, a.w, a.h, { name: 'sketch', move: (dx, dy) => dragging(d, dx, dy), tap: (x, y) => settle(d, meant(d, x, y), null, null) }),
      zone(a.x + 4, 4, a.w - 8, 66, { name: 'banner', paint: (c) => { box(c, 0, 0, a.w - 8, 66, 5, 'rgba(0,0,0,0.9)', INK.cyan, 2); picture(c, 'plan', 34, 33, 46); write(c, 'Graphical Flight Plan Mode', 70, 20, 22, INK.white); write(c, shown.join(' → '), 70, 47, 24, INK.white) } }),
      key(a.x + 6, a.h - 92, 120, 86, 'Undo', k.past.length ? () => { u.sketch = { ...k, plan: k.past[k.past.length - 1], past: k.past.slice(0, -1), near: [] } } : null, { size: 22 }),
      key(a.x + a.w - 126, a.h - 92, 120, 86, 'Done', () => { if (d.u.track && flown(d, planned(d)) !== flown(d, k.plan)) parallel(d, null); revise(d, k.plan); close() }, { size: 25 }),
    ],
    picture: (c) => {
      const sight = chart(c, d, { ...u.chart, shown: { ...u.chart.shown, plan: false, missed: false } }, { ...a, key: 'map', ring: 186, middle: { x: a.w / 2, y: 236 }, compass: 'off', north: { x: 40, y: 116 }, range: false })
      if (!sight) return
      c.save(); c.translate(a.x, a.y)
      traced(c, d, sight.view, legs)
      c.restore()
    },
  }
}
function traced(c: Context, d: Desk, v: View, legs: readonly Leg[]): void {
  const k = d.u.sketch!, drag = k.dragged, at = legs.map((l) => project(v, l.place!)), moved = legs.map((l, i) => (drag?.whole && drag.key === l.key ? { x: drag.x, y: drag.y } : at[i]))
  for (let i = 1; i < moved.length; i++) {
    const a = moved[i - 1], b = moved[i], bent = drag && !drag.whole && drag.key === legs[i].key, live = bent || (drag?.whole && (drag.key === legs[i].key || drag.key === legs[i - 1].key)), points = bent ? [a, { x: drag.x, y: drag.y }, b] : [a, b]
    line(c, points.map((p) => [p.x, p.y] as const), INK.black, 6)
    line(c, points.map((p) => [p.x, p.y] as const), live ? INK.cyan : INK.white, 3.4)
  }
  legs.forEach((l, i) => {
    const wide = Math.max(width(c, l.name, 17) + 12, l.name.length * 11), { x, y } = moved[i] // over the map's own name for it
    box(c, x + 6, y - 26, wide, 24, 2, 'rgba(0,0,0,0.95)', INK.white, 1)
    write(c, l.name, x + 6 + wide / 2, y - 13.5, 17, INK.white, 'center')
  })
}
