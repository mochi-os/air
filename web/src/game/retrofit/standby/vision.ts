// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The synthetic view behind the GI 275's horizon (263 to 269): the ground ahead by the
// terrain data, the water, runways, obstacles, traffic and signs over the fields, and
// where the aircraft is going. It is drawn already leaning with the horizon.

import type { Airport } from '../../garmin/database'
import type { Place } from '../../earth'
import { bearing, box, clamp, type Context, D, FOOT, INK, KNOT, line, MILE, shape, width, write } from '../paint'
import { awareness } from '../suite'
import { LAND, style } from '../symbols'
import { TONE } from './glass'
import { type At, card, headed, located } from './state'

const EARTH = 6371008.8, WIDE = 34 // degrees either side of the nose
const COLUMNS = 26, ROWS = 26, LEAST = 90, MOST = 46000 // m
// ranges are how far off each row of the ground lies: close together near by.
const ranges = Array.from({ length: ROWS }, (_, k) => LEAST * (MOST / LEAST) ** (k / (ROWS - 1)))
// ready is whether there is all it needs: attitude, heading, a position and the ground (269).
export const ready = (x: At): boolean => headed(x.u) && located(x.u) && x.w.relief !== null && awareness(x.s, x.w) !== 'TER TEST' && x.w.relief.at(x.s.flight.place) !== null
const mixed = (colour: string, k: number): string => `rgb(${[1, 3, 5].map((i) => Math.round(clamp(parseInt(colour.slice(i, i + 2), 16) * k, 0, 255))).join(', ')})`

interface Seen { x: number; y: number; distance: number }
// vision draws it, and answers whether it could.
export function vision(c: Context, x: At, scale: number): boolean {
  if (!ready(x)) return false
  const { s, w, u } = x, f = s.flight, relief = w.relief!, own = f.place, round = Math.max(0.02, Math.cos(own.latitude)), high = Math.max(own.altitude, (relief.at(own)?.height ?? 0) + 2.5) // the eye, never under the ground
  const place = (angle: number, distance: number) => ({ latitude: own.latitude + (distance * Math.cos(angle)) / EARTH, longitude: own.longitude + (distance * Math.sin(angle)) / (EARTH * round) })
  const drop = (distance: number, height: number) => (f.pitch - Math.atan2(height - high - (distance * distance) / (2 * EARTH), distance)) * (scale / D)
  const seen = (p: Place): Seen => {
    const north = (p.latitude - own.latitude) * EARTH, east = Math.atan2(Math.sin(p.longitude - own.longitude), Math.cos(p.longitude - own.longitude)) * EARTH * round, distance = Math.max(1, Math.hypot(north, east)), off = Math.atan2(east, north) - f.heading
    return { x: (Math.atan2(Math.sin(off), Math.cos(off)) * scale) / D, y: drop(distance, p.altitude), distance }
  }
  const level = (f.pitch * scale) / D
  const sky = c.createLinearGradient(0, level - 260, 0, level)
  sky.addColorStop(0, TONE.sky)
  sky.addColorStop(1, '#7fb0f7')
  c.fillStyle = sky
  c.fillRect(-420, -460, 840, 920)
  // the ground from the furthest row to the nearest, each over the last
  const rows = ranges.map((distance) => Array.from({ length: COLUMNS + 1 }, (_, k) => {
    const angle = f.heading + ((k / COLUMNS) * 2 - 1) * WIDE * D, g = relief.at(place(angle, distance)), height = g ? (g.water ? Math.min(g.height, 0) : g.height) : 0
    return { height, water: !g || g.water, y: Math.min(900, drop(distance, height)) }
  }))
  const across = (k: number) => ((k / COLUMNS) * 2 - 1) * WIDE * scale
  const danger = (s.danger?.places ?? []).slice(0, 60).map(seen), hot = s.danger?.level === 'warning' ? '#e01010' : '#e8d800'
  for (let r = ROWS - 2; r >= 0; r--) {
    const far = rows[r + 1], near = rows[r], shade = 0.62 + (0.3 * r) / ROWS
    for (let k = 0; k < COLUMNS; k++) {
      const top = Math.min(far[k].y, far[k + 1].y), foot = Math.max(near[k].y, near[k + 1].y)
      if (foot < top && r) continue
      const height = (far[k].height + near[k + 1].height) / 2, water = far[k].water && near[k + 1].water, rise = (far[k].height - near[k].height) / (ranges[r + 1] - ranges[r]) + (far[k + 1].height - far[k].height) / Math.max(60, ranges[r] * 0.05)
      const struck = danger.some((d) => d.distance >= ranges[r] * 0.95 && d.distance < ranges[r + 1] * 1.05 && Math.abs(d.x - across(k + 0.5)) < Math.max(14, scale))
      const colour = struck ? hot : water ? '#123a86' : (LAND.find((b) => height >= b.above) ?? LAND[LAND.length - 1]).colour
      const ink = struck ? hot : mixed(colour, water ? shade + 0.2 : clamp(shade + clamp(rise * 0.7, -0.28, 0.3), 0.3, 1.15))
      const low = r ? foot : 900
      shape(c, [[across(k) - 0.5, far[k].y], [across(k + 1) + 0.5, far[k + 1].y], [across(k + 1) + 0.5, r ? near[k + 1].y : low], [across(k) - 0.5, r ? near[k].y : low]], ink)
    }
  }
  const fields = (w.database?.within(own, 15 * MILE, ['airport', 'heliport']) ?? []).map((n) => n.record as Airport)
  runways(c, fields, seen, f.heading, s.navigator.plan.approach?.runway ? `${s.navigator.plan.destination?.identifier} ${s.navigator.plan.approach.runway}` : '')
  // obstacles far below are left out, and each keeps its colour until it is warned of (267)
  const look = style(s.profile.rotor, 15, 15)
  for (const o of w.database?.obstacles(own, 6 * MILE) ?? []) {
    if (o.place.altitude < high - 1000 * FOOT || o.height < 200 * FOOT) continue
    const at = seen(o.place)
    if (Math.abs(at.x) > 420) continue
    const foot = seen({ ...o.place, altitude: o.place.altitude - o.height }), warned = s.danger?.places.some((p) => Math.hypot(p.latitude - o.place.latitude, p.longitude - o.place.longitude) < 3e-5)
    line(c, [[at.x, at.y], [at.x, foot.y]], warned ? hot : INK.white, clamp(6000 / at.distance, 1, 5))
    shape(c, [[at.x, at.y - 5], [at.x + 5, at.y + 3], [at.x - 5, at.y + 3]], warned ? hot : INK.white, INK.black, 0.8)
  }
  if (u.vision.signs) for (const a of fields) { // a post a field stands on, its name within eight miles (265)
    const at = seen(a.place)
    if (at.distance < 4.5 * MILE || Math.abs(at.x) > 420) continue
    const named = at.distance < 8 * MILE, wide = named ? width(c, a.identifier, 13) + 8 : 12, top = at.y - 22
    line(c, [[at.x, at.y], [at.x, top]], INK.white, 1.4)
    box(c, at.x - wide / 2, top - 13, wide, 15, 2, '#1f4fb0', INK.white, 1)
    if (named) write(c, a.identifier, at.x, top - 5, 13, INK.white, 'center')
  }
  if (s.receiving) for (const n of s.contacts) {
    if (n.height === null) continue
    const at = seen({ ...n.place, altitude: high + n.height }), size = clamp(60000 / Math.max(n.distance, 1), 8, 34)
    if (Math.abs(at.x) > 420) continue
    c.save()
    c.translate(at.x, at.y)
    look.symbols[n.level](c, size, { colour: n.level === 'advisory' ? INK.yellow : INK.white, lit: false, pointed: false, beyond: null })
    c.restore()
  }
  if (u.vision.headings) for (let n = 0; n < 36; n++) {
    const off = (((n * 10 - card(u, s, f.heading) / D + 540) % 360) + 360) % 360 - 180, at = off * scale
    if (Math.abs(at) > 260) continue
    line(c, [[at, level], [at, level - (n % 3 ? 5 : 8)]], INK.white, 1.4)
    if (n % 3 === 0) write(c, bearing(n * 10 * D), at, level - 17, 14, INK.white, 'center')
  }
  // where it is going, by the ground: broken when that is off the side (264)
  if (f.speed > 30 * KNOT) {
    const off = Math.atan2(Math.sin(f.track - f.heading), Math.cos(f.track - f.heading)), wide = (off * scale) / D, at = clamp(wide, -120, 120), y = clamp((f.pitch - Math.atan2(f.climb, f.speed)) * (scale / D), -130, 130)
    if (at !== wide) c.setLineDash([3, 3])
    c.beginPath()
    c.arc(at, y, 10, 0, 7)
    c.strokeStyle = '#0a2a0a'
    c.lineWidth = 4.4
    c.stroke()
    c.strokeStyle = TONE.green
    c.lineWidth = 2.6
    c.stroke()
    for (const [a, b] of [[-22, -10], [10, 22]]) line(c, [[at + a, y], [at + b, y]], TONE.green, 2.6)
    line(c, [[at, y - 20], [at, y - 10]], TONE.green, 2.6)
    c.setLineDash([])
  }
  return true
}
// runways lie at their ends' heights: white near the nose's way, grey across it, and the one approached edged (266).
function runways(c: Context, fields: readonly Airport[], seen: (p: Place) => Seen, heading: number, approached: string): void {
  for (const a of fields) for (const r of a.runways) {
    const [one, two] = r.ends, from = seen(one.place), to = seen(two.place)
    if (Math.min(from.distance, to.distance) > 9 * MILE || Math.max(Math.abs(from.x), Math.abs(to.x)) > 420) continue
    const half = (at: Seen) => clamp(((r.width / 2 / at.distance) * 11.7) / D, 0.6, 90), along = Math.abs(Math.cos(one.bearing - heading)) > Math.cos(45 * D), chosen = r.ends.some((e) => `${a.identifier} ${e.name}` === approached)
    shape(c, [[from.x - half(from), from.y], [from.x + half(from), from.y], [to.x + half(to), to.y], [to.x - half(to), to.y]], along || chosen ? '#d9dcdf' : '#7c8186', chosen ? INK.white : null, 2.4)
    const near = from.distance < to.distance ? { at: from, end: one } : { at: to, end: two }
    if (near.at.distance < 1.5 * MILE && half(near.at) > 8) write(c, near.end.name, near.at.x, near.at.y - 4, 12, INK.black, 'center', 700)
  }
}
