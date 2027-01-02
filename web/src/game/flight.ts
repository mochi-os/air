// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The flight simulation core: a Go blade-element model compiled to wasm, shared
// with the authoritative world server. Layouts mirror
// world/games/air/flight/encode.go and world/wasm/main.go exactly; a mismatch
// is a version bump, not a patch.
import { getErrorMessage } from '@mochi/web'
import flight_wasm_url from '../assets/flight.wasm?url'
// Vite content-hashes these into the bundle (assets/flight-<hash>.wasm): the
// URL changes exactly when the bytes do, so stale-cache pairing of an old wasm
// with a fresh engine.js (the #72 trap-topple report) is impossible by
// construction — no manual version bumps, no cache:'reload'.
import wasm_exec_url from '../assets/wasm_exec.js?url'
import { asset } from './preload'
import { aside_ask, aside_begin, type Question } from './aside'
import { journal_parse, type Journal } from './journal'
import { MENACE_MOST, MENACE_STRIDE } from './menace'
import { REASONS } from './darts'
import { reading as carrier_reading } from './wake'
import type { Fitment } from './stores'
import type { Core as InfraredCore } from './infrared'
import type { Apart } from './tanker'

// Encoded state layout (float64 words).
export const SIZE = 134 // 57 base + 40 element losses + 8 channel jams + lost mass + 3 gear-leg damages (#78) + pitch-damper washout + PA trim datum + buffet + roll-trim datum + wing and centreline external fuel + the spin recovery latch + the inflight IDLE stop's latch + each engine's rundown below idle + the trailing-edge flaps and the rudder toe-in + the canards and their two jams + the ship that holds the jet + the two parts of the airflow that trail the angle of attack + the g limiter's override and its Mach number of a moment ago + the leading edge flaps' difference (each appended LAST so no earlier index moved)
export const STATE = {
  position: 0, // x y z
  velocity: 3,
  attitude: 6, // w x y z
  omega: 10,
  fuel: 13,
  engine: 14, // spool, reheat × 4 slots (airframes declare 0..4)
  stabilator: 22, // left right
  aileron: 24, // left right, rad, + trailing edge down: the droop and the roll command
  rudder: 26,
  slat: 27,
  flap: 28, // the trailing-edge flaps' commanded schedule, rad (a readout)
  speedbrake: 29,
  trim: 31, // the pitch law's own trim; in an aircraft whose pitch trim sets the elevator, that, rad, trailing edge down
  demand: 33,
  normal: 34,
  extension: 35,
  catapult: 36,
  stroke: 37,
  wire: 38,
  wow: 39,
  contact: 40,
  touch: 41, // occurred, sink, bank, kind
  stress: 54,
  time: 55,
  engine_harm: 45, // per-engine thrust loss × 4 (#78 damage words)
  leak: 49, // fuel loss, kg/s
  drag: 50, // added parasitic drag area, m² (dents, strikes)
  element: 57, // per-element loss 0..1 × 40 (zero = pristine)
  jam: 97, // per-channel restriction 0..1 × 8 (stabilator left and right, wing left and right (ailerons and flaps), rudder, slat, brake)
  gear_harm: 106, // per-strut damage 0..1 × 3 (nose, left, right) — tyre blown past 0.3, leg folded past 0.7 (#78)
  loss: 105, // shed structure mass, kg
  datum: 110, // PA trim bias, rad of alpha (the pitch trim switch, landing configuration)
  buffet: 111, // aerodynamic buffet intensity 0..1 — the seat-of-pants shake cue
  bank: 112, // roll-trim datum, a standing roll command, stick fraction (the hat's roll half)
  wing: 113, // external fuel in the wing pylon tanks, kg (#17, #18): transfers into the internal tanks as the EXT TANKS WING switch allows
  centre: 114, // external fuel in the centreline tank, kg, under the EXT TANKS CTR switch
  recovery: 115, // spin recovery mode engaged, 0 or 1 (NATOPS 2.8.2.6): the display reads SPIN MODE ENGAGED
  retracted: 116, // the inflight IDLE stop retracted at 5 g, 0 or 1 (NATOPS 2.1.1.7.2): the throttles reach ground idle airborne
  rundown: 117, // how far each engine's rotor has run down below ground idle × 4 (#133): 0 lit and at idle or above, 1 stopped
  trailing: 121, // the trailing-edge flaps, left right, rad, + trailing edge down
  toe: 123, // the rudders' toe-in, rad, + both trailing edges inboard
  canard: 124, // the canards, left right, rad, + trailing edge down: 0 on an airframe without them
  canard_jam: 126, // their restriction 0..1, left right, as the jams'
  ship: 128, // the ship whose catapult or wire holds the jet, by its number in the fleet, -1 on none
  flow: 129, // the angle of attack two parts of the air have got to, rad: the separation over the wing, and the wing's wash at the tail; 0 not known
  paddle: 131, // the g limiter overridden by a paddle switch that latches, 0 or 1 (NATOPS 2.8.2.3)
  pace: 132, // the Mach number of a moment ago, which tells the g limiter the jet is slowing
  lead: 133, // the leading-edge flaps' difference, rad each side of the slat word: + the right down and the left up
  // Instrument tail appended by frame()/get() — starts at flight.Size (encode.go),
  // so it moves whenever the encoded state grows. #78's three gear words pushed
  // Size to 109 and this tail was left at 106, silently reading gear damage as
  // alpha/nz and nz as the throttle spool (#133 found it via a dead CAS box).
  alpha: 134,
  beta: 135,
  nz: 136,
  mach: 137,
  cas: 138,
  power: 139, // achieved spool fraction across the airframe's engines
  stage: 140, // achieved reheat stage
  spin: 141, // the spin recovery display's stick direction: -1 STICK LEFT, +1 STICK RIGHT, 0 no display (NATOPS 2.8.2.6.2)
  center: 142, // x y z: the centre of mass from the datum, body axes (m) - position is the centre, and the airframe is drawn and placed from its datum, position less the attitude's turn of this (#188)
  rest: 145, // height pitch: how the jet stands at rest on level ground under its weight now, the datum's height (m) and the pitch (rad, nose up) - where a ground spawn is placed (#188)
  strain: 147, // how far ahead of its spot on a catapult it stands there, m: its engines draw the holdback out
  tremor: 148, // how hard wakes, exhaust and ships' airwakes shake the jet, 0..1: up at once and dying away
} as const
const EXTRA = 15

const DT = 1 / 240 // the core's step: what the server and multiplayer prediction always fly
const CAP = 30 // accumulator cap: tab throttling must not spiral into replay storms
let stride = DT // the seconds a core step covers now: DT, or as much as 1/60 s while single player's time compression runs

// Control sample for one frame; the FCS interprets pitch/roll/yaw as
// demands, ±1.
export interface Controls {
  pitch: number
  roll: number
  yaw: number
  throttle: number
  speedbrake: number
  reheat: number // commanded afterburner-zone fraction 0..1 (0 = dry); the core quantizes to the five F404 zones
  trim: number // -1..1 held pitch-trim rate, +1 = nose-up
  lean: number // -1..1 held roll-trim rate, +1 = right wing down
  reset: boolean // one-shot: zero the trim datums, re-datum the hold
  onspeed: boolean // one-shot: the pitch trim alone back to on-speed (NATOPS 2.9.2.1: the autopilot disengaged in the landing configuration)
  automatic?: boolean // the automatic throttle engaged: the Rafale's law then holds the path, and not the angle of attack the throttle holds
  reverted: boolean // mission computer 1 lost: the g limiter at 7.5 g whatever the weight, and no roll rate limiting for stores (NATOPS 2.8.2.2, 25.1)
  mixture?: number // a piston engine's mixture lever, 0 full rich to 1 cut off
  straight?: boolean // the player's setting that a propeller only pulls, and turns the aircraft no more
  eject?: boolean // the eject control, held from the pull: it pulls an aircraft's own parachute, and the core ignores it on a jet
  held: number // internal wing fuel the INTR WING switch at INHIBIT holds out of the feed, kg (NATOPS 2.2.3.3)
  flap: number // flap switch: 0 AUTO, 1 HALF, 2 FULL
  unlocked: boolean // the wing fold handle out of LOCK: the ailerons faired at neutral, the roll on the differential stabilators (NATOPS 2.11)
  brake: boolean
  bypass: boolean // the ANTI SKID switch OFF: the pedals get the full pressure, and the core blows the main tyres braking at speed
  gear: boolean
  emergency: boolean // the gear handle turned and pulled: the gear free-falls down whatever the hydraulics (NATOPS 2.10.1.6)
  mechanical: boolean // MECH ON: all electrical power gone, the stick drives the stabilators through the mechanical linkage (NATOPS 2.8.2.10, 15.17)
  spin: boolean // the spin recovery switch at RCVY: the flight computers engage the spin mode at 120 kt whatever the yaw (NATOPS 2.8.2.6.1)
  hook: boolean
  probe: boolean // refuelling probe out (drag; the real ~300 KCAS limit stays procedural)
  launch: boolean
  retract: boolean // the LAUNCH BAR switch at RETRACT: the crew cannot hook the jet up, and a hook-up not yet in tension is released (NATOPS 2.10.4)
  override: boolean
  parachute?: boolean // the braking parachute's handle, held out while it is wanted
  doors?: boolean // the bay doors' switch at OPEN, which canards that brake on the runway keep clear of
  dump: boolean // fuel dump switch: the core drains toward the bingo floor while on
  port: boolean // port engine fuel OFF (the fire drill / runaway shutdown)
  starboard: boolean // starboard engine fuel OFF
  crank?: 'port' | 'starboard' // the ENG CRANK switch at L or R while the APU's air turns that engine (#133); a match's jets start running, so their samples leave it out
  fire: boolean // the trigger while rounds leave: the core kicks back with the gun's recoil
  transfer: [number, number] // the EXT TANKS switches, WING and CTR: -1 STOP, 0 NORM, +1 ORIDE (NATOPS 2.2.4.1)
  idle?: boolean // a helicopter's twist grip at idle: its governor holds the rotor's speed no more
  steering: number // nosewheel steering: -1 off (the nosewheel castors), 0 LOW (±16°), +1 HI (±75°) (NATOPS 2.10.2)
  sequence: number
}

interface Core {
  version(): number
  init(world: string): string
  set(state: Uint8Array): string
  get(state: Uint8Array): string
  frame(input: Uint8Array, output: Uint8Array): string
  interval?(seconds: number): string
  mark(input: Uint8Array): string
  ack(sequence: number, state: Uint8Array): number
  poise(): string
  level(
    x: number,
    y: number,
    z: number,
    dx: number,
    dz: number,
    speed: number,
    fuel: number
  ): string
  stores(mask: number, fitting?: string, spent?: string): string
  catalog(aircraft: string): string
  wake_shed?(count: number, poses: Uint8Array, aircraft: string): string
  wake_state?(): string
  debris_lay?(words: Uint8Array): string
  debris_meet?(output: Uint8Array): number | string
  bomb_drop?(entry: string, number: number, mechanical: string, electronic: string, drag: string, code?: number, x?: number, y?: number, z?: number): boolean | string
  bomb_copy?(words: Uint8Array, store: string, pop?: boolean): boolean | string
  bomb_fall?(dt: number, output: Uint8Array, x?: number, y?: number, z?: number, others?: number[]): number | string
  bomb_predict?(entry: string, mechanical: string, electronic: string, drag: string, level: number, output: Uint8Array, slant?: number): boolean | string
  bomb_harm?(input: Uint8Array, output: Uint8Array): number | string
  bomb_pieces?(output: Uint8Array): number | string
  wind?(input: Uint8Array, output: Uint8Array): string | null
  drift?(base: number, output: Uint8Array): string | null
  footing?(input: Uint8Array, output: Uint8Array): string | null
  approach(
    x: number,
    y: number,
    z: number,
    dx: number,
    dz: number,
    slope: number,
    fuel: number
  ): number
  cruise?(altitude: number, mach: number): [number, number] | string
  power?(altitude: number, slope: number): [number, number] | string
  climb?(altitude: number): [number, number, number] | string
  clear(): string
  hulk(
    index: number,
    aircraft: string,
    stores?: number,
    fitting?: string
  ): boolean | string
  volley(input: Uint8Array, output: Uint8Array): number | string
  fly(input: Uint8Array, output: Uint8Array): number | string
  blast(input: Uint8Array, output: Uint8Array): number | string
  progress(input: Uint8Array, output: Uint8Array): string | null
  targets?(input: Uint8Array, count: number): number | string
  wounds?(output: Uint8Array): string | null
  round_launch(input: Uint8Array, store: string): string | null
  round_step(input: Uint8Array, output: Uint8Array, aircraft: string): string | null
  round_ladder(input: Uint8Array, output: Uint8Array, store: string): string | null
  round_predict?(input: Uint8Array, output: Uint8Array, store: string): string | null
  heater_ladder?(input: Uint8Array, output: Uint8Array, store: string): string | null
  ahead?(layout: string, developer: boolean): boolean | string
  joust_opening?(input: Uint8Array, output: Uint8Array, aircraft: string, developer: boolean): string | null
  round_distract(input: Uint8Array, aircraft: string): boolean | string
  round_dazzle(input: Uint8Array): boolean | string
  round_drop(input: Uint8Array): string | null
  bandit_init?(config: string): string
  bandit_place?(spawn: string): string
  bandit_mirror?(state: Uint8Array): string
  bandit_menace?(shots: Uint8Array, count: number): string
  bandit_step?(state: Uint8Array, rounds: number): number
  bandit_aim?(handed: Uint8Array): number
  bandit_coast?(lean: number, state: Uint8Array): number
  racks?(index: number, mask: number, fitting?: string): boolean | string
  bandit_mode?(): string
  bandit_journal?(): string
  plan?(speed?: number): string
  steer?(): boolean | string
  condition?(condition: string): string
  conditions?(): string
  arms?(): string
  missiles?(): string
  distract?(slot: number, x: number, y: number, z: number): boolean
  dazzle?(slot: number, x: number, y: number, z: number, burning: boolean): boolean
  ram?(): number
  parked?(map: string): string
  parked_news?(): string
  parked_take?(report: string): string
  parked_burst?(input: Uint8Array): string
  voyage?(group: string): string
  vessels?(): string
  speed?(held: number): number | string
  carrier?(time: number, ship: number): number[] | null | string
  deck?(time: number, ship: number): number[] | null | string
  lying?(time: number, ship: number): number[] | null | string
  reframe?(latitude: number, longitude: number): string | null
  infrared_sight?(input: Uint8Array, output: Uint8Array, own: string, target: string): string | null
  ranging_take?(input: Uint8Array, output: Uint8Array): string | null
  tanker_lay?(slot: number, pattern: string): string
  tanker_take?(slot: number, payload: string): string
  tanker_drop?(slot: number): string
  tanker_seat?(slot: number): string
  tanker_kind?(slot: number, aircraft: string): string
  tanker_others?(then: number, count: number, jets: Uint8Array): number | string
  tanker_state?(most: number, output: Uint8Array): number | string
  tanker_said?(): string
  tanker_behind?(slot: number, x: number, y: number, z: number, fuel: number): string
  tanker_apart?(slot: number, place: string, fuel: number): string
  tanker_broken?(broken: boolean): string
  tanker_pilot?(slot: number, seconds: number): Standin | string
}

declare global {
  var air_flight: Core | undefined

  var Go: new () => {
    importObject: WebAssembly.Imports
    run(instance: WebAssembly.Instance): Promise<void>
  }
}

let core: Core | null = null
let code: WebAssembly.Module | null = null // the core as compiled, which the second one (aside.ts) is started from
let failure: string | null = null

// faulted reports whether a call into the core failed. The core guards every
// export (world wasm guard): a panic comes back as its text with nothing
// written, and a call made before the core has a mission as "uninitialised".
// A wrapper whose call failed reads no output, since the buffer still holds
// whatever the last call wrote there. Each call's first failure is logged.
const faults = new Set<string>()
function faulted(call: string, answer: unknown): boolean {
  if (typeof answer !== 'string' || answer === '') return false
  if (!faults.has(call)) {
    faults.add(call)
    console.error('flight core:', call, answer)
  }
  return true
}

// The fitting text last mounted on the ownship's model and on each hulk. The
// core is handed a fitting only when it differs from the one it holds, so a
// frame sends the mask alone. A new model (flight_init) or hulk (battle_hulk)
// holds none, nor does a new core.
let stores_mounted: string | undefined
const racks_mounted = new Map<number, string>()

// Preallocated boundary buffers: the same memory every frame, viewed as
// bytes for the copy and floats for access.
const input = new Float64Array(17)
const input_bytes = new Uint8Array(input.buffer)
const output = new Float64Array(SIZE + EXTRA)
const output_bytes = new Uint8Array(output.buffer)
const exchange = new Float64Array(SIZE)
const exchange_bytes = new Uint8Array(exchange.buffer)

// flight_load fetches and starts the wasm core; idempotent and single-flight
// (the setup menu boots it for the loadout catalog while the engine boots it
// for the mission — two concurrent instantiations would race). Failure is
// loud and terminal — there is no TypeScript physics to fall back to.
let loading: Promise<void> | null = null
export function flight_load(): Promise<void> {
  // Only a live core short-circuits: a failed load (dropped fetch, blocked
  // wasm_exec, export timeout) must stay retriable for the next mission.
  if (core) return Promise.resolve()
  loading ??= load_core()
  return loading
}
async function load_core(): Promise<void> {
  failure = null
  try {
    await new Promise<void>((resolve, reject) => {
      if (globalThis.Go) return resolve()
      const script = document.createElement('script')
      script.src = wasm_exec_url
      script.onload = () => resolve()
      script.onerror = () => reject(new Error('wasm_exec.js failed to load'))
      document.head.appendChild(script)
    })
    // The preload module owns the download (single-flight with the menu's
    // early start, byte counting for the loading screen).
    const bytes = await asset(flight_wasm_url)
    const go = new globalThis.Go!()
    const { instance, module } = await WebAssembly.instantiate(bytes, go.importObject)
    code = module
    // run() resolves only if the Go program EXITS, which only an unrecovered
    // panic causes; every later export call then throws. Reset the loader so
    // the next mission instantiates a fresh Go program from the cached bytes.
    void go.run(instance).then(() => {
      console.error(
        'flight core exited — a panic killed the Go program; the next mission boots a fresh core'
      )
      core = null
      loading = null
      failure = 'flight core exited'
      stores_mounted = undefined
      racks_mounted.clear()
      delete (globalThis as { air_flight?: unknown }).air_flight
    })
    const started = performance.now()
    while (!globalThis.air_flight) {
      // 30 s, not a snappier 5: the Go runtime's first-boot main-thread slice is at the
      // mercy of machine load (busy laptops, software rasterizers, headless captures),
      // and a slow boot must not be declared a terminal core failure
      if (performance.now() - started > 30000)
        throw new Error('flight core did not export')
      await new Promise((r) => setTimeout(r, 10))
    }
    core = globalThis.air_flight
  } catch (error) {
    failure = getErrorMessage(error, 'flight core load failed')
    console.error('flight core load failed:', failure)
    loading = null // retriable: the next flight_load begins a fresh attempt
  }
}

export function flight_ready(): boolean {
  return core !== null
}

export function flight_failure(): string | null {
  return failure
}

export function flight_version(): number {
  return core ? core.version() : 0
}

// flight_init builds the model against a world payload (environment +
// geometry, JSON per the Go contract). Returns true on success.
export function flight_init(world: { aircraft?: string; environment?: object }): boolean {
  if (!core) return false
  const error = core.init(JSON.stringify(world))
  if (error) console.error('flight init:', error)
  accumulator = 0
  stores_mounted = undefined // a new model: its fitting is sent again
  // the second core flies no jet: it needs the mission's weather alone
  if (!error) void aside_begin(code, JSON.stringify({ aircraft: world.aircraft, environment: world.environment }))
  return !error
}

// flight_set / flight_get exchange the full encoded state (spawns, resets,
// test scenarios, reconciliation source).
export function flight_set(state: Float64Array): void {
  exchange.set(state.subarray(0, SIZE))
  core?.set(exchange_bytes)
}

export function flight_get(): Float64Array {
  faulted('get', core?.get(output_bytes)) // a failed read leaves the last state
  return output
}

function fill(controls: Controls, count: number): void {
  input[0] = controls.pitch
  input[1] = controls.roll
  input[2] = controls.yaw
  input[3] = controls.throttle
  input[4] = controls.speedbrake
  input[5] =
    (controls.brake ? 2 : 0) |
    (controls.bypass ? 2048 : 0) |
    (controls.gear ? 4 : 0) |
    (controls.emergency ? 4096 : 0) |
    (controls.mechanical ? 8192 : 0) |
    (controls.spin ? 131072 : 0) |
    (controls.unlocked ? 1048576 : 0) |
    (controls.eject ? 2097152 : 0) |
    (controls.hook ? 8 : 0) |
    (controls.launch ? 16 : 0) |
    (controls.retract ? 65536 : 0) |
    (controls.override ? 32 : 0) |
    (controls.probe ? 64 : 0) |
    (controls.reset ? 128 : 0) |
    (controls.onspeed ? 32768 : 0) |
    (controls.reverted ? 16384 : 0) |
    (controls.dump ? 1 : 0) |
    (controls.parachute ? 8388608 : 0) |
    (controls.doors ? 16777216 : 0) |
    (controls.automatic ? 33554432 : 0) |
    (controls.port ? 256 : 0) |
    (controls.starboard ? 512 : 0) |
    (controls.fire ? 1024 : 0) |
    (controls.idle ? 4194304 : 0) |
    (controls.straight ? 67108864 : 0) |
    (controls.crank === 'port' ? 262144 : 0) |
    (controls.crank === 'starboard' ? 524288 : 0)
  input[6] = controls.sequence
  input[7] = count
  input[8] = controls.reheat // analog reheat (flag bit 1 retired)
  input[9] = controls.trim
  input[10] = controls.flap
  input[11] = controls.lean
  input[12] = controls.transfer[0]
  input[13] = controls.transfer[1]
  input[14] = controls.steering
  input[15] = controls.held
  input[16] = controls.mixture ?? 0
}

let accumulator = 0

// steps.value reports how many fixed steps the last flight_frame ran.
export const steps = { value: 0 }

// flight_frame advances the model by elapsed wall seconds at the fixed
// timestep and returns the state+instrument buffer (valid until the next
// call). A frame the core failed steps nothing: the buffer keeps the last
// frame's state and steps reads 0, so the controls' edges are offered again.
export function flight_frame(
  controls: Controls,
  elapsed: number
): Float64Array {
  accumulator += Math.max(0, elapsed)
  let count = Math.floor(accumulator / stride)
  if (count > CAP) {
    count = CAP
    accumulator = 0 // a long stall: drop the debt rather than fast-forward
  } else {
    accumulator -= count * stride
  }
  steps.value = count
  fill(controls, count)
  if (faulted('frame', core?.frame(input_bytes, output_bytes))) steps.value = 0
  return output
}

// flight_debt is the seconds of flight the last frame left unstepped, less
// than a step: slow motion draws the jet that far along, rather than stopping
// it between steps.
export function flight_debt(): number {
  return accumulator
}

// flight_interval sets the seconds each core step covers, for the pilot's model
// and the bandit's: DT, or longer while single player's time compression runs,
// where the step count a frame needs would otherwise outrun the frame. A 1/60 s
// step stays within about 1.6 degrees of attitude of DT over half a minute of
// hard turning (world flight TestIntervalCompression).
export function flight_interval(seconds: number): void {
  if (seconds === stride) return
  stride = seconds
  core?.interval?.(seconds)
}

// flight_mark records the post-frame state under the sample's sequence for
// later reconciliation (multiplayer prediction). count is how many fixed
// steps this sequence covers — every step since the previous mark, since
// input sends are rate-limited below the render rate.
export function flight_mark(controls: Controls, count: number): void {
  fill(controls, count)
  core?.mark(input_bytes)
}

// flight_ack reconciles against the server state for an acknowledged
// sequence; returns the divergence in metres, or -1 when the history is
// gone and the caller must hard-snap.
export function flight_ack(sequence: number, state: Float64Array): number {
  if (!core) return -1
  exchange.set(state.subarray(0, SIZE))
  return core.ack(sequence, exchange_bytes)
}

// flight_poise leaves the stick and pedals of a helicopter standing on the
// ground where they would hold it in a hover, in the wind there. Nothing in
// another aircraft.
export function flight_poise(): void {
  core?.poise()
}

// flight_level places the model in trimmed level flight — the
// transient-free air spawn.
export function flight_level(
  x: number,
  y: number,
  z: number,
  dx: number,
  dz: number,
  speed: number,
  fuel: number
): void {
  core?.level(x, y, z, dx, dz, speed, fuel)
  accumulator = 0
}

// flight_clear acknowledges contact events (touchdown record, crash probe)
// after the host has read them.
export function flight_clear(): void {
  core?.clear()
}

// ---- The ships under way ------------------------------------------------
// The core flies each ship's track, a pure function of time (world/wasm/ship.go):
// single player plans and steers them here, a match takes the server's. A ship
// is named by her number in the fleet (flight_vessels).

// Vessel is one ship of the fleet the core sails.
export interface Vessel {
  key: string
  model: string
  markings: string
  name: string
  short: string
  side: string
  carrier: string // the key of the carrier a destroyer belongs to, empty for a carrier
  group: number // the group she sails in, by its number
}

// Voyage is a group's track as the server sends it: the heading into the wind,
// and each leg as [start, x, z, heading, speed, turn, change].
export interface Voyage {
  group?: number
  into: number
  track: number[][]
}

// flight_ships_ahead lays one of the ships a layout sails, of those the core has not
// laid yet, and answers whether there was one: laying them all takes a second,
// which a mission would wait for.
export function flight_ships_ahead(layout: string, developer: boolean): boolean {
  return core?.ahead?.(layout, developer) === true
}

// flight_vessels is the ships at sea, in the order of their numbers, and the
// hash of the files the core reads them from. None before the core is up.
export function flight_vessels(): { hash: string; ships: Vessel[] } {
  const said = core?.vessels?.()
  if (typeof said !== 'string' || !said.startsWith('{')) return { hash: '', ships: [] }
  return JSON.parse(said)
}

// held is the speed developer code holds single player's ships to, m/s, kept
// from one mission to the next; 0 leaves them to their plan.
let held = 0

// flight_plan sets single player's ships under way from the jet's clock, at
// the speed held if one was set.
export function flight_plan(): void {
  core?.plan?.(held)
}

// flight_speed holds single player's ships to a speed from developer code, so
// a bow wave and wake can be seen at every speed: given a speed in m/s they
// hold it on their straight runs. Either way it returns the first group's speed into
// the wind, m/s, or null when this core does not steer them (a match, a replay).
export function flight_speed(speed?: number): number | null {
  if (speed && speed > 0) held = speed
  const now = core?.speed?.(speed ?? 0)
  return typeof now === 'number' && now >= 0 ? now : null
}

// flight_steer moves single player's ships on: a group into the wind while the jet
// needs a deck of its, across its area while it does not.
export function flight_steer(): void {
  core?.steer?.()
}

// flight_voyage takes a group's track from a match's server, as its ship events
// carry it.
export function flight_voyage(voyage: unknown): void {
  if (voyage && typeof voyage === 'object') faulted('voyage', core?.voyage?.(JSON.stringify(voyage)))
}

// flight_voyages takes every group's track, as the welcome carries them in the
// order of the groups' numbers.
export function flight_voyages(groups: unknown): void {
  if (Array.isArray(groups)) groups.forEach((voyage, group) => flight_voyage({ ...voyage, group }))
}

// flight_condition takes what a match's server says has become of a ship (condition.ts),
// flight_conditions is what has become of single player's since it was last asked, and
// flight_leans whether this core lays a ship down in the sea by it itself.
export function flight_condition(condition: unknown): void {
  if (condition && typeof condition === 'object') faulted('condition', core?.condition?.(JSON.stringify(condition)))
}
export function flight_conditions(): unknown[] {
  return told(core?.conditions?.())
}
// flight_arms is what single player's ships' weapons have done since it was last asked (arms.ts)
export function flight_arms(): unknown[] {
  return told(core?.arms?.())
}
// Sent is a ship's missile on its way, as single player's core tells it (world
// wasm missiles): what a match's darts would have told of it.
export interface Sent {
  ship: number // the number of the ship that sent it
  number: number
  store: string // which missile it is
  position: number[]
  velocity: number[]
  burning: boolean
  target: number // the pilot 0, the bandit 1, free flight's other jets by theirs, a missile higher
  seeker: number // midcourse, active, pitbull or loose
  spent: boolean
  age: number // s since its launch
}
export function flight_missiles(): Sent[] {
  return told(core?.missiles?.()) as Sent[]
}
// flight_distract offers the ships' missiles after a jet, the pilot's (slot 0)
// or the bandit's (1), the chaff it has just bloomed.
export function flight_distract(slot: number, bloom: { x: number; y: number; z: number }): boolean {
  return core?.distract?.(slot, bloom.x, bloom.y, bloom.z) === true
}
// flight_dazzle offers the ships' infrared missiles after a jet, the pilot's
// (slot 0) or the bandit's (1), the flare it has just dropped: where the flare
// is, and whether it still burns. The core rolls for each round, once per
// flare, as the world server does for a match (world games/air repel), so a
// Rolling Airframe is taken off him as often either way. Call it whether or not
// a flare burns: with burning false, every round after him is made ready for
// the next one.
export function flight_dazzle(slot: number, lure: { x: number; y: number; z: number }, burning: boolean): boolean {
  return core?.dazzle?.(slot, lure.x, lure.y, lure.z, burning) === true
}
function told(text: unknown): unknown[] {
  if (typeof text !== 'string' || text.length < 3) return []
  try {
    const list: unknown = JSON.parse(text)
    return Array.isArray(list) ? list : []
  } catch {
    return []
  }
}
export function flight_leans(): boolean {
  return typeof core?.condition === 'function'
}

// The aircraft parked on a map's airfield (parked.ts, world wasm parked). flight_parked
// is where each stands, before the core has a mission too; flight_parked_news what
// has become of single player's since it was last asked, and how fast the pilot's jet
// ran into one that stopped it, m/s; flight_parked_take what a match's server says of
// one; and flight_parked_burst a missile's burst beside them in single player.
export function flight_parked(map: string): unknown[] {
  return told(core?.parked?.(map))
}
export function flight_parked_news(): { reports: unknown[]; bumped: number } {
  const said = core?.parked_news?.()
  if (typeof said !== 'string' || !said.startsWith('{')) return { reports: [], bumped: 0 }
  return JSON.parse(said)
}
export function flight_parked_take(report: unknown): void {
  faulted('parked_take', core?.parked_take?.(JSON.stringify(report)))
}
const parked_input = new Float64Array(9)
export function flight_parked_burst(at: { x: number; y: number; z: number }, way: { x: number; y: number; z: number }, warhead: number, shooter: number, tick: number): void {
  parked_input.set([at.x, at.y, at.z, way.x, way.y, way.z, warhead, shooter, tick])
  faulted('parked_burst', core?.parked_burst?.(new Uint8Array(parked_input.buffer)))
}

// flight_ram gives the ship single player's jet flew into the blow of it, and answers
// her number, or -1 where it hit none.
export function flight_ram(): number {
  const ship = core?.ram?.()
  return typeof ship === 'number' ? ship : -1
}

// flight_carrier is a ship at a time on the jet's clock: her reference
// point, heading, whether the deck is closed (turning, or steaming away from
// the wind), her speed through the water and the earliest time her track
// covers (-Infinity when she has held her course throughout). Null before the
// core is up, or from a core without a ship.
export function flight_carrier(time: number, ship = 0) {
  return carrier_reading(core?.carrier?.(time, ship))
}

// flight_deck is where a ship floats at a time on the jet's clock, in the
// engine's frame: her deck reference point and the attitude of her deck (x to
// the bow, y up, z to starboard), as the waves move her on the curved sea; and
// steady, the same as she would lie on a calm, which her landing lights hold to.
// Null before the core is up, or from a core without a ship.
interface Berth {
  position: { x: number; y: number; z: number }
  quaternion: { x: number; y: number; z: number; w: number }
}
export function flight_deck(time: number, ship = 0): (Berth & { steady: Berth | null }) | null {
  const pose = core?.deck?.(time, ship)
  if (!Array.isArray(pose) || pose.length < 7 || !pose.every(Number.isFinite)) return null
  const berth = (k: number): Berth => ({ position: { x: pose[k], y: pose[k + 1], z: pose[k + 2] }, quaternion: { w: pose[k + 3], x: pose[k + 4], y: pose[k + 5], z: pose[k + 6] } })
  return { ...berth(0), steady: pose.length < 14 ? null : berth(7) }
}

// flight_lying is how a ship lies in the water at a time, by her wounds and the
// waves: how much deeper than she is drawn, m, and the slopes of the sea across
// her, bow and starboard side down positive. Null as flight_deck, or from a core
// whose ships no wave moves.
export function flight_lying(time: number, ship = 0): { sink: number; trim: number; list: number } | null {
  const lie = core?.lying?.(time, ship)
  if (!Array.isArray(lie) || lie.length < 3 || !lie.every(Number.isFinite)) return null
  return { sink: lie[0], trim: lie[1], list: lie[2] }
}

// flight_reframe moves everything the core holds into the engine's new frame,
// the tangent frame anchored at a latitude and longitude in radians: the jet,
// the rounds in flight, the wreckage and the single-player bandit. The map,
// the ships' tracks and the wakes stay in the world frame.
let framed: [number, number] | null = null // the frame the core was last given
export function flight_reframe(latitude: number, longitude: number): void {
  framed = [latitude, longitude]
  core?.reframe?.(latitude, longitude)
}

// ---- Tankers (world wasm/tanker.go) --------------------------------------
// The core flies every tanker on to the pilot's clock as his jet steps, with
// its hoses and its boom, so the drogue he meets is where he sees it and its
// pull and its fuel are his at once.

// flight_tanker_lay puts single player's tanker on its racetrack at the jet's
// clock, about a place on the chart: a share of a lap round it already, and as
// low and slow as it comes down to for the aircraft flown, where asked.
export function flight_tanker_lay(slot: number, pattern: { x: number; z: number; heading: number; length?: number; altitude?: number; speed?: number; lap?: number; low?: boolean }): boolean {
  return !!core?.tanker_lay && !faulted('tanker_lay', core.tanker_lay(slot, JSON.stringify(pattern)))
}

// flight_tanker_take hands over what a match's server says of one: its track
// its hoses' and boom's report and what has come away of it, each where it is
// given, and whether it gives fuel to the pilot's side.
export function flight_tanker_take(slot: number, told: { track?: unknown; report?: unknown; lost?: number; serves?: boolean }): void {
  if (core?.tanker_take) faulted('tanker_take', core.tanker_take(slot, JSON.stringify(told)))
}

export function flight_tanker_drop(slot: number): void {
  core?.tanker_drop?.(slot)
}

// flight_tanker_seat says which slot of a match the pilot flies in, and
// flight_tanker_kind which aircraft another slot flies.
export function flight_tanker_seat(slot: number): void {
  core?.tanker_seat?.(slot)
}
export function flight_tanker_kind(slot: number, aircraft: string): void {
  core?.tanker_kind?.(slot, aircraft)
}

// flight_tanker_others moves a match's other jets, drawn a little in the past,
// to where those beside a tanker are against it now. Each is handed as it is
// drawn at a time on the jet's clock, and its position and attitude are written
// back where it was moved.
export interface Fellow {
  slot: number
  ready: boolean // its probe is out, or its receptacle's door open
  served: boolean // the tankers give it fuel
  position: { x: number; y: number; z: number }
  attitude: { x: number; y: number; z: number; w: number }
  velocity: { x: number; y: number; z: number }
}
const FELLOW = 12
let fellows = new Float64Array(FELLOW * 8)
export function flight_tanker_others(then: number, jets: Fellow[]): void {
  if (!core?.tanker_others) return
  if (fellows.length < jets.length * FELLOW) fellows = new Float64Array(jets.length * FELLOW)
  jets.forEach((j, k) => {
    const { position: p, attitude: q, velocity: v } = j
    fellows.set([j.slot, (j.ready ? 1 : 0) | (j.served ? 2 : 0), p.x, p.y, p.z, q.w, q.x, q.y, q.z, v.x, v.y, v.z], k * FELLOW)
  })
  const moved = core.tanker_others(then, jets.length, new Uint8Array(fellows.buffer, 0, jets.length * FELLOW * 8))
  if (faulted('tanker_others', moved) || !moved) return
  jets.forEach((j, k) => {
    const at = k * FELLOW
    j.position.x = fellows[at + 2]
    j.position.y = fellows[at + 3]
    j.position.z = fellows[at + 4]
    j.attitude.w = fellows[at + 5]
    j.attitude.x = fellows[at + 6]
    j.attitude.y = fellows[at + 7]
    j.attitude.z = fellows[at + 8]
  })
}

// flight_tankers writes every tanker as it is at the jet's clock into words laid
// out as refuelling.ts reads them, with room for so many, and says how many.
export function flight_tankers(most: number, words: Float64Array): number {
  const count = core?.tanker_state?.(most, new Uint8Array(words.buffer, words.byteOffset, words.byteLength))
  return typeof count === 'number' ? count : (faulted('tanker_state', count), 0)
}

// flight_tanker_said is what single player's crew have said since it was last
// asked, as a match's tanker events carry it.
export interface Said {
  to?: number
  call?: string
  fitting?: number
  amount?: number
  snapped?: number
  rammed?: number // the slot of a tanker the pilot has flown into, and whether that killed him, and it
  fatal?: boolean
  lost?: boolean
  fell?: number // the slot of a tanker shot down, which falls from here
  splashed?: number // of one that has come down, sea or land
  gone?: number // and of one that has flown home
}
export function flight_tanker_said(): Said[] {
  const text = core?.tanker_said?.()
  if (!text) return []
  try {
    const said: unknown = JSON.parse(text)
    return Array.isArray(said) ? (said as Said[]) : []
  } catch {
    faulted('tanker_said', text)
    return []
  }
}

// flight_tanker_behind puts the jet in level flight with a tanker, at a place in
// its axes, with some fuel aboard. Read the state back after it.
export function flight_tanker_behind(slot: number, place: [number, number, number], fuel: number): boolean {
  return !!core?.tanker_behind && !faulted('tanker_behind', core.tanker_behind(slot, ...place, fuel))
}

// flight_tanker_apart puts the jet in level flight some way off a tanker.
export function flight_tanker_apart(slot: number, place: Apart, fuel: number): boolean {
  return !!core?.tanker_apart && !faulted('tanker_apart', core.tanker_apart(slot, JSON.stringify(place), fuel))
}

// flight_tanker_pilot is the stick and throttle that take the jet to a tanker,
// fill it and fly it away, for the next seconds: the bots' own
// pilot, for developers' checks. A slot of -1 starts it again; null where there
// is no such tanker.
export interface Standin {
  pitch: number
  roll: number
  yaw: number
  throttle: number
  reheat: number
  speedbrake: number
  probe: boolean
  done: boolean // he has had his fuel and left
  stage: number // what the crew hold of him, and the hose or boom he is sent to
  fitting: number
}
export function flight_tanker_pilot(slot: number, seconds: number): Standin | null {
  const hands = core?.tanker_pilot?.(slot, seconds)
  return hands && typeof hands === 'object' ? hands : null
}

// flight_tanker_broken says whether the pilot's probe has broken off.
export function flight_tanker_broken(broken: boolean): void {
  core?.tanker_broken?.(broken)
}

// infrared_core is the passive infrared search sensor's part of the core (world
// wasm/infrared.go), which finds a target for the player as it does for a bot.
// A core that predates it finds none.
const infrared_input = new Float64Array(17)
const infrared_input_bytes = new Uint8Array(infrared_input.buffer)
const infrared_output = new Float64Array(6)
const infrared_output_bytes = new Uint8Array(infrared_output.buffer)
export const infrared_core: InfraredCore = {
  sight(own, target, against, sun) {
    if (!core?.infrared_sight) return null
    const { position: p, attitude: q } = own
    infrared_input.set([p.x, p.y, p.z, q.w, q.x, q.y, q.z, target.position.x, target.position.y, target.position.z, target.velocity.x, target.velocity.y, target.velocity.z, target.reheat, against, sun, 1])
    if (faulted('infrared_sight', core.infrared_sight(infrared_input_bytes, infrared_output_bytes, own.aircraft, target.aircraft))) return null
    const o = infrared_output
    return { chance: o[0], sweep: o[1], way: { x: o[2], y: o[3], z: o[4] } }
  },
  ranging(slot, start, own, line, range, time) {
    if (!core?.ranging_take) return 0
    const { position: p, velocity: v } = own
    infrared_input.set([slot, start === 'begin' ? 1 : start === 'given' ? 2 : 0, p.x, p.y, p.z, v.x, v.y, v.z, line.x, line.y, line.z, range, time])
    if (faulted('ranging_take', core.ranging_take(infrared_input_bytes.subarray(0, 13 * 8), infrared_output_bytes.subarray(0, 8)))) return 0
    return infrared_output[0]
  },
}

// ---- Battle (single-player damage authority, #78) ----------------------
// The same Go battle package the multiplayer server runs natively judges
// SP hits through these wrappers. Layouts mirror world/wasm/battle.go.

const battle_input = new Float64Array(26)
const battle_input_bytes = new Uint8Array(battle_input.buffer)
const battle_output = new Float64Array(66) // battle_fly's and battle_blast's answers
const battle_output_bytes = new Uint8Array(battle_output.buffer)

// Event mask bits (world/wasm/battle.go).
export const BATTLE = {
  fire: 1,
  pilot: 2,
  explode: 4,
  jam: 8,
  shed: 16,
} as const

export interface Aim {
  position: { x: number; y: number; z: number }
  quaternion: { w: number; x: number; y: number; z: number }
  velocity?: { x: number; y: number; z: number } // the target's motion carries it across the rounds' time of flight
}

// battle_hulk builds or resets the model-less target body at an index
// (0 = the bandit, 1.. = neutral traffic).
// ============================================================ bandit boundary
// The SP joust opponent: the same brain the server flies for multiplayer
// bots, on a second flight core inside the same wasm module.

const mirror = new Float64Array(SIZE + 2)
const mirror_bytes = new Uint8Array(mirror.buffer)
const bandit_out = new Float64Array(SIZE + EXTRA) // state plus the core's whole tail at the ownship's own indices: the instruments (#33 debrief) and the centre of mass the airframe is drawn from (#188). A shorter view drops what lies past it, as the copy fills only what the view holds
const bandit_bytes = new Uint8Array(bandit_out.buffer)
const bandit_handed = new Float64Array(6) // what the bandit's AMRAAM was handed of the player as it left the rail (#266): position, velocity
const handed_bytes = new Uint8Array(bandit_handed.buffer)
const menace = new Float64Array(MENACE_MOST)
const menace_bytes = new Uint8Array(menace.buffer)

export function bandit_init(config: {
  player: string // the aircraft the player flies, which the brain fights
  aircraft: string // and the bandit's own (aircraft.ts)
  level: string
  seed: number
  sky: string
  night: boolean
  missiles: boolean
  weapons?: string
  hold?: boolean // the joust's weapons hold: the brain fires nothing until the 3/9 crossing
  air?: object // the player's own environment (the weather() payload), so the bandit flies the same wind; absent is still air
}): boolean {
  if (!core?.bandit_init) return false
  const error = core.bandit_init(JSON.stringify(config))
  if (error) console.error('bandit init:', error)
  return !error
}

export function bandit_spawn(
  position: { x: number; y: number; z: number },
  velocity: { x: number; y: number; z: number }
): void {
  core?.bandit_place?.(
    JSON.stringify({
      position: [position.x, position.y, position.z],
      velocity: [velocity.x, velocity.y, velocity.z],
    })
  )
}

// bandit_mirror reflects the player into the bandit's arena: the encoded own
// state, whether the player is firing (tracer perception), and alive.
export function bandit_mirror(
  state: Float64Array,
  firing: boolean,
  alive: boolean,
  radiating = false, // the player's jammer, armed and painted: the bandit's radar starves on it
  locked = false, // the player's STT holds the bandit, fed or on memory: its warning receiver's spike, which its own jammer answers (#246)
  searching = false, // the player's radar radiates: with no lock on the bandit, the search whose track-while-scan shot gives no warning (#338)
  laden = 0 // m²: what the player carries outside adds to his radar signature
): void {
  if (!core?.bandit_mirror) return
  mirror.set(state.subarray(0, SIZE))
  mirror[SIZE] =
    (firing ? 1 : 0) |
    (alive ? 2 : 0) |
    (radiating ? 4 : 0) |
    (locked ? 8 : 0) |
    (searching ? 16 : 0)
  mirror[SIZE + 1] = laden
  core.bandit_mirror(mirror_bytes)
}

// bandit_menace declares every missile in the air: a flat array of
// MENACE_STRIDE words each - position, velocity, shooter (0 the player, 1 the
// bandit), phase (-1 a heater, -2 a beaten one, otherwise the radar round's
// guidance phase), the round's number and its age in seconds (#313).
export function bandit_menace(shots: number[]): void {
  if (!core?.bandit_menace) return
  const count = Math.floor(Math.min(MENACE_MOST, shots.length) / MENACE_STRIDE) // the wire's own stride and cap, which words() keeps to
  for (let i = 0; i < count * MENACE_STRIDE; i++) menace[i] = shots[i]
  core.bandit_menace(menace_bytes, count)
}

// bandit_step advances one 60 Hz frame and returns the bandit's encoded state
// plus its decisions for that frame. The client owns any launched round from
// the launch frame on.
export function bandit_step(rounds: number): {
  state: Float64Array
  fire: boolean
  flare: boolean
  launch: boolean
  emitter: number
  locked: boolean
  fed: boolean
  heater: boolean
  chaff: boolean
  free: boolean
  loud: boolean
  armed: boolean
  bays: number
  aim: { position: { x: number; y: number; z: number }; velocity: { x: number; y: number; z: number } } | null
  hunting: boolean
} | null {
  if (!core?.bandit_step) return null
  const flags = core.bandit_step(bandit_bytes, rounds)
  if (typeof flags !== 'number' || flags < 0) return null
  // An AMRAAM this step: what the brain's radar handed it of the player - the
  // STT's look, a lock on memory's last echo, or the search track when his
  // jammer denies the lock (#266) - or nothing, a round sent with its seeker
  // live; and whether that round is a VISUAL shot after nothing, which hunts
  // only the circle about its boresight as the server's does (#307).
  let aim = null
  let hunting = false
  if ((flags & 4) !== 0) {
    const handed = core.bandit_aim?.(handed_bytes)
    if (handed === 1) {
      const w = bandit_handed
      aim = { position: { x: w[0], y: w[1], z: w[2] }, velocity: { x: w[3], y: w[4], z: w[5] } }
    }
    hunting = handed === 2
  }
  return {
    state: bandit_out,
    fire: (flags & 1) !== 0,
    flare: (flags & 2) !== 0,
    launch: (flags & 4) !== 0,
    emitter: (flags >> 3) & 3,
    locked: (flags & 32) !== 0,
    fed: (flags & 512) !== 0, // the lock was fed this frame: on memory it paints nothing a round could be told
    heater: (flags & 64) !== 0,
    chaff: (flags & 128) !== 0,
    free: (flags & 256) !== 0, // the brain's joust weapons are free: the merge is made, or there was no hold
    loud: (flags & 1024) !== 0, // its jammer radiates (#246): the player's radar strobes and starves on it, and his AMRAAM homes on it
    armed: (flags & 2048) !== 0, // its ECM knob at XMIT, for the recording
    bays: (flags >> 12) & 15, // a bit for each of its weapon bays called for (bays.ts)
    aim,
    hunting,
  }
}

// bandit_coast flies the DEAD bandit one frame on the real model: no thinking,
// the stick free so the FCS holds attitude, the levers as its pilot left them,
// and a standing roll so it spirals rather than gliding flat.
export function bandit_coast(lean: number): Float64Array | null {
  if (!core?.bandit_coast) return null
  if (core.bandit_coast(lean, bandit_bytes) < 0) return null
  return bandit_out
}

// bandit_mode reports the brain's chosen manoeuvre (press, defense, spiral...)
// for the flight recorder's doctrine channel (#212/#206).
export function bandit_mode(): string {
  return core?.bandit_mode ? core.bandit_mode() : ''
}

// bandit_journal drains the brain's decision journal: what the arbiter weighed
// at each re-plan, the forecast errors come due, the bypasses, and the g demand
// stack. Null on an older core or when nothing flies.
export function bandit_journal(): Journal | null {
  return core?.bandit_journal ? journal_parse(core.bandit_journal()) : null
}

export function battle_hulk(
  index: number,
  aircraft: string,
  stores?: number,
  fitting?: string
): boolean {
  racks_mounted.delete(index) // a new hulk: it holds the fitting it is rigged with, or none
  const done = core?.hulk(index, aircraft, stores ?? 0, fitting) === true
  if (done && fitting !== undefined) racks_mounted.set(index, fitting)
  return done
}

// battle_racks sets a hulk's attached-point mask (bit i = the airframe's
// point i) and its fitting (stores.ts fitting, as the text the core reads),
// whose rounds its hit geometry carries. The fitting crosses only when it is
// not the one the hulk already holds. A real aircraft's rails come from its
// flight model; a hulk has none, so the client pushes the bandit's mask as
// rounds leave — an empty rail must stop being a cook-off target.
export function battle_racks(
  index: number,
  stores: number,
  fitting?: string
): boolean {
  if (!core?.racks) return false // optional export: an older core simply has no rails to set
  const fresh = fitting !== undefined && fitting !== racks_mounted.get(index)
  const done = core.racks(index, stores, fresh ? fitting : undefined) === true
  if (fresh && done) racks_mounted.set(index, fitting)
  return done
}

// battle_volley fires REAL rounds into the shared airborne set: identity 0 =
// the ownship shooting, 1 = the bandit. battle_fly resolves them tick by tick.
// ground is a mission open to air-to-ground (game/ground.ts), whose rounds
// live long enough for a jet to fly into its own.
export function battle_volley(
  identity: number,
  shooter: {
    position: { x: number; y: number; z: number }
    forward: { x: number; y: number; z: number }
    up: { x: number; y: number; z: number }
    right?: { x: number; y: number; z: number }
    velocity?: { x: number; y: number; z: number }
  },
  rounds: number,
  tick: number,
  ground = false
): void {
  if (!core) return
  const b = battle_input
  b[0] = identity
  b[1] = shooter.position.x
  b[2] = shooter.position.y
  b[3] = shooter.position.z
  b[4] = shooter.forward.x
  b[5] = shooter.forward.y
  b[6] = shooter.forward.z
  b[7] = shooter.up.x
  b[8] = shooter.up.y
  b[9] = shooter.up.z
  // right = forward x up when the caller carries no basis
  const rx =
    shooter.right?.x ??
    shooter.forward.y * shooter.up.z - shooter.forward.z * shooter.up.y
  const ry =
    shooter.right?.y ??
    shooter.forward.z * shooter.up.x - shooter.forward.x * shooter.up.z
  const rz =
    shooter.right?.z ??
    shooter.forward.x * shooter.up.y - shooter.forward.y * shooter.up.x
  b[10] = rx
  b[11] = ry
  b[12] = rz
  b[13] = shooter.velocity?.x ?? 0
  b[14] = shooter.velocity?.y ?? 0
  b[15] = shooter.velocity?.z ?? 0
  b[16] = rounds
  b[17] = tick
  b[18] = ground ? 1 : 0
  faulted('volley', core.volley(battle_input_bytes, battle_output_bytes))
}

// GRAZED is where the core puts the near-miss block: after the whole impact
// table at a fixed offset, so it is found without counting impacts. Must match
// `grazed` in world/wasm/battle.go. ALOFT, after it, is the ownship's and the
// bandit's rounds still in the air (`aloft`).
const GRAZED = 3 + 3 * 8
const ALOFT = GRAZED + 4

// battle_fly advances every airborne round one step: rounds from the ownship
// resolve against the bandit hulk (when aim is present), the bandit's against
// the ownship model. Impacts are in the BANDIT's body frame.
//
// graze is the closest an ownship round came WITHOUT hitting, this tick: the
// gap from the skin in metres and where it passed, in the bandit's body frame
// (ahead along the nose, above, right along the starboard wing). null when no
// round came near enough to measure. The gun's answer to the missiles' Least
// and Off: a burst that connects is described by its hits, and until this a
// burst that missed left nothing behind at all.
// since is the tick the current burst opened on: only rounds born at or after
// it count toward the miss, because a round flies for four seconds and bursts
// come closer together than that. Negative measures nothing.
//
// aloft is how many of each side's rounds are still in the air after the step:
// the ownship's, then the bandit's.
// ground is a mission open to air-to-ground (game/ground.ts): a round clear of
// its gun strikes the jet that fired it too, and counts among that jet's hits.
// standing is how the ships are to take the fight; without it none of them
// fires on the ownship, which is not there to be fired on. Their rounds count
// among each jet's hits, and in neither side's aloft.
// A step the core failed, like one before the core is up, reports nothing.
export interface Standing {
  war: boolean // they fire on any jet of the other side near enough, else only on one that has attacked them
  flying: boolean // the ownship is in the air
  loud: boolean // it is jamming
  answered: boolean // the bandit is
  radar: boolean // the ownship's radar is on
  hunted: boolean // the bandit's is
}
export interface Flown {
  bandit: number
  own: number
  impacts: { x: number; y: number; z: number }[]
  graze: { gap: number; ahead: number; above: number; right: number } | null
  aloft: { own: number; bandit: number }
}
const unflown = (): Flown => ({ bandit: 0, own: 0, impacts: [], graze: null, aloft: { own: 0, bandit: 0 } })
export function battle_fly(
  dt: number,
  invulnerable: boolean,
  aim: Aim | null,
  since = -1,
  ground = false,
  standing: Standing | null = null
): Flown {
  if (!core) return unflown()
  const b = battle_input
  b[0] = dt
  b[1] = invulnerable ? 1 : 0
  b[2] = aim ? 1 : 0
  if (aim) {
    b[3] = aim.position.x
    b[4] = aim.position.y
    b[5] = aim.position.z
    b[6] = aim.quaternion.w
    b[7] = aim.quaternion.x
    b[8] = aim.quaternion.y
    b[9] = aim.quaternion.z
    b[10] = aim.velocity?.x ?? 0
    b[11] = aim.velocity?.y ?? 0
    b[12] = aim.velocity?.z ?? 0
  }
  b[13] = since
  b[14] = ground ? 1 : 0
  b[15] = standing?.war ? 1 : 0
  b[16] = standing?.flying ? 1 : 0
  b[17] = standing?.loud ? 1 : 0
  b[18] = standing?.answered ? 1 : 0
  b[19] = standing?.radar ? 1 : 0
  b[20] = standing?.hunted ? 1 : 0
  if (faulted('fly', core.fly(battle_input_bytes, battle_output_bytes))) return unflown()
  const count = Math.min(battle_output[2] || 0, 8)
  const impacts: { x: number; y: number; z: number }[] = []
  for (let n = 0; n < count; n++) {
    impacts.push({
      x: battle_output[3 + 3 * n],
      y: battle_output[4 + 3 * n],
      z: battle_output[5 + 3 * n],
    })
  }
  const gap = battle_output[GRAZED]
  return {
    bandit: battle_output[0],
    own: battle_output[1],
    impacts,
    graze:
      gap >= 0
        ? {
            gap,
            ahead: battle_output[GRAZED + 1],
            above: battle_output[GRAZED + 2],
            right: battle_output[GRAZED + 3],
          }
        : null,
    aloft: { own: battle_output[ALOFT] || 0, bandit: battle_output[ALOFT + 1] || 0 },
  }
}

// battle_blast detonates a missile's warhead at a world point against a target.
// class_ scales the blast and fragment radii with the cube root of the charge,
// 1 the AIM-9M's 9.4 kg: its record's warhead (missiles.ts), as the server's, so
// a shot reads the same in a match and alone. identity is the shooter's, which
// the burst's damage is credited to: 0 the ownship, 1 the bandit.
// A burst the core failed, like one before the core is up, harms nothing and
// was judged nowhere (judged -1).
export interface Burst {
  kill: boolean
  mask: number
  impacts: { x: number; y: number; z: number }[]
  judged: number
  spot: { x: number; y: number; z: number }
}
const unburst = (): Burst => ({ kill: false, mask: 0, impacts: [], judged: -1, spot: { x: 0, y: 0, z: 0 } })
export function battle_blast(
  target: number,
  point: { x: number; y: number; z: number },
  aim: Aim | null,
  identity: number,
  tick: number,
  class_ = 1,
  closure = 0
): Burst {
  if (!core) return unburst()
  const b = battle_input
  b[0] = target
  b[1] = point.x
  b[2] = point.y
  b[3] = point.z
  if (aim) {
    b[4] = aim.position.x
    b[5] = aim.position.y
    b[6] = aim.position.z
    b[7] = aim.quaternion.w
    b[8] = aim.quaternion.x
    b[9] = aim.quaternion.y
    b[10] = aim.quaternion.z
  }
  b[11] = identity
  b[12] = tick
  b[13] = class_
  b[14] = closure // missile-target relative speed at the fuse (#57): fragments gain head-on, lose astern; 0 keeps the 650 m/s anchor
  if (faulted('blast', core.blast(battle_input_bytes, battle_output_bytes))) return unburst()
  // Words 2.. are where the fragments LANDED, in the target's body frame —
  // the difference between a fireball he flies through and steel in him.
  const impacts: { x: number; y: number; z: number }[] = []
  const count = Math.min(battle_output[2] | 0, 10)
  for (let h = 0; h < count; h++) {
    impacts.push({
      x: battle_output[3 + h * 3],
      y: battle_output[4 + h * 3],
      z: battle_output[5 + h * 3],
    })
  }
  // Diagnostic tail (#85): the miss and target position as the wasm judge
  // measured them — the channel that catches a client/core position split.
  const tail = 3 + count * 3
  return {
    kill: battle_output[0] !== 0,
    mask: battle_output[1],
    impacts,
    judged: battle_output[tail],
    spot: {
      x: battle_output[tail + 1],
      y: battle_output[tail + 2],
      z: battle_output[tail + 3],
    },
  }
}

// battle_progress runs the damage cascade one frame; the returned view is valid
// until the next call. Layout: 0-5 ownship (fire L, fire R, burning, killed,
// mask, leak); 6+i*9.. per hulk (adds thrust loss, wing loss, element total
// before leak); 62 and 63 the rounds whose motors burn on the ownship's and
// hulk 0's rails, as point masks (bit i the airframe's point i); 65 the
// seconds since the bandit last damaged the ownship, or -1 when it did not; 66
// and 68 the seconds since a ship last damaged the ownship and the bandit, or
// -1, and 67 and 69 that ship's number.
// The cascade has a buffer of its own, not the one battle_fly and battle_blast
// answer in, so a frame the core failed leaves the last frame's cascade and
// never another call's words.
const progress_output = new Float64Array(71) // progress_words in world/wasm/battle.go
const progress_output_bytes = new Uint8Array(progress_output.buffer)
export function battle_progress(
  throttle: number,
  tick: number,
  reset: boolean,
  secure: number
): Float64Array {
  if (!core) return progress_output
  battle_input[0] = throttle
  battle_input[1] = tick
  battle_input[2] = reset ? 1 : 0
  battle_input[3] = secure // per-engine fuel-off bitmask (1 port, 2 starboard): the fire drill starves a secured engine's fire at any throttle
  faulted('progress', core.progress(battle_input_bytes, progress_output_bytes))
  return progress_output
}

// ---- Free flight's other jets (#371): the hulks past those battle_progress
// answers for, from JETS up. The pilot's gun rounds and bombs strike whichever
// of them battle_targets has just placed; battle_blast takes any by its index.
export const JETS = 6 // staged in world/wasm/battle.go
const JETS_MOST = 24 // others
const PLACING = 11, WOUNDED = 12, SCARS = 8 // placing, wounded and battle.ImpactPoints
const targets_input = new Float64Array(JETS_MOST * PLACING)
const targets_input_bytes = new Uint8Array(targets_input.buffer)
const wounds_output = new Float64Array(JETS_MOST * WOUNDED + 1 + SCARS * 4) // wounds_words
const wounds_output_bytes = new Uint8Array(wounds_output.buffer)

// battle_targets places the jets that can be struck on the next step, each by
// its hulk; one left out is not there to be hit.
export function battle_targets(jets: { hulk: number; aim: Aim }[]): void {
  if (!core?.targets) return
  const count = Math.min(jets.length, JETS_MOST), b = targets_input
  for (let n = 0; n < count; n++) {
    const { hulk, aim } = jets[n], at = n * PLACING
    b[at] = hulk
    b[at + 1] = aim.position.x
    b[at + 2] = aim.position.y
    b[at + 3] = aim.position.z
    b[at + 4] = aim.quaternion.w
    b[at + 5] = aim.quaternion.x
    b[at + 6] = aim.quaternion.y
    b[at + 7] = aim.quaternion.z
    b[at + 8] = aim.velocity?.x ?? 0
    b[at + 9] = aim.velocity?.y ?? 0
    b[at + 10] = aim.velocity?.z ?? 0
  }
  faulted('targets', core.targets(targets_input_bytes, count))
}

// Wound is one jet's damage as it stands: the fire in each engine, whether its
// fuel burns, whether its pilot is dead, the thrust it has lost, the outer half
// it has lost of each wing, port first (0 to 1), the fuel it leaks, and the
// seconds since the pilot last hurt it, -1 where he has not. The rest is what
// has come to it since the last reading: its events (BATTLE), the rounds that
// struck it, and whether a bomb's burst killed it outright.
export interface Wound {
  fire: [number, number]
  burning: boolean
  killed: boolean
  mask: number
  thrust: number
  wings: [number, number]
  leak: number
  hits: number
  damaged: number
  downed: boolean
}

// battle_wounds reads them all, and where rounds and fragments have struck
// since the last reading, each in its jet's body frame; null before the core is
// up, or on one that has no such jets.
export function battle_wounds(): { wound: (hulk: number) => Wound; places: { hulk: number; x: number; y: number; z: number }[] } | null {
  if (!core?.wounds || faulted('wounds', core.wounds(wounds_output_bytes))) return null
  const w = wounds_output, scars = JETS_MOST * WOUNDED
  return {
    wound: (hulk) => {
      const at = (hulk - JETS) * WOUNDED
      return {
        fire: [w[at], w[at + 1]],
        burning: w[at + 2] > 0,
        killed: w[at + 3] > 0,
        mask: w[at + 4],
        thrust: w[at + 5],
        wings: [w[at + 6], w[at + 7]],
        leak: w[at + 8],
        hits: w[at + 9],
        damaged: w[at + 10],
        downed: w[at + 11] > 0,
      }
    },
    places: Array.from({ length: Math.min(w[scars], SCARS) }, (_, n) => {
      const at = scars + 1 + n * 4
      return { hulk: w[at], x: w[at + 1], y: w[at + 2], z: w[at + 3] }
    }),
  }
}

// ---- The guided rounds (#27 phase 2): the same Go integrator the multiplayer
// server flies, stepped per launched round through slot handles. Each call that
// needs to know which missile takes its store id last. Word layouts mirror
// wasm/round.go.

const round_input = new Float64Array(22)
const round_input_bytes = new Uint8Array(round_input.buffer)
const round_output = new Float64Array(25)
const round_output_bytes = new Uint8Array(round_output.buffer)

export interface Aimed {
  position: { x: number; y: number; z: number }
  velocity: { x: number; y: number; z: number }
  aircraft?: string // what a seeker sees him as: his aircraft, by its catalogue name, and what he carries outside adds, m²
  laden?: number
  axis?: { x: number; y: number; z: number } // the way his nose points, and his afterburner, 0 to 1: what a heat-seeker sees him by
  plume?: number
}

export interface RoundState {
  alive: boolean
  phase: number // 0 midcourse, 1 active (husky), 2 pitbull, 3 loose
  x: number
  y: number
  z: number
  vx: number
  vy: number
  vz: number
  range: number // to the round's current estimate
  stale: number // seconds since the last datalink update
  time: number
  life: number
  fused: boolean
  mach: number
  least: number // closest approach to the target so far, m
  struck: { x: number; y: number; z: number } // where the target stood as the warhead fired: the burst is read against him there
  burning: boolean // the motor still burns: the flame drawn at its nozzle
  sustaining: boolean // and it is a ducted rocket's past its boost: a smaller flame and thinner smoke
  searching: boolean // a VISUAL shot still hunting, its seeker yet to take anything (#307)
  reason: string // why it went loose (#345), one of REASONS, '' while it guides
  held: boolean // its seeker is on a chaff cloud or a flare
  estimate: { x: number; y: number; z: number } // where it believes its target is
}

export function round_launch(
  slot: number,
  position: { x: number; y: number; z: number },
  velocity: { x: number; y: number; z: number },
  estimate: Aimed | null,
  loft: boolean,
  boresight: boolean, // a VISUAL shot after nothing: it hunts the circle about its boresight (#307)
  store: string,
  locked = false // a heat-seeker whose seeker holds the estimate on its rail: without it one leaves unguided
): void {
  if (!core) return
  const r = round_input
  r[0] = slot
  r[1] = position.x
  r[2] = position.y
  r[3] = position.z
  r[4] = velocity.x
  r[5] = velocity.y
  r[6] = velocity.z
  r[7] = estimate ? 0 : 1
  if (estimate) {
    r[8] = estimate.position.x
    r[9] = estimate.position.y
    r[10] = estimate.position.z
    r[11] = estimate.velocity.x
    r[12] = estimate.velocity.y
    r[13] = estimate.velocity.z
  }
  r[14] = loft ? 1 : 0
  r[15] = boresight ? 1 : 0
  r[16] = locked ? 1 : 0
  faulted('round_launch', core.round_launch(round_input_bytes, store))
}

export function round_step(
  slot: number,
  dt: number,
  support: Aimed | null,
  truth: Aimed | null,
  beacon = false // the target's jammer is radiating: the round homes on it
): RoundState | null {
  if (!core) return null
  const r = round_input
  r[0] = slot
  r[1] = dt
  r[2] = support ? 1 : 0
  if (support) {
    r[3] = support.position.x
    r[4] = support.position.y
    r[5] = support.position.z
    r[6] = support.velocity.x
    r[7] = support.velocity.y
    r[8] = support.velocity.z
  }
  r[9] = truth ? 1 : 0
  if (truth) {
    r[10] = truth.position.x
    r[11] = truth.position.y
    r[12] = truth.position.z
    r[13] = truth.velocity.x
    r[14] = truth.velocity.y
    r[15] = truth.velocity.z
  }
  r[16] = beacon ? 1 : 0
  r[17] = truth?.laden ?? 0
  r[18] = truth?.axis?.x ?? 0
  r[19] = truth?.axis?.y ?? 0
  r[20] = truth?.axis?.z ?? 0
  r[21] = truth?.plume ?? 0
  if (core.round_step(round_input_bytes, round_output_bytes, truth?.aircraft ?? '') != null)
    return null
  const o = round_output
  return {
    alive: o[0] > 0.5,
    phase: o[1],
    x: o[2],
    y: o[3],
    z: o[4],
    vx: o[5],
    vy: o[6],
    vz: o[7],
    range: o[8],
    stale: o[9],
    time: o[10],
    life: o[11],
    fused: o[12] > 0.5,
    mach: o[13],
    least: o[14],
    struck: { x: o[15], y: o[16], z: o[17] },
    burning: o[18] > 0.5,
    sustaining: o[18] > 1.5,
    searching: o[19] > 0.5,
    reason: REASONS[o[20] - 1] ?? '',
    held: o[21] > 0.5,
    estimate: { x: o[22], y: o[23], z: o[24] },
  }
}

// Zone is a launch zone as either ladder answers it, m.
export interface Zone {
  aero: number
  max: number
  escape: number
  minimum: number
  active: number
}
const zoned = (o: Float64Array): Zone => ({ aero: o[0], max: o[1], escape: o[2], minimum: o[3], active: o[4] })

// asked puts the ladder call laid in round_input to the second core (aside.ts),
// as the jet is now; false where there is none to ask.
function asked(call: Question['call'], store: string, take: (zone: Zone | null) => void): boolean {
  if (!core || faulted('get', core.get(exchange_bytes))) return false
  return aside_ask({ call, input: round_input.slice(), store, state: exchange.slice(), frame: framed }, (o) => take(o && zoned(o)))
}

function ladder_lay(shooter: Aimed, target: Aimed, still: boolean): void {
  const r = round_input
  r[0] = shooter.position.x
  r[1] = shooter.position.y
  r[2] = shooter.position.z
  r[3] = shooter.velocity.x
  r[4] = shooter.velocity.y
  r[5] = shooter.velocity.z
  r[6] = target.position.x
  r[7] = target.position.y
  r[8] = target.position.z
  r[9] = target.velocity.x
  r[10] = target.velocity.y
  r[11] = target.velocity.z
  r[12] = still ? 1 : 0
}

/** round_ladder_aside is round_ladder worked out by the second core while the
 *  game goes on: take is handed the zone when it comes. False, with take never
 *  called, where there is no second core and the caller must work it out here. */
export function round_ladder_aside(shooter: Aimed, target: Aimed, store: string, take: (zone: Zone | null) => void): boolean {
  ladder_lay(shooter, target, false)
  return asked('round_ladder', store, take)
}

export function round_ladder(
  shooter: Aimed,
  target: Aimed,
  store: string,
  still = false // judged in still air, as the BVR start's separation is, not the pilot's
): Zone | null {
  if (!core) return null
  ladder_lay(shooter, target, still)
  if (faulted('round_ladder', core.round_ladder(round_input_bytes, round_output_bytes, store))) return null
  return zoned(round_output)
}

// round_predict (#309) is the fire control's forecast for one of the pilot's
// rounds in flight (world round.Predict): the seconds until its seeker goes
// active and until it arrives, -1 for either it never comes to, from a round
// flown on from where it is, time seconds after it left launch, against the track
// flying straight on. null before the core has booted, and from a call the
// core failed: the output words are shared with the other round calls, and
// would be another call's.
export function round_predict(
  round: Aimed & { time: number; launch?: Aimed['position'] },
  track: Aimed,
  store: string
): { active: number; impact: number } | null {
  if (!core?.round_predict) return null
  const r = round_input
  r[0] = round.position.x
  r[1] = round.position.y
  r[2] = round.position.z
  r[3] = round.velocity.x
  r[4] = round.velocity.y
  r[5] = round.velocity.z
  r[6] = round.time
  r[7] = track.position.x
  r[8] = track.position.y
  r[9] = track.position.z
  r[10] = track.velocity.x
  r[11] = track.velocity.y
  r[12] = track.velocity.z
  const launch = round.launch ?? round.position
  r[13] = launch.x
  r[14] = launch.y
  r[15] = launch.z
  if (faulted('round_predict', core.round_predict(round_input_bytes, round_output_bytes, store))) return null
  return { active: round_output[0], impact: round_output[1] }
}

// joust_opening is a BVR joust's start (#46), drawn from a seed by the same Go
// the world server draws a match's with: each end's block, speed and flank off
// the line between them (the first the player's; #319), the separation, and
// the line's bearing from east toward +z (#295). The player's end is the one
// nearer the carrier his aircraft flies from, and both are clear of the enemy's
// destroyers, those not yet opened to everyone too where developer has them at
// sea. null before the core has booted.
export function joust_opening(
  seed: number,
  aircraft: string,
  developer: boolean
): {
  altitude: [number, number]
  speed: [number, number]
  flank: [number, number]
  apart: number
  bearing: number
} | null {
  if (!core || !core.joust_opening) return null
  round_input[0] = seed
  round_output[5] = 0 // a core built before #295 writes five words: its line is the classic east-west one
  round_output[6] = round_output[7] = NaN // and one built before #319 six: both ends share the first's speed and flank
  if (faulted('joust_opening', core.joust_opening(round_input_bytes, round_output_bytes, aircraft, developer))) return null
  const o = round_output
  const shared = Number.isNaN(o[6])
  return { altitude: [o[0], o[1]], speed: [o[2], shared ? o[2] : o[6]], flank: [o[3], shared ? o[3] : o[7]], apart: o[4], bearing: o[5] }
}

// heater_ladder is a heat-seeker's launch zone in the AMRAAM's shape (#47): Rmax
// the outermost arrival range against the target flying on as now, capped by
// seeker lock at this aspect; escape the no-escape rung; minimum the arming
// floor.
export function heater_ladder(
  shooter: Aimed,
  target: Aimed,
  swing: { x: number; y: number; z: number },
  lit: number,
  store: string
): Zone | null {
  if (!core?.heater_ladder) return null
  heater_lay(shooter, target, swing, lit)
  if (faulted('heater_ladder', core.heater_ladder(round_input_bytes, round_output_bytes, store))) return null
  return zoned(round_output)
}

function heater_lay(shooter: Aimed, target: Aimed, swing: { x: number; y: number; z: number }, lit: number): void {
  ladder_lay(shooter, target, false)
  const r = round_input
  r[12] = swing.x
  r[13] = swing.y
  r[14] = swing.z
  r[15] = lit
}

/** heater_ladder_aside is heater_ladder worked out by the second core, as
 *  round_ladder_aside is round_ladder. */
export function heater_ladder_aside(shooter: Aimed, target: Aimed, swing: { x: number; y: number; z: number }, lit: number, store: string, take: (zone: Zone | null) => void): boolean {
  heater_lay(shooter, target, swing, lit)
  return asked('heater_ladder', store, take)
}

// round_distract offers the seeker a chaff bloom (#29). The core's doppler
// gate decides: a jet beaming the cloud seduces it, whatever is behind him
// (#258), and any other the velocity gate rejects. Returns whether it took.
export function round_distract(
  slot: number,
  bloom: { x: number; y: number; z: number },
  truth: Aimed
): boolean {
  if (!core) return false
  const r = round_input
  r[0] = slot
  r[1] = bloom.x
  r[2] = bloom.y
  r[3] = bloom.z
  r[4] = truth.position.x
  r[5] = truth.position.y
  r[6] = truth.position.z
  r[7] = truth.velocity.x
  r[8] = truth.velocity.y
  r[9] = truth.velocity.z
  r[10] = truth.laden ?? 0
  return core.round_distract(round_input_bytes, truth.aircraft ?? '') === true
}

// round_dazzle puts a heat-seeker's seeker on a flare at a point, the roll for it
// made (decoy.ts). It looks for the jet again when the flare has burnt out.
export function round_dazzle(slot: number, flare: { x: number; y: number; z: number }): boolean {
  if (!core) return false
  const r = round_input
  r[0] = slot
  r[1] = flare.x
  r[2] = flare.y
  r[3] = flare.z
  return core.round_dazzle(round_input_bytes) === true
}

export function round_drop(slot: number): void {
  if (!core) return
  round_input[0] = slot
  core.round_drop(round_input_bytes)
}

// A remote's pose, as the pilot's core lays its wake: its slot, where it is,
// its attitude (w, x, y, z), its velocity over the ground and its load factor.
export interface WakePose {
  slot: number
  position: readonly [number, number, number]
  attitude: readonly [number, number, number, number]
  velocity: readonly [number, number, number]
  g: number
  reheat: number // 0..1
  aircraft: string // the type, as the catalogue names it
}
const WAKE_POSE = 13 // words per pose, the order the core reads them in
let wake_poses = new Float64Array(WAKE_POSE * 8)

// flight_wake_shed lays a match's remote jets' wakes in the pilot's core from
// their poses, so the pilot flies through them as the server's own model of
// his jet does. The core lays a mark no more often than five times a second
// however often it is called.
export function flight_wake_shed(poses: readonly WakePose[]): void {
  if (!core?.wake_shed || poses.length === 0) return
  if (wake_poses.length < poses.length * WAKE_POSE)
    wake_poses = new Float64Array(poses.length * WAKE_POSE)
  poses.forEach((p, k) => {
    wake_poses.set(
      [p.slot, ...p.position, ...p.attitude, ...p.velocity, p.g, p.reheat],
      k * WAKE_POSE
    )
  })
  const error = core.wake_shed(
    poses.length,
    new Uint8Array(wake_poses.buffer, 0, poses.length * WAKE_POSE * 8),
    poses.map((p) => p.aircraft).join(',')
  )
  if (error) console.error('flight wake:', error)
}

// flight_wind is the air's own velocity at a point, on the jet's clock: the
// wind the weapons fly through, and what they shed drifts in (flight.Wind) -
// the mission's weather, and in a match the server's. Still air before the
// core has a mission, or from a core that predates it.
const wind_words = new Float64Array(3)
const wind_in = new Uint8Array(wind_words.buffer)
const wind_out = new Float64Array(3)
const wind_out_bytes = new Uint8Array(wind_out.buffer)
export function flight_wind(
  x: number,
  y: number,
  z: number
): { x: number; y: number; z: number } {
  if (!core?.wind) return { x: 0, y: 0, z: 0 }
  wind_words[0] = x
  wind_words[1] = y
  wind_words[2] = z
  if (faulted('wind', core.wind(wind_in, wind_out_bytes))) return { x: 0, y: 0, z: 0 }
  return { x: wind_out[0], y: wind_out[1], z: wind_out[2] }
}

// flight_drift is how the clouds based at a height over the sea move, east and
// south: the wind at their bases, as the core moves the air in them. Still
// before the core has a mission, or from a core that predates it.
export function flight_drift(base: number): { x: number; z: number } {
  if (!core?.drift || faulted('drift', core.drift(base, wind_out_bytes))) return { x: 0, z: 0 }
  return { x: wind_out[0], z: wind_out[2] }
}

// flight_footing is the velocity of the surface under a point, on the jet's
// clock, as the core's gear meets it: the deck's own on the carrier, which a
// jet spotted on a ship under way starts with. Still before the core has a
// mission, or from a core that predates it.
const footing_words = new Float64Array(3)
const footing_in = new Uint8Array(footing_words.buffer)
const footing_out = new Float64Array(3)
const footing_out_bytes = new Uint8Array(footing_out.buffer)
export function flight_footing(
  x: number,
  y: number,
  z: number
): { x: number; y: number; z: number } {
  if (!core?.footing) return { x: 0, y: 0, z: 0 }
  footing_words[0] = x
  footing_words[1] = y
  footing_words[2] = z
  if (faulted('footing', core.footing(footing_in, footing_out_bytes))) return { x: 0, y: 0, z: 0 }
  return { x: footing_out[0], y: footing_out[1], z: footing_out[2] }
}

// Debris (world battle/debris.go): a kill's wreckage, laid where the jet fell,
// that strikes the pilot's jet if it flies through the pieces while they are
// still close together. flight_debris_lay lays it; flight_debris_meet, called
// after each frame, rolls the jet against it over the time the frame stepped
// and returns the strikes, the battle event mask and where the pieces landed
// in the body frame. Null from a core without debris.
const debris_words = new Float64Array(6)
const debris_out = new Float64Array(3 + 3 * 8)
export function flight_debris_lay(
  position: { x: number; y: number; z: number },
  velocity: { x: number; y: number; z: number }
): void {
  if (!core?.debris_lay) return
  debris_words.set([position.x, position.y, position.z, velocity.x, velocity.y, velocity.z])
  const error = core.debris_lay(new Uint8Array(debris_words.buffer))
  if (error) console.error('flight debris:', error)
}
export function flight_debris_meet(): {
  strikes: number
  mask: number
  impacts: { x: number; y: number; z: number }[]
} | null {
  if (!core?.debris_meet) return null
  const strikes = core.debris_meet(new Uint8Array(debris_out.buffer))
  if (typeof strikes === 'string') {
    console.error('flight debris:', strikes)
    return null
  }
  const impacts = []
  for (let h = 0; h < debris_out[2]; h++)
    impacts.push({ x: debris_out[3 + h * 3], y: debris_out[4 + h * 3], z: debris_out[5 + h * 3] })
  return { strikes: debris_out[0], mask: debris_out[1], impacts }
}

// Bombs (world battle/bomb.go, #36): each bomb released falls in the core, by
// the Go the world server flies it with. flight_bomb_drop releases the pilot's
// own from a station, with the program's fuzing and drag (delivery.ts names);
// false when the jet does not carry that store there. flight_bomb_copy copies
// one another host released, from the state it left at and the match's clock
// then, with a safe fuze and its tail opening if the server says it does: a
// match's server says where it burst. Both take the point a guided weapon is to
// make, where the jet gave it one, and never the point it flies to: each host
// puts the weapon's own error on that point from the match's seed and the
// weapon's number, and so flies the path the server flies. flight_bomb_fall flies them
// all on by dt and tells how each stands; a bomb done is told once and gone.
// False and null from a core without bombs.
export const BOMB_FALLING = 0
export const BOMB_BURST = 1 // and 2 a dud (world wasm bomb.go), which the engine reads as any fate past these
export const BOMBS_TOLD = 64 // the most bombs the core flies as copies, world wasm bomb.go bomb_copies; bomb_out holds as many at first
const BOMB_RECORD = 13 // world wasm bomb.go bomb_record
const bomb_words = new Float64Array(14) // world wasm bomb.go copied: the last word is the laser code
let bomb_out = new Float64Array(1 + BOMBS_TOLD * BOMB_RECORD)
export interface Bomb {
  number: number
  position: { x: number; y: number; z: number }
  velocity: { x: number; y: number; z: number }
  fate: number
  aloft: boolean // it met a jet it struck in the air, not the ground or the sea
  crater: [number, number] | null // the crater its burst dug in the ground, radius and depth, m
  open: number // how far its retarding tail stands open, 0 to 1
  burning: boolean // a missile whose motor burns
}
export function flight_bomb_drop(
  entry: string,
  number: number,
  mechanical: string,
  electronic: string,
  drag: string,
  code: number,
  aim?: { x: number; y: number; z: number } | null
): boolean {
  if (!core?.bomb_drop) return false
  const done = aim
    ? core.bomb_drop(entry, number, mechanical, electronic, drag, code, aim.x, aim.y, aim.z)
    : core.bomb_drop(entry, number, mechanical, electronic, drag, code)
  if (typeof done === 'string') console.error('flight bomb:', done)
  return done === true
}
export function flight_bomb_copy(
  number: number,
  position: { x: number; y: number; z: number },
  velocity: { x: number; y: number; z: number },
  clock: number,
  shooter: number,
  store: string,
  retarded = false,
  aim?: { x: number; y: number; z: number } | null,
  pop = false,
  code = 0
): boolean {
  if (!core?.bomb_copy) return false
  const point = aim ?? { x: NaN, y: NaN, z: NaN }
  bomb_words.set([number, position.x, position.y, position.z, velocity.x, velocity.y, velocity.z, clock, shooter, retarded ? 1 : 0, point.x, point.y, point.z, code])
  const done = core.bomb_copy(new Uint8Array(bomb_words.buffer), store, pop)
  if (typeof done === 'string') console.error('flight bomb:', done)
  return done === true
}
// The core tells as many bombs as bomb_out holds and answers how many it had
// no room for (#561): those are asked for at once, with a step of nothing and
// room for them, so none falling goes undrawn and no burst goes untold. The
// second answer has room for everything, and tells again where the falling
// bombs the first told are, so a bomb's last word stands.
// spot is the point the jet is holding its laser spot on, which every laser
// weapon of its own in the air flies to while it goes on being given and loses
// as soon as it stops. Left out, nothing is lasing: a Paveway in the air then
// has nothing to steer by and falls on from where it lost the light, which is
// what the pilot undesignating does to it.
// others is where the OTHER pilots hold their spots, [slot, x, y, z, code] each, which the core matches against each
// copy's shooter and its own laser code (world air.go spots, lit): a host flies another jet's laser weapon as a copy of
// its own and cannot otherwise know the path the server flies it. It rides behind the ownship's own spot, so a call that
// holds none still passes three words for it: NaN is how "none" arrives, as it does at a release.
export function flight_bomb_fall(dt: number, spot?: { x: number; y: number; z: number } | null, others?: number[]): Bomb[] | null {
  if (!core?.bomb_fall) return null
  const out = new Map<number, Bomb>()
  for (let step = dt, ask = 0; ask < 2; step = 0, ask++) {
    const held = spot ?? { x: NaN, y: NaN, z: NaN }
    const left = others
      ? core.bomb_fall(step, new Uint8Array(bomb_out.buffer), held.x, held.y, held.z, others)
      : spot
        ? core.bomb_fall(step, new Uint8Array(bomb_out.buffer), spot.x, spot.y, spot.z)
        : core.bomb_fall(step, new Uint8Array(bomb_out.buffer))
    if (typeof left === 'string') {
      console.error('flight bomb:', left)
      return null
    }
    const count = bomb_out[0]
    for (let k = 0; k < count; k++) {
      const at = 1 + k * BOMB_RECORD
      out.set(bomb_out[at], {
        number: bomb_out[at],
        position: { x: bomb_out[at + 1], y: bomb_out[at + 2], z: bomb_out[at + 3] },
        velocity: { x: bomb_out[at + 4], y: bomb_out[at + 5], z: bomb_out[at + 6] },
        fate: bomb_out[at + 7],
        aloft: bomb_out[at + 8] > 0.5,
        crater: bomb_out[at + 9] > 0 ? [bomb_out[at + 9], bomb_out[at + 10]] : null,
        open: bomb_out[at + 11],
        burning: bomb_out[at + 12] > 0.5,
      })
    }
    if (!(left > 0)) break
    bomb_out = new Float64Array(1 + (count + left) * BOMB_RECORD)
  }
  return [...out.values()]
}

// flight_bomb_pieces is where the pieces of single player's cluster bombs that
// have opened since it was last called land, by their bomb's number: positions
// and the seconds until each does (world battle.Scatter).
export interface Piece {
  x: number
  y: number
  z: number
  delay: number // s
}
const piece_out = new Float64Array(1 + 5 * 256)
export function flight_bomb_pieces(): Map<number, Piece[]> {
  const out = new Map<number, Piece[]>()
  if (!core?.bomb_pieces) return out
  for (let left: number | string = 1; left; ) {
    left = core.bomb_pieces(new Uint8Array(piece_out.buffer))
    if (typeof left === 'string') {
      console.error('flight bomb:', left)
      break
    }
    if (!piece_out[0]) break
    for (let k = 0, at = 1; k < piece_out[0]; k++, at += 5) {
      const pieces = out.get(piece_out[at]) ?? []
      pieces.push({ x: piece_out[at + 1], y: piece_out[at + 2], z: piece_out[at + 3], delay: piece_out[at + 4] })
      out.set(piece_out[at], pieces)
    }
  }
  return out
}

// flight_bomb_harm judges single player's bombs against the pilot's jet and the
// bandit for a step of dt (world wasm bomb.go bomb_harm, #33): each falling
// bomb's step against them, and each burst's blast and fragments, as the world
// server judges a match's. For each jet: whether the blast killed it, the
// strikes it took, the event mask (battle_progress's bits) and who harmed it
// (0 the pilot, 1 the bandit, -1 nobody), or which ship's shells did, by her
// number, -1 for none; where the bandit was struck, in its
// body frame; and how many bursts are still spreading. The pilot's damage
// flows through the model. Null from a core without bombs.
const IMPACT_POINTS = 8 // world battle.ImpactPoints
const HARMED = 10 + 3 * IMPACT_POINTS // world wasm bomb.go harmed
const harm_input = new Float64Array(13)
const harm_output = new Float64Array(HARMED)
export interface Harm {
  kill: boolean
  hits: number
  mask: number
  by: number
  ship: number
}
const CREW = 128 // world ships.Crew: a ship's rounds are hers under this plus her number
export function flight_bomb_harm(
  dt: number,
  invulnerable: boolean,
  bandit: Aim | null
): { own: Harm; bandit: Harm; impacts: { x: number; y: number; z: number }[]; clouds: number } | null {
  if (!core?.bomb_harm) return null
  harm_input.fill(0)
  harm_input[0] = dt
  harm_input[1] = invulnerable ? 1 : 0
  if (bandit) {
    harm_input.set([1, bandit.position.x, bandit.position.y, bandit.position.z, bandit.quaternion.w, bandit.quaternion.x, bandit.quaternion.y, bandit.quaternion.z,
      bandit.velocity?.x ?? 0, bandit.velocity?.y ?? 0, bandit.velocity?.z ?? 0], 2)
  }
  const done = core.bomb_harm(new Uint8Array(harm_input.buffer), new Uint8Array(harm_output.buffer))
  if (typeof done === 'string') {
    console.error('flight bomb:', done)
    return null
  }
  const o = harm_output
  const harm = (at: number): Harm => ({ kill: o[at] > 0, hits: o[at + 1], mask: o[at + 2], by: o[at + 3], ship: o[at + 3] >= CREW ? o[at + 3] - CREW : -1 })
  const impacts = []
  for (let k = 0; k < Math.min(o[8], IMPACT_POINTS); k++) impacts.push({ x: o[9 + 3 * k], y: o[10 + 3 * k], z: o[11 + 3 * k] })
  return { own: harm(0), bandit: harm(4), impacts, clouds: o[HARMED - 1] }
}

// flight_bomb_predict is the fall a bomb released now from the pilot's station
// would fly onto the level the aiming takes the ground for (its altitude, m),
// as the release then flies it (battle.Predict): where it meets the level, its
// time of fall, s, whether its fuze has armed there, how far the jet
// recovering from the release clears its fragments as it bursts, m (negative
// within them), and whether that recovery meets the level first
// (battle.Escape). Null when the station does not hold the store, the fall
// meets nothing, or the core has no bombs. slant, for a rocket, is how far from the
// jet the aiming looks, m: one that meets no level nearer is told where it is then.
export interface Fall {
  impact: { x: number; y: number; z: number }
  time: number
  armed: boolean
  clear: number
  low: boolean
}
const predict_out = new Float64Array(7)
export function flight_bomb_predict(entry: string, mechanical: string, electronic: string, drag: string, level: number, slant?: number): Fall | null {
  if (!core?.bomb_predict) return null
  const done = core.bomb_predict(entry, mechanical, electronic, drag, level, new Uint8Array(predict_out.buffer), slant)
  if (typeof done === 'string') console.error('flight bomb:', done)
  if (done !== true) return null
  const o = predict_out
  return { impact: { x: o[0], y: o[1], z: o[2] }, time: o[3], armed: o[4] === 1, clear: o[5], low: o[6] === 1 }
}

// flight_wake reports what the pilot's core was handed on its last frame - how
// many pieces of wake, and the air they induce at the jet's CG, m/s - and how
// many jets have a wake laid in it. Null before the core is up.
export function flight_wake(): {
  pieces: number
  swirl: [number, number, number]
  trails: number
} | null {
  const raw = core?.wake_state?.()
  if (!raw) return null
  const parsed = JSON.parse(raw) as {
    Pieces: number
    Swirl: number[]
    Trails: number
  }
  return {
    pieces: parsed.Pieces,
    swirl: [parsed.Swirl[0], parsed.Swirl[1], parsed.Swirl[2]],
    trails: parsed.Trails,
  }
}

// flight_stores sets the attached-store bitmask over the airframe's points
// (bit i = point i) and the fitting that says which store each point
// carries (stores.ts fitting): the engine asserts the flown loadout and
// clears bits as stores depart, dropping their mass and carriage drag in the
// core. Tanks fill on the off-to-on transition and clamp on departure. The
// fitting is the text the core reads, and crosses only when it is not the one
// the model already holds; without one the core keeps its own. spent is how many of
// what it holds each point's dispenser has let go (stores.ts spent), as text too, or
// '' for all of them full.
export function flight_stores(mask: number, fitting?: string, spent = ''): void {
  if (!core) return
  const fresh = fitting !== undefined && fitting !== stores_mounted
  const answer = core.stores(mask, fresh ? fitting : undefined, spent)
  if (fresh && answer === '') stores_mounted = fitting
}

// flight_catalog reads the named aircraft's fitment catalog from the core:
// a row per store per point, with its mask bit, its store's index, its
// mass/drag/fuel as it hangs there; the point count; the bare jet's entries;
// and the internal fuel capacity and empty mass for gross-weight arithmetic.
export function flight_catalog(aircraft: string): {
  stores: Fitment[]
  points: number
  default: string[]
  internal: number
  empty: number
} | null {
  const raw = core?.catalog(aircraft)
  if (!raw) return null
  try {
    return JSON.parse(raw) as {
      stores: Fitment[]
      points: number
      default: string[]
      internal: number
      empty: number
    }
  } catch {
    return null
  }
}

// flight_approach places the model on a trimmed on-speed descent - the landing
// spawn. The glideslope is in DEGREES below the horizon; it returns the
// throttle holding the trim, so the client's lever starts where the core put
// the engines.
export function flight_approach(
  x: number,
  y: number,
  z: number,
  dx: number,
  dz: number,
  slope: number,
  fuel: number
): number {
  return (core?.approach(x, y, z, dx, dz, slope, fuel) as number) ?? 0
}

// flight_power reports the throttle and the true airspeed, m/s, of an
// on-speed path of `slope` degrees below the horizon at an altitude (m), for
// the jet as it is now - its weight, stores and damage - as flight_approach
// would trim them: the book a scripted pilot flies the approach's power from.
// The flying state is untouched. Null before the core is up, or on a core
// that predates it.
export function flight_power(altitude: number, slope: number): { throttle: number; speed: number } | null {
  const result = core?.power?.(altitude, slope)
  if (!Array.isArray(result) || !(result[1] > 0)) return null
  return { throttle: result[0], speed: result[1] }
}

// flight_climb reports the best steady climb on military power at an altitude
// (m) for the jet as it is now - its weight, stores and damage: the true and
// calibrated airspeeds, m/s, and the rate of climb, m/s. The FPAS prompts the
// calibrated one on the HUD (NATOPS 2.3.1.1.8). Null before the core is up, and
// where there is no climb to be had.
export function flight_climb(altitude: number): { speed: number; rate: number; calibrated: number } | null {
  const result = core?.climb?.(altitude)
  if (!Array.isArray(result) || !(result[1] >= 0)) return null
  return { speed: result[0], rate: result[1], calibrated: result[2] }
}

// flight_cruise reports trimmed level flight on dry power at an altitude (m)
// and Mach number for the jet as it is now - its weight, stores and damage:
// the fuel flow of all engines, kg/s, and the true airspeed, m/s. The FPAS
// page searches it for the best Mach and the optimum cruise (NATOPS 2.3.1.1).
// Null before the core is up, and where the jet cannot fly level on dry power.
export function flight_cruise(
  altitude: number,
  mach: number
): { flow: number; speed: number } | null {
  const result = core?.cruise?.(altitude, mach)
  if (!Array.isArray(result) || !(result[0] >= 0)) return null
  return { flow: result[0], speed: result[1] }
}
