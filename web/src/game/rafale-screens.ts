// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the Rafale's screens show (claude/plans/air-rafale.md, Displays): the head-level
// display, a touch screen each side of it, and four small ones on the side columns.
// Layouts, places and colours were read off photos of them lit (tools/rafale/references):
// the head-level one's from its maker's picture and a simulator's (ck-rfan-cockpit,
// ck-rfan-ecran), the horizontal situation from those and a flight at dusk
// (ck-rfan-ihm), the controls and hydraulics from ck-rfan-images, the engines from
// ck-rfan-simu-2, the stores, radar, emission and threat pages from ck-rfan-e1 to -e7,
// the small ones from ck-rfan-cockpit. Those of French aircraft are lettered in French,
// given here in English. The fuel, route and fault pages, the menu, what a touch does
// and the autopilot's cells are guessed.
//
// Pure: the game says how the jet stands and gives a context for each screen, and touch
// answers what a touch asks of the jet.

import { box, lines, text } from './panorama'
import { named } from './rafale-hud'
import type { Canvas, Caution, Contact, Entry, Flight } from './station'

const D = Math.PI / 180
const FEET = 1 / 0.3048, KNOTS = 1 / 0.514444, MILES = 1 / 1852

export type Screen = 'level' | 'left' | 'right' | 'keys' | 'hold' | 'standby' | 'fuel'
export type Side = 'left' | 'right'
// SIZE is each screen's dots: the large ones' thousand, and six to a millimetre on the small.
export const SIZE: Record<Screen, { width: number; height: number }> = {
  level: { width: 1000, height: 1000 }, left: { width: 1000, height: 1000 }, right: { width: 1000, height: 1000 },
  keys: { width: 500, height: 420 }, hold: { width: 500, height: 420 }, standby: { width: 500, height: 420 }, fuel: { width: 500, height: 420 },
}

export const PAGES = ['NAV', 'WPNS', 'RDR', 'EW', 'EMC', 'FPL', 'ENG', 'FUEL', 'MISC', 'WARN'] as const
export type Page = (typeof PAGES)[number]

// Own is what the pilot has made of them.
export interface Own {
  page: Record<Side, Page>
  menu: Side | null // the side whose list of pages is open
  pad: { what: Entry | 'waypoint'; digits: string; wrong: boolean } | null // what is being typed on the key pad
  range: number // m across the head-level display's arc, while there is no radar to follow
  read: string[] // faults the pilot has seen
}
export const fresh = (): Own => ({ page: { left: 'NAV', right: 'WPNS' }, menu: null, pad: null, range: 40 / MILES, read: [] })

const GREEN = '#2fe36b', PALE = '#d9e2e4', GREY = '#717a7c', YELLOW = '#e8d55a', RED = '#f0303c', BLUE = '#2f45e0', CYAN = '#58d0e8', VIOLET = '#cf52ea', ORANGE = '#f08a28', DARK = '#04070a'
const KIND = { friend: GREEN, unknown: YELLOW, hostile: RED } as const

export const CAUTIONS: Record<Caution, string> = {
  engine_fire_left: 'FIRE 1', engine_fire_right: 'FIRE 2', fuel_fire: 'FUEL FIRE', flameout_left: 'ENG 1 OUT', flameout_right: 'ENG 2 OUT', engine_left: 'ENG 1', engine_right: 'ENG 2',
  generator_left: 'GEN 1', generator_right: 'GEN 2', generators: 'GEN 1+2', battery: 'BATT', bleed_left: 'BLEED 1', bleed_right: 'BLEED 2', accumulator_auxiliary: 'APU ACC', accumulator_brake: 'BRK ACC',
  fuel_low: 'FUEL', fuel_bingo: 'BINGO', fuel_home: 'FUEL HOME', fuel_leak: 'FUEL LEAK', flight_controls: 'FCS', mechanical: 'FCS BACKUP', structure: 'OVER G', gear_nose: 'U/C NOSE', gear_left: 'U/C LEFT', gear_right: 'U/C RIGHT',
  wing_unlocked: 'WING', canopy: 'CANOPY', probe: 'PROBE', brake_parking: 'PARK BRK', antiskid: 'ANTISKID', seat: 'SEAT', autopilot: 'AP', computer_one: 'MDPU 1', computer_two: 'MDPU 2',
  inertial: 'INS', position: 'POSITION', satellite: 'GPS', identification: 'IFF', helmet: 'HELMET', countermeasures: 'DECOYS', lift: 'LIFT FAN', // another jet's, never given here
}

const digits = (value: number, width: number) => String(Math.max(0, Math.round(value))).padStart(width, '0')
const turned = (radians: number) => ((radians / D) % 360 + 360) % 360
const within = (value: number, low: number, high: number) => Math.max(low, Math.min(high, value))
const miles = (metres: number) => { const m = metres * MILES; return m < 100 ? m.toFixed(1) : String(Math.round(m)) } // i18n-format-ok: the jet's own display
const minutes = (seconds: number | null) => (seconds === null || seconds > 35999 ? '--' : `${Math.floor(seconds / 60)}'${digits(Math.floor(seconds % 60), 2)}"`)
const clock = (seconds: number) => [seconds / 3600, seconds / 60, seconds].map((v, k) => digits(Math.floor(v) % (k ? 60 : 24), 2)).join(':')
const level = (metres: number) => `FL ${digits((metres * FEET) / 100, 3)}`
const compass = (radians: number, f: Flight) => digits(Math.round(turned(radians - f.variation)) % 360, 3)
const legs = (f: Flight) => f.route.find((one) => one.number === (f.steer?.number ?? -1) + 1) ?? null

const ring = (c: Canvas, x: number, y: number, r: number, colour: string, width = 2.5, from = 0, to = 2 * Math.PI) => {
  c.beginPath()
  c.arc(x, y, r, from, to)
  c.strokeStyle = colour
  c.lineWidth = width
  c.stroke()
}
const filled = (c: Canvas, points: readonly (readonly number[])[], colour: string) => {
  c.beginPath()
  points.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)))
  c.closePath()
  c.fillStyle = colour
  c.fill()
}
const dashed = (c: Canvas, dash: number[], draw: () => void) => {
  c.setLineDash(dash)
  draw()
  c.setLineDash([])
}
// tag is a word in a frame, or on a filled one while it is on.
const tag = (c: Canvas, words: string, x: number, y: number, colour: string, on = false, size = 38) => {
  const wide = words.length * size * 0.62 + 18
  if (on) filled(c, [[x - wide / 2, y - size * 0.62], [x + wide / 2, y - size * 0.62], [x + wide / 2, y + size * 0.62], [x - wide / 2, y + size * 0.62]], colour)
  else box(c, x - wide / 2, y - size * 0.62, wide, size * 1.24, colour, 3)
  text(c, words, x, y, size, on ? DARK : colour, 'center')
}

// ---- what a touch finds ----

// Key is a place a touch works: what it asks of the jet, and the words the page writes
// there where its own drawing does not.
export interface Key { x: number; y: number; w: number; h: number; ask: string; words?: string; on?: boolean }

const FOOT: Page[] = ['ENG', 'MISC', 'FUEL', 'WPNS'] // the systems' pages name each other along their foot

// tactical is the head-level display's plan: where the jet stands on it and the arc's radius.
const PLAN = { x: 500, y: 540, radius: 430, split: 672, divide: 350 }
const span = (own: Own, f: Flight) => f.scan?.range || own.range
const placed = (own: Own, f: Flight, north: number, east: number) => {
  const away = Math.hypot(north, east), off = Math.atan2(east, north) - f.heading, r = (away / span(own, f)) * PLAN.radius
  return { x: PLAN.x + r * Math.sin(off), y: PLAN.y - r * Math.cos(off), r }
}
const shows = (x: number, y: number, r: number) => r <= PLAN.radius && y < PLAN.split - 22 && x > 40 && x < 960

export function keys(own: Own, f: Flight, screen: Screen): Key[] {
  if (screen === 'level')
    return f.contacts.flatMap((one) => {
      const { x, y, r } = placed(own, f, one.north, one.east)
      return shows(x, y, r) ? [{ x: x - 32, y: y - 32, w: 64, h: 64, ask: `contact:${one.name}` }] : []
    })
  if (screen === 'keys') {
    const cell = (k: number, across: number, tall: number, top: number) => ({ x: ((k % across) * 500) / across, y: top + Math.floor(k / across) * tall, w: 500 / across, h: tall })
    if (own.pad)
      return ['1', '2', '3', 'CLR', '4', '5', '6', '0', '7', '8', '9', 'ENT'].map((words, k) => ({ ...cell(k, 4, 100, 110), words, ask: words === 'CLR' ? 'clear' : words === 'ENT' ? 'enter' : `digit:${words}` }))
    const ask = ['type:update', 'type:radio_one', 'type:code', 'mode:air', 'mode:ground', 'page:left:EMC', 'approach', 'type:waypoint', 'mode:navigation']
    const on = [false, false, false, f.mode === 'missile' || f.mode === 'gun', f.mode === 'ground', false, f.gear > 0.5, false, f.mode === 'navigation' && f.gear <= 0.5]
    return ['UPD', 'COM', 'IFF', 'A/A', 'A/S', 'EMC', 'APP', 'FPL', 'NAV'].map((words, k) => ({ ...cell(k, 3, 110, 0), words, ask: ask[k], on: on[k] }))
  }
  if (screen === 'hold')
    return [
      { x: 15, y: 20, w: 166, h: 240, ask: 'hold:barometric' }, { x: 185, y: 8, w: 260, h: 105, ask: 'hold:select' }, { x: 195, y: 115, w: 140, h: 140, ask: 'throttle' },
      ...(['altitude', 'heading', 'speed'] as const).map((what, k) => ({ x: 20 + k * 118, y: 335, w: 112, h: 78, ask: `type:${what}` })),
    ]
  if (screen !== 'left' && screen !== 'right') return []

  if (own.menu === screen) return PAGES.map((page, k) => ({ x: 90 + (k % 2) * 420, y: 80 + Math.floor(k / 2) * 170, w: 400, h: 140, words: page, on: own.page[screen] === page, ask: `page:${screen}:${page}` }))
  const page = own.page[screen], list: Key[] = []
  if (FOOT.includes(page)) FOOT.forEach((one, k) => one !== page && list.push({ x: [60, 270, 560, 740][k], y: 905, w: 190, h: 90, words: one, ask: `page:${screen}:${one}` }))
  if (page === 'WPNS') {
    for (const one of f.loads) {
      const at = STATIONS[one.station]
      if (at && one.count > 0 && one.name && !one.name.startsWith('tank')) list.push({ x: at[0] - 40, y: at[1] - 130, w: 80, h: 260, ask: `weapon:${one.name}` })
    }
    list.push({ x: 690, y: 40, w: 180, h: 150, ask: 'weapon:gun' }, { x: 20, y: 40, w: 220, h: 100, ask: 'arm' })
  }
  if (page === 'RDR') list.push({ x: 780, y: 90, w: 210, h: 110, ask: 'radar' }, { x: 560, y: 80, w: 200, h: 200, ask: 'width' }, { x: 20, y: 80, w: 280, h: 100, ask: 'scan' }, { x: 380, y: 200, w: 170, h: 100, ask: 'bars' })
  if (page === 'EMC') list.push({ x: 500, y: 90, w: 480, h: 110, ask: 'silent' }, { x: 230, y: 220, w: 750, h: 110, ask: 'radar' }, { x: 230, y: 340, w: 750, h: 110, ask: 'jammer' })
  if (page === 'FPL') f.route.slice(0, 9).forEach((one, k) => list.push({ x: 20, y: 150 + k * 82, w: 960, h: 80, ask: `waypoint:${one.number}` }))
  if (page === 'WARN') list.push({ x: 700, y: 20, w: 280, h: 90, ask: 'read' })
  return list
}

// touch is what a touch at a dot asks: a key's own, or on a side screen's bare page its menu.
export function touch(own: Own, f: Flight, screen: Screen, x: number, y: number): string {
  const inside = keys(own, f, screen).filter((one) => x >= one.x && x <= one.x + one.w && y >= one.y && y <= one.y + one.h)
  const off = (one: Key) => Math.hypot(x - one.x - one.w / 2, y - one.y - one.h / 2)
  const hit = inside.sort((a, b) => off(a) - off(b))[0]
  return hit ? hit.ask : screen === 'left' || screen === 'right' ? `menu:${screen}` : ''
}

// ---- the head-level display ----

// star is a contact's mark: a four-pointed star, its course a line from it as long as it
// flies in a minute, a ring round a friend, corners round the one chosen, its height by it.
function star(c: Canvas, one: Contact, x: number, y: number, turn: number, long: number): void {
  const colour = KIND[one.kind], points: [number, number][] = []
  for (let k = 0; k < 8; k++) points.push([x + (k % 2 ? 7 : 19) * Math.sin(turn + k * 45 * D), y - (k % 2 ? 7 : 19) * Math.cos(turn + k * 45 * D)])
  filled(c, points, colour)
  if (long > 0) lines(c, [[x + 19 * Math.sin(turn), y - 19 * Math.cos(turn)], [x + (19 + long) * Math.sin(turn), y - (19 + long) * Math.cos(turn)]], colour, 3)
  if (one.kind === 'friend') ring(c, x, y, 25, colour)
  if (one.chosen) for (const [a, b] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) lines(c, [[x + a * 20, y + b * 34], [x + a * 34, y + b * 34], [x + a * 34, y + b * 20]], PALE, 3)
}

// petal is a missile's reach along a bearing: an oval from the jet out to it.
function petal(c: Canvas, off: number, reach: number): void {
  const points = Array.from({ length: 41 }, (_, k) => {
    const a = (k / 40) * 2 * Math.PI, along = (reach / 2) * (1 - Math.cos(a)), side = reach * 0.3 * Math.sin(a) * (0.72 + 0.28 * (along / reach))
    return [PLAN.x + along * Math.sin(off) + side * Math.cos(off), PLAN.y - along * Math.cos(off) + side * Math.sin(off)]
  }).filter(([x, y]) => Math.hypot(x - PLAN.x, y - PLAN.y) <= PLAN.radius)
  lines(c, points, PALE, 3)
}

function tactical(c: Canvas, own: Own, f: Flight): void {
  const { x, y, radius, split, divide } = PLAN, full = span(own, f), now = turned(f.heading - f.variation)
  // the arc: a mark each ten degrees, a number each thirty, the heading over its top
  ring(c, x, y, radius, PALE, 3, Math.PI, 2 * Math.PI)
  for (const side of [-1, 1]) lines(c, [[x + side * radius, y], [x + side * radius, split - 14], [x + side * (radius - 45), split - 14]], PALE, 3)
  for (let k = 0; k < 36; k++) {
    const off = (k * 10 - now) * D
    if (Math.cos(off) < 0) continue
    const at = (r: number) => [x + r * Math.sin(off), y - r * Math.cos(off)]
    lines(c, [at(radius), at(radius - (k % 3 ? 14 : 24))], PALE, 3)
    const [u, v] = at(radius - 48)
    if (k % 3 === 0) text(c, k ? digits(k, 2) : 'N', u, v, 32, PALE, 'center')
  }
  text(c, digits(Math.round(now) % 360, 3), x, y - radius - 28, 40, PALE, 'center')
  ring(c, x, y, radius / 2, GREY, 2, Math.PI * 0.93, Math.PI * 2.07)
  text(c, String(Math.round((full * MILES) / 2)), x + radius / 2 + 8, y + 40, 28, GREY)
  if (f.wind.speed > 1) { // where it blows, and how hard
    const blow = f.wind.from + Math.PI - f.heading, u = 110, v = 610, dx = 26 * Math.sin(blow), dy = -26 * Math.cos(blow)
    lines(c, [[u - dx, v - dy], [u + dx, v + dy], [u + dx * 0.4 - dy * 0.35, v + dy * 0.4 + dx * 0.35]], CYAN, 3)
    text(c, String(Math.round(f.wind.speed * KNOTS)), u + 44, v, 30, CYAN)
  }

  if (f.scan) { // the radar's sweep across
    const live = f.scan.on ? GREY : BLUE
    for (const side of [-1, 1]) {
      const off = f.scan.middle + side * f.scan.half
      lines(c, [[x + 60 * Math.sin(off), y - 60 * Math.cos(off)], [x + radius * Math.sin(off), y - radius * Math.cos(off)]], live, 2)
    }
  }
  const inside = f.route.map((one) => ({ ...placed(own, f, one.north, one.east), one }))
  inside.forEach((to, k) => {
    const from = inside[k - 1], seen = (p: { x: number; y: number; r: number }) => shows(p.x, p.y, p.r)
    if (from) { // the leg's part on the plan
      const steps = 24, points: number[][] = []
      for (let i = 0; i <= steps; i++) {
        const u = from.x + ((to.x - from.x) * i) / steps, v = from.y + ((to.y - from.y) * i) / steps
        if (shows(u, v, Math.hypot(u - x, v - y))) points.push([u, v])
      }
      if (points.length > 1) lines(c, points, GREEN, 3)
    }
    if (!seen(to)) return
    ring(c, to.x, to.y, 13, GREEN, 3)
    text(c, String(to.one.number), to.x + 20, to.y, 28, GREEN)
  })
  for (const one of f.threats) {
    const at = one.place && placed(own, f, one.place.north, one.place.east), wide = 48
    if (at && shows(at.x, at.y, at.r)) {
      ring(c, at.x, at.y, wide, RED, 3)
      text(c, one.letters, at.x, at.y, 30, RED, 'center')
    } else if (Math.cos(one.bearing) > 0) {
      const u = x + (radius - 86) * Math.sin(one.bearing), v = y - (radius - 86) * Math.cos(one.bearing)
      if (one.level !== 'search') lines(c, [[x, y], [u, v]], RED, 2)
      text(c, one.letters, u, v, 30, RED, 'center')
    }
  }
  const target = f.target
  if (f.mode === 'missile' && f.zone && target) {
    const off = Math.atan2(target.east, target.north) - f.heading, scale = radius / full
    petal(c, off, f.zone.sure * scale)
    dashed(c, [10, 8], () => petal(c, off, f.zone!.most * scale))
  }
  for (const one of [...f.contacts].sort((a, b) => Number(a.chosen) - Number(b.chosen))) {
    const at = placed(own, f, one.north, one.east)
    if (!shows(at.x, at.y, at.r)) continue
    star(c, one, at.x, at.y, one.heading - f.heading, within(((one.speed * 60) / full) * radius, 0, 60))
    text(c, digits((one.altitude * FEET) / 1000, 2), at.x + 40, at.y + 24, 28, KIND[one.kind])
  }
  if (f.cursor) {
    const r = (f.cursor.range / full) * radius, u = x + r * Math.sin(f.cursor.bearing), v = y - r * Math.cos(f.cursor.bearing)
    if (shows(u, v, r)) for (const [a, b] of [[1, 0], [0, 1], [-1, 0], [0, -1]]) lines(c, [[u + a * 8, v + b * 8], [u + a * 28, v + b * 28]], CYAN, 3)
  }
  lines(c, [[x, y - 20], [x + 13, y + 18], [x - 13, y + 18]], GREEN, 3, true)

  const mode = f.mode === 'ground' ? 'A/S' : f.mode === 'navigation' ? 'NAV' : f.mode === 'gun' ? 'GUN' : 'A/A'
  text(c, mode, 60, 40, 40, YELLOW)
  if (f.scan) text(c, !f.scan.on ? 'SILENT' : { search: 'SEARCH', track: 'TWS', single: 'TRACK', close: 'CLOSE', ground: 'GROUND' }[f.scan.mode], 60, 84, 32, f.scan.on ? GREEN : ORANGE)
  if (target) [level(target.altitude), `${compass(target.heading, f)} / ${miles(target.range)}`, `${Math.round(target.speed * KNOTS)} KT`].forEach((words, k) => text(c, words, 945, 40 + k * 40, 32, YELLOW, 'right'))
  if (f.mode !== 'navigation' && f.weapon) {
    text(c, named(f.weapon.name), 945, split - 90, 32, f.armed ? GREEN : YELLOW, 'right')
    text(c, `${f.armed ? 'LIVE' : 'SAFE'} ${f.weapon.name === 'gun' ? f.gun : f.weapon.count}`, 945, split - 50, 32, f.armed ? GREEN : YELLOW, 'right')
  }

  // under the line: the target close to, and a cut through the air ahead
  lines(c, [[30, split], [970, split]], PALE, 5)
  lines(c, [[divide, split], [divide, 985]], PALE, 5)
  const near = 10 / MILES, small = { x: 220, y: 830, r: 118 }
  ring(c, small.x, small.y, small.r, GREY, 2)
  text(c, '10', divide - 22, split + 28, 28, PALE, 'right')
  if (target)
    for (const one of f.contacts) {
      const n = one.north - target.north, e = one.east - target.east, away = Math.hypot(n, e)
      if (away > near) continue
      const off = Math.atan2(e, n) - f.heading, r = (away / near) * small.r
      star(c, { ...one, chosen: false }, small.x + r * Math.sin(off), small.y - r * Math.cos(off), one.heading - f.heading, 16)
    }
  const cut = { left: 430, right: 860, foot: 955, top: 720 }, high = 45000 / FEET
  const over = (range: number) => cut.left + within(range / full, 0, 1) * (cut.right - cut.left), up = (altitude: number) => cut.foot - within(altitude / high, 0, 1.06) * (cut.foot - cut.top)
  lines(c, [[cut.left, cut.top - 14], [cut.left, cut.foot], [cut.right, cut.foot]], GREEN, 3)
  for (const k of [15, 30, 45]) lines(c, [[cut.left, up((k * 1000) / FEET)], [cut.left + 10, up((k * 1000) / FEET)]], GREEN, 3)
  for (const k of [0, 30, 45]) text(c, String(k), cut.left - 12, up((k * 1000) / FEET), 28, GREEN, 'right')
  for (const k of [1, 2, 3, 4]) lines(c, [[over((full * k) / 4), cut.foot], [over((full * k) / 4), cut.foot - 10]], GREEN, 3)
  const own_height = up(f.altitude)
  filled(c, [[cut.left - 18, own_height - 10], [cut.left - 2, own_height], [cut.left - 18, own_height + 10]], GREEN)
  if (f.scan) {
    const half = Math.max(1, f.scan.bars) * 1.1 * D
    for (const side of [-1, 1]) {
      const slope = Math.tan(f.scan.elevation + side * half), limit = slope > 0 ? (high * 1.06 - f.altitude) / slope : slope < 0 ? -f.altitude / slope : full, end = within(limit, 0, full)
      lines(c, [[cut.left, own_height], [over(end), up(f.altitude + slope * end)]], f.scan.on ? PALE : GREY, 2)
    }
  }
  for (const one of f.contacts) {
    const ahead = Math.cos(Math.atan2(one.east, one.north) - f.heading) > 0.2
    if (ahead && one.range <= full) star(c, { ...one, chosen: false }, over(one.range), up(one.altitude), Math.cos(one.heading - f.heading) > 0 ? 90 * D : -90 * D, 16)
  }
}

// ---- the side screens' pages ----

function navigation(c: Canvas, f: Flight): void {
  const x = 500, y = 470, r = 260, turn = (radians: number, reach: number) => [x + reach * Math.sin(radians - f.heading), y - reach * Math.cos(radians - f.heading)]
  for (let k = 0; k < 72; k++) lines(c, [turn(k * 5 * D + f.variation, r), turn(k * 5 * D + f.variation, r - (k % 2 ? 10 : 20))], PALE, 3)
  for (let k = 0; k < 12; k++) {
    const [u, v] = turn(k * 30 * D + f.variation, r + 32)
    text(c, k % 3 ? String(k * 3) : 'NESW'[k / 3], u, v, 38, PALE, 'center')
  }
  for (let k = 0; k < 8; k++) { // marks fixed to the jet, each an eighth round
    const a = k * 45 * D, u = x + 325 * Math.sin(a), v = y - 325 * Math.cos(a), s = Math.sin(a), q = Math.cos(a)
    const points = [[u - 18 * s, v + 18 * q], [u + 12 * s - 12 * q, v - 12 * q - 12 * s], [u + 12 * s + 12 * q, v - 12 * q + 12 * s]]
    if (k) lines(c, points, PALE, 3, true)
    else filled(c, points, PALE)
  }
  const needle = (radians: number, colour: string, twin: boolean) => {
    const a = radians - f.heading, s = Math.sin(a), q = Math.cos(a), at = (along: number, side: number) => [x + along * s + side * q, y - along * q + side * s]
    for (const side of twin ? [-7, 7] : [0]) for (const [from, to] of [[70, 205], [-70, -240]]) lines(c, [at(from, side), at(to, side)], colour, 4)
    lines(c, [at(205, -18), at(245, 0), at(205, 18)], colour, 4, twin)
  }
  if (f.beacon) needle(f.beacon.bearing, VIOLET, false)
  if (f.steer) needle(f.steer.bearing, GREEN, true)
  if (f.autopilot.on || f.autopilot.heading !== null) {
    const [u, v] = turn(f.selected.heading, r + 4)
    ring(c, u, v, 12, CYAN, 4)
  }
  ring(c, x, y, 11, CYAN, 4)
  if (f.wind.speed > 1) {
    const a = f.wind.from + Math.PI - f.heading, s = Math.sin(a), q = -Math.cos(a)
    lines(c, [[x - 100 - 24 * s, y - 24 * q], [x - 100 + 24 * s, y + 24 * q], [x - 100 + 8 * s - 9 * q, y + 8 * q + 9 * s]], CYAN, 4)
    text(c, String(Math.round(f.wind.speed * KNOTS)), x - 100, y + 46, 30, CYAN, 'center')
  }
  tag(c, 'MAG', x - 105, y - 70, GREEN, true, 30)
  text(c, 'OFS', x + 105, y - 70, 32, PALE, 'center')

  if (f.steer) [`${digits(f.steer.number, 3)} ${f.steer.name.toUpperCase().slice(0, 10)}`, `${miles(f.steer.range)} NM`, `TTG ${minutes(f.steer.time)}`].forEach((words, k) => text(c, words, 20, 50 + k * 46, 38, k < 2 ? GREEN : YELLOW))
  const next = legs(f)
  if (next) [`${digits(next.number, 3)} ${next.name.toUpperCase().slice(0, 8)}`, `${miles(Math.hypot(next.north, next.east))} NM`].forEach((words, k) => text(c, words, 980, 50 + k * 46, 38, VIOLET, 'right'))
  if (f.beacon) text(c, 'TAC', 980, 250, 36, ORANGE, 'right')
  if (f.beacon?.range != null) text(c, `${miles(f.beacon.range)} NM`, 980, 292, 36, ORANGE, 'right')
  text(c, `${Math.round(f.true * KNOTS)} KT`, 980, 368, 38, YELLOW, 'right')
  text(c, level(f.altitude), 980, 412, 38, YELLOW, 'right')
  // the time held and the fuel held against the route's, each a mark on its own bar
  const rate = f.fuel.flow > 0 ? f.groundspeed / f.fuel.flow : 0, home = (f.fuel.inside + f.fuel.outside - f.fuel.bingo) * rate, need = f.steer?.range ?? 0
  for (const [k, at] of [f.steer ? within(-f.steer.off / 1852 / 2, -1, 1) : 0, home > 0 ? within((home - need) / Math.max(home, need, 1), -1, 1) : -1].entries()) {
    box(c, 40 + k * 62, 520, 34, 230, PALE, 3)
    lines(c, [[40 + k * 62, 635], [74 + k * 62, 635]], PALE, 2)
    const v = 635 - at * 100
    filled(c, [[44 + k * 62, v - 12], [70 + k * 62, v - 12], [70 + k * 62, v + 12], [44 + k * 62, v + 12]], k && at < 0 ? RED : GREEN)
  }
  const left = f.steer?.time ?? null
  text(c, `ETA ${left === null ? '--:--:--' : clock(f.clock + left)}`, 20, 885, 34, YELLOW)
  text(c, `EFA ${left === null ? '----' : Math.max(0, Math.round(f.fuel.inside + f.fuel.outside - left * f.fuel.flow))} KG`, 20, 930, 34, YELLOW)
  text(c, `GS ${Math.round(f.groundspeed * KNOTS)} KT`, x, 885, 36, CYAN, 'center')
  text(c, f.groundspeed > 20 ? `${((f.fuel.flow / f.groundspeed) * 1852).toFixed(1)} KG/NM` : '-- KG/NM', x, 930, 36, CYAN, 'center') // i18n-format-ok: the jet's own display
  text(c, clock(f.clock), 980, 885, 34, YELLOW, 'right')
  text(c, `${Math.round(f.fuel.inside + f.fuel.outside)} KG`, 980, 930, 34, YELLOW, 'right')
}

// PLANE is the jet from above as its systems page draws it, half of it at a time.
const PLANE = {
  body: [[466, 19], [410, 340], [410, 457], [372, 482], [147, 756], [147, 822], [414, 860], [425, 928], [507, 928], [518, 860], [785, 822], [785, 756], [560, 482], [522, 457], [522, 340]],
  canard: [[410, 347], [410, 457], [335, 482], [324, 447]], slat: [[335, 537], [342, 559], [200, 742], [177, 727]], elevon: [[147, 783], [414, 783], [414, 858], [147, 822]],
  rudder: [[443, 825], [489, 825], [478, 990], [454, 990]],
}
const mirrored = (points: number[][]) => points.map(([x, y]) => [932 - x, y])

function systems(c: Canvas, f: Flight): void {
  const well = f.cautions.some((one) => one.name === 'flight_controls' || one.name === 'mechanical') ? RED : GREEN
  lines(c, PLANE.body, PALE, 3, true)
  for (const part of [PLANE.canard, PLANE.slat, PLANE.elevon]) for (const one of [part, mirrored(part)]) filled(c, one, well)
  filled(c, PLANE.rudder, well)
  if (f.cautions.some((one) => one.level === 'warning')) tag(c, 'WARN', 850, 48, RED, false, 34)
  const down = f.gear > 0.98, moving = f.gear > 0.02 && !down, faults = (name: Caution) => f.cautions.some((one) => one.name === name)
  text(c, 'NORMAL U/C', 40, 126, 38, GREEN)
  text(c, f.steering ? 'NWS' : '', 160, 178, 38, GREEN)
  text(c, 'EMGY U/C', 600, 126, 38, GREEN)
  lines(c, [[580, 209], [900, 209]], PALE, 3)
  for (const [k, name] of (['gear_left', 'gear_nose', 'gear_right'] as const).entries()) {
    const u = 630 + k * 110
    if (down && !faults(name)) { c.beginPath(); c.arc(u, 240, 26, 0, 2 * Math.PI); c.fillStyle = GREEN; c.fill() }
    ring(c, u, 240, 26, faults(name) ? RED : moving ? ORANGE : GREEN, 4)
  }
  for (const [k, u] of [40, 640].entries()) {
    const share = f.hydraulics[k] ?? f.hydraulics[0] ?? 0, colour = share < 0.6 ? RED : GREEN, bar = Math.round(share * 344) + k
    text(c, `CIRCUIT ${k + 1}`, u, 321, 38, PALE)
    text(c, k ? `${bar} SERV` : `SERV ${bar}`, u + 20, 369, 36, colour)
    text(c, k ? `${bar - 1} ANC` : `ANC ${bar + 3}`, u + 20, 415, 36, colour)
    text(c, k ? `${within(24 + 40 * share, 0, 99).toFixed(0)} TEMP` : `TEMP ${within(20 + 38 * share, 0, 99).toFixed(0)}`, u + 20, 461, 36, GREEN) // i18n-format-ok: the jet's own display
  }
  text(c, `PARK ${Math.round((f.hydraulics[0] ?? 0) * 341)}`, 40, 562, 36, faults('brake_parking') ? YELLOW : GREEN)
  text(c, 'BRK', 466, 575, 36, GREEN, 'center')
  for (const u of [421, 511]) filled(c, [[u - 22, 645], [u + 22, 645], [u + 22, 690], [u - 22, 690]], faults('accumulator_brake') ? RED : GREEN)
}

// dial is one of the engines' round gauges: an arc open at its lower right, thick up to
// where it reads, red past its limit, the number in it.
function dial(c: Canvas, x: number, y: number, share: number, words: string, limit = 1): void {
  const from = 0.75 * Math.PI, sweep = 1.4 * Math.PI, at = from + sweep * within(share, 0, 1.08)
  ring(c, x, y, 82, PALE, 3, from, from + sweep)
  ring(c, x, y, 74, share > limit ? RED : GREEN, 11, from, at)
  for (const k of [0, 0.25, 0.5, 0.75, 1]) { const a = from + sweep * k; lines(c, [[x + 82 * Math.cos(a), y + 82 * Math.sin(a)], [x + 95 * Math.cos(a), y + 95 * Math.sin(a)]], k === 1 ? RED : PALE, 3) }
  text(c, words, x + 4, y + 8, 42, share > limit ? RED : PALE, 'center')
}

function engines(c: Canvas, f: Flight): void {
  f.engines.slice(0, 2).forEach((one, k) => {
    const x = k ? 830 : 170
    dial(c, x, 130, one.speed, String(Math.round(one.speed * 100)), 1.02)
    dial(c, x, 335, one.fan, String(Math.round(one.fan * 100)), 1.02)
    dial(c, x, 540, one.heat / 950, String(Math.round(one.heat)))
    for (let i = 0; i < 9; i++) { // the nozzle's petals, open as far as it is
      const a = Math.PI + (i * Math.PI) / 8, inner = 26 + 34 * within(one.nozzle, 0, 1)
      lines(c, [[x + inner * Math.cos(a), 770 + inner * Math.sin(a)], [x + 88 * Math.cos(a), 770 + 88 * Math.sin(a)]], one.reheat ? ORANGE : GREEN, 9)
    }
    text(c, String(Math.round(one.nozzle * 100)), x, 800, 36, PALE, 'center')
    text(c, String(Math.round(one.flow * 60)), k ? 660 : 340, 335, 38, GREEN, 'center')
    text(c, (one.oil / 100).toFixed(1), k ? 660 : 340, 540, 38, one.oil < 100 && one.speed > 0.5 ? RED : GREEN, 'center') // i18n-format-ok: the jet's own display
    if (one.reheat) tag(c, 'AB', k ? 660 : 340, 770, ORANGE, true, 34)
  })
  for (const [words, y] of [['N2 %', 130], ['FF KG/MN', 335], ['OIL BAR', 540], ['NOZ', 770]] as const) text(c, words, 500, y, 34, PALE, 'center')
  text(c, 'N1 %', 500, 290, 28, GREY, 'center')
  text(c, 'T7 C', 500, 495, 28, GREY, 'center')
}

function fuel(c: Canvas, f: Flight): void {
  const { inside, capacity, outside, flow, bingo, joker } = f.fuel, total = inside + outside, low = total <= bingo ? RED : total <= joker ? YELLOW : GREEN
  lines(c, PLANE.body.map(([x, y]) => [x * 0.86 + 98, y * 0.86 + 10]), BLUE, 3, true)
  const share = within(inside / Math.max(capacity, 1), 0, 1) // the wings' empty first, then the body's, the feeders' last (guessed)
  const tanks: [number[][], number][] = [
    [[[290, 610], [430, 510], [430, 660], [262, 640]], within((share - 0.66) / 0.34, 0, 1)], [[[568, 510], [710, 610], [738, 640], [568, 660]], within((share - 0.66) / 0.34, 0, 1)],
    [[[455, 260], [543, 260], [543, 460], [455, 460]], within((share - 0.2) / 0.46, 0, 1)], [[[455, 480], [543, 480], [543, 590], [455, 590]], within(share / 0.2, 0, 1)],
  ]
  for (const [points, left] of tanks) {
    const ys = points.map((p) => p[1]), top = Math.min(...ys), foot = Math.max(...ys), line = foot - (foot - top) * left
    c.save()
    c.beginPath()
    points.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)))
    c.closePath()
    c.clip()
    filled(c, [[0, line], [1000, line], [1000, foot], [0, foot]], low)
    c.restore()
    lines(c, points, PALE, 3, true)
  }
  f.loads.filter((one) => one.name.startsWith('tank') && one.count > 0).forEach((one) => {
    const x = STATIONS[one.station]?.[0] ?? 500
    lines(c, [[x, 560], [x + 24, 610], [x + 24, 780], [x, 830], [x - 24, 780], [x - 24, 610]], outside > 1 ? GREEN : GREY, 4, true)
  })
  text(c, 'TOTAL', 40, 70, 36, PALE)
  text(c, `${Math.round(total)} KG`, 40, 116, 44, low)
  text(c, 'INTERNAL', 40, 190, 32, PALE)
  text(c, String(Math.round(inside)), 40, 230, 38, GREEN)
  text(c, 'TANKS', 40, 300, 32, PALE)
  text(c, String(Math.round(outside)), 40, 340, 38, GREEN)
  text(c, 'FUEL FLOW', 960, 70, 36, PALE, 'right')
  text(c, `${Math.round(flow * 60)} KG/MN`, 960, 116, 44, GREEN, 'right')
  text(c, 'BINGO', 960, 190, 32, PALE, 'right')
  text(c, String(Math.round(bingo)), 960, 230, 38, YELLOW, 'right')
  text(c, 'ENDURANCE', 960, 300, 32, PALE, 'right')
  text(c, flow > 0.001 ? minutes((total - bingo > 0 ? total - bingo : 0) / flow) : '--', 960, 340, 38, GREEN, 'right')
  if (f.fuel.dump) tag(c, 'DUMP', 860, 420, ORANGE, true)
}

// STATIONS is where each stands on the stores page.
const STATIONS: Record<number, [number, number]> = { 1: [60, 690], 3: [200, 640], 4: [310, 600], 5: [405, 790], 8: [500, 620], 10: [595, 790], 11: [690, 600], 12: [800, 640], 14: [940, 690] }

// round is a missile or a tank from above, nose up.
function round(c: Canvas, x: number, y: number, name: string, colour: string): void {
  const tank = name.startsWith('tank'), long = tank ? 150 : name === 'meteor' ? 118 : 100, half = tank ? 22 : 9
  lines(c, [[x, y - long], [x + half, y - long + half * 2.6], [x + half, y + long * (tank ? 0.7 : 1)], [x + (tank ? 6 : half), y + long], [x - (tank ? 6 : half), y + long], [x - half, y + long * (tank ? 0.7 : 1)], [x - half, y - long + half * 2.6]], colour, 4, true)
  if (tank) return
  for (const side of [-1, 1]) {
    lines(c, [[x + side * half, y + long - 38], [x + side * (half + 15), y + long - 14], [x + side * (half + 15), y + long], [x + side * half, y + long]], colour, 4)
    if (name === 'meteor') lines(c, [[x + side * half, y + 4], [x + side * (half + 8), y + 14], [x + side * (half + 8), y + long - 44]], colour, 4)
    else lines(c, [[x + side * half, y - 30], [x + side * (half + 9), y - 12], [x + side * (half + 9), y + 34], [x + side * half, y + 40]], colour, 4)
  }
}

function stores(c: Canvas, f: Flight): void {
  lines(c, [[380, 0], [370, 130], [290, 290], [290, 330], [365, 300], [365, 420], [20, 800], [20, 840], [380, 870], [390, 960], [610, 960], [620, 870], [980, 840], [980, 800], [635, 420], [635, 300], [710, 330], [710, 290], [630, 130], [620, 0]], BLUE, 4)
  tag(c, f.armed ? 'LIVE' : 'SAFE', 130, 90, f.armed ? GREEN : YELLOW)
  text(c, f.mode === 'ground' ? 'A/S' : 'A/A', 40, 180, 38, PALE)
  text(c, 'SEL', 40, 870, 34, PALE)
  text(c, f.weapon ? named(f.weapon.name) : '--', 120, 870, 34, GREEN)
  for (const one of f.loads) {
    const at = STATIONS[one.station]
    if (!at) continue
    if (!one.name || one.count < 1) {
      if (one.fixture) lines(c, [[at[0] - 9, at[1] + 30], [at[0] + 9, at[1] + 30]], GREY, 4)
      continue
    }
    const chosen = f.weapon?.name === one.name, next = chosen && f.weapon?.station === one.station
    round(c, at[0], at[1], one.name, one.name.startsWith('tank') ? YELLOW : one.name === 'scalp' ? VIOLET : chosen ? GREEN : PALE)
    if (next) box(c, at[0] - 38, at[1] - 125, 76, 252, GREEN, 3)
    const letters = { 'mica-infrared': 'IR', 'mica-radar': 'EM', meteor: 'MET', hammer: 'AASM', scalp: 'SCP' }[one.name]
    if (letters) text(c, one.count > 1 ? `${one.count} ${letters}` : letters, at[0], at[1] + 150, 28, PALE, 'center')
    if (one.jammed) text(c, 'HUNG', at[0], at[1] + 182, 28, RED, 'center') // its rack jammed: ours, since no public source shows how the page marks it
  }
  const gun = f.weapon?.name === 'gun' ? GREEN : PALE // it stands in the right wing's root
  lines(c, [[770, 60], [786, 78], [786, 132], [754, 132], [754, 78]], gun, 4, true)
  text(c, String(f.gun), 770, 166, 38, f.gun ? gun : RED, 'center')
}

function radar(c: Canvas, f: Flight): void {
  const s = f.scan, degrees = (radians: number) => String(Math.round(radians / D))
  for (const line of [[[10, 60], [990, 60]], [[10, 300], [770, 300]], [[770, 60], [770, 800]], [[10, 890], [990, 890]], [[560, 60], [560, 300]], [[665, 60], [665, 300]], [[770, 800], [990, 800]]]) lines(c, line, BLUE, 3)
  tag(c, 'AIR', 90, 130, GREEN, s?.mode !== 'ground')
  text(c, s?.mode === 'close' ? 'CLOSE' : s?.mode === 'track' ? 'TWS' : s?.mode === 'single' ? 'TRACK' : 'AUTO', 200, 130, 38, PALE)
  text(c, 'MEAN', 400, 130, 36, YELLOW)
  text(c, 'WIDTH', 400, 250, 36, YELLOW)
  text(c, 'BARS', 20, 250, 36, PALE)
  text(c, s ? String(s.bars) : '--', 200, 250, 38, VIOLET)
  text(c, 'ELEV', 612, 180, 30, YELLOW, 'center')
  text(c, 'AZIM', 717, 180, 30, YELLOW, 'center')
  if (s) for (const [value, x, y] of [[degrees(s.elevation), 612, 120], [degrees(s.middle), 717, 120], [String(Math.round(s.bars * 2.2)), 612, 245], [degrees(s.half), 717, 245]] as const) text(c, value, x, y, 38, VIOLET, 'center')
  tag(c, s?.on ? 'ON' : 'STBY', 880, 145, s?.on ? GREEN : ORANGE, true)
  tag(c, 'SURFACE', 140, 370, GREEN, s?.mode === 'ground')
  text(c, 'RANGE', 40, 480, 36, PALE)
  text(c, s ? `${Math.round(s.range * MILES)} NM` : '--', 240, 480, 38, VIOLET)
  text(c, 'TARGETS', 40, 550, 36, PALE)
  text(c, String(f.contacts.filter((one) => one.source === 'radar').length), 240, 550, 38, VIOLET)
  text(c, 'CNL', 800, 480, 36, YELLOW)
  text(c, '0', 940, 480, 38, YELLOW)
  text(c, f.radar === null ? 'RA OFF' : 'RA ON', 880, 845, 36, PALE, 'center')
  tag(c, 'RDR', 90, 940, YELLOW)
  text(c, 'IFF', 400, 940, 36, CYAN)
  text(c, f.code, 480, 940, 36, CYAN)
}

function emission(c: Canvas, f: Flight): void {
  const quiet = !f.scan?.on && !f.countermeasures.jamming
  box(c, 10, 90, 380, 110, BLUE, 3)
  text(c, 'ALL', 40, 145, 38, PALE)
  box(c, 500, 90, 480, 110, BLUE, 3)
  for (const [k, words] of ['SIL', 'RED', 'FREE'].entries()) {
    const on = k === (quiet ? 0 : f.scan?.on && f.countermeasures.jamming ? 2 : 1)
    if (on) tag(c, words, 590 + k * 150, 145, k ? GREEN : ORANGE, true)
    else text(c, words, 590 + k * 150, 145, 38, PALE, 'center')
  }
  const rows: [string, string, string, boolean][] = [
    ['A/A', 'RDR', f.scan?.on ? 'ON' : 'OFF', Boolean(f.scan?.on)], ['EW', 'JAM', f.countermeasures.jamming ? 'ON' : 'OFF', f.countermeasures.jamming],
    ['A/S', 'RA', f.radar === null ? 'OFF' : 'ON', f.radar !== null], ['COM', 'L16', f.contacts.some((one) => one.source === 'link') ? 'ON' : 'RX', true], ['NAV', 'IFF', f.code, true],
  ]
  rows.forEach(([group, what, state, on], k) => {
    const y = 275 + k * 120
    text(c, group, 110, y, 38, k > 3 ? YELLOW : PALE, 'center')
    box(c, 230, y - 55, 750, 110, BLUE, 3)
    text(c, what, 260, y, 38, PALE)
    tag(c, state, 850, y, on ? GREEN : GREY)
  })
}

function warfare(c: Canvas, f: Flight): void {
  const x = 510, y = 480, turn = (radians: number, r: number) => [x + r * Math.sin(radians - f.heading), y - r * Math.cos(radians - f.heading)]
  ring(c, x, y, 400, PALE, 4)
  ring(c, x, y, 320, PALE, 4)
  for (let k = 0; k < 12; k++) {
    const a = k * 30 * D + f.variation, [u, v] = turn(a, 320)
    if (k % 3) lines(c, [turn(a, 320), turn(a, 300)], PALE, 4)
    else {
      filled(c, [[u - 22, v - 22], [u + 22, v - 22], [u + 22, v + 22], [u - 22, v + 22]], DARK)
      text(c, 'NESW'[k / 3], u, v, 40, PALE, 'center')
    }
  }
  lines(c, [[x, y - 22], [x + 14, y + 18], [x - 14, y + 18]], GREEN, 3, true)
  for (const one of f.threats) {
    const r = one.level === 'launch' ? 110 : one.level === 'lock' ? 190 : 265, u = x + r * Math.sin(one.bearing), v = y - r * Math.cos(one.bearing), colour = one.level === 'search' ? YELLOW : RED
    if (one.level === 'launch' && f.time % 0.4 > 0.25) continue
    text(c, one.letters, u, v, 40, colour, 'center')
    if (one.airborne || one.level !== 'search') lines(c, [[u, v - 46], [u + 56, v], [u, v + 46], [u - 56, v]], colour, 4, true)
    if (one.level === 'launch') ring(c, u, v, 62, RED, 4)
  }
  text(c, 'SPECTRA', 20, 50, 38, YELLOW)
  text(c, 'AUTO', 20, 94, 38, YELLOW)
  tag(c, String(f.threats.length), 930, 60, f.threats.length ? RED : GREEN)
  text(c, `EM ${f.countermeasures.chaff}`, 20, 880, 38, f.countermeasures.chaff < 10 ? ORANGE : GREEN)
  text(c, `IR ${f.countermeasures.flares}`, 20, 926, 38, f.countermeasures.flares < 10 ? ORANGE : GREEN)
  if (f.countermeasures.jamming) tag(c, 'JAM', 900, 910, ORANGE, true)
}

function plan(c: Canvas, f: Flight): void {
  text(c, 'FLIGHT PLAN', 500, 50, 42, PALE, 'center')
  for (const [words, x] of [['WPT', 30], ['NAME', 150], ['BRG', 560], ['NM', 760], ['FL', 960]] as const) text(c, words, x, 115, 30, GREY, x > 500 ? 'right' : 'left')
  lines(c, [[10, 140], [990, 140]], BLUE, 3)
  f.route.slice(0, 9).forEach((one, k) => {
    const y = 190 + k * 82, on = one.number === f.steer?.number, colour = on ? GREEN : PALE
    if (on) box(c, 14, y - 36, 972, 72, GREEN, 3)
    text(c, digits(one.number, 3), 30, y, 38, colour)
    text(c, one.name.toUpperCase().slice(0, 14), 150, y, 38, colour)
    text(c, compass(Math.atan2(one.east, one.north), f), 620, y, 38, colour, 'right')
    text(c, miles(Math.hypot(one.north, one.east)), 790, y, 38, colour, 'right')
    text(c, one.altitude === null ? '---' : digits((one.altitude * FEET) / 100, 3), 970, y, 38, colour, 'right')
  })
}

function faults(c: Canvas, own: Own, f: Flight): void {
  text(c, 'FAULTS', 30, 60, 42, PALE)
  tag(c, 'ACK', 890, 62, GREEN)
  lines(c, [[10, 115], [990, 115]], CYAN, 3)
  if (!f.cautions.length) return text(c, 'NO FAULT', 500, 480, 44, GREEN, 'center')
  const order = { warning: 0, caution: 1, advisory: 2 }
  ;[...f.cautions].sort((a, b) => order[a.level] - order[b.level]).slice(0, 20).forEach((one, k) => {
    const x = 40 + Math.floor(k / 10) * 490, y = 170 + (k % 10) * 78, colour = [RED, YELLOW, GREEN][order[one.level]]
    if (!own.read.includes(one.name) && order[one.level] < 2) filled(c, [[x - 20, y - 24], [x - 8, y - 24], [x - 8, y + 24], [x - 20, y + 24]], colour)
    text(c, CAUTIONS[one.name], x, y, 40, colour)
  })
}

// ---- the small screens ----

const UNITS: Partial<Record<Entry | 'waypoint', string>> = { radio_one: 'COM 1 MHZ', radio_two: 'COM 2 MHZ', code: 'IFF 3/A', waypoint: 'WPT', altitude: 'ALT FT', heading: 'HDG', speed: 'KT' }

function pad(c: Canvas, own: Own, f: Flight): void {
  if (own.pad) {
    text(c, UNITS[own.pad.what] ?? '', 14, 32, 34, PALE)
    text(c, own.pad.digits || '-', 486, 74, 54, own.pad.wrong ? RED : GREEN, 'right')
  } else {
    lines(c, [[0, 335], [500, 335]], PALE, 4)
    text(c, 'T', 60, 380, 48, PALE, 'center')
    text(c, clock(f.clock), 480, 380, 48, PALE, 'right')
  }
  for (const one of keys(own, f, 'keys')) {
    box(c, one.x, one.y, one.w, one.h, PALE, 4)
    if (one.on) filled(c, [[one.x + 4, one.y + 4], [one.x + one.w - 4, one.y + 4], [one.x + one.w - 4, one.y + one.h - 4], [one.x + 4, one.y + one.h - 4]], GREEN)
    text(c, one.words ?? '', one.x + one.w / 2, one.y + one.h / 2, 50, one.on ? DARK : PALE, 'center')
  }
}

// autopilot is what the jet holds for the pilot: a hexagon for the height, a long one for
// the heading, a round one for the speed, each filled while it holds, and what to hold.
function autopilot(c: Canvas, f: Flight): void {
  const a = f.autopilot, height = a.on && a.altitude !== null, heading = a.on && a.heading !== null
  const shape = (points: number[][], on: boolean, words: string, x: number, y: number) => {
    if (on) filled(c, points, GREEN)
    else lines(c, points, GREEN, 4, true)
    text(c, words, x, y, 48, on ? DARK : GREEN, 'center')
  }
  shape([[98, 20], [181, 78], [181, 202], [98, 260], [15, 202], [15, 78]], height, 'ALT', 98, 140)
  shape([[215, 10], [415, 10], [445, 60], [415, 112], [215, 112], [185, 60]], heading, 'HDG', 315, 61)
  shape(Array.from({ length: 28 }, (_, k) => [265 + 68 * Math.cos((k * Math.PI) / 14), 187 + 68 * Math.sin((k * Math.PI) / 14)]), a.throttle, 'KT', 265, 187)
  if (a.on && !height && !heading) tag(c, 'AP', 410, 190, GREEN, true, 44)
  for (const [k, words] of ['ALT', 'HDG', 'KT', 'WPT'].entries()) {
    box(c, 20 + k * 118, 272, 112, 58, PALE, 3)
    text(c, words, 76 + k * 118, 301, 32, PALE, 'center')
    box(c, 20 + k * 118, 336, 112, 76, [GREEN, RED, BLUE, YELLOW][k], 5)
  }
  const value = [a.altitude === null ? '---' : digits((a.altitude * FEET) / 100, 3), compass(f.selected.heading, f), a.speed === null ? '---' : digits(a.speed * KNOTS, 3), f.steer ? digits(f.steer.number, 3) : '---']
  value.forEach((words, k) => text(c, words, 76 + k * 118, 375, 44, PALE, 'center'))
}

function standby(c: Canvas, f: Flight): void {
  const x = 250, y = 225, r = 200, step = 6.2 // dots a degree
  c.save()
  c.beginPath()
  c.arc(x, y, r, 0, 2 * Math.PI)
  c.clip()
  c.translate(x, y)
  c.rotate(-f.roll)
  const foot = within((f.pitch / D) * step, -r * 0.92, r * 0.92)
  c.fillStyle = '#4db4dc'
  c.fillRect(-r * 1.5, -r * 1.5, r * 3, r * 1.5 + foot)
  c.fillStyle = '#efb264'
  c.fillRect(-r * 1.5, foot, r * 3, r * 3)
  lines(c, [[-r * 1.5, foot], [r * 1.5, foot]], '#ffffff', 5)
  for (let k = -9; k <= 9; k++) {
    const v = ((f.pitch / D) - k * 10) * step
    if (!k || Math.abs(v) > r - 40) continue
    lines(c, [[-55, v], [55, v]], '#ffffff', 4)
    text(c, String(Math.abs(k * 10)), 68, v, 26, '#ffffff')
  }
  c.restore()
  for (const a of [0, 30, 60, 90, -30, -60, -90]) { const s = Math.sin(a * D), q = Math.cos(a * D); lines(c, [[x + (r + 2) * s, y + (r + 2) * q], [x + (r - (a ? 16 : 26)) * s, y + (r - (a ? 16 : 26)) * q]], '#ffffff', 5) }
  lines(c, [[x - 90, y], [x - 35, y], [x - 20, y + 16]], DARK, 9)
  lines(c, [[x + 90, y], [x + 35, y], [x + 20, y + 16]], DARK, 9)
  filled(c, [[x - 6, y - 6], [x + 6, y - 6], [x + 6, y + 6], [x - 6, y + 6]], DARK)
  const feet = Math.max(0, f.altitude * FEET), now = turned(f.heading - f.variation)
  filled(c, [[0, 0], [500, 0], [500, 52], [0, 52]], '#0b120d')
  text(c, String(Math.round(Math.max(0, f.airspeed) * KNOTS)), 10, 27, 46, GREEN)
  for (let k = Math.ceil((now - 16) / 10); k * 10 <= now + 16; k++) text(c, digits(((k % 36) + 36) % 36, 2), 235 + (k * 10 - now) * 4.6, 27, 34, '#c9a35c', 'center')
  text(c, String(Math.floor(feet / 100)), 440, 27, 46, GREEN, 'right')
  text(c, digits(Math.floor(feet / 10) * 10 % 100, 2), 490, 32, 32, GREEN, 'right')
  text(c, f.mach.toFixed(2), 10, 396, 36, GREEN) // i18n-format-ok: the jet's own display
  text(c, String(Math.round(f.pressure)), 490, 396, 36, GREEN, 'right')
}

function supply(c: Canvas, f: Flight): void {
  const { inside, capacity, outside, flow, bingo, joker } = f.fuel, total = inside + outside, colour = total <= bingo ? RED : total <= joker ? YELLOW : CYAN
  const feeder = within(inside / 2, 0, 520) // each engine's own tank, the last to empty (guessed)
  text(c, 'FEEDERS', 250, 34, 36, PALE, 'center')
  for (const [k, x] of [20, 444].entries()) {
    text(c, String(Math.round(feeder)), k ? 490 : 10, 34, 34, GREEN, k ? 'right' : 'left')
    box(c, x, 64, 36, 230, GREEN, 4)
    const v = 294 - 230 * (feeder / 520)
    filled(c, [[x, v], [x + 36, v], [x + 36, 294], [x, 294]], feeder < 250 ? RED : GREEN)
  }
  text(c, 'TOTAL', 250, 86, 36, PALE, 'center')
  text(c, String(Math.round(total)), 250, 138, 46, colour, 'center')
  text(c, 'FUEL FLOW', 250, 200, 36, PALE, 'center')
  text(c, String(Math.round(flow * 60)), 250, 250, 46, CYAN, 'center')
  if (capacity > 0 && f.fuel.dump) tag(c, 'DUMP', 250, 292, ORANGE, true, 28)
  lines(c, [[10, 320], [490, 320]], PALE, 4)
  text(c, 'N2', 250, 372, 38, PALE, 'center')
  f.engines.slice(0, 2).forEach((one, k) => text(c, String(Math.round(one.speed * 100)), k ? 400 : 100, 372, 66, GREEN, 'center'))
}

// draw puts a screen's whole picture on its sheet.
export function draw(c: Canvas, own: Own, f: Flight, screen: Screen): void {
  const { width, height } = SIZE[screen]
  c.fillStyle = screen === 'hold' || screen === 'keys' ? '#1a2019' : DARK // the two are lit from behind
  c.fillRect(0, 0, width, height)
  c.lineJoin = 'round'
  if (screen === 'level') return tactical(c, own, f)
  if (screen === 'keys') return pad(c, own, f)
  if (screen === 'hold') return autopilot(c, f)
  if (screen === 'standby') return standby(c, f)
  if (screen === 'fuel') return supply(c, f)
  if (own.menu !== screen) {
    const pages: Record<Page, () => void> = {
      NAV: () => navigation(c, f), WPNS: () => stores(c, f), RDR: () => radar(c, f), EW: () => warfare(c, f), EMC: () => emission(c, f), FPL: () => plan(c, f), ENG: () => engines(c, f), FUEL: () => fuel(c, f), MISC: () => systems(c, f), WARN: () => faults(c, own, f),
    }
    pages[own.page[screen]]()
  }
  for (const one of keys(own, f, screen)) {
    if (!one.words) continue
    if (own.menu === screen) box(c, one.x, one.y, one.w, one.h, one.on ? GREEN : BLUE, 4)
    text(c, one.words, one.x + one.w / 2, one.y + one.h / 2, 38, one.on ? GREEN : PALE, 'center')
  }
}
