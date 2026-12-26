// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the J-15T's screens show (claude/plans/air-j15t.md, Cockpit): three equal
// displays with keys all round, a small one under each outer one, the key panel's five
// read-out lines and a round standby dial. No photo shows a J-15T's lit. The attitude
// page follows a J-11B's, sharp and lettered in Chinese (tools/j15t/references/cockpit,
// j11b-new-panel): its boxed row over a blue and orange ball, the bank's scale under
// it, a dotted scale over and beside it, its colours. Which screen shows what follows
// that jet's simulator (j11b-sim-panel): columns of words to port, the ball in the
// middle, a map to starboard, a small ball under the first and coloured columns under
// the last. Every other page, each key and its words are guessed. Metric throughout.
//
// Pure: the game says how the jet stands and gives a context for each screen, and press
// answers what a key asks of the jet.
import { write } from './chinese'
import { CAUTIONS, KINDS, launch, LETTER, MODES, named, say, SCANS, SHIP, type Words } from './j15t-words'
import type { Canvas, Contact, Entry, Flight, Language } from './station'

const D = Math.PI / 180
const HOURLY = 3.6 // km/h of a m/s

export type Screen = 'left' | 'middle' | 'right' | 'left_low' | 'right_low' | 'upfront' | 'dial'
export type Large = 'left' | 'middle' | 'right'
export type Small = 'left_low' | 'right_low'
export const LARGE: readonly Large[] = ['left', 'middle', 'right']

// SIZE is each screen's dots: five to a millimetre, the read-out ten, the dial seven.
export const SIZE: Record<Screen, { width: number; height: number }> = {
  left: { width: 640, height: 690 }, middle: { width: 640, height: 690 }, right: { width: 640, height: 690 },
  left_low: { width: 460, height: 350 }, right_low: { width: 460, height: 350 }, upfront: { width: 620, height: 805 }, dial: { width: 400, height: 400 },
}

export const PAGES = ['attitude', 'map', 'situation', 'stores', 'systems'] as const
export type Page = (typeof PAGES)[number]
const TITLES: Record<Page, Words> = { attitude: ['姿态', 'ATT'], map: ['航图', 'MAP'], situation: ['态势', 'SIT'], stores: ['外挂', 'STO'], systems: ['系统', 'SYS'] }

// The small ones' pages, four each, one a key.
export const LOW = { left_low: ['attitude', 'threats', 'radios', 'clock'], right_low: ['engines', 'fuel', 'hydraulics', 'faults'] } as const
export type Minor = (typeof LOW)[Small][number]
const MINOR: Record<Minor, Words> = {
  attitude: ['备姿', 'STBY'], threats: ['告警', 'RWR'], radios: ['通信', 'COM'], clock: ['时间', 'TIME'],
  engines: ['发动机', 'ENG'], fuel: ['燃油', 'FUEL'], hydraulics: ['液压', 'HYD'], faults: ['故障', 'WARN'],
}

// Place is what a line of the read-out can take, by the option key beside it.
export type Place = Entry | 'waypoint'
export const LINES: readonly (readonly [Place, Place])[][] = [
  [['radio_one', 'radio_two'], ['code', 'landing'], ['beacon', 'waypoint'], ['pressure', 'floor'], ['bingo', 'timer']],
  [['heading', 'course'], ['altitude', 'speed']],
]
const PLACES: Record<Place, Words> = {
  radio_one: ['通1', 'C1'], radio_two: ['通2', 'C2'], code: ['识别', 'IFF'], landing: ['着舰', 'ILS'], beacon: ['塔康', 'TCN'], waypoint: ['航点', 'WPT'],
  pressure: ['气压', 'QNH'], floor: ['低高', 'LOW'], bingo: ['返航', 'BNG'], timer: ['计时', 'TMR'], heading: ['航向', 'HDG'], course: ['航道', 'CRS'], altitude: ['高度', 'ALT'], speed: ['速度', 'SPD'],
}

// Own is what the pilot has made of them.
export interface Own {
  page: Record<Large, Page>
  low: { left_low: number; right_low: number }
  lines: number // which of the read-out's two pages
  entry: { place: Place; digits: string; wrong: boolean } | null // what is being typed
  range: number // m to the map's ring, and to the situation's without a radar to follow
  read: string[] // faults the pilot has seen
}
export const RANGES = [10, 20, 40, 80, 160, 320].map((km) => km * 1000)
export const fresh = (): Own => ({ page: { left: 'stores', middle: 'attitude', right: 'situation' }, low: { left_low: 0, right_low: 0 }, lines: 0, entry: null, range: 80000, read: [] })

const GREEN = '#8fe84a', WHITE = '#e8eeec', GREY = '#77827f', CYAN = '#12d8ee', ORANGE = '#ee7a3c', AMBER = '#ffc02c', RED = '#ff4632', BLUE = '#4f8df0', DARK = '#05080a'
const KIND = { friend: BLUE, unknown: AMBER, hostile: RED } as const
const FONT = "'Hornet Display', monospace"

const digits = (value: number, width: number) => String(Math.max(0, Math.round(value))).padStart(width, '0')
const turned = (radians: number) => ((radians / D) % 360 + 360) % 360
const within = (value: number, low: number, high: number) => Math.max(low, Math.min(high, value))
const compass = (radians: number, f: Flight) => digits(Math.round(turned(radians - f.variation)) % 360, 3)
const kilometres = (metres: number) => (metres < 20000 ? (metres / 1000).toFixed(1) : String(Math.round(metres / 1000))) // i18n-format-ok: the jet's own display
const clock = (seconds: number) => [seconds / 3600, seconds / 60, seconds].map((v, k) => digits(Math.floor(v) % (k ? 60 : 24), 2)).join(':')
const minutes = (seconds: number | null) => (seconds === null || seconds > 35999 ? '--:--' : `${digits(Math.floor(seconds / 60), 2)}:${digits(Math.floor(seconds % 60), 2)}`)

// ---- strokes and words ----

function text(c: Canvas, words: string, x: number, y: number, size: number, colour: string, align: 'left' | 'center' | 'right' = 'left'): number {
  c.fillStyle = colour
  return write(c, words, x, y, size, FONT, align)
}
function lines(c: Canvas, points: readonly (readonly number[])[], colour: string, width = 2.5, shut = false): void {
  c.beginPath()
  points.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)))
  if (shut) c.closePath()
  c.strokeStyle = colour
  c.lineWidth = width
  c.stroke()
}
function filled(c: Canvas, points: readonly (readonly number[])[], colour: string): void {
  c.beginPath()
  points.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)))
  c.closePath()
  c.fillStyle = colour
  c.fill()
}
function ring(c: Canvas, x: number, y: number, r: number, colour: string, width = 2.5, from = 0, to = 2 * Math.PI): void {
  c.beginPath()
  c.arc(x, y, r, from, to)
  c.strokeStyle = colour
  c.lineWidth = width
  c.stroke()
}
function box(c: Canvas, x: number, y: number, w: number, h: number, colour: string, width = 2.5): void {
  c.strokeStyle = colour
  c.lineWidth = width
  c.strokeRect(x, y, w, h)
}
// column is an upright bar filled from its foot, with a mark where its limit lies.
function column(c: Canvas, x: number, y: number, w: number, h: number, share: number, colour: string, mark?: number): void {
  const full = within(share, 0, 1) * (h - 4)
  c.fillStyle = colour
  c.fillRect(x + 2, y + h - 2 - full, w - 4, full)
  box(c, x, y, w, h, WHITE, 2)
  if (mark !== undefined) lines(c, [[x - 6, y + h - mark * h], [x + w + 6, y + h - mark * h]], RED, 3)
}

// ---- the keys round a large display ----

// AT is where each of its 22 keys points, numbered as the points file does, clockwise
// from the top left: five over it, six down the starboard side, five under it from
// starboard, six up the port side.
const AT: readonly { x: number; y: number; align: 'left' | 'center' | 'right' }[] = [
  ...[0, 1, 2, 3, 4].map((k) => ({ x: 90 + k * 115, y: 20, align: 'center' as const })),
  ...[0, 1, 2, 3, 4, 5].map((k) => ({ x: 634, y: 76 + k * 107.5, align: 'right' as const })),
  ...[4, 3, 2, 1, 0].map((k) => ({ x: 90 + k * 115, y: 670, align: 'center' as const })),
  ...[5, 4, 3, 2, 1, 0].map((k) => ({ x: 6, y: 76 + k * 107.5, align: 'left' as const })),
]
const top = (k: number) => k, right = (k: number) => 5 + k, foot = (k: number) => 17 - k, left = (k: number) => 23 - k // the k'th from the port side, or from the top

export interface Key { number: number; words: Words; ask: string; on?: boolean }

// carried is every kind of weapon aboard, once, in the order the stations hold them.
export const carried = (f: Flight): string[] => [...new Set(f.loads.filter((one) => one.name && one.count > 0 && !one.name.startsWith('tank')).map((one) => one.name))]
const span = (own: Own, f: Flight) => f.scan?.range || own.range

export function keys(own: Own, f: Flight, screen: Large): Key[] {
  const page = own.page[screen], list: Key[] = PAGES.map((one, k) => ({ number: foot(k + 1), words: TITLES[one], ask: `page:${screen}:${one}`, on: one === page })), pilot = f.autopilot
  const put = (number: number, words: Words, ask: string, on?: boolean) => void list.push({ number, words, ask, on })
  if (page === 'attitude') {
    put(left(3), ['姿态', 'ATT'], 'hold:attitude', pilot.on && pilot.altitude === null && pilot.heading === null)
    put(left(4), ['航向', 'HDG'], 'hold:select', pilot.on && pilot.heading !== null)
    put(left(5), ['高度', 'ALT'], 'hold:barometric', pilot.on && pilot.altitude !== null)
    put(left(6), ['航线', 'NAV'], 'hold:coupled', !!f.director)
    put(right(6), ['清零', 'CLR'], 'load')
  } else if (page === 'map' || page === 'situation') {
    const scale = page === 'situation' && f.scan ? 'reach' : 'range' // the radar's own picture, or the map's
    put(right(1), ['远', 'RNG+'], `${scale}:1`)
    put(right(2), ['近', 'RNG-'], `${scale}:-1`)
    if (page === 'map') {
      put(top(1), ['上一点', 'WPT-'], 'step:-1')
      put(top(2), ['下一点', 'WPT+'], 'step:1')
      put(top(4), ['航向左', 'HDG<'], 'turn:heading.left')
      put(top(5), ['航向右', 'HDG>'], 'turn:heading.right')
      put(left(5), ['航道左', 'CRS<'], 'turn:course.left')
      put(left(6), ['航道右', 'CRS>'], 'turn:course.right')
    } else {
      put(top(1), ['雷达', 'RDR'], 'radar', !!f.scan?.on)
      put(top(2), ['方式', 'MODE'], 'scan')
      put(top(3), ['方位', 'AZ'], 'width')
      put(top(4), ['行数', 'BARS'], 'bars')
      put(top(5), ['目标', 'TGT'], 'target')
      put(right(3), ['干扰', 'ECM'], 'jammer', f.countermeasures.jamming)
      put(right(4), ['静默', 'EMC'], 'silent', !f.scan?.on && !f.countermeasures.jamming)
    }
  } else if (page === 'stores') {
    ;[...carried(f).slice(0, 4), 'gun'].forEach((name, k) => put(left(k + 1), [named(name, 'chinese'), named(name, 'english')], `weapon:${name}`, f.weapon?.name === name))
    put(top(1), ['导航', 'NAV'], 'mode:navigation', f.mode === 'navigation')
    put(top(2), ['空空', 'A/A'], 'mode:air', f.mode === 'missile' || f.mode === 'gun')
    put(top(3), ['对海', 'A/S'], 'mode:ground', f.mode === 'ground')
  } else put(right(5), ['已阅', 'ACK'], 'read')
  return list
}

// press is what a large display's key asks, or '' where it has nothing to do.
export const press = (own: Own, f: Flight, screen: Large, number: number): string => keys(own, f, screen).find((one) => one.number === number)?.ask ?? ''

function lettered(c: Canvas, own: Own, f: Flight, screen: Large, language: Language): void {
  for (const { number, words, on } of keys(own, f, screen)) {
    const { x, y, align } = AT[number - 1], what = say(words, language)
    const wide = text(c, what, x, y, 27, on ? WHITE : GREEN, align)
    if (on) box(c, align === 'center' ? x - wide / 2 - 5 : align === 'right' ? x - wide - 4 : x - 4, y - 18, wide + 9, 36, WHITE, 2)
  }
}

// ---- the ball ----

// ball is the horizon in a round window: blue over orange, a bar each five degrees with
// its number each ten, and the jet's black wings in front.
function ball(c: Canvas, f: Flight, x: number, y: number, r: number, size: number): void {
  const degree = r / 34 // 34 degrees from the middle to the edge, as the J-11B's shows
  c.save()
  c.beginPath()
  c.arc(x, y, r, 0, 2 * Math.PI)
  c.clip()
  c.translate(x, y)
  c.rotate(-f.roll)
  const level = within(f.pitch / D, -90, 90) * degree
  c.fillStyle = CYAN
  c.fillRect(-r * 1.5, -r * 1.5, r * 3, r * 1.5 + level)
  c.fillStyle = ORANGE
  c.fillRect(-r * 1.5, level, r * 3, r * 4)
  lines(c, [[-r * 1.5, level], [r * 1.5, level]], WHITE, 3)
  lines(c, [[0, -r * 1.5], [0, r * 1.5]], WHITE, 2)
  for (let k = -18; k <= 18; k++) {
    const v = level - k * 5 * degree
    if (!k || Math.abs(v) > r) continue
    const wide = k % 2 ? r * 0.12 : r * 0.24
    lines(c, [[-wide, v], [wide, v]], WHITE, 2.5)
    if (k % 2 === 0) for (const side of [-1, 1]) text(c, String(Math.abs(k * 5)), side * (wide + size * 0.8), v, size, WHITE, 'center')
  }
  c.restore()
  for (const side of [-1, 1]) lines(c, [[x + side * r * 0.52, y], [x + side * r * 0.24, y], [x + side * r * 0.16, y + r * 0.08], [x + side * r * 0.08, y]], DARK, 5)
  c.beginPath()
  c.arc(x, y, 4, 0, 2 * Math.PI)
  c.fillStyle = DARK
  c.fill()
  ring(c, x, y, r, WHITE, 2)
}

// banked is the bank's scale under a ball: ticks to 80 degrees either way, and the mark
// that runs along them.
function banked(c: Canvas, f: Flight, x: number, y: number, r: number, size: number): void {
  const at = (angle: number, reach: number) => [x + Math.sin(angle * D) * reach, y + Math.cos(angle * D) * reach]
  for (let k = -80; k <= 80; k += 5) lines(c, [at(k, r + 3), at(k, r + (k % 15 ? 9 : 15))], WHITE, 2)
  for (const k of [0, 15, 30, 45, 60]) for (const side of k ? [-1, 1] : [1]) {
    const [u, v] = at(k * side, r + 15 + size * 0.75)
    text(c, String(k).padStart(2, '0'), u, v, size, WHITE, 'center')
  }
  const now = within(turned(f.roll + Math.PI) - 180, -85, 85), tip = at(-now, r + 2)
  filled(c, [tip, at(-now - 4, r - 14), at(-now + 4, r - 14)], WHITE)
}

function attitude(c: Canvas, f: Flight, language: Language): void {
  const english = language === 'english', x = 320, y = 370, r = 168, outer = 216
  // the boxed row: speed, heading, height
  lines(c, [[76, 640], [76, 46], [564, 46], [564, 640]], WHITE, 2)
  lines(c, [[76, 96], [564, 96]], WHITE, 2)
  for (const u of [240, 400]) lines(c, [[u, 46], [u, 96]], WHITE, 2)
  text(c, english ? 'IAS km/h' : '表速 公里/时', 150, 22, 25, GREEN, 'center')
  text(c, english ? 'HDG' : '航向', 320, 22, 25, GREEN, 'center')
  text(c, english ? 'ALT m' : '气压高度 米', 490, 22, 25, GREEN, 'center')
  text(c, digits(f.airspeed * HOURLY, 1), 150, 72, 36, WHITE, 'center')
  text(c, `${compass(f.heading, f)}°`, 320, 72, 36, WHITE, 'center')
  text(c, String(Math.round(f.altitude)), 490, 72, 36, WHITE, 'center')
  // T and D, as the J-11B's: here the throttles and the course held
  for (const [words, u, on, colour] of [['T', 106, f.autopilot.throttle, ORANGE], ['D', 534, f.autopilot.on, RED]] as const) {
    if (!on) continue
    box(c, u - 15, 108, 30, 36, colour, 3)
    text(c, words, u, 127, 30, colour, 'center')
  }

  ring(c, x, y, outer, WHITE, 2)
  ball(c, f, x, y, r, 19)
  banked(c, f, x, y, r, 19)
  // the dotted scales: the course's over the ball and the slope's to port of all, two dots
  // to a degree, a ring where the jet's own lies
  const aside = 90
  const across = f.landing ? f.landing.across / D : f.steer ? Math.atan2(f.steer.off, Math.max(f.steer.range, 1000)) / D : null, up = f.landing ? f.landing.up / D : null
  for (const k of [-4, -3, -2, -1, 1, 2, 3, 4]) for (const [u, v] of [[x + k * 18, y - 192], [aside, y + k * 18]]) {
    c.beginPath()
    c.arc(u, v, 3, 0, 2 * Math.PI)
    c.fillStyle = WHITE
    c.fill()
  }
  lines(c, [[x, y - 205], [x, y - 180]], WHITE, 3)
  lines(c, [[aside - 9, y], [aside + 9, y]], WHITE, 3)
  if (across !== null) ring(c, x - within(across, -2.2, 2.2) * 36, y - 192, 9, WHITE, 3)
  if (up !== null) ring(c, aside, y + within(up, -2.2, 2.2) * 36, 9, WHITE, 3)

  // the climb to starboard and what else is flown by, about the foot
  const climb = (v: number) => y - within(v / 100, -1, 1) * 170
  for (let k = -4; k <= 4; k++) lines(c, [[564, climb(k * 25)], [564 - (k % 2 ? 9 : 16), climb(k * 25)]], WHITE, 2)
  filled(c, [[563, climb(f.climb)], [546, climb(f.climb) - 9], [546, climb(f.climb) + 9]], GREEN)
  text(c, String(Math.round(f.climb)), 556, 164, 25, GREEN, 'right')
  text(c, english ? 'm/s' : '米/秒', 556, 188, 21, GREEN, 'right')
  const note = (words: Words, value: string, u: number, v: number) => {
    text(c, say(words, language), u, v, 23, GREEN)
    text(c, value, u + 118, v, 25, WHITE, 'right')
  }
  note(['马赫', 'MACH'], f.mach.toFixed(2), 84, 164) // i18n-format-ok: the jet's own display
  note(['过载', 'G'], f.load.toFixed(1), 84, 192) // i18n-format-ok: the jet's own display
  note(['攻角', 'AOA'], (f.alpha / D).toFixed(1), 84, 618) // i18n-format-ok: the jet's own display
  note(['雷高', 'RALT'], f.radar === null ? '---' : String(Math.round(f.radar)), 438, 618)
  box(c, 212, 598, 216, 40, WHITE, 2) // the slip
  lines(c, [[320, 598], [320, 638]], WHITE, 2)
  c.beginPath()
  c.arc(320 + within(f.side / 0.3, -1, 1) * 92, 618, 12, 0, 2 * Math.PI)
  c.fillStyle = WHITE
  c.fill()
}

// ---- the plans ----

const PLAN = { x: 320, y: 378, radius: 200 }
type Spot = { x: number; y: number; r: number }
const spot = (f: Flight, full: number, north: number, east: number): Spot => {
  const off = Math.atan2(east, north) - f.heading, r = (Math.hypot(north, east) / full) * PLAN.radius
  return { x: PLAN.x + r * Math.sin(off), y: PLAN.y - r * Math.cos(off), r }
}
const seen = (at: Spot) => at.r < 300 && at.x > 14 && at.x < 626 && at.y > 60 && at.y < 640
const ray = (off: number, r: number) => [PLAN.x + r * Math.sin(off), PLAN.y - r * Math.cos(off)]

// rose is the compass round a plan, the jet's heading up.
function rose(c: Canvas, f: Flight, full: number): void {
  ring(c, PLAN.x, PLAN.y, PLAN.radius, WHITE, 2)
  ring(c, PLAN.x, PLAN.y, PLAN.radius / 2, GREY, 1.5)
  for (let k = 0; k < 36; k++) {
    const off = k * 10 * D + f.variation - f.heading
    lines(c, [ray(off, PLAN.radius), ray(off, PLAN.radius - (k % 3 ? 9 : 16))], WHITE, 2)
    if (k % 3) continue
    const [u, v] = ray(off, PLAN.radius - 32)
    text(c, k % 9 ? String(k) : 'NESW'[k / 9], u, v, 23, WHITE, 'center')
  }
  text(c, compass(f.heading, f), PLAN.x, PLAN.y - PLAN.radius - 24, 30, WHITE, 'center')
  text(c, kilometres(full), PLAN.x + PLAN.radius * 0.72 + 12, PLAN.y + PLAN.radius * 0.72 + 12, 23, GREY)
  lines(c, [[PLAN.x, PLAN.y - 18], [PLAN.x, PLAN.y + 18]], WHITE, 4)
  lines(c, [[PLAN.x - 16, PLAN.y - 2], [PLAN.x + 16, PLAN.y - 2]], WHITE, 4)
  lines(c, [[PLAN.x - 8, PLAN.y + 15], [PLAN.x + 8, PLAN.y + 15]], WHITE, 4)
}

function route(c: Canvas, f: Flight, full: number, colour: string): void {
  const points = f.route.map((one) => ({ one, at: spot(f, full, one.north, one.east) }))
  c.save()
  c.beginPath()
  c.rect(14, 60, 612, 580)
  c.clip()
  if (points.length > 1) lines(c, points.map(({ at }) => [at.x, at.y]), colour, 2.5)
  for (const { one, at } of points) {
    if (!seen(at)) continue
    ring(c, at.x, at.y, 9, colour, 3)
    text(c, String(one.number), at.x + 14, at.y - 12, 23, one.number === f.steer?.number ? WHITE : colour)
  }
  c.restore()
}

function map(c: Canvas, own: Own, f: Flight, language: Language): void {
  const full = own.range
  rose(c, f, full)
  route(c, f, full, GREEN)
  const needle = (bearing: number, colour: string, twin: boolean) => {
    const off = bearing - f.heading, s = Math.sin(off), q = Math.cos(off), at = (along: number, side: number) => [PLAN.x + along * s + side * q, PLAN.y - along * q + side * s]
    for (const side of twin ? [-5, 5] : [0]) for (const [from, to] of [[60, 168], [-60, -190]]) lines(c, [at(from, side), at(to, side)], colour, 3)
    filled(c, [at(196, 0), at(168, -12), at(168, 12)], colour)
  }
  if (f.selected.course !== null) for (const way of [0, Math.PI]) lines(c, [ray(f.selected.course - f.heading + way, 36), ray(f.selected.course - f.heading + way, PLAN.radius)], CYAN, 2)
  if (f.beacon) needle(f.beacon.bearing, AMBER, false)
  if (f.steer) needle(f.steer.bearing, GREEN, true)
  const bug = f.selected.heading - f.heading
  filled(c, [ray(bug, PLAN.radius), ray(bug - 0.05, PLAN.radius + 18), ray(bug + 0.05, PLAN.radius + 18)], CYAN)
  const corner = (rows: [Words, string][], u: number, v: number) => rows.forEach(([words, value], k) => {
    text(c, say(words, language), u, v + k * 27, 22, GREEN)
    text(c, value, u + 128, v + k * 27, 24, WHITE, 'right')
  })
  if (f.steer) corner([[['航点', 'WPT'], digits(f.steer.number, 2)], [['方位', 'BRG'], compass(f.steer.bearing, f)], [['距离', 'KM'], kilometres(f.steer.range)], [['时间', 'TTG'], minutes(f.steer.time)]], 10, 122)
  if (f.beacon) corner([[['塔康', 'TCN'], compass(f.beacon.bearing, f)], [['距离', 'KM'], f.beacon.range === null ? '---' : kilometres(f.beacon.range)]], 10, 262)
  corner([[['地速', 'GS'], digits(f.groundspeed * HOURLY, 1)], [['风', 'WIND'], `${compass(f.wind.from, f)}/${Math.round(f.wind.speed)}`]], 498, 570)
}

// contact is one on the plan: a square, a ring round a friend's, a diamond for the
// unknown or a hull for a ship, its course a line, its height in kilometres beside it, corners round the
// one chosen.
function contact(c: Canvas, f: Flight, one: Contact, at: Spot): void {
  const colour = KIND[one.kind], h = 9, off = one.heading - f.heading
  if (one.ship) lines(c, [[at.x - 15, at.y - 5], [at.x + 15, at.y - 5], [at.x + 9, at.y + 7], [at.x - 9, at.y + 7]], colour, 3, true)
  else if (one.kind === 'friend') ring(c, at.x, at.y, h, colour, 3)
  else if (one.kind === 'unknown') lines(c, [[at.x, at.y - 12], [at.x + 12, at.y], [at.x, at.y + 12], [at.x - 12, at.y]], colour, 3, true)
  else box(c, at.x - h, at.y - h, 2 * h, 2 * h, colour, 3)
  if (one.speed > 5) lines(c, [[at.x + 12 * Math.sin(off), at.y - 12 * Math.cos(off)], [at.x + 34 * Math.sin(off), at.y - 34 * Math.cos(off)]], colour, 3)
  if (one.altitude > 50) text(c, (one.altitude / 1000).toFixed(1), at.x + 17, at.y + 17, 20, colour) // i18n-format-ok: the jet's own display
  if (one.chosen) for (const [a, b] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) lines(c, [[at.x + a * 9, at.y + b * 20], [at.x + a * 20, at.y + b * 20], [at.x + a * 20, at.y + b * 9]], WHITE, 3)
}

function situation(c: Canvas, own: Own, f: Flight, language: Language): void {
  const full = span(own, f)
  rose(c, f, full)
  route(c, f, full, GREY)
  if (f.scan) {
    for (const side of [-1, 1]) lines(c, [ray(f.scan.middle + side * f.scan.half, 40), ray(f.scan.middle + side * f.scan.half, PLAN.radius)], f.scan.on ? GREEN : GREY, 2)
    if (f.scan.on) lines(c, [ray(f.scan.sweep, PLAN.radius), ray(f.scan.sweep, PLAN.radius - 24)], GREEN, 4)
  }
  if (f.cursor) {
    const [u, v] = ray(f.cursor.bearing, within((f.cursor.range / full) * PLAN.radius, 0, PLAN.radius))
    for (const side of [-1, 1]) lines(c, [[u + side * 9, v - 12], [u + side * 9, v + 12]], CYAN, 3)
  }
  for (const one of f.threats) {
    const at = one.place && spot(f, full, one.place.north, one.place.east), [u, v] = at && seen(at) ? [at.x, at.y] : ray(one.bearing, PLAN.radius - 58), colour = one.level === 'search' ? AMBER : RED
    if (one.level !== 'search') lines(c, [[PLAN.x, PLAN.y], [u, v]], RED, 1.5)
    lines(c, [[u, v - 19], [u + 19, v + 14], [u - 19, v + 14]], colour, 2.5, true)
    text(c, one.letters, u, v + 3, 19, colour, 'center')
  }
  if (f.target && f.zone && f.mode === 'missile') { // the reach along the target's bearing
    const off = Math.atan2(f.target.east, f.target.north) - f.heading, at = (range: number) => within((range / full) * PLAN.radius, 0, PLAN.radius)
    for (const [range, colour] of [[f.zone.most, GREEN], [f.zone.sure, WHITE]] as const) ring(c, PLAN.x, PLAN.y, at(range), colour, 2.5, off - Math.PI / 2 - 0.2, off - Math.PI / 2 + 0.2)
  }
  for (const one of [...f.contacts].sort((a, b) => Number(a.chosen) - Number(b.chosen))) {
    const at = spot(f, full, one.north, one.east)
    if (seen(at)) contact(c, f, one, at)
  }
  if (f.scan) text(c, f.scan.on ? say(SCANS[f.scan.mode], language) : say(['静默', 'SILENT'], language), 10, 122, 25, f.scan.on ? GREEN : AMBER)
  if (f.scan?.on) text(c, `±${Math.round(f.scan.half / D)}° ${f.scan.bars}`, 10, 152, 24, GREEN)
  const target = f.target
  if (!target) return
  const rows: [Words, string][] = [
    [['目标', 'TGT'], say(KINDS[target.kind], language)], [['距离', 'KM'], kilometres(target.range)], [['高度', 'ALT'], String(Math.round(target.altitude))], [['航向', 'HDG'], compass(target.heading, f)],
    [['速度', 'KM/H'], String(Math.round(target.speed * HOURLY))], [['接近', 'CLO'], String(Math.round(target.closure * HOURLY))],
  ]
  rows.slice(0, 3).forEach(([words, value], k) => {
    text(c, say(words, language), 10, 556 + k * 27, 22, GREEN)
    text(c, value, 146, 556 + k * 27, 24, WHITE, 'right')
  })
  rows.slice(3).forEach(([words, value], k) => {
    text(c, say(words, language), 490, 556 + k * 27, 22, GREEN)
    text(c, value, 630, 556 + k * 27, 24, WHITE, 'right')
  })
}

// ---- stores and systems ----

// SHAPE is the jet's outline from above, one half: metres ahead of the middle and out
// to a side. HANG is where each station stands on it.
const SHAPE = [[13.4, 0], [11, 0.55], [8.4, 0.9], [6, 1.25], [4.9, 1.7], [2.7, 3.2], [2.1, 3.2], [2.9, 2.2], [-1.6, 7.4], [-3, 7.4], [-3.7, 2.4], [-4.6, 2.4], [-7, 4.9], [-8.1, 4.9], [-7.5, 2.1], [-7, 1.8], [-7, 0.6], [-8.2, 0.3], [-8.2, 0]]
export const HANG: Record<number, readonly [ahead: number, out: number]> = {
  1: [-2.05, -7.53], 2: [-2.08, -6.34], 3: [-0.35, -4.89], 4: [0.52, -3.49], 5: [-1.45, -1.27], 6: [2, 0], 7: [-2.99, 0], 8: [-1.45, 1.27], 9: [0.52, 3.49], 10: [-0.35, 4.89], 11: [-2.08, 6.34], 12: [-2.05, 7.53],
}
const METRE = 24, MIDDLE = { x: 350, y: 372 }
const above = (ahead: number, out: number) => [MIDDLE.x + out * METRE, MIDDLE.y - (ahead - 2.6) * METRE]

function stores(c: Canvas, f: Flight, language: Language): void {
  const english = language === 'english'
  for (const side of [-1, 1]) lines(c, SHAPE.map(([ahead, out]) => above(ahead, side * out)), GREY, 2)
  for (const one of f.loads) {
    const place = HANG[one.station]
    if (!place) continue
    const [u, v] = above(...place), held = one.name && one.count > 0, next = held && f.weapon?.station === one.station
    if (!held) {
      lines(c, [[u, v - 9], [u, v + 9]], GREY, 2)
      continue
    }
    const long = one.name === 'pl10' ? 24 : one.name === 'yj83k' ? 40 : 32
    lines(c, [[u, v - long], [u, v + long]], next ? WHITE : GREEN, one.name === 'yj83k' ? 9 : 6)
    lines(c, [[u - 8, v + long], [u + 8, v + long]], next ? WHITE : GREEN, 3)
    if (next) box(c, u - 14, v - long - 8, 28, 2 * long + 16, WHITE, 2)
    text(c, String(one.station), u, v + long + 20, 19, WHITE, 'center')
  }
  const count = new Map<string, number>()
  for (const one of f.loads) if (one.name) count.set(one.name, (count.get(one.name) ?? 0) + one.count)
  carried(f).slice(0, 4).forEach((name, k) => text(c, `×${count.get(name)}`, 6, 76 + k * 107.5 + 32, 25, WHITE))
  text(c, String(f.gun), 6, 76 + Math.min(4, carried(f).length) * 107.5 + 32, 25, f.gun ? WHITE : RED)
  text(c, say(f.armed ? ['待发', 'ARMED'] : ['保险', 'SAFE'], language), 630, 76, 30, f.armed ? RED : GREEN, 'right')
  text(c, say(MODES[f.mode], language), 630, 112, 27, WHITE, 'right')
  const { chaff, flares } = f.countermeasures
  ;([[['箔条', 'CHF'], chaff], [['红外弹', 'FLR'], flares]] as [Words, number][]).forEach(([words, left], k) => {
    text(c, say(words, language), 6, 588 + k * 32, 23, GREEN)
    text(c, String(left), 126, 588 + k * 32, 26, left > 10 ? WHITE : AMBER, 'right')
  })
  if (f.mode === 'ground' && f.weapon?.name === SHIP) { // the anti-ship missile: the station it goes from, the ship it goes at and what it waits for
    const ship = f.target?.ship ? f.target : null, rows: [Words, string][] = [[['挂点', 'STA'], String(f.weapon.station || '--')], [['目标', 'KM'], ship ? kilometres(ship.range) : '---'], [['方位', 'BRG'], ship ? compass(Math.atan2(ship.east, ship.north), f) : '---']]
    rows.forEach(([words, value], k) => {
      text(c, say(words, language), 500, 540 + k * 27, 22, GREEN)
      text(c, value, 630, 540 + k * 27, 24, WHITE, 'right')
    })
    text(c, say(launch(f), language), 630, 624, 27, f.weapon.ready ? WHITE : AMBER, 'right')
  }
  f.rounds.slice(0, 4).forEach((one, k) => text(c, `${named(one.name, language)} ${one.time === null ? '--' : Math.max(0, Math.round(one.time))}${one.own ? (english ? ' A' : ' 主动') : ''}`, 630, 160 + k * 30, 23, GREEN, 'right'))
}

// SURFACES are the surfaces the systems page draws, by their drives: where each stands
// and how far it goes at full travel.
export const SURFACES: readonly { drive: string; x: number; y: number; most: number }[] = [
  { drive: 'canard.left', x: 232, y: 150, most: 0.9 }, { drive: 'canard.right', x: 408, y: 150, most: 0.9 },
  { drive: 'aileron.left', x: 130, y: 270, most: 0.61 }, { drive: 'aileron.right', x: 510, y: 270, most: 0.61 },
  { drive: 'trailing.left', x: 220, y: 285, most: 0.61 }, { drive: 'trailing.right', x: 420, y: 285, most: 0.61 },
  { drive: 'stabilator.left', x: 232, y: 385, most: 0.35 }, { drive: 'stabilator.right', x: 408, y: 385, most: 0.35 },
]

function systems(c: Canvas, own: Own, f: Flight, language: Language): void {
  const failed = f.cautions.some((one) => one.name === 'flight_controls' || one.name === 'mechanical')
  for (const { drive, x, y, most } of SURFACES) { // each a bar that rises or falls from its line
    const value = f.drive(drive), off = within(value / most, -1, 1) * 30
    lines(c, [[x - 34, y], [x + 34, y]], GREY, 2)
    c.fillStyle = failed ? AMBER : GREEN
    c.fillRect(x - 20, Math.min(y, y + off), 40, Math.max(2, Math.abs(off)))
    text(c, String(Math.round(value / D)), x, y - 46, 21, WHITE, 'center')
  }
  const rudder = within(f.drive('rudder') / 0.44, -1, 1) * 46
  lines(c, [[270, 330], [370, 330]], GREY, 2)
  c.fillStyle = failed ? AMBER : GREEN
  c.fillRect(Math.min(320, 320 + rudder), 320, Math.max(2, Math.abs(rudder)), 20)
  // what is out, and the legs
  const states: [Words, boolean, boolean][] = [
    [['减速板', 'BRAKE'], f.drive('speedbrake') > 0.02, false], [['尾钩', 'HOOK'], f.drive('hook') > 0.5, false], [['受油杆', 'PROBE'], f.drive('probe') > 0.02, false], [['机翼折叠', 'FOLD'], f.drive('fold') > 0.02, true],
    [['座舱盖', 'CANOPY'], f.drive('canopy') > 0.02, true], [['发射杆', 'BAR'], f.drive('bar') > 0.5, false],
  ]
  states.forEach(([words, out, grave], k) => {
    const x = 90 + (k % 3) * 230, y = 452 + Math.floor(k / 3) * 38
    text(c, say(words, language), x, y, 25, out ? (grave ? AMBER : WHITE) : GREY, 'center')
  })
  ;(['gear_left', 'gear_nose', 'gear_right'] as const).forEach((leg, k) => {
    const bad = f.cautions.some((one) => one.name === leg), x = 284 + k * 36, y = k === 1 ? 200 : 222
    if (f.gear > 0.98 && !bad) filled(c, [[x - 12, y - 12], [x + 12, y - 12], [x + 12, y + 12], [x - 12, y + 12]], GREEN)
    else box(c, x - 12, y - 12, 24, 24, bad ? RED : f.gear > 0.02 ? AMBER : GREY, 3)
  })
  // the faults, the gravest first, those not yet seen boxed
  const order = { warning: 0, caution: 1, advisory: 2 }, colour = { warning: RED, caution: AMBER, advisory: GREEN }
  ;[...f.cautions].sort((a, b) => order[a.level] - order[b.level]).slice(0, 9).forEach((one, k) => {
    const x = 20 + (k % 3) * 205, y = 548 + Math.floor(k / 3) * 34, wide = text(c, say(CAUTIONS[one.name], language), x, y, 24, colour[one.level])
    if (!own.read.includes(one.name)) box(c, x - 5, y - 16, wide + 10, 32, colour[one.level], 2)
  })
  text(c, say(f.power.main ? ['主电源', 'MAIN PWR'] : f.power.battery ? ['蓄电池', 'BATTERY'] : ['无电源', 'NO POWER'], language), 320, 60, 24, f.power.main ? GREEN : AMBER, 'center')
}

// ---- the small ones ----

function standby(c: Canvas, f: Flight, language: Language): void {
  ball(c, f, 230, 160, 126, 16)
  banked(c, f, 230, 160, 126, 0.01)
  text(c, language === 'english' ? 'km/h' : '公里/时', 8, 24, 20, GREEN)
  text(c, digits(f.airspeed * HOURLY, 1), 8, 54, 34, WHITE)
  text(c, language === 'english' ? 'm' : '米', 452, 24, 20, GREEN, 'right')
  text(c, String(Math.round(f.altitude)), 452, 54, 34, WHITE, 'right')
  text(c, compass(f.heading, f), 8, 288, 30, WHITE)
  text(c, `${Math.round(f.pressure)}`, 452, 288, 26, CYAN, 'right')
}

function threats(c: Canvas, f: Flight, language: Language): void {
  const x = 304, y = 158, r = 140
  ring(c, x, y, r, GREEN, 2)
  ring(c, x, y, r * 0.55, GREY, 1.5)
  for (let k = 0; k < 12; k++) lines(c, [[x + r * Math.sin(k * 30 * D), y - r * Math.cos(k * 30 * D)], [x + (r - 10) * Math.sin(k * 30 * D), y - (r - 10) * Math.cos(k * 30 * D)]], GREEN, 2)
  lines(c, [[x, y - 12], [x + 8, y + 10], [x - 8, y + 10]], WHITE, 2, true)
  for (const one of f.threats) {
    const away = r * { search: 0.8, lock: 0.5, launch: 0.27 }[one.level], u = x + away * Math.sin(one.bearing), v = y - away * Math.cos(one.bearing), colour = one.level === 'search' ? AMBER : RED
    if (one.level === 'launch' && f.time % 0.5 > 0.3) continue
    text(c, one.letters, u, v, 26, colour, 'center')
    if (one.level !== 'search') ring(c, u, v, 21, colour, 2.5)
  }
  const { chaff, flares, jamming } = f.countermeasures
  text(c, `${say(['箔条', 'C'], language)} ${chaff}`, 8, 24, 24, chaff > 10 ? GREEN : AMBER)
  text(c, `${say(['红外弹', 'F'], language)} ${flares}`, 8, 54, 24, flares > 10 ? GREEN : AMBER)
  if (jamming) text(c, say(['干扰', 'JAM'], language), 8, 84, 24, RED)
}

function table(c: Canvas, rows: readonly (readonly [Words, string, string?])[], language: Language, step = 48): void {
  rows.forEach(([words, value, colour], k) => {
    text(c, say(words, language), 16, 32 + k * step, 28, GREEN)
    text(c, value, 444, 32 + k * step, 32, colour ?? WHITE, 'right')
  })
}

const radios = (c: Canvas, f: Flight, language: Language) =>
  table(c, [
    [['一号电台', 'COM 1'], f.radios[0] || '---'], [['二号电台', 'COM 2'], f.radios[1] || '---'], [['识别码', 'IFF'], f.code || '----'],
    [['塔康', 'TACAN'], f.beacon ? `${compass(f.beacon.bearing, f)} ${f.beacon.range === null ? '---' : kilometres(f.beacon.range)}` : '---'], [['着舰', 'ILS'], f.landing ? say(['已截获', 'ON'], language) : '---'], [['气压', 'QNH'], String(Math.round(f.pressure))],
  ], language)

const times = (c: Canvas, f: Flight, language: Language) => {
  const place = (value: number, marks: string, width: number) => { const all = Math.round(Math.abs(value) * 600), d = Math.floor(all / 600); return `${marks[value < 0 ? 1 : 0]}${digits(d, width)}°${((all - d * 600) / 10).toFixed(1).padStart(4, '0')}` } // i18n-format-ok: the jet's own display
  table(c, [
    [['时间', 'UTC'], clock(f.clock)], [['纬度', 'LAT'], place(f.position.latitude, 'NS', 2)], [['经度', 'LONG'], place(f.position.longitude, 'EW', 3)],
    [['航点', 'WPT'], f.steer ? `${digits(f.steer.number, 2)} ${minutes(f.steer.time)}` : '---'], [['气温', 'OAT'], `${Math.round(f.outside)}°C`], [['风', 'WIND'], `${compass(f.wind.from, f)}/${Math.round(f.wind.speed)}`],
  ], language)
}

// HEAT is the most the turbines may run at, C, and the engines page's full column.
const HEAT = { most: 900, full: 1100 }
function engines(c: Canvas, f: Flight, language: Language): void {
  f.engines.slice(0, 2).forEach((one, k) => {
    const x = k ? 270 : 22
    column(c, x, 46, 34, 170, one.speed / 1.1, GREEN, 1.02 / 1.1)
    column(c, x + 60, 46, 34, 170, one.heat / HEAT.full, one.heat > HEAT.most ? RED : AMBER, HEAT.most / HEAT.full)
    column(c, x + 120, 46, 34, 170, one.nozzle, CYAN)
    ;[String(Math.round(one.speed * 100)), String(Math.round(one.heat)), String(Math.round(one.nozzle * 100))].forEach((value, i) => text(c, value, x + 17 + i * 60, 238, 25, WHITE, 'center'))
    ;(['转速', '温度', '喷口'] as const).forEach((words, i) => text(c, say([words, ['RPM', 'EGT', 'NOZ'][i]], language), x + 17 + i * 60, 26, 21, GREEN, 'center'))
    text(c, `${say(['耗油', 'FF'], language)} ${Math.round(one.flow * 3600)}`, x + 77, 270, 24, WHITE, 'center')
    text(c, one.reheat ? say(['加力', 'A/B'], language) : `${say(['滑油', 'OIL'], language)} ${Math.round(one.oil)}`, x + 77, 298, 24, one.reheat ? ORANGE : WHITE, 'center')
  })
}

function fuel(c: Canvas, f: Flight, language: Language): void {
  const { inside, capacity, outside, flow, bingo, joker } = f.fuel, colour = inside + outside <= bingo ? RED : inside + outside <= joker ? AMBER : GREEN
  column(c, 24, 30, 62, 262, inside / Math.max(1, capacity), colour, bingo / Math.max(1, capacity))
  const rows: [Words, string][] = [
    [['总油量', 'TOTAL'], String(Math.round((inside + outside) / 10) * 10)], [['机内', 'INT'], String(Math.round(inside / 10) * 10)], [['外挂', 'EXT'], String(Math.round(outside / 10) * 10)],
    [['返航', 'BINGO'], String(Math.round(bingo / 10) * 10)], [['耗油', 'KG/MIN'], String(Math.round(flow * 60))], [['续航', 'TIME'], minutes(flow > 0.05 ? (inside + outside) / flow : null)],
  ]
  rows.forEach(([words, value], k) => {
    text(c, say(words, language), 120, 40 + k * 46, 27, GREEN)
    text(c, value, 444, 40 + k * 46, 31, k ? WHITE : colour, 'right')
  })
  if (f.fuel.dump) text(c, say(['放油', 'DUMP'], language), 55, 312, 24, AMBER, 'center')
}

function hydraulics(c: Canvas, f: Flight, language: Language): void {
  f.hydraulics.slice(0, 2).forEach((share, k) => {
    column(c, 40 + k * 90, 60, 42, 220, share, share < 0.6 ? RED : GREEN, 0.6)
    text(c, String(Math.round(share * 28)), 61 + k * 90, 300, 26, WHITE, 'center') // MPa, of 28
    text(c, String(k + 1), 61 + k * 90, 36, 24, GREEN, 'center')
  })
  const gave = (names: readonly string[]) => !f.cautions.some((one) => names.includes(one.name))
  ;([
    [['左发电机', 'L GEN'], gave(['generator_left', 'generators'])], [['右发电机', 'R GEN'], gave(['generator_right', 'generators'])], [['蓄电池', 'BATT'], gave(['battery'])], [['辅助动力', 'APU'], f.auxiliary > 0.98],
  ] as [Words, boolean][]).forEach(([words, on], k) => {
    text(c, say(words, language), 240, 50 + k * 48, 27, GREEN)
    text(c, say(on ? ['通', 'ON'] : ['断', 'OFF'], language), 444, 50 + k * 48, 29, on ? WHITE : k === 3 ? GREY : AMBER, 'right')
  })
  text(c, say(['座舱高度', 'CABIN'], language), 240, 242, 27, GREEN)
  text(c, String(Math.round(f.cabin / 10) * 10), 444, 242, 29, WHITE, 'right')
}

function faults(c: Canvas, f: Flight, language: Language): void {
  const order = { warning: 0, caution: 1, advisory: 2 }, colour = { warning: RED, caution: AMBER, advisory: GREEN }, all = [...f.cautions].sort((a, b) => order[a.level] - order[b.level])
  all.slice(0, 14).forEach((one, k) => text(c, say(CAUTIONS[one.name], language), 14 + (k % 2) * 226, 30 + Math.floor(k / 2) * 41, 27, colour[one.level]))
  if (!all.length) text(c, say(['正常', 'NORMAL'], language), 230, 160, 34, GREEN, 'center')
}

const SMALL: Record<Minor, (c: Canvas, f: Flight, language: Language) => void> = { attitude: standby, threats, radios, clock: times, engines, fuel, hydraulics, faults }

// ---- the read-out ----

// ROWS are the middles of its five windows.
const ROWS = [62.5, 232.5, 402.5, 572.5, 742.5]
const value = (f: Flight, place: Place, language: Language): string => {
  switch (place) {
    case 'radio_one': return f.radios[0] ?? ''
    case 'radio_two': return f.radios[1] ?? ''
    case 'code': return f.code
    case 'landing': return f.landing ? say(['通', 'ON'], language) : '-'
    case 'beacon': return f.beacon?.range == null ? '-' : kilometres(f.beacon.range)
    case 'waypoint': return f.steer ? digits(f.steer.number, 2) : '-'
    case 'pressure': return String(Math.round(f.pressure))
    case 'floor': return String(Math.round(f.floor))
    case 'bingo': return String(Math.round(f.fuel.bingo / 10) * 10)
    case 'timer': return minutes(f.clock % 3600)
    case 'heading': return compass(f.selected.heading, f)
    case 'course': return f.selected.course === null ? '-' : compass(f.selected.course, f)
    case 'altitude': return f.autopilot.altitude === null ? '-' : String(Math.round(f.autopilot.altitude))
    case 'speed': return f.autopilot.speed === null ? '-' : String(Math.round(f.autopilot.speed * HOURLY))
  }
}

function upfront(c: Canvas, own: Own, f: Flight, language: Language): void {
  const typed = own.entry
  LINES[own.lines].forEach((pair, k) =>
    pair.forEach((place, side) => {
      const x = side ? 322 : 8, right = side ? 612 : 298, held = typed?.place === place
      const room = right - x - text(c, say(PLACES[place], language), x, ROWS[k], 38, GREEN) - 14
      const shown = held ? `${typed.digits}_` : value(f, place, language)
      text(c, shown, right, ROWS[k] + 2, Math.min(48, room / (LETTER * shown.length)), held && typed.wrong ? RED : held ? WHITE : GREEN, 'right') // a channel and its frequency are long
    })
  )
  if (own.lines !== 1) return
  text(c, clock(f.clock), 310, ROWS[2], 64, GREEN, 'center')
  text(c, `${say(['航向', 'HDG'], language)} ${compass(f.heading, f)}`, 310, ROWS[3], 52, GREEN, 'center')
  text(c, `${say(['油量', 'FUEL'], language)} ${Math.round((f.fuel.inside + f.fuel.outside) / 10) * 10}`, 310, ROWS[4], 52, GREEN, 'center')
}

// dial is the round standby: a ball seen by the light on it, with no light of its own.
function dial(c: Canvas, f: Flight): void {
  ball(c, f, 200, 200, 160, 18)
  banked(c, f, 200, 200, 160, 0.01)
}

// draw puts a screen on its glass.
export function draw(c: Canvas, own: Own, f: Flight, screen: Screen, language: Language): void {
  const { width, height } = SIZE[screen]
  c.fillStyle = DARK
  c.fillRect(0, 0, width, height)
  c.setLineDash([])
  if (screen === 'upfront') return upfront(c, own, f, language)
  if (screen === 'dial') return dial(c, f)
  if (screen === 'left_low' || screen === 'right_low') {
    const pages = LOW[screen], page = pages[own.low[screen]]
    SMALL[page](c, f, language)
    pages.forEach((one, k) => {
      const x = 72.5 + k * 105, wide = text(c, say(MINOR[one], language), x, 334, 24, one === page ? WHITE : GREEN, 'center')
      if (one === page) box(c, x - wide / 2 - 4, 319, wide + 8, 30, WHITE, 2)
    })
    return
  }
  const page = own.page[screen]
  if (page === 'attitude') attitude(c, f, language)
  else if (page === 'map') map(c, own, f, language)
  else if (page === 'situation') situation(c, own, f, language)
  else if (page === 'stores') stores(c, f, language)
  else systems(c, own, f, language)
  lettered(c, own, f, screen, language)
}
