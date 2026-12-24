// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The F-35's one large display (claude/plans/air-f35.md): 20 by 8 inches of
// glass, 2560 by 1024 dots, in two halves that work apart. Each half has a strip
// an inch high along its top and two portals under it, or one across both, and
// everything is worked by touch. The strip, the portals, the pages' names, their
// tabs, triangles and colours follow DVIDS 2390272 (the full mission simulator)
// and 5529853 (a demonstrator), and FlightGlobal's account of the simulator. What
// no picture shows is guessed: which page a touch brings up, the page menu, the
// tanks' sizes and the order they empty in, and the dials' limits.
//
// Pure: the engine says how the jet stands and gives a context for each half, and
// press answers what a touch asks of the jet.

const D = Math.PI / 180
const FEET = 1 / 0.3048, KNOTS = 1 / 0.514444, MILES = 1 / 1852, POUNDS = 1 / 0.45359237

// SIZE is one half's dots; STRIP the height of the strip across its top.
export const SIZE = { width: 1280, height: 1024 }
export const STRIP = 128
const PORTAL = SIZE.width / 2, HIGH = SIZE.height - STRIP

export type Page = 'TSD' | 'ATT' | 'ENG' | 'FUEL' | 'FCS' | 'SMS' | 'ICAWS' | 'BLANK'
export const PAGES: Page[] = ['TSD', 'ATT', 'ENG', 'FUEL', 'FCS', 'SMS', 'ICAWS', 'BLANK']

// Panorama is what the pilot has made of the display.
export interface Panorama {
  pages: Page[] // the four portals', left to right
  tabs: [Page, Page][] // the two each portal keeps at its foot
  wide: [number, number] // for each half, the portal across all of it, or -1
  menu: number // the portal showing the page menu, or -1
  chosen: number // the portal the strip's touches bring a page to
  range: number // nautical miles from the jet to the tactical page's outer ring
}
export interface Contact {
  name: string // what press answers with
  north: number // m from the jet
  east: number
  altitude: number // m
  heading: number // rad from north
  speed: number // m/s
  kind: 'friend' | 'unknown' | 'hostile'
  chosen: boolean
}
export interface Round { station: number; name: string; count: number }
export interface State {
  mode: string // the master mode: "NAV", "AA"
  clock: number // s since midnight, UTC
  heading: number // rad, magnetic
  pitch: number // rad
  roll: number // rad, + right wing down
  path: number // rad, the climb angle flown
  airspeed: number // m/s calibrated
  groundspeed: number // m/s
  mach: number
  load: number // g
  alpha: number // rad
  altitude: number // m
  radar: number | null // m
  climb: number // m/s
  weight: number // kg
  engine: { thrust: number; heat: number; nozzle: number; fan: number; core: number; oil: number; flow: number } // thrust 1 at full dry and 1.5 in full reheat; heat C; nozzle, fan and core shares; oil psi; flow kg/s
  hydraulics: [number, number] // psi
  fuel: { inside: number; capacity: number; outside: number; joker: number; bingo: number; dump: boolean; refuel: boolean } // kg; dumping, and the receptacle's doors open
  surfaces: { flaperon: [number, number]; tail: [number, number]; rudder: [number, number]; slat: number } // rad, port then starboard, + trailing edge down or to port
  stick: [number, number] // right and aft, -1 to 1
  gear: number // 0 up to 1 down and locked
  autopilot: boolean
  throttle: boolean // the autothrottle
  rounds: Round[] // what hangs, by station
  gun: number // rounds left
  weapon: string // the one selected, or ""
  armed: boolean
  cautions: { words: string; level: 'warning' | 'caution' | 'advisory' }[]
  contacts: Contact[]
  route: { north: number; east: number; next: boolean }[] // m from the jet
  steer: { name: string; bearing: number; range: number; time: number } | null
  radios: [string, string]
}

export function fresh(): Panorama {
  return {
    pages: ['SMS', 'TSD', 'ATT', 'FCS'],
    tabs: [['FUEL', 'ENG'], ['ATT', 'ICAWS'], ['TSD', 'ENG'], ['FUEL', 'ICAWS']],
    wide: [-1, -1],
    menu: -1,
    chosen: 1,
    range: 40,
  }
}

// ---- touch ----

// Key is a place to touch. press works the last one under a finger, so what lies
// on top is asked first.
interface Key {
  x: number
  y: number
  w: number
  h: number
  words: string
  act: string
  look: 'word' | 'tab' | 'left' | 'right' | 'up' | 'down' | 'danger' | 'box' | 'none'
  on?: boolean
}
interface Frame { index: number; x: number; w: number }

// frames is the portals a half shows.
function frames(p: Panorama, half: 0 | 1): Frame[] {
  const wide = p.wide[half]
  if (wide >= 0) return [{ index: wide, x: 0, w: SIZE.width }]
  return [0, 1].map((k) => ({ index: half * 2 + k, x: k * PORTAL, w: PORTAL }))
}

// keys is every place a half can be touched.
function keys(p: Panorama, s: State, half: 0 | 1): Key[] {
  const list: Key[] = []
  const add = (x: number, y: number, w: number, h: number, words: string, act: string, look: Key['look'] = 'word', on = false) => void list.push({ x, y, w, h, words, act, look, on })
  const strip: [number, number, string][] = half === 0
    ? [[0, 150, 'bring:ENG'], [150, 190, 'bring:FUEL'], [340, 200, 'bring:SMS'], [540, 160, 'bring:FCS'], [700, 380, 'bring:ICAWS'], [1080, 100, 'autopilot'], [1180, 100, 'throttle']]
    : [[640, 130, `menu:${p.chosen}`], [770, 330, 'bring:TSD']]
  for (const [x, w, act] of strip) add(x, 0, w, STRIP, '', act, 'none')
  for (const f of frames(p, half)) {
    const { index, x, w } = f, foot = SIZE.height
    if (p.menu === index) {
      PAGES.forEach((page, i) => add(x + w / 2 - 230 + (i % 2) * 240, STRIP + 170 + Math.floor(i / 2) * 130, 220, 100, page, `page:${index}:${page}`, 'box', page === p.pages[index]))
      add(x, STRIP, 170, 90, '', `menu:${index}`, 'none')
      continue
    }
    add(x, STRIP, 170, 90, '', `menu:${index}`, 'none')
    p.tabs[index].forEach((page, i) => add(x + w / 2 - 150 + i * 150, foot - 78, 150, 78, page, `tab:${index}:${i}`, 'tab'))
    const inner = index % 2 === 0
    add(inner ? x + w - 80 : x + 10, foot - 84, 70, 74, '', `wide:${index}`, inner !== (w > PORTAL) ? 'right' : 'left')
    add(inner ? x + 10 : x + w - 80, foot - 84, 70, 74, '', `menu:${index}`, 'up')
    const page = p.pages[index]
    if (page === 'TSD') {
      add(x + w - 90, STRIP + 120, 80, 60, '', 'range:up', 'up')
      add(x + w - 90, STRIP + 240, 80, 60, '', 'range:down', 'down')
      const view = tactical(f)
      for (const c of s.contacts) {
        const at = placed(view, p.range, s.heading, c.north, c.east)
        if (at) add(at.x - 34, at.y - 34, 68, 68, '', `contact:${c.name}`, 'none')
      }
    } else if (page === 'FUEL') {
      add(x + 14, STRIP + 300, 130, 60, 'DUMP', 'dump', 'word', s.fuel.dump)
      add(x + w - 150, STRIP + 640, 136, 116, 'REFUEL', 'refuel', 'danger', s.fuel.refuel)
    } else if (page === 'SMS') {
      const names = carried(s)
      names.forEach((name, i) => add(x + 14, STRIP + 170 + i * 84, 170, 68, name, `weapon:${name}`, 'word', name === s.weapon))
      add(x + w - 160, STRIP + 170, 146, 68, s.armed ? 'ARM' : 'SAFE', 'arm', 'word', s.armed)
    } else if (page === 'FCS') add(x + w - 150, STRIP + 560, 136, 76, 'RESET', 'reset')
    else if (page === 'ATT') add(x + w - 130, STRIP + 14, 116, 60, 'AP', 'autopilot', 'word', s.autopilot)
  }
  return list
}

// press works a touch at a half's dots, and answers what it asks of the jet:
// "dump", "refuel", "arm", "reset", "autopilot", "throttle", "weapon:NAME" or
// "contact:NAME", or "" for one the display answers itself or that meets
// nothing.
export function press(p: Panorama, s: State, half: 0 | 1, x: number, y: number): string {
  const hit = keys(p, s, half).reverse().find((k) => x >= k.x && x < k.x + k.w && y >= k.y && y < k.y + k.h)
  const under = y >= STRIP ? frames(p, half).find((f) => x >= f.x && x < f.x + f.w) : undefined
  if (under) p.chosen = under.index
  if (!hit) return ''
  const [act, first, second] = hit.act.split(':')
  if (act === 'menu') p.menu = p.menu === Number(first) ? -1 : Number(first)
  else if (act === 'page') {
    show(p, Number(first), second as Page)
    p.menu = -1
  } else if (act === 'tab') {
    const index = Number(first), slot = Number(second), page = p.tabs[index][slot]
    p.tabs[index][slot] = p.pages[index]
    p.pages[index] = page
  } else if (act === 'wide') {
    const index = Number(first), side = Math.floor(index / 2)
    p.wide[side] = p.wide[side] === index ? -1 : index
    p.menu = -1
  } else if (act === 'bring') {
    show(p, p.chosen, first as Page)
    p.menu = -1
  } else if (act === 'range') p.range = Math.max(5, Math.min(160, first === 'up' ? p.range * 2 : p.range / 2))
  else return hit.act
  return ''
}
// show puts a page in a portal. One of its tabs that had it takes the page it
// replaces.
function show(p: Panorama, index: number, page: Page): void {
  const slot = p.tabs[index].indexOf(page)
  if (slot >= 0) p.tabs[index][slot] = p.pages[index]
  p.pages[index] = page
}

// carried is the weapons aboard, each name once: the gun, then by station.
function carried(s: State): string[] {
  return [...new Set([...(s.gun > 0 ? ['GUN'] : []), ...s.rounds.filter((r) => r.count > 0).map((r) => r.name)])]
}

// ---- drawing ----

const C = {
  back: '#05080b', frame: '#dfe7ea', touch: '#38d3e4', chosen: '#46ee72', hostile: '#ff4b46', friend: '#49b6ff', unknown: '#ffe15a',
  caution: '#ffb52e', dim: '#76838a', sensor: '#d763d9', sky: '#2c64ae', ground: '#574049', fuel: '#a9d4ee',
}
const FONT = "'Hornet Display', monospace"

export type Context = Pick<
  CanvasRenderingContext2D,
  'beginPath' | 'moveTo' | 'lineTo' | 'closePath' | 'arc' | 'rect' | 'stroke' | 'fill' | 'fillRect' | 'strokeRect' | 'fillText' | 'strokeText' | 'save' | 'restore' | 'translate' | 'rotate' | 'clip' | 'setLineDash'
> & { strokeStyle: unknown; fillStyle: unknown; lineWidth: number; font: string; textAlign: CanvasTextAlign; textBaseline: CanvasTextBaseline }

export function text(c: Context, words: string, x: number, y: number, size: number, colour: string, align: CanvasTextAlign = 'left'): void {
  c.font = `${size}px ${FONT}`
  c.textAlign = align
  c.textBaseline = 'middle'
  c.fillStyle = c.strokeStyle = colour
  c.lineWidth = size / 26 // the font's strokes are hairlines
  c.fillText(words, x, y)
  c.strokeText(words, x, y)
}
export function lines(c: Context, points: readonly (readonly number[])[], colour: string, width = 2.5, shut = false): void {
  c.beginPath()
  points.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)))
  if (shut) c.closePath()
  c.strokeStyle = colour
  c.lineWidth = width
  c.stroke()
}
export function box(c: Context, x: number, y: number, w: number, h: number, colour: string, width = 2.5): void {
  c.strokeStyle = colour
  c.lineWidth = width
  c.strokeRect(x, y, w, h)
}
function ring(c: Context, x: number, y: number, radius: number, colour: string, from = 0, to = Math.PI * 2, width = 2.5): void {
  c.beginPath()
  c.arc(x, y, radius, from, to)
  c.strokeStyle = colour
  c.lineWidth = width
  c.stroke()
}
const whole = (v: number) => String(Math.round(v))
const digits = (v: number, width: number) => String(v).padStart(width, '0')
const tenth = (v: number) => v.toFixed(1) // i18n-format-ok: the jet's own display
const degrees = (v: number) => ((Math.round(v / D) % 360) + 360) % 360
const thousands = (kg: number) => tenth((kg * POUNDS) / 1000)
const hours = (time: number) => `${digits(Math.floor(time / 3600) % 24, 2)}:${digits(Math.floor(time / 60) % 60, 2)}:${digits(Math.floor(time) % 60, 2)}`

// draw puts a half on its canvas, SIZE dots of it.
export function draw(c: Context, p: Panorama, s: State, half: 0 | 1): void {
  c.setLineDash([])
  c.fillStyle = C.back
  c.fillRect(0, 0, SIZE.width, SIZE.height)
  strip(c, s, half)
  for (const f of frames(p, half)) {
    c.save()
    c.beginPath()
    c.rect(f.x, STRIP, f.w, HIGH)
    c.clip()
    c.translate(f.x, STRIP)
    if (p.menu !== f.index) DRAWN[p.pages[f.index]](c, p, s, f.w)
    c.restore()
    text(c, p.pages[f.index], f.x + 16, STRIP + 30, 30, C.chosen)
    text(c, s.mode, f.x + 16, STRIP + 66, 26, C.frame)
    const on = p.chosen === f.index
    box(c, f.x + 4, STRIP + 4, f.w - 8, HIGH - 8, on ? C.chosen : C.frame, on ? 5 : 2.5)
    if (on) {
      c.fillStyle = C.chosen
      for (const [x, y, a, b] of [[4, 4, 1, 1], [f.w - 4, 4, -1, 1], [4, HIGH - 4, 1, -1], [f.w - 4, HIGH - 4, -1, -1]]) {
        c.beginPath()
        c.moveTo(f.x + x, STRIP + y)
        c.lineTo(f.x + x + a * 24, STRIP + y)
        c.lineTo(f.x + x, STRIP + y + b * 24)
        c.closePath()
        c.fill()
      }
    }
  }
  for (const k of keys(p, s, half)) key(c, k)
}

function key(c: Context, k: Key): void {
  const x = k.x + k.w / 2, y = k.y + k.h / 2, colour = k.on ? C.chosen : C.touch
  if (k.look === 'none') return
  if (k.look === 'word') {
    text(c, k.words, x, y, 28, colour, 'center')
    if (k.on) lines(c, [[k.x + 18, y + 22], [k.x + k.w - 18, y + 22]], colour)
  } else if (k.look === 'tab') {
    lines(c, [[k.x + 4, k.y + k.h], [k.x + 22, k.y + 6], [k.x + k.w - 22, k.y + 6], [k.x + k.w - 4, k.y + k.h]], C.touch)
    text(c, k.words, x, y + 4, 26, C.touch, 'center')
  } else if (k.look === 'box') {
    box(c, k.x, k.y, k.w, k.h, colour)
    text(c, k.words, x, y, 28, colour, 'center')
  } else if (k.look === 'danger') {
    // the striped box round what a finger should not find by chance
    c.save()
    c.setLineDash([10, 7])
    c.strokeStyle = k.on ? C.chosen : C.caution
    c.lineWidth = 10
    c.strokeRect(k.x + 6, k.y + 6, k.w - 12, k.h - 12)
    c.restore()
    text(c, k.words, x, y, 26, colour, 'center')
  } else {
    const [a, b] = { left: [-1, 0], right: [1, 0], up: [0, -1], down: [0, 1] }[k.look], r = 24
    lines(c, [[x + a * r, y + b * r], [x - a * r + b * r, y - b * r + a * r], [x - a * r - b * r, y - b * r - a * r]], C.touch, 3, true)
  }
}

// strip is the inch along the top: the engine, fuel, stores, the jet's shape with
// its wheels, the cautions and the autopilots on the left half; the radios, the
// page menu, the steer point and the time on the right.
function strip(c: Context, s: State, half: 0 | 1): void {
  lines(c, [[0, STRIP - 2], [SIZE.width, STRIP - 2]], C.frame)
  for (const x of half === 0 ? [150, 340, 540, 700, 1080, 1180] : [320, 640, 770, 1100]) lines(c, [[x, 0], [x, STRIP - 2]], C.dim)
  if (half === 0) {
    dial(c, 75, 56, 40, s.engine.thrust / 1.5, 2 / 3)
    text(c, whole(s.engine.thrust * 100), 75, 112, 24, C.frame, 'center')
    text(c, `T ${thousands(s.fuel.inside + s.fuel.outside)}`, 168, 32, 26, C.frame)
    text(c, `J ${thousands(s.fuel.joker)}`, 168, 64, 26, C.frame)
    text(c, `B ${thousands(s.fuel.bingo)}`, 168, 96, 26, C.frame)
    const count = (heat: boolean) => s.rounds.filter((r) => r.name.startsWith('AIM-9') === heat).reduce((sum, r) => sum + r.count, 0)
    text(c, `GUN ${s.gun}`, 358, 32, 26, C.frame)
    text(c, `SRM ${count(true)}`, 358, 64, 26, C.frame)
    text(c, `MRM ${count(false)}`, 358, 96, 26, C.frame)
    outline(c, 620, 62, 0.18, C.chosen)
    if (s.gear > 0) for (const [x, y] of [[620, 34], [606, 72], [634, 72]]) ring(c, x, y, 5, s.gear >= 1 ? C.chosen : C.caution, 0, Math.PI * 2, 4)
    const list = s.cautions.filter((a) => a.level !== 'advisory')
    if (list.length) {
      c.fillStyle = list.some((a) => a.level === 'warning') ? C.hostile : C.caution
      c.fillRect(712, 10, 356, STRIP - 24)
      list.slice(0, 3).forEach((a, i) => text(c, a.words, 724, 30 + i * 32, 26, '#000000'))
    } else text(c, 'ICAWS', 890, 62, 28, C.touch, 'center')
    text(c, 'AP', 1130, 62, 30, s.autopilot ? C.chosen : C.touch, 'center')
    text(c, 'AT', 1230, 62, 30, s.throttle ? C.chosen : C.touch, 'center')
    return
  }
  s.radios.forEach((radio, i) => text(c, `${'AB'[i]} ${radio}`, 16 + i * 320, 62, 28, C.frame))
  text(c, 'MENU', 705, 40, 26, C.touch, 'center')
  for (let i = 0; i < 8; i++) box(c, 667 + (i % 4) * 20, 66 + Math.floor(i / 4) * 20, 14, 14, C.touch)
  if (s.steer) {
    text(c, s.steer.name, 788, 32, 26, C.frame)
    text(c, `${digits(degrees(s.steer.bearing), 3)}/${tenth(s.steer.range * MILES)}`, 788, 64, 26, C.frame)
    text(c, hours(Math.max(0, s.steer.time)), 788, 96, 26, C.frame)
  }
  text(c, hours(s.clock), 1190, 62, 30, C.frame, 'center')
}

// PLAN is the jet from above, half of it, inches aft and out (tools/f35
// facts.json, rounded).
const PLAN = [[0, 0], [60, 17], [150, 40], [215, 58], [262, 66], [314, 93], [393, 208.6], [454, 208.6], [482, 93], [492, 67], [510, 67], [540, 134.6], [594, 134.6], [615, 52], [577, 48], [577, 22], [585, 0]]
function outline(c: Context, x: number, y: number, scale: number, colour: string): void {
  const at = (side: number) => PLAN.map(([s, out]) => [x + side * out * scale, y + (s - 310) * scale])
  lines(c, [...at(-1), ...at(1).reverse()], colour, 2.5, true)
}

// dial is a round gauge open at its left, filled to a share, with a mark at
// another.
function dial(c: Context, x: number, y: number, r: number, share: number, mark?: number): void {
  const at = (v: number) => (-210 + 240 * Math.max(0, Math.min(1, v))) * D
  ring(c, x, y, r, C.dim, at(0), at(1), 4)
  ring(c, x, y, r - 7, C.chosen, at(0), at(share), 7)
  const tick = (v: number, from: number, colour: string) => lines(c, [[x + from * Math.cos(at(v)), y + from * Math.sin(at(v))], [x + (r + 6) * Math.cos(at(v)), y + (r + 6) * Math.sin(at(v))]], colour, 4)
  if (mark !== undefined) tick(mark, r - 8, C.frame)
  tick(1, r - 8, C.hostile)
  tick(share, r * 0.35, C.frame)
}

interface View { x: number; y: number; radius: number }
// tactical is where the tactical page lays the jet, in a half's dots, and how far
// out its outer ring lies.
function tactical(f: Frame): View {
  return { x: f.x + f.w / 2, y: STRIP + 560, radius: Math.min(f.w / 2 - 50, 470) }
}
// placed is where something so far north and east of the jet lies on the page,
// the jet's heading up, or null beyond its edges.
function placed(v: View, range: number, heading: number, north: number, east: number): { x: number; y: number } | null {
  const k = (v.radius * MILES) / range
  const x = v.x + (east * Math.cos(heading) - north * Math.sin(heading)) * k, y = v.y - (north * Math.cos(heading) + east * Math.sin(heading)) * k
  return Math.abs(x - v.x) > v.radius + 30 || y < STRIP + 100 || y > SIZE.height - 110 ? null : { x, y }
}

const DRAWN: Record<Page, (c: Context, p: Panorama, s: State, w: number) => void> = {
  BLANK: () => {},

  TSD(c, p, s, w) {
    const v = tactical({ index: 0, x: 0, w }), y = v.y - STRIP
    ring(c, v.x, y, v.radius, C.dim)
    ring(c, v.x, y, v.radius / 2, C.dim)
    for (let k = 0; k < 36; k++) {
      const a = k * 10 * D - s.heading - Math.PI / 2, long = k % 3 === 0 ? 16 : 8
      lines(c, [[v.x + v.radius * Math.cos(a), y + v.radius * Math.sin(a)], [v.x + (v.radius - long) * Math.cos(a), y + (v.radius - long) * Math.sin(a)]], C.dim)
      if (k % 3 === 0) text(c, ['N', '3', '6', 'E', '12', '15', 'S', '21', '24', 'W', '30', '33'][k / 3], v.x + (v.radius - 34) * Math.cos(a), y + (v.radius - 34) * Math.sin(a), 24, C.frame, 'center')
    }
    // the radar's field, 60 degrees either side
    const edge = (side: number) => [v.x + side * v.radius * Math.sin(60 * D), y - v.radius * Math.cos(60 * D)]
    lines(c, [edge(-1), [v.x, y], edge(1)], C.sensor)
    outline(c, v.x, y, 0.1, C.chosen)
    text(c, `${p.range}`, w - 50, 210, 30, C.frame, 'center')
    text(c, digits(degrees(s.heading), 3), w / 2, 40, 32, C.frame, 'center')
    const at = (north: number, east: number) => {
      const q = placed(v, p.range, s.heading, north, east)
      return q && { x: q.x, y: q.y - STRIP }
    }
    let last: number[] | null = null
    for (const r of s.route) {
      const q = at(r.north, r.east)
      if (q) {
        if (last) lines(c, [last, [q.x, q.y]], C.frame)
        ring(c, q.x, q.y, 9, r.next ? C.chosen : C.frame)
      }
      last = q && [q.x, q.y]
    }
    for (const t of s.contacts) {
      const q = at(t.north, t.east)
      if (!q) continue
      const colour = t.kind === 'hostile' ? C.hostile : t.kind === 'friend' ? C.friend : C.unknown
      const a = t.heading - s.heading - Math.PI / 2, long = 16 + 40 * Math.min(1.5, t.speed / 340)
      lines(c, [[q.x + 12 * Math.cos(a), q.y + 12 * Math.sin(a)], [q.x + long * Math.cos(a), q.y + long * Math.sin(a)]], colour, 3)
      if (t.kind === 'friend') ring(c, q.x, q.y, 12, colour, 0, Math.PI * 2, 4)
      else if (t.kind === 'hostile') lines(c, [[q.x, q.y - 14], [q.x + 13, q.y + 9], [q.x - 13, q.y + 9]], colour, 4, true)
      else lines(c, [[q.x - 11, q.y - 11], [q.x + 11, q.y - 11], [q.x + 11, q.y + 11], [q.x - 11, q.y + 11]], colour, 4, true)
      text(c, whole((t.altitude * FEET) / 1000), q.x + 20, q.y + 20, 22, colour)
      if (!t.chosen) continue
      ring(c, q.x, q.y, 24, C.frame)
      const rows = [`${tenth(Math.hypot(t.north, t.east) * MILES)} NM`, `${whole((t.altitude * FEET) / 1000)}K`, `${whole(t.speed * KNOTS)} KT`, `HDG ${digits(degrees(t.heading), 3)}`]
      c.fillStyle = C.back
      c.fillRect(12, 660, 180, 148)
      box(c, 12, 660, 180, 148, colour)
      rows.forEach((row, i) => text(c, row, 24, 682 + i * 34, 25, C.frame))
    }
  },

  ATT(c, _p, s, w) {
    // the world: a square big enough to cover the page however the jet banks
    const x = w / 2, y = 400, scale = 14, far = 1700 // dots a degree
    c.save()
    c.translate(x, y)
    c.rotate(-s.roll)
    const zero = (s.pitch / D) * scale, held = Math.max(-far, Math.min(far, zero))
    c.fillStyle = C.sky
    c.fillRect(-far, -far, 2 * far, far + held)
    c.fillStyle = C.ground
    c.fillRect(-far, held, 2 * far, far - held)
    lines(c, [[-far, held], [far, held]], C.frame, 3)
    for (let step = -17; step <= 17; step++) {
      const at = zero - step * 5 * scale
      if (!step || Math.abs(at) > 270) continue
      const sign = Math.sign(step)
      c.setLineDash(sign < 0 ? [16, 10] : [])
      for (const side of [-1, 1]) lines(c, [[side * 45, at], [side * 125, at]], C.frame, 3)
      c.setLineDash([])
      for (const side of [-1, 1]) lines(c, [[side * 125, at], [side * 125, at + sign * 12]], C.frame, 3)
      text(c, whole(Math.abs(step * 5)), -112, at + 18, 22, C.frame, 'center')
    }
    c.restore()
    lines(c, [[x - 60, y], [x - 24, y], [x - 12, y + 14], [x, y - 8], [x + 12, y + 14], [x + 24, y], [x + 60, y]], C.unknown, 4)
    const marker = y - ((s.path - s.pitch) / D) * scale
    if (Math.abs(marker - y) < 300) {
      ring(c, x, marker, 14, C.chosen, 0, Math.PI * 2, 3)
      lines(c, [[x - 32, marker], [x - 14, marker]], C.chosen, 3)
      lines(c, [[x + 14, marker], [x + 32, marker]], C.chosen, 3)
      lines(c, [[x, marker - 14], [x, marker - 26]], C.chosen, 3)
    }
    // the heading's tape
    const now = s.heading / D
    c.fillStyle = C.back
    c.fillRect(x - 170, 24, 340, 78)
    for (let k = Math.ceil((now - 24) / 5); k * 5 <= now + 24; k++) {
      const at = x + (k * 5 - now) * 6.6
      lines(c, [[at, 100], [at, k % 2 ? 92 : 84]], C.frame)
      if (k % 2 === 0 && Math.abs(at - x) > 52) text(c, digits((((k / 2) % 36) + 36) % 36, 2), at, 62, 24, C.frame, 'center')
    }
    box(c, x - 40, 38, 80, 42, C.frame)
    text(c, digits(degrees(s.heading), 3), x, 60, 30, C.frame, 'center')
    for (const [side, words] of [[-1, whole(s.airspeed * KNOTS)], [1, whole((s.altitude * FEET) / 10) + '0']] as const) {
      const at = x + side * (PORTAL / 2 - 82)
      c.fillStyle = C.back
      c.fillRect(at - 66, y - 26, 132, 52)
      box(c, at - 66, y - 26, 132, 52, C.frame)
      text(c, words, at, y + 1, 34, C.frame, 'center')
    }
    const left = x - PORTAL / 2 + 24
    ;[`GS ${whole(s.groundspeed * KNOTS)}`, `M ${s.mach.toFixed(2)}`, `G ${tenth(s.load)}`, `α ${tenth(s.alpha / D)}`].forEach((row, i) => text(c, row, left, 470 + i * 34, 26, C.frame)) // i18n-format-ok: the jet's own display
    // the altimeter: ten dots and a hand, hundreds of feet a turn
    const ax = x + PORTAL / 2 - 92, ay = 590, hand = ((s.altitude * FEET) / 1000) * 2 * Math.PI - Math.PI / 2
    for (let k = 0; k < 10; k++) {
      const a = k * 36 * D
      c.fillStyle = C.frame
      c.fillRect(ax + 62 * Math.cos(a - Math.PI / 2) - 3, ay + 62 * Math.sin(a - Math.PI / 2) - 3, 6, 6)
    }
    lines(c, [[ax, ay], [ax + 50 * Math.cos(hand), ay + 50 * Math.sin(hand)]], C.frame, 4)
    text(c, whole((s.climb * FEET * 60) / 10) + '0', ax, ay + 92, 26, C.frame, 'center')
    if (s.radar !== null) text(c, `R ${whole((s.radar * FEET) / 10)}0`, ax, ay + 126, 26, C.frame, 'center')
  },

  ENG(c, _p, s, w) {
    const e = s.engine, x = (k: number) => w / 2 + (k - 1) * Math.min(w / 3 - 10, 260)
    const gauge = (k: number, y: number, name: string, value: string, share: number, mark?: number) => {
      dial(c, x(k), y, 74, share, mark)
      text(c, value, x(k), y - 104, 30, C.frame, 'center')
      text(c, name, x(k), y + 104, 27, C.frame, 'center')
    }
    gauge(0, 240, 'THRUST', whole(e.thrust * 100), e.thrust / 1.5, 2 / 3)
    gauge(1, 240, 'EGT', whole(e.heat), e.heat / 1100)
    gauge(2, 240, 'NOZZLE', whole(e.nozzle * 100), e.nozzle)
    gauge(0, 600, 'N1 RPM', whole(e.fan * 100), e.fan / 1.1)
    gauge(1, 600, 'N2 RPM', whole(e.core * 100), e.core / 1.1)
    gauge(2, 600, 'OIL', whole(e.oil), e.oil / 160)
    ;[['FF', (e.flow * POUNDS * 3600) / 100, '00'], ['HYD A', s.hydraulics[0] / 10, '0'], ['HYD B', s.hydraulics[1] / 10, '0']].forEach(([name, amount, zeros], k) => {
      const value = whole(Number(amount)) + zeros
      text(c, String(name), x(k) - 12, 420, 25, C.frame, 'right')
      box(c, x(k) - 2, 400, 96, 40, k > 0 && s.hydraulics[k - 1] < 3000 ? C.caution : C.frame)
      text(c, value, x(k) + 46, 421, 25, C.frame, 'center')
    })
  },

  FUEL(c, _p, s, w) {
    const x = w / 2, left = drained(s.fuel.inside, s.fuel.capacity)
    TANKS.forEach((tank, i) => {
      const corners = tank.shape.map(([a, b]) => [x + a, b]), low = Math.max(...tank.shape.map((q) => q[1])), high = Math.min(...tank.shape.map((q) => q[1]))
      const share = left[i], top = low - (low - high) * share
      c.save()
      c.beginPath()
      corners.forEach(([a, b], k) => (k ? c.lineTo(a, b) : c.moveTo(a, b)))
      c.closePath()
      c.clip()
      c.fillStyle = C.fuel
      c.fillRect(x - 220, top, 440, low - top)
      c.restore()
      lines(c, corners, C.frame, 2.5, true)
      const middle = corners.reduce((sum, q) => sum + q[0], 0) / corners.length
      const wing = tank.name.startsWith('W'), y = wing ? 430 : (high + low) / 2 + 12
      text(c, tank.name, middle, wing ? 398 : high + 24, 20, share > (low - (wing ? 398 : high + 24)) / (low - high) ? C.back : C.frame, 'center')
      text(c, thousands(share * tank.share * s.fuel.capacity), middle, y, 22, share > (low - y) / (low - high) ? C.back : C.frame, 'center')
    })
    const rows = [['TOT', s.fuel.inside + s.fuel.outside], ['INT', s.fuel.inside], ['EXT', s.fuel.outside]] as const
    box(c, x + 120, 96, 170, 118, C.frame)
    rows.forEach(([name, value], i) => {
      text(c, name, x + 130, 120 + i * 36, 25, C.frame)
      text(c, thousands(value), x + 280, 120 + i * 36, 25, C.frame, 'right')
    })
    ;[['JOKER', s.fuel.joker], ['BINGO', s.fuel.bingo]].forEach(([name, value], i) => {
      text(c, String(name), w - 24, 300 + i * 100, 25, C.frame, 'right')
      text(c, thousands(Number(value)), w - 24, 332 + i * 100, 25, s.fuel.inside + s.fuel.outside < Number(value) ? C.caution : C.frame, 'right')
    })
  },

  FCS(c, _p, s, w) {
    const x = w / 2, k = 0.86, at = (aft: number, out: number) => [x + out * k, 420 + (aft - 310) * k]
    outline(c, x, 420, k, C.dim)
    const swing = (v: number) => tenth(v / D)
    const show = (value: number, aft: number, out: number) => {
      const [a, b] = at(aft, out)
      text(c, swing(value), a, b, 25, C.frame, 'center')
    }
    for (const side of [-1, 1] as const) {
      const i = side < 0 ? 0 : 1
      lines(c, [at(459, 87 * side), at(437.6, 190.6 * side)], C.frame)
      lines(c, [at(445, 58 * side), at(546, 52 * side), at(585, 82 * side), at(534, 80 * side)], C.frame, 2.5, true)
      show(s.surfaces.flaperon[i], 484, 158 * side)
      show(s.surfaces.tail[i], 622, 104 * side)
      show(s.surfaces.rudder[i], 470, 28 * side)
      show(s.surfaces.slat, 320, 176 * side)
    }
    ;[`GWT ${thousands(s.weight)}`, `G ${tenth(s.load)}`, `α ${tenth(s.alpha / D)}`].forEach((row, i) => text(c, row, w / 2 - PORTAL / 2 + 40, 150 + i * 36, 25, C.frame))
    // the stick's place in its throw
    box(c, x - 55, 696, 110, 110, C.frame)
    lines(c, [[x - 55, 751], [x + 55, 751]], C.dim)
    lines(c, [[x, 696], [x, 806]], C.dim)
    const sx = x + s.stick[0] * 47, sy = 751 + s.stick[1] * 47
    lines(c, [[sx - 9, sy], [sx + 9, sy]], C.chosen, 4)
    lines(c, [[sx, sy - 9], [sx, sy + 9]], C.chosen, 4)
  },

  SMS(c, _p, s, w) {
    const x = w / 2 + 20, k = 0.86
    outline(c, x, 420, k, C.dim)
    const words = s.weapon ? `${s.weapon} ${s.armed ? 'RDY' : 'SAFE'}` : 'NO WPN SELECTED'
    box(c, w / 2 - 130, 32, 260, 46, C.frame)
    text(c, words, w / 2, 56, 27, s.weapon && s.armed ? C.chosen : C.frame, 'center')
    text(c, whole(s.gun), x - 74 * k, 420 + (195 - 310) * k, 25, s.weapon === 'GUN' ? C.chosen : C.frame, 'right')
    // the one that goes next: the selected weapon's lowest station
    const next = s.rounds.filter((r) => r.count > 0 && r.name === s.weapon).sort((a, b) => a.station - b.station)[0]
    for (const [station, out, aft] of STATIONS) {
      const round = s.rounds.find((r) => r.station === station && r.count > 0), a = x + out * k, b = 420 + (aft - 310) * k
      text(c, whole(station), a, b + 74, 20, C.dim, 'center')
      if (!round) continue
      const colour = round === next ? C.chosen : C.frame
      lines(c, [[a, b - 52], [a + 6, b - 40], [a + 6, b + 44], [a - 6, b + 44], [a - 6, b - 40]], colour, 3, true)
      lines(c, [[a - 13, b + 50], [a - 6, b + 32]], colour, 3)
      lines(c, [[a + 13, b + 50], [a + 6, b + 32]], colour, 3)
    }
    carried(s).forEach((name, i) => {
      const count = name === 'GUN' ? s.gun : s.rounds.filter((r) => r.name === name).reduce((sum, r) => sum + r.count, 0)
      text(c, whole(count), 196, 204 + i * 84, 28, name === s.weapon ? C.chosen : C.frame)
    })
  },

  ICAWS(c, _p, s, w) {
    if (!s.cautions.length) text(c, 'NO ICAWS', w / 2, 200, 30, C.frame, 'center')
    s.cautions.slice(0, 16).forEach((a, i) => text(c, a.words, 60, 140 + i * 40, 30, a.level === 'warning' ? C.hostile : a.level === 'caution' ? C.caution : C.frame))
  },
}

// STATIONS is where the stores page draws each station it can fill: its number,
// inches out and aft.
const STATIONS = [[1, -164, 400], [4, -47, 330], [5, -20, 330], [7, 20, 330], [8, 47, 330], [11, 164, 400]] as const

// TANKS is the fuel page's, as the photo lays them out, each with the share of
// the whole it holds. The shares are guessed.
interface Tank { name: string; share: number; shape: [number, number][] }
const block = (x: number, y: number, w: number, h: number): [number, number][] => [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]
const TANKS: Tank[] = [
  { name: 'F1', share: 0.24, shape: block(-88, 100, 176, 90) },
  { name: 'F2L', share: 0.07, shape: block(-88, 200, 84, 88) },
  { name: 'F2R', share: 0.07, shape: block(4, 200, 84, 88) },
  { name: 'F3L', share: 0.08, shape: block(-100, 310, 96, 92) },
  { name: 'F3R', share: 0.08, shape: block(4, 310, 96, 92) },
  { name: 'F4L', share: 0.07, shape: block(-100, 440, 96, 92) },
  { name: 'F4R', share: 0.07, shape: block(4, 440, 96, 92) },
  { name: 'F5L', share: 0.04, shape: block(-74, 545, 60, 86) },
  { name: 'F5R', share: 0.04, shape: block(14, 545, 60, 86) },
  { name: 'WL', share: 0.12, shape: [[-108, 310], [-160, 370], [-160, 500], [-108, 565]] },
  { name: 'WR', share: 0.12, shape: [[108, 310], [160, 370], [160, 500], [108, 565]] },
]
// ORDER is how they empty, the photo's last fuel being in F4: guessed before that.
const ORDER = [['WL', 'WR'], ['F1'], ['F5L', 'F5R'], ['F2L', 'F2R'], ['F3L', 'F3R'], ['F4L', 'F4R']]

// drained is each tank's share still full with so much fuel left inside.
export function drained(inside: number, capacity: number): number[] {
  let gone = Math.max(0, Math.min(1, 1 - inside / Math.max(capacity, 1e-6)))
  const left = new Map(TANKS.map((tank) => [tank.name, 1]))
  for (const group of ORDER) {
    const size = TANKS.filter((tank) => group.includes(tank.name)).reduce((sum, tank) => sum + tank.share, 0)
    const taken = Math.min(1, gone / size)
    for (const name of group) left.set(name, 1 - taken)
    gone = Math.max(0, gone - size)
  }
  return TANKS.map((tank) => left.get(tank.name)!)
}
