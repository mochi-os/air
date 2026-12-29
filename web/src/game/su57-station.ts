// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Su-57's cockpit at work (claude/plans/air-su57.md, Cockpit): what the game tells
// every cockpit (station.ts) put into what this one's screens and head-up display
// read, its switches tied to the game's, and which lamps are lit. All is metric.
//
// The screens' compass is magnetic, so everything that has a direction is handed to
// them off magnetic north, the contacts' places included.
//
// Guessed, since no source open to us says: what the keys without a legend do, what
// the pad's short legends stand for (ГО, ГСВ and МВП taken as the autopilot's level,
// height and low height), the speeds it may not pass, and which of the panels'
// switches stand on in flight.
import type { Points } from './cockpit'
import { ordered, tangents, type Caution, type Cockpit, type Entry, type Face, type Flight, type Game, type Station, type Wire } from './station'
import { built } from './su57'
import * as hud from './su57-hud'
import { name as called } from './su57-names'
import * as screens from './su57-screens'

// CAUTIONS is what each of the game's says on the fault list, Russian and English.
export const CAUTIONS: Record<Caution, readonly [string, string]> = {
  engine_fire_left: ['ПОЖАР ЛЕВ ДВИГ', 'L ENG FIRE'], engine_fire_right: ['ПОЖАР ПРАВ ДВИГ', 'R ENG FIRE'], fuel_fire: ['ПОЖАР ТОПЛИВА', 'FUEL FIRE'],
  flameout_left: ['ОСТАНОВ ЛЕВ ДВИГ', 'L FLAMEOUT'], flameout_right: ['ОСТАНОВ ПРАВ ДВИГ', 'R FLAMEOUT'], engine_left: ['ОТКАЗ ЛЕВ ДВИГ', 'L ENG'], engine_right: ['ОТКАЗ ПРАВ ДВИГ', 'R ENG'],
  generator_left: ['ГЕНЕРАТОР ЛЕВ', 'L GEN'], generator_right: ['ГЕНЕРАТОР ПРАВ', 'R GEN'], generators: ['ОБА ГЕНЕРАТОРА', 'BOTH GENS'], battery: ['АККУМУЛЯТОР', 'BATTERY'],
  bleed_left: ['ОТБОР ВОЗД ЛЕВ', 'L BLEED'], bleed_right: ['ОТБОР ВОЗД ПРАВ', 'R BLEED'], accumulator_auxiliary: ['ГИДРОАКК ВСУ', 'APU ACCUM'], accumulator_brake: ['ГИДРОАКК ТОРМОЗ', 'BRAKE ACCUM'],
  fuel_low: ['ТОПЛИВО МАЛО', 'FUEL LOW'], fuel_bingo: ['РЕЗЕРВ ТОПЛИВА', 'BINGO FUEL'], fuel_home: ['ТОПЛИВО ДОМОЙ', 'HOME FUEL'], fuel_leak: ['ТЕЧЬ ТОПЛИВА', 'FUEL LEAK'],
  flight_controls: ['ОТКАЗ КСУ', 'FLT CONTROLS'], mechanical: ['КСУ РЕЗЕРВ', 'FCS BACKUP'], structure: ['ПЕРЕГРУЗКА', 'OVER G'],
  gear_nose: ['ШАССИ НОСОВОЕ', 'NOSE GEAR'], gear_left: ['ШАССИ ЛЕВОЕ', 'L GEAR'], gear_right: ['ШАССИ ПРАВОЕ', 'R GEAR'], wing_unlocked: ['ЗАМОК КРЫЛА', 'WING UNLOCK'],
  canopy: ['ФОНАРЬ ОТКРЫТ', 'CANOPY'], probe: ['ШТАНГА ВЫПУЩЕНА', 'PROBE OUT'], brake_parking: ['СТОЯН ТОРМОЗ', 'PARK BRAKE'], antiskid: ['АНТИЮЗ', 'ANTISKID'], seat: ['КРЕСЛО НЕ ВЗВЕД', 'SEAT SAFE'],
  autopilot: ['АВТОПИЛОТ ОТКЛ', 'AUTOPILOT'], computer_one: ['БЦВМ 1', 'COMPUTER 1'], computer_two: ['БЦВМ 2', 'COMPUTER 2'],
  lift: ['ОТКАЗ ВЕНТИЛЯТОРА', 'LIFT FAN'], inertial: ['ОТКАЗ ИНС', 'INS'], position: ['КООРДИНАТЫ', 'POSITION'], satellite: ['СПУТН НАВ', 'SAT NAV'], identification: ['ОПОЗНАВАНИЕ', 'IFF'], helmet: ['НАШЛЕМН ПРИЦЕЛ', 'HELMET'], countermeasures: ['ПОМЕХИ', 'DISPENSER'],
}

// AIR and SURFACE are its missiles by what they are for, the longer reach first.
const AIR = { far: 'r77m', near: 'r74m2' }
const SURFACE = ['kh58', 'kh69']

// LIMIT is the most it may fly, m/s calibrated: the Su-27's low down, and what the
// flight model's legs bear while they are out.
const LIMIT = { clean: 1400 / 3.6, gear: 500 / 3.6 }

// ---- what the cockpit keeps itself ----

export interface Own {
  screens: screens.Screens
  switches: Record<string, number> // where each stands that the game does not hold
  mode: screens.Mode // the pilot's last choice, of the two the game's one stands for
  phase: 'takeoff' | 'landing' // what the wheels are down for
  entry: { place: screens.Place; digits: string; wrong: boolean } | null // what is being typed
  feet: number // how far the pedals stand forward, -1 to 1
  lamp: number // the headlights' last place that is not off
}
// RUNNING are the switches that stand on in a jet that flies, the pumps, the
// hydraulics, the heating, the pressure and the oxygen.
const RUNNING = ['side_2_4', 'side_2_5', 'side_2_6', 'side_2_7', 'side_1_1', 'side_1_2', 'side_3_1', 'side_3_2', 'side_3_3', 'side_3_4', 'side_3_5', 'port_console_1', 'port_console_2', 'console_b_2', 'console_b_4', 'console_b_5']
export const kept = (points: Pick<Points, 'joints'>): Own => ({
  screens: screens.fresh(),
  switches: Object.fromEntries(
    Object.entries(points.joints).flatMap(([name, joint]) => (joint.positions || joint.smooth ? [[name, RUNNING.includes(name) ? 1 : (joint.rest ?? 0)]] : []))
  ),
  mode: 'far_air', phase: 'takeoff', entry: null, feet: 0, lamp: 0,
})

// pass is a frame gone by: the pedals run while their switch is thrown, and wheels put
// down in the air are for landing until the jet has stopped or drawn them up.
export function pass(f: Flight, own: Own, seconds: number): void {
  const way = (own.switches.pedals ?? 1) - 1
  own.feet = Math.max(-1, Math.min(1, own.feet + way * seconds * 0.3))
  if (f.gear < 0.02) own.phase = 'landing'
  else if (f.grounded && f.groundspeed < 10) own.phase = 'takeoff'
}

// ---- the game's state as the screens read it ----

// fighting is which of the panel's six modes the jet is in. The game has four: a
// missile's is the long or the short reach by the weapon, and the interceptor's or the
// far ground's where the pilot chose it.
export function fighting(f: Flight, own: Own): screens.Mode {
  if (f.mode === 'navigation') return 'navigation'
  if (f.mode === 'gun') return 'near_air'
  if (f.mode === 'ground') return own.mode === 'near_surface' ? 'near_surface' : 'far_surface'
  if (SURFACE.includes(f.weapon?.name ?? '')) return own.mode === 'near_surface' ? 'near_surface' : 'far_surface'
  return f.weapon?.name === AIR.near ? 'near_air' : own.mode === 'intercept' ? 'intercept' : 'far_air'
}

const BAYS = ['left.door', 'left.rail', 'main.forward', 'main.aft', 'right.door', 'right.rail']

export function picture(f: Flight, own: Own, language: screens.Language): screens.State {
  const v = f.variation, c = Math.cos(v), s = Math.sin(v)
  return {
    language, mode: fighting(f, own), clock: f.clock,
    heading: f.heading - v, track: f.track - v, pitch: f.pitch, roll: f.roll, slip: f.slip,
    airspeed: f.airspeed, true: f.true, groundspeed: f.groundspeed, mach: f.mach, limit: f.gear > 0.02 ? LIMIT.gear : LIMIT.clean,
    load: f.load, most: f.most, least: f.least, alpha: f.alpha, altitude: f.altitude, radar: f.radar, minimum: f.floor, climb: f.climb,
    engines: f.engines.map(({ speed, heat, reheat }) => ({ speed, heat, reheat })),
    fuel: { left: f.fuel.inside + f.fuel.outside, capacity: f.fuel.capacity, flow: f.fuel.flow },
    hydraulics: [f.hydraulics[0] ?? 0, f.hydraulics[1] ?? f.hydraulics[0] ?? 0],
    electrics: [f.power.main ? 1 : f.power.battery ? 24 / 28.5 : 0, f.power.main ? 1 : 0], // the battery's 24 V where the generators give 28.5
    cabin: f.cabin, gear: f.gear, bays: Object.fromEntries(BAYS.map((name) => [name, f.drive(`bay.${name}`)])),
    rounds: f.loads.flatMap((one) => (one.name ? Array.from({ length: one.count }, () => ({ station: one.station, name: one.name })) : [])),
    gun: f.gun, weapon: f.weapon?.name ?? '', armed: f.armed, zone: f.zone, launch: SURFACE.includes(f.weapon?.name ?? '') && !!f.weapon?.ready,
    radio: [f.radios[0] ?? '', f.radios[1] ?? ''], code: f.code,
    cautions: f.cautions.map((one) => ({ ru: CAUTIONS[one.name][0], en: CAUTIONS[one.name][1], level: one.level })),
    contacts: f.contacts.map((one) => ({
      name: one.name, north: one.north * c + one.east * s, east: one.east * c - one.north * s, altitude: one.altitude, heading: one.heading - v, speed: one.speed, kind: one.kind, chosen: one.chosen,
      ranged: one.ranged ?? one.source !== 'infrared',
    })),
    scan: f.scan ? { on: f.scan.on, azimuth: f.scan.half, middle: f.scan.middle, elevation: f.scan.elevation, range: f.scan.range } : { on: false, azimuth: 0, middle: 0, elevation: 0, range: 0 },
    threats: f.threats.map((one) => ({ bearing: one.bearing, name: one.letters, level: one.level })),
    countermeasures: f.countermeasures,
    command: { altitude: f.autopilot.altitude ?? f.steer?.altitude ?? null, speed: f.autopilot.speed }, director: f.director,
    steer: f.steer && { number: f.steer.number, name: f.steer.name, bearing: f.steer.bearing - v, range: f.steer.range, time: f.steer.time ?? Infinity, off: f.steer.off },
    entry: own.entry,
  }
}

// sight is the head-up display's part: what lies on the world, off the jet's own line.
export function sight(f: Flight, own: Own): hud.Sight {
  const at = (toward: Flight['path']): hud.Place | null => {
    const place = toward && tangents(f.body, toward)
    return place && place.ahead ? { x: place.x, y: place.y } : null
  }
  return {
    path: at(f.path), thrust: Math.max(0, ...f.throttles), phase: f.gear > 0.02 ? own.phase : null,
    target: at(f.target?.toward ?? null), aim: at(f.weapon?.toward ?? null),
  }
}

// lit is the lamps on now.
export function lit(f: Flight, all: Iterable<string>): Set<string> {
  if (!f.power.battery && !f.power.main) return new Set()
  if (f.lights.test) return new Set(all)
  const has = (...names: Caution[]) => f.cautions.some((one) => names.includes(one.name))
  const on: Record<string, boolean> = {
    annunciator_1: has('fuel_low', 'fuel_bingo', 'fuel_home', 'fuel_leak'),
    annunciator_2: f.hydraulics.some((share) => share < 0.6),
    annunciator_3: has('generator_left', 'generator_right', 'generators'),
    annunciator_4: has('engine_fire_left', 'engine_fire_right', 'fuel_fire'),
    failure: f.caution, fire_left: has('engine_fire_left'), fire_right: has('engine_fire_right'),
    gear_lamp: (f.gear > 0.02 && f.gear < 0.98) || has('gear_nose', 'gear_left', 'gear_right'),
  }
  return new Set([...all].filter((name) => on[name]))
}

// ---- controls ----

// after is the one that follows in a round, or the first.
const after = <T>(list: readonly T[], at: number): T | undefined => list[(at + 1) % Math.max(1, list.length)]

// perform does what a key of the large screens asks of the jet (su57-screens press).
export function perform(game: Game, f: Flight, ask: string): void {
  const [what, name] = ask.split(':')
  if (what === 'weapon') game.select(name)
  else if (what === 'load') game.clear()
  else if (what === 'jamming') game.wires.jammer_mode?.set?.(f.countermeasures.jamming ? 0 : 4)
  else if (what === 'waypoint') {
    const next = after(f.route, f.route.findIndex((one) => one.number === f.steer?.number))
    if (next) game.steer(next.number)
  } else if (what === 'target') {
    const list = f.contacts.filter((one) => one.kind !== 'friend').sort((a, b) => a.range - b.range)
    const next = after(list, list.findIndex((one) => one.chosen))
    if (next) game.choose(next.name)
  }
}

// turn takes up one of the panel's modes, with the weapon that serves it.
export function turn(game: Game, own: Own, f: Flight, mode: screens.Mode): void {
  const aboard = (names: readonly string[]) => names.find((name) => f.loads.some((one) => one.name === name && one.count > 0))
  own.mode = mode
  if (mode === 'navigation') {
    if (f.mode !== 'navigation') game.act(f.mode === 'ground' ? 'mode.ground' : 'mode.air')
  } else if (mode === 'far_surface' || mode === 'near_surface') {
    if (f.mode !== 'ground') game.act('mode.ground')
    const code = aboard(SURFACE)
    if (code) game.select(code)
  } else game.select(aboard(mode === 'near_air' ? [AIR.near] : [AIR.far, AIR.near]) ?? 'gun')
}

// PLACES is what a number typed in each place of the up-front screen sets.
const PLACES: Partial<Record<screens.Place, Entry>> = { radio_one: 'radio_one', radio_two: 'radio_two', height: 'altitude' }
const LONGEST = 6 // digits

// enter hands over what was typed: a radio's MHz, three digits before the point, a
// height in metres, or the number of a waypoint.
export function enter(game: Game, own: Own, f: Flight): void {
  const typed = own.entry
  if (!typed) return
  const { place, digits } = typed, value = place.startsWith('radio') ? Number(digits) / 10 ** (digits.length - 3) : Number(digits), what = PLACES[place]
  let taken = digits.length >= (place.startsWith('radio') ? 3 : 1)
  if (taken && what) taken = game.enter(what, value)
  else if (taken) {
    taken = f.route.some((one) => one.number === value)
    if (taken) game.steer(value)
  }
  if (taken) own.entry = null
  else typed.wrong = true
}

const clamp = (value: number) => Math.max(0, Math.min(1, value))

// wired ties the switches to the game. A lever runs from its lowest position up, a
// knob clockwise. seen gives the last frame's state.
export function wired(game: Game, own: Own, seen: () => Flight | null): Record<string, Wire> {
  const w: Record<string, Wire> = {}, theirs = game.wires, s = own.switches
  for (const name of Object.keys(s)) w[name] = { read: () => s[name], set: (v) => void (s[name] = v) }

  const push = (name: string, press: (f: Flight) => void) => void (w[name] = { press: () => { const f = seen(); if (f) press(f) } })
  const button = (name: string, other: string) => push(name, () => theirs[other]?.press?.())
  const shows = (name: string, read: (f: Flight) => number) => void (w[name] = { read: () => { const f = seen(); return f ? read(f) : 0 } })
  const other = (name: string) => theirs[name]?.read?.() ?? 0
  const turned = (name: string, one: string, order: readonly number[]) => {
    if (theirs[one]) w[name] = ordered(theirs[one], order)
  }

  // the hands, the feet and what they carry: moved by the game, a click only touches them
  shows('stick_pitch', (f) => f.stick.aft)
  shows('stick_roll', (f) => f.stick.right)
  shows('throttle_left', (f) => { const at = f.throttles[0] ?? 0; return at < 0 ? -0.1 : at <= 1 ? 0.75 * at : 0.75 + 0.25 * Math.min(at - 1, 1) }) // the build's: cut off, idle, full dry, full reheat
  for (const name of ['pedal_left', 'pedal_right']) shows(name, (f) => f.stick.yaw)
  shows('canopy', (f) => f.drive('canopy'))
  shows('canopy_slide', (f) => f.drive('canopy'))
  w.pedal_adjust = { read: () => own.feet }
  for (const [name, one] of [
    ['trigger', 'stick_trigger'], ['weapon_release', 'stick_release'], ['stick_paddle', 'stick_paddle'], ['trim_lateral', 'stick_trim_lateral'], ['sensor_control_lateral', 'stick_sensor_lateral'],
    ['throttle_cursor_lateral', 'throttle_designator_lateral'], ['throttle_cursor_vertical', 'throttle_designator_longitudinal'], ['throttle_top', 'throttle_designator_press'], ['eject', 'seat_ejection'],
  ]) w[name] = { read: () => other(one) }
  w.trim_vertical = { read: () => -other('stick_trim_longitudinal') } // forward is +1 here and -1 there
  w.sensor_control_vertical = { read: () => -other('stick_sensor_longitudinal') }
  w.stick_button = { read: () => (theirs.stick_weapon?.read?.() === 0 ? 1 : 0) }
  w.throttle_paddle_1 = { read: () => ((theirs.throttle_speedbrake?.read?.() ?? 1) !== 1 ? 1 : 0) }
  w.throttle_button_1 = { read: () => ((theirs.throttle_dispense?.read?.() ?? 1) !== 1 ? 1 : 0) }
  push('autopilot_off', () => game.hold(''))
  w.seat_height = { read: () => 1 + Math.sign(other('seat_height')), act: (way) => theirs.seat_height?.act?.(way) } // down, still, up: thrown while the motor runs
  w.seat_bucket = { read: () => other('seat_bucket') } // the seat on its rails, where the motor has it

  // the pillars: the gear, the lamps, the dump and the probe
  turned('gear', 'gear_handle', [1, 0]) // down, up
  turned('fuel_dump', 'fuel_dump', [1, 0]) // ОТКЛ, СЛИВ
  turned('probe', 'fuel_probe', [1, 0]) // УБОРКА, ВЫПУСК
  w.probe_emergency = { read: () => s.probe_emergency, set: (v) => { s.probe_emergency = v; if (v) theirs.fuel_probe?.set?.(2) } }
  if (theirs.lights_landing) w.headlights = { // ПОСАДКА, ОТКЛ, РУЛЕЖКА
    read: () => (other('lights_landing') === 0 ? own.lamp : 1),
    set: (v) => {
      if (v !== 1) own.lamp = v
      theirs.lights_landing.set?.(v === 1 ? 1 : 0)
    },
  }
  turned('emission_missile', 'sensor_radar', [1, 2]) // the radar's: ОТКЛ, АВТ
  turned('emission_optical', 'sensor_infrared', [2, 0]) // ОТКЛ, on

  // the braking parachutes: one button calls them out, the other lets them go
  const parachute = theirs.parachute_handle, out = () => parachute?.read?.() ?? 0 // in, called for, gone
  push('parachute_deploy', () => { if (!out()) parachute?.press?.() })
  push('parachute_release', () => { if (out() === 1) parachute?.press?.() })

  // the canopy: a lever that opens it and one that throws it off
  w.canopy_lever = {
    read: () => { const at = theirs.canopy_switch?.read?.() ?? 1; return at === 0 ? 1 : at === 2 ? 0 : (seen()?.drive('canopy') ?? 0) > 0.5 ? 1 : 0 },
    set: (v) => theirs.canopy_switch?.set?.(v ? 0 : 2),
  }
  w.canopy_jettison = { read: () => other('canopy_jettison'), set: (v) => { if (v) theirs.canopy_jettison?.pull?.() }, pull: () => theirs.canopy_jettison?.pull?.() }

  // the fire keys shut an engine's fuel and let its bottle go
  for (const name of ['fire_left', 'fire_right'])
    w[name] = {
      read: () => other(name),
      press: () => {
        theirs[name]?.press?.()
        if (other(name) === 1) theirs.extinguisher?.press?.()
      },
    }
  for (const name of ['annunciator_1', 'annunciator_2', 'annunciator_3', 'annunciator_4']) button(name, 'master_caution')

  // the starboard side: the battery, the generators and the auxiliary power unit, and the port one's starting
  for (const [name, one] of [['side_2_1', 'battery'], ['side_2_2', 'generator_left'], ['side_2_3', 'generator_right'], ['side_2_8', 'auxiliary_power'], ['port_console_6', 'auxiliary_power']]) turned(name, one, [1, 0]) // off, on
  for (const [name, side] of [['port_console_4', 0], ['port_console_5', 2]] as const)
    w[name] = { read: () => (theirs.engine_crank?.read?.() === side ? 1 : 0), set: (v) => theirs.engine_crank?.set?.(v ? side : 1) }

  // the starboard console: arming, jamming, the transponder and the lights
  turned('console_a_5', 'master_arm', [1, 0])
  w.jamming = { read: () => ((theirs.jammer_mode?.read?.() ?? 0) > 2 ? 1 : 0), set: (v) => theirs.jammer_mode?.set?.(v ? 3 : 0) } // ЗАПРЕТ, АВТ
  push('stop', () => theirs.jammer_mode?.set?.(0))
  push('console_a_6', () => theirs.lights_test?.set?.(0))
  // the three keys under the code's window turn it round, the first digit, the second and the last two
  ;([['console_b_8', 0o1000, 8], ['console_b_7', 0o100, 8], ['console_b_6', 1, 64]] as const).forEach(([name, step, round]) =>
    push(name, (f) => {
      const code = parseInt(f.code, 8) || 0, at = Math.floor(code / step) % round
      game.enter('code', Number((code + (((at + 1) % round) - at) * step).toString(8)))
    })
  )
  for (const name of ['identify', 'console_b_3']) button(name, 'upfront_identify')
  turned('console_c_1', 'lights_mode', [0, 1]) // НОЧЬ, ДЕНЬ
  for (const [name, one] of [
    ['console_c_2', 'lights_warning'], ['console_c_3', 'lights_instrument'], ['console_c_4', 'lights_flood'], ['console_c_5', 'lights_console'], ['console_c_7', 'lights_position'],
    ['bright_head', 'symbology_brightness'], ['bright_panel', 'upfront_brightness'], ['display_left_bright', 'display_left_brightness'], ['display_right_bright', 'display_right_brightness'],
    ['volume_left', 'upfront_volume_1'], ['volume_right', 'upfront_volume_2'],
  ]) if (theirs[one]) w[name] = theirs[one]
  s.console_c_6 = s.display_small_bright = 1 // the screens' own, which nothing of the game's keeps

  // the up-front panel: its modes, its pad, and a key beside each place of its screen
  for (const mode of ['navigation', 'far_surface', 'near_surface', 'near_air', 'far_air', 'intercept'] as const) push(`mode_${mode}`, (f) => turn(game, own, f, mode))
  push('side_nvd', (f) => turn(game, own, f, 'intercept'))
  push('side_go', () => game.hold('attitude'))
  push('side_gsv', () => game.hold('barometric'))
  for (const name of ['side_low', 'console_low']) push(name, () => game.hold('radar'))
  const type = (place: screens.Place) => void (own.entry = own.entry?.place === place ? null : { place, digits: '', wrong: false })
  push('select_left_1', () => type('radio_one'))
  push('select_right_1', () => type('radio_two'))
  push('radio', () => type(own.entry?.place === 'radio_one' ? 'radio_two' : 'radio_one'))
  push('select_left_2', (f) => turn(game, own, f, after(screens.MODE, screens.MODE.indexOf(fighting(f, own)))!))
  push('select_right_2', (f) => { const list = screens.carried(picture(f, own, 'en')), next = after(list, list.indexOf(f.weapon?.name ?? '')); if (next) game.select(next) })
  push('select_left_3', () => type('waypoint'))
  push('select_right_3', () => type('height'))
  for (const digit of '0123456789')
    push(`digit_${digit}`, (f) => {
      if (own.entry) own.entry = { ...own.entry, digits: (own.entry.wrong ? '' : own.entry.digits).slice(0, LONGEST - 1) + digit, wrong: false }
      else if (digit === '1') perform(game, f, 'waypoint') // ППМ 1+
    })
  push('correct', () => { if (own.entry) own.entry = { ...own.entry, digits: own.entry.digits.slice(0, -1), wrong: false } })
  push('clear', () => { if (own.entry) own.entry = { ...own.entry, digits: '', wrong: false } })
  push('enter', (f) => enter(game, own, f))
  push('reset', () => { if (own.entry) own.entry = null; else theirs.master_caution?.press?.() })
  push('designate', (f) => perform(game, f, 'target'))

  // the large screens' keys above and below
  for (const side of ['left', 'right'] as const)
    for (const row of ['top', 'bottom'] as const)
      for (let number = 1; number <= 12; number++)
        push(`display_${side}_${row}_${number}`, (f) => {
          if (f.power.main) perform(game, f, screens.press(own.screens, picture(f, own, 'en'), side, row, number))
        })
  return w
}

// ---- the cockpit ----

// GLASS is the points file's name for each screen, how often it is drawn, s, and the
// knob that dims it, the displays' together over their own.
const GLASS: Record<screens.Screen, { glass: string; every: number; knob?: string }> = {
  left: { glass: 'display_left', every: 0.04, knob: 'display_left_bright' }, right: { glass: 'display_right', every: 0.04, knob: 'display_right_bright' },
  small: { glass: 'display_small', every: 0.2, knob: 'display_small_bright' }, upfront: { glass: 'upfront_screen', every: 0.1, knob: 'bright_panel' },
  pillar: { glass: 'pillar_window', every: 0.25 }, dial: { glass: 'side_dial', every: 0.25 }, code: { glass: 'console_code', every: 0.25 },
}

export function start(game: Game, points: Points): Station {
  const own = kept(points)
  let last: Flight | null = null, frame = 0, drawn = -1, state: screens.State
  // seen is a frame's state, made once for the several screens that read it
  const seen = (f: Flight): screens.State => {
    if (drawn !== frame) [drawn, state] = [frame, picture(f, own, game.language() === 'russian' ? 'ru' : 'en')]
    return state
  }
  const wires = wired(game, own, () => last)
  if (game.wires.sensor_infrared?.read?.() !== 0) game.wires.sensor_infrared?.set?.(0) // it gives nothing away, so it searches from the start
  const knob = (name?: string) => (name ? clamp(wires[name]?.read?.() ?? 1) : 1)
  const faces = (Object.keys(GLASS) as screens.Screen[]).map((screen): Face => {
    const { glass, every, knob: name } = GLASS[screen], draw: Face['draw'] = (on, f) => screens.draw(on, screen, own.screens, seen(f))
    if (screen === 'dial') return { glass, ...screens.SIZE[screen], every, reflective: true, draw } // a needle, lit from without
    const small = screen === 'upfront' || screen === 'pillar' || screen === 'code' // the battery keeps these
    return { glass, ...screens.SIZE[screen], every, draw, bright: (f) => (f.power.main || (small && f.power.battery) ? knob(name) * (small ? 1 : knob('console_c_6')) : 0) }
  })
  return {
    wires,
    faces,
    symbols: { field: hud.FIELD, legible: hud.LEGIBLE, draw: (on, f, scale) => { if (f.power.main) hud.draw((line) => on.path(line), seen(f), sight(f, own), scale) } },
    lamps: (f) => lit(f, Object.keys(points.cockpit.lamps ?? {})),
    step: (f, seconds) => {
      last = f
      frame++
      pass(f, own, seconds)
    },
  }
}

const [document] = Object.values(import.meta.glob<Points>('../assets/su57-cockpit.json', { import: 'default', eager: true })) as (Points | undefined)[]
const model = built['su57-cockpit.glb']
// cockpit is the jet's, once tools/su57 has built it.
export const cockpit: Cockpit | null = document && model ? { model, points: document, languages: ['russian', 'english'], start: (game) => start(game, document), names: called } : null
