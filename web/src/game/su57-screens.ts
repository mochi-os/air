// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the Su-57's screens show (claude/plans/air-su57.md, Cockpit): two large
// ones of two halves each, the small one on the starboard console, the up-front
// panel's and three little windows, in Russian or in English. The flight, engine
// and navigation pages follow Zvezda's films of Sukhoi's own bench (part 3, 722 to
// 744 s), laid out by measuring its frames. The films show no page for fighting:
// the air-to-air, stores and warning pages are guessed after those three, and so
// are what each key does and the small screens.
//
// Pure: the engine says how the jet stands and gives a context for each screen, and
// press answers what a key asks of the jet.

import { long, write } from './su57-letters'

const D = Math.PI / 180
const TURN = Math.PI * 2

export type Language = 'ru' | 'en'
export const MODE = ['navigation', 'far_surface', 'near_surface', 'near_air', 'far_air', 'intercept'] as const
export type Mode = (typeof MODE)[number]
export type Page = 'flight' | 'engines' | 'navigation' | 'air' | 'stores' | 'threats'
export const PAGES: Page[] = ['flight', 'engines', 'navigation', 'air', 'stores', 'threats']
export type Side = 'left' | 'right'
// Place is where the up-front screen takes a number.
export type Place = 'radio_one' | 'radio_two' | 'waypoint' | 'height'
export type Screen = Side | 'small' | 'upfront' | 'pillar' | 'dial' | 'code'

// SIZE is each screen's dots: 5 to a millimetre of glass on the large ones, more
// on the small.
export const SIZE: Record<Screen, { width: number; height: number }> = {
  left: { width: 1300, height: 1000 }, right: { width: 1300, height: 1000 }, small: { width: 510, height: 726 },
  upfront: { width: 752, height: 448 }, pillar: { width: 334, height: 144 }, dial: { width: 304, height: 304 }, code: { width: 440, height: 100 },
}
const HALF = 650, HEAD = 40, FOOT = 960

export interface Contact {
  name: string // what press answers with
  north: number // m from the jet
  east: number
  altitude: number // m
  heading: number // rad from north
  speed: number // m/s
  kind: 'friend' | 'unknown' | 'hostile'
  chosen: boolean // the one the weapons are pointed at
  ranged: boolean // false where the infrared sensor alone has it: its way is known, and how far off it is a guess
}
export interface Threat {
  bearing: number // rad off the nose, clockwise
  name: string // the emitter's own letters or number
  level: 'search' | 'lock' | 'launch'
}
// Zone is where a shot at the chosen contact counts, m: from least to most, and
// within sure even if it turns away.
export interface Zone { least: number; sure: number; most: number }
export interface State {
  language: Language
  mode: Mode
  clock: number // s since midnight, UTC
  heading: number // rad, magnetic
  track: number // rad, the way it goes over the ground
  pitch: number // rad
  roll: number // rad, + right wing down
  slip: number // rad, + nose left of the airflow
  airspeed: number // m/s calibrated
  true: number // m/s through the air
  groundspeed: number // m/s
  mach: number
  limit: number // m/s calibrated: the most it may fly
  load: number // g
  most: number // g: the most and the least since they were last cleared
  least: number
  alpha: number // rad
  altitude: number // m
  radar: number | null // m above the ground; null when the altimeter has none
  minimum: number // m: the height above the ground it warns below
  climb: number // m/s
  engines: { speed: number; heat: number; reheat: boolean }[] // port first: the core's share, C
  fuel: { left: number; capacity: number; flow: number } // kg, kg/s
  hydraulics: [number, number] // shares of full pressure
  electrics: [number, number] // shares: direct and alternating
  cabin: number // m: the height the cabin's air is kept at
  gear: number // 0 up to 1 down and locked
  bays: Record<string, number> // 0 shut to 1 open
  rounds: { station: number; name: string }[] // each missile aboard, by station
  gun: number // rounds left
  weapon: string // the one selected: a missile's name, "gun" or ""
  armed: boolean
  launch: boolean // a missile for the surface is chosen and can go now: it has no zone to judge a shot by
  zone: Zone | null
  radio: [string, string]
  code: string // the transponder's
  cautions: { ru: string; en: string; level: 'warning' | 'caution' | 'advisory' }[]
  contacts: Contact[]
  scan: { on: boolean; azimuth: number; middle: number; elevation: number; range: number } // rad: half its width, its middle and its tilt; m
  threats: Threat[]
  countermeasures: { chaff: number; flares: number; jamming: boolean }
  command: { altitude: number | null; speed: number | null } // the autopilot's or the route's, m and m/s
  director: { pitch: number; roll: number } | null // rad from here to where the autopilot or the route wants the jet
  steer: { number: number; name: string; bearing: number; range: number; time: number; off: number } | null // to the waypoint: rad, m, s, and m to starboard of the leg
  entry?: { place: Place; digits: string; wrong: boolean } | null // what the pilot is typing
}

// ---- words ----

const WORDS = {
  flight: ['ПИЛ', 'FLT'], engines: ['СИС', 'SYS'], navigation: ['НАВ', 'NAV'], air: ['В-В', 'A-A'], stores: ['СУО', 'SMS'], threats: ['СПО', 'RWR'],
  speed: ['км/ч', 'km/h'], metres: ['м', 'm'], kilometres: ['км', 'km'], tonnes: ['т', 't'],
  height: ['Н', 'H'], indicated: ['Vпр', 'IAS'], through: ['Vи', 'TAS'], ground: ['W', 'GS'], mach: ['М', 'M'], minimum: ['Ноп', 'MIN H'], total: ['Gт', 'FUEL'],
  waypoint: ['ППМ', 'WPT'], bearing: ['П', 'BRG'], range: ['Д', 'RNG'], left: ['Тос', 'TTG'], utc: ['Т', 'UTC'], arrival: ['Тпр', 'ETA'],
  reheat: ['Ф', 'AB'], limits: ['Б', 'C'], cooling: ['ОХЛ', 'COOL'], cabin: ['Н  ΔР', 'H  ΔP'], electric: ['=  U  ~', '=  U  ~'], oil: ['1   2', '1   2'],
  wide: ['ШИР', 'WIDE'], further: ['ДАЛ +', 'RNG +'], nearer: ['ДАЛ -', 'RNG -'], next: ['СЛЕД', 'NEXT'], reset: ['СБР G', 'G RST'],
  scan: ['РЛС', 'RDR'], silent: ['РЛС ОТКЛ', 'RDR OFF'], aspect: ['РАК', 'ASP'], closure: ['Vсб', 'CLO'], launch: ['ПР', 'SHOOT'], close: ['ОТВ', 'BREAK'],
  armed: ['ГЛАВН ВКЛ', 'ARM'], safe: ['ГЛАВН ОТКЛ', 'SAFE'], gun: ['ПУШКА', 'GUN'], open: ['ОТКР', 'OPEN'], none: ['ПУСТО', 'EMPTY'],
  chaff: ['ДО', 'CHAFF'], flares: ['ЛТЦ', 'FLARE'], jamming: ['ПОМЕХА', 'JAM'], quiet: ['ОБЛУЧЕНИЯ НЕТ', 'NO EMITTERS'], fired: ['ПУСК', 'LAUNCH'],
  faults: ['ОТКАЗЫ', 'FAULTS'], normal: ['НОРМА', 'NORMAL'], radio: ['РАДИО', 'RADIO'], hydraulics: ['ГИДРО', 'HYD'], power: ['СЭС', 'ELEC'], fuel: ['ТОПЛИВО', 'FUEL'],
} as const
export type Word = keyof typeof WORDS
export const word = (s: { language: Language }, key: Word): string => WORDS[key][s.language === 'ru' ? 0 : 1]

const MODES: Record<Mode, readonly [string, string]> = {
  navigation: ['НВГ', 'NAV'], far_surface: ['ДБП', 'A-G FAR'], near_surface: ['ББП', 'A-G NEAR'], near_air: ['ББВ', 'DOGFIGHT'], far_air: ['ДБВ', 'BVR'], intercept: ['НВД', 'INTERCEPT'],
}
export const mode = (s: { language: Language; mode: Mode }): string => MODES[s.mode][s.language === 'ru' ? 0 : 1]

// STORES are each store's name as the aircraft writes it.
const STORES: Record<string, readonly [string, string]> = { gun: WORDS.gun, r77m: ['Р-77М', 'R-77M'], r74m2: ['Р-74М2', 'R-74M2'], kh58: ['Х-58УШК', 'KH-58'], kh69: ['Х-69', 'KH-69'] }
export const store = (s: { language: Language }, name: string): string => (STORES[name] ? STORES[name][s.language === 'ru' ? 0 : 1] : name.toUpperCase())

// ---- keys ----

// Screens is what the pilot has made of the two large displays.
export interface Screens {
  pages: Record<Side, [Page, Page]>
  wide: Record<Side, -1 | 0 | 1> // the half across the whole display, or -1
  range: Record<'navigation' | 'air', number> // km to the outer ring
}
export const fresh = (): Screens => ({ pages: { left: ['air', 'navigation'], right: ['flight', 'engines'] }, wide: { left: -1, right: -1 }, range: { navigation: 100, air: 100 } })

interface Key { words: string; act: string; on?: boolean }

// carried is the weapons aboard, each once: the gun, then by station.
export const carried = (s: State): string[] => [...new Set([...(s.gun > 0 ? ['gun'] : []), ...s.rounds.map((r) => r.name)])]

// foot is what the six keys under a half do on its page; the last lays the page
// across the whole display, or back.
function foot(screens: Screens, s: State, side: Side, half: 0 | 1): (Key | null)[] {
  const page = screens.pages[side][half], list: (Key | null)[] = []
  if (page === 'navigation' || page === 'air') list.push({ words: word(s, 'nearer'), act: `range:${page}:down` }, { words: word(s, 'further'), act: `range:${page}:up` }, { words: word(s, 'next'), act: page === 'air' ? 'target' : 'waypoint' })
  else if (page === 'stores') list.push(...carried(s).slice(0, 4).map((name) => ({ words: store(s, name), act: `weapon:${name}`, on: name === s.weapon })))
  else if (page === 'flight') list.push({ words: word(s, 'reset'), act: 'load' })
  else if (page === 'threats') list.push({ words: word(s, 'jamming'), act: 'jamming', on: s.countermeasures.jamming })
  while (list.length < 5) list.push(null)
  return [...list, { words: word(s, 'wide'), act: 'wide', on: screens.wide[side] === half }]
}

// press works one of a large display's keys, counted from 1 at the left, and
// answers what it asks of the jet: "weapon:NAME", "target", "waypoint", "load" or
// "jamming", or "" for one the display answers itself.
export function press(screens: Screens, s: State, side: Side, row: 'top' | 'bottom', number: number): string {
  if (number < 1 || number > 12) return ''
  const half = number > 6 ? 1 : 0, place = (number - 1) % 6
  if (row === 'top') {
    screens.pages[side][half] = PAGES[place]
    if (screens.wide[side] !== half) screens.wide[side] = -1
    return ''
  }
  if (screens.wide[side] === 1 - half) return ''
  const act = foot(screens, s, side, half)[place]?.act ?? ''
  if (act === 'wide') screens.wide[side] = screens.wide[side] === half ? -1 : half
  else if (act.startsWith('range')) {
    const [, page, way] = act.split(':') as [string, 'navigation' | 'air', string]
    screens.range[page] = within(screens.range[page] * (way === 'up' ? 2 : 0.5), page === 'air' ? 12.5 : 25, 400)
  } else return act
  return ''
}

// ---- drawing ----

const C = {
  back: '#0a0c0b', green: '#7df05a', white: '#eef2ee', grey: '#9aa39c', yellow: '#f2ea4e', red: '#f0402f', blue: '#4f8dfa', cyan: '#8ff0dc', orange: '#f0a03c', dark: '#3a413c',
  sky: '#48a5c5', wedge: '#2b62c6', ground: '#d2502a',
}
const TINT = { friend: C.green, unknown: C.yellow, hostile: C.red }

export type Context = Pick<CanvasRenderingContext2D, 'beginPath' | 'moveTo' | 'lineTo' | 'closePath' | 'arc' | 'rect' | 'stroke' | 'fill' | 'fillRect' | 'strokeRect' | 'save' | 'restore' | 'translate' | 'rotate' | 'clip'> & {
  strokeStyle: unknown
  fillStyle: unknown
  lineWidth: number
  lineCap: CanvasLineCap
  lineJoin: CanvasLineJoin
}

const within = (value: number, low: number, high: number) => Math.min(Math.max(value, low), high)
const whole = (v: number) => String(Math.round(v))
const tenth = (v: number) => v.toFixed(1) // i18n-format-ok: the jet's own display
const tens = (v: number) => String(Math.round(v / 10) * 10)
const digits = (v: number, width: number) => String(v).padStart(width, '0')
export const compass = (v: number) => ((Math.round(v / D) % 360) + 360) % 360
const hours = (time: number) => `${digits(Math.floor(time / 3600) % 24, 2)}:${digits(Math.floor(time / 60) % 60, 2)}:${digits(Math.floor(time) % 60, 2)}`
const kmh = (v: number) => v * 3.6
const distance = (m: number) => (m < 99500 ? tenth(m / 1000) : whole(m / 1000))

function lines(c: Context, points: readonly (readonly number[])[], colour: string, width = 2.5, shut = false): void {
  c.beginPath()
  points.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)))
  if (shut) c.closePath()
  c.strokeStyle = colour
  c.lineWidth = width
  c.stroke()
}
function shape(c: Context, points: readonly (readonly number[])[], colour: string): void {
  c.beginPath()
  points.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)))
  c.closePath()
  c.fillStyle = colour
  c.fill()
}
function box(c: Context, x: number, y: number, w: number, h: number, colour: string, width = 2.5): void {
  c.strokeStyle = colour
  c.lineWidth = width
  c.strokeRect(x, y, w, h)
}
function slab(c: Context, x: number, y: number, w: number, h: number, colour: string): void {
  c.fillStyle = colour
  c.fillRect(x, y, w, h)
}
function ring(c: Context, x: number, y: number, radius: number, colour: string, width = 2.5, from = 0, to = TURN): void {
  c.beginPath()
  c.arc(x, y, radius, from, to)
  c.strokeStyle = colour
  c.lineWidth = width
  c.stroke()
}
function disc(c: Context, x: number, y: number, radius: number, colour: string): void {
  c.beginPath()
  c.arc(x, y, radius, 0, TURN)
  c.fillStyle = colour
  c.fill()
}
// text writes a line of words with its letters' middle at y, size a capital's
// height.
function text(c: Context, words: string, x: number, y: number, size: number, colour: string, align: 'left' | 'centre' | 'right' = 'left'): void {
  const start = x - long(words) * size * { left: 0, centre: 0.5, right: 1 }[align], base = y + size / 2
  c.beginPath()
  write(words, size, (p) => {
    for (let i = 0; i < p.length; i += 2) i ? c.lineTo(start + p[i], base - p[i + 1]) : c.moveTo(start + p[i], base - p[i + 1])
  })
  c.strokeStyle = colour
  c.lineWidth = Math.max(1.6, size * 0.13)
  c.lineCap = c.lineJoin = 'round'
  c.stroke()
  c.lineCap = 'butt'
  c.lineJoin = 'miter'
}
// around is a place at a bearing from a middle, clockwise from the top.
const around = (x: number, y: number, bearing: number, radius: number): [number, number] => [x + radius * Math.sin(bearing), y - radius * Math.cos(bearing)]
// tick is a mark across a dial's rim.
function tick(c: Context, x: number, y: number, bearing: number, from: number, to: number, colour: string, width = 2.5): void {
  lines(c, [around(x, y, bearing, from), around(x, y, bearing, to)], colour, width)
}
// needle is a dial's hand: a long wedge, wide at its root and narrow at the rim.
function needle(c: Context, x: number, y: number, bearing: number, from: number, to: number, wide: number, colour: string): void {
  const side = Math.PI / 2, root = around(x, y, bearing, from)
  shape(c, [around(...root, bearing + side, wide), around(x, y, bearing, to), around(...root, bearing - side, wide)], colour)
}
// chevron is the arrow the bench rides along a line, pointing along the bearing.
function chevron(c: Context, x: number, y: number, bearing: number, size: number, colour: string, width = 4): void {
  const tip = around(x, y, bearing, size), back = around(x, y, bearing, -size)
  lines(c, [back, around(x, y, bearing, size * 2)], colour, width)
  lines(c, [around(...tip, bearing + 150 * D, size * 1.3), tip, around(...tip, bearing - 150 * D, size * 1.3)], colour, width)
}

// attitude is the horizon behind its cut circle: the scale rides up and down with
// the nose and stays upright, and the jet's own shape banks over it.
function attitude(c: Context, s: State, x: number, y: number): void {
  const R = 206, side = 183, corner = Math.acos(side / R), degree = 7.56, pitch = s.pitch / D, level = y + pitch * degree
  c.save()
  c.beginPath()
  c.arc(x, y, R, corner, Math.PI - corner)
  c.arc(x, y, R, Math.PI + corner, TURN - corner)
  c.closePath()
  c.clip()
  slab(c, x - R, y - R, R * 2, R * 2, C.sky)
  if (level < y + R) slab(c, x - R, Math.max(level, y - R), R * 2, y + R - Math.max(level, y - R), C.ground)
  shape(c, [[x, level], [x - 0.163 * 90 * degree, level - 90 * degree], [x + 0.163 * 90 * degree, level - 90 * degree]], C.wedge)
  lines(c, [[x - R, level], [x + R, level]], C.white, 4)
  for (let step = -18; step <= 18; step++) {
    const at = level - step * 5 * degree
    if (!step || at < y - R - 10 || at > y + R + 10) continue
    if (step % 2) lines(c, [[x - 21, at], [x + 21, at]], C.white, 3)
    else {
      const down = step > 0 ? 9 : -9
      for (const a of [-1, 1]) lines(c, [[x + a * 21, at], [x + a * 49, at], [x + a * 49, at + down]], C.white, 3)
      text(c, String(Math.abs(step * 5)), x, at, 17, C.white, 'centre')
    }
  }
  for (const a of [-1, 1])
    for (const [angle, reach] of [[15, 14], [30, 24], [45, 14], [60, 24]]) {
      const way = (90 + angle) * D
      tick(c, x, y, a * way, 126, 126 + reach, C.white, 3.5)
      if (reach === 24) text(c, String(angle), ...around(x, y, a * way, 168), 17, C.white, 'centre')
    }
  c.restore()
  if (s.director) {
    // where to put the nose and the wings: the three bars the notches are laid on
    for (const a of [-1, 0, 1]) {
      const at = y + 14 - within(s.director.pitch / D, -12, 12) * degree + a * within(s.director.roll / D, -45, 45)
      slab(c, x + a * 47 - 4, at, 8, 20, C.white)
      slab(c, x + a * 47 - 2, at + 2, 4, 16, C.back)
    }
  }
  for (const a of [-1, 1]) lines(c, [[x + a * 126, y], [x + a * 148, y]], C.yellow, 5)
  c.save()
  c.translate(x, y)
  c.rotate(s.roll)
  for (const a of [-1, 1]) lines(c, [[a * 121, 0], [a * 62, 0], [a * 47, 11], [a * 33, 0], [a * 17, 0]], C.yellow, 4)
  lines(c, [[0, -57], [0, -15]], C.yellow, 5)
  c.restore()
  slab(c, x - 4, y - 4, 8, 8, C.yellow)
  const ball = x + within(s.slip / D, -6, 6) * 9
  shape(c, [[ball - 11, y + 210], [ball + 11, y + 210], [ball + 11, y + 228], [ball, y + 236], [ball - 11, y + 228]], C.green)
  for (const a of [-1, 1]) slab(c, x + a * 36 - 10, y + 214, 20, 6, C.green)
}

// speeds is the airspeed's dial, a hundred km/h to a number: past a thousand each
// number takes the ten above it, so those about the needle always read true. The
// blue hand and box are Mach, on the same numbers.
function speeds(c: Context, s: State, x: number, y: number): void {
  const now = kmh(s.airspeed) / 100, R = 114
  ring(c, x, y, R, C.green, 3)
  for (let i = 0; i < 50; i++) tick(c, x, y, (i / 50) * TURN, R - (i % 5 ? 7 : 13), R, C.green, 2)
  for (let i = 0; i < 10; i++) text(c, String(i + 10 * Math.max(0, Math.ceil((now - 5 - i) / 10))), ...around(x, y, (i / 10) * TURN, 87), 21, C.green, 'centre')
  const limit = (kmh(s.limit) / 1000) * TURN
  lines(c, [around(x, y, limit, R - 10), around(x, y, limit, R + 6), around(x, y, limit + 7 * D, R + 6)], C.red, 4)
  tick(c, x, y, s.mach * TURN, 44, R - 2, C.blue, 4)
  needle(c, x, y, (now / 10) * TURN, 38, R - 3, 6, C.white)
  text(c, word(s, 'mach'), x, y - 37, 13, C.blue, 'centre')
  slab(c, x - 33, y - 25, 66, 24, C.blue)
  text(c, s.mach.toFixed(2), x, y - 13, 15, C.white, 'centre') // i18n-format-ok: the jet's own display
  slab(c, x - 36, y + 2, 72, 32, C.back)
  box(c, x - 36, y + 2, 72, 32, C.green)
  text(c, whole(kmh(s.airspeed)), x, y + 18, 20, C.white, 'centre')
  text(c, word(s, 'speed'), x, y + 46, 15, C.grey, 'centre')
  text(c, `${whole(kmh(s.true))} ${s.language === 'ru' ? 'и' : 'T'}`, x - 58, y + 126, 18, C.green, 'centre')
}

// heights is the altimeter: the long hand a hundred metres to a number, the short
// one a kilometre. Over the ground the radar altimeter's height stands above it in
// yellow; below the least height set, the dial turns yellow with it.
function heights(c: Context, s: State, x: number, y: number): void {
  const R = 115, low = s.radar !== null && s.radar < s.minimum, tint = low ? C.yellow : C.green
  ring(c, x, y, R, tint, low ? 7 : 3)
  ring(c, x, y, 67, tint, low ? 5 : 2.5)
  for (let i = 0; i < 50; i++) tick(c, x, y, (i / 50) * TURN, R - (i % 5 ? 7 : 13), R, C.green, 2)
  for (let i = 0; i < 10; i++) {
    text(c, String(i), ...around(x, y, (i / 10) * TURN, 87), 21, C.green, 'centre')
    tick(c, x, y, (i / 10) * TURN, 62, 71, tint, 2)
  }
  if (s.command.altitude !== null) {
    const [a, b] = around(x, y, (s.command.altitude / 10000) * TURN, 57)
    shape(c, [[a, b - 9], [a + 9, b + 8], [a - 9, b + 8]], C.green)
  }
  const mark = (s.minimum / 1000) * TURN
  lines(c, [around(x, y, mark, R - 9), around(x, y, mark, R + 8), around(x, y, mark + 7 * D, R + 8)], C.yellow, 5)
  needle(c, x, y, (s.altitude / 10000) * TURN, 34, 62, 8, C.white)
  needle(c, x, y, (s.altitude / 1000) * TURN, 16, R - 2, 7, C.white)
  text(c, word(s, 'height'), x - 2, y - 32, 18, C.grey, 'centre')
  slab(c, x - 38, y - 12, 76, 25, C.back)
  box(c, x - 38, y - 12, 76, 25, C.green)
  text(c, tens(s.altitude), x, y, 17, C.white, 'centre')
  if (s.radar !== null) text(c, `${s.radar < 100 ? whole(s.radar) : tens(s.radar)} ${s.language === 'ru' ? 'Р' : 'R'}`, x + 76, y - 134, 18, C.yellow, 'centre')
}

// rose is the compass under them, turning so that the way ahead is up: the way it
// goes over the ground in yellow, the waypoint's bearing in white with its mark in
// orange, and in the middle how far it stands off the leg.
function rose(c: Context, s: State, x: number, y: number): void {
  const R = 120
  ring(c, x, y, R, C.green, 3)
  ring(c, x, y, 72, C.green, 2)
  for (let i = 0; i < 36; i++) {
    const way = i * 10 * D - s.heading
    tick(c, x, y, way, R - (i % 3 ? 8 : 14), R, C.green, 2)
    if (i % 3 === 0) text(c, String(i), ...around(x, y, way, 92), 19, C.green, 'centre')
  }
  const track = s.track - s.heading
  chevron(c, ...around(x, y, track, R - 32), track, 13, C.yellow, 3.5)
  chevron(c, ...around(x, y, track, 26 - R), track, 13, C.yellow, 3.5)
  if (s.steer) {
    const way = s.steer.bearing - s.heading
    needle(c, x, y, way, 74, R, 8, C.white)
    needle(c, x, y, way + Math.PI, 74, R - 14, 8, C.white)
    disc(c, ...around(x, y, way, R + 5), 7, C.orange)
    const off = within(-s.steer.off / 1000, -2, 2) * 24
    lines(c, [[x + off, y - 46], [x + off, y + 46]], C.white, 4)
  }
  for (const a of [-2, -1, 1, 2]) for (const [i, j] of [[a * 24, 0], [0, a * 24]]) disc(c, x + i, y + j, 2.5, C.white)
  ring(c, x, y, 7, C.white, 3)
  box(c, x - 23, y - R - 33, 46, 23, C.green)
  lines(c, [[x - 7, y - R - 10], [x, y - R - 2], [x + 7, y - R - 10]], C.green)
  text(c, digits(compass(s.heading), 3), x, y - R - 21, 14, C.green, 'centre')
}

// rise is where a climb of v m/s points the vertical speed's hand: a bearing from
// its pivot at the starboard side, level at due port, finely to 10 and coarsely past.
export const rise = (v: number) => (-90 + Math.sign(v) * (Math.abs(v) < 10 ? Math.abs(v) * 5.1 : Math.min(85, 51 + (Math.abs(v) - 10) * 2.4))) * D

function flight(c: Context, _: Screens, s: State): void {
  const X = 340, Y = 308
  attitude(c, s, X, Y)
  // the load, against its scale
  const load = (g: number) => 312 - within(g, -4, 10) * 22
  lines(c, [[56, load(10)], [56, load(-3.5)]], C.green)
  for (let g = -3; g <= 10; g++) {
    lines(c, [[50, load(g)], [g ? 62 : 82, load(g)]], g >= 9 || g <= -3 ? C.red : C.green)
    if (g % 2 || !g) text(c, String(g), 67 + (g ? 0 : 20), load(g), 14, C.green)
  }
  const pull = load(s.load)
  lines(c, [[12, pull], [58, pull]], C.white, 3)
  shape(c, [[62, pull], [46, pull - 6], [46, pull + 6]], C.white)
  text(c, tenth(s.load), 28, pull - 14, 16, C.white, 'centre')
  text(c, tenth(s.most), 56, 66, 15, C.red, 'centre')
  text(c, tenth(s.least), 56, 420, 15, C.red, 'centre')
  // the angle of attack, about the horizon
  const lean = (alpha: number) => (-90 + within(alpha, -12, 42) * 1.65) * D
  ring(c, X, Y, 230, C.green, 2.5, lean(-10) - Math.PI / 2, lean(40) - Math.PI / 2)
  for (let a = -10; a <= 40; a++) tick(c, X, Y, lean(a), 230, a % 10 ? 236 : 242, C.green, 2)
  for (let a = 10; a <= 40; a += 10) text(c, String(a), ...around(X, Y, lean(a), 250), 15, C.green, 'centre')
  text(c, '-10', 112, 390, 15, C.green, 'centre')
  const attack = lean(s.alpha / D)
  shape(c, [around(X, Y, attack, 230), around(X, Y, attack + 2 * D, 190), around(X, Y, attack - 1 * D, 188)], C.white)
  text(c, `${whole(s.alpha / D)}°`, 146, 102, 22, C.yellow, 'centre')
  // the climb, m/s
  const px = 634, py = 310
  ring(c, px, py, 90, C.green, 2.5, Math.PI - 75 * D, Math.PI + 75 * D)
  for (const v of [-20, -10, -5, 0, 5, 10, 20]) tick(c, px, py, rise(v), 80, 90, C.green)
  for (const v of [-10, 0, 10]) text(c, String(Math.abs(v)), ...around(px, py, rise(v), 63), 15, C.green, 'centre')
  const climb = rise(s.climb)
  lines(c, [[px, py], around(px, py, climb, 66)], C.white, 2.5)
  needle(c, px, py, climb, 62, 80, 5, C.white)
  text(c, whole(Math.abs(s.climb)), 616, s.climb < 0 ? 408 : 212, 17, C.white, 'centre')
  // the engines
  text(c, 'N2 %', 124, 445, 18, C.white, 'centre')
  s.engines.slice(0, 2).forEach((engine, i) => {
    box(c, 44 + i * 84, 464, 78, 27, C.green)
    text(c, tenth(engine.speed * 100), 116 + i * 84, 478, 18, engine.speed > 1 ? C.red : C.white, 'right')
  })
  speeds(c, s, 181, 614)
  heights(c, s, 506, 614)
  rose(c, s, X, 811)
  slab(c, 484, 758, 142, 28, C.yellow)
  text(c, `${word(s, 'minimum')} ${whole(s.minimum)}${word(s, 'metres')}`, 555, 772, 14, C.back, 'centre')
  text(c, `${word(s, 'total')} ${tenth(s.fuel.left / 1000)}${word(s, 'tonnes')}`, 555, 922, 17, C.cyan, 'centre')
  if (s.steer) {
    text(c, `${word(s, 'waypoint')} ${s.steer.number}`, 24, 838, 15, C.white)
    text(c, `${distance(s.steer.range)} ${word(s, 'kilometres')}`, 24, 866, 15, C.white)
  }
  text(c, hours(s.clock), 24, 922, 17, C.white)
  shape(c, [[186, 878], [186, 858], [192, 846], [198, 858], [198, 878]], C.white) // the gun's rounds
  text(c, String(s.gun), 192, 893, 13, C.white, 'centre')
}

// gauge is one of the upright bars at the engine page's foot, its share filled.
function gauge(c: Context, x: number, top: number, bottom: number, share: number, low: number): void {
  box(c, x - 11, top, 22, bottom - top, C.grey, 2)
  const at = bottom - within(share, 0, 1) * (bottom - top)
  slab(c, x - 11, at, 22, bottom - at, share < low ? C.red : C.green)
  shape(c, [[x - 22, at - 8], [x + 22, at - 8], [x + 11, at + 8], [x - 11, at + 8]], share < low ? C.red : C.green)
}

function engines(c: Context, _: Screens, s: State): void {
  lines(c, [[0, 130], [HALF, 130]], C.green)
  const [left, right] = s.engines
  const run = (share: number) => 168.5 + (10 - within(share * 10, 6, 10.7)) * 67.6
  for (const x of [176, 223]) {
    const out = x === 176 ? -1 : 1
    lines(c, [[x, run(1)], [x, 438]], C.white, 3)
    lines(c, [[x - 13, 438], [x + 13, 438]], C.white, 3)
    for (let i = 0; i <= 30; i++) lines(c, [[x, run(1 - i / 100)], [x + out * (i % 5 ? 7 : 11), run(1 - i / 100)]], C.white, 1.8)
    for (let i = 1; i < 7; i++) lines(c, [[x - 4, run(1 + i / 100)], [x + 4, run(1 + i / 100)]], C.white, 2)
    for (let i = 7; i <= 10; i++) lines(c, [[x, run(i / 10)], [x - out * 12, run(i / 10)]], C.white, 3)
  }
  for (let i = 7; i <= 10; i++) text(c, String(i), 199.5, run(i / 10), 15, C.white, 'centre')
  box(c, 184, 134, 31, 22, C.green, 2)
  text(c, word(s, 'limits'), 199.5, 145, 13, C.green, 'centre')
  ;[left, right].forEach((engine, i) => {
    if (!engine) return
    const x = i ? 320 : 79, hot = engine.speed > 1
    if (engine.reheat) slab(c, x - 22, 146, 44, 28, C.green)
    else box(c, x - 22, 146, 44, 28, C.dark, 2)
    text(c, word(s, 'reheat'), x, 160, 16, engine.reheat ? C.back : C.dark, 'centre')
    text(c, 'N2 %', x, 191, 13, hot ? C.red : C.green, 'centre')
    box(c, x - 42, 203, 84, 35, hot ? C.red : C.green)
    text(c, tenth(engine.speed * 100), x + 34, 221, 21, C.white, 'right')
    text(c, 'T°', x, 337, 15, C.cyan, 'centre')
    box(c, x - 31, 348, 62, 25, C.cyan)
    text(c, whole(engine.heat), x, 360.5, 15, C.cyan, 'centre')
    if (engine.heat > 600) text(c, word(s, 'cooling'), x, 388, 15, C.cyan, 'centre')
    const at = run(engine.speed), tip = i ? 226 : 173, back = i ? 1 : -1
    shape(c, [[tip, at], [tip + back * 16, at - 8], [tip + back * 16, at - 3], [tip + back * 36, at - 3], [tip + back * 36, at + 3], [tip + back * 16, at + 3], [tip + back * 16, at + 8]], C.white)
  })
  // the jet from ahead: its intakes' screens, which shut with the wheels down, and its wheels
  const X = 198, down = s.gear >= 1, moving = s.gear > 0 && !down
  lines(c, [[27, 513], [178, 494], [182, 482], [190, 474], [X, 471], [206, 474], [214, 482], [218, 494], [369, 513]], C.green)
  lines(c, [[27, 513], [369, 513]], C.green)
  lines(c, [[180, 524], [189, 531], [X, 533], [207, 531], [216, 524]], C.green)
  for (const a of [-1, 1]) {
    const duct = [[X + a * 60, 516], [X + a * 26, 516], [X + a * 17, 530], [X + a * 24, 539], [X + a * 46, 539]]
    if (s.gear > 0) {
      shape(c, duct, C.green)
      lines(c, [[X + a * 50, 520], [X + a * 26, 536]], C.back, 2.5)
      lines(c, [[X + a * 28, 520], [X + a * 42, 536]], C.back, 2.5)
    } else lines(c, duct, C.green, 2.5, true)
    if (s.gear > 0) shape(c, [[X + a * 68, 543], [X + a * 55, 543], [X + a * 65, 578]], C.green)
  }
  for (const [x, y] of [[X - 42, 562], [X, 555], [X + 42, 562]]) {
    const wheel = Array.from({ length: 20 }, (_v, i) => [x + 9.5 * Math.sin((i / 20) * TURN), y + 15 * Math.cos((i / 20) * TURN)])
    if (down) shape(c, wheel, C.green)
    else lines(c, wheel, moving ? C.yellow : C.dark, 2.5, true)
  }
  // the two hydraulic systems, at each side of it
  for (const a of [-1, 1])
    for (const n of [0, 1]) {
      const x = X + a * (71 + n * 14), at = 694 - within(s.hydraulics[n], 0, 1) * 131
      box(c, x - 4, 563, 8, 131, C.dark, 1.5)
      slab(c, x - 4, at, 8, 694 - at, s.hydraulics[n] < 0.6 ? C.red : C.grey)
      text(c, String(n + 1), x, 706, 12, C.grey, 'centre')
      if (n) for (const y of [566, 607, 648]) box(c, x + (a > 0 ? 9 : -18), y, 9, 21, C.green, 2)
    }
  for (const [x, w, key] of [[11, 171, 'electric'], [190, 153, 'oil'], [351, 130, 'cabin']] as const) {
    box(c, x, 726, w, 214, C.green)
    text(c, word(s, key), x + w / 2, 744, 14, C.white, 'centre')
  }
  gauge(c, 55, 770, 925, s.electrics[0], 0.7)
  gauge(c, 138, 770, 925, s.electrics[1], 0.7)
  s.engines.slice(0, 2).forEach((engine, i) => gauge(c, 230 + i * 73, 770, 925, within(engine.speed * 1.1, 0, 0.92), 0.3))
  gauge(c, 384, 770, 925, s.cabin / 10000, -1)
  gauge(c, 448, 770, 925, within((pressure(s.cabin) - pressure(s.altitude)) / 40000, 0, 1), -1)
  // the fuel, tonnes
  const tank = (kg: number) => 850 - (kg / 12000) * 570
  box(c, 524, tank(12000), 14, 570, C.grey, 2)
  for (let t = 0; t <= 12; t++) {
    lines(c, [[538, tank(t * 1000)], [548, tank(t * 1000)]], C.white, 2)
    text(c, String(t), 568, tank(t * 1000), 14, C.white, 'centre')
  }
  const left_ = within(s.fuel.left, 0, 12000)
  slab(c, 492, tank(left_), 32, 850 - tank(left_), s.fuel.left < 1500 ? C.red : C.green)
  lines(c, [[486, tank(s.fuel.capacity)], [530, tank(s.fuel.capacity)]], C.yellow, 3)
  text(c, `${word(s, 'total')} ${tenth(s.fuel.left / 1000)}${word(s, 'tonnes')}`, 560, 886, 17, C.white, 'centre')
  text(c, `${whole(s.fuel.flow * 3600)} ${s.language === 'ru' ? 'кг/ч' : 'kg/h'}`, 560, 916, 15, C.white, 'centre')
}
// pressure is the standard air's at a height, Pa.
const pressure = (height: number) => 101325 * Math.max(0.05, 1 - 2.25577e-5 * height) ** 5.2559

// Frame is what the map pages draw in: their width, and where the jet stands.
interface Frame { w: number; x: number; y: number; reach: number }
// placed is where something stands on a map of so many km to its ring, the way
// ahead up, or null beyond the page.
function placed(f: Frame, range: number, heading: number, north: number, east: number): [number, number] | null {
  const bearing = Math.atan2(east, north) - heading, far = (Math.hypot(north, east) / 1000 / range) * f.reach
  const at = around(f.x, f.y, bearing, far)
  return at[0] < 12 || at[0] > f.w - 12 || at[1] < 82 || at[1] > FOOT - 12 ? null : at
}
// panel is one of the map pages' black corners, its lines of words at each edge.
function panel(c: Context, x: number, y: number, w: number, rows: [string, string, string][]): void {
  slab(c, x, y, w, rows.length * 29 + 8, C.back)
  box(c, x, y, w, rows.length * 29 + 8, C.grey, 2)
  rows.forEach(([name, value, colour], i) => {
    text(c, name, x + 8, y + 19 + i * 29, 17, colour)
    text(c, value, x + w - 8, y + 19 + i * 29, 17, colour, 'right')
  })
}

function navigation(c: Context, screens: Screens, s: State, w: number): void {
  const f: Frame = { w, x: w / 2, y: 511, reach: 268 }, range = screens.range.navigation, track = s.track - s.heading
  lines(c, [[f.x, 78], [f.x, FOOT - 8]], C.grey, 2)
  lines(c, [[8, f.y], [w - 8, f.y]], C.grey, 2)
  for (let i = 1; i * f.reach * 0.5 < w; i++) if (i !== 2) ring(c, f.x, f.y, (i * f.reach) / 2, C.grey, 2)
  ring(c, f.x, f.y, f.reach, C.white, 4)
  for (const i of [1, 3, 4]) {
    const [x, y] = around(f.x, f.y, -45 * D, (i * f.reach) / 2)
    if (x > 230 || i === 1) {
      slab(c, x - 24, y - 12, 48, 24, C.back)
      text(c, String((range * i) / 2), x, y, 16, C.grey, 'centre')
    }
  }
  for (let i = 0; i < 36; i++) {
    const way = i * 10 * D - s.heading
    tick(c, f.x, f.y, way, f.reach, f.reach + (i % 3 ? 8 : 16), C.white, 3)
    if (i % 3 === 0) text(c, String(i), ...around(f.x, f.y, way, f.reach + 32), 17, i ? C.white : C.blue, 'centre')
  }
  chevron(c, ...around(f.x, f.y, track, f.reach - 48), track, 20, C.yellow)
  chevron(c, ...around(f.x, f.y, track, 36 - f.reach), track, 20, C.yellow)
  if (s.steer) {
    const way = s.steer.bearing - s.heading, far = (s.steer.range / 1000 / range) * f.reach
    lines(c, [[f.x, f.y], around(f.x, f.y, way, Math.min(far, w))], C.orange, 3.5)
    if (far > f.reach * 0.75) chevron(c, ...around(f.x, f.y, way, f.reach * 0.68), way, 20, C.green)
    chevron(c, ...around(f.x, f.y, way, 36 - f.reach), way, 20, C.green)
    for (const a of [-1, 1]) disc(c, ...around(f.x, f.y, way + a * 2.6 * D, f.reach), 7, C.orange)
    const at = placed(f, range, s.heading, s.steer.range * Math.cos(s.steer.bearing), s.steer.range * Math.sin(s.steer.bearing))
    if (at) {
      box(c, at[0] - 9, at[1] - 9, 18, 18, C.blue, 3)
      ring(c, ...at, 19, C.green)
      ring(c, ...at, 26, C.green)
      text(c, s.steer.name, within(at[0], long(s.steer.name) * 7 + 14, w - long(s.steer.name) * 7 - 14), at[1] + 42, 14, C.blue, 'centre')
    }
  }
  ring(c, f.x, f.y, 10, C.orange, 3)
  lines(c, [[f.x, f.y - 24], [f.x, f.y - 10]], C.orange, 3)
  slab(c, f.x - 25, f.y - f.reach - 34, 50, 26, C.back)
  box(c, f.x - 25, f.y - f.reach - 34, 50, 26, C.green)
  text(c, digits(compass(s.heading), 3), f.x, f.y - f.reach - 21, 16, C.white, 'centre')
  shape(c, [[f.x - 11, f.y - f.reach - 7], [f.x + 11, f.y - f.reach - 7], [f.x, f.y - f.reach + 10]], C.grey)
  panel(c, 6, 78, 206, [
    [word(s, 'through'), `${whole(kmh(s.true))} ${word(s, 'speed')}`, C.green], [word(s, 'ground'), `${whole(kmh(s.groundspeed))} ${word(s, 'speed')}`, C.green],
    [word(s, 'indicated'), `${whole(kmh(s.airspeed))} ${word(s, 'speed')}`, C.green], [word(s, 'mach'), s.mach.toFixed(2), C.green], // i18n-format-ok: the jet's own display
  ])
  const high: [string, string, string][] = [[word(s, 'height'), `${tens(s.altitude)}${word(s, 'metres')}`, C.green], [word(s, 'minimum'), `${whole(s.minimum)}${word(s, 'metres')}`, C.white]]
  if (s.command.altitude !== null) high.unshift(['', `${whole(s.command.altitude)}${word(s, 'metres')}`, C.green])
  const times: [string, string, string][] = [[word(s, 'utc'), hours(s.clock), C.green]]
  if (s.steer && s.steer.time < 86400) times.push([word(s, 'arrival'), hours(s.clock + s.steer.time), C.blue])
  panel(c, w - 256, 78, 250, times)
  panel(c, w - 206, 86 + times.length * 29, 200, high)
  if (s.steer)
    panel(c, 6, FOOT - 129, 226, [
      [`${word(s, 'waypoint')} ${s.steer.number}`, '', C.green], [word(s, 'bearing'), `${digits(compass(s.steer.bearing), 3)}°`, C.green],
      [word(s, 'range'), `${distance(s.steer.range)} ${word(s, 'kilometres')}`, C.green], [word(s, 'left'), s.steer.time < 86400 ? hours(s.steer.time) : '-', C.green],
    ])
}

// air is the fight: the jet at the foot, the way ahead up, what its radar sweeps,
// and each contact with its height in kilometres and a line for its next minute.
// On the chosen one's line stand the ranges a shot counts between.
function air(c: Context, screens: Screens, s: State, w: number): void {
  const f: Frame = { w, x: w / 2, y: 860, reach: 700 }, range = screens.range.air, up = -Math.PI / 2
  for (let i = 1; i <= 4; i++) {
    ring(c, f.x, f.y, (i * f.reach) / 4, i === 4 ? C.white : C.dark, i === 4 ? 3 : 2, up - 60 * D, up + 60 * D)
    const out = Math.min((i * f.reach * Math.sin(60 * D)) / 4, w / 2 - 6) - 34
    text(c, whole((range * i) / 4), f.x + out, f.y - Math.sqrt(((i * f.reach) / 4) ** 2 - out ** 2) + 20, 14, C.grey, 'centre')
  }
  for (let i = 0; i < 36; i++) {
    const way = Math.atan2(Math.sin(i * 10 * D - s.heading), Math.cos(i * 10 * D - s.heading))
    if (Math.abs(way) > 60 * D) continue
    tick(c, f.x, f.y, way, f.reach, f.reach + (i % 3 ? 7 : 12), C.white, 2)
  }
  if (s.scan.on) for (const a of [-1, 1]) lines(c, [[f.x, f.y], around(f.x, f.y, s.scan.middle + a * s.scan.azimuth, Math.min(1.02, s.scan.range / 1000 / range) * f.reach)], C.green, 2.5)
  const chosen = s.contacts.find((k) => k.chosen)
  if (chosen?.ranged && s.zone) {
    const way = Math.atan2(chosen.east, chosen.north) - s.heading, at = (m: number) => Math.min((m / 1000 / range) * f.reach, f.reach * 1.02)
    lines(c, [around(f.x, f.y, way, at(s.zone.least)), around(f.x, f.y, way, at(s.zone.most))], C.cyan, 2)
    for (const [m, wide] of [[s.zone.least, 16], [s.zone.sure, 26], [s.zone.most, 16]]) {
      const middle = around(f.x, f.y, way, at(m))
      lines(c, [around(...middle, way + Math.PI / 2, wide), around(...middle, way - Math.PI / 2, wide)], C.cyan, 4)
    }
  }
  const corners = ([x, y]: [number, number]) => { for (const [a, b] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) lines(c, [[x + a * 22, y + b * 12], [x + a * 22, y + b * 22], [x + a * 12, y + b * 22]], C.white, 3) }
  for (const k of s.contacts.filter((one) => !one.ranged)) {
    // a line along its way, and its mark at the page's far edge
    const way = Math.atan2(k.east, k.north) - s.heading
    if (Math.cos(way) < 0.1) continue
    const out = Math.min(f.reach * 0.93, (w / 2 - 34) / Math.max(1e-6, Math.abs(Math.sin(way)))), at = around(f.x, f.y, way, out)
    lines(c, [around(f.x, f.y, way, 40), around(f.x, f.y, way, out - 10)], TINT[k.kind], 1.5)
    ring(c, ...at, 10, TINT[k.kind], 3)
    if (k.chosen) corners(at)
  }
  for (const k of s.contacts) {
    const at = k.ranged && placed(f, range, s.heading, k.north, k.east)
    if (!at) continue
    const way = k.heading - s.heading, tint = TINT[k.kind], [x, y] = at
    lines(c, [at, around(x, y, way, Math.max(20, ((k.speed * 60) / 1000 / range) * f.reach))], tint, 2.5)
    if (k.kind === 'friend') disc(c, x, y, 8, tint)
    else if (k.kind === 'unknown') slab(c, x - 8, y - 8, 16, 16, tint)
    else shape(c, [around(x, y, way, 14), around(x, y, way + 140 * D, 13), around(x, y, way - 140 * D, 13)], tint)
    text(c, tenth(k.altitude / 1000), x + 20, y + 12, 13, tint)
    if (k.chosen) corners(at)
  }
  shape(c, [[f.x, f.y - 18], [f.x + 13, f.y + 14], [f.x, f.y + 6], [f.x - 13, f.y + 14]], C.orange)
  panel(c, 6, 78, 196, [
    [mode(s), '', C.white],
    [s.scan.on ? word(s, 'scan') : word(s, 'silent'), s.scan.on ? `±${whole(s.scan.azimuth / D)}°` : '', s.scan.on ? C.green : C.yellow],
    [s.weapon ? store(s, s.weapon) : '-', s.weapon === 'gun' ? String(s.gun) : s.weapon ? String(s.rounds.filter((r) => r.name === s.weapon).length) : '', s.armed ? C.green : C.grey],
  ])
  if (s.launch) text(c, word(s, 'launch'), f.x, 916, 30, C.green, 'centre')
  if (!chosen?.ranged) return
  const far = Math.hypot(chosen.north, chosen.east), bearing = Math.atan2(chosen.east, chosen.north)
  const closing = s.true * Math.cos(bearing - s.track) - chosen.speed * Math.cos(chosen.heading - bearing)
  const aspect = Math.abs(Math.atan2(Math.sin(chosen.heading - bearing - Math.PI), Math.cos(chosen.heading - bearing - Math.PI)))
  panel(c, w - 236, 78, 230, [
    [word(s, 'range'), `${distance(far)} ${word(s, 'kilometres')}`, C.white], [word(s, 'height'), `${tens(chosen.altitude)}${word(s, 'metres')}`, C.white],
    [word(s, 'closure'), `${whole(kmh(closing))} ${word(s, 'speed')}`, C.white], [word(s, 'aspect'), `${whole(aspect / D)}°`, C.white],
  ])
  if (s.zone && s.armed) {
    if (far < s.zone.least) text(c, word(s, 'close'), f.x, 916, 30, C.red, 'centre')
    else if (far < s.zone.most) text(c, word(s, 'launch'), f.x, 916, 30, far < s.zone.sure ? C.green : C.yellow, 'centre')
  }
}

// BAYS is where each station's missile lies on the stores page and the doors over
// it, by the points file's hardpoints; PLAN is half the jet from above, by our own
// model: 37 dots a metre, its nose at 108. The main bays' two are drawn further
// apart than they hang.
const BAYS: Record<number, { x: number; y: number; half: number; door: string }> = {
  1: { x: -101, y: 493, half: 57, door: 'left.door' }, 2: { x: -24, y: 474, half: 74, door: 'main.forward' }, 3: { x: -24, y: 674, half: 74, door: 'main.aft' },
  4: { x: 24, y: 674, half: 74, door: 'main.aft' }, 5: { x: 24, y: 474, half: 74, door: 'main.forward' }, 6: { x: 101, y: 493, half: 57, door: 'right.door' },
}
const PLAN = [
  [0, 0], [0.26, 0.6], [0.57, 1.8], [0.81, 3.6], [0.98, 5.96], [2.61, 8.25], [3.07, 9.94], [6.3, 13.62], [7.02, 14.5], [7.02, 15.33], [6.42, 15.79], [4.87, 16.08], [3.09, 16.27],
  [4.36, 16.95], [4.95, 17.8], [4.95, 18.25], [2.65, 18.95], [2.4, 17.7], [1.95, 18.39], [1.1, 18.39], [0.63, 18], [0.23, 19.8], [0, 20.1],
].map(([x, y]) => [x * 37, 108 + y * 37])

function stores(c: Context, _: Screens, s: State): void {
  const X = HALF / 2
  lines(c, [...PLAN.map(([x, y]) => [X + x, y]), ...PLAN.slice(1, -1).reverse().map(([x, y]) => [X - x, y])], C.green, 2.5, true)
  for (const [number, bay] of Object.entries(BAYS)) {
    const round = s.rounds.find((r) => r.station === Number(number)), x = X + bay.x, open = (s.bays[bay.door] ?? 0) > 0
    box(c, x - 20, bay.y - bay.half - 8, 40, bay.half * 2 + 16, open ? C.yellow : C.dark, open ? 4 : 2)
    if (round) {
      const on = round.name === s.weapon, tint = on ? (s.armed ? C.green : C.yellow) : C.white, half = bay.half
      const body = [[0, -half], [6, -half + 16], [6, half - 14], [15, half], [-15, half], [-6, half - 14], [-6, -half + 16]].map(([a, b]) => [x + a, bay.y + b])
      if (on) shape(c, body, tint)
      else lines(c, body, tint, 2.5, true)
    }
    text(c, number, x, bay.y + bay.half + 18, 13, C.grey, 'centre')
  }
  text(c, word(s, s.armed ? 'armed' : 'safe'), 24, 100, 19, s.armed ? C.green : C.yellow)
  text(c, mode(s), HALF - 24, 100, 19, C.white, 'right')
  const list = carried(s)
  list.forEach((name, i) => {
    const count = name === 'gun' ? s.gun : s.rounds.filter((r) => r.name === name).length, on = name === s.weapon
    text(c, store(s, name), 24, 150 + i * 34, 17, on ? C.green : C.white)
    text(c, String(count), 176, 150 + i * 34, 17, on ? C.green : C.white, 'right')
  })
  if (!list.length) text(c, word(s, 'none'), 24, 150, 17, C.yellow)
  if (Object.values(s.bays).some((b) => b > 0)) text(c, word(s, 'open'), X, 900, 17, C.yellow, 'centre')
}

function threats(c: Context, _: Screens, s: State, w: number): void {
  const x = w / 2, y = 500, R = 250
  ring(c, x, y, R, C.green, 3)
  ring(c, x, y, R / 2, C.dark, 2)
  for (let i = 0; i < 36; i++) tick(c, x, y, i * 10 * D, R, R + (i % 3 ? 7 : 14), C.green, 2)
  lines(c, [[x, y - 26], [x + 6, y - 6], [x + 26, y + 10], [x + 6, y + 10], [x + 10, y + 24], [x - 10, y + 24], [x - 6, y + 10], [x - 26, y + 10], [x - 6, y - 6]], C.green, 2.5, true)
  for (const t of s.threats) {
    const at = around(x, y, t.bearing, t.level === 'search' ? R * 0.78 : R * 0.36 + 20), tint = t.level === 'search' ? C.green : t.level === 'lock' ? C.yellow : C.red
    text(c, t.name, ...at, 19, tint, 'centre')
    if (t.level === 'search') continue
    ring(c, ...at, 26, tint, 3)
    lines(c, [around(...at, t.bearing, 30), around(x, y, t.bearing, R)], tint, 3)
  }
  if (!s.threats.length) text(c, word(s, 'quiet'), x, 800, 17, C.grey, 'centre')
  else if (s.threats.some((t) => t.level === 'launch')) text(c, word(s, 'fired'), x, 800, 34, C.red, 'centre')
  panel(c, 6, 78, 190, [[word(s, 'chaff'), String(s.countermeasures.chaff), C.white], [word(s, 'flares'), String(s.countermeasures.flares), C.white]])
  if (s.countermeasures.jamming) text(c, word(s, 'jamming'), w - 20, 98, 17, C.green, 'right')
}

const DRAWN: Record<Page, (c: Context, screens: Screens, s: State, w: number) => void> = { flight, engines, navigation, air, stores, threats }
const MAPS: Page[] = ['navigation', 'air', 'threats'] // which spread over the whole of a wide display

// legend is the words beside a key.
function legend(c: Context, words: string, x: number, y: number, on: boolean): void {
  const wide = long(words) * 15 + 14
  if (on) slab(c, x - wide / 2, y - 14, wide, 28, C.green)
  text(c, words, x, y, 15, on ? C.back : C.white, 'centre')
}

function large(c: Context, screens: Screens, s: State, side: Side): void {
  const wide = screens.wide[side]
  for (const half of [0, 1] as const) {
    if (wide === 1 - half) continue
    const page = screens.pages[side][half], w = wide === half ? SIZE[side].width : HALF, x = wide === half ? 0 : half * HALF, map = MAPS.includes(page)
    c.save()
    c.beginPath()
    c.rect(x, HEAD, w, FOOT - HEAD)
    c.clip()
    c.translate(map ? x : x + (w - HALF) / 2, 0)
    DRAWN[page](c, screens, s, map ? w : HALF)
    c.restore()
    if (map) box(c, x + 5, 72, w - 10, FOOT - 74, C.yellow, 3)
  }
  if (wide < 0) lines(c, [[HALF, HEAD], [HALF, FOOT]], C.green)
  for (const half of [0, 1] as const) {
    const at = (i: number) => half * HALF + ((i + 0.5) * HALF) / 6
    PAGES.forEach((page, i) => legend(c, word(s, page), at(i), 20, screens.pages[side][half] === page && wide !== 1 - half))
    if (wide !== 1 - half) foot(screens, s, side, half).forEach((key, i) => key && legend(c, key.words, at(i), 981, !!key.on))
  }
}

const LEVEL = { warning: C.red, caution: C.yellow, advisory: C.white }

function small(c: Context, s: State): void {
  const { width, height } = SIZE.small, list = [...s.cautions].sort((a, b) => Object.keys(LEVEL).indexOf(a.level) - Object.keys(LEVEL).indexOf(b.level))
  text(c, word(s, 'faults'), width / 2, 40, 24, C.white, 'centre')
  lines(c, [[20, 72], [width - 20, 72]], C.grey)
  if (!list.length) text(c, word(s, 'normal'), width / 2, 112, 22, C.green, 'centre')
  list.slice(0, 10).forEach((a, i) => text(c, a[s.language], 24, 104 + i * 38, 20, LEVEL[a.level]))
  lines(c, [[20, 490], [width - 20, 490]], C.grey)
  const rows: [string, string, boolean][] = [
    [word(s, 'fuel'), `${tenth(s.fuel.left / 1000)} ${word(s, 'tonnes')}`, s.fuel.left >= 1500], [word(s, 'hydraulics'), `${s.hydraulics.map((v) => whole(v * 100)).join(' / ')} %`, Math.min(...s.hydraulics) >= 0.6],
    [word(s, 'power'), `${s.electrics.map((v) => whole(v * 100)).join(' / ')} %`, Math.min(...s.electrics) >= 0.7], [word(s, 'utc'), hours(s.clock), true],
  ]
  rows.forEach(([name, value, well], i) => {
    text(c, name, 24, 526 + i * 46, 20, C.white)
    text(c, value, width - 24, 526 + i * 46, 20, well ? C.green : C.red, 'right')
  })
  box(c, 6, 6, width - 12, height - 12, C.dark, 2)
}

function upfront(c: Context, s: State): void {
  const { width, height } = SIZE.upfront, X = width / 2, row = height / 3
  // typed is a place's number while one is typed there, a line under where the next digit goes
  const typed = (place: Place, x: number, y: number, align: 'left' | 'right'): boolean => {
    if (s.entry?.place !== place) return false
    const { digits, wrong } = s.entry
    text(c, `${place.startsWith('radio') && digits.length > 2 ? `${digits.slice(0, 3)}.${digits.slice(3)}` : digits}-`, x, y, 32, wrong ? C.red : C.yellow, align)
    return true
  }
  lines(c, [[X, 0], [X, height]], C.grey)
  for (const i of [1, 2]) lines(c, [[0, row * i], [width, row * i]], C.grey)
  s.radio.forEach((tuned, i) => {
    text(c, `${word(s, 'radio')}${i + 1}`, i ? width - 24 : 24, 38, 24, C.white, i ? 'right' : 'left')
    if (!typed(i ? 'radio_two' : 'radio_one', i ? width - 24 : 24, 98, i ? 'right' : 'left')) text(c, tuned, i ? width - 24 : 24, 98, 32, C.green, i ? 'right' : 'left')
  })
  text(c, mode(s), 24, row * 1.5, s.language === 'ru' ? 40 : 30, C.yellow)
  text(c, s.weapon ? store(s, s.weapon) : '-', width - 24, row * 1.5, 32, s.armed ? C.green : C.grey, 'right')
  if (s.entry?.place === 'waypoint') text(c, word(s, 'waypoint'), 24, row * 2 + 42, 26, C.white)
  if (!typed('waypoint', 24, row * 2 + 104, 'left') && s.steer) {
    text(c, `${word(s, 'waypoint')} ${s.steer.number}`, 24, row * 2 + 42, 26, C.white)
    text(c, `${distance(s.steer.range)} ${word(s, 'kilometres')}`, 24, row * 2 + 104, 32, C.green)
  }
  text(c, word(s, 'height'), width - 24, row * 2 + 42, 26, C.white, 'right')
  if (!typed('height', width - 24, row * 2 + 104, 'right')) text(c, s.command.altitude === null ? '-' : `${whole(s.command.altitude)} ${word(s, 'metres')}`, width - 24, row * 2 + 104, 32, C.green, 'right')
}

// dial is the cabin's height, km: 0 at the lower left round to 12 at the lower
// right.
function dial(c: Context, s: State): void {
  const X = SIZE.dial.width / 2, at = (km: number) => (-135 + within(km, 0, 12) * 22.5) * D
  for (let km = 0; km <= 12; km++) {
    tick(c, X, X, at(km), km % 2 ? 122 : 112, 138, C.white, 4)
    if (km % 2 === 0) text(c, String(km), ...around(X, X, at(km), 88), 24, C.white, 'centre')
  }
  text(c, word(s, 'kilometres'), X, X + 74, 20, C.white, 'centre')
  needle(c, X, X, at(s.cabin / 1000), -26, 120, 9, C.white)
  disc(c, X, X, 14, C.white)
}

// draw puts a screen on its canvas, SIZE dots of it.
export function draw(c: Context, screen: Screen, screens: Screens, s: State): void {
  slab(c, 0, 0, SIZE[screen].width, SIZE[screen].height, C.back)
  if (screen === 'left' || screen === 'right') large(c, screens, s, screen)
  else if (screen === 'small') small(c, s)
  else if (screen === 'upfront') upfront(c, s)
  else if (screen === 'dial') dial(c, s)
  else if (screen === 'pillar') text(c, tenth(s.fuel.left / 1000), SIZE.pillar.width / 2, SIZE.pillar.height / 2, 84, C.green, 'centre')
  else text(c, s.code, SIZE.code.width / 2, SIZE.code.height / 2, 62, C.yellow, 'centre')
}
