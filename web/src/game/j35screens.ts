// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the naval J-35's displays show (claude/plans/air-j35.md, The detailed
// cockpit): three upright ones that each hold any of eight pages, the up-front
// panel's and the small standby one, in Chinese or in English. No picture of the real
// pages is known, so all of it is a guess: metric throughout, warnings red, cautions
// amber, and the page keys along each display's top and foot.
//
// Pure: a display is drawn from Flight and from what the pilot has made of it (View),
// and press and pick answer what a key asks of the jet.
import { write } from './chinese'
import type { Canvas, Caution, Contact, Entry, Flight, Kind, Language } from './station'

const D = Math.PI / 180
const TURN = Math.PI * 2
const FONT = 'Arial, Helvetica, sans-serif'

export type Side = 'left' | 'centre' | 'right'
export const SIDES: readonly Side[] = ['left', 'centre', 'right']
export const PAGES = ['flight', 'map', 'radar', 'stores', 'defence', 'engine', 'fuel', 'system'] as const
export type Page = (typeof PAGES)[number]

// SIZE is each glass's dots, 5 to a millimetre on the displays and the up-front panel
// and 6 on the standby one.
export const SIZE = { display: { width: 760, height: 1015 }, upfront: { width: 730, height: 520 }, standby: { width: 300, height: 300 } }

// ---- words ----

const WORDS = {
  flight: ['飞行', 'FLT'], map: ['态势', 'MAP'], radar: ['雷达', 'RDR'], stores: ['武器', 'STORES'], defence: ['对抗', 'DEF'], engine: ['发动机', 'ENG'], fuel: ['燃油', 'FUEL'], system: ['系统', 'SYS'],
  swap: ['互换', 'SWAP'], further: ['量程+', 'RNG+'], nearer: ['量程-', 'RNG-'], next: ['下一', 'NEXT'], previous: ['上一', 'PREV'], north: ['北向', 'NORTH'], clear: ['清零', 'G RST'],
  pressure: ['气压', 'BARO'], floor: ['低高', 'MIN H'], mode: ['方式', 'MODE'], bars: ['行数', 'BARS'], silent: ['静默', 'SILENT'], jammer: ['干扰', 'JAM'], confirm: ['确认', 'ACK'], bingo: ['返航油', 'BINGO'], joker: ['提醒油', 'JOKER'],
  navigation: ['导航', 'NAV'], missile: ['空空', 'AIR'], gun: ['航炮', 'GUN'], ground: ['对面', 'SURFACE'], armed: ['解锁', 'ARM'], safe: ['保险', 'SAFE'], held: ['自驾', 'A/P'], thrust: ['自动油门', 'A/T'],
  speed: ['表速', 'IAS'], height: ['气压高', 'ALT'], mach: ['马赫', 'MACH'], load: ['过载', 'G'], alpha: ['迎角', 'AOA'], above: ['真高', 'RADALT'], climb: ['升降', 'V/S'], ground_speed: ['地速', 'GS'], wind: ['风', 'WIND'],
  waypoint: ['航路点', 'WPT'], bearing: ['方位', 'BRG'], range: ['距离', 'RNG'], time: ['时间', 'TIME'], closure: ['接近', 'CLOSE'], aspect: ['航向', 'HDG'], course: ['航线', 'COURSE'], heading: ['航向', 'HEADING'], altitude: ['高度', 'ALT'],
  target: ['目标', 'TARGET'], none: ['无目标', 'NO TARGET'], off: ['雷达关', 'RADAR OFF'], shoot: ['发射', 'SHOOT'], ready: ['就绪', 'READY'], bay: ['弹舱', 'BAY'], wing: ['机翼', 'WING'], empty: ['空', 'EMPTY'], flying: ['在飞', 'IN FLIGHT'], ship: ['无舰', 'NO SHIP'], wait: ['未就绪', 'HOLD'],
  search: ['搜索', 'SEARCH'], track: ['边扫边跟', 'TRACK'], single: ['单跟', 'SINGLE'], close: ['近距', 'CLOSE'],
  chaff: ['箔条', 'CHAFF'], flares: ['红外弹', 'FLARE'], quiet: ['无威胁', 'NO THREAT'], on: ['开', 'ON'], idle: ['关', 'OFF'],
  fan: ['低压转速', 'N1'], core: ['高压转速', 'N2'], heat: ['排温', 'EGT'], nozzle: ['喷口', 'NOZZLE'], oil: ['滑油', 'OIL'], flow: ['油耗', 'FLOW'], push: ['推力', 'THRUST'], reheat: ['加力', 'A/B'], left: ['左', 'L'], right: ['右', 'R'],
  total: ['总油量', 'TOTAL'], inside: ['机内', 'INTERNAL'], outside: ['外挂', 'EXTERNAL'], endurance: ['续航', 'ENDURANCE'], reach: ['航程', 'RANGE'], dumping: ['放油', 'DUMP'],
  hydraulic: ['液压', 'HYD'], electric: ['电源', 'ELEC'], cabin: ['座舱高', 'CABIN'], gear: ['起落架', 'GEAR'], hook: ['着舰钩', 'HOOK'], fold: ['机翼折叠', 'FOLD'], starter: ['辅助动力', 'APU'], canopy: ['座舱盖', 'CANOPY'], doors: ['舱门', 'DOORS'],
  up: ['收上', 'UP'], down: ['放下', 'DOWN'], moving: ['运动', 'MOVING'], shut: ['关闭', 'SHUT'], open: ['打开', 'OPEN'], spread: ['展开', 'SPREAD'], folded: ['折叠', 'FOLDED'], normal: ['正常', 'NORMAL'], failed: ['故障', 'FAIL'], battery: ['蓄电池', 'BATTERY'],
  faults: ['告警', 'WARNINGS'], healthy: ['无告警', 'NO WARNINGS'],
  menu: ['菜单', 'MENU'], settings: ['设置', 'SET'], radio_one: ['电台1', 'COM 1'], radio_two: ['电台2', 'COM 2'], code: ['识别码', 'IFF'], beacon: ['塔康', 'TCN'], landing: ['着舰', 'ILS'], timer: ['计时', 'TIMER'], wrong: ['无效', 'INVALID'],
  attitude: ['姿态', 'ATT'], select: ['航向保持', 'HDG SEL'], barometric: ['气压高', 'BARO ALT'], height_hold: ['真高', 'RAD ALT'], coupled: ['航路耦合', 'COUPLED'], release: ['断开', 'OFF'], universal: ['世界时', 'UTC'],
} as const
export type Word = keyof typeof WORDS
export const word = (language: Language, key: Word): string => WORDS[key][language === 'english' ? 1 : 0]

// CAUTIONS is what each of the game's says on the warnings' list.
export const CAUTIONS: Readonly<Record<Caution, readonly [string, string]>> = {
  engine_fire_left: ['左发火警', 'L ENGINE FIRE'], engine_fire_right: ['右发火警', 'R ENGINE FIRE'], fuel_fire: ['燃油着火', 'FUEL FIRE'], flameout_left: ['左发停车', 'L FLAMEOUT'], flameout_right: ['右发停车', 'R FLAMEOUT'],
  engine_left: ['左发故障', 'L ENGINE'], engine_right: ['右发故障', 'R ENGINE'], generator_left: ['左发电机', 'L GENERATOR'], generator_right: ['右发电机', 'R GENERATOR'], generators: ['双发电机', 'GENERATORS'], battery: ['蓄电池', 'BATTERY'],
  bleed_left: ['左引气', 'L BLEED AIR'], bleed_right: ['右引气', 'R BLEED AIR'], accumulator_auxiliary: ['启动蓄压', 'APU ACCUMULATOR'], accumulator_brake: ['刹车蓄压', 'BRAKE ACCUMULATOR'],
  fuel_low: ['燃油低', 'FUEL LOW'], fuel_bingo: ['返航油量', 'BINGO FUEL'], fuel_home: ['油量不足返航', 'FUEL HOME'], fuel_leak: ['燃油泄漏', 'FUEL LEAK'], flight_controls: ['飞控故障', 'FLIGHT CONTROLS'], mechanical: ['飞控备份', 'BACKUP CONTROLS'], structure: ['过载超限', 'OVER G'],
  gear_nose: ['前起落架', 'NOSE GEAR'], gear_left: ['左起落架', 'L GEAR'], gear_right: ['右起落架', 'R GEAR'], wing_unlocked: ['机翼未锁', 'WING UNLOCKED'], canopy: ['座舱盖未锁', 'CANOPY'], probe: ['受油管伸出', 'PROBE OUT'], brake_parking: ['停机刹车', 'PARKING BRAKE'],
  antiskid: ['防滑', 'ANTISKID'], seat: ['座椅保险', 'SEAT SAFE'], autopilot: ['自驾断开', 'AUTOPILOT OFF'], computer_one: ['计算机1', 'COMPUTER 1'], computer_two: ['计算机2', 'COMPUTER 2'], inertial: ['惯导', 'INERTIAL'], position: ['定位', 'POSITION'],
  satellite: ['北斗', 'SATELLITE'], identification: ['识别', 'IFF'], helmet: ['头盔', 'HELMET'], countermeasures: ['干扰投放', 'DISPENSER'], lift: ['升力风扇', 'LIFT FAN'],
}

// STORES are its weapons as the displays write them; another keeps its code.
const STORES: Readonly<Record<string, readonly [string, string]>> = { pl15: ['霹雳-15', 'PL-15'], pl10: ['霹雳-10', 'PL-10'], yj83k: ['鹰击-83', 'YJ-83K'] }
export const store = (language: Language, name: string): string => STORES[name]?.[language === 'english' ? 1 : 0] ?? name.toUpperCase()

// launch is what a shot of the anti-ship missile waits for: the master switch, a ship
// the radar tracks, or nothing, and it can go; null with another weapon chosen.
export function launch(f: Flight): Word | null {
  if (f.mode !== 'ground' || f.weapon?.name !== 'yj83k') return null
  return !f.armed ? 'safe' : !f.target?.ship ? 'ship' : f.weapon.ready ? 'shoot' : 'wait'
}

// ---- what the pilot has made of the displays ----

// TOPICS are the up-front panel's pages, and Place what a number typed there sets: one
// of the game's entries, or the waypoint steered to.
export const TOPICS = ['menu', 'navigation', 'held', 'settings'] as const
export type Topic = (typeof TOPICS)[number]
export type Place = Entry | 'waypoint'
export interface Typed { place: Place; digits: string; wrong: boolean }
export interface View {
  pages: Record<Side, Page>
  bright: Record<Side, number> // 0 to 1, by each display's own rocker
  range: number // km to the map's outer ring
  north: boolean // the map's top is north, not the nose
  topic: Topic
  typed: Typed | null
}
export const fresh = (): View => ({ pages: { left: 'radar', centre: 'map', right: 'flight' }, bright: { left: 1, centre: 1, right: 1 }, range: 80, north: false, topic: 'menu', typed: null })

// ---- the keys round a display ----

interface Key { words: string; act: string; on?: boolean }

// spot is where one of the 24 keys stands beside the glass, dots: clockwise from the
// top left, five along the top and the foot and seven up each side (tools/j35
// panels.py display).
export function spot(number: number): { x: number; y: number; edge: 'top' | 'right' | 'foot' | 'left' } {
  if (number <= 5) return { x: 380 + (number - 3) * 135, y: 26, edge: 'top' }
  if (number <= 12) return { x: 750, y: 507.5 + (number - 9) * 130, edge: 'right' }
  if (number <= 17) return { x: 380 - (number - 15) * 135, y: 989, edge: 'foot' }
  return { x: 10, y: 507.5 - (number - 21) * 130, edge: 'left' }
}
const TABS: Readonly<Record<number, Page>> = { 1: 'flight', 2: 'map', 3: 'radar', 4: 'stores', 5: 'defence', 17: 'engine', 16: 'fuel', 15: 'system' }

// carried is the weapons aboard, each once, by station.
export const carried = (f: Pick<Flight, 'loads'>): string[] => [...new Set(f.loads.filter((load) => load.count > 0 && load.name in STORES).map((load) => load.name))]

// keys are what stands beside each key that does something on a display's page.
export function keys(view: View, side: Side, f: Flight, language: Language): Record<number, Key> {
  const say = (key: Word) => word(language, key), page = view.pages[side], out: Record<number, Key> = {}
  for (const [number, tab] of Object.entries(TABS)) out[Number(number)] = { words: say(tab), act: `page:${tab}`, on: tab === page }
  if (side !== 'centre') out[13] = { words: say('swap'), act: 'swap' }
  if (page === 'flight') {
    out[24] = { words: say('clear'), act: 'load' }
    out[11] = { words: `${say('floor')}+`, act: 'floor:10' }
    out[12] = { words: `${say('floor')}-`, act: 'floor:-10' }
    out[19] = { words: `${say('pressure')}+`, act: 'pressure:1' }
    out[18] = { words: `${say('pressure')}-`, act: 'pressure:-1' }
  } else if (page === 'map') {
    out[6] = { words: say('further'), act: 'range:2' }
    out[7] = { words: say('nearer'), act: 'range:0.5' }
    out[24] = { words: say('north'), act: 'north', on: view.north }
    out[11] = { words: say('previous'), act: 'waypoint:-1' }
    out[12] = { words: say('next'), act: 'waypoint:1' }
  } else if (page === 'radar') {
    out[6] = { words: say('further'), act: 'act:range.up' }
    out[7] = { words: say('nearer'), act: 'act:range.down' }
    out[24] = { words: say('mode'), act: 'act:radar.mode' }
    out[23] = { words: say('bars'), act: 'act:radar.bars' }
    out[18] = { words: say('silent'), act: 'act:radar.silent', on: f.scan !== null && !f.scan.on }
    out[12] = { words: say('next'), act: 'target' }
  } else if (page === 'stores') carried(f).slice(0, 7).forEach((name, i) => (out[6 + i] = { words: store(language, name), act: `weapon:${name}`, on: name === f.weapon?.name }))
  else if (page === 'defence') out[6] = { words: say('jammer'), act: 'jammer', on: f.countermeasures.jamming }
  else if (page === 'fuel') {
    out[6] = { words: `${say('bingo')}+`, act: 'bingo:100' }
    out[7] = { words: `${say('bingo')}-`, act: 'bingo:-100' }
  } else if (page === 'system') out[6] = { words: say('confirm'), act: 'caution' }
  return out
}

// press works one of a display's keys and answers what it asks of the jet, or '' for
// one the displays answer themselves.
export function press(view: View, side: Side, number: number, f: Flight): string {
  const act = keys(view, side, f, 'english')[number]?.act ?? '', [what, value] = act.split(':')
  if (what === 'page') view.pages[side] = value as Page
  else if (what === 'swap') [view.pages[side], view.pages.centre] = [view.pages.centre, view.pages[side]]
  else if (what === 'range') view.range = within(view.range * Number(value), 10, 640)
  else if (what === 'north') view.north = !view.north
  else return act
  return ''
}

// ---- the up-front panel ----

// Option is a line beside one of its ten keys: what it is, what it holds, and what the
// key does, a place to type in or an act.
interface Option { words: string; value?: string; place?: Place; act?: string; on?: boolean }

export function options(view: View, f: Flight, language: Language): (Option | null)[] {
  const say = (key: Word) => word(language, key), pilot = f.autopilot
  const waypoint: Option = { words: say('waypoint'), value: f.steer ? String(f.steer.number) : '-', place: 'waypoint' }
  const floor: Option = { words: say('floor'), value: `${whole(f.floor)} m`, place: 'floor' }, pressure: Option = { words: say('pressure'), value: `${whole(f.pressure)} hPa`, place: 'pressure' }, bingo: Option = { words: say('bingo'), value: `${whole(f.fuel.bingo)} kg`, place: 'bingo' }
  const heading: Option = { words: say('heading'), value: degrees(f.selected.heading - f.variation), place: 'heading' }, course: Option = { words: say('course'), value: f.selected.course === null ? '-' : degrees(f.selected.course - f.variation), place: 'course' }
  if (view.topic === 'navigation')
    return [
      waypoint, { words: say('beacon'), value: f.beacon ? degrees(f.beacon.bearing - f.variation) : '-', place: 'beacon' }, { words: say('landing'), value: say(f.landing ? 'on' : 'idle'), place: 'landing' }, course, heading,
      { words: say('previous'), act: 'waypoint:-1' }, { words: say('next'), act: 'waypoint:1' }, null, null, null,
    ]
  if (view.topic === 'held')
    return [
      { words: say('attitude'), act: 'hold:attitude' }, { words: say('select'), act: 'hold:select' }, { words: say('barometric'), act: 'hold:barometric' }, { words: say('height_hold'), act: 'hold:radar' }, { words: say('coupled'), act: 'hold:coupled' },
      { ...heading, value: pilot.heading === null ? heading.value : degrees(pilot.heading - f.variation) }, { words: say('altitude'), value: pilot.altitude === null ? '-' : `${whole(pilot.altitude)} m`, place: 'altitude' },
      { words: say('speed'), value: pilot.speed === null ? '-' : `${whole(pilot.speed * 3.6)} km/h`, place: 'speed' }, { words: say('thrust'), value: say(pilot.throttle ? 'on' : 'idle'), act: 'act:atc', on: pilot.throttle }, { words: say('release'), act: 'hold:' },
    ]
  if (view.topic === 'settings') return [floor, pressure, bingo, { words: say('timer'), place: 'timer' }, null, { words: say('universal'), value: clock(f.clock) }, null, null, null, null]
  return [
    { words: say('radio_one'), value: f.radios[0] ?? '-', place: 'radio_one' }, { words: say('radio_two'), value: f.radios[1] ?? '-', place: 'radio_two' }, { words: say('code'), value: f.code, place: 'code' }, waypoint, bingo,
    floor, pressure, { words: say('mode'), value: say(f.mode) }, { words: say('held'), value: say(pilot.on ? 'on' : 'idle'), on: pilot.on }, { words: say('universal'), value: clock(f.clock) },
  ]
}

// pick works one of the ten keys: it opens or shuts the place beside it for typing, or
// answers what it asks of the jet.
export function pick(view: View, number: number, f: Flight): string {
  const option = options(view, f, 'english')[number - 1]
  if (!option) return ''
  if (!option.place) return option.act ?? ''
  begin(view, option.place)
  return ''
}
// begin opens a place for typing, or shuts it where it stood open.
export function begin(view: View, place: Place): void {
  view.typed = view.typed?.place === place ? null : { place, digits: '', wrong: false }
}
export const LONGEST = 6 // digits
export function type(view: View, digit: string): void {
  if (view.typed) view.typed = { ...view.typed, digits: (view.typed.wrong ? '' : view.typed.digits + digit).slice(0, LONGEST) || digit, wrong: false }
}
// clear takes a typed number away, and a second time the place.
export function clear(view: View): void {
  if (view.typed) view.typed = view.typed.digits ? { ...view.typed, digits: '', wrong: false } : null
}

// value is a typed number in the units its place takes: a radio's MHz with three
// digits after the point, km/h, a compass's degrees and minutes with seconds, or null
// where it is too short to be one.
export function value(typed: Typed, variation: number): number | null {
  const { place, digits } = typed, number = Number(digits)
  if (!digits) return null
  if (place === 'radio_one' || place === 'radio_two') return digits.length < 3 ? null : number / 10 ** (digits.length - 3)
  if (place === 'code') return digits.length === 4 ? number : null
  if (place === 'heading' || place === 'course') return number > 360 ? null : ((number * D + variation) % TURN + TURN) % TURN
  if (place === 'speed') return number / 3.6
  if (place === 'timer') return Math.floor(number / 100) * 60 + (number % 100)
  return number
}

// ---- drawing ----

const C = { back: '#05090b', green: '#4be37f', white: '#e9efee', grey: '#8b9896', dim: '#2b3634', cyan: '#62d5ea', amber: '#ffb63d', red: '#ff4d3c', magenta: '#e47cf0', sky: '#2c78b4', ground: '#6d4a2c' }
const TINT: Readonly<Record<Kind, string>> = { friend: C.cyan, unknown: C.amber, hostile: C.red }
const LEVEL = { warning: C.red, caution: C.amber, advisory: C.cyan }

const within = (v: number, low: number, high: number) => Math.min(Math.max(v, low), high)
const whole = (v: number) => String(Math.round(v) || 0)
const fixed = (v: number, places: number) => v.toFixed(places) // i18n-format-ok: the jet's own display
const wrapped = (v: number) => ((((v + Math.PI) % TURN) + TURN) % TURN) - Math.PI
const degrees = (v: number) => String(((Math.round(v / D) % 360) + 360) % 360).padStart(3, '0')
const kilometres = (m: number) => (m < 99500 ? fixed(m / 1000, 1) : whole(m / 1000))
function clock(seconds: number): string {
  const at = Math.floor(seconds), two = (v: number) => String(v).padStart(2, '0')
  return `${two(Math.floor(at / 3600) % 24)}:${two(Math.floor(at / 60) % 60)}:${two(at % 60)}`
}
const during = (seconds: number | null) => (seconds === null || !Number.isFinite(seconds) || seconds > 359999 ? '-' : seconds < 3600 ? clock(seconds).slice(3) : clock(seconds))

type Points = readonly (readonly [number, number])[]
function trace(on: Canvas, points: Points): void {
  on.beginPath()
  points.forEach(([x, y], i) => (i ? on.lineTo(x, y) : on.moveTo(x, y)))
}
function lines(on: Canvas, points: Points, colour: string, wide = 2.5): void {
  trace(on, points)
  on.strokeStyle = colour
  on.lineWidth = wide
  on.stroke()
}
function shape(on: Canvas, points: Points, colour: string): void {
  trace(on, points)
  on.closePath()
  on.fillStyle = colour
  on.fill()
}
function slab(on: Canvas, x: number, y: number, w: number, h: number, colour: string): void {
  on.fillStyle = colour
  on.fillRect(x, y, w, h)
}
function box(on: Canvas, x: number, y: number, w: number, h: number, colour: string, wide = 2.5): void {
  on.strokeStyle = colour
  on.lineWidth = wide
  on.strokeRect(x, y, w, h)
}
function ring(on: Canvas, x: number, y: number, radius: number, colour: string, wide = 2.5, from = 0, to = TURN): void {
  on.beginPath()
  on.arc(x, y, radius, from, to)
  on.strokeStyle = colour
  on.lineWidth = wide
  on.stroke()
}
function text(on: Canvas, words: string, x: number, y: number, size: number, colour: string, align: 'left' | 'center' | 'right' = 'left'): number {
  on.fillStyle = colour
  return write(on, words, x, y, size, FONT, align)
}
// around is a place at a bearing from a middle, clockwise from the top.
const around = (x: number, y: number, bearing: number, radius: number): [number, number] => [x + radius * Math.sin(bearing), y - radius * Math.cos(bearing)]
function clipped(on: Canvas, x: number, y: number, w: number, h: number, draw: () => void): void {
  on.save()
  on.beginPath()
  on.rect(x, y, w, h)
  on.clip()
  draw()
  on.restore()
}
// jet is the pilot's own mark, nose up.
function jet(on: Canvas, x: number, y: number, size: number, colour: string): void {
  shape(on, [[x, y - size], [x + size * 0.14, y - size * 0.3], [x + size * 0.75, y + size * 0.35], [x + size * 0.14, y + size * 0.35], [x + size * 0.34, y + size * 0.8], [x - size * 0.34, y + size * 0.8], [x - size * 0.14, y + size * 0.35], [x - size * 0.75, y + size * 0.35], [x - size * 0.14, y - size * 0.3]], colour)
}
// mark is a contact: a ship's hull, a friend's ring, a hostile's wedge or a square not
// known, with a line the way it goes, up the display from bearing 0.
function mark(on: Canvas, contact: Contact, x: number, y: number, way: number, size = 12): void {
  const colour = TINT[contact.kind]
  if (contact.ship) shape(on, [[x - size * 1.4, y - size * 0.4], [x + size * 1.4, y - size * 0.4], [x + size * 0.8, y + size * 0.6], [x - size * 0.8, y + size * 0.6]], colour)
  else if (contact.kind === 'friend') ring(on, x, y, size, colour, 3)
  else if (contact.kind === 'hostile') shape(on, [[x, y - size], [x + size, y + size * 0.8], [x - size, y + size * 0.8]], colour)
  else box(on, x - size * 0.85, y - size * 0.85, size * 1.7, size * 1.7, colour, 3)
  lines(on, [around(x, y, way, size), around(x, y, way, size + 10 + contact.speed / 14)], colour, 3)
  if (contact.chosen) ring(on, x, y, size * 1.9, C.white, 3)
}

// attitude is a horizon in a square window that rolls behind a fixed mark.
function attitude(on: Canvas, f: Pick<Flight, 'pitch' | 'roll'>, x: number, y: number, w: number, h: number, scale: number): void {
  const far = Math.hypot(w, h), size = h * 0.055, gap = w * 0.11
  clipped(on, x - w / 2, y - h / 2, w, h, () => {
    on.translate(x, y)
    on.rotate(-f.roll)
    const level = (f.pitch / D) * scale
    slab(on, -far, -far, far * 2, far * 2, C.sky)
    if (level < far) slab(on, -far, Math.max(level, -far), far * 2, far - Math.max(level, -far), C.ground)
    lines(on, [[-far, level], [far, level]], C.white, 3)
    for (let step = -18; step <= 18; step++) {
      const at = level - step * 5 * scale, long = step % 2 ? gap * 0.7 : gap * 1.35
      if (!step || Math.abs(at) > h * 0.34) continue
      lines(on, [[-long, at], [long, at]], C.white, 2.5)
      if (step % 2 === 0) for (const a of [-1, 1]) text(on, whole(Math.abs(step * 5)), a * (long + size), at, size, C.white, 'center')
    }
    for (const angle of [-60, -45, -30, -20, -10, 0, 10, 20, 30, 45, 60]) lines(on, [around(0, 0, angle * D, h * 0.44), around(0, 0, angle * D, h * (angle % 30 ? 0.465 : 0.49))], C.white, 2.5)
  })
  shape(on, [[x, y - h * 0.435], [x - size * 0.6, y - h * 0.385], [x + size * 0.6, y - h * 0.385]], C.amber)
  for (const a of [-1, 1]) lines(on, [[x + a * w * 0.38, y], [x + a * w * 0.17, y], [x + a * w * 0.17, y + size * 0.8]], C.amber, 5)
  slab(on, x - 4, y - 4, 8, 8, C.amber)
}

// tape is a scale that runs past a box which reads it.
function tape(on: Canvas, x: number, y: number, w: number, h: number, value: number, per: number, step: number, each: number, right: boolean, bug: number | null): void {
  const middle = y + h / 2, edge = right ? x : x + w, way = right ? 1 : -1
  slab(on, x, y, w, h, '#10191b')
  clipped(on, x, y, w, h, () => {
    for (let n = Math.ceil((value - h / 2 / per) / step); n * step <= value + h / 2 / per; n++) {
      const at = middle - (n * step - value) * per, named = n % each === 0
      if (n < 0 && !right) continue
      lines(on, [[edge, at], [edge + way * (named ? 16 : 9), at]], C.white, 2.5)
      if (named) text(on, whole(n * step), edge + way * 22, at, 21, C.white, right ? 'left' : 'right')
    }
    if (bug !== null) {
      const at = within(middle - (bug - value) * per, y + 8, y + h - 8)
      shape(on, [[edge, at], [edge + way * 14, at - 12], [edge + way * 14, at + 12]], C.magenta)
    }
  })
  slab(on, x, middle - 21, w, 42, C.back)
  box(on, x, middle - 21, w, 42, C.white)
  text(on, whole(value), right ? x + 8 : x + w - 8, middle, 28, C.white, right ? 'left' : 'right')
}

type Say = (key: Word) => string
// pair writes what a number is over the number.
function pair(on: Canvas, name: string, words: string, x: number, y: number, colour: string = C.white, align: 'left' | 'center' | 'right' = 'left'): void {
  text(on, name, x, y - 17, 19, C.grey, align)
  text(on, words, x, y + 12, 27, colour, align)
}

function flight(on: Canvas, f: Flight, say: Say): void {
  const pilot = f.autopilot, compass = f.heading - f.variation
  text(on, say(f.mode), 380, 80, 25, C.green, 'center')
  if (pilot.on) text(on, say('held'), 110, 80, 25, C.green)
  if (pilot.throttle) text(on, say('thrust'), 650, 80, 25, C.green, 'right')
  attitude(on, f, 380, 310, 350, 400, 7.5)
  if (f.director) {
    const x = 380 + within(f.director.roll / D, -30, 30) * 4, y = 310 - within(f.director.pitch / D, -15, 15) * 7.5
    lines(on, [[x, 230], [x, 390]], C.magenta, 4)
    lines(on, [[290, y], [470, y]], C.magenta, 4)
  }
  tape(on, 104, 110, 92, 400, f.airspeed * 3.6, 1.1, 20, 5, false, pilot.speed === null ? null : pilot.speed * 3.6)
  tape(on, 564, 110, 98, 400, f.altitude, 0.44, 50, 4, true, pilot.altitude)
  // the slip ball under the horizon
  box(on, 320, 520, 120, 20, C.grey, 2)
  on.beginPath()
  on.arc(380 - within(f.side, -0.3, 0.3) * 170, 530, 8, 0, TURN)
  on.fillStyle = C.white
  on.fill()

  const x = 380, y = 755, R = 158
  ring(on, x, y, R, C.grey)
  for (let i = 0; i < 36; i++) {
    const way = i * 10 * D - compass
    lines(on, [around(x, y, way, R), around(x, y, way, R - (i % 3 ? 9 : 16))], C.white)
    if (i % 3 === 0) text(on, ['N', '3', '6', 'E', '12', '15', 'S', '21', '24', 'W', '30', '33'][i / 3], ...around(x, y, way, R - 33), 23, i % 9 ? C.white : C.green, 'center')
  }
  shape(on, [[x, y - R - 2], [x - 11, y - R - 20], [x + 11, y - R - 20]], C.white)
  text(on, degrees(compass), x, y - R - 36, 27, C.white, 'center')
  const bug = around(x, y, f.selected.heading - f.heading, R + 7)
  slab(on, bug[0] - 8, bug[1] - 5, 16, 10, C.magenta)
  if (f.selected.course !== null) for (const [from, to] of [[-R + 22, -52], [52, R - 22]]) lines(on, [around(x, y, f.selected.course - f.heading, from), around(x, y, f.selected.course - f.heading, to)], C.magenta, 4)
  if (f.steer) {
    const way = f.steer.bearing - f.heading, tip = around(x, y, way, R - 48)
    lines(on, [around(x, y, way, 48), tip], C.green, 4)
    shape(on, [around(...tip, way, 18), around(...tip, way + 2.4, 16), around(...tip, way - 2.4, 16)], C.green)
  }
  if (f.beacon) {
    const tip = around(x, y, f.beacon.bearing - f.heading, R - 54)
    ring(on, ...tip, 9, C.cyan, 4)
  }
  jet(on, x, y, 34, C.white)
  if (f.landing) {
    // how far off the beam: the beam's own lines, on the horizon's edges
    const across = 380 - within(f.landing.across / (3 * D), -1, 1) * 120, up = 310 + within(f.landing.up / (1 * D), -1, 1) * 150
    shape(on, [[across, 488], [across - 10, 502], [across + 10, 502]], C.magenta)
    shape(on, [[536, up], [550, up - 10], [550, up + 10]], C.magenta)
  }

  pair(on, say('mach'), fixed(f.mach, 2), 104, 570)
  pair(on, say('load'), fixed(f.load, 1), 104, 640, f.load > 8 ? C.red : C.white)
  pair(on, say('alpha'), fixed(f.alpha / D, 1), 104, 710)
  pair(on, say('ground_speed'), whole(f.groundspeed * 3.6), 104, 930)
  pair(on, say('climb'), `${f.climb > 0 ? '+' : ''}${fixed(f.climb, 0)}`, 656, 570, C.white, 'right')
  pair(on, say('above'), f.radar === null ? '-' : whole(f.radar), 656, 640, f.radar !== null && f.radar < f.floor ? C.amber : C.white, 'right')
  pair(on, say('pressure'), whole(f.pressure), 656, 930, C.white, 'right')
  text(on, `${say('load')} ${fixed(f.most, 1)} / ${fixed(f.least, 1)}`, 380, 942, 21, C.grey, 'center')
}

function map(on: Canvas, f: Flight, view: View, say: Say): void {
  const x = 380, y = 500, R = 272, up = view.north ? 0 : f.heading, scale = R / (view.range * 1000), c = Math.cos(up), s = Math.sin(up)
  const place = (at: { north: number; east: number }): [number, number] => [x + (at.east * c - at.north * s) * scale, y - (at.north * c + at.east * s) * scale]
  ring(on, x, y, R, C.grey)
  ring(on, x, y, R / 2, C.dim)
  text(on, whole(view.range), x, y + R - 16, 20, C.grey, 'center')
  text(on, whole(view.range / 2), x, y + R / 2 - 14, 20, C.grey, 'center')
  for (let i = 0; i < 36; i++) {
    const way = i * 10 * D + f.variation - up
    lines(on, [around(x, y, way, R), around(x, y, way, R + (i % 3 ? 7 : 13))], C.grey)
    if (i % 3 === 0) text(on, ['N', '3', '6', 'E', '12', '15', 'S', '21', '24', 'W', '30', '33'][i / 3], ...around(x, y, way, R + 27), 21, i % 9 ? C.grey : C.green, 'center')
  }
  on.save()
  on.beginPath()
  on.arc(x, y, R, 0, TURN)
  on.clip()
  if (f.scan?.on) for (const a of [-1, 1]) lines(on, [[x, y], around(x, y, f.heading - up + f.scan.middle + a * f.scan.half, Math.min(f.scan.range * scale, R))], C.dim, 3)
  if (f.route.length > 1) lines(on, f.route.map(place), C.green, 2.5)
  for (const point of f.route) {
    const at = place(point), on_it = point.number === f.steer?.number
    ring(on, ...at, 9, C.green, on_it ? 5 : 2.5)
    text(on, String(point.number), at[0] + 16, at[1] - 12, 21, C.green)
  }
  if (f.steer) lines(on, [[x, y], around(x, y, f.steer.bearing - up, Math.min(f.steer.range * scale, R))], C.magenta, 2.5)
  for (const threat of f.threats) if (threat.place) {
    const at = place(threat.place)
    ring(on, ...at, 22, threat.level === 'search' ? C.amber : C.red, 3)
    text(on, threat.letters, ...at, 20, threat.level === 'search' ? C.amber : C.red, 'center')
  }
  for (const contact of f.contacts) {
    const at = place(contact)
    mark(on, contact, ...at, contact.heading - up)
    if (!contact.ship) text(on, fixed(contact.altitude / 1000, 1), at[0] + 27, at[1] + 8, 20, TINT[contact.kind])
  }
  on.restore()
  for (const threat of f.threats) if (!threat.place) {
    const way = f.heading + threat.bearing - up, colour = threat.level === 'search' ? C.amber : C.red
    lines(on, [around(x, y, way, R - 26), around(x, y, way, R - 4)], colour, 5)
    text(on, threat.letters, ...around(x, y, way, R - 42), 20, colour, 'center')
  }
  on.save()
  on.translate(x, y)
  on.rotate(f.heading - up)
  jet(on, 0, 0, 24, C.white)
  on.restore()
  if (f.steer) {
    pair(on, `${say('waypoint')} ${f.steer.number}`, degrees(f.steer.bearing - f.variation), 110, 100, C.green)
    pair(on, say('range'), `${kilometres(f.steer.range)} km`, 250, 100, C.green)
    pair(on, say('time'), during(f.steer.time), 420, 100, C.green)
  }
  pair(on, say('ground_speed'), whole(f.groundspeed * 3.6), 560, 100)
  pair(on, say('wind'), `${degrees(f.wind.from - f.variation)} / ${whole(f.wind.speed)}`, 110, 870)
  const half = (v: number, [plus, minus]: [string, string]) => {
    const parts = Math.round(Math.abs(v) * 6000) // hundredths of a minute, so that 59.999 carries into the degrees
    return `${v < 0 ? minus : plus} ${Math.floor(parts / 6000)}° ${fixed((parts % 6000) / 100, 2)}'`
  }
  text(on, half(f.position.latitude, ['N', 'S']), 290, 857, 24, C.white)
  text(on, half(f.position.longitude, ['E', 'W']), 290, 890, 24, C.white)
  target(on, f, say, 936)
}

// target is a line on the contact the weapons are pointed at.
function target(on: Canvas, f: Flight, say: Say, y: number): void {
  const one = f.target
  if (!one) return void text(on, say('none'), 380, y, 22, C.grey, 'center')
  const words = [one.type.toUpperCase(), `${kilometres(one.range)} km`, one.ship ? '' : `${fixed(one.altitude / 1000, 1)} km`, `${degrees(one.heading - f.variation)}`, `${whole(one.closure * 3.6)} km/h`].filter(Boolean)
  text(on, words.join('   '), 380, y, 23, TINT[one.kind], 'center')
}

const SCANNED = { search: 'search', track: 'track', single: 'single', close: 'close', ground: 'ground' } as const
function radar(on: Canvas, f: Flight, say: Say, language: Language): void {
  const left = 116, right = 644, top = 130, foot = 800, middle = 380, wide = 70 * D, scan = f.scan
  box(on, left, top, right - left, foot - top, C.grey)
  const range = scan?.range || 160000
  const across = (bearing: number) => middle + (bearing / wide) * (right - middle), down = (m: number) => foot - (m / range) * (foot - top)
  for (let i = 1; i < 4; i++) {
    lines(on, [[left, top + ((foot - top) * i) / 4], [right, top + ((foot - top) * i) / 4]], C.dim, 2)
    text(on, whole((range / 1000 / 4) * (4 - i)), left + 8, top + ((foot - top) * i) / 4 - 14, 19, C.grey)
  }
  for (const bearing of [-60, -30, 0, 30, 60]) lines(on, [[across(bearing * D), top], [across(bearing * D), foot]], C.dim, 2)
  text(on, whole(range / 1000), left + 8, top + 18, 21, C.white)
  if (!scan || !scan.on) text(on, say(scan ? 'silent' : 'off'), middle, 440, 44, C.amber, 'center')
  else {
    text(on, say(SCANNED[scan.mode]), left, 100, 26, C.green)
    text(on, `±${whole(scan.half / D)}°${scan.mode === 'ground' ? '' : `  ${scan.bars}`}`, middle, 100, 24, C.white, 'center')
    clipped(on, left, top, right - left, foot - top, () => {
      for (const a of [-1, 1]) lines(on, [[across(scan.middle + a * scan.half), top], [across(scan.middle + a * scan.half), foot]], C.green, 2.5)
      lines(on, [[across(scan.sweep), foot - 26], [across(scan.sweep), foot]], C.green, 5)
    })
    // where the beam looks up and down, on the left edge: 60 degrees each way
    const tilt = (top + foot) / 2 - within(scan.tilt / (60 * D), -1, 1) * 300
    shape(on, [[left, tilt], [left - 12, tilt - 9], [left - 12, tilt + 9]], C.green)
  }
  clipped(on, left, top, right - left, foot - top, () => {
    for (const contact of f.contacts) {
      const bearing = wrapped(Math.atan2(contact.east, contact.north) - f.heading)
      if (Math.abs(bearing) > wide || contact.range > range) continue
      const at: [number, number] = [across(bearing), down(contact.range)]
      mark(on, contact, ...at, contact.heading - f.heading)
      if (!contact.ship) text(on, fixed(contact.altitude / 1000, 1), at[0] + 27, at[1], 20, TINT[contact.kind])
    }
    if (f.cursor) {
      const x = across(f.cursor.bearing), y = down(f.cursor.range)
      for (const a of [-13, 13]) lines(on, [[x + a, y - 16], [x + a, y + 16]], C.white, 4)
    }
  })
  if (f.zone && f.target && f.zone.most > 0) {
    const x = right - 18, at = within(down(f.target.range), top, foot)
    for (const [from, to, colour] of [[f.zone.least, f.zone.most, C.green], [f.zone.least, f.zone.sure, C.white]] as const) lines(on, [[x, within(down(from), top, foot)], [x, within(down(to), top, foot)]], colour, 7)
    shape(on, [[x - 7, at], [x - 26, at - 11], [x - 26, at + 11]], TINT[f.target.kind])
  }
  target(on, f, say, 832)
  if (f.weapon) {
    text(on, `${store(language, f.weapon.name)}  ${f.weapon.count}`, left, 876, 28, C.white)
    text(on, say(f.armed ? 'armed' : 'safe'), middle, 876, 26, f.armed ? C.red : C.green, 'center')
    const cue = launch(f)
    if (f.armed && f.weapon.ready) text(on, say('shoot'), right, 876, 30, Math.floor(f.time * 3) % 2 ? C.white : C.green, 'right')
    else if (f.armed && cue) text(on, say(cue), right, 876, 30, C.amber, 'right')
  }
  if (f.rounds.length) text(on, `${say('flying')}  ${f.rounds.slice(0, 4).map((round) => (round.time === null ? '-' : `${whole(round.time)}s`)).join('  ')}`, left, 920, 23, C.cyan)
}

// STATIONS is where each stands on the stores page: three pylons under each wing and
// six places in the bay between them (world games/air/aircraft/j35 stations.go).
const STATIONS: Readonly<Record<number, readonly [number, number]>> = {
  1: [150, 590], 2: [212, 545], 3: [274, 500], 10: [486, 500], 11: [548, 545], 12: [610, 590],
  4: [340, 432], 5: [340, 526], 6: [340, 620], 9: [420, 432], 8: [420, 526], 7: [420, 620],
}
function stores(on: Canvas, f: Flight, say: Say, language: Language): void {
  const outline: Points = [[380, 130], [402, 250], [440, 330], [452, 400], [640, 610], [628, 655], [470, 655], [520, 760], [505, 800], [430, 770], [380, 780]]
  lines(on, [...outline, ...[...outline].reverse().map(([x, y]) => [760 - x, y] as const)], C.grey)
  box(on, 303, 384, 154, 294, C.grey, 2)
  text(on, say('bay'), 380, 366, 20, C.grey, 'center')
  const held = new Map<number, { name: string; count: number }>()
  for (const load of f.loads) if (load.count > 0 && load.name) held.set(load.station, load)
  for (const [number, [x, y]] of Object.entries(STATIONS)) {
    const load = held.get(Number(number)), chosen = f.weapon?.station === Number(number)
    const colour = !load ? C.dim : load.name === f.weapon?.name ? C.green : C.white
    if (load) {
      const long = load.name === 'pl10' ? 20 : 29
      shape(on, [[x, y - long], [x + 7, y - long + 12], [x + 7, y + long], [x - 7, y + long], [x - 7, y - long + 12]], colour)
      if (load.count > 1) text(on, String(load.count), x + 12, y + 14, 20, colour)
    } else box(on, x - 7, y - 24, 14, 48, colour, 2)
    if (chosen) box(on, x - 22, y - 36, 44, 72, C.green, 3)
    text(on, number, x, y + 46, 17, C.grey, 'center')
  }
  text(on, say(f.armed ? 'armed' : 'safe'), 110, 100, 32, f.armed ? C.red : C.green)
  text(on, say(f.mode), 650, 100, 28, C.green, 'right')
  const names = carried(f)
  if (!names.length) text(on, say('empty'), 380, 860, 28, C.grey, 'center')
  names.slice(0, 3).forEach((name, i) => {
    const count = f.loads.reduce((sum, load) => sum + (load.name === name ? load.count : 0), 0), on_it = name === f.weapon?.name, y = 850 + i * 40
    text(on, store(language, name), 230, y, 27, on_it ? C.green : C.white)
    text(on, String(count), 450, y, 27, on_it ? C.green : C.white, 'right')
    const cue = !on_it ? null : f.weapon?.ready ? 'ready' : launch(f)
    if (cue) text(on, say(cue), 480, y, 24, cue === 'ready' ? C.green : C.amber)
  })
}

function defence(on: Canvas, f: Flight, say: Say): void {
  const x = 380, y = 420, R = 262, flash = Math.floor(f.time * 4) % 2 === 0
  for (const radius of [R, (R * 2) / 3, R / 3]) ring(on, x, y, radius, radius === R ? C.grey : C.dim)
  for (let i = 0; i < 12; i++) lines(on, [around(x, y, i * 30 * D, R), around(x, y, i * 30 * D, R + 12)], C.grey)
  jet(on, x, y, 30, C.white)
  for (const threat of f.threats) {
    const at = around(x, y, threat.bearing, { search: 0.84, lock: 0.56, launch: 0.34 }[threat.level] * R), colour = threat.level === 'search' ? C.amber : C.red
    if (threat.level === 'launch' && flash) ring(on, ...at, 30, C.red, 5)
    if (threat.level !== 'search') box(on, at[0] - 24, at[1] - 20, 48, 40, colour, 3)
    if (threat.airborne) lines(on, [[at[0] - 14, at[1] - 20], [at[0], at[1] - 31], [at[0] + 14, at[1] - 20]], colour, 3)
    text(on, threat.letters, ...at, 27, colour, 'center')
  }
  if (!f.threats.length) text(on, say('quiet'), x, y + 80, 25, C.green, 'center')
  const { chaff, flares, jamming } = f.countermeasures
  pair(on, say('chaff'), String(chaff), 160, 790, chaff ? C.white : C.amber, 'center')
  pair(on, say('flares'), String(flares), 380, 790, flares ? C.white : C.amber, 'center')
  pair(on, say('jammer'), say(jamming ? 'on' : 'idle'), 600, 790, jamming ? C.green : C.grey, 'center')
}

// gauge is a bar that fills from its foot, with what it reads under it.
function gauge(on: Canvas, x: number, share: number, words: string, colour: string, y: number, h: number): void {
  const full = within(share, 0, 1) * h
  slab(on, x - 17, y + h - full, 34, full, colour)
  box(on, x - 17, y, 34, h, C.grey, 2)
  text(on, words, x, y + h + 24, 23, C.white, 'center')
}
function engine(on: Canvas, f: Flight, say: Say): void {
  const heads: [Word, (e: Flight['engines'][number]) => [number, string, string]][] = [
    ['core', (e) => [e.speed / 1.1, whole(e.speed * 100), e.speed > 1.03 ? C.red : C.green]],
    ['fan', (e) => [e.fan / 1.1, whole(e.fan * 100), e.fan > 1.03 ? C.red : C.green]],
    ['heat', (e) => [e.heat / 1000, whole(e.heat), e.heat > 900 ? C.red : C.green]],
    ['nozzle', (e) => [e.nozzle, whole(e.nozzle * 100), C.cyan]],
    ['oil', (e) => [e.oil / 600, whole(e.oil), e.oil < 100 ? C.amber : C.green]],
    ['flow', (e) => [e.flow / 5, fixed(e.flow, 2), C.cyan]],
  ]
  heads.forEach(([name, read], i) => {
    const x = 190 + (i % 3) * 190, y = i < 3 ? 160 : 500
    text(on, say(name), x, y - 32, 22, C.grey, 'center')
    f.engines.slice(0, 2).forEach((one, k) => gauge(on, x + (k ? 42 : -42), ...read(one), y, 230))
  })
  f.engines.slice(0, 2).forEach((one, k) => {
    const x = k ? 525 : 235
    text(on, say(k ? 'right' : 'left'), x - 110, 860, 28, C.grey)
    text(on, `${say('push')} ${whole(one.thrust * 100)}%`, x - 65, 860, 26, C.white)
    if (one.reheat) text(on, say('reheat'), x, 905, 27, C.amber, 'center')
  })
}

function fuel(on: Canvas, f: Flight, say: Say): void {
  const { inside, outside, capacity, flow, joker, bingo, dump } = f.fuel, total = inside + outside, colour = total < bingo ? C.red : total < joker ? C.amber : C.green
  text(on, say('total'), 380, 100, 26, C.grey, 'center')
  text(on, `${whole(total)} kg`, 380, 150, 58, colour, 'center')
  const y = 230, h = 460, share = capacity > 0 ? within(inside / capacity, 0, 1) : 0, x = 210
  slab(on, x - 60, y + h * (1 - share), 120, h * share, colour)
  box(on, x - 60, y, 120, h, C.white)
  for (const [mark_at, name, tint] of [[joker, 'joker', C.amber], [bingo, 'bingo', C.red]] as const) {
    const at = y + h * (1 - (capacity > 0 ? within(mark_at / capacity, 0, 1) : 0))
    lines(on, [[x - 72, at], [x + 72, at]], tint, 4)
    text(on, `${say(name)} ${whole(mark_at)}`, x + 82, at - 12, 21, tint)
  }
  text(on, say('inside'), x, y + h + 28, 24, C.grey, 'center')
  text(on, `${whole(inside)}`, x, y + h + 62, 30, C.white, 'center')
  const left = flow > 0.01 ? total / flow : null
  pair(on, say('outside'), `${whole(outside)} kg`, 440, 270)
  pair(on, say('flow'), `${fixed(flow * 60, 1)} kg/min`, 440, 350)
  pair(on, say('endurance'), during(left), 440, 430)
  pair(on, say('reach'), left === null ? '-' : `${whole((left * f.groundspeed) / 1000)} km`, 440, 510)
  if (dump) text(on, say('dumping'), 380, 860, 40, Math.floor(f.time * 2) % 2 ? C.amber : C.white, 'center')
}

function system(on: Canvas, f: Flight, say: Say, language: Language): void {
  const between = (share: number, none: Word, full: Word): [string, string] => (share < 0.02 ? [say(none), C.green] : share > 0.98 ? [say(full), C.green] : [say('moving'), C.amber])
  const doors = Math.max(f.drive('bay.left'), f.drive('bay.right'))
  const rows: [Word, string, string][] = [
    ['hydraulic', f.hydraulics.map((share) => fixed(share * 28, 0)).join(' / ') + ' MPa', f.hydraulics.some((share) => share < 0.6) ? C.amber : C.green],
    ['electric', say(f.power.main ? 'normal' : f.power.battery ? 'battery' : 'failed'), f.power.main ? C.green : C.amber],
    ['cabin', `${fixed(f.cabin / 1000, 1)} km`, f.cabin > 7000 ? C.amber : C.green],
    ['starter', f.auxiliary > 0 ? `${whole(f.auxiliary * 100)}%` : say('idle'), f.auxiliary > 0 && f.auxiliary < 1 ? C.amber : C.green],
    ['gear', ...between(f.gear, 'up', 'down')], ['hook', ...between(f.drive('hook'), 'up', 'down')], ['fold', ...between(f.drive('fold'), 'spread', 'folded')], ['doors', ...between(doors, 'shut', 'open')], ['canopy', ...between(f.drive('canopy'), 'shut', 'open')],
  ]
  rows.forEach(([name, words, colour], i) => {
    const x = i % 2 ? 390 : 110, y = 105 + Math.floor(i / 2) * 76
    pair(on, say(name), words, x, y, colour)
  })
  lines(on, [[106, 474], [654, 474]], C.dim)
  text(on, say('faults'), 110, 502, 24, C.grey)
  const order = { warning: 0, caution: 1, advisory: 2 }, list = [...f.cautions].sort((a, b) => order[a.level] - order[b.level])
  if (!list.length) text(on, say('healthy'), 380, 700, 30, C.green, 'center')
  const room = 22
  list.slice(0, room).forEach((one, i) => text(on, CAUTIONS[one.name][language === 'english' ? 1 : 0], i < room / 2 ? 110 : 390, 542 + (i % (room / 2)) * 37, 25, LEVEL[one.level]))
  if (list.length > room) text(on, `+${list.length - room}`, 650, 502, 24, C.amber, 'right')
}

const back = (on: Canvas, { width, height }: { width: number; height: number }) => slab(on, 0, 0, width, height, C.back)

// display draws one of the three.
export function display(on: Canvas, side: Side, view: View, f: Flight, language: Language): void {
  const say: Say = (key) => word(language, key)
  back(on, SIZE.display)
  const page = view.pages[side]
  if (page === 'flight') flight(on, f, say)
  else if (page === 'map') map(on, f, view, say)
  else if (page === 'radar') radar(on, f, say, language)
  else if (page === 'stores') stores(on, f, say, language)
  else if (page === 'defence') defence(on, f, say)
  else if (page === 'engine') engine(on, f, say)
  else if (page === 'fuel') fuel(on, f, say)
  else system(on, f, say, language)
  for (const [number, key] of Object.entries(keys(view, side, f, language))) {
    const { x, y, edge } = spot(Number(number)), upright = edge === 'top' || edge === 'foot', size = upright ? 26 : language === 'english' ? 17 : 22
    const align = upright ? 'center' : edge === 'left' ? 'left' : 'right'
    text(on, key.words, x, y, size, key.on ? C.green : C.white, align)
    if (!key.on) continue
    if (upright) slab(on, x - 46, edge === 'top' ? y + 18 : y - 21, 92, 3, C.green)
    else slab(on, edge === 'left' ? x : x - 60, y + 16, 60, 3, C.green)
  }
}

// LINES is where the up-front panel's lines stand, level with its keys.
const LINES = [50, 155, 260, 365, 470]
export function upfront(on: Canvas, view: View, f: Flight, language: Language): void {
  back(on, SIZE.upfront)
  const say: Say = (key) => word(language, key)
  options(view, f, language).forEach((option, i) => {
    if (!option) return
    const right = i > 4, x = right ? 716 : 14, y = LINES[i % 5], align = right ? 'right' : 'left', open = option.place !== undefined && option.place === view.typed?.place
    const colour = open ? C.amber : option.on ? C.green : C.white
    if (option.value === undefined) text(on, option.words, x, y, 32, colour, align)
    else {
      text(on, option.words, x, y - 24, 25, C.grey, align)
      text(on, option.value, x, y + 15, 36, colour, align)
    }
  })
  if (view.typed) {
    slab(on, 245, 212, 240, 96, C.back)
    box(on, 245, 212, 240, 96, view.typed.wrong ? C.red : C.amber, 3)
    text(on, view.typed.wrong ? say('wrong') : view.typed.digits || '_', 365, 260, 44, view.typed.wrong ? C.red : C.white, 'center')
  } else text(on, say(view.topic), 365, 260, 36, C.green, 'center')
}

export function standby(on: Canvas, f: Flight): void {
  back(on, SIZE.standby)
  attitude(on, f, 150, 135, 164, 230, 4.2)
  text(on, whole(f.airspeed * 3.6), 62, 135, 25, C.white, 'right')
  text(on, 'km/h', 62, 160, 14, C.grey, 'right')
  text(on, whole(f.altitude), 238, 135, 23, C.white)
  text(on, 'm', 238, 160, 14, C.grey)
  text(on, degrees(f.heading - f.variation), 150, 274, 27, C.white, 'center')
  text(on, whole(f.pressure), 292, 280, 19, C.grey, 'right')
  text(on, `M ${fixed(f.mach, 2)}`, 8, 280, 19, C.grey)
}
