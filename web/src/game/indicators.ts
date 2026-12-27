// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Typhoon's small screens and the keys that feed them (claude/plans/air-typhoon.md,
// Decided 4): the warning panel on the right console, the standby display, the
// windows for the engines, fuel, radios, codes and low height, the text screen
// under the head-up display, and the left glareshield, where a named key picks a
// system, twelve keys offer what can be done with it and the keypad enters its
// numbers. What the photos show of them lit is little: the engines' two figures
// over a thick white arc, a word over each radio's frequency (cLima2013), red
// captions in rows over amber ones (ap_cockpit_DSCN2056), a blue and brown ball in
// a ring of ticks (cTribp), a compass on the demonstrator's (nine_instruments),
// green dot letters on the text screen. What every key does, what the screens say
// and every warning's wording are guessed: no public source tells them.
//
// Pure, as formats.ts is, whose keys, colours and state it shares. Numbers keep
// the jet's own units as they are typed.

import { C, type Key, type State as Whole } from './formats'
import { box, lines, text, type Context } from './panorama'

const D = Math.PI / 180
const FEET = 1 / 0.3048, KNOTS = 1 / 0.514444

// SCREENS is each screen as the cockpit's file names it, wide by high, 8 dots
// to the millimetre.
export const SCREENS = {
  warnings: [832, 928], standby: [512, 528], head_screen: [696, 432], keypad: [424, 272], engine_left: [248, 248], engine_right: [248, 248],
  radio_one: [304, 120], radio_two: [304, 120], fuel_forward: [112, 64], fuel_rear: [112, 56], fuel_total: [144, 72], low_height: [176, 68], pressure: [176, 72], warning_page: [184, 136],
  tactical_channel: [160, 56], datalink_net: [136, 152], datalink_mode: [112, 112],
  interrogator_mode: [72, 120], interrogator_code: [136, 152], interrogator_number: [176, 152], transponder_mode: [112, 120], transponder_code: [152, 136], transponder_number: [176, 152],
} as const satisfies Record<string, readonly [number, number]>
export type Screen = keyof typeof SCREENS

export type System = 'airspeed' | 'transmit' | 'radio_one' | 'radio_two' | 'defence' | 'miscellaneous' | 'identification' | 'interrogator' | 'transponder' | 'navigation' | 'aids' | 'datalink'
export const SYSTEMS: Record<System, string> = {
  airspeed: 'A/S', transmit: 'XMIT', radio_one: 'RAD1', radio_two: 'RAD2', defence: 'DAS', miscellaneous: 'MISC', identification: 'NIS', interrogator: 'INT', transponder: 'XPDR', navigation: 'NAV', aids: 'AIDS', datalink: 'MIDS',
}
export type Mode = 'autopilot' | 'autothrottle' | 'heading' | 'track' | 'altitude' | 'climb' | 'attack' | 'approach'
const MODES: Mode[] = ['autopilot', 'autothrottle', 'heading', 'track', 'altitude', 'climb', 'attack', 'approach']

// FIELDS is what the keypad enters: how it is named, how many figures it takes,
// where a point stands before the last ones, its unit and what is allowed.
interface Entry { words: string; figures: number; point: number; unit: string; allowed: (value: number, typed: string) => boolean }
const between = (least: number, most: number) => (value: number) => value >= least && value <= most
export const FIELDS = {
  speed: { words: 'SPEED', figures: 3, point: 0, unit: 'KT', allowed: between(110, 750) },
  height: { words: 'HEIGHT', figures: 5, point: 0, unit: 'FT', allowed: between(200, 55000) },
  radio_one: { words: 'FREQ', figures: 5, point: 2, unit: '', allowed: between(108, 399.99) },
  radio_two: { words: 'FREQ', figures: 5, point: 2, unit: '', allowed: between(108, 399.99) },
  waypoint: { words: 'WPT', figures: 2, point: 0, unit: '', allowed: between(1, 99) },
  joker: { words: 'JOKER', figures: 4, point: 0, unit: 'KG', allowed: between(0, 9999) },
  bingo: { words: 'BINGO', figures: 4, point: 0, unit: 'KG', allowed: between(0, 9999) },
  low: { words: 'LOW HT', figures: 4, point: 0, unit: 'FT', allowed: between(0, 5000) },
  code: { words: 'CODE', figures: 4, point: 0, unit: '', allowed: (_, typed) => /^[0-7]{4}$/.test(typed) },
  channel: { words: 'CHAN', figures: 3, point: 0, unit: '', allowed: between(1, 126) },
  net: { words: 'NET', figures: 3, point: 0, unit: '', allowed: between(0, 127) },
} as const satisfies Record<string, Entry>
export type Field = keyof typeof FIELDS

// Panel is what the pilot has set on the glareshield.
export interface Panel {
  system: System
  field: Field | null // what the keypad enters now
  typed: string
  refused: boolean // the last number was not one it takes
  page: 'messages' | 'flight' | 'target' // on the text screen
  back: number // how many lines up from the newest
  compass: boolean // the standby display's compass, not its ball
}
export const fresh = (): Panel => ({ system: 'navigation', field: 'waypoint', typed: '', refused: false, page: 'messages', back: 0, compass: false })

interface Codes { mode: string; code: string; number: string }
export interface State extends Whole {
  slip: number // rad, + the wind from the right
  pressure: number // hPa, the altimeter's setting
  low: number // m, where the low height warning speaks
  entered: Partial<Record<Field, string>> // each field as it stands, written as the keypad would
  modes: Record<Mode, boolean> // what the autopilot and autothrottle hold
  silent: boolean // the radar sends nothing
  messages: string[] // the newest last
  flight: string[] // a line for each of the others
  codes: { interrogator: Codes; transponder: Codes }
  answering: boolean // the transponder is on
  link: { on: boolean; nets: [string, string, string]; modes: [string, string] }
  channel: string // the navigation beacon's, "" for none
}

const one = (word: string, act: string, on = false): Key => ({ words: [word], on: on ? 0 : -1, act })
const two = (first: string, second: string, act: string, on: 0 | 1): Key => ({ words: [first, second], on, act })
const field = (name: Field, p: Panel, word: string = FIELDS[name].words): Key => one(word, `field:${name}`, p.field === name)

// entries is the twelve keys' faces for the system chosen, row by row.
export function entries(p: Panel, s: State): (Key | undefined)[] {
  const jet = s.defences
  switch (p.system) {
    case 'airspeed':
      return [field('speed', p, 'SPD'), one('HOLD', 'ask:speed:hold'), undefined, undefined, field('height', p, 'HT')]
    case 'transmit':
      return [two('RDR', 'SLNT', 'ask:silent', s.silent ? 1 : 0), two('XPDR', 'STBY', 'ask:transponder', s.answering ? 0 : 1), two('MIDS', 'OFF', 'ask:link', s.link.on ? 0 : 1), two('JAM', 'OFF', 'ask:jam', jet.jamming ? 0 : 1)]
    case 'radio_one':
    case 'radio_two':
      return [field(p.system, p), one('GRD', `ask:${p.system}:243.00`), one('SWAP', 'ask:swap')]
    case 'defence':
      return [two('AUTO', 'MAN', 'ask:programme', jet.programme === 'automatic' ? 0 : 1), two('JAM', 'OFF', 'ask:jam', jet.jamming ? 0 : 1), two('TRD', 'OFF', 'ask:decoy', jet.towed ? 0 : 1)]
    case 'miscellaneous':
      return [field('joker', p, 'JOKR'), field('bingo', p, 'BNGO'), field('low', p, 'LOW')]
    case 'identification':
      return [two('INT', 'STBY', 'ask:interrogate', 0), two('XPDR', 'STBY', 'ask:transponder', s.answering ? 0 : 1)]
    case 'interrogator':
      return [one('INT', 'ask:interrogate')]
    case 'transponder':
      return [two('ON', 'STBY', 'ask:transponder', s.answering ? 0 : 1), field('code', p), one('IDNT', 'ask:identify')]
    case 'navigation':
      return [field('waypoint', p), one('NEXT', 'ask:waypoint:next'), one('LAST', 'ask:waypoint:last')]
    case 'aids':
      return [field('channel', p, 'TAC')]
    case 'datalink':
      return [two('ON', 'OFF', 'ask:link', s.link.on ? 0 : 1), field('net', p)]
  }
}

// heads is the faces of the keys round the text screen: five under the glass,
// three at each side.
export function heads(p: Panel): Record<string, Key> {
  return {
    head_1: one('MSG', 'page:messages', p.page === 'messages'), head_2: one('FLT', 'page:flight', p.page === 'flight'), head_3: one('TGT', 'page:target', p.page === 'target'),
    head_left_1: one('UP', 'scroll:1'), head_left_3: one('DOWN', 'scroll:-1'), head_right_3: one('NEW', 'scroll:0'),
  }
}
export const standbys = (p: Panel): Record<string, Key> => ({ standby_left: two('ATT', 'HSI', 'compass', p.compass ? 1 : 0), standby_right: one('1013', 'ask:pressure:1013') })

// written is a number as its field shows it, the point put in.
function written(name: Field, typed: string): string {
  const { point } = FIELDS[name]
  return point && typed.length > point ? `${typed.slice(0, -point)}.${typed.slice(-point)}` : typed
}

// press works one of the glareshield's keys by the name of its joint, and answers
// what it asks of the jet: a mode's name, one of formats.ts's asks, "speed:hold",
// "silent", "transponder", "link", "interrogate", "identify", "swap",
// "pressure:HPA" or "FIELD:VALUE" with the number as it is written, or "" for what
// the panel answers itself.
export function press(p: Panel, s: State, joint: string): string {
  if (joint in SYSTEMS) {
    p.system = joint as System
    const first = entries(p, s).find((key) => key?.act.startsWith('field:'))
    p.field = first ? (first.act.slice(6) as Field) : null
    p.typed = ''
    p.refused = false
    return ''
  }
  if ((MODES as string[]).includes(joint)) return joint
  const pad = /^keypad_(\d|clear|enter|command|swap)$/.exec(joint)
  if (pad) return pad[1] === 'enter' ? entered(p) : pad[1] === 'swap' ? (p.system.startsWith('radio') ? 'swap' : '') : typed(p, s, pad[1])
  const place = /^entry_(\d+)$/.exec(joint)
  const key = place ? entries(p, s)[Number(place[1]) - 1] : { ...heads(p), ...standbys(p) }[joint]
  if (!key) return ''
  const at = key.act.indexOf(':'), act = at < 0 ? key.act : key.act.slice(0, at), rest = at < 0 ? '' : key.act.slice(at + 1)
  if (act === 'ask') return rest
  if (act === 'field') {
    p.field = rest as Field
    p.typed = ''
    p.refused = false
  } else if (act === 'page') {
    p.page = rest as Panel['page']
    p.back = 0
  } else if (act === 'scroll') p.back = rest === '0' ? 0 : Math.max(0, Math.min(rows(p, s).length - 1, p.back + Number(rest)))
  else p.compass = !p.compass
  return ''
}
// typed takes a figure, CLR (the last figure, or all once refused) and CMD, which
// steps on to the system's next field.
function typed(p: Panel, s: State, key: string): string {
  if (key === 'command') {
    const list = entries(p, s).flatMap((k) => (k?.act.startsWith('field:') ? [k.act.slice(6) as Field] : []))
    if (list.length) p.field = list[(list.indexOf(p.field!) + 1) % list.length]
    p.typed = ''
    p.refused = false
  } else if (key === 'clear') {
    p.typed = p.refused ? '' : p.typed.slice(0, -1)
    p.refused = false
  } else if (p.field && !p.refused && p.typed.length < FIELDS[p.field].figures) p.typed += key
  return ''
}
function entered(p: Panel): string {
  if (!p.field || !p.typed) return ''
  const said = written(p.field, p.typed), rule: Entry = FIELDS[p.field]
  p.refused = !rule.allowed(Number(said), p.typed) || (rule.point > 0 && p.typed.length < rule.figures)
  if (p.refused) return ''
  p.typed = ''
  return `${p.field}:${said}`
}

// lit is the named keys that glow: the system chosen and what the autopilot holds.
export const lit = (p: Panel, s: State): string[] => [p.system, ...MODES.filter((mode) => s.modes[mode])]

// ---- the warning panel ----

// CAPTIONS is the panel's places, four across: the warning's name as formats.ts
// has it and the words of this lamp, by which it is found (an engine has its own
// at each side). What stops a flight stands over what only spoils it. The words
// are guessed.
export const CAPTIONS: [string, string][] = [
  ['fire', 'L FIRE'], ['flame', 'L FLAME'], ['flame', 'R FLAME'], ['fire', 'R FIRE'],
  ['hydraulics', 'L HYD'], ['controls', 'FCS'], ['canopy', 'CANOPY'], ['hydraulics', 'R HYD'],
  ['engine', 'L ENG'], ['cabin', 'CABIN'], ['oxygen', 'OXY'], ['engine', 'R ENG'],
  ['electrics', 'L GEN'], ['fuel', 'FUEL LO'], ['leak', 'F LEAK'], ['electrics', 'R GEN'],
  ['gear', 'GEAR'], ['brakes', 'BRAKES'], ['steering', 'NWS'], ['hook', 'HOOK'],
  ['radar', 'RADAR'], ['infrared', 'IRST'], ['defences', 'DASS'], ['link', 'MIDS'],
  ['navigation', 'NAV'], ['airbrake', 'A/BRAKE'], ['ice', 'ICE'], ['pitot', 'PROBE'],
]
const ACROSS = 4, DOWN = 9
// panel is what stands lit where: a warning with a place of its own there, any
// other in the two rows left at the foot, the worst first.
export function panel(s: Pick<Whole, 'warnings'>): (Whole['warnings'][number] | null)[] {
  const out: ReturnType<typeof panel> = Array.from({ length: ACROSS * DOWN }, () => null)
  let free = CAPTIONS.length
  for (const level of ['warning', 'caution', 'advisory'])
    for (const w of s.warnings.filter((v) => v.level === level)) {
      const own = CAPTIONS.findIndex(([, words]) => words === w.words)
      if (own >= 0) out[own] ??= w
      else if (free < out.length) out[free++] = w
    }
  return out
}

// ---- drawing ----

const AMBER = '#ffb21a', LIT = '#e8ff8a', TEXT = '#5cff6a', PALE = '#dfe9f2'
const whole = (v: number) => String(Math.round(v) + 0)
const digits = (v: number, width: number) => String(v).padStart(width, '0')

// rows is the text screen's lines, all of them.
function rows(p: Panel, s: State): string[] {
  if (p.page === 'messages') return s.messages
  if (p.page === 'flight') return s.flight
  const t = s.contacts.find((c) => c.chosen === 1)
  if (!t) return ['NO TARGET']
  const off = Math.atan2(t.east, t.north) - s.variation, far = Math.hypot(t.north, t.east) / 1852
  const said = far.toFixed(1) // i18n-format-ok: the jet's own display
  return [`TARGET ${t.letter}`, `BRG ${digits(((Math.round(off / D) % 360) + 360) % 360, 3)}`, t.ranged ? `RNG ${said}` : 'NO RANGE', `HT ${whole((t.altitude * FEET) / 100) + '00'}`, `SPD ${whole(t.speed * KNOTS)}`]
}

// cells writes one line under another, each as large as the window lets it.
function cells(c: Context, name: Screen, list: string[], colour: string): void {
  const [w, h] = SCREENS[name], long = Math.max(...list.map((v) => v.length), 2)
  const size = Math.min((h / list.length) * 0.72, (w * 0.9) / long / 0.66)
  list.forEach((said, i) => text(c, said, w / 2, (h * (i + 0.5)) / list.length, size, colour, 'center'))
}

function engine(c: Context, name: 'engine_left' | 'engine_right', share: number): void {
  const [w, h] = SCREENS[name], x = w / 2, y = h / 2
  c.fillStyle = '#2b3a49'
  c.fillRect(0, 0, w, h)
  text(c, whole(Math.max(0, share) * 100), x, y - 14, 96, PALE, 'center')
  c.beginPath()
  c.arc(x, y, w * 0.41, (150 - 120 * Math.max(0, Math.min(1, share / 1.05))) * D, 150 * D)
  c.strokeStyle = PALE
  c.lineWidth = 22
  c.stroke()
}

// standby is the ball or the compass, height at the right and speed at the left.
function standby(c: Context, p: Panel, s: State): void {
  const [w, h] = SCREENS.standby, x = w / 2, y = h * 0.45, r = 186
  if (p.compass) {
    c.save()
    c.translate(x, y)
    c.rotate(-(s.heading - s.variation))
    for (let i = 0; i < 36; i++) {
      const a = i * 10 * D, long = i % 3 ? 14 : 26
      lines(c, [[r * Math.sin(a), -r * Math.cos(a)], [(r - long) * Math.sin(a), -(r - long) * Math.cos(a)]], C.cyan, 4)
    }
    c.restore()
    for (let i = 0; i < 12; i++) {
      const a = i * 30 * D - (s.heading - s.variation), said = { 0: 'N', 3: 'E', 6: 'S', 9: 'W' }[i] ?? String(i * 3)
      text(c, said, x + (r - 52) * Math.sin(a), y - (r - 52) * Math.cos(a), 40, C.cyan, 'center')
    }
    c.beginPath()
    c.arc(x, y, r, 0, Math.PI * 2)
    c.strokeStyle = C.cyan
    c.lineWidth = 5
    c.stroke()
    lines(c, [[x, y - 46], [x, y + 50]], C.white, 6)
    lines(c, [[x - 44, y + 4], [x + 44, y + 4]], C.white, 6)
  } else {
    c.save()
    c.beginPath()
    c.arc(x, y, r, 0, Math.PI * 2)
    c.clip()
    c.translate(x, y)
    c.rotate(-s.roll)
    const scale = r / (32 * D), level = s.pitch * scale // 32 degrees from the middle to the rim
    c.fillStyle = C.sky
    c.fillRect(-r * 1.5, -r * 1.5, r * 3, r * 3)
    c.fillStyle = C.ground
    c.fillRect(-r * 1.5, Math.max(-r * 1.5, Math.min(r * 1.5, level)), r * 3, r * 3)
    if (Math.abs(level) < r * 1.5) lines(c, [[-r * 1.5, level], [r * 1.5, level]], C.white, 5)
    for (let up = -90; up <= 90; up += 10) {
      const at = level - up * D * scale
      if (up === 0 || Math.abs(at) > r) continue
      const half = up % 30 ? 34 : 62
      lines(c, [[-half, at], [half, at]], C.white, 4)
      if (up % 30 === 0) text(c, String(Math.abs(up)), half + 34, at, 30, C.white, 'center')
    }
    c.restore()
    for (let i = -6; i <= 6; i++) {
      const a = i * 30 * D
      lines(c, [[x + r * Math.sin(a), y - r * Math.cos(a)], [x + (r + 20) * Math.sin(a), y - (r + 20) * Math.cos(a)]], C.white, 5)
    }
    const a = -s.roll
    lines(c, [[x + (r - 2) * Math.sin(a), y - (r - 2) * Math.cos(a)], [x + (r - 30) * Math.sin(a - 0.09), y - (r - 30) * Math.cos(a - 0.09)], [x + (r - 30) * Math.sin(a + 0.09), y - (r - 30) * Math.cos(a + 0.09)]], C.white, 5, true)
    lines(c, [[x - 96, y], [x - 34, y], [x, y + 28], [x + 34, y], [x + 96, y]], '#ffe14a', 9)
    // the slip, a bar under the ball's own mark
    const slip = Math.max(-60, Math.min(60, (s.slip / D) * 8))
    c.fillStyle = C.white
    c.fillRect(x + slip - 16, y + r + 10, 32, 12)
  }
  text(c, `${digits(((Math.round((s.heading - s.variation) / D) % 360) + 360) % 360, 3)}`, x, 22, 38, C.white, 'center')
  const foot = h - 40
  for (const [said, at, wide] of [[whole(s.airspeed * KNOTS), 74, 128], [whole((s.altitude * FEET) / 10) + '0', w - 90, 164]] as const) {
    box(c, at - wide / 2, foot - 28, wide, 56, '#ffe14a', 4)
    text(c, said, at, foot + 1, 44, C.white, 'center')
  }
  text(c, whole(s.pressure), x - 6, foot + 1, 34, C.cyan, 'center')
}

// draw puts one of the screens on its canvas, as large as SCREENS has it.
export function draw(c: Context, name: Screen, p: Panel, s: State): void {
  const [w, h] = SCREENS[name]
  c.setLineDash([])
  c.fillStyle = '#060807'
  c.fillRect(0, 0, w, h)
  const fuel = s.fuel, total = fuel.forward + fuel.rear + fuel.wings[0] + fuel.wings[1] + fuel.outside[0] + fuel.outside[1]
  switch (name) {
    case 'warnings': {
      const wide = w / ACROSS, high = h / DOWN
      panel(s).forEach((lamp, i) => {
        const x = (i % ACROSS) * wide + 6, y = Math.floor(i / ACROSS) * high + 6, said = lamp?.words ?? CAPTIONS[i]?.[1]
        if (!lamp) {
          box(c, x, y, wide - 12, high - 12, '#1d2020', 3)
          if (said) text(c, said, x + wide / 2 - 6, y + high / 2 - 5, 34, '#242828', 'center')
          return
        }
        c.fillStyle = lamp.level === 'warning' ? C.red : lamp.level === 'caution' ? AMBER : C.green
        c.fillRect(x, y, wide - 12, high - 12)
        text(c, said!, x + wide / 2 - 6, y + high / 2 - 5, Math.min(40, (wide - 30) / Math.max(1, said!.length) / 0.66), lamp.level === 'warning' ? C.white : C.dark, 'center')
      })
      return
    }
    case 'standby':
      return standby(c, p, s)
    case 'engine_left':
      return engine(c, name, s.engines[0].fan)
    case 'engine_right':
      return engine(c, name, s.engines[1].fan)
    case 'head_screen': {
      c.fillStyle = '#06200c'
      c.fillRect(0, 0, w, h)
      const all = rows(p, s), last = Math.max(0, all.length - (p.page === 'messages' ? p.back : 0)), first = p.page === 'messages' ? Math.max(0, last - 6) : p.back
      all.slice(first, p.page === 'messages' ? last : first + 6).forEach((said, i) => text(c, said.toUpperCase().slice(0, 21), 24, 42 + i * 68, 48, TEXT))
      if (first > 0) text(c, '+', w - 40, 42, 48, TEXT)
      return
    }
    case 'keypad': {
      c.fillStyle = '#06200c'
      c.fillRect(0, 0, w, h)
      text(c, SYSTEMS[p.system], 20, 44, 50, TEXT)
      if (!p.field) return
      const { words, unit, figures } = FIELDS[p.field] as Entry
      text(c, words, w - 20, 44, 50, TEXT, 'right')
      text(c, p.typed ? written(p.field, p.typed) : (s.entered[p.field] ?? '-'.repeat(figures)), 20, 138, 84, TEXT)
      if (unit) text(c, unit, w - 20, 146, 50, TEXT, 'right')
      if (p.refused) text(c, 'NOT VALID', 20, 228, 50, TEXT)
      else if (p.typed) text(c, 'ENT', w - 20, 228, 50, TEXT, 'right')
      return
    }
    case 'radio_one':
    case 'radio_two': {
      const radio = s.radios[name === 'radio_one' ? 0 : 1]
      if (!radio) return
      text(c, radio.name.slice(0, 7), 14, 32, 40, LIT)
      text(c, radio.words.slice(0, 7), 14, 84, 56, LIT)
      box(c, w - 62, 24, 50, 72, LIT, 4) // the channel, M while it stands on a frequency set by hand
      text(c, 'M', w - 37, 61, 48, LIT, 'center')
      return
    }
    // the three small windows, in tens of kilograms: three figures each
    case 'fuel_forward':
      return cells(c, name, [digits(Math.round((fuel.forward + fuel.wings[0] / 2 + fuel.wings[1] / 2) / 10), 3)], PALE)
    case 'fuel_rear':
      return cells(c, name, [digits(Math.round((fuel.rear + fuel.wings[0] / 2 + fuel.wings[1] / 2) / 10), 3)], PALE)
    case 'fuel_total':
      return cells(c, name, [digits(Math.round(total / 10), 3)], PALE)
    case 'low_height':
      return cells(c, name, [digits(Math.round((s.low * FEET) / 10) * 10, 4)], '#ff9a32')
    case 'pressure':
      return cells(c, name, [whole(s.pressure)], LIT)
    case 'warning_page': {
      const serious = s.warnings.filter((v) => v.level !== 'advisory').length
      return cells(c, name, serious ? [digits(serious, 2)] : ['--'], LIT)
    }
    case 'tactical_channel':
      return cells(c, name, [s.channel || '---'], LIT)
    case 'datalink_net':
      return cells(c, name, s.link.on ? s.link.nets : ['---', '---', '---'], LIT)
    case 'datalink_mode':
      return cells(c, name, s.link.on ? s.link.modes : ['-', '-'], LIT)
    case 'interrogator_mode':
      return cells(c, name, [s.codes.interrogator.mode], LIT)
    case 'interrogator_code':
      return cells(c, name, [s.codes.interrogator.code], LIT)
    case 'interrogator_number':
      return cells(c, name, [s.codes.interrogator.number], LIT)
    case 'transponder_mode':
      return cells(c, name, [s.answering ? s.codes.transponder.mode : '-'], LIT)
    case 'transponder_code':
      return cells(c, name, [s.answering ? s.codes.transponder.code : '--'], LIT)
    case 'transponder_number':
      return cells(c, name, [s.answering ? s.codes.transponder.number : '----'], LIT)
  }
}

// attention is the lamps either side of the head-up display: red while a warning
// or caution has not been seen, by its own words, so that the right engine's fire is
// news after the left one's; green while nothing is wrong.
export const attention = (s: Pick<Whole, 'warnings'>, seen: ReadonlySet<string>): { red: boolean; green: boolean } => {
  const wrong = s.warnings.filter((w) => w.level !== 'advisory')
  return { red: wrong.some((w) => !seen.has(w.words)), green: wrong.length === 0 }
}
