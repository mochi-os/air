// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the J-20's displays show (claude/plans/air-j20.md, Cockpit): the wide
// touch display divided into three windows, the small keyed display low between
// the legs, the standby display at the panel's right end, and the up-front
// panel's screen.
//
// Every page here is a guess. No picture open to us shows the J-20's panel lit,
// straight on, or sharply enough to read a page, and no number has ever been
// seen on one (tools/j20/references/research/cockpit.md, sections 1 and 9). What
// the pages carry follows what the airframe's own systems hold, laid out as the
// sibling J-35's and the J-10CE's screens are, and the units are kilometres an
// hour and metres, which is Chinese practice and not a measurement.
//
// Pure: a display is drawn from Flight and from what the pilot has made of it
// (View), so a test drives it without the engine.
import { write } from './chinese'
import type { Canvas, Caution, Entry, Flight, Kind, Language } from './station'

const D = Math.PI / 180
const TURN = Math.PI * 2
const FONT = 'Arial, Helvetica, sans-serif'

export const PAGES = ['flight', 'situation', 'radar', 'stores', 'defence', 'engine', 'fuel', 'system'] as const
export type Page = (typeof PAGES)[number]

// SIZE is each glass's dots, 5 to a millimetre, so a letter the pilot reads from
// the seat is drawn in whole dots on every one of them (cockpit.screens).
export const SIZE = {
  wide: { width: 2600, height: 1075 }, // 520 by 215 mm
  centre: { width: 540, height: 540 }, // 108 by 108
  standby: { width: 270, height: 270 }, // 54 by 54
  upfront: { width: 560, height: 220 }, // 112 by 44
}

// WINDOWS is how many pages the wide display shows side by side. Its glass is
// 2.4 times as wide as it is high, and the press calls such a screen one that
// divides into windows; three leaves each window taller than it is wide.
export const WINDOWS = 3

// ---- words ----

// Chinese first, then English, as the cockpit's language setting asks
// (station.ts lettered). Plain words are Chinese and abbreviations stay in Latin
// letters, which is what the maker's relatives do (cockpit.md, section 4).
const WORDS = {
  flight: ['飞行', 'FLT'], situation: ['态势', 'SA'], radar: ['雷达', 'RDR'], stores: ['武器', 'STORES'], defence: ['对抗', 'DEF'], engine: ['发动机', 'ENG'], fuel: ['燃油', 'FUEL'], system: ['系统', 'SYS'],
  speed: ['表速', 'IAS'], height: ['气压高', 'ALT'], mach: ['马赫', 'MACH'], load: ['过载', 'G'], extremes: ['过载极值', 'G MIN/MAX'], alpha: ['迎角', 'AOA'], above: ['真高', 'RADALT'], climb: ['升降', 'V/S'], ground_speed: ['地速', 'GS'], wind: ['风', 'WIND'], outside: ['外温', 'OAT'],
  heading: ['航向', 'HDG'], track: ['航迹', 'TRK'], pressure: ['气压', 'QNH'], floor: ['低高', 'MIN H'],
  waypoint: ['航路点', 'WPT'], bearing: ['方位', 'BRG'], range: ['距离', 'RNG'], course: ['航线', 'CRS'], north: ['北向', 'N UP'], nose: ['机头向', 'TRK UP'],
  target: ['目标', 'TGT'], none: ['无目标', 'NO TARGET'], off: ['雷达关', 'RADAR OFF'], scan: ['扫描', 'SCAN'],
  search: ['搜索', 'SEARCH'], track_while: ['边扫边跟', 'TWS'], single: ['单目标跟踪', 'STT'], close: ['近距格斗', 'ACM'], ground: ['对面', 'SURFACE'],
  navigation: ['导航', 'NAV'], missile: ['空空', 'A/A'], armed: ['解锁', 'ARM'], safe: ['保险', 'SAFE'], shoot: ['发射', 'SHOOT'], wait: ['未就绪', 'HOLD'], flying: ['在飞', 'IN FLIGHT'], empty: ['空', 'EMPTY'],
  bay: ['弹舱', 'BAY'], doors: ['舱门', 'DOORS'], shut: ['关闭', 'SHUT'], open: ['打开', 'OPEN'],
  chaff: ['箔条', 'CHAFF'], flares: ['红外弹', 'FLARE'], jammer: ['干扰机', 'JAM'], quiet: ['无威胁', 'NO THREAT'], on: ['开', 'ON'], idle: ['关', 'OFF'],
  fan: ['低压转速', 'N1'], core: ['高压转速', 'N2'], heat: ['排气温度', 'EGT'], nozzle: ['喷口', 'NOZZLE'], oil: ['滑油压力', 'OIL'], flow: ['耗油率', 'FF'], reheat: ['加力', 'A/B'], left: ['左', 'L'], right: ['右', 'R'],
  total: ['总油量', 'TOTAL'], inside: ['机内', 'INT'], external: ['外挂', 'EXT'], endurance: ['可飞时间', 'ENDUR'], bingo: ['返航油量', 'BINGO'], joker: ['提醒油量', 'JOKER'], dumping: ['放油', 'DUMP'],
  hydraulic: ['液压', 'HYD'], electric: ['电源', 'ELEC'], cabin: ['座舱高度', 'CABIN'], gear: ['起落架', 'GEAR'], canopy: ['座舱盖', 'CANOPY'], starter: ['辅助动力', 'APU'], probe: ['受油管', 'PROBE'], parachute: ['减速伞', 'CHUTE'],
  up: ['收上', 'UP'], down: ['放下', 'DOWN'], moving: ['运动中', 'MOVING'], normal: ['正常', 'NORMAL'], failed: ['故障', 'FAIL'], battery: ['蓄电池', 'BATT'],
  faults: ['告警', 'WARNINGS'], healthy: ['无告警', 'NO WARNINGS'], held: ['自驾', 'A/P'], thrust: ['自动油门', 'A/T'], release: ['断开', 'OFF'],
  attitude: ['姿态保持', 'ATT'], select: ['航向保持', 'HDG'], barometric: ['气压高保持', 'BARO'], radar_hold: ['真高保持', 'RALT'], coupled: ['航路耦合', 'CPL'],
  menu: ['菜单', 'MENU'], settings: ['设置', 'SET'], radio_one: ['电台1', 'COM 1'], radio_two: ['电台2', 'COM 2'], code: ['识别码', 'IFF'], beacon: ['塔康', 'TCN'], landing: ['着陆', 'ILS'], timer: ['计时', 'TIMER'], wrong: ['无效', 'INVALID'], universal: ['世界时', 'UTC'],
  standby: ['备份', 'STBY'], nearer: ['量程-', 'RNG-'], further: ['量程+', 'RNG+'], next: ['下一', 'NEXT'], clear: ['清零', 'G RST'], confirm: ['确认', 'ACK'],
} as const
export type Word = keyof typeof WORDS
export const word = (language: Language, key: Word): string => WORDS[key][language === 'english' ? 1 : 0]

// CAUTIONS is what each of the game's warnings says on this jet's list. The J-20
// has no gun, no hook and no folding wing, so those the airframe cannot raise
// are worded all the same and simply never come.
export const CAUTIONS: Readonly<Record<Caution, readonly [string, string]>> = {
  engine_fire_left: ['左发火警', 'L ENGINE FIRE'], engine_fire_right: ['右发火警', 'R ENGINE FIRE'], fuel_fire: ['燃油着火', 'FUEL FIRE'],
  flameout_left: ['左发停车', 'L FLAMEOUT'], flameout_right: ['右发停车', 'R FLAMEOUT'], engine_left: ['左发故障', 'L ENGINE'], engine_right: ['右发故障', 'R ENGINE'],
  generator_left: ['左发电机', 'L GENERATOR'], generator_right: ['右发电机', 'R GENERATOR'], generators: ['双发电机', 'GENERATORS'], battery: ['蓄电池', 'BATTERY'],
  bleed_left: ['左引气', 'L BLEED AIR'], bleed_right: ['右引气', 'R BLEED AIR'], accumulator_auxiliary: ['启动蓄压器', 'APU ACCUMULATOR'], accumulator_brake: ['刹车蓄压器', 'BRAKE ACCUMULATOR'],
  fuel_low: ['燃油低', 'FUEL LOW'], fuel_bingo: ['返航油量', 'BINGO FUEL'], fuel_home: ['油量不足', 'FUEL HOME'], fuel_leak: ['燃油泄漏', 'FUEL LEAK'],
  flight_controls: ['飞控故障', 'FLIGHT CONTROLS'], mechanical: ['飞控备份', 'BACKUP CONTROLS'], structure: ['过载超限', 'OVER G'],
  gear_nose: ['前起落架', 'NOSE GEAR'], gear_left: ['左起落架', 'L GEAR'], gear_right: ['右起落架', 'R GEAR'], wing_unlocked: ['机翼未锁', 'WING UNLOCKED'],
  canopy: ['座舱盖未锁', 'CANOPY'], probe: ['受油管伸出', 'PROBE OUT'], brake_parking: ['停机刹车', 'PARKING BRAKE'], antiskid: ['防滑', 'ANTISKID'], seat: ['座椅保险', 'SEAT SAFE'],
  autopilot: ['自驾断开', 'AUTOPILOT OFF'], computer_one: ['计算机1', 'COMPUTER 1'], computer_two: ['计算机2', 'COMPUTER 2'], inertial: ['惯导', 'INERTIAL'], position: ['定位', 'POSITION'],
  satellite: ['北斗', 'SATELLITE'], identification: ['识别', 'IFF'], helmet: ['头盔', 'HELMET'], countermeasures: ['干扰投放', 'DISPENSER'], lift: ['升力风扇', 'LIFT FAN'],
}

// STORES is its weapons as the displays write them: the two the airframe carries
// (world games/air/aircraft/j20 stations.go).
const STORES: Readonly<Record<string, readonly [string, string]>> = { pl15: ['霹雳-15', 'PL-15'], pl10: ['霹雳-10', 'PL-10'] }
export const store = (language: Language, name: string): string => STORES[name]?.[language === 'english' ? 1 : 0] ?? name.toUpperCase()

// cue is what a shot waits for, or null with nothing chosen: the master switch,
// a target, the bay doors, or it can go.
export function cue(f: Flight): Word | null {
  if (f.mode === 'navigation' || !f.weapon) return null
  if (!f.armed) return 'safe'
  if (!f.target) return 'none'
  return f.weapon.ready ? 'shoot' : 'wait'
}

// ---- what the pilot has made of the displays ----

// TOPICS are the up-front panel's pages, and Place what a number typed there
// sets: one of the game's, or a waypoint to steer to.
export const TOPICS = ['menu', 'navigation', 'held', 'settings'] as const
export type Topic = (typeof TOPICS)[number]
export type Place = Entry | 'waypoint'
export interface Typed { place: Place; digits: string; wrong: boolean }

export interface View {
  windows: Page[] // the wide display's, left to right
  page: Page // the small display's between the legs
  bright: number // the wide display's own, 0 to 1
  range: number // km the situation and radar pages reach
  north: boolean // the situation page stands north up, else the jet's track up
  topic: Topic
  typed: Typed | null
}

export const fresh = (): View => ({
  windows: ['situation', 'flight', 'radar'],
  page: 'system',
  bright: 1,
  range: 80,
  north: false,
  topic: 'menu',
  typed: null,
})

const RANGES = [10, 20, 40, 80, 160, 320] as const

// ranged steps the reach one way round its list.
export function ranged(view: View, way: number): void {
  const at = RANGES.indexOf(view.range as (typeof RANGES)[number])
  view.range = RANGES[Math.min(RANGES.length - 1, Math.max(0, (at < 0 ? 3 : at) + Math.sign(way)))]
}

// ---- the wide display's touch ----

// column is the window a dot lies in, and where it lies across it, 0 to 1.
export function column(x: number): { window: number; across: number } {
  const wide = SIZE.wide.width / WINDOWS
  const window = Math.min(WINDOWS - 1, Math.max(0, Math.floor(x / wide)))
  return { window, across: (x - window * wide) / wide }
}

const LIP = 16, NAMES = 52 // dots: how far the strip of page names along a window's top stands off the glass's edge, and how deep each of its two rows is
export const TAB = LIP + 2 * NAMES

// tabbed is the page a touch on that strip asks for, or null off it. The strip
// carries the eight pages in two rows of four.
export function tabbed(across: number, y: number): Page | null {
  if (y > TAB) return null
  const row = y > LIP + NAMES ? 1 : 0, at = Math.min(3, Math.max(0, Math.floor(across * 4)))
  return PAGES[row * 4 + at] ?? null
}

// place puts a page on a window. One already showing it takes the page it displaced.
export function place(view: View, page: Page, window: number): void {
  const held = view.windows.indexOf(page)
  if (held >= 0) view.windows[held] = view.windows[window]
  view.windows[window] = page
}

// touched is what a hand on the wide display asks of the jet, as perform reads
// it (j20-station.ts), or "" for what the view has taken itself.
export function touched(view: View, x: number, y: number, phase: 'down' | 'move' | 'up' | 'wheel', way: number, f: Flight): string {
  const { window, across } = column(x)
  if (phase === 'wheel') {
    if (['situation', 'radar'].includes(view.windows[window])) ranged(view, way)
    return ''
  }
  if (phase !== 'down') return ''
  const page = tabbed(across, y)
  if (page) {
    place(view, page, window)
    return ''
  }
  const shown = view.windows[window]
  if (shown === 'radar' || shown === 'situation') {
    // the nearest contact to the hand, within reach of it, is chosen
    const near = nearest(view, pane(window), x, y, f)
    return near ? `target:${near}` : ''
  }
  if (shown === 'stores') {
    const codes = carried(f)
    const at = Math.min(codes.length - 1, Math.max(0, Math.floor(((y - TAB) / (SIZE.wide.height - TAB)) * Math.max(1, codes.length))))
    return codes[at] ? `weapon:${codes[at]}` : ''
  }
  if (shown === 'defence') return 'jammer'
  if (shown === 'flight') return 'load'
  return ''
}

// carried is the store codes aboard, the pages' order.
export const carried = (f: Pick<Flight, 'loads'>): string[] =>
  [...new Set(f.loads.filter((load) => load.count > 0 && load.name in STORES).map((load) => load.name))]

// REACH is how near a hand must come to a contact's mark to choose it, dots.
const REACH = 70

// Box is where a page is drawn, in dots: the wide display's windows and the
// small display's inset both give one, so a page never works out where it is
// from its own dots.
export interface Box { left: number; top: number; width: number; height: number }

// pane is the box one window of the wide display fills, under its strip.
export const pane = (window: number): Box => ({
  left: window * (SIZE.wide.width / WINDOWS),
  top: TAB,
  width: SIZE.wide.width / WINDOWS,
  height: SIZE.wide.height - TAB,
})

// nearest is the contact nearest a hand on a window that draws them, or null.
function nearest(view: View, area: Box, x: number, y: number, f: Flight): string | null {
  let best: { name: string; away: number } | null = null
  for (const contact of f.contacts) {
    const at = plot(view, area, contact, f)
    if (!at) continue
    const away = Math.hypot(at.x - x, at.y - y)
    if (away <= REACH && (!best || away < best.away)) best = { name: contact.name, away }
  }
  return best?.name ?? null
}

// plot is where a contact stands in a page's box, dots, or null where it falls
// outside it. The jet sits at the foot's middle and the box reaches view.range
// km ahead.
function plot(view: View, area: Box, contact: Pick<Flight['contacts'][number], 'north' | 'east'>, f: Flight): { x: number; y: number } | null {
  const turn = view.north ? 0 : -f.heading
  const c = Math.cos(turn), s = Math.sin(turn)
  const ahead = (contact.north * c - contact.east * s) / 1000, side = (contact.north * s + contact.east * c) / 1000
  const dots = area.height / view.range
  const x = area.left + area.width / 2 + side * dots, y = area.top + area.height - ahead * dots
  return x < area.left + 8 || x > area.left + area.width - 8 || y < area.top + 8 || y > area.top + area.height - 8 ? null : { x, y }
}

// ---- the small display's keys ----

// PITCH is how far apart the small display's keys stand along an edge, dots: the
// model's are 20 mm apart about the glass's middle (j20screens.test.ts holds them).
const PITCH = 100

// spot is where one of the small display's twenty keys stands: five along each
// edge, numbered from the top left clockwise, and where its legend sits inside.
export function spot(number: number): { x: number; y: number; edge: 'top' | 'right' | 'foot' | 'left' } {
  const at = (number - 1) % 5, side = Math.floor((number - 1) / 5)
  const along = SIZE.centre.width / 2 + (at - 2) * PITCH
  if (side === 0) return { x: along, y: 0, edge: 'top' }
  if (side === 1) return { x: SIZE.centre.width, y: along, edge: 'right' }
  if (side === 2) return { x: SIZE.centre.width - along, y: SIZE.centre.height, edge: 'foot' }
  return { x: 0, y: SIZE.centre.height - along, edge: 'left' }
}

// TABS is the page each of the top and foot keys calls up.
const TABS: Readonly<Record<number, Page>> = { 1: 'flight', 2: 'situation', 3: 'radar', 4: 'stores', 5: 'defence', 11: 'system', 12: 'fuel', 13: 'engine' }

export interface Key { words: string; lit?: boolean }

// keys is what each of the twenty is called now, those that do anything.
export function keys(view: View, f: Flight, language: Language): Record<number, Key> {
  const out: Record<number, Key> = {}
  for (const [number, page] of Object.entries(TABS)) out[Number(number)] = { words: word(language, page), lit: view.page === page }
  out[6] = { words: word(language, 'further') }
  out[7] = { words: word(language, 'nearer') }
  out[8] = { words: word(language, view.north ? 'north' : 'nose'), lit: view.north }
  out[9] = { words: word(language, 'next') }
  out[10] = { words: word(language, 'clear') }
  out[14] = { words: word(language, 'confirm'), lit: f.caution }
  out[15] = { words: word(language, 'jammer'), lit: f.countermeasures.jamming }
  return out
}

// press is what one of them asks of the jet, or "".
export function press(view: View, number: number): string {
  const page = TABS[number]
  if (page) {
    view.page = page
    return ''
  }
  if (number === 6 || number === 7) {
    ranged(view, number === 6 ? 1 : -1)
    return ''
  }
  if (number === 8) {
    view.north = !view.north
    return ''
  }
  if (number === 9) return 'target'
  if (number === 10) return 'load'
  if (number === 14) return 'caution'
  if (number === 15) return 'jammer'
  return ''
}

// ---- the up-front panel ----

// Option is a line beside one of its six keys: what it is, what it holds now,
// and what pressing it asks.
export interface Option { words: string; value: string; ask: string }

const clock = (seconds: number): string => {
  const whole = Math.max(0, Math.floor(seconds))
  const parts = [Math.floor(whole / 3600) % 24, Math.floor(whole / 60) % 60, whole % 60]
  return parts.map((part) => String(part).padStart(2, '0')).join(':')
}

export function options(view: View, f: Flight, language: Language): (Option | null)[] {
  const say = (key: Word) => word(language, key)
  const held = f.autopilot
  if (view.topic === 'navigation') {
    return [
      { words: say('waypoint'), value: f.steer ? String(f.steer.number) : '--', ask: 'place:waypoint' },
      { words: say('bearing'), value: f.steer ? turned(f.steer.bearing - f.variation) : '---', ask: '' },
      { words: say('range'), value: f.steer ? `${(f.steer.range / 1000).toFixed(1)} KM` : '---', ask: '' }, // i18n-format-ok: the jet's own display
      { words: say('beacon'), value: f.beacon ? turned(f.beacon.bearing) : '--', ask: 'place:beacon' },
      { words: say('landing'), value: f.landing ? say('on') : say('idle'), ask: 'place:landing' },
      { words: say('course'), value: f.selected.course === null ? '---' : turned(f.selected.course), ask: 'place:course' },
    ]
  }
  if (view.topic === 'held') {
    return [
      { words: say('attitude'), value: held.on ? say('on') : say('idle'), ask: 'hold:attitude' },
      { words: say('select'), value: held.heading === null ? '---' : turned(held.heading), ask: 'hold:select' },
      { words: say('barometric'), value: held.altitude === null ? '---' : `${Math.round(held.altitude)} M`, ask: 'hold:barometric' },
      { words: say('radar_hold'), value: f.radar === null ? '---' : `${Math.round(f.radar)} M`, ask: 'hold:radar' },
      { words: say('coupled'), value: f.steer ? String(f.steer.number) : '--', ask: 'hold:coupled' },
      { words: say('release'), value: '', ask: 'hold:' },
    ]
  }
  if (view.topic === 'settings') {
    return [
      { words: say('pressure'), value: `${Math.round(f.pressure)}`, ask: 'place:pressure' },
      { words: say('floor'), value: `${Math.round(f.floor)} M`, ask: 'place:floor' },
      { words: say('bingo'), value: `${Math.round(f.fuel.bingo)} KG`, ask: 'place:bingo' },
      { words: say('timer'), value: clock(f.time), ask: 'place:timer' },
      { words: say('thrust'), value: held.throttle ? say('on') : say('idle'), ask: 'act:atc' },
      { words: say('universal'), value: clock(f.clock), ask: '' },
    ]
  }
  return [
    { words: say('radio_one'), value: f.radios[0] ?? '---', ask: 'place:radio_one' },
    { words: say('radio_two'), value: f.radios[1] ?? '---', ask: 'place:radio_two' },
    { words: say('code'), value: f.code || '----', ask: 'place:code' },
    { words: say('heading'), value: turned(f.selected.heading), ask: 'place:heading' },
    { words: say('scan'), value: f.scan ? say(f.scan.on ? 'on' : 'idle') : say('off'), ask: 'act:radar.silent' },
    { words: say('confirm'), value: f.caution ? '*' : '', ask: 'caution' },
  ]
}

// pick is what one of the six asks of the jet, having set the panel up itself.
export function pick(view: View, number: number, f: Flight): string {
  const option = options(view, f, 'english')[number - 1]
  if (!option) return ''
  const [what, name = ''] = option.ask.split(':')
  if (what === 'place') {
    begin(view, name as Place)
    return ''
  }
  return option.ask
}

export function begin(view: View, place: Place): void {
  view.typed = { place, digits: '', wrong: false }
}

export const LONGEST = 6 // digits

export function type(view: View, digit: string): void {
  if (view.typed && view.typed.digits.length < LONGEST) view.typed = { ...view.typed, digits: view.typed.digits + digit, wrong: false }
}

export function clear(view: View): void {
  if (!view.typed) return
  view.typed = view.typed.digits ? { ...view.typed, digits: '', wrong: false } : null
}

// value is the number typed, in what the game takes for that place, or null
// where the digits cannot be one. A radio is MHz, a height and a reach metres, a
// heading degrees true from what was typed magnetic.
export function value(typed: Typed, variation: number): number | null {
  const digits = typed.digits
  if (!digits) return null
  const number = Number(digits)
  if (!Number.isFinite(number)) return null
  switch (typed.place) {
    case 'radio_one':
    case 'radio_two':
      return digits.length >= 5 ? number / 1000 : null
    case 'code':
      return digits.length === 4 && !/[89]/.test(digits) ? number : null
    case 'heading':
    case 'course':
      return number <= 360 ? ((number % 360) * D + variation) : null
    default:
      return number
  }
}

const turned = (radians: number) => String(Math.round((((radians / D) % 360) + 360) % 360) % 360 || 360).padStart(3, '0')

// ---- drawing ----

// C is the displays' colours, read from no photograph: the J-20's screens have
// never been seen lit. A dark panel with green for what is well, amber for what
// wants watching and red for what is wrong follows the J-10CE's colour screen.
const C = {
  back: '#04080a', green: '#4ce081', white: '#eaf0ef', grey: '#8c9997', dim: '#28322f',
  cyan: '#5fd3e8', amber: '#ffb63d', red: '#ff4b3a', sky: '#15344a', ground: '#4a3520',
}
const TINT: Readonly<Record<Kind, string>> = { friend: C.cyan, unknown: C.amber, hostile: C.red }
const LEVEL = { warning: C.red, caution: C.amber, advisory: C.cyan }

const whole = (v: number) => String(Math.round(v) || 0)
const fixed = (v: number, places: number) => v.toFixed(places) // i18n-format-ok: the jet's own display

function text(on: Canvas, words: string, x: number, y: number, size: number, colour: string, align: 'left' | 'center' | 'right' = 'left'): void {
  on.fillStyle = colour
  write(on, words, x, y, size, FONT, align) // the Chinese from the game's own outlines: a player's machine may have none
}

function box(on: Canvas, x: number, y: number, w: number, h: number, colour: string, wide = 2.5): void {
  on.strokeStyle = colour
  on.lineWidth = wide
  on.strokeRect(x, y, w, h)
}

function slab(on: Canvas, x: number, y: number, w: number, h: number, colour: string): void {
  on.fillStyle = colour
  on.fillRect(x, y, w, h)
}

function lines(on: Canvas, points: readonly number[], colour: string, wide = 2.5): void {
  if (points.length < 4) return
  on.strokeStyle = colour
  on.lineWidth = wide
  on.beginPath()
  for (let k = 0; k + 1 < points.length; k += 2) k ? on.lineTo(points[k], points[k + 1]) : on.moveTo(points[k], points[k + 1])
  on.stroke()
}

function ring(on: Canvas, x: number, y: number, radius: number, colour: string, wide = 2.5): void {
  on.strokeStyle = colour
  on.lineWidth = wide
  on.beginPath()
  on.arc(x, y, radius, 0, TURN)
  on.stroke()
}

// bar is a reading drawn as a column filling from its foot, its own colour past
// a limit.
function bar(on: Canvas, x: number, y: number, w: number, h: number, share: number, colour: string): void {
  box(on, x, y, w, h, C.grey, 2)
  const high = Math.min(1, Math.max(0, share)) * (h - 4)
  slab(on, x + 2, y + h - 2 - high, w - 4, high, colour)
}

// gauge is a bar laid along its line and filled from the left.
function gauge(on: Canvas, x: number, y: number, w: number, h: number, share: number, colour: string): void {
  box(on, x, y, w, h, C.grey, 2)
  slab(on, x + 2, y + 2, Math.min(1, Math.max(0, share)) * (w - 4), h - 4, colour)
}

// rows writes a column of name-and-value lines and gives back the next line's y.
function rows(on: Canvas, x: number, y: number, width: number, size: number, list: readonly (readonly [string, string, string?])[]): number {
  let at = y
  for (const [name, reading, colour] of list) {
    text(on, name, x, at, size, C.grey)
    text(on, reading, x + width, at, size, colour ?? C.white, 'right')
    at += size * 1.5
  }
  return at
}

// ---- the pages ----

// page draws one of them in its box, and nothing of it outside: the reach's rings
// and the antenna's sweep run wider than a window is. It never reads where that box
// lies to work anything out: a page serves the wide display's windows and the small
// display's inset alike.
function page(on: Canvas, which: Page, area: Box, view: View, f: Flight, language: Language): void {
  on.save()
  on.beginPath()
  on.rect(area.left, area.top, area.width, area.height)
  on.clip()
  lay(on, which, area, view, f, language)
  on.restore()
}

function lay(on: Canvas, which: Page, area: Box, view: View, f: Flight, language: Language): void {
  const { left, top, width: wide, height: high } = area
  const say = (key: Word) => word(language, key)
  const size = Math.round(high / 26)
  const pad = Math.round(wide / 22)
  switch (which) {
    case 'flight': {
      rows(on, left + pad, top + size * 2, wide - 2 * pad, size, [
        [say('speed'), `${whole(f.airspeed * 3.6)} KM/H`],
        [say('mach'), fixed(f.mach, 2)],
        [say('height'), `${whole(f.altitude)} M`],
        [say('above'), f.radar === null ? '---' : `${whole(f.radar)} M`, f.radar !== null && f.radar < f.floor ? C.amber : C.white],
        [say('climb'), `${f.climb > 0 ? '+' : ''}${whole(f.climb)} M/S`],
        [say('heading'), turned(f.heading - f.variation)],
        [say('track'), f.path ? turned(f.track - f.variation) : '---'],
        [say('load'), fixed(f.load, 1), f.load > 8.5 || f.load < -2.5 ? C.amber : C.white],
        [say('extremes'), `${fixed(f.least, 1)} / ${fixed(f.most, 1)}`], // since a touch on this page last cleared them
        [say('alpha'), `${fixed(f.alpha / D, 1)}°`],
        [say('ground_speed'), `${whole(f.groundspeed * 3.6)} KM/H`],
        [say('wind'), `${turned(f.wind.from)} / ${whole(f.wind.speed * 3.6)}`],
        [say('outside'), `${whole(f.outside)}°C`],
        [say('pressure'), whole(f.pressure)],
      ])
      if (f.autopilot.on) text(on, say('held'), left + wide / 2, top + size * 0.9, size, C.green, 'center')
      break
    }
    case 'situation':
    case 'radar': {
      const middle = left + wide / 2, foot = top + high
      // the reach's rings, every quarter of it, on the same scale plot lays the
      // contacts at, so each sits on its own ring
      for (let k = 1; k <= 4; k++) ring(on, middle, foot, (high * k) / 4, C.dim, 2)
      lines(on, [middle, top, middle, foot], C.dim, 2)
      text(on, `${whole(view.range)} KM`, left + pad, foot - size, size, C.grey)
      text(on, say(view.north ? 'north' : 'nose'), left + wide - pad, foot - size, size, C.grey, 'right')
      if (which === 'radar' && f.scan) {
        // where the antenna is looking now, and how wide it sweeps
        const half = f.scan.half, turn = (a: number) => [middle + Math.sin(a) * high, top + high - Math.cos(a) * high]
        lines(on, [middle, foot, ...turn(f.scan.middle - half)], C.dim, 2)
        lines(on, [middle, foot, ...turn(f.scan.middle + half)], C.dim, 2)
        lines(on, [middle, foot, ...turn(f.scan.sweep)], C.green, 2)
        text(on, say(({ search: 'search', track: 'track_while', single: 'single', close: 'close', ground: 'ground' } as const)[f.scan.mode]), left + pad, top + size * 1.4, size, C.green)
      } else if (which === 'radar') text(on, say('off'), middle, top + high / 2, size * 1.2, C.amber, 'center')
      // the jet itself
      lines(on, [middle - size * 0.5, foot - 2, middle, foot - size, middle + size * 0.5, foot - 2], C.white, 2.5)
      for (const contact of f.contacts) {
        const at = plot(view, area, contact, f)
        if (!at) continue
        const tint = TINT[contact.kind], half = size * 0.45
        if (contact.ship) box(on, at.x - half, at.y - half, half * 2, half * 2, tint)
        else lines(on, [at.x - half, at.y + half, at.x, at.y - half, at.x + half, at.y + half, at.x - half, at.y + half], tint)
        if (contact.chosen) ring(on, at.x, at.y, size, C.white, 2)
        if (!contact.ranged) text(on, '?', at.x + half * 2, at.y, size * 0.8, tint)
        text(on, whole(contact.altitude / 100).padStart(2, '0'), at.x, at.y - size * (contact.chosen ? 1.5 : 1), size * 0.75, tint, 'center') // clear of the ring round the chosen one
      }
      // the way ahead, the point steered to first: another at the same place would
      // write its number over that one's
      const marked: { x: number; y: number }[] = []
      for (const mark of [...f.route].sort((a, b) => Number(b.number === f.steer?.number) - Number(a.number === f.steer?.number))) {
        const at = plot(view, area, { north: mark.north, east: mark.east }, f)
        if (at && marked.every((one) => Math.hypot(one.x - at.x, one.y - at.y) > size)) {
          marked.push(at)
          ring(on, at.x, at.y, size * 0.3, mark.number === f.steer?.number ? C.green : C.grey, 2)
          text(on, String(mark.number), at.x + size * 0.5, at.y, size * 0.7, mark.number === f.steer?.number ? C.green : C.grey)
        }
      }
      break
    }
    case 'stores': {
      let at = top + size * 2
      text(on, say(f.mode === 'navigation' ? 'navigation' : f.mode === 'ground' ? 'ground' : 'missile'), left + pad, at, size, f.armed ? C.green : C.grey)
      text(on, say(f.armed ? 'armed' : 'safe'), left + wide - pad, at, size, f.armed ? C.green : C.amber, 'right')
      at += size * 2
      for (const code of carried(f)) {
        const count = f.loads.filter((load) => load.name === code).reduce((sum, load) => sum + load.count, 0)
        const chosen = f.weapon?.name === code
        text(on, store(language, code), left + pad, at, size, chosen ? C.green : C.white)
        text(on, String(count), left + wide - pad, at, size, chosen ? C.green : C.white, 'right')
        if (chosen) box(on, left + pad * 0.4, at - size * 0.8, wide - pad * 0.8, size * 1.6, C.green, 2)
        at += size * 2
      }
      if (!carried(f).length) text(on, say('empty'), left + wide / 2, at, size, C.grey, 'center')
      at += size
      // the bays' doors, which this jet shoots from
      const doors = Math.max(f.drive('bay.main'), f.drive('bay.left.door'), f.drive('bay.right.door'))
      at = rows(on, left + pad, at, wide - 2 * pad, size, [
        [say('doors'), say(doors > 0.98 ? 'open' : doors > 0.02 ? 'moving' : 'shut'), doors > 0.02 ? C.amber : C.green],
      ])
      if (f.rounds.length) {
        text(on, say('flying'), left + pad, at + size, size, C.cyan)
        at += size * 2.5
        for (const round of f.rounds.slice(0, 4)) {
          text(on, store(language, round.name), left + pad, at, size * 0.9, round.own ? C.green : C.cyan)
          text(on, round.time === null ? '--' : `${whole(round.time)} S`, left + wide - pad, at, size * 0.9, C.cyan, 'right')
          at += size * 1.4
        }
      }
      const waiting = cue(f)
      if (waiting) text(on, say(waiting), left + wide / 2, top + high - size * 1.4, size * 1.2, waiting === 'shoot' ? C.green : C.amber, 'center')
      break
    }
    case 'defence': {
      let at = top + size * 2
      at = rows(on, left + pad, at, wide - 2 * pad, size, [
        [say('chaff'), String(f.countermeasures.chaff), f.countermeasures.chaff ? C.white : C.amber],
        [say('flares'), String(f.countermeasures.flares), f.countermeasures.flares ? C.white : C.amber],
        [say('jammer'), say(f.countermeasures.jamming ? 'on' : 'idle'), f.countermeasures.jamming ? C.green : C.grey],
      ])
      at += size
      if (!f.threats.length) text(on, say('quiet'), left + wide / 2, at + size, size, C.green, 'center')
      for (const threat of f.threats.slice(0, 8)) {
        const colour = threat.level === 'launch' ? C.red : threat.level === 'lock' ? C.amber : C.white
        text(on, threat.letters, left + pad, at, size, colour)
        text(on, turned(threat.bearing), left + wide - pad, at, size, colour, 'right')
        at += size * 1.5
      }
      break
    }
    case 'engine': {
      let at = top + size * 2
      f.engines.forEach((engine, side) => {
        const x = left + wide * (side ? 0.7 : 0.3)
        text(on, say(side ? 'right' : 'left'), x, at, size, C.grey, 'center')
        bar(on, x - size * 0.8, at + size, size * 1.6, high * 0.3, engine.speed, engine.heat > 900 ? C.amber : C.green)
      })
      at += size * 2.4 + high * 0.3
      const readings: readonly (readonly [Word, (engine: Flight['engines'][number]) => string])[] = [
        ['core', (engine) => whole(engine.speed * 100)],
        ['fan', (engine) => whole(engine.fan * 100)],
        ['heat', (engine) => `${whole(engine.heat)}°`],
        ['nozzle', (engine) => whole(engine.nozzle * 100)],
        ['oil', (engine) => whole(engine.oil / 100)],
        ['flow', (engine) => fixed(engine.flow * 3.6, 1)],
      ]
      for (const [key, read] of readings) {
        text(on, say(key), left + pad, at, size, C.grey)
        f.engines.forEach((engine, side) => text(on, read(engine), left + pad + (wide - 2 * pad) * (side ? 1 : 0.65), at, size, key === 'heat' && engine.heat > 900 ? C.amber : C.white, 'right'))
        at += size * 1.5
      }
      if (f.engines.some((engine) => engine.reheat)) text(on, say('reheat'), left + wide / 2, at + size, size, C.amber, 'center')
      break
    }
    case 'fuel': {
      let at = top + size * 2
      const hours = f.fuel.flow > 0.01 ? f.fuel.inside / (f.fuel.flow * 3600) : null
      at = rows(on, left + pad, at, wide - 2 * pad, size, [
        [say('total'), `${whole(f.fuel.inside + f.fuel.outside)} KG`, f.fuel.inside < f.fuel.bingo ? C.amber : C.white],
        [say('inside'), `${whole(f.fuel.inside)} KG`],
        [say('external'), `${whole(f.fuel.outside)} KG`],
        [say('flow'), `${fixed(f.fuel.flow * 3.6, 1)} T/H`],
        [say('endurance'), hours === null ? '---' : clock(hours * 3600)],
        [say('bingo'), `${whole(f.fuel.bingo)} KG`],
        [say('joker'), `${whole(f.fuel.joker)} KG`],
      ])
      gauge(on, left + pad, at + size, wide - 2 * pad, size * 1.4, f.fuel.capacity > 0 ? f.fuel.inside / f.fuel.capacity : 0, f.fuel.inside < f.fuel.bingo ? C.amber : C.green)
      if (f.fuel.dump) text(on, say('dumping'), left + wide / 2, at + size * 3.6, size, C.amber, 'center')
      break
    }
    case 'system': {
      let at = top + size * 2
      const down = (leg: Caution) => !f.cautions.some((one) => one.name === leg)
      at = rows(on, left + pad, at, wide - 2 * pad, size, [
        [say('gear'), say(f.gear > 0.98 ? 'down' : f.gear > 0.02 ? 'moving' : 'up'), f.gear > 0.02 && f.gear < 0.98 ? C.amber : down('gear_nose') && down('gear_left') && down('gear_right') ? C.green : C.red],
        [say('hydraulic'), f.hydraulics.map((one) => whole(one * 28)).join(' / '), Math.min(...f.hydraulics, 1) < 0.8 ? C.amber : C.green],
        [say('electric'), say(f.power.main ? 'normal' : f.power.battery ? 'battery' : 'failed'), f.power.main ? C.green : C.amber],
        [say('starter'), f.auxiliary > 0.98 ? say('on') : say('idle'), f.auxiliary > 0.98 ? C.green : C.grey],
        [say('cabin'), `${whole(f.cabin)} M`],
        [say('canopy'), say(down('canopy') ? 'shut' : 'open'), down('canopy') ? C.green : C.red],
        [say('probe'), say(f.drive('probe') > 0.02 ? 'open' : 'shut'), f.drive('probe') > 0.02 ? C.amber : C.green],
        [say('parachute'), say(f.drive('parachute') > 0.02 ? 'open' : 'shut'), f.drive('parachute') > 0.02 ? C.amber : C.green],
      ])
      at += size
      text(on, say(f.cautions.length ? 'faults' : 'healthy'), left + pad, at, size, f.cautions.length ? C.amber : C.green)
      at += size * 1.6
      for (const caution of f.cautions.slice(0, 8)) {
        text(on, CAUTIONS[caution.name][language === 'english' ? 1 : 0], left + pad, at, size * 0.95, LEVEL[caution.level])
        at += size * 1.35
      }
      break
    }
  }
}

// ---- the glasses ----

// wide draws the whole wide display: its windows side by side, each under a
// strip of the eight page names.
export function wide(on: Canvas, view: View, f: Flight, language: Language): void {
  slab(on, 0, 0, SIZE.wide.width, SIZE.wide.height, C.back)
  const width = SIZE.wide.width / WINDOWS
  for (let window = 0; window < WINDOWS; window++) {
    const left = window * width
    const shown = view.windows[window] ?? 'flight'
    // the strip: two rows of four, the window's own page lit
    const size = Math.round(NAMES * 0.62)
    for (let k = 0; k < PAGES.length; k++) {
      const row = Math.floor(k / 4), at = k % 4
      const x = left + (at + 0.5) * (width / 4), y = LIP + (row + 0.5) * NAMES
      const own = PAGES[k] === shown
      if (own) slab(on, left + at * (width / 4) + 2, LIP + row * NAMES + 2, width / 4 - 4, NAMES - 4, C.dim)
      text(on, word(language, PAGES[k]), x, y, size, own ? C.green : C.grey, 'center')
    }
    page(on, shown, pane(window), view, f, language)
    if (window) lines(on, [left, 0, left, SIZE.wide.height], C.dim, 3)
  }
}

// INSET is where the small display's page lies: clear of the names of the keys along
// its top, its foot and its right edge. None of the left edge's keys does anything.
export const INSET: Box = { left: 12, top: 52, width: 432, height: 436 }

// centre draws the small display between the legs: one page, its twenty keys'
// legends round the edge.
export function centre(on: Canvas, view: View, f: Flight, language: Language): void {
  slab(on, 0, 0, SIZE.centre.width, SIZE.centre.height, C.back)
  const size = Math.round(SIZE.centre.width / 26)
  const named = keys(view, f, language)
  for (const [number, key] of Object.entries(named)) {
    const at = spot(Number(number))
    const inset = at.edge === 'right' || at.edge === 'left' ? 14 : size * 1.2
    const x = at.edge === 'right' ? at.x - inset : at.edge === 'left' ? at.x + inset : at.x
    const y = at.edge === 'foot' ? at.y - inset : at.edge === 'top' ? at.y + inset : at.y
    text(on, key.words, x, y, size, key.lit ? C.green : C.grey, at.edge === 'right' ? 'right' : at.edge === 'left' ? 'left' : 'center')
  }
  page(on, view.page, INSET, view, f, language)
}

// standby draws the standby display at the panel's right end: the attitude, the
// speed and the height from the airframe's own sensors, which the battery keeps.
export function standby(on: Canvas, f: Flight): void {
  const { width, height } = SIZE.standby
  const middle = width / 2, horizon = height * 0.37
  slab(on, 0, 0, width, height, C.back)
  on.save()
  on.beginPath()
  on.rect(0, 0, width, horizon * 2)
  on.clip()
  on.translate(middle, horizon)
  on.rotate(-f.roll)
  const drop = (f.pitch / (10 * D)) * (height * 0.1)
  slab(on, -width, -height * 2 + drop, width * 2, height * 2, C.sky)
  slab(on, -width, drop, width * 2, height * 2, C.ground)
  lines(on, [-width, drop, width, drop], C.white, 2.5)
  for (const step of [-20, -10, 10, 20]) {
    const y = drop - (step / 10) * (height * 0.1)
    const half = step % 20 === 0 ? width * 0.12 : width * 0.07
    lines(on, [-half, y, half, y], C.white, 2)
  }
  on.restore()
  // the jet's own mark
  lines(on, [middle - width * 0.18, horizon, middle - width * 0.05, horizon, middle, horizon + width * 0.05, middle + width * 0.05, horizon, middle + width * 0.18, horizon], C.amber, 3)
  const size = Math.round(width / 11)
  text(on, whole(f.airspeed * 3.6), width * 0.04, height * 0.82, size, C.white)
  text(on, whole(f.altitude), width * 0.96, height * 0.82, size, C.white, 'right')
  text(on, turned(f.heading - f.variation), middle, height * 0.82, size, C.white, 'center')
  text(on, 'KM/H', width * 0.04, height * 0.92, size * 0.7, C.grey)
  text(on, 'M', width * 0.96, height * 0.92, size * 0.7, C.grey, 'right')
}

// upfront draws the up-front panel's screen: its six lines, and what is being
// typed under them.
export function upfront(on: Canvas, view: View, f: Flight, language: Language): void {
  const { width, height } = SIZE.upfront
  slab(on, 0, 0, width, height, C.back)
  const size = Math.round(height / 8)
  const list = options(view, f, language)
  list.forEach((option, k) => {
    if (!option) return
    const column = k % 2, row = Math.floor(k / 2)
    const x = column ? width / 2 + size : size, y = size * 1.6 + row * size * 1.9
    text(on, option.words, x, y, size, view.typed?.place === option.ask.split(':')[1] ? C.green : C.grey)
    text(on, option.value, x + width / 2 - size * 2, y, size, C.white, 'right')
  })
  if (view.typed) {
    const words = `${word(language, 'standby')} ${view.typed.digits || '_'}`
    text(on, view.typed.wrong ? word(language, 'wrong') : words, width / 2, height - size, size, view.typed.wrong ? C.amber : C.green, 'center')
  }
}
