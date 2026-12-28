// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the units fitted together know in common, as one plain value: where the aircraft
// is, the one flight plan, the radios and what they hear, the transponder, the
// altimeter's setting, the bugs, the traffic and the ground about. The flight plan is the
// navigator's and only it edits it; the flight display shows it. Each unit keeps the rest
// of its state to itself and reads this, never another unit's.
// Bearings are true but for the bugs' and the courses', which are magnetic as they are set.
// Design: claude/plans/air-h125.md, The displays at work.

import type { Place } from '../earth'
import { type Heard as Received, marker, receive } from '../garmin/beacon'
import { type Airport, type Database } from '../garmin/database'
import * as guide from '../garmin/guidance'
import { signed, turned } from '../garmin/path'
import { fresh as empty, type Plan } from '../garmin/plan'
import { type Alert, type Limits, look, type Relief, type Watch, watch } from '../garmin/terrain'
import { type Contact, scan, sighting, type Watch as Hearing } from '../garmin/traffic'
import { type Band, EMERGENCY, type Spacing, turned as tuned, typed } from './channel'
import type { Flight, Profile } from './flight'
import { clamp, D, FOOT, INCH, KNOT, MILE } from './paint'

export interface World {
  database: Database | null
  relief: Relief | null
  variation: (place: Place) => number // east positive
}
// COM 1 and NAV 1 are the navigator's radios; COM 2 is the second radio's, and NAV 2 where it has one.
export type Set = 'com1' | 'com2' | 'nav1' | 'nav2'
export const SETS: readonly Set[] = ['com1', 'com2', 'nav1', 'nav2']
export const band = (set: Set): Band => (set === 'com1' || set === 'com2' ? 'com' : 'nav')
export interface Tuner { active: number; standby: number }
export interface Station { band: Band; frequency: number; name: string }
export interface Radio {
  tuned: Record<Set, Tuner>
  volume: Record<Set, number> // shares
  squelch: Record<'com1' | 'com2', boolean> // automatic
  morse: Record<'nav1' | 'nav2', boolean> // a station's own letters are heard
  spacing: Spacing
  recent: Station[] // the last tuned first
  own: Station[] // the pilot's
}
export interface Transponder {
  code: string // four figures 0 to 7
  mode: 'standby' | 'on' | 'altitude'
  identified: number // when IDENT was last pressed
  flight: string // its flight ID
  out: boolean // ADS-B Out
}
export type Source = 'gps' | 'nav1' | 'nav2'
export interface Bugs { heading: number; altitude: number | null; airspeed: number | null; climb: number | null } // m, m/s, m/s
// Message is something a unit has to tell the pilot: it stands while its condition does, and is new until it is read.
export type From = 'navigator' | 'display' | 'standby' | 'radio' | 'audio'
export interface Message { from: From; name: string; title: string; words: string; since: number; read: boolean }
// Sound is something to say, a tone, or words to be said no more: whatever is still to come that begins with them.
export type Sound = { say: string } | { ring: 'altitude' | 'minimums' | 'message' | 'click' | 'timer' | 'pass' | 'fail' } | { hush: string }
export interface Suite {
  profile: Profile
  callsign: string
  time: number // s since the units were powered
  flight: Flight
  altitude: number // as the altimeter shows it
  variation: number
  navigator: guide.Navigator
  source: Source // what the course needle shows
  course: Record<'nav1' | 'nav2', number>
  bugs: Bugs
  baro: { pressure: number; standard: boolean }
  minimum: { kind: 'off' | 'altitude' | 'height'; altitude: number; stage: 'waiting' | 'armed' | 'called' }
  radio: Radio
  transponder: Transponder
  heard: { nav1: Received | null; nav2: Received | null; marker: 'O' | 'M' | 'I' | null; time: number }
  hearing: Hearing
  contacts: Contact[]
  receiving: boolean // the traffic receiver is not in standby
  scene: boolean // its on-scene mode, for helicopters working close together
  lookout: Watch
  terrain: { inhibited: boolean; reduced: boolean; calls: number[]; tested: number } // calls: the heights spoken, ft; tested: when a test was begun
  alerts: Alert[]
  danger: { places: Place[]; level: 'warning' | 'caution' } | null
  shouted: number // when a warning was last said
  low: number | null // the height by the radar altimeter that the calls were last made on
  messages: Message[]
  sounds: Sound[] // to be heard since the caller last took them
  looked: number
}

// A helicopter turns a planned corner more gently than an aeroplane of its speed: a guess. The scale widens and narrows 30 and 31 NM out (2-87).
const UNIT: guide.Unit = { leave: 30 * MILE, arrive: 31 * MILE, bank: 20 * D, rate: 3 * D, descent: 3 * D, width: null }
export const VFR = '1200' // set when it is fitted: the United States', where Midway lies
export const IDENT = 18 // s (2-78)

export function begin(profile: Profile, flight: Flight, callsign: string, w: World, plan: Plan = empty()): Suite {
  const variation = w.variation(flight.place), heading = Math.round(turned(flight.heading - variation) / D) * D
  return {
    profile, callsign, time: 0, flight, altitude: flight.pressure - height(flight.setting), variation, navigator: guide.navigator(UNIT, plan), source: 'gps', course: { nav1: heading, nav2: heading },
    bugs: { heading, altitude: null, airspeed: null, climb: null }, baro: { pressure: Math.round((flight.setting / INCH) * 100) * (INCH / 100), standard: false }, minimum: { kind: 'off', altitude: 200 * FOOT, stage: 'waiting' },
    radio: {
      tuned: { com1: { active: 122800000, standby: EMERGENCY }, com2: { active: EMERGENCY, standby: 122800000 }, nav1: { active: 110000000, standby: 108000000 }, nav2: { active: 110000000, standby: 108000000 } },
      volume: { com1: 0.6, com2: 0.6, nav1: 0.5, nav2: 0.5 }, squelch: { com1: true, com2: true }, morse: { nav1: false, nav2: false }, spacing: 25000, recent: [], own: [],
    },
    transponder: { code: VFR, mode: 'altitude', identified: -Infinity, flight: callsign.replace(/[^A-Z0-9]/g, '').slice(0, 8), out: true },
    heard: { nav1: null, nav2: null, marker: null, time: -Infinity }, hearing: new Map(), contacts: [], receiving: true, scene: false,
    lookout: watch(), terrain: { inhibited: false, reduced: false, calls: [...CALLS], tested: -Infinity }, alerts: [], danger: null, shouted: -Infinity, low: null, messages: [], sounds: [], looked: -Infinity,
  }
}

// ---- what is read ----

export const STANDARD = 101325
// height is how far a pressure lies above the standard sea level's, by the standard atmosphere.
export const height = (pascals: number): number => 44330.77 * (1 - (pascals / STANDARD) ** 0.190263)
export const setting = (s: Suite): number => (s.baro.standard ? STANDARD : s.baro.pressure)
export const magnetic = (s: Suite, bearing: number): number => turned(bearing - s.variation)
export const here = (s: Suite): guide.Here => ({ place: { ...s.flight.place, altitude: s.altitude }, track: s.flight.track, speed: s.flight.speed, climb: s.flight.climb, remote: false })
export const reading = (s: Suite): guide.Reading | null => guide.read(s.navigator, here(s))
export const identifying = (s: Suite): boolean => s.time - s.transponder.identified < IDENT
export const replying = (s: Suite): boolean => s.transponder.mode !== 'standby' && Math.floor(s.time * 0.7) % 4 === 0 // the R that lights as it answers
// Needle is what the course needle shows of the source chosen.
export interface Needle {
  source: Source
  name: string // the station's or the leg's
  course: number // magnetic
  across: number | null // right of it, in shares of full scale; null with nothing received
  from: boolean
  distance: number | null
  phase: string // the scale's name: ENR, TERM, LNAV ...
  localiser: boolean
}
const PHASE: Record<guide.Phase, string> = { departure: 'DPRT', terminal: 'TERM', enroute: 'ENR', oceanic: 'OCN', approach: 'LNAV', missed: 'MAPR' }
export function needle(s: Suite, source: Source = s.source): Needle {
  if (source === 'gps') {
    const r = reading(s), guidance = s.navigator.plan.approach?.guidance
    return { source, name: r?.leg.name ?? '', course: r ? magnetic(s, r.course) : s.bugs.heading, across: r ? clamp(r.across / r.scale, -1.25, 1.25) : null, from: r?.from ?? false, distance: r?.distance ?? null, phase: !r ? '' : r.phase === 'approach' && guidance === 'visual' ? 'VISUAL' : PHASE[r.phase], localiser: false }
  }
  const h = s.heard[source], own = h?.course === null || h?.course === undefined ? s.course[source] : turned(h.course - h.variation)
  if (!h) return { source, name: '', course: own, across: null, from: false, distance: null, phase: '', localiser: false }
  const inbound = turned(h.radial + Math.PI - h.variation), off = signed(inbound - own), from = h.kind === 'VOR' && Math.abs(off) > Math.PI / 2
  const angle = from ? signed(h.radial - h.variation - own) : -off
  return { source, name: h.identifier, course: own, across: clamp(angle / (h.kind === 'LOC' ? 2.5 * D : 10 * D), -1.25, 1.25), from, distance: h.ranging ? h.distance : null, phase: h.kind, localiser: h.kind === 'LOC' }
}
// Slope is the path down beside the altitude tape: a glideslope received, or the one the navigator reckons to the runway.
export interface Slope { kind: 'GS' | 'GP'; deviation: number } // above it, in shares of full scale
export function slope(s: Suite): Slope | null {
  if (s.source !== 'gps') {
    const h = s.heard[s.source]
    return h?.slope ? { kind: 'GS', deviation: clamp(h.slope.deviation, -1.25, 1.25) } : null
  }
  const plan = s.navigator.plan, end = final(plan)
  if (!end || s.navigator.phase !== 'approach') return null
  const g = guide.glide(end.place, end.crossing, end.slope, here(s).place, end.published)
  return { kind: 'GP', deviation: clamp(g.deviation / g.scale, -1.25, 1.25) }
}
// final is the runway end an approach leads to.
export function final(plan: Plan): { place: Place; bearing: number; name: string; crossing: number; slope: number; published: boolean } | null {
  const approach = plan.approach, airport = plan.destination
  if (!approach || !airport) return null
  const end = airport.runways.flatMap((r) => r.ends).find((e) => e.name === approach.runway)
  if (!end) return null
  const leg = approach.legs.find((l) => l.angle)
  return { place: end.place, bearing: end.bearing, name: end.name, crossing: 50 * FOOT, slope: leg?.angle ?? 3 * D, published: !!leg?.angle }
}
export const airports = (s: Suite, w: World, radius: number): Airport[] => (w.database?.within(s.flight.place, radius, ['airport', 'heliport']) ?? []).map((x) => x.record as Airport)

// ---- what is set ----

export const say = (s: Suite, words: string): void => { s.sounds.push({ say: words }) }
export const hush = (s: Suite, words: string): void => { s.sounds = [...s.sounds.filter((x) => !('say' in x && x.say.startsWith(words))), { hush: words }] }
export const ring = (s: Suite, tone: Extract<Sound, { ring: string }>['ring']): void => { s.sounds.push({ ring: tone }) }
const bounded = (pressure: number) => clamp(pressure, 28 * INCH, 31 * INCH)
export function press(s: Suite, clicks: number, unit: 'inches' | 'hectopascals'): void { // the altimeter's setting, a click at a time from the figure shown
  const size = unit === 'inches' ? INCH / 100 : 100
  s.baro = { standard: false, pressure: bounded((Math.round(setting(s) / size) + clicks) * size) }
}
export const set = (s: Suite, pascals: number): void => { s.baro = { standard: false, pressure: bounded(pascals) } }
export const heading = (s: Suite, clicks: number): void => { s.bugs.heading = turned((Math.round(s.bugs.heading / D) + clicks) * D) }
export const turn = (s: Suite, source: 'nav1' | 'nav2', clicks: number): void => { s.course[source] = turned((Math.round(s.course[source] / D) + clicks) * D) }

export function step(s: Suite, f: Flight, w: World, dt: number): void {
  const before = s.altitude
  s.time += dt
  s.flight = f
  s.variation = w.variation(f.place)
  s.altitude = f.pressure - height(setting(s))
  guide.step(s.navigator, here(s))
  if (s.time - s.heard.time > 0.5) receiving(s, w)
  if (s.time - s.looked > 0.5) { s.looked = s.time; about(s, w) }
  chosen(s, before)
}

// ---- the radios ----

const remember = (r: Radio, station: Station): void => { r.recent = [station, ...r.recent.filter((x) => x.frequency !== station.frequency)].slice(0, 20) }
export function dial(s: Suite, which: Set, ring_: 'large' | 'small', clicks: number): void { // a knob on the standby frequency
  const t = s.radio.tuned[which]
  t.standby = tuned(band(which), t.standby, s.radio.spacing, ring_, clicks)
}
export function tune(s: Suite, which: Set, where: 'active' | 'standby', frequency: number, name = ''): void {
  s.radio.tuned[which][where] = frequency
  remember(s.radio, { band: band(which), frequency, name })
}
export function swap(s: Suite, which: Set): void {
  const t = s.radio.tuned[which]
  s.radio.tuned[which] = { active: t.standby, standby: t.active }
  remember(s.radio, { band: band(which), frequency: t.standby, name: '' })
}
export function enter(s: Suite, which: Set, where: 'active' | 'standby', figures: string): boolean {
  const frequency = typed(band(which), figures, s.radio.spacing)
  if (frequency === null) return false
  tune(s, which, where, frequency)
  return true
}
export function squawk(s: Suite, code: string): boolean {
  if (!/^[0-7]{4}$/.test(code)) return false
  s.transponder.code = code
  return true
}
export const identify = (s: Suite): void => { if (s.transponder.mode !== 'standby') s.transponder.identified = s.time }
// named is whose frequency it is: the nearest field or beacon that has it, or the pilot's own name for it. More than one use there is marked with a plus.
export function lookup(s: Suite, w: World, which: Band, frequency: number): { name: string; use: string } | null {
  const same = (megahertz: number) => Math.abs(Math.round(megahertz * 1e6) - frequency) < 6000
  if (which === 'com')
    for (const a of airports(s, w, 60 * MILE)) {
      const uses = a.frequencies.filter((x) => same(x.value))
      if (uses.length) return { name: a.identifier, use: `${uses[0].use}${uses.length > 1 ? '+' : ''}` }
    }
  else {
    const h = receive(frequency, w.database, s.flight.place)
    if (h) return { name: h.identifier, use: h.kind }
  }
  const own = s.radio.own.find((x) => x.band === which && x.frequency === frequency)
  return own ? { name: own.name, use: 'USER' } : null
}
function receiving(s: Suite, w: World): void {
  const at = s.flight.place, hear = (which: 'nav1' | 'nav2') => receive(s.radio.tuned[which].active, w.database, at)
  s.heard = { nav1: hear('nav1'), nav2: hear('nav2'), marker: null, time: s.time }
  const h = s.heard.nav1?.kind === 'LOC' ? s.heard.nav1 : s.heard.nav2?.kind === 'LOC' ? s.heard.nav2 : null
  s.heard.marker = marker(h, h ? (airports(s, w, 25 * MILE).find((a) => h.identifier.startsWith(a.identifier)) ?? null) : null, at, false)
}

// ---- messages ----

// tell raises a message while something is so, and takes it away once it is not.
export function tell(s: Suite, from: From, name: string, so: boolean, title: string, words = ''): void {
  const at = s.messages.findIndex((m) => m.from === from && m.name === name)
  if (!so) { if (at >= 0) s.messages.splice(at, 1); return }
  if (at >= 0) { s.messages[at].title = title; s.messages[at].words = words; return }
  s.messages.unshift({ from, name, title, words, since: s.time, read: false })
}
export const messages = (s: Suite, from: From): Message[] => s.messages.filter((m) => m.from === from)
export const unread = (s: Suite, from: From): boolean => s.messages.some((m) => m.from === from && !m.read)
export const read = (s: Suite, from: From): void => { for (const m of s.messages) if (m.from === from) m.read = true }

// ---- the traffic and the ground about ----

// The receiver's alerts leave the crew 20 to 40 s (5-97). How near counts, and the guard round the aircraft, are a guess after RTCA DO-317B's.
const CLOSE = { time: 30, height: 600 * FOOT, range: 0.3 * MILE, silent: { time: 20, range: 0.2 * MILE } }
// On scene it warns only of what comes within 3 s, 200 ft and 1,000 ft (TXi guide, 7-18).
const SCENE = { time: 3, height: 200 * FOOT, range: 1000 * FOOT, silent: null }
const HOURS = ['twelve', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven', 'twelve']
export const CALLS = [500, 400, 300, 200, 100, 50, 40, 30, 20, 10] // ft that may be called, by the radar altimeter, each chosen by the pilot (5-146)
const SPOKEN: Record<number, string> = { 500: 'Five hundred', 400: 'Four hundred', 300: 'Three hundred', 200: 'Two hundred', 100: 'One hundred', 50: 'Fifty', 40: 'Forty', 30: 'Thirty', 20: 'Twenty', 10: 'Ten' }
// HTerrain looks ahead 30 s for a caution and 15 for a warning, and in reduced protection 10 for a warning alone; it is quiet below 30 kt (5-146, 5-147).
// The guide gives no clearances: 150 ft of ground well away from a field and 75 near one, half that reduced, are a guess.
const clear = (feet: number): Limits['clearance'] => [[0, 0], [0.5 * MILE, 0], [1.5 * MILE, (feet / 2) * FOOT], [5 * MILE, feet * FOOT]]
const ground = (reduced: boolean): Limits => ({
  look: reduced ? { caution: 10, warning: 10 } : { caution: 30, warning: 15 }, near: 1, delay: { caution: 2, warning: 1 }, width: { least: 40, spread: 0.04 }, clearance: clear(reduced ? 75 : 150), cautions: !reduced,
  quiet: { height: 125 * FOOT, distance: 0.5 * MILE }, slow: 30 * KNOT, descent: null, premature: null, sink: null, calls: [], datum: 0,
})
export const HAZARD = { normal: ground(false), reduced: ground(true) }
export const TEST = 5 // s its self-test takes
// tells is what an alert of the ground puts on the displays, in the window that comes up, and what is said (5-149).
export function tells(a: Alert): { tag: string; window: string; words: string } {
  const what = `${a.threat[0].toUpperCase()}${a.threat.slice(1)}`, level = a.level === 'warning' ? 'Warning' : 'Caution', twice = a.level === 'warning'
  const words = a.threat === 'wire' ? (twice ? 'Wire ahead, pull up. Wire ahead, pull up' : 'Wire ahead') : `${level}, ${a.threat}, ${a.threat}`
  return { tag: a.threat.toUpperCase(), window: `${level} - ${what}`, words }
}
// awareness is the state of the terrain system, as its annunciator shows it.
export function awareness(s: Suite, w: World): 'TER N/A' | 'TER TEST' | 'TER INHB' | 'RP MODE' | null {
  if (!w.relief) return 'TER N/A'
  if (s.time - s.terrain.tested < TEST) return 'TER TEST'
  if (s.terrain.inhibited || (!s.flight.grounded && s.flight.speed < 30 * KNOT)) return 'TER INHB'
  return s.terrain.reduced ? 'RP MODE' : null
}
function about(s: Suite, w: World): void {
  const f = s.flight, own = { place: f.place, track: f.track, heading: f.heading, speed: f.speed, climb: f.climb }
  const before = new Set(s.contacts.filter((c) => c.level === 'advisory').map((c) => c.identifier))
  s.contacts = s.receiving ? scan(s.hearing, own, f.others, { rule: s.scene ? SCENE : CLOSE, near: { range: 6 * MILE, height: 1200 * FOOT }, reach: { range: 40 * MILE, height: 9900 * FOOT }, most: 60 }, s.time) : []
  if (f.grounded) s.contacts = s.contacts.map((c) => (c.level === 'advisory' ? { ...c, level: 'near' } : c)) // no alert on the ground
  for (const c of s.contacts) {
    if (c.level !== 'advisory' || before.has(c.identifier)) continue
    // about a field, low and slow, the word alone (GTX 345 guide, 4.2)
    if (f.height !== null && f.height < 200 * FOOT && f.speed < 60 * KNOT) { say(s, 'Traffic'); continue }
    const at = sighting(c), high = at.height === null ? 'altitude not available' : at.height === 'same' ? 'same altitude' : at.height
    say(s, `Traffic, ${HOURS[at.clock]} o'clock, ${high}, ${at.miles === 0 ? 'less than one mile' : at.miles > 10 ? 'more than ten miles' : at.miles === 1 ? 'one mile' : `${HOURS[at.miles]} miles`}`)
  }
  const state = awareness(s, w)
  if (!w.relief || state === 'TER N/A' || state === 'TER TEST') { s.alerts = []; s.danger = null; return }
  const out = look(s.lookout, s.terrain.reduced ? HAZARD.reduced : HAZARD.normal, w.relief, { place: f.place, track: f.track, speed: f.speed, climb: f.climb, turn: f.turn }, airports(s, w, 15 * MILE), null, w.database?.obstacles(f.place, 10 * MILE) ?? [], w.database?.lines(f.place, 10 * MILE) ?? [], state === 'TER INHB')
  const last = s.alerts[0]
  s.alerts = f.grounded ? [] : out.alerts
  const worst = s.alerts[0]
  if (worst && (!last || last.threat !== worst.threat || last.level !== worst.level || (worst.level === 'warning' && s.time - s.shouted > 3))) {
    say(s, tells(worst).words)
    s.shouted = s.time
  }
  s.danger = worst && out.danger.length ? { places: out.danger, level: worst.level === 'warning' ? 'warning' : 'caution' } : null
}

// ---- heights called ----

const ARMS = 150 * FOOT // over the minimum before it is called, and called again (3-45)
function chosen(s: Suite, before: number): void {
  const f = s.flight, a = s.bugs.altitude, m = s.minimum
  if (a !== null) { // a thousand feet before it, and as it is met
    const was = Math.abs(before - a), now = Math.abs(s.altitude - a)
    if ((was > 1000 * FOOT && now <= 1000 * FOOT) || (was > 200 * FOOT && now <= 200 * FOOT)) ring(s, 'altitude')
  }
  if (m.kind === 'off') m.stage = 'waiting'
  else {
    const over = m.kind === 'altitude' ? s.altitude - m.altitude : f.height === null ? Infinity : f.height - m.altitude
    if (f.grounded) m.stage = 'waiting'
    else if (m.stage === 'waiting') { if (over > ARMS) m.stage = 'armed' }
    else if (m.stage === 'armed') { if (over <= 0) { m.stage = 'called'; say(s, 'Minimums, minimums') } }
    else if (over > ARMS) m.stage = 'armed'
  }
  // on the way down, each height passed; one passed in the same frame as a lower one goes unsaid
  const passed = s.low !== null && f.height !== null && !f.grounded ? CALLS.filter((h) => s.terrain.calls.includes(h) && s.low! > h * FOOT && f.height! <= h * FOOT) : []
  if (passed.length) say(s, SPOKEN[passed[passed.length - 1]])
  // each is said again only once it has been climbed well past
  s.low = f.height === null ? null : s.low === null || f.height < s.low ? f.height : f.height > s.low * 1.15 + 3 ? f.height : s.low
}
