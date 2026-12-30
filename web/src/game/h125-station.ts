// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The H125's cockpit in use (claude/plans/air-h125.md, The displays at work): what
// each control does, what each display shows, which lamps are lit, what is heard, and
// what the panel's switches ask of the engine and the hydraulics.
import type { Points } from './cockpit'
import type { Place } from './earth'
import { apart, Database } from './garmin/database'
import { read } from './garmin/records'
import { LEVELS, Relief } from './garmin/terrain'
import { cut } from './garmin/voice'
import { fresh as engine, KEYS, lower, press as key, step as watch, TALL, upper, WIDE, type Kept, type Reading } from './h125-engine'
import { GAUGE, gauge, GLASS, RATED, RED, warnings, type Window } from './h125-panel'
import { H125 } from './h125-profile'
import * as hud from './h125-hud'
import * as systems from './h125-systems'
import { field, rest, settled as card, swing, variation, year, type Card } from './magnetic'
import { worn } from './registration'
import { kit } from './retrofit/chart'
import type { Make } from './garmin/map'
import { swap, type Sound } from './retrofit/suite'
import * as whole from './retrofit/whole'
import type { Alarm, Cabin } from './rotorcraft'
import type { Cockpit, Face, Flight, Game, Hands, Language, Station, Wire } from './station'

const D = Math.PI / 180
const clamp = (x: number, low = 0, high = 1): number => Math.min(high, Math.max(low, x))
const SIDES = ['', '_left'] as const // the starboard seat's controls, and the port one's

// Clip is a recording to come, and the words it is part of.
export interface Clip { clip: string; of: string }
// Own is what the cockpit keeps: where its controls stand, its systems, its displays.
export interface Own {
  switches: Record<string, number>
  sprung: Record<string, { rest: number; left: number }> // those put where they do not stay, and how long until each goes back, s
  systems: systems.Systems | null
  given: systems.Given | null
  engine: Kept
  reading: Reading | null
  lit: ReadonlySet<Window>
  units: whole.Whole | null
  lamps: { cockpit: boolean; cabin: boolean } // the ceiling's, by their buttons
  mode: 0 | 1 // what the cockpit's lights shine: white, or dim and green
  compass: { card: Card; reading: number } | null
  speech: { clips: Clip[]; free: number } // recordings to come, and when the one playing ends
  gong: number // when it was last struck
  muted: boolean // the radar altimeter's height calls below 100 ft
  clock: number // s since the pilot sat down
}

// kept is every control that stays where it is put, standing where the points file rests it.
export function kept(points: Points): Own {
  const switches: Record<string, number> = {}
  for (const joint of Object.values(points.joints)) if (!joint.flown && !('endless' in joint) && joint.drive) switches[joint.drive.replace('cockpit.', '')] = joint.rest ?? 0
  return { switches, sprung: {}, systems: null, given: null, engine: engine(), reading: null, lit: new Set(), units: null, lamps: { cockpit: false, cabin: false }, mode: 0, compass: null, speech: { clips: [], free: 0 }, gong: -Infinity, muted: false, clock: 0 }
}

// ---- the controls ----

const SPRING = 0.3 // s a click holds a switch that springs back
const STAYS = { twist_left: 'twist' } as const // two grips, one shaft
const JOYS = ['stick', 'stick_left'] as const
// UNITS are the Garmin units' keys and knobs, by the names their joints have.
const KNOBS: Record<string, [whole.Name, string]> = {
  display_left_outer: ['display', 'left_outer'], display_left_inner: ['display', 'left_inner'], display_right_outer: ['display', 'right_outer'], display_right_inner: ['display', 'right_inner'],
  navigator_volume: ['navigator', 'volume'], navigator_outer: ['navigator', 'outer'], navigator_inner: ['navigator', 'inner'], standby_outer: ['standby', 'outer'], standby_inner: ['standby', 'inner'],
  radio_volume: ['radio', 'volume'], radio_outer: ['radio', 'outer'], radio_inner: ['radio', 'inner'], audio_outer: ['audio', 'outer'], audio_inner: ['audio', 'inner'],
}
const PUSHES: Record<string, [whole.Name, string]> = {
  display_left_push: ['display', 'left'], display_right_push: ['display', 'right'], display_power: ['display', 'power'],
  navigator_volume_push: ['navigator', 'volume'], navigator_push: ['navigator', 'knob'], navigator_home: ['navigator', 'home'], navigator_direct: ['navigator', 'direct'], standby_push: ['standby', 'knob'],
  radio_volume_push: ['radio', 'volume'], radio_push: ['radio', 'knob'], radio_menu: ['radio', 'menu'], radio_monitor: ['radio', 'monitor'], radio_transfer: ['radio', 'transfer'], radio_top: ['radio', 'top'], radio_bottom: ['radio', 'bottom'],
  audio_push: ['audio', 'push'],
  ...Object.fromEntries(['com_1', 'com_2', 'com_3', 'microphone_1', 'microphone_2', 'microphone_3', 'nav_1', 'nav_2', 'marker', 'auxiliary', 'speaker', 'telephone', 'music', 'pilot', 'copilot', 'passengers', 'squelch'].map((name) => [`audio_${name}`, ['audio', name] as [whole.Name, string]])),
}

export function wired(game: Game, own: Own, points: Points, seen: () => Flight | null): Record<string, Wire> {
  const s = own.switches, w: Record<string, Wire> = {}
  for (const [name, joint] of Object.entries(points.joints)) {
    if (joint.flown || 'endless' in joint || !joint.drive) continue
    const at = STAYS[name as keyof typeof STAYS] ?? joint.drive.replace('cockpit.', '')
    if (joint.momentary && joint.keys![0][0] >= 0) { w[name] = { press: () => void (s[at] = 1), release: () => void (s[at] = 0) }; continue }
    // one that springs back, and a hat, is held a moment by a click
    const rest = joint.rest ?? 0, springs = joint.springs ?? (joint.momentary ? [-1, 1] : [])
    w[name] = { read: () => s[at], set: (v) => { s[at] = v; if (springs.includes(v)) own.sprung[at] = { rest, left: SPRING }; else delete own.sprung[at] } }
  }
  const shows = (name: string, from: (f: Flight) => number) => void (w[name] = { read: () => { const f = seen(); return f ? from(f) : 0 } })
  const push = (name: string, press: () => void, release?: () => void) => void (w[name] = { press: () => { s[name] = 1; press() }, release: () => { s[name] = 0; release?.() } })
  const units = (work: (u: whole.Whole) => void) => () => { if (own.units) work(own.units) }

  // the hands and feet
  for (const side of SIDES) shows(`collective${side}`, (f) => clamp(f.throttles[0] ?? 0))
  for (const joy of JOYS) {
    shows(`${joy}_fore`, (f) => f.stick.aft)
    shows(`${joy}_side`, (f) => f.stick.right)
    // the hat moves the stick's centre a little at a time while it is held
    for (const [name, up, down] of [['hat_vertical', 'trim.up', 'trim.down'], ['hat_lateral', 'trim.right', 'trim.left']] as const)
    {
      const put = w[`${joy}_${name}`].set!
      w[`${joy}_${name}`].set = (v) => { put(v); if (v) game.act(v > 0 ? up : down) }
    }
  }
  for (const pilot of ['', '_copilot']) {
    shows(`pedal_left${pilot}`, (f) => -f.stick.yaw)
    shows(`pedal_right${pilot}`, (f) => f.stick.yaw)
  }
  shows('compass', () => own.compass?.reading ?? 0)

  // the engine's display
  for (const name of KEYS) push(`vemd_${name}`, () => { if (own.reading && own.systems && systems.fed(own.systems, own.given!, 'essential')) key(own.engine, own.reading, name) })
  // the ceiling's lamps
  push('cockpit_light_mode', () => { if (!own.lamps.cockpit) own.lamps.cockpit = true; else if (!own.mode) own.mode = 1; else { own.mode = 0; own.lamps.cockpit = false } })
  push('cabin_light', () => { own.lamps.cabin = !own.lamps.cabin })
  push('strip_mute', () => { own.muted = !own.muted })
  // Garmin's
  for (const [name, [unit, ring]] of Object.entries(KNOBS)) w[name] = { act: (way) => { if (own.units) whole.knob(own.units, unit, ring, way) } }
  for (const [name, [unit, button]] of Object.entries(PUSHES)) push(name, units((u) => whole.push(u, unit, button, true)), units((u) => whole.push(u, unit, button, false)))
  // COM1 NAV1 brings COM 1's standby frequency into use
  push('strip_radio', units((u) => { if (whole.brightness(u, 'navigator') > 0) swap(u.suite, 'com1') }))
  return w
}

// ---- the lamps ----

const COLUMN = 8 // the audio panel's column
export function lit(own: Own): string[] {
  const on: string[] = [], { systems: s, given: g } = own
  if (!s || !g) return on
  const lamp = (name: string, when: boolean) => { if (when) on.push(name) }
  if (own.units) {
    for (const [name, burns] of Object.entries(whole.lamps(own.units))) lamp(`audio_${name}`, burns)
    for (let k = 1; k <= COLUMN; k++) lamp(`audio_level_${k}`, whole.level(own.units) * COLUMN > k - 0.75)
  }
  const main = systems.fed(s, g, 'main')
  lamp('pulse_light', main && g.at('pulse_light') > 0.5)
  lamp('elt', g.at('elt') !== 1 && own.clock % 1 < 0.5) // it runs off a battery of its own
  const { cockpit, cabin } = ceiling(own)
  for (const side of ['port', 'starboard']) {
    lamp(`lamp_${side}_fore`, cockpit > 0.02)
    lamp(`lamp_${side}_aft`, cabin > 0.02)
  }
  return on
}
// ceiling is how brightly the ceiling's lamps burn, 0 to 1.
const GREEN = 0.4 // of the white
function ceiling(own: Own): { cockpit: number; cabin: number } {
  const { systems: s, given: g, lamps } = own
  if (!s || !g || !systems.fed(s, g, 'main')) return { cockpit: 0, cabin: 0 }
  return { cockpit: lamps.cockpit ? g.at('cockpit_light') * (own.mode ? GREEN : 1) : 0, cabin: lamps.cabin ? g.at('ceiling_level') : 0 }
}

// ---- the lights ----

// lights keeps the game's own switches with ours: a light burns while its switch is on
// and it is fed, and the game's lights key works the outside ones at once.
function lights(game: Game, own: Own): (first: boolean) => void {
  const theirs = game.wires, s = own.switches, last: Record<string, number> = {}
  const works = (feed: systems.Feed) => !!own.systems && !!own.given && systems.fed(own.systems, own.given, feed)
  const one = (name: string, wire: Wire | undefined, on: number, off: number, burns: boolean, take: (v: number) => void) => {
    if (!wire?.read || !wire.set) return
    const now = Math.round(wire.read())
    if (name in last && now !== last[name]) take(now === on ? 1 : 0)
    const want = burns ? on : off
    if (now !== want) wire.set(want)
    last[name] = want
  }
  return (first) => {
    const all = theirs.throttle_lights
    if (all?.read && all.set && all.read() < 0.5) {
      if (!first) s.anticollision = s.landing_light_switch = s.anticollision + s.landing_light_switch > 0 ? 0 : 1
      all.set(1)
    }
    const g = own.given, main = works('main'), flash = !!g && g.at('pulse_light') > 0.5 // the landing lights by turns, twice in three seconds
    one('strobe', theirs.lights_strobe, 0, 1, main && s.anticollision > 0.5, (v) => { s.anticollision = v })
    if (g) one('landing', theirs.lights_landing, 0, 1, main && (systems.landing(g) || systems.taxi(g) || (flash && own.clock % 1.5 < 0.75)), (v) => { s.landing_light_switch = v; if (!v) s.landing_light_switch_left = s.taxi_light = s.taxi_light_left = 0 })
    const position = theirs.lights_position, burning = main ? 1 : 0 // no switch of their own was found
    if (position?.read && position.set && position.read() !== burning) position.set(burning)
    // the panel's own light, by its selector and its knob
    const panel = main && s.lighting ? s.lighting_level * (s.lighting === 2 ? 0.6 : 1) : 0
    // the ceiling's lamps light the cockpit, the front pair the pilot's lap too: the game leaves them up at night
    const { lights_flood: flood, lights_chart: chart } = theirs
    if (first && flood?.read && flood.read() > 0.02) own.lamps.cockpit = true
    const { cockpit, cabin } = ceiling(own)
    for (const [wire, level] of [[theirs.lights_instrument, panel], [theirs.lights_console, panel], [flood, Math.max(cockpit, cabin)], [chart, cockpit]] as const)
      if (wire?.read && wire.set && Math.abs(wire.read() - level) > 0.005) wire.set(level)
  }
}

// ---- what is heard ----

const APART = 1.2 // s between two strikes of the gong
// alarms strikes the gong for each red warning that lights.
function alarms(game: Game, own: Own, before: ReadonlySet<Window>): void {
  const s = own.systems!, g = own.given!
  if (g.at('lamp_test') < 0.5 && [...own.lit].some((w) => RED.has(w) && !before.has(w)) && own.clock - own.gong > APART && s.turning.gas > 0.1) {
    own.gong = own.clock
    game.ring('h125/gong')
  }
}
// speak plays what the units say a recording at a time, each as the last ends, and their tones at once.
function speak(game: Game, own: Own, lengths: Readonly<Record<string, number>>): void {
  const { speech, units } = own
  for (const sound of units ? whole.sounds(units) : []) {
    if ('ring' in sound) game.ring(TONES[sound.ring])
    else speech.clips = queued(speech.clips, sound, own.muted)
  }
  if (!units) speech.clips.length = 0
  if (speech.clips.length && own.clock >= speech.free) {
    const { clip } = speech.clips.shift()!
    game.say(`garmin/${clip}`)
    speech.free = own.clock + (lengths[clip] ?? 0.6)
  }
}
// queued is what is still to be said once a unit has something to say, or hushes itself.
export function queued(clips: Clip[], sound: Exclude<Sound, { ring: string }>, muted: boolean): Clip[] {
  if ('hush' in sound) return clips.filter((c) => !c.of.startsWith(sound.hush))
  if (clips.length >= 40 || (muted && LOW.has(sound.say))) return clips
  return [...clips, ...cut(sound.say).clips.map((clip) => ({ clip, of: sound.say }))]
}
const LOW = new Set(['One hundred', 'Fifty', 'Forty', 'Thirty', 'Twenty', 'Ten'])
const TONES = { altitude: 'h125/altitude', minimums: 'h125/altitude', message: 'h125/message', click: 'h125/click', timer: 'h125/message', pass: 'h125/message', fail: 'h125/fail' } as const

// ---- the ground its maps draw ----

const NEAR = 15 * 1852, MOST = 7.7e6 // m, how far round it is surveyed at the finest, four times as far each level up, and at the coarsest, which reaches the corners of the widest map
const CELLS = 250 // surveyed in a frame, few enough to go unnoticed
// survey fills the terrain round the aircraft a few places each frame, and lets go of
// what lies far behind: first a sketch for maps of every range, which takes under a
// second, so that none stays black, then the whole, the nearest and finest first.
export function survey(relief: Relief): (here: Place) => void {
  let done: Place | null = null
  return (here) => {
    if (done && apart(done, here) < NEAR / 10) return
    done = null
    for (const part of ['sketch', 'fill'] as const)
      for (let level = 0; level < LEVELS; level++) if (relief[part](here, level < LEVELS - 1 ? NEAR * 4 ** level : MOST, level, CELLS)) return
    relief.drop(here, 5 * NEAR)
    done = here
  }
}

// ---- the whole ----

const make: Make = (width, height) => {
  const canvas = globalThis.document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  return { canvas, context: canvas.getContext('2d')! }
}
export interface Fit { name: () => string; database: Database | null; lengths: Readonly<Record<string, number>>; make: Make }
// Reach is what this cockpit does with the controls beyond what every one can.
export type Reach = Hands & { idle: boolean; isolated: boolean; released: boolean }
// Sounding is a station whose alarm goes on for as long as its cause does, and whose cabin is heard.
export type Sounding = Station & { alarm: () => Alarm | null; cabin: () => Cabin | null }

export function start(game: Game, points: Points, fit: Fit): Sounding {
  const own = kept(points)
  let last: Flight | null = null, first = true, date = year(new Date()), sought: { latitude: number; longitude: number } | null = null
  const relief = new Relief((place) => { const height = game.ground(place.latitude / D, place.longitude / D); return height === null ? null : { height, water: height <= 0 } })
  const world = {
    database: fit.database,
    relief,
    variation: (place: { latitude: number; longitude: number; altitude: number }) => variation(place, date),
  }
  const wires = wired(game, own, points, () => last), exterior = lights(game, own), look = survey(relief)
  const at = (name: string): number => own.switches[name] ?? 0
  const screen = (name: whole.Screen, every: number): Face => {
    const { width, height, round } = whole.FACES[name]
    return {
      glass: name, width, height, ...(round && { round: true }), every, bright: () => (own.units ? whole.brightness(own.units, name) : 0),
      draw: (on) => { if (own.units) whole.draw(own.units, name, on) },
      ...(name !== 'radio' && { touch: (x: number, y: number, phase: whole.Phase, way: number) => { if (own.units) whole.touch(own.units, name, x, y, phase, way) } }),
    }
  }
  const fed = (feed: systems.Feed) => !!own.systems && !!own.given && systems.fed(own.systems, own.given, feed), flown = hud.fresh()
  const night = () => at('lighting') === 2
  const vemd = (name: 'upper' | 'lower', draw: typeof upper): Face => ({
    glass: `engine_${name}`, width: WIDE, height: TALL, every: 0.05, bright: () => (fed('essential') && own.engine.lit[name] ? own.engine.light * (night() ? 0.4 : 1) : 0),
    draw: (on) => { if (own.reading) draw(on, own.engine, own.reading) },
  })
  return {
    wires,
    faces: [
      screen('display', 0.033), screen('navigator', 0.066), screen('standby', 0.05), screen('radio', 0.1), vemd('upper', upper), vemd('lower', lower),
      { glass: 'warning', width: GLASS.width, height: GLASS.height, every: 0.1, draw: (on) => warnings(on, own.lit, night()) },
      { glass: 'pulse_light', width: 190, height: 90, every: 0.25, draw: (on) => pulse(on, fed('main') && at('pulse_light') > 0.5) },
      { glass: 'rotor_speed', width: GAUGE, height: GAUGE, round: true, every: 0.05, bright: () => (night() ? 0.45 : 1), draw: (on) => { const t = own.systems?.turning; if (t) gauge(on, t.rotor * RATED, t.turbine * RATED, fed('essential'), at('rotor_gauge_test') > 0.5) } },
    ],
    // the aircraft has no head-up display: this is the plain forward view's alone
    symbols: {
      field: hud.FIELD, legible: hud.LEGIBLE, combiner: false, bright: () => (own.reading && fed('essential') ? 1 : 0),
      draw: (on, f, scale) => {
        const { reading, units, given } = own
        if (reading && given) hud.draw(on, hud.sight(flown, f, reading, units && whole.brightness(units, 'navigator') > 0 ? units.suite : null, !systems.flight(given), relief.at(systems.here(f))?.height ?? 0), scale)
      },
    },
    lamps: () => lit(own),
    step: (f, seconds) => {
      last = f
      own.clock += seconds
      for (const [name, spring] of Object.entries(own.sprung)) if ((spring.left -= seconds) <= 0) { own.switches[name] = spring.rest; delete own.sprung[name] }
      date = year(new Date((f.day * 86400 + f.clock) * 1000))
      own.given = { flight: f, at }
      if (!own.systems) {
        if (!f.own) return // the flight core has said nothing yet, not even whether the engine runs
        own.systems = systems.settled(own.given)
        if (own.systems.turning.gas > 0.5) Object.assign(own.switches, systems.POSED)
      }
      const s = own.systems, g = own.given, before = own.lit
      systems.pass(s, g, seconds)
      own.lit = systems.lit(s, g)
      own.reading = systems.reading(s, g)
      hud.watch(flown, f, own.reading.rotor, seconds)
      if (fed('essential')) watch(own.engine, own.reading, seconds)
      exterior(first)
      if (fit.database && (!sought || Math.hypot(f.position.latitude - sought.latitude, f.position.longitude - sought.longitude) > 0.2)) {
        sought = { latitude: f.position.latitude, longitude: f.position.longitude }
        void fit.database.load({ latitude: sought.latitude * D, longitude: sought.longitude * D, altitude: 0 })
      }
      look({ ...systems.here(f), altitude: 0 })
      const told = systems.told(s, f), supply = { display: fed('avionics'), navigator: fed('radio'), standby: fed('essential') && at('strip_standby') < 0.5, radio: fed('avionics'), audio: fed('radio'), transponder: fed('avionics') }
      own.units ??= whole.begin(H125, told, fit.name(), world, kit(fit.make))
      whole.step(own.units, told, supply, seconds)
      if (!first) alarms(game, own, before)
      speak(game, own, fit.lengths)
      swung(own, f, date, seconds)
      first = false
    },
    alarm: () => (own.systems && own.given ? systems.alarm(own.systems, own.given) : null),
    cabin: () => (own.systems && own.given ? systems.cabin(own.systems, own.given) : null),
    hands: (): Reach | null => {
      const { systems: s, given: g } = own
      if (!s || !g) return null
      return {
        pitch: 0, roll: 0, yaw: 0, whole: false, lever: null, flap: null, brake: systems.braking(g) ? 1 : null, mixture: null,
        crank: s.cranking, stop: !systems.started(g), engaged: false, idle: !systems.flight(g), isolated: systems.isolated(g), released: !s.compensator,
      }
    },
  }
}

// pulse writes the word that says the landing lights pulse.
function pulse(c: CanvasRenderingContext2D, on: boolean): void {
  c.fillStyle = '#05070a'
  c.fillRect(0, 0, 190, 90)
  if (!on) return
  c.fillStyle = '#9be22a'
  c.font = '600 46px sans-serif'
  c.textAlign = 'center'
  c.textBaseline = 'middle'
  c.fillText('PULSE', 95, 47)
}

// swung turns the wet compass, which has the field alone to go by.
function swung(own: Own, f: Flight, time: number, seconds: number): void {
  const force = { x: 0, y: 0, z: 0 }, up = f.body.up, right = f.body.right
  for (const axis of ['x', 'y', 'z'] as const) force[axis] = 9.80665 * (up[axis] * f.load - right[axis] * f.side)
  const still = rest(field(systems.here(f), time), f.body.forward, { x: 0, y: 1, z: 0 }, force)
  if (!own.compass) own.compass = { card: card(f.heading, still.heading), reading: still.heading / D }
  else own.compass.reading = swing(own.compass.card, f.heading, own.units?.suite.flight.turn ?? 0, still.heading, still.strength, seconds) / D
}

const [document] = Object.values(import.meta.glob<Points>('../assets/h125-cockpit.json', { import: 'default', eager: true })) as (Points | undefined)[]
const [lengths] = Object.values(import.meta.glob<Record<string, number>>('../assets/voice/garmin/lengths.json', { import: 'default', eager: true })) as (Record<string, number> | undefined)[]
let database: Database | null = null
void import('./garmin/midway.json').then((file) => { database = new Database(read(file.default as Parameters<typeof read>[0])) })
// sounds are its recordings by what the station asks the game for.
export const sounds: Record<string, string> = Object.fromEntries(
  Object.entries(import.meta.glob<string>('../assets/voice/{garmin,h125}/*.mp3', { query: '?url&no-inline', import: 'default', eager: true })).map(([path, url]) => [path.replace(/^.*\/voice\/|\.mp3$/g, ''), url])
)
// GLANCE has the windscreen's upper edge, where the cabin's lining ends, just in view.
const GLANCE = -4
// fitted is the cockpit once tools/h125 has built it, on its model.
export const fitted = (model: string | undefined): Cockpit | null => {
  if (!document || !model) return null
  const whole = { model, points: document, languages: ['english'] as Language[], sounds, glance: GLANCE, warnings: { fuel: systems.LITTLE }, start: (game: Game) => start(game, document, { name: worn, database, lengths: lengths ?? {}, make }) }
  return whole
}
