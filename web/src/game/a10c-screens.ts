// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the A-10C's screens show (claude/plans/air-a10.md, Displays): the two colour
// displays with twenty buttons each, the control display unit, the threat scope, the
// countermeasures' four windows, the radios' and the clock. The map page's chart,
// rings and words, the threat scope, the pod's page on standby and the repeater's green
// letters follow frames of a real one (tools/a10/references.json, dvidsv953583); what
// each page holds follows the simulator manual's words (dcs-a10c2-manual), and where the
// pod's words stand its pictures. Where most words stand on the other pages, the chart's
// colours by height and the radios' own windows are guesses.
//
// Pure: the station says how the jet stands and gives a context for each screen, and
// press and strike answer what a key asks of the jet.

import type { Mode } from './a10c-hud'
import { box, lines, text, type Context } from './panorama'
import { looks, ZOOM, type Pod } from './pod'

const D = Math.PI / 180
const FEET = 1 / 0.3048, KNOTS = 1 / 0.514444, MILES = 1 / 1852

export type Page = 'TAD' | 'DSMS' | 'TGP' | 'MAV' | 'STAT' | 'COMM' | 'CDU' | 'MSG'
export type Side = 'left' | 'right'
export type Edge = 'top' | 'right' | 'bottom' | 'left'

// SIZE is each screen's dots: a colour display's thousand, and ten to a millimetre
// of glass on the small ones.
export const SIZE = {
  display: { width: 1000, height: 1000 }, control_display: { width: 1040, height: 790 }, threat_scope: { width: 720, height: 720 }, clock: { width: 480, height: 480 },
  dispenser_program: { width: 812, height: 146 }, dispenser_status: { width: 420, height: 68 }, jammer_status: { width: 428, height: 68 }, warning_status: { width: 428, height: 68 },
  radio_repeater: { width: 360, height: 86 }, radio_multiband: { width: 737, height: 432 }, radio_ultra: { width: 1168, height: 80 }, radio_very: { width: 635, height: 71 },
  beacon: { width: 380, height: 114 }, landing_system: { width: 356, height: 102 },
}
export type Window = Exclude<keyof typeof SIZE, 'display'>

export interface Contact {
  north: number // m from the jet
  east: number
  altitude: number // m
  heading: number // rad from north
  kind: 'friend' | 'unknown' | 'hostile'
  chosen: boolean // the one the weapons are pointed at
}
export interface Threat {
  letters: string // what the scope writes: a radar's number, or letters
  bearing: number // rad off the nose, clockwise
  level: 'search' | 'lock' | 'launch'
  airborne: boolean
}
// Store is what a station carries, as the stores page writes it: what it is, the rack
// it hangs from, how many, and how it stands.
export interface Store { station: number; name: string; rack: string; count: number; use: 'bomb' | 'missile' | 'air' | 'rocket' | ''; status: string }
// Pointed is the targeting pod as its page shows it: its own state (pod.ts), and what
// the station works out from that.
export interface Pointed {
  state: Pod
  picture: CanvasImageSource | null // none before the first, and while the jet is in its way
  place: { north: number; east: number; latitude: number; longitude: number; altitude: number } | null // under its cross: m from the jet, degrees, m above the sea
  near: boolean // the jet is within five degrees of coming in its way
  share: number // of the wide picture's width, what the narrow one shows
}
export interface Missile { name: string; station: number; status: string; on: number } // status OFF, ALIGN or RDY; s since its power came on
export interface State {
  clock: number // s since midnight, UTC
  day: number // since 1 January 1970
  heading: number // rad, true
  variation: number // rad, + east
  track: number // rad, true
  pitch: number
  roll: number // rad, + right wing down
  position: { latitude: number; longitude: number }
  altitude: number // m, by the altimeter's setting
  radar: number | null // m above the ground
  airspeed: number // m/s
  true: number
  groundspeed: number
  wind: { from: number; speed: number } // rad true, m/s
  mode: Mode
  arm: 'ARM' | 'TRAIN' | 'SAFE'
  gun: { rounds: number; load: string; armed: boolean }
  contacts: Contact[]
  threats: Threat[]
  stores: Store[]
  profile: { name: string; use: Store['use']; release: string; fuse: string } | null // the weapon chosen
  missile: Missile | null
  pod: Pointed | null // null with none aboard
  route: { number: number; name: string; north: number; east: number; altitude: number | null }[] // m from the jet
  steer: { number: number; name: string; bearing: number; range: number; time: number | null; altitude: number | null } | null // rad true, m, s, m
  height: ((north: number, east: number) => number | null) | null // m above the sea of the ground there, for the chart
  radios: { first: string; second: string; third: string }
  beacon: string
  landing: string
  working: Record<string, boolean> // the units the status page lists, and whether each works
  countermeasures: { chaff: number; flares: number; mode: '' | 'X' | 'M' | 'S' | 'A'; program: string; releasing: boolean; jamming: boolean; jammer: string; warning: boolean; receiver: boolean; dispenser: boolean; launch: boolean }
  hacked: number | null // s on the pilot's own watch
}

// Looking is what the targeting pod's page keeps of its own.
export interface Looking {
  mode: 'ground' | 'standby' | 'air'
  control: boolean // its control page is up
  beam: 'LSR' | 'IR' | 'BTH' // the laser, the pointer, which is only seen and measures nothing, or both
  live: boolean // whether the laser may fire in the mode against aircraft
  latch: boolean // one press of the laser's button fires it, and the next stops it
  yard: 'METRIC' | 'USA' | 'OFF' // the ground the cross's right half covers
  grid: 'LL' | 'MGRS' | 'OFF' // how the place under the cross is written
  knob: 'GAIN' | 'LVL' // which of the two the arrows work
}
// Display is one of the two: a page on each of four buttons, the one shown, and the
// pages whose words are put away.
export interface Display { pages: [Page, Page, Page, Page]; chosen: number; plain: Partial<Record<Page, boolean>> }
export interface Displays {
  left: Display
  right: Display
  sensor: Side | null // the display the hands' controls work on, or the head-up display
  range: number // the map's, a step of RANGES
  centred: boolean
  chart: boolean
  hook: 'OWN' | 'CURS' | 'OFF' // where the hooked thing's bearing and range are read from
  grid: 'MGRS' | 'LL' | 'OFF'
  unit: Unit
  pod: Looking
}
export type Sheet = 'POSITION' | 'STEER' | 'WAYPOINT' | 'SYSTEM' | 'NAVIGATION' | 'POINTS' | 'OFFSET' | 'PLAN'
// Unit is the control display unit: the page chosen by its own keys, what is typed,
// whether that could not be taken, the waypoint looked at and the first row of a list.
export interface Unit { sheet: Sheet; before: Sheet; typed: string; wrong: boolean; looked: number | null; first: number }
export const fresh = (): Displays => ({
  left: { pages: ['MAV', 'COMM', 'DSMS', 'TAD'], chosen: 3, plain: {} }, right: { pages: ['TGP', 'STAT', 'CDU', 'MSG'], chosen: 0, plain: {} },
  sensor: 'left', range: 2, centred: true, chart: true, hook: 'OWN', grid: 'MGRS', unit: { sheet: 'STEER', before: 'STEER', typed: '', wrong: false, looked: null, first: 0 },
  pod: { mode: 'standby', control: false, beam: 'LSR', live: false, latch: false, yard: 'METRIC', grid: 'LL', knob: 'GAIN' },
})

const RANGES = { centred: [5, 10, 20, 40, 80, 160], low: [7.5, 15, 30, 60, 120, 240] }
const CHARTS = ['1:250K', '1:500K', '1:1M', '1:2M', '1:5M', '1:5M']
export const shown = (d: Display): Page => d.pages[d.chosen]
export const span = (d: Displays): number => (d.centred ? RANGES.centred : RANGES.low)[d.range]

// ---- where a place is ----

// grid is a place's zone, square, and easting and northing to 10 m: the Universal
// Transverse Mercator projection on WGS 84, its squares lettered as the military grid
// letters them. Past 84 north and 80 south, where that grid ends, it is "".
export function grid(latitude: number, longitude: number): string {
  if (latitude > 84 || latitude < -80) return ''
  const zone = Math.floor((((longitude + 180) % 360) + 360) % 360 / 6) + 1, a = 6378137, f = 1 / 298.257223563, e = f * (2 - f), p = e / (1 - e)
  const phi = latitude * D, off = (longitude - (zone * 6 - 183)) * D, s = Math.sin(phi), c = Math.cos(phi), t = Math.tan(phi) ** 2
  const n = a / Math.sqrt(1 - e * s * s), g = p * c * c, w = c * Math.atan2(Math.sin(off), Math.cos(off))
  const m = a * ((1 - e / 4 - (3 * e * e) / 64) * phi - ((3 * e) / 8 + (3 * e * e) / 32) * Math.sin(2 * phi) + ((15 * e * e) / 256) * Math.sin(4 * phi))
  const east = 500000 + 0.9996 * n * (w + ((1 - t + g) * w ** 3) / 6 + ((5 - 18 * t + t * t + 72 * g - 58 * p) * w ** 5) / 120)
  const north = (latitude < 0 ? 1e7 : 0) + 0.9996 * (m + n * Math.tan(phi) * ((w * w) / 2 + ((5 - t + 9 * g + 4 * g * g) * w ** 4) / 24 + ((61 - 58 * t + t * t + 600 * g - 330 * p) * w ** 6) / 720))
  const band = 'CDEFGHJKLMNPQRSTUVWX'[Math.min(19, Math.floor((latitude + 80) / 8))]
  const column = ['ABCDEFGH', 'JKLMNPQR', 'STUVWXYZ'][(zone - 1) % 3][Math.floor(east / 1e5) - 1] ?? '', row = 'ABCDEFGHJKLMNPQRSTUV'[(Math.floor(north / 1e5) + (zone % 2 ? 0 : 5)) % 20]
  const rest = (value: number) => String(Math.floor((value % 1e5) / 10)).padStart(4, '0')
  return `${zone}${band} ${column}${row} ${rest(east)} ${rest(north)}`
}
const angle = (value: number, width: number) => {
  const minutes = Math.round(Math.abs(value) * 60000), whole = Math.floor(minutes / 60000)
  return `${String(whole).padStart(width, '0')} ${((minutes % 60000) / 1000).toFixed(3).padStart(6, '0')}` // i18n-format-ok: the jet's own display
}
export const latitude = (value: number) => `${value < 0 ? 'S' : 'N'}${angle(value, 2)}`
export const longitude = (value: number) => `${value < 0 ? 'W' : 'E'}${angle(value, 3)}`
const lifted = (s: State, north: number, east: number) => ({ latitude: s.position.latitude + north / 111320, longitude: s.position.longitude + east / (111320 * Math.max(0.05, Math.cos(s.position.latitude * D))) })

// ---- keys ----

export const cycled = <T>(all: readonly T[], now: T): T => all[(all.indexOf(now) + 1) % all.length]
// STATIONS is the station beside each button of the stores page: 1 to 5 up the left
// side, 6 over the top and 7 to 11 down the right.
export const STATIONS: Partial<Record<Edge, number[]>> = { left: [5, 4, 3, 2, 1], right: [7, 8, 9, 10, 11] }

// press takes a button beside a display, counted from the left or the top, and
// answers what it asks of the jet, or "" where it only changes the display.
export function press(d: Displays, s: State, side: Side, edge: Edge, number: number): string {
  const one = d[side], page = shown(one)
  if (edge === 'bottom') {
    if (number === 5) one.plain[page] = !one.plain[page]
    else one.chosen = number - 1
    return ''
  }
  if (page === 'TAD') {
    if (edge === 'left' && number === 1) d.chart = !d.chart
    else if (edge === 'left' && number === 3) d.hook = cycled(['OWN', 'CURS', 'OFF'] as const, d.hook)
    else if (edge === 'right' && number === 3) d.centred = !d.centred
    else if (edge === 'right' && number === 4) d.grid = cycled(['MGRS', 'LL', 'OFF'] as const, d.grid)
  } else if (page === 'DSMS') {
    if (edge === 'top') return number === 3 ? 'station 6' : number === 4 ? 'jettison' : ''
    return `station ${STATIONS[edge]![number - 1]}`
  } else if (page === 'TGP') return point(d, s, `${edge} ${number}`)
  else if (page === 'CDU') return edge === 'top' || number > 4 ? '' : strike(d, s, `unit_line_${edge}_${number}`)
  return ''
}
// point is a button of the targeting pod's page or of its control page. The buttons of a
// real one that would do nothing here, its search for another's laser, its focus, its
// test strip and its warning of steep attitudes, are left off both.
export const BEAMS = ['LSR', 'IR', 'BTH'] as const
const MODES: Record<string, Looking['mode']> = { 'top 2': 'ground', 'top 3': 'standby', 'top 4': 'air' }
function point(d: Displays, s: State, button: string): string {
  const p = d.pod, at = s.pod?.state, ground = p.mode === 'ground'
  if (!at) return ''
  if (MODES[button]) {
    p.control = false
    return `pod ${MODES[button]}`
  }
  if (p.mode === 'standby') return ''
  if (button === 'top 1') p.control = !p.control
  else if (p.control) {
    if (button === 'right 2' && ground) p.grid = cycled(['LL', 'MGRS', 'OFF'] as const, p.grid)
    else if (button === 'right 2') p.live = !p.live
    else if (button === 'right 3' && ground) p.latch = !p.latch
    else if (button === 'right 4' && ground) p.yard = cycled(['METRIC', 'USA', 'OFF'] as const, p.yard)
    else if (button === 'right 5' && at.sensor === 'infrared') return 'pod automatic'
    else if (button === 'left 3' && ground) { // the laser's code, as typed: 1111 to 1788, with no 0 or 9
      const { typed } = d.unit
      d.unit.wrong = !/^1[1-7][1-8][1-8]$/.test(typed)
      if (d.unit.wrong) return ''
      d.unit.typed = ''
      return `code ${typed}`
    }
  } else if (button === 'right 2' && ground) p.beam = cycled(BEAMS, p.beam)
  else if (by_hand(at)) {
    if (button === 'left 1') return 'pod more'
    if (button === 'left 2') return 'pod less'
    if (button === 'left 3') p.knob = cycled(['GAIN', 'LVL'] as const, p.knob)
  }
  return ''
}
const by_hand = (at: Pod) => at.sensor === 'infrared' && at.gain !== null
// zoom steps the map's range: the rocker at a display's upper left, and the hand's hat.
export function zoom(d: Displays, way: number): void {
  d.range = Math.max(0, Math.min(RANGES.centred.length - 1, d.range + way))
}

const SHEETS: Record<string, Sheet> = { sys: 'SYSTEM', nav: 'NAVIGATION', wp: 'POINTS', oset: 'OFFSET', fpm: 'PLAN' }
const TYPED = 15 // letters the unit's own line takes
const ROWS = 4 // waypoints to a page of a list
export function turn(unit: Unit, sheet: Sheet): void {
  if (sheet === unit.sheet) return
  unit.before = unit.sheet
  unit.sheet = sheet
  unit.first = 0
}

// strike takes a key of the control display unit, or of the up-front panel that types
// into the same line, by its name in the cockpit's file without the panel's.
export function strike(d: Displays, s: State, key: string): string {
  const u = d.unit, name = key.replace(/^unit_/, ''), listed = s.route.length
  if (/^[0-9a-z]$/.test(name) || name === 'spc' || name === 'slash') {
    u.wrong = false
    if (u.typed.length < TYPED) u.typed += name === 'spc' ? ' ' : name === 'slash' ? '/' : name.toUpperCase()
  } else if (name === 'clr') {
    u.typed = ''
    u.wrong = false
  } else if (name === 'bck') {
    u.typed = u.typed.slice(0, -1)
    u.wrong = false
  } else if (name === 'prev') turn(u, u.before)
  else if (SHEETS[name]) turn(u, SHEETS[name])
  else if (name === 'mk') return 'mark'
  else if (name === 'more') u.first = u.first + ROWS < listed ? u.first + ROWS : 0
  else if (name === 'less') u.first = Math.max(0, u.first - ROWS)
  else if (name.startsWith('line_')) {
    const [, edge, row] = name.split('_'), number = Number(row)
    if (u.sheet === 'STEER') {
      if (edge === 'left' && number === 1) return entered(u, s, 'steer')
      if (edge === 'left' && number === 4) turn(u, 'WAYPOINT')
    } else if (u.sheet === 'WAYPOINT') {
      if (edge === 'left' && number === 1) {
        const point = s.route.find((p) => p.number === Number(u.typed))
        u.wrong = !u.typed || !point
        if (point) {
          u.looked = point.number
          u.typed = ''
        }
      } else if (edge === 'right' && number === 4 && looked(u, s)) return `steer ${looked(u, s)!.number}`
    } else if (u.sheet === 'PLAN' && edge === 'left') {
      const point = s.route[u.first + number - 1]
      return point ? `steer ${point.number}` : ''
    } else if (u.sheet === 'POINTS') {
      const to = ({ left_1: 'WAYPOINT', left_2: 'POSITION', left_3: 'STEER', right_1: 'PLAN', right_2: 'OFFSET' } as Record<string, Sheet>)[`${edge}_${row}`]
      if (to) turn(u, to)
    }
  }
  return ''
}
// entered is a steerpoint's number typed, or "" for one the route lacks.
function entered(u: Unit, s: State, ask: string): string {
  u.wrong = !u.typed || !s.route.some((p) => p.number === Number(u.typed))
  if (u.wrong) return ''
  const number = Number(u.typed)
  u.typed = ''
  return `${ask} ${number}`
}
const looked = (u: Unit, s: State) => s.route.find((p) => p.number === u.looked) ?? s.route.find((p) => p.number === s.steer?.number) ?? s.route[0]

// ---- drawing ----

const C = { back: '#04070a', green: '#3fe05a', bright: '#63ff7d', yellow: '#ffe04a', white: '#eef2f4', red: '#ff4338', blue: '#4aa3ff', cyan: '#36cfe2', magenta: '#e35be0', gold: '#a8902e', dim: '#5d6a60' }
const TEXT = 36, SMALL = 29
const digits = (value: number, width: number) => String(Math.round(value)).padStart(width, '0')
const turned = (radians: number) => Math.round(((radians / D) % 360 + 360) % 360) % 360
const compass = (radians: number) => digits(turned(radians) || 360, 3)
const tenth = (value: number) => value.toFixed(1) // i18n-format-ok: the jet's own display
const miles = (metres: number) => (metres * MILES < 99.95 ? tenth(metres * MILES) : String(Math.round(metres * MILES)))
const hours = (time: number) => [(time / 3600) % 24, (time / 60) % 60, time % 60].map((v) => digits(Math.floor(v), 2)).join(':')
const SLOT = { top: [152, 326, 500, 674, 848], right: [178, 340, 502, 660, 822] } // where the buttons stand beside the glass, off the build's own
const BOTTOM = 968

// label is a button's word: green on a black patch, or black on a green one where it is chosen.
function label(c: Context, edge: Edge, number: number, words: string, on = false, colour = C.bright): void {
  if (!words) return
  const across = edge === 'top' || edge === 'bottom', slot = (across ? SLOT.top : SLOT.right)[number - 1], rows = words.split('\n'), wide = Math.max(...rows.map((row) => row.length)) * TEXT * 0.6 + 10
  const x = edge === 'left' ? 10 : edge === 'right' ? 990 : slot, y = edge === 'top' ? 30 : edge === 'bottom' ? BOTTOM : slot
  const align = across ? 'center' : edge === 'left' ? 'left' : 'right', left = across ? x - wide / 2 : edge === 'left' ? x - 5 : x - wide + 5
  c.fillStyle = on ? colour : C.back
  c.fillRect(left, y - (rows.length * 40) / 2, wide, rows.length * 40)
  rows.forEach((row, i) => text(c, row, x, y + (i - (rows.length - 1) / 2) * 40, TEXT, on ? C.back : colour, align))
}
function ring(c: Context, x: number, y: number, radius: number, colour: string, width = 3, from = 0, to = Math.PI * 2): void {
  c.beginPath()
  c.arc(x, y, radius, from, to)
  c.strokeStyle = colour
  c.lineWidth = width
  c.stroke()
}
function plate(c: Context, words: string, x: number, y: number, size: number, colour: string, align: 'left' | 'right' | 'center' = 'left'): void {
  const wide = words.length * size * 0.6 + 10, left = align === 'left' ? x - 5 : align === 'right' ? x - wide + 5 : x - wide / 2
  c.fillStyle = C.back
  c.fillRect(left, y - size * 0.6, wide, size * 1.2)
  text(c, words, x, y, size, colour, align)
}
function filled(c: Context, points: readonly (readonly number[])[], colour: string): void {
  c.beginPath()
  points.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)))
  c.closePath()
  c.fillStyle = colour
  c.fill()
}

// reference is the small horizon at every page's lower left: an arc on the ground's
// side of a jet that stands still, more of it the steeper the dive, and the height in
// thousands and hundreds of feet.
function reference(c: Context, s: State): void {
  const x = 62, y = 902, half = Math.max(0, Math.min(Math.PI, Math.PI / 2 - s.pitch)), down = Math.PI / 2 - s.roll
  c.fillStyle = C.back
  c.fillRect(18, 864, 88, 98)
  if (half > 0.02) ring(c, x, y, 32, C.bright, 4, down - half, down + half)
  ring(c, x, y, 6, C.bright, 3)
  lines(c, [[x - 24, y], [x - 6, y]], C.bright, 3)
  lines(c, [[x + 6, y], [x + 24, y]], C.bright, 3)
  lines(c, [[x, y - 6], [x, y - 18]], C.bright, 3)
  const hundreds = Math.max(0, Math.round((s.altitude * FEET) / 100))
  text(c, digits(Math.floor(hundreds / 10), 2), 24, 948, SMALL, C.bright)
  text(c, String(hundreds % 10), 62, 951, 22, C.bright)
}

// TINTS are the chart's colours from the sea up, m, as the chart in the frame reads:
// yellow green low down, tan higher.
const TINTS: [number, string][] = [[0.5, '#4f7fae'], [150, '#aab84a'], [400, '#bcc455'], [800, '#cbc75c'], [1300, '#cdb857'], [2000, '#bf9f4e'], [3000, '#a98548'], [Infinity, '#d7d2c0']]
const tint = (height: number) => TINTS.find(([top]) => height <= top)![1]
const CELLS = 72 // across the chart
// chart lays the ground's heights as tints, in cells that lie still over the ground.
function chart(c: Context, s: State, y: number, scale: number, range: number): void {
  if (!s.height) return
  const reach = (1000 * Math.SQRT1_2 + Math.abs(y - 500)) / scale, size = (range * 2.2) / CELLS
  const metres = { north: s.position.latitude * 111320, east: s.position.longitude * 111320 * Math.cos(s.position.latitude * D) }
  const many = Math.ceil(reach / size), low = { north: Math.floor(metres.north / size) - many, east: Math.floor(metres.east / size) - many }
  c.save()
  c.translate(500, y)
  c.rotate(-s.heading)
  for (let i = 0; i < many * 2 + 1; i++) {
    const north = (low.north + i) * size - metres.north
    let run = '', from = 0
    for (let k = 0; k <= many * 2 + 1; k++) {
      const east = (low.east + k) * size - metres.east, height = k > many * 2 ? null : s.height(north + size / 2, east + size / 2), colour = height === null ? '' : tint(height)
      if (colour === run) continue
      if (run) {
        c.fillStyle = run
        c.fillRect(from * scale, -(north + size) * scale - 0.6, (east - from) * scale + 0.6, size * scale + 1.2)
      }
      run = colour
      from = east
    }
  }
  c.restore()
}

// map is the world from above, the way the jet points up: the chart under two rings,
// the inner one with a mark each quarter and a solid one north, the route, what the
// link and the eyes of others hold, and the steerpoint's cake.
function map(c: Context, d: Displays, s: State, plain: boolean): void {
  const range = span(d), y = d.centred ? 500 : 725, whole = d.centred ? 450 : 675, scale = (whole * MILES) / range, magnetic = s.heading - s.variation
  const ink = d.chart && s.height ? '#0b5a22' : C.green
  const at = (north: number, east: number) => {
    const bearing = Math.atan2(east, north) - s.heading, far = Math.hypot(north, east) * scale
    return { x: 500 + Math.sin(bearing) * far, y: y - Math.cos(bearing) * far }
  }
  if (d.chart) chart(c, s, y, scale, range / MILES)
  if (d.centred) for (const share of [0.5, 1]) ring(c, 500, y, whole * share, ink, 4)
  else {
    ring(c, 500, y, whole / 3, ink, 4)
    for (const share of [2 / 3, 1]) ring(c, 500, y, whole * share, ink, 4, -Math.PI / 2 - 65 * D, -Math.PI / 2 + 65 * D)
  }
  const inner = d.centred ? whole / 2 : whole / 3
  for (let k = 0; k < 4; k++) {
    const a = (k * Math.PI) / 2 - magnetic, sin = Math.sin(a), cos = Math.cos(a), p = (out: number, aside: number) => [500 + sin * out + cos * aside, y - cos * out + sin * aside]
    if (k) lines(c, [p(inner - 16, 0), p(inner + 16, 0)], ink, 4)
    else filled(c, [p(inner + 24, 0), p(inner - 8, 18), p(inner - 8, -18)], ink)
  }
  const legs = s.route.map((p) => at(p.north, p.east))
  if (legs.length > 1) lines(c, legs.map((p) => [p.x, p.y]), ink, 3)
  s.route.forEach((p, i) => {
    const on = p.number === s.steer?.number, colour = on ? C.yellow : C.bright, { x, y: v } = legs[i]
    c.fillStyle = C.back
    c.fillRect(x - 13, v - 13, 26, 26)
    box(c, x - 10, v - 10, 20, 20, colour, 4)
    if (!plain) plate(c, String(p.number), x + 32, v + 4, SMALL, colour)
  })
  for (const one of s.contacts) {
    const p = at(one.north, one.east), colour = one.kind === 'friend' ? C.bright : one.kind === 'hostile' ? C.red : C.yellow, sin = Math.sin(one.heading - s.heading), cos = Math.cos(one.heading - s.heading)
    c.fillStyle = C.back
    c.fillRect(p.x - 19, p.y - 19, 38, 38)
    if (one.kind === 'friend') ring(c, p.x, p.y, 14, colour, 4)
    else if (one.kind === 'hostile') lines(c, [[p.x, p.y - 17], [p.x + 15, p.y + 11], [p.x - 15, p.y + 11]], colour, 4, true)
    else box(c, p.x - 13, p.y - 13, 26, 26, colour, 4)
    lines(c, [[p.x + sin * 16, p.y - cos * 16], [p.x + sin * 40, p.y - cos * 40]], colour, 4)
    if (one.chosen) ring(c, p.x, p.y, 28, C.yellow, 4)
  }
  if (s.pod?.place) {
    const p = at(s.pod.place.north, s.pod.place.east)
    lines(c, [[p.x, p.y - 18], [p.x + 18, p.y], [p.x, p.y + 18], [p.x - 18, p.y]], C.bright, 4, true)
  }
  if (s.steer) {
    const p = at(Math.cos(s.steer.bearing) * s.steer.range, Math.sin(s.steer.bearing) * s.steer.range), hook = d.hook !== 'OFF'
    if (hook) {
      c.setLineDash([16, 12])
      lines(c, [[500, y], [p.x, p.y]], C.yellow, 3)
      c.setLineDash([])
    }
    lines(c, [[p.x - 24, p.y], [p.x - 24, p.y - 10], [p.x - 15, p.y - 10], [p.x - 15, p.y - 20], [p.x - 6, p.y - 20], [p.x - 6, p.y - 30], [p.x + 6, p.y - 30], [p.x + 6, p.y - 20], [p.x + 15, p.y - 20], [p.x + 15, p.y - 10], [p.x + 24, p.y - 10], [p.x + 24, p.y]], C.yellow, 4, true)
    if (hook) {
      plate(c, `${compass(s.steer.bearing - s.variation)}/${digits(s.steer.range * MILES, 3)}`, 985, 872, TEXT, C.bright, 'right')
      if (s.steer.altitude !== null) plate(c, String(Math.round(s.steer.altitude * FEET)), 985, 916, TEXT, C.bright, 'right')
      const place = lifted(s, Math.cos(s.steer.bearing) * s.steer.range, Math.sin(s.steer.bearing) * s.steer.range)
      if (d.grid !== 'OFF') plate(c, d.grid === 'MGRS' ? grid(place.latitude, place.longitude) : `${latitude(place.latitude)} ${longitude(place.longitude)}`, 480, 916, SMALL, C.bright, 'center')
    }
  }
  // the jet from above
  const jet = [[0, -26], [5, -18], [5, -6], [30, -2], [30, 6], [5, 8], [4, 20], [13, 22], [13, 28], [-13, 28], [-13, 22], [-4, 20], [-5, 8], [-30, 6], [-30, -2], [-5, -6], [-5, -18]]
  filled(c, jet.map(([a, b]) => [500 + a, y + b]), C.back)
  filled(c, jet.map(([a, b]) => [500 + a * 0.82, y + b * 0.86]), C.bright)
  label(c, 'right', 1, d.chart ? `${range}\n${CHARTS[d.range]}` : String(range))
  if (plain) return
  label(c, 'left', 1, `MAP\n${d.chart ? 'AUTO' : 'OFF'}`)
  label(c, 'left', 3, `${d.hook}\nHOOK`)
  label(c, 'right', 3, d.centred ? 'CEN' : 'DEP')
  label(c, 'right', 4, d.grid)
}

const KEYED = { ARM: C.green, TRAIN: C.blue, SAFE: C.white }
// stores is what hangs from each station, a box beside its button, the ones the chosen
// weapon goes from filled in the master arm's colour, that weapon's settings in the
// middle and the gun under them.
function stores(c: Context, s: State): void {
  const colour = KEYED[s.arm], place = (station: number) => (station === 6 ? { x: 400, y: 128 } : station < 6 ? { x: 50, y: SLOT.right[5 - station] - 34 } : { x: 750, y: SLOT.right[station - 7] - 34 })
  for (let station = 1; station <= 11; station++) {
    const one = s.stores.find((store) => store.station === station), { x, y } = place(station), on = !!one && !!s.profile && one.name === s.profile.name && one.count > 0, ink = on ? C.back : C.bright
    if (on) {
      c.fillStyle = colour
      c.fillRect(x, y, 200, 72)
    }
    box(c, x, y, 200, 72, on ? colour : C.green, 3)
    if (station === 6) text(c, '6', 500, 106, SMALL, C.bright, 'center')
    else text(c, String(station), station < 6 ? 24 : 976, y + 36, SMALL, C.bright, 'center')
    if (!one) continue
    text(c, one.name, x + 100, y + 20, SMALL, ink, 'center')
    text(c, one.status || one.rack, x + 100, y + 53, SMALL, ink, 'center')
    if (!one.use || !one.count) continue
    const aside = station > 6 ? x - 44 : x + 204
    box(c, aside, y + 18, 40, 36, C.green, 3)
    text(c, String(one.count), aside + 20, y + 37, SMALL, C.bright, 'center')
  }
  text(c, s.mode === 'AIR' ? 'AIR-TO-AIR' : s.mode, 500, 350, SMALL, C.bright, 'center')
  const name = s.profile?.name ?? 'WPNS OFF', wide = name.length * 48 * 0.6
  if (!s.profile) {
    c.fillStyle = colour
    c.fillRect(500 - wide / 2 - 14, 372, wide + 28, 60)
  }
  text(c, name, 500, 404, 48, s.profile ? C.bright : C.back, 'center')
  if (s.profile) {
    lines(c, [[500 - wide / 2, 434], [500 + wide / 2, 434]], C.bright, 3)
    ;[s.profile.release, s.profile.fuse].forEach((row, i) => text(c, row, 500, 468 + i * 42, SMALL, C.bright, 'center'))
  }
  const armed = s.gun.armed, gun = `${Math.round(s.gun.rounds / 10) * 10} ${s.gun.load}`
  if (armed) {
    c.fillStyle = colour
    c.fillRect(380, 624, 240, 54)
  }
  box(c, 380, 624, 240, 54, armed ? colour : C.green, 3)
  text(c, gun, 500, 652, TEXT, armed ? C.back : C.bright, 'center')
  if (s.arm === 'TRAIN') plate(c, 'TRAINING', 500, 232, SMALL, C.blue, 'center')
  if (s.missile && s.missile.status !== 'OFF') text(c, hours(s.missile.on), 975, 916, SMALL, C.bright, 'right')
  label(c, 'top', 4, 'SJET')
}

// aside is what a page says where the hands' controls do not work on it.
const idle = (c: Context) => {
  c.fillStyle = C.yellow
  c.fillRect(402, 884, 196, 46)
  text(c, 'NOT SOI', 500, 908, TEXT, C.back, 'center')
}

// track is what the pod's page calls the way the pod is kept where it looks: "" while it
// only follows the jet's nose.
export function track(at: Pod): string {
  if (!looks(at)) return ''
  if (at.hold === 'area' || at.hold === 'point') return at.coasting ? `INR-${at.hold === 'area' ? 'A' : 'P'}` : at.hold.toUpperCase()
  return at.hold === 'rates' ? 'RATES' : at.hold === 'place' || (at.cue && 'place' in at.cue) ? 'INR' : ''
}

// laser is the designator's letters: which it is, a T before it in training, and an M
// after it where the jet is in its way. While it fires they come and go twice a second.
export function laser(look: Looking, at: Pod, clock: number, training = at.laser.training): string {
  if (look.mode !== 'ground' || !looks(at)) return ''
  const ready = at.laser.armed || at.laser.training, lit = !at.laser.firing || clock % 0.5 < 0.25
  return `${ready && lit ? `${training ? 'T' : ''}${{ LSR: 'L', IR: 'P', BTH: 'B' }[look.beam]}` : ''}${at.masked ? ' M' : ''}`.trim()
}

export const STEPS = 7 // from the least gain or level, 1, to the most, 8
const notch = (value: number | null) => Math.round((value ?? 0) * STEPS) + 1
export const ZOOMS = 9 // steps from the field as it is, 0Z, to the most it is magnified
export const magnified = (at: Pod) => Math.round(((at.zoom - 1) / (ZOOM - 1)) * ZOOMS)
const LONG = { narrow: 300, wide: 110, boresight: 440, slewed: 220 } // how far the cross's arms reach

type Drawn = Context & Pick<CanvasRenderingContext2D, 'drawImage' | 'transform'>

// maker is the pod's name across its page on standby: leaning, its first letter the
// tallest, over a thin line, as the frame of the real one has it.
function maker(c: Drawn): void {
  c.save()
  c.transform(1, 0, -0.36, 1, 180, 0)
  text(c, 'L', 90, 468, 210, C.gold)
  text(c, 'ITENING', 196, 440, 146, C.gold)
  c.restore()
  filled(c, [[160, 556], [520, 548], [880, 520], [520, 556]], C.gold)
}

// pod is the targeting pod's page. Its symbols are white and lie on the picture, with a
// dark edge to be made out over a bright one, and its buttons' words green as any page's.
function pod(c: Drawn, d: Displays, s: State, plain: boolean): void {
  const p = s.pod, look = d.pod, air = look.mode === 'air', on = C.bright
  if (!p || p.state.power === 'off') return text(c, 'TGP OFF', 500, 500, 48, C.yellow, 'center')
  const at = p.state, seeing = looks(at), infrared = at.sensor === 'infrared', awake = at.power === 'operating'
  if (seeing && p.picture) c.drawImage(p.picture, 0, 0, 1000, 1000)
  if (!plain) {
    label(c, 'top', 1, awake ? (look.control ? 'RTN' : 'CNTL') : '')
    label(c, 'top', 2, 'A-G', awake && look.mode === 'ground')
    label(c, 'top', 3, 'STBY', !awake)
    label(c, 'top', 4, 'A-A', awake && air)
  }
  plate(c, `${magnified(at)}Z`, 20, 30, TEXT, on)
  plate(c, at.narrow ? 'NARO' : 'WIDE', 15, 76, TEXT, on)
  plate(c, infrared ? (at.polarity === 'white' ? 'WHOT' : 'BHOT') : 'CCD', 985, 30, TEXT, on, 'right')
  if (s.radar !== null) plate(c, String(Math.round((s.radar * FEET) / 10) * 10), 985, 76, TEXT, on, 'right')
  if (at.power === 'warming') {
    text(c, 'NOT TIMED OUT', 500, 300, 48, C.white, 'center')
    if (infrared) plate(c, 'FLIR HOT', 500, 350, 24, C.white, 'center')
    return
  }
  if (!awake) return maker(c)
  if (!plain) buttons(c, look, at)
  if (d.unit.wrong && look.control) plate(c, 'INPUT ERROR', 500, 620, 48, C.yellow, 'center')
  if (!seeing) return text(c, 'STOWED', 500, 500, 48, C.yellow, 'center')

  const say = (words: string, x: number, y: number, size: number, align: CanvasTextAlign = 'center') => {
    text(c, words, x + 3, y + 3, size, C.back, align)
    text(c, words, x, y, size, C.white, align)
  }
  const stroke = (points: number[][], shut = false) => {
    lines(c, points, C.back, 7, shut)
    lines(c, points, C.white, 3, shut)
  }
  // north and east as they lie over the ground, seen the way the pod looks
  const across = cross(at.look!, at.crown), n = { x: 800, y: 143 }, north = [-across.z, at.crown.z], east = [across.x, -at.crown.x]
  const out = (way: number[], far: number, aside = 0) => [n.x + way[0] * far - way[1] * aside, n.y + way[1] * far + way[0] * aside]
  for (const way of [east, north]) for (const side of [-1, 1]) stroke([out(way, 26 * side), out(way, 56 * side)])
  filled(c, [out(north, 78), out(north, 48, 10), out(north, 48, -10)], C.white)
  say('N', n.x, n.y, TEXT)
  // the square that says which way it looks: in the middle straight down, on the edge level, the jet's nose upward
  const far = Math.max(0, Math.min(1, 1 + at.elevation / (Math.PI / 2))) * 350, x = 500 + Math.sin(at.bearing) * far, y = 500 - Math.cos(at.bearing) * far
  c.fillStyle = C.back
  c.fillRect(x - 10, y - 10, 20, 20)
  c.fillStyle = C.white
  c.fillRect(x - 7, y - 7, 14, 14)
  // the cross, away half of each second as the jet nears its line, its ends barred for the pointer
  const long = air ? (at.hold === 'slave' ? LONG.boresight : LONG.slewed) : at.narrow ? LONG.narrow : LONG.wide, held = at.hold === 'point' && !at.coasting, half = held ? (air && at.half ? Math.max(20, at.half.x * 500) : 30) : 0, gap = held ? half + 8 : 26
  if (!(p.near || at.masked) || s.clock % 1 < 0.5)
    for (const [a, b] of [[1, 0], [0, 1], [-1, 0], [0, -1]]) {
      stroke([[500 + a * gap, 500 + b * gap], [500 + a * Math.max(long, gap + 20), 500 + b * Math.max(long, gap + 20)]])
      if (look.beam !== 'LSR' && !air) stroke([[500 + a * long - b * 14, 500 + b * long - a * 14], [500 + a * long + b * 14, 500 + b * long + a * 14]])
    }
  if (held) stroke([[500 - half, 500 - half], [500 + half, 500 - half], [500 + half, 500 + half], [500 - half, 500 + half]], true)
  if (!at.narrow) {
    const edge = 500 * p.share
    for (const [a, b] of [[1, 1], [1, -1], [-1, 1], [-1, -1]]) stroke([[500 + a * edge, 500 + b * (edge - 40)], [500 + a * edge, 500 + b * edge], [500 + a * (edge - 40), 500 + b * edge]])
  }
  say(track(at), 484, 757, 44, 'right')
  if (air) return
  say(laser(look, at, s.clock), 612, 757, 44)
  if (at.range !== null) {
    say(at.measured && at.laser.armed && look.beam !== 'IR' ? 'L' : at.hold === 'area' || at.hold === 'point' ? 'T' : 'E', 712, 757, 44)
    say(tenth(at.range * MILES), 914, 757, 44, 'right')
    const covered = (long / 500) * Math.tan(at.field / 2) * at.range
    if (look.yard !== 'OFF') say(look.yard === 'USA' ? `${Math.round(covered * FEET)}FT` : `${Math.round(covered)}M`, 790, 465, 44)
  }
  if (plain) return
  plate(c, hours(s.clock), 16, 836, SMALL, on)
  if (p.place && look.grid !== 'OFF') {
    plate(c, look.grid === 'LL' ? `${latitude(p.place.latitude)} ${longitude(p.place.longitude)}` : grid(p.place.latitude, p.place.longitude), 500, 824, SMALL, on, 'center')
    plate(c, String(Math.round(p.place.altitude * FEET)), 500, 860, SMALL, on, 'center')
  }
}
const cross = (a: Pod['crown'], b: Pod['crown']) => ({ x: a.y * b.z - a.z * b.y, y: a.z * b.x - a.x * b.z, z: a.x * b.y - a.y * b.x })
// buttons are the words down the sides of the pod's page, or of its control page.
function buttons(c: Context, look: Looking, at: Pod): void {
  const ground = look.mode === 'ground', armed = at.laser.armed ? 'CMBT' : at.laser.training ? 'TRNG' : ''
  if (!ground && armed) label(c, 'right', 2, `${armed}\n${look.live ? 'ON' : 'OFF'}`)
  if (look.control) {
    if (at.sensor === 'infrared') label(c, 'right', 5, at.gain === null ? 'AGC' : 'MGC')
    if (!ground) return
    label(c, 'right', 2, look.grid)
    label(c, 'right', 3, `LATCH\n${look.latch ? 'ON' : 'OFF'}`)
    label(c, 'right', 4, look.yard === 'OFF' ? 'YARD' : look.yard)
    label(c, 'left', 3, `L\n${at.laser.code}`)
    return
  }
  if (ground) label(c, 'right', 2, look.beam)
  if (!by_hand(at)) return
  label(c, 'left', 3, look.knob)
  filled(c, [[14, 196], [54, 196], [34, 160]], C.bright)
  filled(c, [[14, 322], [54, 322], [34, 358]], C.bright)
  plate(c, look.knob === 'GAIN' ? `${notch(at.gain)}G` : String(notch(at.level)), 15, 259, TEXT, C.bright)
}

// missile is the page the Maverick's seeker shows on.
function missile(c: Context, s: State): void {
  const m = s.missile
  if (!m) return text(c, 'NO MISSILE', 500, 500, 48, C.yellow, 'center')
  text(c, `${m.name}  STA ${m.station}`, 500, 90, TEXT, C.bright, 'center')
  if (m.status !== 'RDY') return text(c, m.status === 'OFF' ? 'EO POWER OFF' : 'NOT TIMED OUT', 500, 500, 48, C.yellow, 'center')
  for (const [a, b] of [[1, 0], [0, 1], [-1, 0], [0, -1]]) lines(c, [[500 + a * 30, 500 + b * 30], [500 + a * 410, 500 + b * 330]], C.white, 4)
}

// status is every unit the jet carries for the displays and whether it works.
function status(c: Context, s: State): void {
  const units = Object.entries(s.working)
  text(c, 'STATUS', 500, 96, 44, C.bright, 'center')
  units.forEach(([name, works], i) => {
    const x = i % 2 ? 540 : 150, y = 180 + Math.floor(i / 2) * 62
    text(c, name, x, y, TEXT, C.bright)
    text(c, works ? 'VALID' : 'FAIL', x + 200, y, TEXT, works ? C.bright : C.red)
  })
}
function radios(c: Context, s: State): void {
  text(c, 'COMM', 500, 96, 44, C.bright, 'center')
  const rows = [['COM 1', s.radios.first], ['COM 2', s.radios.second], ['COM 3', s.radios.third], ['TACAN', s.beacon], ['ILS', s.landing]]
  rows.forEach(([name, value], i) => {
    text(c, name, 210, 230 + i * 110, 48, C.green)
    text(c, value || 'OFF', 790, 230 + i * 110, 48, C.bright, 'right')
  })
}

export function draw(c: Drawn, side: Side, d: Displays, s: State): void {
  const one = d[side], page = shown(one), plain = !!one.plain[page]
  c.setLineDash([])
  c.fillStyle = C.back
  c.fillRect(0, 0, 1000, 1000)
  if (page === 'TAD') map(c, d, s, plain)
  else if (page === 'DSMS') stores(c, s)
  else if (page === 'TGP') pod(c, d, s, plain)
  else if (page === 'MAV') missile(c, s)
  else if (page === 'STAT') status(c, s)
  else if (page === 'COMM') radios(c, s)
  else if (page === 'CDU') written(c, unit(d, s), 60, 110, 880, 660)
  else text(c, 'NO MESSAGES', 500, 500, 48, C.bright, 'center')
  reference(c, s)
  one.pages.forEach((name, i) => label(c, 'bottom', i + 1, name, i === one.chosen))
  label(c, 'bottom', 5, 'DCLT', plain)
  if (d.sensor === side) box(c, 4, 4, 992, 992, C.bright, 6)
  else if (page === 'TGP' || page === 'MAV') idle(c)
}

// ---- the control display unit ----

const WIDE = 24
// row is a line of the unit: words at its left, and at its right.
const row = (left = '', right = '') => left.padEnd(Math.max(0, WIDE - right.length)).slice(0, WIDE - right.length) + right
// unit is the unit's ten lines of twenty-four letters. The keys beside it work the
// third, fifth, seventh and ninth.
export function unit(d: Displays, s: State): string[] {
  const u = d.unit, { steer } = s, typed = row(`[${u.typed.padEnd(TYPED)}]`, u.wrong ? 'ERROR' : '')
  const head = (title: string) => row(title, `${steer ? digits(steer.number, 2) : '  '}  EGI  G1`), blank = row(), speed = (value: number) => String(Math.round(value * KNOTS))
  const magnetic = (value: number) => compass(value - s.variation), wind = `${magnetic(s.wind.from)}/${digits(s.wind.speed * KNOTS, 2)}`
  if (u.sheet === 'POSITION') {
    const { latitude: north, longitude: east } = s.position
    return [head('POSINFO'), blank, row(latitude(north)), row(longitude(east)), row(grid(north, east)), row(`EL  ${Math.round(s.altitude * FEET)}FT`, `TAS ${speed(s.true)}`), row(`MH  ${magnetic(s.heading)}`, `GS ${speed(s.groundspeed)}`), row(`MT  ${magnetic(s.track)}`, `WND ${wind}`), row('', hours(s.clock)), typed]
  }
  if (u.sheet === 'STEER') {
    if (!steer) return [head('STRINFO'), blank, row('NO STEERPOINT'), ...Array<string>(6).fill(blank), typed]
    const time = steer.time === null ? '********' : hours(steer.time), arrive = steer.time === null ? '********' : hours(s.clock + steer.time)
    return [
      head('STRINFO'), blank, row(`[]${digits(steer.number, 2)}`, steer.name.toUpperCase().slice(0, 12)), row(`  DMH ${magnetic(steer.bearing)}`), row(`  DIS ${miles(steer.range)}`, `TTG ${time}`),
      row(`  EL  ${steer.altitude === null ? '*****' : Math.round(steer.altitude * FEET)}`, `TOT ${arrive}`), row(`  BRG ${magnetic(steer.bearing)}`), row('', `WND ${wind}`), row('→WAYPOINT', `IAS ${speed(s.airspeed)}`), typed,
    ]
  }
  if (u.sheet === 'WAYPOINT') {
    const p = looked(u, s)
    if (!p) return [head('WAYPT'), blank, row('NO WAYPOINTS'), ...Array<string>(6).fill(blank), typed]
    const place = lifted(s, p.north, p.east), far = Math.hypot(p.north, p.east)
    return [head('WAYPT'), blank, row(`[]${digits(p.number, 2)}`, p.name.toUpperCase().slice(0, 12)), row(`  ${latitude(place.latitude)}`), row(`  ${longitude(place.longitude)}`), row(`  ${grid(place.latitude, place.longitude)}`), row(`  EL  ${p.altitude === null ? '*****' : Math.round(p.altitude * FEET)}`), row(`  ${magnetic(Math.atan2(p.east, p.north))}/${miles(far)}`), row('', 'STEER TO←'), typed]
  }
  if (u.sheet === 'PLAN') {
    const rows: string[] = []
    for (let i = 0; i < ROWS; i++) {
      const p = s.route[u.first + i], on = p && p.number === steer?.number
      rows.push(p ? row(`${on ? '*' : '→'}${digits(p.number, 2)} ${p.name.toUpperCase().slice(0, 12)}`, `${miles(Math.hypot(p.north, p.east))}`) : blank, blank)
    }
    return [head('FPBUILD'), blank, ...rows.slice(0, 7), typed]
  }
  if (u.sheet === 'POINTS') return [head('WP MENU'), blank, row('→WAYPOINT', 'FPMENU←'), blank, row('→POSITION', 'OFFSET←'), blank, row('→STEERPOINT'), blank, blank, typed]
  if (u.sheet === 'OFFSET') {
    const p = looked(u, s), north = p && steer ? Math.cos(steer.bearing) * steer.range - p.north : 0, east = p && steer ? Math.sin(steer.bearing) * steer.range - p.east : 0
    return [head('OFFSET'), blank, row(p ? `FROM ${digits(p.number, 2)}` : ''), blank, row(steer ? `TO   ${digits(steer.number, 2)}` : ''), blank, row(p && steer ? `${magnetic(Math.atan2(east, north))}/${miles(Math.hypot(north, east))}` : ''), blank, blank, typed]
  }
  if (u.sheet === 'NAVIGATION') {
    const [year, month, date] = new Date(s.day * 86400000).toISOString().slice(0, 10).split('-')
    return [head('NAV'), blank, row('GMT', hours(s.clock)), blank, row('DATE', `${month}/${date}/${year.slice(2)}`), blank, row('MAG VAR', `${s.variation < 0 ? 'W' : 'E'}${tenth(Math.abs(s.variation) / D)}`), blank, row('WIND', wind), typed]
  }
  const units = Object.entries(s.working)
  return [head('SYS'), blank, ...Array.from({ length: 7 }, (_, i) => {
    const pair = [units[i * 2], units[i * 2 + 1]].map((one) => (one ? `${one[0].padEnd(6)}${one[1] ? 'OK' : 'FAIL'}` : ''))
    return row(pair[0], pair[1])
  }), typed]
}
// written lays the unit's lines over a rectangle, a letter to each place.
function written(c: Context, rows: string[], x: number, y: number, wide: number, high: number): void {
  const step = wide / WIDE, size = Math.min(step * 1.5, (high / 10) * 0.72), half = size * 0.36
  rows.forEach((words, i) => [...words].forEach((letter, k) => {
    const u = x + (k + 0.5) * step, v = y + ((i + 0.5) * high) / 10, way = letter === '→' || letter === '[' ? 1 : -1
    if (letter === '→' || letter === '←') {
      lines(c, [[u - way * step * 0.4, v], [u + way * step * 0.1, v]], C.bright, 4)
      filled(c, [[u + way * step * 0.45, v], [u, v - half * 0.6], [u, v + half * 0.6]], C.bright)
    } else if (letter === '[' || letter === ']') lines(c, [[u + way * step * 0.15, v - half], [u - way * step * 0.15, v - half], [u - way * step * 0.15, v + half], [u + way * step * 0.15, v + half]], C.bright, 4)
    else if (letter !== ' ') text(c, letter, u, v, size, C.bright, 'center')
  }))
}

// ---- the small windows ----

// show draws a window of its own: the unit, the scope, the countermeasures' and radios'.
export function show(c: Context, name: Window, d: Displays, s: State): void {
  const { width, height } = SIZE[name], cm = s.countermeasures, green = '#38f07a', amber = '#ffb04a'
  c.setLineDash([])
  c.fillStyle = '#030605'
  c.fillRect(0, 0, width, height)
  const line = (words: string, colour = green, size = height * 0.72) => text(c, words, width / 2, height / 2, size, colour, 'center')
  if (name === 'control_display') return written(c, unit(d, s), 14, 14, width - 28, height - 28)
  if (name === 'threat_scope') return scope(c, s)
  if (name === 'clock') {
    text(c, hours(s.clock).slice(0, 5), 240, 205, 118, green, 'center')
    text(c, s.hacked === null ? digits(Math.floor(s.clock % 60), 2) : `${digits(Math.floor(s.hacked / 60) % 100, 2)}:${digits(Math.floor(s.hacked % 60), 2)}`, 240, 320, 76, green, 'center')
  } else if (name === 'dispenser_program') {
    if (!cm.mode) return
    const words = cm.dispenser ? [['CHAF', String(cm.chaff)], ['FLAR', String(cm.flares)], ['OTR1', '0'], ['PROG', cm.program]] : [['MWS', cm.warning ? 'ON' : 'OFF'], ['JMR', cm.jammer ? 'ON' : 'OFF'], ['RWR', cm.receiver ? 'ON' : 'OFF'], ['DISP', 'OFF']]
    words.forEach(([below, above], i) => {
      const x = (width * (i + 0.5)) / 4
      if (!cm.releasing || s.clock % 0.4 < 0.2 || i > 1) text(c, above, x, height * 0.28, 58, green, 'center')
      text(c, below, x, height * 0.74, 58, green, 'center')
    })
  } else if (name === 'dispenser_status') {
    if (!cm.mode) return
    const count = (value: number) => (value === 0 ? 'N/L' : value <= 50 ? 'LOW' : digits(value, 3))
    line(cm.dispenser ? `${cm.program}${count(cm.chaff)}${cm.mode}${count(cm.flares)}` : `  OFF${cm.mode}  `)
  } else if (name === 'jammer_status') line(!cm.mode ? '' : cm.jammer ? `${cm.jamming ? 'OPR' : 'SBY'} ${cm.jammer}` : 'OFF')
  else if (name === 'warning_status') line(!cm.mode ? '' : cm.launch ? 'LAUNCH' : cm.warning ? 'ACTIVE' : 'OFF')
  else if (name === 'radio_repeater') line(s.radios.second, amber, height * 0.62)
  else if (name === 'radio_ultra') line(s.radios.second, amber)
  else if (name === 'radio_very') line(s.radios.third, amber)
  else if (name === 'radio_multiband') {
    if (!s.radios.first) return
    text(c, s.radios.first, 368, 216, 110, green, 'center')
    text(c, 'TR', 30, 60, 48, green)
    text(c, 'COM 1', width - 30, 60, 48, green, 'right')
    text(c, 'MAN', 30, 372, 48, green)
    text(c, 'SQ ON', width - 30, 372, 48, green, 'right')
  } else line(name === 'beacon' ? s.beacon : s.landing, amber)
}

// scope is the radar warning receiver's: a dot and four bars at the middle, one of
// them ticking, and each radar heard by its letters, nearer the middle the worse it is.
function scope(c: Context, s: State): void {
  const M = SIZE.threat_scope.width / 2, green = '#46ff5e', faint = '#2c5a38'
  for (const radius of [318, 206, 62]) ring(c, M, M, radius, faint, 3)
  for (let k = 0; k < 36; k++) {
    const a = (k * Math.PI) / 18, sin = Math.sin(a), cos = Math.cos(a), inner = k % 9 ? 300 : 62
    lines(c, [[M + sin * 318, M - cos * 318], [M + sin * inner, M - cos * inner]], faint, 3)
  }
  if (!s.countermeasures.receiver) return
  c.fillStyle = green
  c.fillRect(M - 4, M - 4, 8, 8)
  for (const [a, b] of [[1, 0], [0, 1], [-1, 0], [0, -1]]) lines(c, [[M + a * 20, M + b * 20], [M + a * 46, M + b * 46]], green, 5)
  lines(c, [[M + 46, M], [M + 46, M + (s.clock % 1 < 0.5 ? -14 : 14)]], green, 5)
  const order = { launch: 0, lock: 1, search: 2 }, first = [...s.threats].sort((a, b) => order[a.level] - order[b.level])[0]
  for (const one of s.threats) {
    const far = { search: 262, lock: 150, launch: 118 }[one.level], x = M + Math.sin(one.bearing) * far, y = M - Math.cos(one.bearing) * far
    text(c, one.letters, x, y, 52, green, 'center')
    if (one.airborne) lines(c, [[x - 26, y - 30], [x, y - 50], [x + 26, y - 30]], green, 5)
    if (one.level === 'launch' && s.clock % 0.5 < 0.3) ring(c, x, y, 50, green, 5)
    if (one === first) lines(c, [[x, y - 58], [x + 58, y], [x, y + 58], [x - 58, y]], green, 5, true)
  }
}
