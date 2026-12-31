// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the F-16C's screens show (claude/plans/air-f16.md, Displays): the two colour
// displays with twenty buttons each, the data entry display, the threat scope and
// the dispenser's counters. A photo of the maker's trainer repeats the radar page,
// the stores page, the threat scope and the data entry rows, and its brochure the
// targeting pod's page (tools/f16/references.json, lm-instructor-station and
// lm-viper-upgrade): where labels, blocks and symbols stand and their colours were
// measured there, and the pod's box and NOT SOI on dvids880245. What works the pod's page,
// its manual gain and what it says as the pod warms up follow a guide to a simulation of
// the jet (chucks-f16). The map page, the emitters' page, the HARM's, the menu, the symbols
// of contacts and what the other buttons do beyond their labels are guesses.
//
// Pure: the engine says how the jet stands and gives a context for each screen, and
// press and strike answer what a key asks of the jet.

import type { Zone } from './falcon-hud'
import { box, lines, text, type Context as Plain } from './panorama'

export type Context = Plain & { globalAlpha: number; lineJoin: CanvasLineJoin; drawImage: (picture: CanvasImageSource, x: number, y: number, width: number, height: number) => void }

const D = Math.PI / 180
const FEET = 1 / 0.3048, KNOTS = 1 / 0.514444, MILES = 1 / 1852, POUNDS = 2.20462

export type Page = 'FCR' | 'HSD' | 'SMS' | 'WPN' | 'HAD' | 'TGP' | ''
export const PAGES: Page[] = ['FCR', 'HSD', 'SMS', 'WPN', 'HAD', 'TGP']
export const HARM = 'AG88' // as the stores page writes it (guessed)
export type Side = 'left' | 'right'
export type Edge = 'top' | 'right' | 'bottom' | 'left'

// SIZE is each screen's dots: a large display's thousand, and ten to a millimetre
// of glass on the small ones.
export const SIZE = {
  display: { width: 1000, height: 1000 }, data_entry: { width: 889, height: 318 }, threat_scope: { width: 711, height: 711 }, dispenser_readout: { width: 755, height: 237 },
}

export interface Contact {
  name: string // what press answers with
  north: number // m from the jet
  east: number
  altitude: number // m
  heading: number // rad from north
  speed: number // m/s
  closure: number // m/s, + closing
  kind: 'friend' | 'unknown' | 'hostile'
  source: 'radar' | 'link'
  chosen: boolean // the one the weapons are pointed at
}
export interface Emitter {
  name: string // what press answers with
  letters: string // what the scope writes: a radar's number, or letters
  bearing: number // rad off the nose, clockwise
  place: { north: number; east: number } | null // m from the jet, once the targeting system has worked it out
  level: 'search' | 'lock' | 'launch'
  airborne: boolean
  chosen: boolean
}
// Store is what a station carries: its launcher or rack and what hangs there, as
// the display writes them.
export interface Store { station: number; launcher: string; name: string; count: number; use: 'air' | 'ground' | '' } // what it is let go at, '' for a tank or an empty station
// Pod is the targeting pod with its power on (pod.ts), as its page shows it.
export interface Pod {
  power: 'warming' | 'standby' | 'operating'
  mode: 'A-A' | 'A-G'
  looks: boolean // working, with its head out
  masked: boolean // the jet is in its way
  picture: CanvasImageSource | null // a square; none while it sees nothing
  narrow: boolean
  zoom: number
  polarity: 'WHOT' | 'BHOT' | 'TV'
  track: 'AREA' | 'POINT' | 'INR' | '' // '' while it follows what the jet points it at
  gain: { gain: number; level: number } | null // set by hand, each 0 to 1; null while it sets its own
  laser: { armed: boolean; firing: boolean; code: number }
  range: number | null // m
  measured: boolean // by the laser
  bearing: number // rad off the nose, + right
  elevation: number // rad, + up
  half: { x: number; y: number } | null // the tracked thing's box, shares of the picture's half
}
export interface State {
  clock: number // s since midnight, UTC
  heading: number // rad
  pitch: number
  roll: number // rad, + right wing down
  altitude: number // m
  groundspeed: number // m/s
  mode: 'NAV' | 'GUN' | 'MSL' | 'AG'
  arm: 'ARM' | 'SIM' | 'OFF'
  radar: { mode: 'RWS' | 'TWS' | 'STT' | 'ACM' | 'GM'; silent: boolean; half: number; bars: number; azimuth: number; elevation: number } // rad: half its width, where the antenna points
  cursor: { azimuth: number; range: number; low: number; high: number } | null // rad, m, and the heights the scan covers there, m
  contacts: Contact[]
  zone: Zone | null
  stores: Store[]
  gun: number // rounds left
  weapon: string // the store selected, "gun" or ""
  station: number // the station it goes from next, 0 for none
  emitters: Emitter[]
  pod: Pod | null
  route: { number: number; north: number; east: number }[] // m from the jet
  steer: { number: number; bearing: number; range: number; time: number; altitude: number } | null // rad from north, m, s, m
  floor: number // m: the height the radar altimeter warns at
  fuel: { left: number; flow: number; bingo: number } // kg, kg/s, kg
  radios: [string, string]
  code: string // the transponder's
  countermeasures: { chaff: number; flares: number; low: number; on: boolean }
}

// Display is one of the two: a page on each of three buttons, the one shown, and
// whether the menu stands over it.
export interface Display { pages: [Page, Page, Page]; chosen: 0 | 1 | 2; menu: boolean; plain: boolean }
export interface Displays {
  left: Display
  right: Display
  sensor: Side // the display the hands' controls work on
  range: { radar: number; map: number; emitters: number } // nautical miles
  centred: boolean
  coupled: boolean // the map's range follows the radar's
  hunter: boolean // the pod that finds radars is aboard: without it there is no HAD page
  entry: Entry
}
export type Topic = 'CNI' | 'ALOW' | 'STPT' | 'CRUS' | 'TIME' | 'COM1' | 'COM2' | 'IFF' | 'LIST'
export interface Entry { topic: Topic; typed: string; wrong: boolean }
export const fresh = (hunter = true): Displays => ({
  hunter, left: { pages: hunter ? ['FCR', 'HAD', 'TGP'] : ['FCR', 'TGP', ''], chosen: 0, menu: false, plain: false }, right: { pages: ['HSD', 'SMS', 'WPN'], chosen: 0, menu: false, plain: false },
  sensor: 'left', range: { radar: 40, map: 40, emitters: 40 }, centred: false, coupled: true, entry: { topic: 'CNI', typed: '', wrong: false },
})

// Light is what the rocker switches at a display's corners set, each from 0 to 1: how
// bright it is as a whole, how bright its symbols, how dark its picture's black is and
// how strongly the radar's returns stand on its page. On the pod's page the last is the
// pod's own manual gain instead (falcon-station.ts). The words are the legends'; what each does at which setting is guessed,
// the contrast after the F/A-18C's (engine.ts screen_contrast).
export interface Light { bright: number; symbol: number; contrast: number; gain: number }
export const LIGHT: Readonly<Light> = { bright: 1, symbol: 1, contrast: 1, gain: 1 }
export const ROCKERS = Object.keys(LIGHT) as (keyof Light)[]
// rock takes a rocker one press up or down, a tenth, and holds it at its ends.
export function rock(light: Light, name: keyof Light, way: number): void {
  light[name] = Math.max(0, Math.min(10, Math.round(light[name] * 10) + Math.sign(way))) / 10
}

const RANGES = [5, 10, 20, 40, 80, 160]
const other = (side: Side): Side => (side === 'left' ? 'right' : 'left')
const step = (range: number, up: boolean) => RANGES[Math.max(0, Math.min(RANGES.length - 1, RANGES.indexOf(range) + (up ? 1 : -1)))]
export const shown = (d: Display): Page => d.pages[d.chosen]
// aimed tells whether the hands' controls work the targeting pod: its page has them.
export const aimed = (d: Displays): boolean => shown(d[d.sensor]) === 'TGP' && !d[d.sensor].menu
// span is the map's range: the radar's own while coupled to it.
export const span = (d: Displays): number => (d.coupled ? d.range.radar : d.range.map)

// ---- keys ----

// MENU is where each page stands on the menu.
const MENU: { page: Page; edge: Edge; number: number }[] = [
  { page: 'FCR', edge: 'left', number: 1 }, { page: 'TGP', edge: 'left', number: 2 }, { page: 'HAD', edge: 'left', number: 3 },
  { page: 'SMS', edge: 'right', number: 1 }, { page: 'HSD', edge: 'right', number: 2 }, { page: 'WPN', edge: 'right', number: 3 },
]

// offered tells whether the jet has what a page shows.
const offered = (d: Displays, page: Page) => page !== 'HAD' || d.hunter

// press takes a button beside a display, counted from the left or the top, and
// answers what it asks of the jet, or "" where it only changes the display.
export function press(d: Displays, s: State, side: Side, edge: Edge, number: number): string {
  const one = d[side], page = shown(one)
  if (edge === 'bottom') {
    if (number === 1) {
      ;[d.left, d.right] = [d.right, d.left]
      d.sensor = other(d.sensor)
    } else if (number === 5) {
      if (page === 'SMS' && !one.menu) return 'jettison'
      one.plain = !one.plain
    } else if (number - 2 === one.chosen) one.menu = !one.menu
    else {
      one.chosen = (number - 2) as 0 | 1 | 2
      one.menu = false
    }
    return ''
  }
  if (one.menu) {
    const pick = MENU.find((m) => m.edge === edge && m.number === number && offered(d, m.page))
    if (!pick) return ''
    // each page stands on one button only: the button that had it takes what it replaces
    for (const each of [d.left, d.right]) each.pages = each.pages.map((p) => (p === pick.page ? page : p)) as Display['pages']
    one.pages[one.chosen] = pick.page
    one.menu = false
    return ''
  }
  const arrows = edge === 'left' && number <= 2
  if (page === 'FCR') {
    if (arrows) d.range.radar = step(d.range.radar, number === 1)
    else if (edge === 'left' && number === 3) return 'radar width'
    else if (edge === 'left' && number === 4) return 'radar bars'
    else if (edge === 'top' && number === 2) return s.radar.mode === 'GM' ? '' : 'radar mode'
    else if (edge === 'top' && number === 4) return 'radar silent'
  } else if (page === 'HSD') {
    if (arrows && !d.coupled) d.range.map = step(d.range.map, number === 1)
    else if (edge === 'top' && number === 1) d.centred = !d.centred
    else if (edge === 'top' && number === 2) {
      d.range.map = span(d)
      d.coupled = !d.coupled
    }
  } else if (page === 'HAD') {
    if (arrows) d.range.emitters = step(d.range.emitters, number === 1)
    else if (edge === 'right' && s.emitters[number - 1]) return `emitter ${s.emitters[number - 1].name}`
  } else if (page === 'WPN' && harms(s).length) {
    if (edge === 'top' && number === 1) return `weapon ${HARM}`
    if (edge === 'right' && s.emitters[number - 1]) return `emitter ${s.emitters[number - 1].name}`
  } else if (page === 'SMS') {
    if (edge === 'left' && number === 1) return 'weapon gun'
    if (edge === 'right' && number === 1) {
      const next = following(s)
      return next ? `weapon ${next}` : ''
    }
  } else if (page === 'TGP' && s.pod) {
    if (edge === 'top') return ['pod mode', '', 'pod field', '', ''][number - 1]
    if (edge === 'right' && number === 1) return 'pod camera'
    if (edge === 'left' && number === 3) return 'pod gain'
    if (edge === 'left' && number > 3 && s.pod.gain) return `pod level ${number === 4 ? 'up' : 'down'}`
  }
  return ''
}
// harms are the stations that still hold a HARM.
const harms = (s: State) => s.stores.filter((r) => r.name === HARM && r.count > 0)

// following is the store after the one selected, by station, of those the mode lets
// go: bombs against the ground, missiles in any other. "" with none.
function following(s: State): string {
  const names = [...new Set([...s.stores].sort((a, b) => a.station - b.station).filter((r) => r.count > 0 && r.use === (s.mode === 'AG' ? 'ground' : 'air')).map((r) => r.name))]
  return names[(names.indexOf(s.weapon) + 1) % names.length] ?? ''
}

// TOPICS is what each key of the up-front panel opens; digits do so only from the
// first page.
const TOPICS: Record<string, Topic> = { digit_2: 'ALOW', digit_4: 'STPT', digit_5: 'CRUS', digit_6: 'TIME', radio_first: 'COM1', radio_second: 'COM2', identify: 'IFF', list: 'LIST' }
const LENGTH: Partial<Record<Topic, number>> = { ALOW: 5, STPT: 2, COM1: 5, COM2: 5, IFF: 4 }

// strike takes a key of the up-front panel, by its name in the cockpit's file, and
// answers what it asks of the jet, or "". way is the four-way switch's: + up and to
// SEQ, - down and to RTN.
export function strike(d: Displays, s: State, key: string, way = 1): string {
  const e = d.entry
  const open = (topic: Topic) => {
    d.entry = { topic, typed: '', wrong: false }
    return ''
  }
  if (key === 'entry_lateral') return way < 0 ? open('CNI') : ''
  if (key === 'entry_vertical' || key === 'list_step') return e.topic === 'CNI' || e.topic === 'STPT' ? `steer ${way > 0 ? 'next' : 'previous'}` : ''
  if (key === 'mode_air') return s.mode === 'MSL' ? 'mode NAV' : 'mode MSL'
  if (key === 'mode_ground') return s.mode === 'AG' ? 'mode NAV' : 'mode AG'
  if (!key.startsWith('digit_') && TOPICS[key]) return open(e.topic === TOPICS[key] ? 'CNI' : TOPICS[key])
  const digit = key.startsWith('digit_') ? key.slice(6) : ''
  if (digit && (e.topic === 'CNI' || e.topic === 'LIST')) return TOPICS[key] ? open(TOPICS[key]) : ''
  const most = LENGTH[e.topic]
  if (!most) return ''
  if (digit) {
    e.wrong = false
    if (e.typed.length < most) e.typed += digit
  } else if (key === 'recall') {
    e.typed = e.wrong ? '' : e.typed.slice(0, -1)
    e.wrong = false
  } else if (key === 'enter' && e.typed) {
    const act = asked(e, s)
    if (act) e.typed = ''
    e.wrong = !act
    return act
  }
  return ''
}
// asked is what an entry means, or "" for one the jet cannot take.
function asked(e: Entry, s: State): string {
  const value = Number(e.typed)
  if (e.topic === 'ALOW') return value <= 50000 ? `floor ${value}` : '' // feet
  if (e.topic === 'STPT') return s.route.some((p) => p.number === value) ? `steer ${value}` : ''
  if (e.topic === 'IFF') return /^[0-7]{4}$/.test(e.typed) ? `code ${e.typed}` : ''
  const whole = e.typed.padEnd(5, '0'), megahertz = Number(whole) / 100 // 30500 is 305.00
  const [low, high] = e.topic === 'COM1' ? [225, 400] : [116, 152]
  return megahertz >= low && megahertz < high && e.typed.length >= 3 ? `radio ${e.topic === 'COM1' ? 1 : 2} ${whole.slice(0, 3)}.${whole.slice(3)}` : ''
}

// ---- drawing ----

const C = { back: '#04060a', white: '#eef2f4', blue: '#3a46e6', cyan: '#36cfe2', green: '#4dea5c', yellow: '#ffdc3a', red: '#ff3f38', dim: '#7d868c' }
const TEXT = 34, SMALL = 28
const UNDER = 0.8 // of the pod's picture's brightness, so that the white over it is made out (guessed)
const BOLD = 3, EDGE = 4 // how much heavier a symbol's strokes are over it, and the black round each (guessed, as they read best over greys and white at the size the seat shows)
const VEIL = '#5e5e5e', MOST = 0.75 // the grey a picture's black rises to as its contrast falls, and how much of it at the least
const digits = (value: number, width: number) => String(Math.round(value)).padStart(width, '0')
const turned = (radians: number) => ((radians / D) % 360 + 360) % 360
const wrap = (radians: number) => Math.atan2(Math.sin(radians), Math.cos(radians))
const tenth = (value: number) => value.toFixed(1) // i18n-format-ok: the jet's own display
const hours = (time: number) => [time / 3600, (time / 60) % 60, time % 60].map((v) => digits(Math.floor(v), 2)).join(':')
const SLOT = (number: number) => 500 + (number - 3) * 171
// spot is where a button's label stands, as the photo has them but for those along the
// top and the sides: the frame stands 6 mm proud of the glass and hides 17 of it along
// the top and 10 along the side toward the pilot from the seat
const spot = (edge: Edge, number: number) => ({ x: edge === 'left' ? 24 : edge === 'right' ? 976 : SLOT(number), y: edge === 'top' ? 42 : edge === 'bottom' ? 966 : SLOT(number) })

function label(c: Context, edge: Edge, number: number, words: string, on = false): void {
  if (!words) return
  const at = spot(edge, number), align = edge === 'left' ? 'left' : edge === 'right' ? 'right' : 'center', rows = words.split('\n')
  if (on) {
    const wide = words.length * 19 + 14, middle = edge === 'left' ? at.x + wide / 2 - 7 : edge === 'right' ? at.x - wide / 2 + 7 : at.x
    c.fillStyle = C.white
    c.fillRect(middle - wide / 2, at.y - 22, wide, 42)
  }
  c.save()
  if (on) c.globalAlpha = 1 // letters cut out of their block stay dark however dim it is
  rows.forEach((row, i) => text(c, row, at.x, at.y + (i - (rows.length - 1) / 2) * 42, TEXT, on ? C.back : C.white, align))
  c.restore()
}
function ring(c: Context, x: number, y: number, radius: number, colour: string, width = 2.5): void {
  c.beginPath()
  c.arc(x, y, radius, 0, Math.PI * 2)
  c.strokeStyle = colour
  c.lineWidth = width
  c.stroke()
}
function clipped(c: Context, run: () => void): void {
  c.save()
  c.beginPath()
  c.rect(70, 60, 860, 860)
  c.clip()
  run()
  c.restore()
}
// scale is the range between its two arrows at the left.
function scale(c: Context, range: number, arrows = true): void {
  if (arrows) for (const [y, way] of [[222, -1], [318, 1]]) lines(c, [[36, y - way * 12], [60, y - way * 12], [48, y + way * 14]], C.white, 3, true)
  text(c, String(range), 48, 270, TEXT, C.white, 'center')
}

const COLOUR = { friend: C.green, unknown: C.yellow, hostile: C.red }
// contact is one aircraft: a circle for a friend, a square not known, a triangle for
// a hostile, solid where the jet's own radar holds it, a line the way it flies as
// long as a minute's run, its height in thousands of feet on the side clear of it.
function contact(c: Context, one: Contact, x: number, y: number, heading: number, run: number): void {
  const colour = COLOUR[one.kind], r = 13
  c.fillStyle = colour
  c.beginPath()
  if (one.kind === 'friend') c.arc(x, y, r, 0, Math.PI * 2)
  else if (one.kind === 'unknown') c.rect(x - r, y - r, r * 2, r * 2)
  else [[0, -r * 1.2], [r * 1.1, r * 0.8], [-r * 1.1, r * 0.8]].forEach(([a, b], i) => (i ? c.lineTo(x + a, y + b) : c.moveTo(x + a, y + b)))
  c.closePath()
  c.strokeStyle = colour
  c.lineWidth = 3
  if (one.source === 'radar') c.fill()
  c.stroke()
  const long = Math.max(24, Math.min(90, run)), sin = Math.sin(heading), cos = Math.cos(heading)
  lines(c, [[x + sin * r * 1.2, y - cos * r * 1.2], [x + sin * long, y - cos * long]], colour, 3)
  text(c, digits((one.altitude * FEET) / 1000, 2), x, y + (cos < -0.5 ? -42 : 42), SMALL, colour, 'center')
  if (one.chosen) ring(c, x, y, 26, C.white, 3)
}

// horizon is the pair of blue lines, their outer ends turned toward the ground.
function horizon(c: Context, s: State): void {
  c.save()
  c.translate(500, 495)
  c.rotate(-s.roll)
  const y = Math.max(-330, Math.min(330, (s.pitch / D) * 7))
  for (const side of [-1, 1]) lines(c, [[side * 56, y], [side * 275, y], [side * 275, y + 30]], C.blue, 9)
  c.restore()
}

// SCOPE is the radar page's field: 60 degrees each side across, range upward.
const SCOPE = { half: 430, foot: 900, top: 90 }
export function placed(d: Displays, azimuth: number, range: number): { x: number; y: number } {
  return { x: 500 + (azimuth / (60 * D)) * SCOPE.half, y: SCOPE.foot - ((range * MILES) / d.range.radar) * (SCOPE.foot - SCOPE.top) }
}

function radar(c: Context, d: Displays, s: State, plain: boolean, gain: number): void {
  const r = s.radar
  horizon(c, s)
  scale(c, d.range.radar)
  label(c, 'top', 4, 'OVRD', r.silent)
  if (!plain) label(c, 'top', 5, 'CNTL')
  if (r.silent) return label(c, 'top', 1, 'STBY')
  label(c, 'top', 1, r.mode === 'GM' ? 'GM' : 'CRM')
  if (r.mode !== 'GM') label(c, 'top', 2, r.mode)
  if (!plain) label(c, 'top', 3, 'NORM')
  label(c, 'left', 3, `A\n${Math.round(r.half / D / 10)}`)
  label(c, 'left', 4, `${r.bars}\nB`)
  for (const k of [-2, -1, 0, 1, 2]) {
    lines(c, [[500 + k * 143, 900], [500 + k * 143, k ? 912 : 920]], C.white)
    lines(c, [[70, 500 + k * 100], [k ? 82 : 90, 500 + k * 100]], C.white)
  }
  // where the antenna points: a mark under the azimuth's ticks, one beside the elevation's
  const x = 500 + (Math.max(-60 * D, Math.min(60 * D, r.azimuth)) / (60 * D)) * 430, y = 500 - (Math.max(-60 * D, Math.min(60 * D, r.elevation)) / (60 * D)) * 300
  lines(c, [[x - 14, 934], [x, 914], [x + 14, 934]], C.cyan, 4)
  lines(c, [[96, y - 14], [76, y], [96, y + 14]], C.cyan, 4)
  if (r.half < 59 * D && r.mode !== 'STT')
    for (const side of [-1, 1]) {
      const edge = 500 + ((side * r.half) / (60 * D)) * 430
      lines(c, [[edge, 90], [edge, 900]], C.dim, 2)
    }
  clipped(c, () => {
    const level = c.globalAlpha
    c.globalAlpha = level * gain
    for (const one of s.contacts) {
      if (one.source !== 'radar') continue
      const azimuth = wrap(Math.atan2(one.east, one.north) - s.heading), at = placed(d, azimuth, Math.hypot(one.north, one.east))
      if (Math.abs(azimuth) <= 62 * D) contact(c, one, at.x, at.y, one.heading - s.heading, ((one.speed * 60 * MILES) / d.range.radar) * 800)
    }
    c.globalAlpha = level
    if (s.cursor) {
      const at = placed(d, s.cursor.azimuth, s.cursor.range)
      for (const side of [-1, 1]) lines(c, [[at.x + side * 18, at.y - 24], [at.x + side * 18, at.y + 24]], C.white, 4)
      text(c, digits((s.cursor.high * FEET) / 1000, 2), at.x + 32, at.y - 16, SMALL, C.white)
      text(c, digits((s.cursor.low * FEET) / 1000, 2), at.x + 32, at.y + 18, SMALL, C.white)
    }
  })
  const lock = s.contacts.find((one) => one.chosen)
  if (lock) {
    // how it is seen (its tail 0, its nose 18), its heading, its speed and how fast it closes
    const seen = wrap(Math.atan2(-lock.east, -lock.north) - lock.heading) / D, aspect = Math.round((180 - Math.abs(seen)) / 10)
    const words = [`${digits(18 - aspect, 2)}${seen >= 0 ? 'R' : 'L'}`, digits(Math.round(turned(lock.heading)) % 360, 3), digits(lock.speed * KNOTS, 3), String(Math.round(lock.closure * KNOTS))]
    words.forEach((word, i) => text(c, word, 300 + i * 150, 78, TEXT, C.white, 'center'))
    if (s.zone) {
      const at = (range: number) => Math.max(SCOPE.top, placed(d, 0, range).y), z = s.zone
      lines(c, [[930, at(z.most)], [908, at(z.most)], [908, at(z.least)], [930, at(z.least)]], C.white, 4)
      lines(c, [[908, at(z.sure)], [930, at(z.sure)]], C.white, 4)
      const v = at(Math.hypot(lock.north, lock.east))
      lines(c, [[884, v - 14], [902, v], [884, v + 14]], C.white, 4)
    }
  }
}

// map is the world from above, the way the jet points up: rings at a third, two and
// the whole of its range, the route, what the radar and the link hold, the emitters
// worked out and the ground's own dangers.
function map(c: Context, d: Displays, s: State, plain: boolean): void {
  const range = span(d), y = d.centred ? 490 : 720, whole = d.centred ? 390 : 600
  label(c, 'top', 1, d.centred ? 'CEN' : 'DEP')
  label(c, 'top', 2, d.coupled ? 'CPL' : 'DCPL')
  if (!plain) {
    label(c, 'top', 3, 'NORM')
    label(c, 'top', 5, 'CNTL')
  }
  scale(c, range, !d.coupled)
  const at = (north: number, east: number) => {
    const bearing = Math.atan2(east, north) - s.heading, far = ((Math.hypot(north, east) * MILES) / range) * whole
    return { x: 500 + Math.sin(bearing) * far, y: y - Math.cos(bearing) * far }
  }
  clipped(c, () => {
    for (const k of [1, 2, 3]) ring(c, 500, y, (whole * k) / 3, C.dim)
    for (let k = 0; k < 4; k++) {
      const a = (k * Math.PI) / 2 - s.heading, r = (whole * 2) / 3, sin = Math.sin(a), cos = Math.cos(a)
      lines(c, [[500 + sin * r, y - cos * r], [500 + sin * (r + (k ? 18 : 40)), y - cos * (r + (k ? 18 : 40))]], C.white, k ? 3 : 6)
    }
    if (!s.radar.silent)
      for (const side of [-1, 1]) {
        const a = side * s.radar.half, far = (d.range.radar / range) * whole
        lines(c, [[500, y], [500 + Math.sin(a) * far, y - Math.cos(a) * far]], C.cyan, 3)
      }
    const legs = s.route.map((p) => at(p.north, p.east))
    if (legs.length > 1) lines(c, legs.map((p) => [p.x, p.y]), C.white, 2)
    s.route.forEach((p, i) => {
      ring(c, legs[i].x, legs[i].y, 11, C.white, 3)
      if (p.number !== s.steer?.number) return
      c.fillStyle = C.white
      c.fill()
    })
    for (const one of s.emitters) {
      if (!one.place) continue
      const p = at(one.place.north, one.place.east)
      text(c, one.letters, p.x, p.y, TEXT, one.level === 'search' ? C.yellow : C.red, 'center')
    }
    for (const one of s.contacts) {
      const p = at(one.north, one.east)
      contact(c, one, p.x, p.y, one.heading - s.heading, ((one.speed * 60 * MILES) / range) * whole)
    }
    lines(c, [[500, y - 22], [500, y + 30]], C.cyan, 5)
    lines(c, [[474, y], [526, y]], C.cyan, 5)
    lines(c, [[486, y + 28], [514, y + 28]], C.cyan, 5)
  })
}

// STATION is where each station's block stands on the stores page, the place of its
// first row's left end, and how many rows it has.
const STATION: Record<number, [number, number, number]> = { 5: [395, 72, 3], 4: [195, 322, 3], 6: [555, 322, 3], 3: [95, 462, 3], 7: [660, 462, 3], 2: [22, 632, 2], 8: [760, 632, 2], 1: [22, 772, 2], 9: [760, 772, 2] }
function stores(c: Context, s: State): void {
  label(c, 'top', 1, s.mode === 'NAV' ? 'STBY' : s.mode === 'MSL' ? 'AAM' : s.mode === 'AG' ? 'A-G' : 'GUN')
  label(c, 'top', 5, 'INV', true)
  text(c, `${digits(s.gun / 10, 2)}GUN`, 24, 178, TEXT, C.white)
  text(c, 'PGU28', 24, 222, TEXT, C.white)
  if (s.weapon === 'gun') box(c, 6, 152, 118, 96, C.white, 3)
  for (const [station, [x, y, rows]] of Object.entries(STATION)) {
    const one = s.stores.find((r) => r.station === Number(station))
    const words = [one?.launcher ? `1 ${one.launcher}` : '', one && one.count > 0 ? `${one.count} ${one.name}` : ''].filter(Boolean)
    for (let i = 0; i < rows; i++)
      if (words[i]) text(c, words[i], x, y + i * 47, TEXT, C.white)
      else lines(c, [[x, y + i * 47], [x + (rows > 2 ? 235 : 200), y + i * 47]], C.white, 5)
    if (s.station === Number(station)) box(c, x - 10, y - 27, 250, rows * 47 + 6, C.white, 3)
  }
  const sum = s.stores.filter((r) => r.name === s.weapon).reduce((total, r) => total + r.count, 0)
  if (s.weapon && s.weapon !== 'gun') label(c, 'right', 1, `${sum}${s.weapon}`)
  text(c, s.arm === 'ARM' ? 'RDY' : s.arm === 'SIM' ? 'SIM' : 'SAF', 500, 900, TEXT, C.white, 'center')
}

// emitters is the page of the targeting system for radars: each it has worked out,
// on the map's own rings, and the first five beside the right's buttons.
function emitters(c: Context, d: Displays, s: State): void {
  const y = 760, whole = 640, range = d.range.emitters
  label(c, 'top', 1, 'HAD')
  label(c, 'top', 5, 'CNTL')
  scale(c, range)
  clipped(c, () => {
    for (const k of [1, 2]) ring(c, 500, y, (whole * k) / 2, C.dim)
    for (const one of s.emitters) {
      if (!one.place) continue
      const bearing = Math.atan2(one.place.east, one.place.north) - s.heading, far = ((Math.hypot(one.place.north, one.place.east) * MILES) / range) * whole
      const x = 500 + Math.sin(bearing) * far, v = y - Math.cos(bearing) * far
      text(c, one.letters, x, v, TEXT, one.level === 'search' ? C.yellow : C.red, 'center')
      if (one.chosen) box(c, x - 34, v - 26, 68, 50, C.white, 3)
    }
    lines(c, [[500, y - 22], [500, y + 30]], C.cyan, 5)
    lines(c, [[474, y], [526, y]], C.cyan, 5)
  })
  s.emitters.slice(0, 5).forEach((one, i) => label(c, 'right', i + 1, one.letters, false))
}

// weapon is the HARM's page: how many are left, the station the next goes from and
// whether it can, and above a scale of the bearings ahead what the warning receiver
// hears there, the first five beside the right's buttons. The missile's own seeker
// has nothing here: it has none yet. The page's layout is guessed.
const AHEAD = 60 * D // rad either side of the nose
function weapon(c: Context, s: State): void {
  const held = harms(s), at = (bearing: number) => 500 + (bearing / AHEAD) * 380
  if (!held.length) return text(c, 'OFF', 500, 480, 60, C.white, 'center')
  const chosen = s.weapon === HARM
  label(c, 'top', 1, 'HARM', chosen)
  lines(c, [[at(-AHEAD), 560], [at(AHEAD), 560]], C.dim, 3)
  for (const mark of [-2, -1, 0, 1, 2]) {
    lines(c, [[at((mark * AHEAD) / 2), 545], [at((mark * AHEAD) / 2), 575]], C.dim, 3)
    text(c, String(Math.abs(mark * 30)), at((mark * AHEAD) / 2), 606, SMALL, C.dim, 'center')
  }
  for (const one of s.emitters) {
    const bearing = wrap(one.bearing)
    if (Math.abs(bearing) > AHEAD) continue
    text(c, one.letters, at(bearing), 500, TEXT, one.level === 'search' ? C.yellow : C.red, 'center')
    if (one.chosen) box(c, at(bearing) - 34, 474, 68, 50, C.white, 3)
  }
  text(c, `${held.reduce((sum, r) => sum + r.count, 0)} ${HARM}`, 500, 720, TEXT, C.white, 'center')
  text(c, `STA ${chosen && s.station ? s.station : held[0].station}`, 500, 770, TEXT, C.white, 'center')
  text(c, !chosen ? 'STBY' : s.arm === 'ARM' ? 'RDY' : s.arm === 'SIM' ? 'SIM' : 'SAF', 500, 840, TEXT, C.white, 'center')
  s.emitters.slice(0, 5).forEach((one, i) => label(c, 'right', i + 1, one.letters, one.chosen))
}

// nine writes a share as the pod's manual gain is written, 0 to 9.
export const NINE = 9
const nine = (share: number) => String(Math.round(share * NINE))

// pod is what stands over the targeting pod's picture. With no picture it says why.
function pod(c: Context, s: State, sensor: boolean, plain: boolean): void {
  const p = s.pod
  if (!p) return text(c, 'OFF', 500, 480, 60, C.white, 'center')
  label(c, 'top', 1, p.power === 'operating' ? p.mode : 'STBY')
  if (!sensor) text(c, 'NOT SOI', 500, 230, 44, C.yellow, 'center')
  if (p.power === 'warming') text(c, 'NOT TIMED OUT', 500, 300, TEXT, C.white, 'center')
  if (!p.looks) return
  if (p.masked) text(c, 'MASK', 500, 300, 44, C.yellow, 'center')
  label(c, 'top', 2, 'LSR', p.laser.armed && (!p.laser.firing || s.clock % 0.5 < 0.3))
  label(c, 'top', 3, p.narrow ? 'NARO' : 'WIDE')
  text(c, `${tenth(p.zoom)}X`, 500, 82, TEXT, C.white, 'center')
  if (!plain) label(c, 'top', 5, 'CNTL')
  text(c, p.polarity, 976, 158, TEXT, C.white, 'right')
  for (const [a, b] of [[1, 0], [0, 1], [-1, 0], [0, -1]]) lines(c, [[500 + a * 36, 490 + b * 36], [500 + a * 170, 490 + b * 130]], C.white, 3)
  for (const a of [-1, 1]) for (const b of [-1, 1]) lines(c, [[500 + a * 190, 490 + b * 145], [500 + a * 225, 490 + b * 145], [500 + a * 225, 490 + b * 110]], C.white, 3)
  if (p.half) box(c, 500 - p.half.x * 500, 490 - p.half.y * 500, p.half.x * 1000, p.half.y * 1000, C.white, 3)
  // where the pod looks: up for ahead, out from the middle as it looks further down
  const away = Math.min(1, Math.acos(Math.max(-1, Math.min(1, Math.cos(p.elevation) * Math.cos(p.bearing)))) / (150 * D)), size = Math.hypot(Math.sin(p.bearing) * Math.cos(p.elevation), Math.sin(p.elevation)) || 1
  c.fillStyle = C.white
  c.fillRect(500 + ((Math.sin(p.bearing) * Math.cos(p.elevation)) / size) * away * 330 - 9, 490 - (Math.sin(p.elevation) / size) * away * 330 - 9, 18, 18)
  label(c, 'left', 3, p.gain ? 'MGC' : 'AGC')
  if (p.gain) {
    const [up, down] = [spot('left', 4), spot('left', 5)], x = up.x + 22, middle = (up.y + down.y) / 2
    for (const [y, way] of [[up.y, -1], [down.y, 1]]) lines(c, [[x - 18, y - way * 12], [x, y + way * 12], [x + 18, y - way * 12]], C.white, 3, true)
    text(c, `${nine(p.gain.level)}L`, x, middle, TEXT, C.white, 'center')
    text(c, `${nine(p.gain.gain)}G`, up.x, spot('left', 1).y, TEXT, C.white)
  }
  text(c, `${p.polarity === 'TV' ? 'TV' : 'IR'}  ${p.track}`.trim(), 500, 680, TEXT, C.white, 'center')
  text(c, `CODE ${p.laser.code}`, 560, 724, TEXT, C.white, 'center')
  if (p.range !== null) text(c, `${p.measured ? 'L' : 'T'} ${tenth(p.range * MILES)}`, 210, 758, TEXT, C.white)
}

function menu(c: Context, d: Displays, one: Display): void {
  for (const m of MENU) if (offered(d, m.page)) label(c, m.edge, m.number, m.page, m.page === shown(one))
}

// over is the canvas for symbols that lie over a picture: their strokes heavier, or for
// their edges in black, wider still, and as strongly as the canvas stands at.
function over(c: Context, edges: boolean): Context {
  return new Proxy(c as unknown as Record<string, unknown>, {
    get: (own, name: string) => (typeof own[name] === 'function' ? (own[name] as (...list: unknown[]) => unknown).bind(own) : own[name]),
    set: (own, name: string, value) => {
      if (name === 'lineWidth') own[name] = value + BOLD + (edges ? 2 * EDGE : 0)
      else if (!edges) own[name] = value
      else if (name !== 'globalAlpha') own[name] = name === 'fillStyle' || name === 'strokeStyle' ? C.back : value
      return true
    },
  }) as unknown as Context
}

// draw puts a large display's page on its canvas: the black, on the targeting pod's
// page its picture, the contrast over either, and the symbols over that.
export function draw(c: Context, side: Side, d: Displays, s: State, light: Readonly<Light> = LIGHT): void {
  const one = d[side], page = shown(one)
  c.setLineDash([])
  c.fillStyle = C.back
  c.fillRect(0, 0, SIZE.display.width, SIZE.display.height)
  const picture = page === 'TGP' && !one.menu && s.pod?.picture
  c.save()
  c.globalAlpha = UNDER
  if (picture) c.drawImage(picture, 0, 0, SIZE.display.width, SIZE.display.height)
  c.globalAlpha = 1
  if (light.contrast < 1) {
    c.globalAlpha = (1 - light.contrast) * MOST
    c.fillStyle = VEIL
    c.fillRect(0, 0, SIZE.display.width, SIZE.display.height)
  }
  c.globalAlpha = light.symbol
  if (picture && light.symbol > 0) {
    c.lineJoin = 'round' // or the wide edge of a letter's corner is a spike
    for (const edges of [true, false]) symbols(over(c, edges), side, d, s, light.gain) // to be made out over a bright picture
  } else if (light.symbol > 0) symbols(c, side, d, s, light.gain)
  c.restore()
}

function symbols(c: Context, side: Side, d: Displays, s: State, gain: number): void {
  const one = d[side], page = shown(one)
  if (one.menu) menu(c, d, one)
  else if (page === 'FCR') radar(c, d, s, one.plain, gain)
  else if (page === 'HSD') map(c, d, s, one.plain)
  else if (page === 'SMS') stores(c, s)
  else if (page === 'HAD') emitters(c, d, s)
  else if (page === 'WPN') weapon(c, s)
  else if (page === 'TGP') pod(c, s, d.sensor === side, one.plain)
  if (!one.menu && s.steer && page !== 'SMS' && page !== '') text(c, `${digits(Math.round(turned(s.steer.bearing)) % 360, 3)} ${digits(Math.min(999, s.steer.range * MILES), 2)}`, 22, 886, SMALL, C.cyan)
  if (!one.menu && d.sensor === side && (page === 'FCR' || page === 'TGP')) box(c, 14, 22, 972, 968, C.white, 4)
  if (!one.plain || one.menu) label(c, 'bottom', 1, 'SWAP')
  one.pages.forEach((name, i) => (!one.plain || i === one.chosen) && label(c, 'bottom', i + 2, name, i === one.chosen))
  label(c, 'bottom', 5, page === 'SMS' && !one.menu ? 'S-J' : 'DCLT', one.plain && page !== 'SMS')
}

// ---- the data entry display ----

const WIDE = 24
// row lays words at their columns in one of the display's five rows of 24.
function row(...parts: [number, string][]): string {
  const out = Array<string>(WIDE).fill(' ')
  for (const [at, words] of parts) [...words].forEach((letter, i) => at + i < WIDE && (out[at + i] = letter))
  return out.join('')
}
// field is what is being typed, or what stands now, between its stars.
const field = (e: Entry, now: string, width: number) => `*${(e.typed || now).padStart(width)}*`

// entry is the five rows. Where the first page's stand is the film's
// (autogcas-hud); the other pages are guesses.
export function entry(d: Displays, s: State): string[] {
  const e = d.entry, blank = row(), wrong: [number, string][] = e.wrong && s.clock % 0.6 < 0.4 ? [[17, 'ERROR']] : []
  const point = s.steer ? digits(s.steer.number, 1) : ''
  if (e.topic === 'ALOW') return [row([8, 'ALOW'], [21, point]), blank, row([2, 'CARA ALOW'], [12, field(e, String(Math.round((s.floor * FEET) / 10) * 10), 5)], [19, 'FT']), blank, row(...wrong)]
  if (e.topic === 'STPT') {
    const where = s.steer
    if (!where) return [row([2, 'STPT'], [8, field(e, '', 2)], [14, 'MAN']), blank, blank, blank, row(...wrong)]
    return [
      row([2, 'STPT'], [8, field(e, point, 2)], [14, 'MAN']), row([3, 'BRG'], [9, digits(Math.round(turned(where.bearing)) % 360, 3)]), row([3, 'RNG'], [8, tenth(where.range * MILES).padStart(5)], [14, 'NM']),
      row([2, 'ELEV'], [8, String(Math.round(where.altitude * FEET)).padStart(5)], [14, 'FT']), row([3, 'TOS'], [8, hours((s.clock + where.time) % 86400)], ...wrong),
    ]
  }
  if (e.topic === 'CRUS') {
    const left = s.fuel.left * POUNDS, burn = s.steer ? s.fuel.flow * s.steer.time * POUNDS : 0, spare = s.fuel.flow > 0 ? Math.max(0, (s.fuel.left - s.fuel.bingo) / s.fuel.flow) : 0
    return [row([2, 'CRUS'], [8, '*RNG*'], [21, point]), blank, row([2, 'FUEL'], [8, String(Math.round(left / 10) * 10).padStart(6)], [15, 'LBS']), row([2, 'STPT'], [8, String(Math.max(0, Math.round((left - burn) / 10) * 10)).padStart(6)], [15, 'LBS']), row([2, 'BNGO'], [8, hours(Math.min(86399, spare))])]
  }
  if (e.topic === 'TIME') return [row([9, 'TIME'], [21, point]), blank, row([2, 'SYSTEM'], [12, hours(s.clock)]), row([2, 'DELTA TOS'], [12, s.steer ? hours(Math.min(86399, s.steer.time)) : '']), blank]
  if (e.topic === 'COM1' || e.topic === 'COM2') {
    const first = e.topic === 'COM1'
    return [row([2, first ? 'UHF' : 'VHF'], [9, 'MAIN'], [21, point]), blank, row([2, s.radios[first ? 0 : 1]], [12, field(e, '', 5)]), blank, row(...wrong)]
  }
  if (e.topic === 'IFF') return [row([2, 'IFF'], [8, 'ON'], [21, point]), blank, row([2, 'M3'], [6, field(e, s.code, 4)], [14, 'MC']), blank, row(...wrong)]
  if (e.topic === 'LIST') return [row([10, 'LIST'], [21, point]), row([1, '2ALOW'], [9, '4STPT']), row([1, '5CRUS'], [9, '6TIME']), blank, blank]
  return [
    row([1, 'UHF'], [6, s.radios[0]], [14, 'STPT'], [21, point]), blank, row([1, 'VHF'], [6, s.radios[1]], [14, hours(s.clock)]), blank,
    row([0, `M${s.radar.silent ? '  3 ' : '1234'}`], [6, 'C'], [9, s.code], [17, s.steer ? tenth(Math.min(999, s.steer.range * MILES)) : '']),
  ]
}

export function data(c: Context, d: Displays, s: State): void {
  c.setLineDash([])
  c.fillStyle = '#020603'
  c.fillRect(0, 0, SIZE.data_entry.width, SIZE.data_entry.height)
  entry(d, s).forEach((words, i) => [...words].forEach((letter, k) => letter !== ' ' && text(c, letter, 36 + k * 35.5, 44 + i * 57.5, 46, C.green, 'center')))
}

// ---- the threat scope ----

// threats is the scope: two rings and a cross as the photo has them, marks each 15
// degrees, and each emitter's letters on its bearing: far out while it searches,
// inside the ring once it holds the jet, in a ring that flashes when it has fired.
// An airborne one wears a hat, the nearest danger a diamond.
export function threats(c: Context, s: State): void {
  const M = SIZE.threat_scope.width / 2, green = C.green
  c.setLineDash([])
  c.fillStyle = '#020503'
  c.fillRect(0, 0, M * 2, M * 2)
  ring(c, M, M, 300, '#2b7a35', 3)
  ring(c, M, M, 162, '#2b7a35', 3)
  ring(c, M, M, 44, '#2b7a35', 3)
  for (let k = 0; k < 24; k++) {
    const a = (k * Math.PI) / 12, sin = Math.sin(a), cos = Math.cos(a), inner = k % 6 ? 278 : 44
    lines(c, [[M + sin * 300, M - cos * 300], [M + sin * inner, M - cos * inner]], '#2b7a35', 3)
  }
  const order = { launch: 0, lock: 1, search: 2 }
  const first = [...s.emitters].sort((a, b) => order[a.level] - order[b.level])[0]
  for (const one of s.emitters) {
    const far = { search: 230, lock: 118, launch: 96 }[one.level], x = M + Math.sin(one.bearing) * far, y = M - Math.cos(one.bearing) * far
    text(c, one.letters, x, y, 44, green, 'center')
    if (one.airborne) lines(c, [[x - 24, y - 26], [x, y - 44], [x + 24, y - 26]], green, 4)
    if (one.level === 'launch' && s.clock % 0.5 < 0.3) ring(c, x, y, 46, green, 4)
    if (one === first) lines(c, [[x, y - 54], [x + 54, y], [x, y + 54], [x - 54, y]], green, 4, true)
  }
}

// dispenser is the counters over the dispenser's four switches: two for decoys the
// game does not carry, then chaff and flares, LO beside one running out.
export function dispenser(c: Context, s: State): void {
  const { width, height } = SIZE.dispenser_readout
  c.setLineDash([])
  c.fillStyle = '#020603'
  c.fillRect(0, 0, width, height)
  if (!s.countermeasures.on) return
  ;[0, 0, s.countermeasures.chaff, s.countermeasures.flares].forEach((count, i) => {
    const low = i > 1 && count <= s.countermeasures.low
    text(c, `${low ? 'LO' : ''}${String(count).padStart(low ? 3 : 4)}`, (width * (i + 0.5)) / 4, height / 2, 50, C.green, 'center')
  })
}
