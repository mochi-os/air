// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the F-22A's displays show (claude/plans/air-f22.md, Cockpit): the situation on
// the primary one in the middle, three secondary ones round it that take a page each,
// two up front for the cautions, the radios and the standby instruments, and the
// integrated control panel's six windows.
//
// The tactical pages and the stores' follow a photo of a real one lit (the museum's jet,
// tools/f22/references, commons-lockheed-martin-f-22a-raptor-cockpit): black grounds, dark
// blue rings with the heading boxed over them, the radar's reach outlined in white,
// numbered wingmen, green friends and red foes, a cursor with the heights the beam covers
// there, the steering circle and the shot's reach, and the jet in section with what hangs
// in its bays. The flight controls' page is a slide of the real one (mit-slides, page 3),
// as are the standby horizon's colours and the lower display's systems. A key's legend
// stands in a white box where it is on and plain green where it is not, as on both. Twelve
// cautions at a time, the yellow squares and pentagons, and the checklist a key brings to
// the port display are the published account's (gs-cockpit). The other pages, the
// checklists' steps and what most keys do are guessed.
//
// Pure: the game says how the jet stands and gives a context for each display; legends
// says what each key beside it asks of the jet.

import { box, lines, text } from './panorama'
import { named } from './raptor-hud'
import type { Canvas, Caution, Contact, Entry, Flight, Kind } from './station'

const D = Math.PI / 180
const FEET = 1 / 0.3048, KNOTS = 1 / 0.514444, MILES = 1 / 1852, POUNDS = 1 / 0.45359237, INCHES = 1 / 33.8639, PSI = 1 / 6.894757

export type Screen = 'centre' | 'left' | 'right' | 'lower' | 'front_left' | 'front_right'
export type Side = 'left' | 'right' | 'lower'
// SIZE is each display's dots, by its glass: 8 in square, 6.25 in square, 4 by 3 in.
export const SIZE: Record<Screen, { width: number; height: number }> = {
  centre: { width: 1000, height: 1000 }, left: { width: 800, height: 800 }, right: { width: 800, height: 800 }, lower: { width: 800, height: 800 },
  front_left: { width: 640, height: 480 }, front_right: { width: 640, height: 480 },
}
export const WINDOW = { width: 420, height: 64 } // one of the control panel's
export const READOUT = { width: 240, height: 74 } // the auxiliary radio's

export const PAGES = ['ATK', 'DEF', 'SMS', 'ENG', 'FUEL', 'FCS', 'SYS', 'CHKL'] as const
export type Page = (typeof PAGES)[number]
export const GROUPS = ['menu', 'radio_first', 'radio_second', 'navigation', 'steerpoint', 'altitude', 'head_up', 'autopilot', 'identify', 'other'] as const
export type Group = (typeof GROUPS)[number] // what the control panel's keys along its top bring up

// The surfaces the flight controls' page can show, each with a key of its own.
export type Surface = 'aileron' | 'flaperon' | 'tailplane' | 'nozzle' | 'leading'

// Own is what the pilot has made of them.
export interface Own {
  page: Record<Side, Page | null> // null: the lower one's own choice, the systems on the ground and the stores in the air
  menu: Side | null // the display whose list of pages is open
  route: boolean // the way ahead drawn on the primary display
  surfaces: Record<Surface, boolean> // those the flight controls' page shows
  range: number // m across the rings, while there is no radar to follow
  pick: number // the caution the box stands on
  group: Group
  entry: { what: Entry | 'waypoint'; digits: string; wrong: boolean } | null // what is being typed
}
export const fresh = (): Own => ({ page: { left: 'DEF', right: 'ATK', lower: null }, menu: null, route: true, surfaces: { aileron: true, flaperon: false, tailplane: true, nozzle: true, leading: true }, range: 40 / MILES, pick: 0, group: 'menu', entry: null })
export const paged = (own: Own, f: Flight, side: Side): Page => own.page[side] ?? (f.grounded || f.gear > 0.5 ? 'SYS' : 'SMS')

const BLACK = '#050506'
const RING = '#4048dc', ROUTE = '#e24ccd', PALE = '#d5e2ea', CYAN = '#62f0f4', GREEN = '#3fe070', YELLOW = '#f2df4e', RED = '#ff3a40', GREY = '#74808c', WHITE = '#ffffff'
export const COLOUR: Record<Kind, string> = { friend: GREEN, unknown: YELLOW, hostile: RED }
const LEVEL = { warning: RED, caution: YELLOW, advisory: CYAN } as const

export const CAUTIONS: Record<Caution, string> = {
  engine_fire_left: 'L ENG FIRE', engine_fire_right: 'R ENG FIRE', fuel_fire: 'FUEL FIRE', flameout_left: 'L ENG FAIL', flameout_right: 'R ENG FAIL', engine_left: 'L ENGINE', engine_right: 'R ENGINE',
  generator_left: 'L GEN', generator_right: 'R GEN', generators: 'ALL GENS', battery: 'BATTERY', bleed_left: 'L BLEED', bleed_right: 'R BLEED', accumulator_auxiliary: 'APU ACCUM', accumulator_brake: 'BRAKE ACCUM',
  fuel_low: 'FUEL LOW', fuel_bingo: 'BINGO', fuel_home: 'FUEL HOME', fuel_leak: 'FUEL LEAK', flight_controls: 'FLT CONTROLS', mechanical: 'FLCS DEGRADE', structure: 'OVER G', gear_nose: 'NOSE GEAR', gear_left: 'L GEAR', gear_right: 'R GEAR',
  wing_unlocked: 'WING', canopy: 'CANOPY', probe: 'AR DOOR', brake_parking: 'PARK BRAKE', antiskid: 'ANTISKID', seat: 'SEAT NOT ARMED', autopilot: 'AUTOPILOT', computer_one: 'CIP 1', computer_two: 'CIP 2',
  inertial: 'INS', position: 'NAV POSITION', satellite: 'GPS', identification: 'IFF', helmet: 'HELMET', countermeasures: 'CMD EMPTY', lift: 'LIFT FAN', // another jet's, never given here
}

// STEPS are the checklists, by what is wrong: this game's own ways of dealing with each.
const fire = (side: string) => [`${side} THROTTLE - IDLE`, `${side} ENGINE - CUTOFF`, 'IF FIRE PERSISTS - EJECT', 'LAND AS SOON AS POSSIBLE']
const dead = (side: string) => [`${side} THROTTLE - OFF`, 'AIRSPEED - ABOVE 250', 'APU - START', `${side} THROTTLE - IDLE`, 'NO RELIGHT: LAND ON ONE ENGINE']
const leg = ['AIRSPEED - BELOW 250', 'GEAR HANDLE - UP, THEN DOWN', 'STILL UNSAFE: EMER LDG GEAR - PULL', 'CHECK THREE GREEN']
const drained = ['BINGO HEADING - TAKE UP', 'THROTTLES - CRUISE', 'TANKER OR NEAREST FIELD']
const mission = ['EXPECT FEWER DISPLAYS', 'WEAPONS - CHECK', 'LAND WHEN PRACTICAL']
export const STEPS: Record<Caution, string[]> = {
  engine_fire_left: fire('L'), engine_fire_right: fire('R'), fuel_fire: ['THROTTLES - LEAST NEEDED', 'FUEL DUMP - OFF', 'IF FIRE PERSISTS - EJECT'], flameout_left: dead('L'), flameout_right: dead('R'),
  engine_left: ['L THROTTLE - REDUCE', 'ENG PAGE - CHECK', 'TEMP OR OIL BEYOND LIMITS: CUTOFF'], engine_right: ['R THROTTLE - REDUCE', 'ENG PAGE - CHECK', 'TEMP OR OIL BEYOND LIMITS: CUTOFF'],
  generator_left: ['GEN L - OFF, THEN ON', 'NO RESET: LAND WHEN PRACTICAL'], generator_right: ['GEN R - OFF, THEN ON', 'NO RESET: LAND WHEN PRACTICAL'], generators: ['GEN L AND R - OFF, THEN ON', 'APU - START', 'BATTERY LASTS MINUTES: LAND'], battery: ['BATTERY - CHECK ON', 'LAND WHEN PRACTICAL'],
  bleed_left: ['BLEED AIR - OFF', 'CABIN ALTITUDE - WATCH'], bleed_right: ['BLEED AIR - OFF', 'CABIN ALTITUDE - WATCH'], accumulator_auxiliary: ['APU START MAY FAIL', 'KEEP AN ENGINE RUNNING'], accumulator_brake: ['EMER BRAKE MAY FAIL', 'LONGEST RUNWAY - USE'],
  fuel_low: drained, fuel_bingo: drained, fuel_home: drained, fuel_leak: ['FUEL PAGE - WATCH', 'REHEAT - AVOID', 'NEAREST FIELD'], flight_controls: ['FCS PAGE - CHECK', 'MANOEUVRE GENTLY', 'STRAIGHT-IN APPROACH'], mechanical: ['AIRSPEED - 250 TO 350', 'MANOEUVRE GENTLY', 'STRAIGHT-IN APPROACH'],
  structure: ['G - KEEP UNDER 4', 'FCS PAGE - CHECK', 'LAND WHEN PRACTICAL'], gear_nose: leg, gear_left: leg, gear_right: leg, wing_unlocked: ['LAND'], canopy: ['CANOPY SWITCH - DOWN', 'AIRSPEED - BELOW 200 UNTIL LOCKED'], probe: ['AR DOOR - CLOSE'],
  brake_parking: ['PARK BRAKE - OFF BEFORE POWER'], antiskid: ['BRAKES - LIGHTLY', 'LONGEST RUNWAY - USE'], seat: ['EJECTION HANDLE - ARM BEFORE TAKEOFF'], autopilot: ['STICK - TAKE', 'A/P - ENGAGE AGAIN'], computer_one: mission, computer_two: mission,
  inertial: ['HUD - CROSS-CHECK STANDBY', 'NAV PAGE - UPDATE'], position: ['STEERPOINT - CHECK BY EYE OR TACAN'], satellite: ['INS CARRIES ON', 'POSITION - CROSS-CHECK'], identification: ['IFF - CODE AGAIN', 'TELL CONTROL'], helmet: ['HUD - USE'], countermeasures: ['BREAK LINE OF SIGHT', 'LEAVE THREAT AREA'], lift: ['LAND'],
}

// ---- figures ----

const digits = (value: number, width: number) => String(Math.max(0, Math.round(value))).padStart(width, '0')
const turned = (radians: number) => ((radians / D) % 360 + 360) % 360
const within = (value: number, low: number, high: number) => Math.max(low, Math.min(high, value))
const miles = (metres: number) => { const m = metres * MILES; return m < 10 ? m.toFixed(1) : String(Math.round(m)) } // i18n-format-ok: the jet's own display
const compass = (radians: number, f: Flight) => digits(Math.round(turned(radians - f.variation)) % 360, 3)
const minutes = (seconds: number | null) => (seconds === null || seconds > 35999 ? '--:--' : `${Math.floor(seconds / 60)}:${digits(Math.floor(seconds % 60), 2)}`)
const pounds = (kilograms: number) => String(Math.round((kilograms * POUNDS) / 100) * 100)

const ring = (c: Canvas, x: number, y: number, r: number, colour: string, width = 3, from = 0, to = 2 * Math.PI) => {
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
const block = (c: Canvas, x: number, y: number, w: number, h: number, colour: string) => { c.fillStyle = colour; c.fillRect(x, y, w, h) }
// moved draws with the place and the turn given, clockwise, and leaves the canvas as it was.
const moved = (c: Canvas, x: number, y: number, turn: number, draw: () => void) => {
  c.save()
  c.translate(x, y)
  c.rotate(turn)
  draw()
  c.restore()
}
// clipped draws inside a box alone.
const clipped = (c: Canvas, x: number, y: number, w: number, h: number, draw: () => void) => {
  c.save()
  c.beginPath()
  c.rect(x, y, w, h)
  c.clip()
  draw()
  c.restore()
}

// JET is the F-22 from above, its nose up, in halves of its length.
const HALF = [[0, -1], [0.08, -0.72], [0.17, -0.42], [0.2, -0.22], [0.7, 0.28], [0.7, 0.42], [0.3, 0.42], [0.42, 0.66], [0.42, 0.8], [0.2, 0.92], [0.14, 0.78], [0, 0.78]]
const JET = [...HALF, ...HALF.slice(1, -1).reverse().map(([x, y]) => [-x, y])]
const jet = (c: Canvas, x: number, y: number, size: number, turn: number, colour: string, solid = true) =>
  moved(c, x, y, turn, () => { const shape = JET.map(([a, b]) => [a * size, b * size]); if (solid) filled(c, shape, colour); else lines(c, shape, colour, 3, true) })

// ---- the keys beside each display ----

// Legend is what a key beside a glass is for: the words by it, a second line of them, what
// it asks of the jet, and whether that is so now, which boxes them.
export interface Legend { words: string; under?: string; ask: string; on?: boolean }
export type Edge = 'top' | 'right' | 'bottom' | 'left'
export type Legends = Partial<Record<`${Edge}_${number}`, Legend>>

// PLACE is where each key stands along its edge, a share of the glass from its port or
// upper end (tools/f22/cockpit/front.py).
const even = (first: number, step: number) => [0, 1, 2, 3, 4].map((k) => first + step * k)
const SPREAD = even(0.186, 0.157)
export const PLACE: Record<Screen, Record<Edge, number[]>> = {
  centre: { top: even(0.193, 0.154), bottom: even(0.193, 0.154), left: even(0.278, 0.154), right: even(0.278, 0.154) },
  left: { top: SPREAD, bottom: SPREAD, left: even(0.274, 0.157), right: even(0.274, 0.157) },
  right: { top: SPREAD, bottom: SPREAD, left: even(0.274, 0.157), right: even(0.274, 0.157) },
  lower: { top: SPREAD, bottom: SPREAD, left: even(0.285, 0.157), right: even(0.285, 0.157) },
  front_left: { top: [], bottom: [0.175, 0.42, 0.665], left: [], right: [] },
  front_right: { top: [], bottom: [0.335, 0.58, 0.825], left: [], right: [] },
}

const armed = (f: Flight): Legend => ({ words: f.armed ? 'ARM' : 'SAFE', ask: 'arm', on: f.armed })
export function legends(own: Own, f: Flight, screen: Screen): Legends {
  if (screen === 'front_left') return { bottom_1: { words: 'CHKL', ask: 'checklist' }, bottom_2: { words: 'NEXT', ask: 'pick' }, bottom_3: { words: 'ACK', ask: 'acknowledge', on: f.caution } }
  if (screen === 'front_right') return { bottom_1: { words: 'LOW', ask: 'pressure:-1' }, bottom_2: { words: 'STD', ask: 'pressure:0' }, bottom_3: { words: 'HIGH', ask: 'pressure:1' } }
  if (screen === 'centre')
    return {
      top_1: { words: 'NAV', ask: 'mode:navigation', on: f.mode === 'navigation' }, top_2: { words: 'A/A', ask: 'mode:air', on: f.mode === 'missile' || f.mode === 'gun' },
      ...(f.scan && { top_4: { words: f.scan.on ? 'RDR' : 'SIL', ask: 'radar', on: f.scan.on } }), top_5: { words: 'RTE', ask: 'route', on: own.route },
      right_1: { words: 'RNG+', ask: 'range:1' }, right_2: { words: 'RNG-', ask: 'range:-1' }, right_4: { words: 'NEXT', ask: 'target:1' }, right_5: { words: 'DROP', ask: 'target:0' },
      left_1: { words: 'STP+', ask: 'step:1' }, left_2: { words: 'STP-', ask: 'step:-1' }, left_4: { words: 'HDG', ask: 'hold:select', on: f.autopilot.on && f.autopilot.heading !== null }, left_5: { words: 'ALT', ask: 'hold:barometric', on: f.autopilot.on && f.autopilot.altitude !== null },
    }
  const page = paged(own, f, screen)
  if (own.menu === screen) return { top_1: { words: 'MENU', ask: `menu:${screen}`, on: true }, ...Object.fromEntries(PAGES.map((one, k) => [`${k < 4 ? 'left' : 'right'}_${2 + (k % 4)}`, { words: one, ask: `page:${screen}:${one}`, on: one === page }])) }
  const list: Legends = { top_1: { words: 'MENU', ask: `menu:${screen}` } }
  for (const [k, one] of (['ATK', 'DEF', 'SMS', 'SYS', 'FCS'] as const).entries()) list[`bottom_${k + 1}`] = { words: one, ask: `page:${screen}:${one}`, on: one === page }
  if (page === 'ATK') {
    if (f.scan) Object.assign(list, { top_2: { words: SCANNED[f.scan.mode], ask: 'scan' }, top_3: { words: `${f.scan.bars}B`, ask: 'bars' }, top_4: { words: String(Math.round((2 * f.scan.half) / D)), ask: 'width' } })
    list.top_5 = armed(f)
  } else if (page === 'DEF') Object.assign(list, { top_2: { words: 'ECM', ask: 'jammer', on: f.countermeasures.jamming }, top_5: { words: 'CMD', ask: 'dispense' } })
  else if (page === 'SMS') {
    const kinds = [...new Set(f.loads.filter((one) => one.count > 0 && one.name && one.name !== 'tank').map((one) => one.name))].slice(0, 3)
    kinds.forEach((one, k) => (list[`left_${k + 2}`] = { words: named(one).replace('AIM-', ''), ask: `weapon:${one}`, on: f.weapon?.name === one && f.mode === 'missile' }))
    list.left_5 = { words: 'GUN', ask: 'weapon:gun', on: f.mode === 'gun' }
    if (f.loads.some((one) => one.name === 'tank' && one.count > 0)) list.right_5 = { words: 'JETT', ask: 'jettison' }
    list.top_5 = armed(f)
  } else if (page === 'FCS') {
    const { aileron, flaperon, tailplane, nozzle, leading } = own.surfaces
    Object.assign(list, { left_2: { words: 'ALRN', ask: 'surface:aileron', on: aileron }, left_3: { words: 'FLPN', ask: 'surface:flaperon', on: flaperon }, left_4: { words: 'HORZ', ask: 'surface:tailplane', on: tailplane } })
    Object.assign(list, { right_2: { words: 'NOZL', ask: 'surface:nozzle', on: nozzle }, right_3: { words: 'LE', under: 'FLAPS', ask: 'surface:leading', on: leading } })
  } else if (page === 'CHKL') Object.assign(list, { right_2: { words: 'UP', ask: 'pick:-1' }, right_3: { words: 'DOWN', ask: 'pick' } })
  return list
}
export const SCANNED = { search: 'SRCH', track: 'TWS', single: 'STT', close: 'ACM', ground: 'GND' } as const

function labels(c: Canvas, own: Own, f: Flight, screen: Screen): void {
  const { width, height } = SIZE[screen], size = screen === 'centre' ? 27 : screen.startsWith('front') ? 30 : 25
  for (const [key, one] of Object.entries(legends(own, f, screen)) as [string, Legend][]) {
    const [edge, number] = key.split('_') as [Edge, string], at = PLACE[screen][edge][Number(number) - 1], wide = Math.max(one.words.length, one.under?.length ?? 0) * size * 0.62 + 12, tall = size * (one.under ? 2.4 : 1.3)
    const x = edge === 'left' ? 6 + wide / 2 : edge === 'right' ? width - 6 - wide / 2 : at * width, y = edge === 'top' ? 5 + tall / 2 : edge === 'bottom' ? height - 5 - tall / 2 : at * height
    block(c, x - wide / 2, y - tall / 2, wide, tall, BLACK)
    if (one.on) box(c, x - wide / 2, y - tall / 2, wide, tall, WHITE, 2.5)
    text(c, one.words, x, y + 1 - (one.under ? size * 0.55 : 0), size, one.on ? WHITE : GREEN, 'center')
    if (one.under) text(c, one.under, x, y + 1 + size * 0.55, size, one.on ? WHITE : GREEN, 'center')
  }
}

// ---- the plan: rings with the jet in them ----

interface Plan { x: number; y: number; radius: number }
export const PLAN: Record<'centre' | 'ATK' | 'DEF', Plan> = { centre: { x: 500, y: 690, radius: 540 }, ATK: { x: 400, y: 610, radius: 480 }, DEF: { x: 400, y: 440, radius: 310 } }
const span = (own: Own, f: Flight) => f.scan?.range || own.range
export const placed = (own: Own, f: Flight, plan: Plan, north: number, east: number) => {
  const r = (Math.hypot(north, east) / span(own, f)) * plan.radius, off = Math.atan2(east, north) - f.heading
  return { x: plan.x + r * Math.sin(off), y: plan.y - r * Math.cos(off), r }
}

function rings(c: Canvas, own: Own, f: Flight, plan: Plan): void {
  const { x, y, radius } = plan, out = (a: number, r: number) => [x + r * Math.sin(a), y - r * Math.cos(a)]
  for (const share of [0.5, 1]) ring(c, x, y, radius * share, RING, 2.5)
  for (let k = 0; k < 12; k++) { // the compass on the outer ring, in tens of degrees
    const a = k * 30 * D + f.variation - f.heading, [u, v] = out(a, radius - 32)
    lines(c, [out(a, radius), out(a, radius - 12)], RING)
    text(c, k % 3 ? digits(k * 3, 2) : 'NESW'[k / 3], u, v, 24, RING, 'center')
  }
  const top = y - radius - 58
  lines(c, [[x, y - radius], [x, top + 40]], RING)
  lines(c, [[x - 40, top], [x - 40, top + 40], [x + 40, top + 40], [x + 40, top]], RING)
  text(c, compass(f.heading, f), x, top + 20, 32, WHITE, 'center')
  const [inner, outer] = [out(40 * D, radius * 0.5 + 24), out(36 * D, radius + 26)]
  text(c, String(Math.round((span(own, f) * MILES) / 2)), inner[0], inner[1], 24, RING, 'center')
  text(c, String(Math.round(span(own, f) * MILES)), outer[0], outer[1], 30, WHITE, 'center')
  jet(c, x, y, 24, 0, WHITE, false)
}

// reach is the radar's fan, from the jet to the edge of the rings.
function reach(c: Canvas, f: Flight, plan: Plan): void {
  if (!f.scan?.on) return
  const { middle, half } = f.scan, points = [[plan.x, plan.y - 26]]
  for (let k = 0; k <= 24; k++) { const a = middle + half * (k / 12 - 1); points.push([plan.x + plan.radius * 0.97 * Math.sin(a), plan.y - plan.radius * 0.97 * Math.cos(a)]) }
  lines(c, points, WHITE, 2.5, true)
}

// cursor is a cross open in the middle, with the greatest and least heights the radar's
// beam covers there, in thousands of feet.
function cursor(c: Canvas, own: Own, f: Flight, plan: Plan): void {
  if (!f.cursor || !f.scan?.on) return
  const { bearing, range } = f.cursor, r = (range / span(own, f)) * plan.radius, x = plan.x + r * Math.sin(bearing), y = plan.y - r * Math.cos(bearing)
  for (const [a, b] of [[0, 1], [0, -1], [1, 0], [-1, 0]]) lines(c, [[x + a * 12, y + b * 12], [x + a * 32, y + b * 32]], WHITE)
  for (const [k, high] of beam(f, range).entries()) text(c, digits(Math.max(0, high * FEET) / 1000, 2), x - 42, y - 12 + k * 25, 24, WHITE, 'right')
}
const beam = (f: Flight, range: number) => { const tall = (f.scan!.bars * 1.1 + 0.8) * D; return [tall, -tall].map((up) => f.position.altitude + range * Math.tan(f.scan!.elevation + up)) } // m, its top and its foot

// What flies has a stem the way it goes, longer the faster: a wingman a cyan disc with its
// number, another friend a small green hut and a foe a red jet, as in the photo; the unknown
// is a yellow square (gs-cockpit). Filled means that a shot at it now would count.
const wingman = (one: Contact) => one.kind === 'friend' && one.type === 'f22'
const painted = (one: Contact) => (wingman(one) ? CYAN : COLOUR[one.kind])
function mark(c: Canvas, f: Flight, one: Contact, x: number, y: number, size = 15): void {
  const colour = painted(one), sure = one.chosen && Boolean(f.weapon?.ready), way = one.heading - f.heading, long = 22 + within(one.speed / 12, 0, 40)
  moved(c, x, y, way, () => {
    lines(c, [[0, -size], [0, -size - long]], colour)
    if (one.kind === 'friend') lines(c, [[-size, -size - 14], [-size * 0.5, -size - 4], [0, -size], [size * 0.5, -size - 4], [size, -size - 14]], colour)
    if (one.kind === 'friend' && !wingman(one)) lines(c, [[-size * 0.5, size], [-size * 0.5, size * 0.4], [-size, size * 0.4], [0, -size], [size, size * 0.4], [size * 0.5, size * 0.4], [size * 0.5, size]], colour, 2.5, true)
    if (one.kind === 'hostile') jet(c, 0, 0, size * 1.35, 0, colour, sure)
  })
  if (wingman(one)) {
    const mates = f.contacts.filter(wingman).map((each) => each.name).sort()
    filled(c, Array.from({ length: 16 }, (_, k) => [x + size * Math.cos((k * Math.PI) / 8), y + size * Math.sin((k * Math.PI) / 8)]), colour)
    text(c, String(mates.indexOf(one.name) + 2), x, y + 1, size * 1.5, BLACK, 'center')
  }
  if (one.kind === 'unknown') { const shape = [[x - size, y - size], [x + size, y - size], [x + size, y + size], [x - size, y + size]]; filled(c, shape, sure ? colour : BLACK); lines(c, shape, colour, 3, true) }
  if (one.chosen) box(c, x - size * 1.9, y - size * 1.9, size * 3.8, size * 3.8, WHITE, 2)
}

// contacts are what the sensors hold inside the outer ring, the chosen one last and with
// its height in thousands of feet.
function contacts(c: Canvas, own: Own, f: Flight, plan: Plan, only: (one: Contact) => boolean = () => true): void {
  for (const one of [...f.contacts].filter(only).sort((a, b) => Number(a.chosen) - Number(b.chosen) || b.range - a.range).slice(-40)) {
    const { x, y, r } = placed(own, f, plan, one.north, one.east)
    if (r > plan.radius * 1.02) continue
    mark(c, f, one, x, y)
    text(c, digits((one.altitude * FEET) / 1000, 2), x + 24, y + 20, 21, painted(one), 'left')
  }
}

// sites are the radars on the ground the receiver hears: a pentagon with its type, where
// it stands if a sensor has worked that out, else on the outer ring by its bearing.
function sites(c: Canvas, own: Own, f: Flight, plan: Plan): void {
  for (const one of f.threats.filter((one) => !one.airborne)) {
    const known = one.place && placed(own, f, plan, one.place.north, one.place.east), r = plan.radius
    const at = known && known.r < r ? known : { x: plan.x + r * Math.sin(one.bearing), y: plan.y - r * Math.cos(one.bearing) }
    const colour = one.level === 'search' ? YELLOW : RED, points = [0, 1, 2, 3, 4].map((k) => [at.x + 22 * Math.sin(k * 72 * D), at.y - 22 * Math.cos(k * 72 * D)])
    filled(c, points, BLACK)
    lines(c, points, colour, one.level === 'launch' && f.time % 0.5 < 0.25 ? 6 : 3, true)
    text(c, one.letters, at.x, at.y + 2, 20, colour, 'center')
  }
}

function centre(c: Canvas, own: Own, f: Flight): void {
  const plan = PLAN.centre
  rings(c, own, f, plan)
  reach(c, f, plan)
  if (own.route && f.route.length) clipped(c, 90, 90, 820, 820, () => {
    const at = f.route.map((one) => ({ ...placed(own, f, plan, one.north, one.east), number: one.number }))
    lines(c, at.map(({ x, y }) => [x, y]), ROUTE, 2.5)
    for (const { x, y, number } of at) {
      const on = number === f.steer?.number
      if (on) block(c, x - 9, y - 9, 18, 18, PALE)
      else box(c, x - 9, y - 9, 18, 18, ROUTE)
      text(c, String(number), x + 16, y - 14, 22, on ? PALE : ROUTE, 'left')
    }
  })
  if (f.beacon?.range) {
    const a = f.beacon.bearing, { x, y, r } = placed(own, f, plan, f.beacon.range * Math.cos(a), f.beacon.range * Math.sin(a))
    if (r < plan.radius) { lines(c, [[x - 10, y + 9], [x, y - 11], [x + 10, y + 9]], GREEN, 3, true); text(c, 'T', x, y + 24, 20, GREEN, 'center') }
  }
  sites(c, own, f, plan)
  contacts(c, own, f, plan)
  cursor(c, own, f, plan)
  if (f.steer) {
    text(c, `STP ${f.steer.number}`, 24, 110, 28, ROUTE)
    text(c, `${compass(f.steer.bearing, f)} ${miles(f.steer.range)} NM`, 24, 146, 26, ROUTE)
    text(c, minutes(f.steer.time), 24, 180, 26, ROUTE)
  }
  if (f.cursor && f.scan?.on) text(c, `${compass(f.cursor.bearing + f.heading, f)}/${miles(f.cursor.range)}`, 24, 216, 26, WHITE)
  text(c, `GS ${Math.round(f.groundspeed * KNOTS)}`, 976, 110, 26, PALE, 'right')
  if (f.wind.speed > 0.5) text(c, `W ${compass(f.wind.from, f)}/${Math.round(f.wind.speed * KNOTS)}`, 976, 146, 26, PALE, 'right')
  if (f.target) told(c, f.target, 24, 958, 26)
}

// told is a line on the chosen target: its type, height, speed and closing speed.
function told(c: Canvas, one: Contact, x: number, y: number, size: number): void {
  const type = wingman(one) ? 'F-22' : one.type ? one.type.toUpperCase().slice(0, 8) : 'UNKNOWN'
  text(c, `${type}  ${miles(one.range)} NM  ${digits((one.altitude * FEET) / 1000, 2)}K  M${(one.speed / 300).toFixed(1)}  VC ${Math.round(one.closure * KNOTS)}`, x, y, size, painted(one)) // i18n-format-ok: the jet's own display
}

// ---- the secondary displays' pages ----

// attack is the sky ahead: what the radar holds, the heights its beam covers at the cursor
// on the port side with this jet's own and the target's in tens of thousands of feet, the
// circle the steering dot must lie in, and the shot's reach on the starboard: a yellow cap
// where it starts to count, and boxed where nothing the target does will save it.
const AIM = { x: 400, y: 385, radius: 200, off: 30 * D } // off: from the nose at the circle's edge (guessed)
function attack(c: Canvas, own: Own, f: Flight): void {
  const plan = PLAN.ATK
  clipped(c, 0, 45, 800, 690, () => {
    rings(c, own, f, plan)
    if (f.scan?.on) {
      const { middle, half, sweep } = f.scan, edge = (a: number, r: number) => [plan.x + r * Math.sin(a), plan.y - r * Math.cos(a)]
      for (const side of [-1, 1]) lines(c, [edge(middle + side * half, plan.radius * 0.94), edge(middle + side * half, plan.radius)], WHITE, 3)
      lines(c, [edge(middle + sweep, plan.radius * 0.96), edge(middle + sweep, plan.radius)], CYAN, 5)
    }
    sites(c, own, f, plan)
    contacts(c, own, f, plan)
    cursor(c, own, f, plan)
  })
  const high = (metres: number) => 590 - within((metres * FEET) / 60000, 0, 1) * 348
  for (let k = 1; k <= 5; k++) text(c, String(k), 24, 590 - k * 58, 25, GREEN, 'center')
  lines(c, [[14, 590], [34, 590]], GREEN)
  if (f.scan?.on && f.cursor) { const [top, foot] = beam(f, f.cursor.range).map(high); block(c, 44, top, 6, Math.max(4, foot - top), GREEN) }
  lines(c, [[40, high(f.altitude)], [92, high(f.altitude)]], WHITE, 3)
  if (f.target) lines(c, [[70, high(f.target.altitude) - 9], [56, high(f.target.altitude)], [70, high(f.target.altitude) + 9]], COLOUR[f.target.kind], 3)
  const { weapon } = f
  if (weapon) {
    if (weapon.name !== 'gun') text(c, `M${weapon.count}${letter(weapon.name)}`, 776, 66, 27, WHITE, 'right')
    text(c, `G${f.gun}`, 776, 98, 27, GREEN, 'right')
  }
  for (const [k, one] of f.rounds.slice(0, 3).entries()) text(c, `${named(one.name)} ${one.own ? 'A' : 'T'} ${one.time === null ? '--' : Math.round(one.time)}`, 784, 742 - k * 28, 22, CYAN, 'right')
  if (!f.target) return
  told(c, f.target, 24, 742, 22)
  if (!f.zone) return
  const { target } = f, across = Math.atan2(target.east, target.north) - f.heading, up = Math.atan2(target.altitude - f.position.altitude, target.range) - f.pitch
  ring(c, AIM.x, AIM.y, AIM.radius, GREEN, 3)
  const off = Math.hypot(Math.atan2(Math.sin(across), Math.cos(across)), up), share = Math.min(1.12, off / AIM.off) / Math.max(off, 1e-6)
  ring(c, AIM.x + Math.atan2(Math.sin(across), Math.cos(across)) * share * AIM.radius, AIM.y - up * share * AIM.radius, 7, GREEN, 5)
  const most = span(own, f), y = (metres: number) => 640 - within(metres / most, 0, 1) * 460
  lines(c, [[690, y(f.zone.most)], [690, y(f.zone.sure)]], GREEN, 3)
  lines(c, [[678, y(f.zone.most)], [702, y(f.zone.most)]], YELLOW, 4)
  const [top, foot] = [y(f.zone.sure), Math.max(y(f.zone.sure) + 4, y(f.zone.least))]
  lines(c, [[701, top], [701, foot], [679, foot], [679, top], [701, top]], WHITE, 3)
  lines(c, [[690, top], [690, foot]], YELLOW, 3)
  lines(c, [[701, top], [701, foot]], RED, 4)
  lines(c, [[652, y(target.range) - 10], [668, y(target.range)], [652, y(target.range) + 10]], COLOUR[target.kind], 4)
}
// letter is how the pages shorten a missile's name: the C of an AIM-120C.
const letter = (name: string) => named(name).slice(-1)

// defence is everything that looks at the jet, all round it, and what it has to answer with.
function defence(c: Canvas, own: Own, f: Flight): void {
  const plan = PLAN.DEF
  rings(c, own, f, plan)
  sites(c, own, f, plan)
  contacts(c, own, f, plan, (one) => one.kind !== 'friend')
  for (const one of f.threats.filter((one) => one.airborne)) {
    const r = plan.radius * (one.level === 'search' ? 0.94 : 0.72), x = plan.x + r * Math.sin(one.bearing), y = plan.y - r * Math.cos(one.bearing), colour = one.level === 'search' ? YELLOW : RED
    if (one.level !== 'search') lines(c, [[plan.x + 34 * Math.sin(one.bearing), plan.y - 34 * Math.cos(one.bearing)], [x, y]], colour, one.level === 'launch' && f.time % 0.5 < 0.25 ? 7 : 2.5)
    block(c, x - 20, y - 15, 40, 30, BLACK)
    text(c, one.letters || 'U', x, y + 1, 25, colour, 'center')
  }
  for (const [k, words, left] of [[0, 'M CHAFF', f.countermeasures.chaff], [1, 'M FLARE', f.countermeasures.flares]] as const) text(c, `${words} ${left}`, 778, 692 + k * 30, 25, left ? WHITE : RED, 'right')
  if (f.threats.some((one) => one.level === 'launch') && f.time % 0.5 < 0.3) text(c, 'MISSILE', 400, 90, 40, RED, 'center')
}

// dial is an engine's thrust: an open ring from none at its top, by full dry thrust at its
// foot, round to full reheat at its port side, with a hand.
function dial(c: Canvas, x: number, y: number, one: Flight['engines'][number]): void {
  const colour = one.reheat ? '#f2a03e' : GREEN, turn = within(one.thrust, 0, 1.5) * Math.PI
  ring(c, x, y, 46, GREEN, 5, -Math.PI / 2, Math.PI)
  lines(c, [[x - 54, y], [x - 40, y]], GREEN, 5)
  lines(c, [[x - 6, y + 58], [x, y + 47], [x + 6, y + 58]], GREEN)
  moved(c, x, y, turn, () => { lines(c, [[0, 0], [0, -26]], colour, 3); filled(c, [[-7, -22], [0, -40], [7, -22]], colour) })
  text(c, String(Math.round(one.thrust * 100)), x - 38, y - 24, 25, colour, 'right')
}

// BAYS are where the stores page draws each station, 1 to 8 from port in their bays and 9
// and 10 under the wings: x and y of its middle.
export const BAYS: Record<number, readonly [number, number]> = { 1: [281, 412], 2: [302, 492], 3: [338, 492], 4: [374, 492], 5: [426, 492], 6: [462, 492], 7: [498, 492], 8: [519, 412], 9: [170, 392], 10: [630, 392] }
const SECTION = [[-307, 362], [-90, 336], [90, 336], [307, 362], [162, 364], [149, 383], [144, 423], [125, 454], [-125, 454], [-144, 423], [-149, 383], [-162, 364]].map(([x, y]) => [400 + x, y])
const DOORS = [['bay.main.left', -125, -3], ['bay.main.right', 3, 125]] as const
function stores(c: Canvas, f: Flight): void {
  f.engines.slice(0, 2).forEach((one, k) => dial(c, k ? 520 : 280, 142, one))
  text(c, 'THRUST', 393, 142, 24, GREEN, 'center')
  const { weapon } = f, fighting = weapon && f.mode !== 'navigation'
  box(c, 202, 212, 396, 84, WHITE, 2.5)
  if (fighting) text(c, `${named(weapon.name)}--${f.armed ? 'READY' : 'SAFE'}`, 400, 240, 28, f.armed ? GREEN : YELLOW, 'center')
  lines(c, SECTION, GREEN, 3, true)
  for (const [drive, from, to] of DOORS) { // its doors swing down as they open
    const open = f.drive(drive) > 0.02
    lines(c, [[400 + from, 454], [400 + from, 534], ...(open ? [] : [[400 + to, 534]]), [400 + to, 454]], GREEN, 3)
    if (open) for (const x of [from, to]) lines(c, [[400 + x, 534], [400 + x, 574]], YELLOW, 4)
  }
  for (const [drive, x, way] of [['bay.side.left', 281, 1], ['bay.side.right', 519, -1]] as const) moved(c, x, 412, way * 34 * D, () => box(c, -22, -34, 44, 68, f.drive(drive) > 0.02 ? YELLOW : GREEN, 3))
  for (const one of f.loads) {
    const at = BAYS[one.station]
    if (!at || !one.name || one.count < 1) continue
    const [x, y] = at, next = fighting && weapon.station === one.station && weapon.name === one.name, side = one.station === 1 ? 1 : one.station === 8 ? -1 : 0
    if (one.name === 'tank') { lines(c, [[x, y - 40], [x, y - 22]], GREEN); ring(c, x, y, 22, GREEN, 3); text(c, 'T', x, y + 1, 24, GREEN, 'center'); continue }
    const colour = next ? (weapon.ready && f.armed ? GREEN : WHITE) : BLACK, ink = next ? BLACK : GREEN
    if (side) moved(c, x, y, side * 34 * D, () => { // from the side, on its rail
      filled(c, [[-9, -26], [9, -26], [9, 24], [-9, 24]], colour)
      lines(c, [[-9, 24], [-9, -26], [9, -26], [9, 24]], next ? colour : GREEN, 2.5, true)
      lines(c, [[-15, 24], [-9, 10]], next ? colour : GREEN)
      lines(c, [[15, 24], [9, 10]], next ? colour : GREEN)
      text(c, letter(one.name), 0, 0, 20, ink, 'center')
    })
    else {
      for (const k of [-5, 5]) lines(c, [[x + k, 456], [x + k, 477]], GREEN)
      filled(c, Array.from({ length: 20 }, (_, k) => [x + 16 * Math.cos((k * Math.PI) / 10), y + 16 * Math.sin((k * Math.PI) / 10)]), colour)
      ring(c, x, y, 16, next ? colour : GREEN, 2.5)
      text(c, letter(one.name), x, y + 1, 21, ink, 'center')
    }
  }
  block(c, 333, 358, 134, 38, BLACK)
  box(c, 333, 358, 134, 38, f.mode === 'gun' ? GREEN : WHITE, 2.5)
  text(c, `GUN-${f.gun}`, 400, 378, 26, f.gun ? GREEN : RED, 'center')
  if (f.armed && f.loads.some((one) => one.count > 0 && one.name.startsWith('9'))) text(c, 'COOL', 104, 322, 25, GREEN)
  for (const [words, left, x] of [['CHAFF', f.countermeasures.chaff, 262], ['FLARE', f.countermeasures.flares, 538]] as const) {
    box(c, x - 42, 612, 84, 84, left ? WHITE : RED, 2.5)
    text(c, String(left), x, 655, 34, left ? WHITE : RED, 'center')
    text(c, words, x, 716, 24, left ? WHITE : RED, 'center')
  }
  text(c, 'PROG 1', 400, 594, 24, GREEN, 'center')
  box(c, 358, 612, 84, 84, f.grounded ? YELLOW : GREEN, 3) // crossed out on the ground, where nothing is dispensed
  if (f.grounded) for (const k of [-1, 1]) lines(c, [[352, 654 - k * 48], [448, 654 + k * 48]], YELLOW, 3)
}

const bar = (c: Canvas, x: number, y: number, wide: number, tall: number, share: number, colour: string) => {
  block(c, x, y + tall * (1 - within(share, 0, 1)), wide, tall * within(share, 0, 1), colour)
  box(c, x, y, wide, tall, GREY, 2)
}

// engines are a column to each, port first: how much of its thrust it gives, its speeds,
// heat, nozzle, oil and flow, and the thrust as a bar with full dry thrust marked.
function engines(c: Canvas, f: Flight): void {
  text(c, 'ENGINES', 400, 62, 30, PALE, 'center')
  const rows: [string, (one: Flight['engines'][number]) => string, (one: Flight['engines'][number]) => boolean][] = [
    ['N2 PCT', (one) => String(Math.round(one.speed * 100)), (one) => one.speed > 1.03], ['N1 PCT', (one) => String(Math.round(one.fan * 100)), (one) => one.fan > 1.05],
    ['EGT C', (one) => String(Math.round(one.heat)), (one) => one.heat > 1000], ['NOZ PCT', (one) => String(Math.round(one.nozzle * 100)), () => false],
    ['OIL PSI', (one) => String(Math.round(one.oil * PSI)), (one) => one.speed > 0.5 && one.oil * PSI < 15], ['FF PPH', (one) => String(Math.round((one.flow * 3600 * POUNDS) / 100) * 100), () => false],
  ]
  f.engines.slice(0, 2).forEach((one, k) => {
    const x = k ? 640 : 160
    text(c, k ? 'R' : 'L', x, 110, 34, PALE, 'center')
    bar(c, k ? 540 : 230, 140, 34, 300, one.thrust / 1.6, one.reheat ? '#f2a03e' : GREEN)
    lines(c, [[(k ? 540 : 230) - 8, 440 - 300 / 1.6], [(k ? 540 : 230) + 42, 440 - 300 / 1.6]], PALE)
    if (one.reheat) text(c, 'A/B', x, 160, 28, '#f2a03e', 'center')
    text(c, `${Math.round(one.thrust * 100)}`, x, 260, 44, GREEN, 'center')
    rows.forEach(([, value, over], row) => text(c, value(one), x, 480 + row * 42, 30, over(one) ? RED : GREEN, 'center'))
    moved(c, k ? 460 : 340, 270, f.drive(k ? 'vector.right' : 'vector.left'), () => { // from the side, its two flaps, turned as the nozzle is
      for (const side of [-1, 1]) lines(c, [[side * 24, 0], [side * (9 + 15 * within(one.nozzle, 0, 1)), 64]], one.reheat ? '#f2a03e' : CYAN, 5)
    })
    text(c, 'NOZ', k ? 460 : 340, 362, 21, PALE, 'center')
  })
  text(c, 'THRUST', 400, 170, 24, PALE, 'center')
  rows.forEach(([words], row) => text(c, words, 400, 480 + row * 42, 26, PALE, 'center'))
}

// fuel is the sum, what is inside and hung outside, and what it will do.
function fuel(c: Canvas, f: Flight): void {
  const { inside, capacity, outside, flow, bingo, joker, dump } = f.fuel, total = inside + outside
  text(c, 'FUEL LB', 400, 62, 30, PALE, 'center')
  jet(c, 400, 370, 280, 0, GREY, false)
  bar(c, 352, 240, 96, 280, capacity > 0 ? inside / capacity : 0, total < bingo ? RED : total < joker ? YELLOW : GREEN)
  text(c, pounds(total), 400, 560, 46, total < bingo ? RED : GREEN, 'center')
  for (const [words, value, y] of [['INT', inside, 180], ['EXT', outside, 220], ['BINGO', bingo, 260]] as const) { text(c, words, 40, y, 25, PALE); text(c, pounds(value), 230, y, 25, words === 'BINGO' ? YELLOW : GREEN, 'right') }
  text(c, 'FF PPH', 560, 180, 25, PALE)
  text(c, pounds(flow * 3600), 760, 220, 28, GREEN, 'right')
  text(c, 'ENDURANCE', 560, 260, 25, PALE)
  text(c, flow > 0.001 ? minutes(Math.max(0, total - bingo) / flow / 60) : '--:--', 760, 300, 28, GREEN, 'right') // hours and minutes to bingo
  if (dump) text(c, 'DUMP', 400, 620, 36, f.time % 0.5 < 0.3 ? RED : YELLOW, 'center')
}

// surfaces is the jet from behind, each surface hung off its own line by as much as it is
// turned and the figure beside it in degrees; then the engines' thrust, the leading edges
// against their scales, the centre of gravity, and the stick, the pedals and the trim.
const figure = (angle: number) => String(Math.abs(Math.round(angle)))
function surfaces(c: Canvas, own: Own, f: Flight): void {
  const shown = own.surfaces, turned = (drive: string) => f.drive(drive) / D
  lines(c, [[350, 152], [450, 152], [502, 187], [462, 235], [338, 235], [298, 187]], GREEN, 4, true)
  for (const [k, side] of (['left', 'right'] as const).entries()) {
    const way = k ? 1 : -1, x = (out: number) => 400 + way * out
    const hung = (from: number, to: number, y: number, angle: number) => box(c, Math.min(x(from), x(to)), angle < 0 ? y - 4 + angle * 0.9 : y + 1, Math.abs(to - from), 3 + Math.abs(angle) * 0.9, WHITE, 2.5)
    lines(c, [[x(50), 152], [x(130), 88]], GREEN, 4) // the fin, its rudder lying to the side it turns
    const rudder = turned(`rudder.${side}`)
    moved(c, x(90), 120, way * -38.7 * D, () => box(c, -48, rudder * way * 0.6 - 4, 96, 8, WHITE, 2.5))
    text(c, `${figure(rudder)}${Math.round(rudder) === 0 ? '' : rudder > 0 ? 'R' : 'L'}`, x(140), 84, 24, WHITE, k ? 'left' : 'right')
    lines(c, [[x(102), 187], [x(342), 187]], GREEN, 4)
    if (shown.aileron) { hung(281, 336, 187, turned(`aileron.${side}`)); text(c, figure(turned(`aileron.${side}`)), x(352), 190, 24, WHITE, k ? 'left' : 'right') }
    if (shown.flaperon) { hung(150, 220, 187, turned(`trailing.${side}`)); text(c, figure(turned(`trailing.${side}`)), x(185), 168, 24, WHITE, 'center') }
    lines(c, [[x(62), 235], [x(158), 235]], GREEN, 4)
    if (shown.tailplane) { hung(80, 150, 235, turned(`stabilator.${side}`)); text(c, figure(turned(`stabilator.${side}`)), x(168), 242, 24, WHITE, k ? 'left' : 'right') }
    if (shown.nozzle) { const angle = turned(`vector.${side}`); box(c, x(37) - 27, 197 - angle * 0.9, 54, 7, WHITE, 2.5); text(c, figure(angle), x(37), 262, 24, WHITE, 'center') }
    if (f.engines[k]) dial(c, k ? 520 : 280, 331, f.engines[k])
    if (!shown.leading) continue
    const scale = (degrees: number, r: number) => [x(66) + way * r * Math.cos(degrees * 0.8 * D), 428 + r * Math.sin(degrees * 0.8 * D)]
    lines(c, Array.from({ length: 11 }, (_, i) => scale(i * 5 - 5, 190)), WHITE)
    for (let one = -5; one <= 45; one += 5) lines(c, [scale(one, one % 10 ? 184 : 180), scale(one, one % 10 ? 196 : 202)], WHITE)
    for (const one of [0, 10, 20, 30, 40]) { const [u, v] = scale(one, 220); text(c, String(one), u, v, 21, WHITE, 'center') }
    moved(c, x(66), 428, way * turned('slat') * 0.8 * D, () => lines(c, [[way * 178, 0], [0, 0], [0, 20]], WHITE, 3, true))
  }
  text(c, 'THRUST', 393, 324, 24, GREEN, 'center')
  if (shown.leading) { text(c, 'LE', 400, 420, 22, WHITE, 'center'); text(c, 'FLAPS', 400, 446, 22, WHITE, 'center') }
  const scale = (x: number, y: number, upright: boolean, colour: string) => { for (let k = -4; k <= 4; k++) { const long = k % 2 ? 6 : 11, at = k * 18; lines(c, upright ? [[x - long, y + at], [x + long, y + at]] : [[x + at, y - long], [x + at, y + long]], colour) } lines(c, upright ? [[x, y - 72], [x, y + 72]] : [[x - 72, y], [x + 72, y]], colour) }
  const y = 620, share = f.fuel.capacity > 0 ? f.fuel.inside / f.fuel.capacity : 0
  for (const upright of [true, false]) { scale(228, y, upright, GREEN); scale(572, y, upright, GREEN) }
  ring(c, 228, y + (0.5 - share) * 60, 8, WHITE, 5) // the fuel moves it (guessed)
  text(c, `${pounds(f.weight)} LB`, 312, y + 1, 21, GREEN)
  text(c, 'CENTER OF GRAVITY', 228, 732, 21, WHITE, 'center')
  const place = [572 + f.stick.right * 72, y + f.stick.aft * 72], set = [572 + f.trim.roll * 72, y + f.trim.pitch * 72]
  lines(c, [[572, place[1]], place, [place[0], y]], CYAN)
  block(c, place[0] - 8, place[1] - 8, 16, 16, CYAN)
  lines(c, [[set[0] - 7, set[1] + 7], [set[0] + 7, set[1] - 7]], GREEN, 3)
  scale(572, 708, false, GREEN)
  block(c, 572 + f.stick.yaw * 72 - 8, 700, 16, 16, CYAN)
  lines(c, [[565 + f.trim.yaw * 72, 715], [579 + f.trim.yaw * 72, 701]], GREEN, 3)
  text(c, 'CONTROL', 572, 740, 21, CYAN, 'right')
  text(c, '/TRIM', 576, 740, 21, GREEN)
  if (f.cautions.some((one) => one.name === 'flight_controls' || one.name === 'mechanical')) text(c, 'DEGD', 400, 640, 28, YELLOW, 'center')
}

// systems is the page of the photo: the wheels, the power and the hydraulics on a plan
// of the jet, the engines at its foot with the auxiliary unit between them.
function systems(c: Canvas, f: Flight): void {
  const down = f.gear > 0.98, moving = f.gear > 0.02 && !down, bad = new Set(f.cautions.map((one) => one.name))
  const good = (is: boolean, off = RED) => (is ? GREEN : off)
  for (const [name, x, y] of [['gear_nose', 400, 120], ['gear_left', 285, 175], ['gear_right', 515, 175]] as const) {
    const colour = bad.has(name) ? RED : moving ? YELLOW : down ? GREEN : GREY
    ring(c, x, y, 24, colour, 4)
    text(c, bad.has(name) ? 'X' : down ? 'DN' : moving ? '' : 'UP', x, y + 1, 21, colour, 'center')
  }
  box(c, 215, 225, 370, 64, good(f.power.main, f.power.battery ? YELLOW : RED), 3)
  text(c, f.power.main ? 'MAIN BUS' : f.power.battery ? 'BATTERY ONLY' : 'NO POWER', 400, 258, 28, good(f.power.main, YELLOW), 'center')
  for (const [k, side] of (['left', 'right'] as const).entries()) {
    const x = k ? 520 : 280, pressure = f.hydraulics[k] ?? f.hydraulics[0] ?? 0, one = f.engines[k], runs = (one?.speed ?? 0) > 0.5
    const generator = runs && !bad.has(`generator_${side}`) && !bad.has('generators')
    lines(c, [[x, 289], [x, 330]], good(generator, GREY), 3)
    text(c, 'GEN', x + (k ? 60 : -60), 320, 22, good(generator, YELLOW), 'center')
    box(c, x - 70, 340, 140, 66, good(pressure > 0.6), 3)
    text(c, `HYD ${k + 1}`, x, 360, 22, PALE, 'center')
    text(c, String(Math.round((pressure * 4000) / 100) * 100), x, 388, 25, good(pressure > 0.6), 'center') // psi: 4,000 is the system's
    lines(c, [[x, 406], [x, 500]], good(runs, GREY), 3)
    ring(c, x, 560, 58, good(runs && !bad.has(`engine_fire_${side}`), bad.has(`engine_fire_${side}`) ? RED : GREY), 5)
    text(c, k ? 'ENG R' : 'ENG L', x, 545, 22, PALE, 'center')
    text(c, String(Math.round((one?.speed ?? 0) * 100)), x, 575, 28, good(runs, GREY), 'center')
    text(c, bad.has(`bleed_${side}`) ? 'BLEED' : '', x, 640, 22, YELLOW, 'center')
  }
  ring(c, 400, 560, 40, f.auxiliary >= 1 ? GREEN : f.auxiliary > 0 ? YELLOW : GREY, 4)
  text(c, 'APU', 400, 561, 22, f.auxiliary > 0 ? GREEN : GREY, 'center')
  text(c, 'CABIN FT', 640, 640, 22, PALE)
  text(c, String(Math.round((f.cabin * FEET) / 100) * 100), 640, 672, 26, f.cabin * FEET > 25000 ? YELLOW : GREEN)
  const brake = bad.has('brake_parking')
  text(c, 'BRAKE', 24, 640, 22, PALE)
  text(c, brake ? 'PARK' : bad.has('antiskid') ? 'NO SKID' : 'NORM', 24, 672, 26, brake || bad.has('antiskid') ? YELLOW : GREEN)
}

// ranked is what is wrong, the warnings first, as the up-front display lists it.
export const ranked = (f: Flight) => { const order = ['warning', 'caution', 'advisory']; return [...f.cautions].sort((a, b) => order.indexOf(a.level) - order.indexOf(b.level)) }

function checklist(c: Canvas, own: Own, f: Flight): void {
  const list = ranked(f), one = list[Math.min(own.pick, list.length - 1)]
  if (!one) {
    const rows = f.grounded ? ['CANOPY - DOWN AND LOCKED', 'EJECTION HANDLE - ARMED', 'PARK BRAKE - OFF', 'FCS PAGE - CHECK', 'TRIM - SET', 'FUEL - CHECK'] : f.gear > 0.5 ? ['GEAR - THREE GREEN', 'AOA - 12 TO 13', 'LDG LIGHT - ON', 'TOUCHDOWN - HOLD THE NOSE UP', 'BRAKES - AFTER THE NOSE DROPS'] : ['MASTER ARM - AS NEEDED', 'RADAR - AS NEEDED', 'FUEL - BINGO SET', 'STEERPOINT - CHECK']
    text(c, f.grounded ? 'BEFORE TAKEOFF' : f.gear > 0.5 ? 'LANDING' : 'IN FLIGHT', 100, 80, 32, CYAN)
    rows.forEach((words, k) => text(c, `${k + 1} ${words}`, 100, 150 + k * 52, 26, PALE))
    return
  }
  text(c, CAUTIONS[one.name], 100, 80, 36, LEVEL[one.level])
  STEPS[one.name].forEach((words, k) => text(c, `${k + 1} ${words}`, 100, 150 + k * 56, 26, PALE))
  text(c, `${Math.min(own.pick, list.length - 1) + 1} OF ${list.length}`, 700, 80, 24, GREY, 'right')
}

const DRAWN: Record<Page, (c: Canvas, own: Own, f: Flight) => void> = {
  ATK: attack, DEF: defence, SMS: (c, _, f) => stores(c, f), ENG: (c, _, f) => engines(c, f), FUEL: (c, _, f) => fuel(c, f), FCS: surfaces, SYS: (c, _, f) => systems(c, f), CHKL: checklist,
}

// ---- up front ----

const MOST = 12 // cautions shown at once (gs-cockpit)
function messages(c: Canvas, own: Own, f: Flight): void {
  const list = ranked(f), pick = Math.min(own.pick, list.length - 1), first = Math.floor(Math.max(pick, 0) / MOST) * MOST
  if (list.length)
    list.slice(first, first + MOST).forEach((one, k) => {
      const x = 18 + Math.floor(k / 6) * 308, y = 34 + (k % 6) * 44, words = CAUTIONS[one.name]
      text(c, words, x + 8, y, 28, LEVEL[one.level])
      if (first + k === pick) box(c, x, y - 19, 296, 38, PALE, 2)
    })
  else {
    jet(c, 320, 150, 110, 0, GREEN, false)
    text(c, 'NO CAUTIONS', 320, 285, 24, GREEN, 'center')
  }
  if (list.length > first + MOST) text(c, `+${list.length - first - MOST}`, 622, 292, 24, PALE, 'right')
  lines(c, [[14, 306], [626, 306]], GREY, 2)
  text(c, `COM1 ${f.radios[0] ?? '--'}`, 18, 336, 26, GREEN)
  text(c, `COM2 ${f.radios[1] ?? '--'}`, 18, 372, 26, GREEN)
  text(c, `IFF ${f.code || '--'}`, 622, 336, 26, GREEN, 'right')
  text(c, f.steer ? `STP ${f.steer.number} ${miles(f.steer.range)}` : 'STP --', 622, 372, 26, GREEN, 'right')
}

// standby is the instruments that never go out: the horizon with its sky and ground,
// speed, height and heading, and the fuel.
const SKY = '#16e6ea', EARTH = '#0b1c3c', STEP = 5.2 // dots a degree
function standby(c: Canvas, f: Flight): void {
  clipped(c, 150, 14, 340, 290, () =>
    moved(c, 320, 159, -f.roll, () => {
      const level = within(f.pitch / D, -90, 90) * STEP
      block(c, -500, -1000 + level, 1000, 1000, SKY)
      block(c, -500, level, 1000, 1000, EARTH)
      lines(c, [[-500, level], [500, level]], WHITE, 3)
      for (let k = -9; k <= 9; k++) {
        const y = level - k * 10 * STEP, wide = k % 3 ? 34 : 58
        if (!k || Math.abs(y) > 200) continue
        lines(c, [[-wide, y], [wide, y]], k > 0 ? BLACK : PALE, 2.5)
        text(c, String(Math.abs(k * 10)), wide + 10, y, 20, k > 0 ? BLACK : PALE)
      }
    })
  )
  lines(c, [[262, 159], [300, 159], [310, 174], [320, 159], [330, 174], [340, 159], [378, 159]], YELLOW, 5)
  text(c, String(Math.round(Math.max(0, f.airspeed) * KNOTS)), 136, 159, 40, GREEN, 'right')
  text(c, 'KCAS', 136, 196, 20, GREEN, 'right')
  text(c, `M ${f.mach.toFixed(2)}`, 136, 60, 24, GREEN, 'right') // i18n-format-ok: the jet's own display
  text(c, String(Math.round((f.altitude * FEET) / 10) * 10), 632, 159, 40, GREEN, 'right')
  text(c, 'FT', 632, 196, 20, GREEN, 'right')
  text(c, (f.pressure * INCHES).toFixed(2), 632, 60, 24, GREEN, 'right') // i18n-format-ok: the jet's own display
  text(c, `HDG ${compass(f.heading, f)}`, 320, 332, 30, GREEN, 'center')
  text(c, `AOA ${Math.round(f.alpha / D)}`, 18, 372, 26, GREEN)
  text(c, `FUEL ${pounds(f.fuel.inside + f.fuel.outside)}`, 320, 372, 30, f.fuel.inside + f.fuel.outside < f.fuel.bingo ? RED : GREEN, 'center')
  text(c, `G ${f.load.toFixed(1)}`, 622, 372, 26, GREEN, 'right') // i18n-format-ok: the jet's own display
}

// ---- the control panel's windows ----

// Line is what one of its five windows says, and what the key beside it does: a number to
// type for something, or something asked of the jet.
export interface Line { words: string; what?: Entry | 'waypoint'; ask?: string; on?: boolean }
export function panel(own: Own, f: Flight): Line[] {
  const { steer, autopilot } = f
  switch (own.group) {
    case 'radio_first': return [{ words: `COM1 ${f.radios[0] ?? '--'}`, what: 'radio_one' }]
    case 'radio_second': return [{ words: `COM2 ${f.radios[1] ?? '--'}`, what: 'radio_two' }]
    case 'navigation': return [{ words: `TCN ${f.beacon?.range ? miles(f.beacon.range) : '--'}`, what: 'beacon' }, { words: `ILS ${f.landing ? 'ON' : '--'}`, what: 'landing' }, { words: `HDG ${compass(f.selected.heading, f)}`, what: 'heading' }, { words: `CRS ${f.selected.course === null ? '--' : compass(f.selected.course, f)}`, what: 'course' }]
    case 'steerpoint': return [{ words: `STP ${steer?.number ?? '--'}`, what: 'waypoint' }, { words: steer ? steer.name.toUpperCase().slice(0, 14) : '' }, { words: steer ? `${compass(steer.bearing, f)} ${miles(steer.range)} NM` : '' }, { words: steer ? `TTG ${minutes(steer.time)}` : '' }]
    case 'altitude': return [{ words: `LOW ${Math.round(f.floor * FEET)}`, what: 'floor' }, { words: `ALT ${autopilot.altitude === null ? '--' : Math.round(autopilot.altitude * FEET)}`, what: 'altitude' }, { words: `SET ${(f.pressure * INCHES).toFixed(2)}`, what: 'pressure' }] // i18n-format-ok: the jet's own display
    case 'head_up': return [{ words: 'DECLUTTER', ask: 'clutter' }, { words: `MAX G ${f.most.toFixed(1)}`, ask: 'clear' }] // i18n-format-ok: the jet's own display
    case 'autopilot': return [{ words: 'ATT', ask: 'hold:attitude', on: autopilot.on && autopilot.heading === null && autopilot.altitude === null }, { words: 'HDG SEL', ask: 'hold:select', on: autopilot.on && autopilot.heading !== null }, { words: 'ALT', ask: 'hold:barometric', on: autopilot.on && autopilot.altitude !== null }, { words: 'STEER', ask: 'hold:coupled', on: autopilot.on && Boolean(f.director) }, { words: 'THROTTLE', ask: 'throttle', on: autopilot.throttle }]
    case 'identify': return [{ words: `CODE ${f.code || '--'}`, what: 'code' }, { words: 'IDENT', ask: 'identify' }]
    case 'other': return [{ words: `BINGO ${pounds(f.fuel.bingo)}`, what: 'bingo' }, { words: 'TIMER', what: 'timer' }, { words: 'LAMP TEST', ask: 'test' }, { words: `CLOCK ${digits(Math.floor(f.clock / 3600) % 24, 2)}:${digits(Math.floor(f.clock / 60) % 60, 2)}` }]
    default: return [{ words: `COM1 ${f.radios[0] ?? '--'}`, what: 'radio_one' }, { words: `COM2 ${f.radios[1] ?? '--'}`, what: 'radio_two' }, { words: `STP ${steer?.number ?? '--'}`, what: 'waypoint' }, { words: `IFF ${f.code || '--'}`, what: 'code' }, { words: `BINGO ${pounds(f.fuel.bingo)}`, what: 'bingo' }]
  }
}

// line draws one window: a line of the page, or, for null, what is being typed.
export function line(c: Canvas, own: Own, f: Flight, number: number | null): void {
  const { width, height } = WINDOW
  block(c, 0, 0, width, height, '#050806')
  if (number === null) {
    const typed = own.entry && (own.entry.digits || '-')
    if (typed && !(own.entry!.wrong && f.time % 0.6 > 0.35)) text(c, typed, width - 14, height / 2 + 2, 46, own.entry!.wrong ? RED : GREEN, 'right')
    return
  }
  const one = panel(own, f)[number]
  if (!one?.words) return
  const chosen = Boolean(one.what && one.what === own.entry?.what)
  if (one.on) block(c, 4, 6, width - 8, height - 12, GREEN)
  text(c, `${chosen ? '*' : ''}${one.words}`, 14, height / 2 + 2, 40, one.on ? BLACK : GREEN)
}

// readout draws the auxiliary radio's window: what it is tuned to.
export function readout(c: Canvas, words: string): void {
  const { width, height } = READOUT
  block(c, 0, 0, width, height, '#050806')
  text(c, words, width / 2, height / 2 + 2, 50, GREEN, 'center')
}

// ---- the whole ----

// draw puts a display on its glass.
export function draw(c: Canvas, own: Own, f: Flight, screen: Screen): void {
  const { width, height } = SIZE[screen], page = screen === 'left' || screen === 'right' || screen === 'lower' ? paged(own, f, screen) : null
  block(c, 0, 0, width, height, BLACK)
  if (screen === 'centre') centre(c, own, f)
  else if (screen === 'front_left') messages(c, own, f)
  else if (screen === 'front_right') standby(c, f)
  else if (page && own.menu !== screen) DRAWN[page](c, own, f)
  labels(c, own, f, screen)
}

// touch is what a click on a glass asks: the cursor put on a contact, or a legend's own key.
export function touch(own: Own, f: Flight, screen: Screen, x: number, y: number): string {
  const { width, height } = SIZE[screen]
  for (const [key, one] of Object.entries(legends(own, f, screen)) as [string, Legend][]) {
    const [edge, number] = key.split('_') as [Edge, string], at = PLACE[screen][edge][Number(number) - 1]
    const [a, b] = [edge === 'left' ? 45 : edge === 'right' ? width - 45 : at * width, edge === 'top' ? 24 : edge === 'bottom' ? height - 24 : at * height]
    if (Math.abs(x - a) < 50 && Math.abs(y - b) < 26) return one.ask
  }
  const page = screen === 'left' || screen === 'right' || screen === 'lower' ? paged(own, f, screen) : null, plan = screen === 'centre' ? PLAN.centre : page === 'ATK' || page === 'DEF' ? PLAN[page] : null
  if (!plan || own.menu === screen) return ''
  const near = f.contacts.map((one) => { const at = placed(own, f, plan, one.north, one.east); return { name: one.name, off: Math.hypot(at.x - x, at.y - y) } }).sort((a, b) => a.off - b.off)[0]
  return near && near.off < 40 ? `contact:${near.name}` : ''
}
