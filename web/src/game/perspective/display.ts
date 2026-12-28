// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The two displays as whole screens, 1280 dots by 800: the flight display, alone
// or beside a pane, the map display, either of them doing the work of both, and
// what Safe Return shows on each. After the pilot's guide (190-02955-03 Rev A),
// figures 1-6 and 1-20 and pages 698 and 699.

import type { Context } from '../garmin/map'
import { attitude, tape } from './basic'
import { bearing, box, D, FOOT, INK, KNOT, line, shape, within, write } from './paint'
import * as panes from './pane'
import * as flying from './primary'
import * as rescues from './rescue'
import { face, magnetic, type Unit, type World } from './unit'

export const WIDE = panes.WIDE, HIGH = panes.HIGH
const SPLIT = Math.round((flying.NARROW * WIDE) / flying.WIDE) // where a pane beside the flight display begins

const saving = (u: Unit): boolean => rescues.flying(u) && u.rescue!.phase !== 'warning'

// primary is the display before the pilot, and map the one in the middle.
export function primary(c: Context, u: Unit, w: World, k: panes.Kit): void {
  if (saving(u)) return home(c, u, w, k)
  const beside = u.split || u.backup
  c.save()
  c.scale(WIDE / flying.WIDE, HIGH / flying.HIGH)
  flying.draw(c, { ...face(u, w), narrow: beside, inset: panes.rose(u, w, k) })
  c.restore()
  if (!beside) panes.inset(c, u, w, k)
  const area = { x: SPLIT, y: 0, w: WIDE - SPLIT, h: HIGH }
  if (u.backup) panes.compact(c, u, w, k, area)
  else if (u.split) panes.pane(c, u, w, k, 0, area)
}
export function map(c: Context, u: Unit, w: World, k: panes.Kit): void {
  if (u.backup && !saving(u)) primary(c, u, w, k)
  else panes.draw(c, u, w, k)
}

// halves breaks what the aircraft is doing over the two lines there are for it: 'Turning Left in' over '5 Minutes'.
const halves = (words: string): string[] => {
  const at = words.indexOf(' in ')
  if (at > 0) return [words.slice(0, at + 3), words.slice(at + 4)]
  const last = words.lastIndexOf(' ')
  return words.length > 16 && last > 0 ? [words.slice(0, last), words.slice(last + 1)] : [words]
}
// home is the flight display while Safe Return flies: the plain instruments, the map round the aircraft, and what it is doing and why.
function home(c: Context, u: Unit, w: World, k: panes.Kit): void {
  const t = rescues.told(u), f = u.flight
  if (!t) return
  c.save()
  c.lineJoin = 'round'
  const top = panes.LINTEL, h = HIGH - top - panes.SILL, level = 421
  attitude(c, f, { x: 0, y: top, w: SPLIT, h }, { x: 388, y: level, degree: 11.8, radius: 184, size: 0.95, fives: true, foot: 500 })
  const speed = f.airspeed / KNOT, { slowest, white } = u.profile.tape, { normal, never } = u.profile.limits(f.pressure)
  tape(c, { x: 64, y: 261, w: 84, h: 292 }, level, Math.max(speed, 20), { minor: 5, major: 10, high: 6.8, size: 26, right: false, least: 20, roll: 1, blank: speed < 20, bands: [[slowest, normal, '#4c9a3c'], [normal, never, INK.yellow], [white[0], white[1], INK.white]] })
  tape(c, { x: 634, y: 261, w: 108, h: 292 }, level, u.altitude / FOOT, { minor: 20, major: 100, high: 1.2, size: 26, right: true, roll: 20 })
  for (const [words, x, wide] of [['Speed', 64, 84], ['Altitude', 634, 108]] as const) { box(c, x, 230, wide, 31, 0, '#15191b'); write(c, words, x + wide / 2, 246, 23, INK.white, 'center') }
  // the way the nose points
  const north = magnetic(u, f.heading), x = 388, y = 696, r = 142
  within(c, 0, top, SPLIT, h, () => {
    c.beginPath(); c.arc(x, y, r, 0, 7); c.fillStyle = 'rgba(16,20,22,0.55)'; c.fill()
    for (let d = 0; d < 360; d += 5) {
      const a = d * D - north, sine = Math.sin(a), cosine = -Math.cos(a), long = d % 10 ? 8 : 14
      line(c, [[x + r * sine, y + r * cosine], [x + (r - long) * sine, y + (r - long) * cosine]], INK.white, 2)
      if (d % 30 === 0) { c.save(); c.translate(x + (r - 30) * sine, y + (r - 30) * cosine); c.rotate(a); write(c, { 0: 'N', 90: 'E', 180: 'S', 270: 'W' }[d] ?? String(d / 10), 0, 0, 22, INK.white, 'center'); c.restore() }
    }
    shape(c, [[x, y - r], [x + 9, y - r - 14], [x - 9, y - r - 14]], INK.white)
  })
  box(c, x - 44, y - r - 52, 88, 38, 2, INK.black, INK.white, 1.4)
  write(c, `${bearing(north)}°`, x, y - r - 33, 29, INK.white, 'center', 600)
  c.restore()
  panes.journey(c, u, w, k, 'home', 'track', { x: SPLIT, y: top, w: WIDE - SPLIT, h })
  const sign = t.side ?? (t.lateral.includes('Runway') ? 'runway' : null)
  panes.lintel(c, t.banner, t.under, [{ words: halves(t.lateral), sign }, { words: halves(t.vertical), sign: t.way }])
  panes.sill(c, t.foot)
}
