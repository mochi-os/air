// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The SR22's and SR22T's cockpit in use (claude/plans/air-sr22.md, The cockpit in
// the game): what each control does, what the Garmin displays and controllers show,
// which lamps are lit, and what the autopilot and Safe Return do with the controls.
// The two share one cockpit; the points file names the parts only one of them has.
import type { Heard } from './cabin'
import { SR22, SR22T } from './cirrus'
import * as hud from './cirrus-hud'
import * as systems from './cirrus-systems'
import type { Points } from './cockpit'
import { Database } from './garmin/database'
import { read } from './garmin/records'
import { LEVELS, Relief } from './garmin/terrain'
import { field, rest, settled as card, swing, variation, year, type Card } from './magnetic'
import * as controller from './perspective/controller'
import * as display from './perspective/display'
import * as panes from './perspective/pane'
import * as rescue from './perspective/rescue'
import * as unit from './perspective/unit'
import { FONT } from './garmin/draw'
import { cut } from './garmin/voice'
import { hung } from './parachute'
import { worn } from './registration'
import { ordered, type Cockpit, type Face, type Flight, type Game, type Hands, type Language, type Station, type Wire } from './station'
import { built } from './sr22'

const D = Math.PI / 180
const clamp = (x: number, low = 0, high = 1): number => Math.min(high, Math.max(low, x))
const SIDES = ['left', 'right'] as const
const VENTS = ['vent_panel', 'vent_foot', 'vent_windshield_foot', 'vent_windshield'] as const
const KEYS = { autopilot: 'AP', director: 'FD', heading: 'HDG', navigation: 'NAV', approach: 'APR', level: 'LVL', altitude: 'ALT', climb: 'VS', speed: 'FLC', vertical: 'VNV' } as const

// Own is what the cockpit keeps: where its controls stand, its systems, and the
// display unit while it has power.
interface Own {
  kind: systems.Kind
  switches: Record<string, number>
  systems: systems.Systems | null
  unit: unit.Unit | null
  given: systems.Given | null
  vent: (typeof VENTS)[number]
  conditioning: boolean
  recirculation: boolean
  compass: { card: Card; reading: number } | null
  speech: { clips: string[]; free: number } // recordings to come, and when the one playing ends
  heard: Heard | null // what the cabin's motors do
  said: number // the clock of what is above, s
  hat: { pitch: number; roll: number } // the trim switches on the sticks as a click holds them, nose up and right wing down positive
}

// kept is every control that stays where it is put, standing where the points file rests it.
export function kept(points: Points, type: string): Own {
  const switches: Record<string, number> = {}
  for (const [name, joint] of Object.entries(points.joints)) if (!joint.flown && !('endless' in joint) && joint.drive) switches[name] = joint.rest ?? 0
  return { kind: type === 'sr22t' ? 'sr22t' : 'sr22', switches, systems: null, unit: null, given: null, vent: 'vent_panel', conditioning: false, recirculation: false, compass: null, speech: { clips: [], free: 0 }, heard: null, said: 0, hat: { pitch: 0, roll: 0 } }
}

// at is where a control stands, for the systems.
const at = (own: Own) => (name: string): number => (name === 'conditioning_on' ? Number(own.conditioning) : (own.switches[name] ?? 0))

export interface Deck { own: Own; world: unit.World; kit: panes.Kit }

// powered is whether any of a display's two feeds is live.
const FEEDS = { pfd: ['b10', 'a9'], mfd: ['c10', 'a8'], controller_left: ['b9', 'a9'], controller_right: ['b8', 'a8'] } as const
const powered = (own: Own, glass: keyof typeof FEEDS): boolean => !!own.systems && !!own.given && FEEDS[glass].some((breaker) => systems.fed(own.systems!, own.given!, breaker))
const awake = (own: Own): boolean => (Object.keys(FEEDS) as (keyof typeof FEEDS)[]).some((glass) => powered(own, glass))
const works = (own: Own, breaker: string): boolean => !!own.systems && !!own.given && systems.fed(own.systems, own.given, breaker)

// ---- the controls ----

export function wired(game: Game, deck: Deck, seen: () => Flight | null): Record<string, Wire> {
  const { own, world, kit } = deck, s = own.switches, theirs = game.wires, w: Record<string, Wire> = {}
  for (const name of Object.keys(s)) w[name] = { read: () => s[name], set: (v) => void (s[name] = v) }
  const shows = (name: string, from: (f: Flight) => number) => void (w[name] = { read: () => { const f = seen(); return f ? from(f) : 0 } })
  // on works the display unit, which hears nothing without power
  const on = (work: (u: unit.Unit) => void) => () => { if (own.unit) work(own.unit) }
  const push = (name: string, press: () => void, release?: () => void) =>
    void (w[name] = { press: () => { s[name] = 1; press() }, release: () => { s[name] = 0; release?.() } })
  const turn = (name: string, work: (u: unit.Unit, way: number) => void) => void (w[name] = { act: (way) => { if (own.unit) work(own.unit, way) } })

  // the hands and feet
  for (const side of SIDES) {
    shows(`stick_${side}_pitch`, (f) => systems.sticks(f).aft)
    shows(`stick_${side}_roll`, (f) => systems.sticks(f).right)
    push(`stick_${side}_disconnect`, on((u) => { unit.release(u); u.servo.held = true }), on((u) => { u.servo.held = false }))
    push(`stick_${side}_talk`, () => {})
    for (const [name, axis] of [['longitudinal', 'pitch'], ['lateral', 'roll']] as const) // forward is nose down
      w[`stick_${side}_trim_${name}`] = {
        read: () => (axis === 'pitch' ? -1 : 1) * (theirs[`stick_trim_${name}`]?.read?.() ?? 0),
        press: (v = 0) => { own.hat[axis] = axis === 'pitch' ? -v : v }, release: () => { own.hat[axis] = 0 },
      }
  }
  for (const pilot of ['pedal', 'pedal_copilot']) {
    shows(`${pilot}_left`, (f) => -f.stick.yaw)
    shows(`${pilot}_right`, (f) => f.stick.yaw)
    for (const side of SIDES) shows(`${pilot}_${side}_brake`, (f) => clamp(f.drive('brake.wheel')))
  }
  shows('power', (f) => clamp(f.throttles[0] ?? 0))
  shows('compass', () => own.compass?.reading ?? 0)

  // what the game has of its own
  if (theirs.flap) w.flap = theirs.flap
  if (theirs.brake_handle_twist && theirs.brake_handle) {
    const { brake_handle: handle, brake_handle_twist: twist } = theirs
    w.parking_brake = { read: () => (twist.read?.() === 1 ? 1 : 0), set: (v) => { if (v) twist.set?.(1); else handle.set?.(0) } }
  }
  if (theirs.lights_instrument) {
    const { lights_instrument: panel, lights_console: console } = theirs
    w.dimmer = { read: panel.read, set: (v) => { panel.set?.(v); console?.set?.(v) } }
  }
  // the parachute: its pin through the handle's housing, and the handle
  if (theirs.seat_safety) w.parachute_pin = ordered(theirs.seat_safety, [1, 0])
  w.parachute_handle = { read: () => (drifting(seen()) ? 1 : 0), set: (v) => { if (v && !(w.parachute_pin.read?.() ?? 0)) game.act('eject') } }

  // the engine and the systems
  push('ignition_start', () => {})
  push('selector_lift', () => {})
  push('brake_reset', () => {})
  push('ice_maximum', () => { if (own.systems && own.given) systems.most(own.systems, own.given) })
  for (const vent of VENTS) push(vent, () => { own.vent = vent })
  push('conditioning', () => { own.conditioning = !own.conditioning })
  push('recirculation', () => { own.recirculation = !own.recirculation })

  // the display unit
  for (const [name, key] of Object.entries(KEYS)) push(`mode_${name}`, on((u) => { if (works(own, 'a3')) unit.press(u, key) }))
  push('power_goaround', on(unit.around))
  push('safe_return', on((u) => { if (works(own, 'a13')) rescue.start(u, 'switch') }))
  turn('pitch', unit.wheel)
  turn('altitude', unit.altitude)
  push('altitude_push', on(unit.level))
  turn('heading', unit.heading)
  push('heading_push', on(unit.ahead))
  turn('barometer', unit.setting)
  push('barometer_push', on(unit.standard))
  turn('checklist', unit.scroll)
  push('checklist_push', on(unit.check))
  for (let n = 1; n <= 12; n++) {
    push(`pfd_softkey_${n}`, on((u) => { if (powered(own, 'pfd')) unit.softkey(u, n) }))
    push(`mfd_softkey_${n}`, on((u) => { if (u.backup && powered(own, 'mfd')) unit.softkey(u, n) })) // it has keys to press only while it stands in for the flight display
  }
  SIDES.forEach((name, i) => {
    const side = i as 0 | 1, glass = `controller_${name}` as const
    const work = (control: string, clicks: number) => { if (own.unit && powered(own, glass)) controller.work(own.unit, world, kit, side, control, clicks) }
    for (const ring of ['upper', 'inner', 'lower']) turn(`${glass}_${ring}`, (_, way) => work(ring, way))
    for (const key of ['push', 'lower_push', 'softkey_1', 'softkey_2', 'softkey_3']) push(`${glass}_${key}`, () => work(key, 1), () => work(key, 0))
  })
  return w
}
// trims is how the trim's motors run for the pilot's switches, the game's keys and
// buttons and a click on either stick's hat alike. Each has a breaker of its own;
// the stick's red button stills both while it is held; and the autopilot runs the
// pitch one itself, letting go when the pilot reaches for it (information manual,
// chapter 15; guide, Automatic flight control system).
export function trims(own: Own, pitch: number, roll: number): { pitch: number; roll: number } {
  const u = own.unit, still = !!u?.servo.held, nose = works(own, 'b1') && !still, wing = works(own, 'b2') && !still
  pitch = clamp(pitch + own.hat.pitch, -1, 1)
  if (u && pitch && nose) unit.trimmed(u)
  const flown = !!u?.servo.hands.whole && works(own, 'a1')
  return { pitch: nose ? (flown ? u!.servo.hands.trim : pitch) : 0, roll: wing && !flown ? clamp(roll + own.hat.roll, -1, 1) : 0 }
}

// drifting is whether the aircraft's parachute has been pulled (flight core, the SR22's own words).
export const drifting = (f: Flight | null): boolean => !!f?.own && hung(f.own).seconds > 0

// ---- the lamps ----

export function lit(f: Flight, own: Own): string[] {
  const s = own.switches, on: string[] = [], flash = f.time % 1 < 0.5
  const lamp = (name: string, when: boolean) => { if (when) on.push(name) }
  const panel = works(own, 'a5')
  lamp('beacon_light', s.beacon !== 1 && flash) // the locator beacon's, off a battery of its own
  lamp('mode_level_light', panel)
  const flown = works(own, 'a3') && own.unit?.director.on ? own.unit.director : null, course = !!flown && ['GPS', 'VOR', 'LOC', 'BC', 'VAPP'].includes(flown.lateral)
  if (flown) {
    lamp('mode_autopilot_light', flown.autopilot)
    lamp('mode_director_light', true)
    lamp('mode_heading_light', flown.lateral === 'HDG')
    lamp('mode_navigation_light', course && !flown.approach)
    lamp('mode_approach_light', course && flown.approach)
    lamp('mode_altitude_light', flown.vertical === 'ALT')
    lamp('mode_climb_light', flown.vertical === 'VS')
    lamp('mode_speed_light', flown.vertical === 'FLC')
    lamp('mode_vertical_light', flown.profile)
  }
  lamp('ignition_ring', panel && s.ignition > 0 && !own.systems!.running)
  for (const side of SIDES) lamp(`safe_return_${side}`, works(own, 'a13') && (!!own.unit && rescue.flying(own.unit) ? flash : panel))
  for (const side of SIDES) lamp(`socket_${side}`, works(own, 'c4'))
  for (const name of ['left', 'right', 'rear_left', 'rear_right']) lamp(`task_${name}_light`, s[`task_${name}`] > 0.02 && works(own, 'd8'))
  const air = works(own, 'a6')
  for (const vent of VENTS) lamp(`${vent}_light`, air && own.vent === vent)
  lamp('conditioning_light', air && own.conditioning)
  lamp('recirculation_light', air && own.recirculation)
  return on
}

// ---- the exterior lights ----

// lights keeps the game's own switches with ours: a light burns while its switch is
// on and its breaker is fed, and the game's lights key works both switches at once.
function lights(game: Game, own: Own): (first: boolean) => void {
  const theirs = game.wires, s = own.switches, last: Record<string, number> = {}
  const one = (name: string, wire: Wire | undefined, on: number, off: number, breaker: string) => {
    if (!wire?.read || !wire.set) return
    const now = Math.round(wire.read())
    if (name in last && now !== last[name]) s[name] = now === on ? 1 : 0
    const want = (s[name] ?? 1) > 0 && works(own, breaker) ? on : off
    if (now !== want) wire.set(want)
    last[name] = want
  }
  return (first) => {
    const all = theirs.throttle_lights
    if (all?.read && all.set && all.read() < 0.5) {
      if (!first) s.strobe = s.landing = s.strobe + s.landing > 0 ? 0 : 1
      all.set(1)
    }
    one('strobe', theirs.lights_strobe, 0, 1, 'd6')
    one('landing', theirs.lights_landing, 0, 1, 'c15')
    const position = theirs.lights_position, lamps = works(own, 'd5') ? 1 : 0 // no switch: they burn while their bus is fed
    if (position?.read && position.set && position.read() !== lamps) position.set(lamps)
  }
}

// ---- the voice ----

// speak plays what the unit says a recording at a time, each as the last ends, and its tones at once. What cannot
// wait is said next, before all that does.
function speak(game: Game, own: Own, lengths: Readonly<Record<string, number>>, seconds: number): void {
  const { speech, unit: u } = own
  own.said += seconds
  for (const sound of u?.sounds.splice(0) ?? []) {
    if ('ring' in sound) game.ring(sound.ring)
    else if (sound.first) speech.clips.unshift(...cut(sound.say).clips)
    else if (speech.clips.length < 40) speech.clips.push(...cut(sound.say).clips)
  }
  if (!u) speech.clips.length = 0
  if (speech.clips.length && own.said >= speech.free) {
    const clip = speech.clips.shift()!
    game.say(`garmin/${clip}`)
    speech.free = own.said + (lengths[clip] ?? 0.6)
  }
}

// ---- the ground ----

// surveyed asks the game for the ground round the aircraft, a little each step: the
// finest grid first, which the warnings read, then each coarser and wider one, for
// maps of longer range. A step takes a slice of the frame too small to be seen, so
// that every grid is sketched within a moment, for the maps to show, and surveyed
// after: a unit whose ground comes on a card shows it at once.
const REACH = 15 * 1852 // m round the aircraft on the finest grid, and four times it on each one up
const SHARE = 250 // cells between looks at the clock, and the least a step does
const SLICE = 2 // ms a step
export function surveyed(relief: Relief, place: { latitude: number; longitude: number }, clock = () => performance.now()): void {
  const until = clock() + SLICE, here = { ...place, altitude: 0 }
  for (const part of ['sketch', 'fill'] as const) for (let level = 0; level < LEVELS; level++) while (relief[part](here, REACH * 4 ** level, level, SHARE)) if (clock() >= until) return
}

// ---- the whole ----

const make: panes.Kit['make'] = (width, height) => {
  const canvas = globalThis.document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  return { canvas, context: canvas.getContext('2d')! }
}

export interface Fit { name: () => string; database: Database | null; lengths: Readonly<Record<string, number>>; make: panes.Kit['make'] }

export function start(game: Game, points: Points, fit: Fit): Station {
  const own = kept(points, game.type), profile = own.kind === 'sr22t' ? SR22T : SR22
  let last: Flight | null = null, first = true, date = 0, sought: { latitude: number; longitude: number } | null = null
  const relief = new Relief((place) => {
    const height = game.ground(place.latitude / D, place.longitude / D); // the game's degrees
    return height === null ? null : { height, water: height <= 0 }
  })
  const world: unit.World = {
    database: fit.database,
    relief,
    variation: (place) => variation(place, date),
  }
  const deck: Deck = { own, world, kit: panes.kit(fit.make) }, wires = wired(game, deck, () => last), exterior = lights(game, own)
  const now = (f: Flight): systems.Given => ({
    kind: own.kind, flight: f, at: at(own), mixture: 1 - clamp(own.switches.mixture ?? 1), flap: clamp((wires.flap?.read?.() ?? 0) / 2),
    brake: (wires.parking_brake?.read?.() ?? 0) > 0, engaged: !!own.unit?.director.autopilot, ice: own.unit?.servo.hands.ice === 'normal',
  })
  const glass = (name: 'pfd' | 'mfd', draw: typeof display.primary): Face => ({
    glass: name, width: display.WIDE, height: display.HIGH, every: name === 'pfd' ? 0.033 : 0.1, bright: () => (own.unit && powered(own, name) ? 1 : 0),
    draw: (on) => { if (own.unit) draw(on, own.unit, world, deck.kit) },
  })
  const pad = (side: 0 | 1): Face => {
    const name = `controller_${SIDES[side]}` as const
    return {
      glass: name, width: 800, height: 480, every: 0.05, bright: () => (own.unit && powered(own, name) ? 1 : 0),
      draw: (on) => { if (own.unit) controller.draw(on, own.unit, world, deck.kit, side) },
      touch: (x, y, phase, way) => {
        const u = own.unit
        if (!u || !powered(own, name)) return
        if (phase === 'wheel') { // a finger drawn up or down the glass
          controller.down(u, world, deck.kit, side, x, y)
          controller.move(u, world, deck.kit, side, x, y + way * 48)
          controller.up(u, world, deck.kit, side, x, y + way * 48)
        } else controller[phase](u, world, deck.kit, side, x, y)
      },
    }
  }
  return {
    wires,
    faces: [glass('pfd', display.primary), glass('mfd', display.map), pad(0), pad(1)],
    symbols: {
      field: hud.FIELD, legible: hud.LEGIBLE, font: FONT, combiner: false, bright: () => (own.unit && powered(own, 'pfd') ? 1 : 0),
      draw: (on, f, scale) => { if (own.unit) hud.draw(on, unit.face(own.unit, world), hud.sight(f, own.unit, world), scale) },
    },
    lamps: (f) => lit(f, own),
    step: (f, seconds) => {
      last = f
      date = year(new Date((f.day * 86400 + f.clock) * 1000))
      own.given = now(f)
      if (!own.systems) {
        if (!f.own) return // the flight core speaks first a frame after this: until then a running engine would be taken as cold
        own.systems = systems.settled(own.given)
      }
      systems.pass(own.systems, own.given, seconds)
      exterior(first)
      first = false
      const here = systems.placed(f)
      surveyed(relief, here)
      if ((!sought || Math.hypot(here.latitude - sought.latitude, here.longitude - sought.longitude) > 0.2 * D)) {
        sought = here
        relief.drop({ ...here, altitude: 0 }, 2 * REACH)
        void fit.database?.load({ ...here, altitude: 0 })
      }
      const told = systems.told(own.systems, own.given)
      own.heard = systems.heard(own.systems, own.given, told)
      if (awake(own)) {
        own.unit ??= unit.begin(profile, told, fit.name(), world)
        own.unit.backup = own.switches.display_backup > 0 || !powered(own, 'pfd') || !powered(own, 'mfd')
        unit.step(own.unit, told, world, seconds)
      } else own.unit = null
      speak(game, own, fit.lengths, seconds)
      swung(own, f, date, seconds)
    },
    hands: (): Hands | null => {
      if (!own.systems || !own.given) return null
      const h = own.unit?.servo.hands, moves = !!h && works(own, 'a1')
      return {
        pitch: moves ? h.pitch : 0, roll: moves ? h.roll : 0, yaw: moves ? h.yaw : 0, whole: moves && h.whole, engaged: moves && (h.whole || !!own.unit?.director.autopilot),
        lever: moves ? h.lever : null, flap: moves ? h.flap : null, brake: moves && works(own, 'a2') ? h.brake : null,
        mixture: own.given.mixture, crank: systems.cranking(own.systems, own.given), stop: systems.held(own.systems, own.given) || !!h?.stop,
      }
    },
    trim: (pitch, roll) => trims(own, pitch, roll),
    trimmed: systems.trimmed,
    heard: () => own.heard,
    hidden: Object.entries((points.cockpit as { variants?: Record<string, string[]> }).variants ?? {}).flatMap(([kind, nodes]) => (kind === own.kind ? [] : nodes)),
  }
}

// swung turns the wet compass, which has the field alone to go by.
function swung(own: Own, f: Flight, date: number, seconds: number): void {
  const force = { x: 0, y: 0, z: 0 }, up = f.body.up, right = f.body.right
  for (const axis of ['x', 'y', 'z'] as const) force[axis] = 9.80665 * (up[axis] * f.load - right[axis] * f.side)
  const still = rest(field(systems.placed(f), date), f.body.forward, { x: 0, y: 1, z: 0 }, force)
  if (!own.compass) own.compass = { card: card(f.heading, still.heading), reading: still.heading / D }
  else own.compass.reading = swing(own.compass.card, f.heading, own.systems?.turn ?? 0, still.heading, still.strength, seconds) / D
}

const [document] = Object.values(import.meta.glob<Points>('../assets/sr22-cockpit{,-new}.json', { import: 'default', eager: true })) as (Points | undefined)[]
const [lengths] = Object.values(import.meta.glob<Record<string, number>>('../assets/voice/garmin/lengths.json', { import: 'default', eager: true })) as (Record<string, number> | undefined)[]
const model = built['sr22-cockpit.glb'] ?? built['sr22-cockpit-new.glb']
let database: Database | null = null
const fetched = import('./garmin/midway.json').then((file) => { database = new Database(read(file.default as Parameters<typeof read>[0])) })
void fetched
// sounds are its recordings by what the station asks the game for: a phrase as
// "garmin/<recording>", a tone by its own name.
export const sounds: Record<string, string> = Object.fromEntries(
  Object.entries(import.meta.glob<string>(['../assets/voice/garmin/*.mp3', '../assets/voice/perspective/tones/*.mp3'], { query: '?url&no-inline', import: 'default', eager: true })).map(([path, url]) => [
    path.replace(/^.*\/voice\/(perspective\/tones\/)?|\.mp3$/g, ''),
    url,
  ])
)
const LOW = 14 * 6 * 0.45359237 // kg: the 14 US gallons at which FUEL LOW TOTAL comes on (cirrus.ts), at the manual's 6 lb
// cockpit is both aircraft's, once tools/sr22 has built it.
const whole = document && model ? { model, points: document, languages: ['english'] as Language[], sounds, warnings: { fuel: LOW }, start: (game: Game) => start(game, document, { name: worn, database, lengths: lengths ?? {}, make }) } : null
export const cockpit: Cockpit | null = whole
