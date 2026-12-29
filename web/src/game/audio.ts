// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Game audio (#73): synthesized - continuous sources (engines, wind, fires) as
// live Web Audio graphs modulated per frame from the flight core, one-shots
// synthesised into buffers at startup. What makes a noise out in the world is
// heard as it was when its sound left it (hearing.ts). What is recorded is
// speech: each jet's voice alerts (voices.ts) and the tanker crew, spoken on a
// computer and decoded when the context is built, and an aircraft's own sounds.
// The context starts suspended until the first user gesture; every entry point
// is safe to call before init or with audio off.
import type { Condition } from './voice'
import { airstream, airstream_shape } from './airstream'
import { type Rhythm, sound } from './buffet'
import { carried } from './carried'
import { type Alarm, H125, type Rotorcraft, sounding, TONES, voiced, type Voiced } from './rotorcraft'
import { cues, flutter, type Heard, LENGTHS, type Motor, MOTORS, rush, SHAPES } from './cabin'
import { arrival, dulled, type Place, speed as pace_of_sound, Track } from './hearing'
import { coloured, laid, looping, RATE } from './noise'
import { blades_shape, exhaust_shape, LOOP, mix, type Sound } from './piston'
import { BOOM, boom_shape, boomed, detonation_shape, lasts, type Medium, motor_shape, ROLL, roll_shape, rolling, sized, SIZES, SPLASH, splash_shape, splashed } from './report'
import { type Aboard, aboard, type Aloud, aloud, engine, LIT, lit_shape, type Working } from './turbofan'

let context: AudioContext | null = null
let master: GainNode | null = null
let enabled = true
// Mixer buses (#73): every voice routes through one; the menu's Sound tab
// drives the levels (0..1). Master multiplies into the enable ramp.
const BUSES = [
  'engine',
  'aircraft',
  'weapons',
  'environment',
  'alerts',
] as const
type Bus = (typeof BUSES)[number]
const buses: Partial<Record<Bus, GainNode>> = {}
const levels: Record<string, number> = {
  master: 1,
  engine: 1,
  aircraft: 1,
  weapons: 1,
  environment: 1,
  alerts: 1,
}
// one-shot routing
const SHOT_BUS: Record<string, Bus> = {
  gun: 'weapons',
  gunspin: 'weapons',
  spinup: 'weapons',
  explosion: 'weapons',
  launch: 'weapons',
  flare: 'weapons',
  flyby: 'weapons',
  boom: 'environment',
  splash: 'environment',
  lit: 'engine',
  hit: 'aircraft',
  catapult: 'aircraft',
  trap: 'aircraft',
  touchdown: 'aircraft',
  servo: 'aircraft',
  eject: 'aircraft',
  rocket: 'aircraft',
  taut: 'aircraft',
  opening: 'aircraft',
  drop: 'aircraft',
  pump: 'aircraft',
  lock: 'aircraft',
  door: 'aircraft',
  caution: 'alerts',
  horn: 'alerts',
  law: 'alerts',
}
function bus(name: Bus): GainNode {
  return buses[name] ?? (master as GainNode)
}
// audio_volumes applies the menu mix (values 0..100); cheap enough per frame.
export function audio_volumes(
  volume: Record<string, number> | undefined
): void {
  if (!context) return
  for (const name of ['master', ...BUSES]) {
    const v =
      volume && volume[name] !== undefined ? Number(volume[name]) / 100 : 1
    if (levels[name] !== v) {
      levels[name] = v
      if (name === 'master') {
        if (master && enabled) master.gain.setTargetAtTime(v, now(), 0.05)
      } else buses[name as Bus]?.gain.setTargetAtTime(v, now(), 0.05)
    }
  }
}

// Continuous voices, built once.
interface Voice {
  gain: GainNode
  tune?: (value: number) => void
}
// The player's own jet engines as they are heard in the seat, for the aircraft flown.
let seat: { voice: Aboard; kind: string } | null = null
let seeker: {
  carrier: OscillatorNode
  second: OscillatorNode
  chop: OscillatorNode
  depth: GainNode
  chopped: GainNode
  gain: GainNode
} | null = null
let alr: { osc: OscillatorNode; gain: GainNode } | null = null
let ident: { osc: OscillatorNode; gain: GainNode } | null = null
let pickle: { osc: OscillatorNode; gain: GainNode } | null = null
let departure: { osc: OscillatorNode; gain: GainNode } | null = null
let wind: {
  source: AudioBufferSourceNode
  filter: BiquadFilterNode
  gain: GainNode
} | null = null
let buffet: (Voice & { wobble: OscillatorNode; hum: BiquadFilterNode; tone: GainNode }) | null = null
let fire: Voice | null = null
let deck: Voice | null = null

// Pre-rendered one-shot buffers.
const shots: Record<string, AudioBuffer> = {}
// The jet's voice alerts, by what sets each off.
let alerts: Recordings<Condition> = {}
const voices = new Map<Condition, AudioBuffer>()
// A helicopter's rotors and turbine (rotorcraft.ts), made the first time one is flown, and its warning tone.
let rotors: Voiced | null = null
let tone: { source: OscillatorNode; gain: GainNode } | null = null
// An aircraft's own recordings, by the names its cockpit calls them (station.ts).
let brought: Readonly<Record<string, string>> = {}
const sounds = new Map<string, AudioBuffer>()

// A piston engine's loops (piston.ts), made the first time one is flown.
interface Piston {
  blades: number
  exhaust: { source: AudioBufferSourceNode; gain: GainNode }
  propeller: { source: AudioBufferSourceNode; gain: GainNode }
  muffle: BiquadFilterNode
}
let piston: Piston | null = null
// A light aircraft's motors (cabin.ts), and its canopy overhead, made the first time
// one is flown; and how long ago its parachute was last known to be pulled.
let motors: Record<Motor, GainNode> | null = null
let canopy: GainNode | null = null
let pulled = 0
let ecs: { gain: GainNode } | null = null
let ecsOn = false
let gunFiring = false
let plant: GainNode | null = null
let interior: GainNode | null = null
let exterior: GainNode | null = null
let exteriorPan: PannerNode | null = null
let sea: { gain: GainNode } | null = null
let outsideView = false
let seaOn = false
let lit = false // the player's own reheat
const heat = new Map<string, boolean>()
let gunLoop: AudioBufferSourceNode | null = null
let gunGain: GainNode | null = null
const outdoors: Partial<Record<Bus, { canopy: BiquadFilterNode; gain: GainNode }>> = {}

// A long looping noise buffer shared by every noise-based voice.
let noiseBuffer: AudioBuffer | null = null
let brownBuffer: AudioBuffer | null = null

const smooth = 0.06 // setTargetAtTime constant for per-frame parameter moves

function now(): number {
  return context ? context.currentTime : 0
}

// gesture starts (or resumes) the context — call from any input handler.
export function audio_gesture(): void {
  if (!enabled) return
  if (!context) build()
  if (context && context.state === 'suspended') void context.resume()
}

// audio_state reports the context's live condition for the developer probe
// (#55): whether it exists, whether it is running, and the enable flag.
export function audio_state(): {
  context: string
  enabled: boolean
  ecs: boolean
  gun: boolean
  outside: boolean
  hot: number
  sea: boolean
  voices: number
} {
  return {
    context: context ? context.state : 'none',
    enabled,
    ecs: ecsOn,
    gun: gunFiring,
    outside: outsideView,
    hot: [...heat.values()].filter(Boolean).length,
    sea: seaOn,
    voices: [...sources.values()].filter((s) => s.voice).length,
  }
}

let lastEnable: boolean | null = null
export function audio_enable(on: boolean): void {
  if (on !== lastEnable) {
    lastEnable = on
    enabled = on
    if (master) master.gain.setTargetAtTime(on ? levels.master : 0, now(), 0.05)
  }
  // State enforcement runs UNCONDITIONALLY (no early return): if anything ever
  // resumes the context while disabled, the next frame re-suspends it — belt
  // and braces against any resume path the guards miss.
  if (!on && context && context.state === 'running') void context.suspend()
  if (on && context && context.state === 'suspended') void context.resume()
}

// ---------------------------------------------------------------- builders

// noise is a long loop, white or brown, that runs into its own start.
function noise(brown: boolean): AudioBuffer {
  const c = context as AudioContext
  return laid(c, brown ? 'brown' : 'white', (d) =>
    coloured(d, RATE, brown ? (pitch) => -10 * Math.log10(1 + (pitch / 150) ** 2) : () => 0, brown ? 0.2 : 0.577, brown ? 1 : 2)
  )
}

function looper(buffer: AudioBuffer): AudioBufferSourceNode {
  const c = context as AudioContext
  const source = c.createBufferSource()
  source.buffer = buffer
  source.loop = true
  source.start()
  return source
}

function build(): void {
  try {
    context = new AudioContext()
  } catch {
    enabled = false
    return
  }
  const c = context
  master = c.createGain()
  master.gain.value = enabled ? levels.master : 0
  // The mix is built hot: full afterburner alone peaked at -0.7 dBFS, so any
  // alert on top of it clipped. The headroom stage takes 9 dB off everything
  // after the Sound sliders (0.33, less the limiter's 0.56 dB of make-up
  // gain), and the limiter only catches what still stacks past full scale,
  // such as a voice alert over the gun and the burner.
  const headroom = c.createGain()
  headroom.gain.value = 0.33
  const limiter = c.createDynamicsCompressor()
  limiter.threshold.value = -1
  limiter.knee.value = 0
  limiter.ratio.value = 20
  limiter.attack.value = 0.003
  limiter.release.value = 0.25
  master.connect(headroom).connect(limiter).connect(c.destination)
  for (const name of BUSES) {
    const g = c.createGain()
    g.gain.value = levels[name]
    g.connect(master)
    buses[name] = g
  }
  noiseBuffer = noise(false)
  brownBuffer = noise(true)
  // What sounds out in the world comes through the canopy, or in an outside view
  // straight to the ear.
  for (const name of ['weapons', 'environment'] as const) {
    const canopy = c.createBiquadFilter()
    canopy.type = 'lowpass'
    canopy.frequency.value = CANOPY
    const gain = c.createGain()
    canopy.connect(gain).connect(bus(name))
    outdoors[name] = { canopy, gain }
  }

  // A propeller's engine and a helicopter's feed one node, which reaches the
  // engine bus through the interior path (the cockpit's close, smooth balance)
  // or the exterior panner (the chase and flypast perspective, panned and
  // distance-faded). audio_view crossfades them. A jet's engines have a voice
  // for each (turbofan.ts).
  plant = c.createGain()
  interior = c.createGain()
  interior.gain.value = 1
  plant.connect(interior).connect(bus('engine'))
  exteriorPan = c.createPanner()
  exteriorPan.panningModel = 'equalpower'
  exteriorPan.distanceModel = 'inverse'
  exteriorPan.refDistance = 40
  exteriorPan.rolloffFactor = 0.6
  exteriorPan.maxDistance = 4000
  exterior = c.createGain()
  exterior.gain.value = 0
  plant.connect(exteriorPan).connect(exterior).connect(bus('engine'))

  // ECS: the environmental control system's steady air roar — the loudest
  // constant sound in a real fighter cockpit, engine start to shutdown. A
  // floor, not a feature: presence the dead-silent cockpit was missing.
  {
    const gain = c.createGain()
    gain.gain.value = 0
    const filter = c.createBiquadFilter()
    filter.type = 'bandpass'
    filter.frequency.value = 1400
    filter.Q.value = 0.4
    looper(noiseBuffer).connect(filter).connect(gain).connect(bus('aircraft'))
    ecs = { gain }
  }

  // Sea and wind over the deck: the parked carrier was silent.
  {
    const gain = c.createGain()
    gain.gain.value = 0
    const filter = c.createBiquadFilter()
    filter.type = 'bandpass'
    filter.frequency.value = 450
    filter.Q.value = 0.5
    looper(brownBuffer)
      .connect(filter)
      .connect(gain)
      .connect(bus('environment'))
    sea = { gain }
  }

  // The Sidewinder tone: a near-sine carrier amplitude-chopped by the reticle
  // spin. Measured (DCS F-14 + a Danish F-16 AIM-9M HUD tape): growl ≈700 Hz
  // carrier, ~64 Hz chop, harmonics ≤3%; lock ≈2,956 Hz warbled at ~242 Hz.
  // The rasp lives in the CHOP SHAPE: a real reticle lights the target spot
  // briefly per revolution, so the modulation is a train of NARROW PULSES —
  // a clean 50% square gate on a sine reads as a beeper, the ~30% pulse comb
  // is the growl. The pulse comes from thresholding the chop sine; a slow
  // wobble on the spin rate keeps it organic; a whisper of second harmonic
  // keeps the carrier from glassy purity.
  {
    const carrier = c.createOscillator()
    carrier.type = 'sine'
    carrier.frequency.value = 700
    const second = c.createOscillator()
    second.type = 'sine'
    second.frequency.value = 1400
    const secondGain = c.createGain()
    secondGain.gain.value = 0.12
    const chopped = c.createGain()
    chopped.gain.value = 0.12 // the pulse floor: mostly closed between reticle passes
    const chop = c.createOscillator()
    chop.type = 'sine'
    chop.frequency.value = 64 // the reticle spin
    const pulse = c.createWaveShaper()
    {
      const curve = new Float32Array(256)
      for (let i = 0; i < curve.length; i++) {
        const x = (i / (curve.length - 1)) * 2 - 1
        curve[i] = x > 0.4 ? 1 : 0 // ~30% duty: open only over the crest of the spin
      }
      pulse.curve = curve
    }
    const wobble = c.createOscillator()
    wobble.type = 'sine'
    wobble.frequency.value = 0.9 // the spin is never metronomic
    const wobbleDepth = c.createGain()
    wobbleDepth.gain.value = 3.5
    wobble.connect(wobbleDepth).connect(chop.frequency)
    const depth = c.createGain()
    depth.gain.value = 0.88
    chop.connect(pulse).connect(depth).connect(chopped.gain)
    const gain = c.createGain()
    gain.gain.value = 0
    carrier.connect(chopped)
    second.connect(secondGain).connect(chopped)
    chopped.connect(gain).connect(bus('weapons'))
    carrier.start()
    second.start()
    chop.start()
    wobble.start()
    seeker = { carrier, second, chop, depth, chopped, gain }
  }

  // Departure / AoA warning tone (NATOPS 2.8.2.5): a steady tone above 35°
  // AoA, and a pitch that rises with yaw rate from its 40°/s onset to the
  // 60°/s ceiling — the aural cue for the one departure the FCS does not
  // prevent (#53).
  {
    const osc = c.createOscillator()
    osc.type = 'sawtooth'
    osc.frequency.value = 500
    const gain = c.createGain()
    gain.gain.value = 0
    osc.connect(gain).connect(bus('alerts'))
    osc.start()
    departure = { osc, gain }
  }

  // RWR warble (#28, #241): two pitches alternating in the headset while an
  // STT holds us, slow for a lock and fast while a threat engages us —
  // deliberately nothing like the Sidewinder's smooth lock tone, because the
  // two say opposite things about who is about to die.
  {
    const osc = c.createOscillator()
    osc.type = 'triangle'
    osc.frequency.value = 1150
    const gain = c.createGain()
    gain.gain.value = 0
    osc.connect(gain).connect(bus('alerts'))
    osc.start()
    alr = { osc, gain }
  }

  // The TACAN's identity (communication.ts IDENT): its 1350 Hz tone, keyed in Morse by audio_tacan.
  {
    const osc = c.createOscillator()
    osc.type = 'sine'
    osc.frequency.value = 1350
    const gain = c.createGain()
    gain.gain.value = 0
    osc.connect(gain).connect(bus('alerts'))
    osc.start()
    ident = { osc, gain }
  }

  // The release tone (#22): the stores page's TONE option, a steady tone over a radio while the weapon release button
  // is held. The pitch is ours: the guide gives none.
  {
    const osc = c.createOscillator()
    osc.type = 'sine'
    osc.frequency.value = 1000
    const gain = c.createGain()
    gain.gain.value = 0
    osc.connect(gain).connect(bus('alerts'))
    osc.start()
    pickle = { osc, gain }
  }

  // Airflow: the canopy's own skin of air (airstream.ts), through a lowpass that
  // opens with speed.
  {
    const gain = c.createGain()
    gain.gain.value = 0
    const filter = c.createBiquadFilter()
    filter.type = 'lowpass'
    filter.frequency.value = 400
    const source = looping(c, laid(c, 'airstream', airstream_shape), filter)
    filter.connect(gain).connect(bus('aircraft'))
    wind = { source, filter, gain }
  }

  // Buffet: low rumble, wobbled at the beat the seat shakes with, and for an
  // airframe that has one the hum of what twists too fast to be felt.
  {
    const gain = c.createGain()
    gain.gain.value = 0
    const source = looper(brownBuffer)
    const filter = c.createBiquadFilter()
    filter.type = 'lowpass'
    filter.frequency.value = 60
    const wobble = c.createOscillator()
    wobble.frequency.value = 9
    const depth = c.createGain()
    depth.gain.value = 0.5
    const carrier = c.createGain()
    carrier.gain.value = 0.5
    wobble.connect(depth).connect(carrier.gain)
    wobble.start()
    source
      .connect(filter)
      .connect(carrier)
      .connect(gain)
      .connect(bus('aircraft'))
    const hum = c.createBiquadFilter()
    hum.type = 'bandpass'
    hum.Q.value = 5
    const tone = c.createGain()
    tone.gain.value = 0
    source.connect(hum).connect(tone).connect(bus('aircraft'))
    buffet = { gain, wobble, hum, tone }
  }

  // Fire: crackling — brown noise with random impulse bursts baked into a loop.
  {
    const gain = c.createGain()
    gain.gain.value = 0
    const buffer = c.createBuffer(1, c.sampleRate * 2, c.sampleRate)
    const data = buffer.getChannelData(0)
    let last = 0
    for (let i = 0; i < data.length; i++) {
      const white = Math.random() * 2 - 1
      last = (last + 0.02 * white) / 1.02
      data[i] = last * 2.5
      if (Math.random() < 0.0004) {
        const burst = Math.min(220, data.length - i)
        for (let k = 0; k < burst; k++)
          data[i + k] += (Math.random() * 2 - 1) * Math.exp(-k / 40) * 0.8
        i += burst - 1
      }
    }
    const source = c.createBufferSource()
    source.buffer = buffer
    source.loop = true
    source.start()
    source.connect(gain).connect(bus('aircraft'))
    fire = { gain }
  }

  // Deck/sea ambience: slow-breathing filtered noise, on when parked.
  {
    const gain = c.createGain()
    gain.gain.value = 0
    const source = looper(noiseBuffer)
    const filter = c.createBiquadFilter()
    filter.type = 'lowpass'
    filter.frequency.value = 500
    const swell = c.createOscillator()
    swell.frequency.value = 0.13
    const depth = c.createGain()
    depth.gain.value = 0.3
    const carrier = c.createGain()
    carrier.gain.value = 0.7
    swell.connect(depth).connect(carrier.gain)
    swell.start()
    source
      .connect(filter)
      .connect(carrier)
      .connect(gain)
      .connect(bus('environment'))
    deck = { gain }
  }

  bake()
  bursts()
  void listen()
}

// loop is one of a piston engine's loops, playing.
function loop(fill: (d: Float32Array) => void): AudioBufferSourceNode {
  const c = context as AudioContext
  const buffer = c.createBuffer(1, Math.round(c.sampleRate * LOOP), c.sampleRate)
  fill(buffer.getChannelData(0))
  return looper(buffer)
}

// airscrew is a piston engine with its propeller, silent until it is mixed, on out.
function airscrew(blades: number, out: AudioNode): Piston {
  const c = context as AudioContext
  const muffle = c.createBiquadFilter()
  muffle.type = 'lowpass'
  muffle.connect(out)
  const voice = (fill: (d: Float32Array) => void) => {
    const gain = c.createGain()
    gain.gain.value = 0
    const source = loop(fill)
    source.connect(gain).connect(muffle)
    return { source, gain }
  }
  return { blades, exhaust: voice(exhaust_shape), propeller: voice((d) => blades_shape(d, blades)), muffle }
}

// airscrew_mix sets one to a sound, as heard from inside or out; bend is the Doppler
// shift. None silences it.
function airscrew_mix(p: Piston, sound: Sound | null, outside: boolean, bend = 1): void {
  const t = now()
  const m = sound && mix(sound, outside)
  p.exhaust.gain.gain.setTargetAtTime(m ? m.exhaust : 0, t, smooth)
  p.propeller.gain.gain.setTargetAtTime(m ? m.blades : 0, t, smooth)
  if (!m) return
  p.exhaust.source.playbackRate.setTargetAtTime(m.pace * bend, t, smooth)
  p.propeller.source.playbackRate.setTargetAtTime(m.pace * bend, t, smooth)
  p.muffle.frequency.setTargetAtTime(m.muffle, t, smooth)
}

// motor_mix sets a light aircraft's motors to what runs, and silences them with none.
function motor_mix(heard: Heard | null, outside: boolean): void {
  const c = context as AudioContext
  if (!motors) {
    if (!heard) return
    motors = Object.fromEntries((Object.keys(MOTORS) as Motor[]).map((name) => {
      const gain = c.createGain()
      gain.gain.value = 0
      loop(MOTORS[name].shape).connect(gain).connect(bus('aircraft'))
      return [name, gain]
    })) as Record<Motor, GainNode>
  }
  for (const name of Object.keys(MOTORS) as Motor[]) {
    const { level, outside: share } = MOTORS[name]
    motors[name].gain.setTargetAtTime(heard?.[name] ? level * (outside ? share : 1) : 0, now(), name === 'fan' ? 0.8 : 0.03)
  }
}

function airscrew_drop(p: Piston): void {
  for (const { source, gain } of [p.exhaust, p.propeller]) {
    source.stop()
    source.disconnect()
    gain.disconnect()
  }
  p.muffle.disconnect()
}


// listen decodes the recordings.
async function listen(): Promise<void> {
  await fetch_voices()
  await fetch_sounds()
  await fetch_crew()
}

// fetched decodes a set of recordings, each address once whatever names share
// it, and keeps them while the set is still the one wanted. One that does not
// come stays silent. A set asked for as the context is built is asked for again
// by listen, and is not decoded twice; emptied is a map whose set has changed.
const asked = new WeakMap<object, object>() // the set each map is being filled with
function emptied(into: Map<string, AudioBuffer>): void {
  into.clear()
  asked.delete(into)
}
type Recordings<Name extends string> = Readonly<Partial<Record<Name, string>>>
async function fetched<Name extends string>(set: Recordings<Name>, into: Map<Name, AudioBuffer>, wanted: () => Recordings<Name>, decoder: BaseAudioContext): Promise<void> {
  if (asked.get(into) === set) return
  asked.set(into, set)
  const names = new Map<string, Name[]>()
  for (const [name, url] of Object.entries(set) as [Name, string | undefined][]) if (url) names.set(url, [...(names.get(url) ?? []), name])
  await Promise.all(
    [...names].map(async ([url, all]) => {
      try {
        const buffer = await decoder.decodeAudioData((await carried(url)) ?? (await (await fetch(url)).arrayBuffer()))
        if (set === wanted()) for (const name of all) into.set(name, buffer)
      } catch {
        // stays silent: the master caution tone covers a caution, and a crew's call is on the screen too
      }
    })
  )
}
const fetch_voices = () => fetched(alerts, voices, () => alerts, context as AudioContext)
const fetch_sounds = () => fetched(brought, sounds, () => brought, context as AudioContext)

// audio_voices takes the voice alerts of the jet flown, in place of the last
// one's: the address of each one's recording by what sets it off.
export function audio_voices(set: Recordings<Condition>): void {
  if (JSON.stringify(set) === JSON.stringify(alerts)) return
  alerts = set
  emptied(voices)
  if (context) void fetch_voices()
}

// audio_fitted says whether the aircraft flown has the F/A-18C's warning tones,
// voices and receivers' tones; one that gives its own warnings has none of them.
let fitted = true
export function audio_fitted(on: boolean): void {
  fitted = on
}

// audio_sounds takes an aircraft's own recordings, each name's address, in place
// of the last one's. They load at once, or with the sound when it is started.
export function audio_sounds(set: Readonly<Record<string, string>> = {}): void {
  brought = set
  emptied(sounds)
  if (context) void fetch_sounds()
}

// The MASTER CAUTION tone, NATOPS 2.17.2.1: 0.8 s in all - a 0.25 s sound, a
// 0.15 s sound of higher pitch, then one repetition of the pair. The manual
// gives no frequencies, so the lower note keeps the 1 kHz the beep had and the
// higher sits a fifth above it. Steady notes with 8 ms edges against clicks;
// the amplitude holds the beep's measured loudness (mixcheck's frozen RMS) so
// the alert family keeps its ordering under the law and warning tones. Pure,
// so the shape is tested where no AudioContext exists.
export const CAUTION_LENGTH = 0.8
export const CAUTION_NOTES: readonly (readonly [number, number, number])[] = [
  [0, 0.25, 1000],
  [0.25, 0.15, 1500],
  [0.4, 0.25, 1000],
  [0.65, 0.15, 1500],
] // [start s, length s, Hz]
export function caution_shape(d: Float32Array, r: number): void {
  const edge = 0.008 * r
  for (const [at, length, hz] of CAUTION_NOTES) {
    const start = Math.floor(at * r)
    const n = Math.floor(length * r)
    for (let i = 0; i < n && start + i < d.length; i++) {
      const env = Math.min(1, i / edge, (n - i) / edge)
      d[start + i] += Math.sin((i / r) * 2 * Math.PI * hz) * env * 0.19
    }
  }
}

// bake pre-renders every one-shot into a named buffer.
// decay is the exponential envelope every baked shot is shaped with: sample i
// at `rate`, falling to 1/e after t seconds.
function decay(i: number, rate: number, t: number): number {
  return Math.exp(-i / (rate * t))
}

// ROTARY is the rate, rounds a second, from which a gun is one with turning
// barrels: its shots run into one roar, and it winds down on release.
const ROTARY = 50

// burst_shape fills a loop with a slower gun's shots, each heard on its own
// and felt through the airframe: a crack, the breech's knock and a rumble
// that has not died when the next goes. The loop holds whole shots
// (burst_length), so it repeats without a stumble.
export function burst_shape(d: Float32Array, r: number, rate: number): void {
  const every = d.length / Math.max(1, Math.round((d.length / r) * rate))
  let low = 0
  for (let i = 0; i < d.length; i++) {
    const since = i % every
    const white = Math.random() * 2 - 1
    low = (low + 0.06 * white) / 1.06
    d[i] =
      white * 0.45 * decay(since, r, 0.003) +
      Math.sin((since / r) * 2 * Math.PI * 75) * 0.36 * decay(since, r, 0.012) +
      low * 1.8 * (0.25 + 0.75 * decay(since, r, 0.018))
  }
}

// stream_shape fills a burst with a fast gun's shots as they are heard outside
// it (a ship's close-in gun): each a hard crack over a thump, near enough
// together to run into one tearing buzz at the rate it fires. The burst holds
// whole shots, so the next follows it without a stumble.
export function stream_shape(d: Float32Array, r: number, rate: number): void {
  let low = 0
  for (let i = 0; i < d.length; i++) {
    const since = i % (r / rate)
    const white = Math.random() * 2 - 1
    low = (low + 0.08 * white) / 1.08
    d[i] =
      white * 0.75 * decay(since, r, 0.0022) +
      Math.sin((since / r) * 2 * Math.PI * 110) * 0.4 * decay(since, r, 0.006) +
      low * 1.5 * (0.45 + 0.55 * decay(since, r, 0.005))
  }
}

// cluster_shape is a gun with turning barrels from inside its own jet: its shots
// run into one deep tearing roar felt through the airframe, a pulse comb at its
// rate over heavy noise with a rumble riding it, not countable pops.
export function cluster_shape(d: Float32Array, r: number, rate: number): void {
  let low = 0
  for (let i = 0; i < d.length; i++) {
    const white = Math.random() * 2 - 1
    low = (low + 0.06 * white) / 1.06
    const beat = Math.sin((i / r) * 2 * Math.PI * rate)
    d[i] = (low * 2.6 + white * 0.35) * (0.55 + 0.45 * Math.max(0, beat)) * 0.75 + beat * 0.18
  }
}

export function burst_length(rate: number): number {
  return Math.max(1, Math.round(0.5 * rate)) / rate
}

function bake(): void {
  const c = context as AudioContext
  // render fills one shot's samples in place: the live context's buffer is the
  // same buffer an OfflineAudioContext would hand back, and nothing is
  // rendered through a graph.
  const render = (
    length: number,
    fill: (data: Float32Array, rate: number) => void
  ): AudioBuffer => {
    const buffer = c.createBuffer(1, Math.ceil(c.sampleRate * length), c.sampleRate)
    fill(buffer.getChannelData(0), c.sampleRate)
    return buffer
  }
  shots.gun = render(0.5, (d, r) => cluster_shape(d, r, 100))
  // Trigger release: the rotary cluster winds down — a falling whir under a
  // fading rumble.
  shots.gunspin = render(0.7, (d, r) => {
    let phase = 0
    for (let i = 0; i < d.length; i++) {
      const f = 95 - 65 * (i / d.length)
      phase += (2 * Math.PI * f) / r
      const comb = 0.5 + 0.5 * Math.max(0, Math.sin(phase))
      d[i] =
        ((Math.random() * 2 - 1) * 0.3 +
          Math.sin((i / r) * 2 * Math.PI * 55) * 0.25) *
        comb *
        decay(i, r, 0.35)
    }
  })
  // Before the first round the cluster winds up: the same whir, rising.
  shots.spinup = render(SPINUP, (d, r) => {
    let phase = 0
    for (let i = 0; i < d.length; i++) {
      const f = 25 + 75 * (i / d.length)
      phase += (2 * Math.PI * f) / r
      const comb = 0.5 + 0.5 * Math.max(0, Math.sin(phase))
      d[i] = ((Math.random() * 2 - 1) * 0.3 + Math.sin(phase) * 0.25) * comb * (i / d.length)
    }
  })
  // Rounds striking us: a metallic clank cluster.
  shots.hit = render(0.25, (d, r) => {
    for (const [f, a] of [
      [2100, 0.5],
      [3400, 0.3],
      [820, 0.6],
    ] as [number, number][])
      for (let i = 0; i < d.length; i++)
        d[i] += Math.sin((i / r) * 2 * Math.PI * f) * decay(i, r, 0.03) * a
    for (let i = 0; i < r * 0.01; i++)
      d[i] += (Math.random() * 2 - 1) * decay(i, r, 0.004) * 0.8
  })
  // Explosion: a crack and a thump into a long low rumble; shaped in
  // blast_shape, beside the cue that plays it (distance shaping at play time).
  shots.explosion = render(lasts(1, 'air'), blast_shape)
  // The same come round after it, for each ear its own.
  shots.roll = c.createBuffer(2, Math.ceil(c.sampleRate * ROLL), c.sampleRate)
  for (const ear of [0, 1]) roll_shape(shots.roll.getChannelData(ear), c.sampleRate)
  shots.boom = render(BOOM, boom_shape)
  shots.splash = render(SPLASH, splash_shape)
  shots.lit = render(LIT, lit_shape)
  // Missile away: a bandpass whoosh sweeping down with a rumble tail.
  shots.launch = render(1.4, (d, r) => {
    let last = 0
    for (let i = 0; i < d.length; i++) {
      const white = Math.random() * 2 - 1
      last = last + (white - last) * (0.35 - 0.28 * (i / d.length))
      d[i] = last * decay(i, r, 0.6) * 0.9
    }
  })
  // Flare pop.
  shots.flare = render(0.3, (d, r) => {
    for (let i = 0; i < d.length; i++)
      d[i] = (Math.random() * 2 - 1) * decay(i, r, 0.05) * 0.5
  })
  // Missile flyby (#80): a round passing close without fusing — a rush that
  // swells, sweeps down through the closest approach and recedes. Shaped in
  // flyby_shape, beside the cue that plays it.
  shots.flyby = render(1.1, flyby_shape)
  // Catapult: holdback clunk, building rumble, end clunk.
  shots.catapult = render(2.6, (d, r) => {
    const clunk = (at: number, f: number, a: number) => {
      const base = Math.floor(at * r)
      for (let i = 0; i < r * 0.15 && base + i < d.length; i++)
        d[base + i] +=
          Math.sin((i / r) * 2 * Math.PI * f) * decay(i, r, 0.04) * a
    }
    clunk(0, 70, 1.0)
    let last = 0
    for (let i = 0; i < d.length; i++) {
      const white = Math.random() * 2 - 1
      last = (last + 0.02 * white) / 1.02
      d[i] += last * 3 * Math.min(1, (i / d.length) * 1.6) * 0.8
    }
    clunk(2.3, 55, 1.1)
  })
  // Trap: from the cockpit an arrestment is deceleration — airframe groan in
  // waves and a rattling tyre screech — not a wire's guitar string.
  shots.trap = render(1.6, (d, r) => {
    let low = 0
    let phase = 0
    for (let i = 0; i < d.length; i++) {
      const white = Math.random() * 2 - 1
      low = (low + 0.05 * white) / 1.05
      phase += (2 * Math.PI * (85 - 35 * (i / d.length))) / r
      const groan =
        Math.sin(phase) * (0.55 + 0.45 * Math.sin((i / r) * 2 * Math.PI * 7.3))
      d[i] = low * 3.0 * decay(i, r, 0.5) + groan * decay(i, r, 0.3) * 0.28
      if (i < r * 1.1)
        d[i] +=
          white *
          (0.3 + 0.25 * Math.sin((i / r) * 2 * Math.PI * 13)) *
          decay(i, r, 0.4) *
          0.5
    }
  })
  // Touchdown: a thump and a tyre chirp.
  shots.touchdown = render(0.5, (d, r) => {
    for (let i = 0; i < d.length; i++) {
      d[i] += Math.sin((i / r) * 2 * Math.PI * 55) * decay(i, r, 0.09) * 1.0
      if (i < r * 0.06)
        d[i] += (Math.random() * 2 - 1) * decay(i, r, 0.02) * 0.45
    }
  })
  // Actuator servo: a soft falling whine for gear/flap/hook travel.
  // The trailing-edge actuator, repeated through the travel the way the gear
  // pump is (#193). It used to be a single 1.8 s glide at CONSTANT amplitude:
  // no attack, no decay, so the buffer ended at full level on an arbitrary
  // phase and the last sample was a step — the click the pilot reported. An
  // electric screw actuator under air load is a strained whirr, not a tone, so
  // the harmonics are rough and there is broadband noise riding them.
  shots.servo = render(0.5, (d, r) => {
    for (let i = 0; i < d.length; i++) {
      const env = Math.min(1, i / (r * 0.04)) * Math.min(1, (d.length - i) / (r * 0.06))
      const f = 300 + 30 * Math.sin((i / r) * 2 * Math.PI * 7) // the load beats as the surface runs
      const whirr =
        Math.sin((i / r) * 2 * Math.PI * f) * 0.5 +
        Math.sin((i / r) * 2 * Math.PI * f * 1.97) * 0.3 +
        Math.sin((i / r) * 2 * Math.PI * f * 0.5) * 0.25
      d[i] = (whirr + (Math.random() * 2 - 1) * 0.3) * env * 0.085
    }
  })
  // Gear cycle (#88): the hydraulic pump pulse repeated through the transit,
  // the hard downlock thunk (played three times, staggered — nose and mains
  // lock at different moments), and the softer double door thump that ends a
  // retraction. Up and down genuinely differ in the real jet.
  shots.pump = render(0.55, (d, r) => {
    for (let i = 0; i < d.length; i++) {
      const env = Math.min(1, i / (r * 0.05)) * decay(i, r, 0.4)
      const hum =
        Math.sin((i / r) * 2 * Math.PI * 84) * 0.5 +
        Math.sin((i / r) * 2 * Math.PI * 173) * 0.35
      d[i] = (hum + (Math.random() * 2 - 1) * 0.22) * env * 0.24 // the transit pump was inaudible under the engine floor (#88 mix audit)
    }
  })
  shots.lock = render(0.28, (d, r) => {
    let low = 0
    for (let i = 0; i < d.length; i++) {
      const white = Math.random() * 2 - 1
      low = (low + 0.09 * white) / 1.09
      d[i] =
        low * 5.2 * decay(i, r, 0.05) +
        Math.sin((i / r) * 2 * Math.PI * 62) * decay(i, r, 0.09) * 0.5
    }
  })
  shots.door = render(0.34, (d, r) => {
    let low = 0
    for (let i = 0; i < d.length; i++) {
      const white = Math.random() * 2 - 1
      low = (low + 0.07 * white) / 1.07
      const second = i > r * 0.16 ? decay(i - r * 0.16, r, 0.05) : 0
      d[i] = low * (2.6 * decay(i, r, 0.05) + 2.0 * second)
    }
  })
  // Ejection: canopy bang, rocket roar, wind tail.
  shots.eject = render(2.0, (d, r) => {
    let last = 0
    for (let i = 0; i < d.length; i++) {
      const white = Math.random() * 2 - 1
      if (i < r * 0.05) d[i] += white * decay(i, r, 0.015) * 1.3
      if (i > r * 0.08 && i < r * 0.7) d[i] += white * 0.6
      last = (last + 0.04 * white) / 1.04
      if (i >= r * 0.6) d[i] += last * 2.5 * decay(i - r * 0.6, r, 0.5)
    }
  })
  // An aircraft's own parachute (cabin.ts).
  for (const [name, shape] of Object.entries(SHAPES)) shots[name] = render(LENGTHS[name as keyof typeof LENGTHS], shape)
  // Master caution: the NATOPS tone (caution_shape).
  shots.caution = render(CAUTION_LENGTH, caution_shape)
  // Gear warning horn: a slow insistent low beep (looped while active).
  shots.horn = render(1.0, (d, r) => {
    for (let i = 0; i < r * 0.55; i++)
      d[i] =
        Math.sin((i / r) * 2 * Math.PI * 250) *
        Math.min(1, i / (r * 0.01), (r * 0.55 - i) / (r * 0.02)) *
        0.3
  })
  // Radar-altimeter low-altitude warning: an urgent descending whoop, twice.
  shots.law = render(0.9, (d, r) => {
    const whoop = (at: number) => {
      const base = Math.floor(at * r)
      let phase = 0
      for (let i = 0; i < r * 0.3 && base + i < d.length; i++) {
        phase += (2 * Math.PI * (1500 - 950 * (i / (r * 0.3)))) / r
        d[base + i] +=
          Math.sin(phase) *
          Math.min(1, i / (r * 0.008), (r * 0.3 - i) / (r * 0.02)) *
          0.42
      }
    }
    whoop(0)
    whoop(0.42)
  })
}

// bursts lays the other bursts, by size and what they go off in, one at a time
// once the sound is up, so that none holds a frame when it is first heard.
function bursts(): void {
  const left = SIZES.flatMap((size) => (['air', 'ground', 'sea', 'ship'] as const).map((medium) => ({ size, medium }))).filter((b) => b.size > 1 || b.medium !== 'air')
  const next = () => {
    const b = left.shift()
    if (!b) return
    blast(b.size, b.medium)
    setTimeout(next, 200)
  }
  setTimeout(next, 1000)
}
function blast(size: number, medium: Medium): string {
  if (size === 1 && medium === 'air') return 'explosion'
  const name = `burst ${medium} ${size}`
  if (!shots[name] && context) {
    const buffer = context.createBuffer(1, Math.ceil(RATE * lasts(size, medium)), RATE)
    detonation_shape(buffer.getChannelData(0), RATE, size, medium)
    shots[name] = buffer
  }
  return name
}

// play a named one-shot at a volume, optionally lowpassed (distance dulling).
// playAt: a one-shot with a POSITION — the panner contributes direction only
// (rolloff zero), so the hand-shaped distance curves (#66) keep the loudness.
// pace is single player's time compression, the world's seconds to a wall
// second. A sound's flight through the air takes the world's time, so its wall
// delay is that over the pace; and while the world runs fast a one-shot starts
// at most once a sixtieth of a wall second, which a compressed fight would
// otherwise ask of the audio thread thousands of times a second.
let pace = 1
const started: Record<string, number> = {}
export function audio_pace(rate: number): void {
  pace = rate
}
function crowded(name: string): boolean {
  if (pace <= 1 || !context) return false
  const at = context.currentTime
  if (at - (started[name] ?? -Infinity) < 1 / 60) return true
  started[name] = at
  return false
}
// The ear is where the world is heard from: the pilot's head, or the camera of an
// outside view, and how it moves. None is known before the first frame.
let ear: { at: Place; moving: Place } | null = null

// travel is what a sound made now at a place meets on its way: the wall seconds
// till it reaches the ear, and how far it has come by then. An ear in flight runs
// into it sooner or later than one that stands, and one faster than sound may
// never hear it. Where no ear is known the distance given is its way.
function travel(distance: number, x?: number, y?: number, z?: number): { delay: number; distance: number } | null {
  const sound = pace_of_sound(ear?.at.y ?? 0)
  if (!ear || x === undefined) return { delay: distance / sound / pace, distance }
  const seconds = arrival({ x: x - ear.at.x, y: (y as number) - ear.at.y, z: (z as number) - ear.at.z }, ear.moving, sound)
  return seconds === null ? null : { delay: seconds / pace, distance: seconds * sound }
}

// Sounds on their way, or being heard, keep their places in the world.
interface Placed {
  panner: PannerNode
  at: Place
  until: number
}
let placed: Placed[] = []
function placing(x: number, y: number, z: number, until: number): PannerNode {
  const panner = (context as AudioContext).createPanner()
  panner.panningModel = 'equalpower'
  panner.distanceModel = 'inverse'
  panner.refDistance = 100
  panner.rolloffFactor = 0
  panner.positionX.value = x
  panner.positionY.value = y
  panner.positionZ.value = z
  placed = placed.filter((p) => p.until > now())
  placed.push({ panner, at: { x, y, z }, until })
  return panner
}

// out is where a one-shot goes: through the canopy for one out in the world.
function out(name: string, close = false): AudioNode {
  const to = SHOT_BUS[name]
  return (!close && to && outdoors[to]?.canopy) || (to ? bus(to) : (master as GainNode))
}

// playAt plays a one-shot at a place in the world; close is one felt through the
// airframe besides, which the canopy does not dull. shape is another buffer to
// play in its stead.
function playAt(
  name: string,
  volume: number,
  x: number,
  y: number,
  z: number,
  lowpass?: number,
  delay = 0,
  close = false,
  shape = name
): void {
  const log = (globalThis as any).dev_sounds
  if (log) log.push(name)
  if (!context || !master || !shots[shape] || context.state !== 'running') return
  if (crowded(name)) return
  const source = context.createBufferSource()
  source.buffer = shots[shape]
  const gain = context.createGain()
  gain.gain.value = volume
  const panner = placing(x, y, z, now() + delay + source.buffer.duration)
  let from: AudioNode = source
  if (lowpass) {
    const filter = context.createBiquadFilter()
    filter.type = 'lowpass'
    filter.frequency.value = lowpass
    from = source.connect(filter)
  }
  from.connect(gain).connect(panner).connect(out(name, close))
  source.start(now() + delay)
}

function play(
  name: string,
  volume: number,
  lowpass?: number,
  delay?: number
): void {
  const log = (globalThis as any).dev_sounds
  if (log) log.push(name) // armed by probes: headless Chrome never grants the user activation an AudioContext needs, so the intent is the testable surface
  if (!context || !master || !shots[name] || context.state !== 'running') return
  if (crowded(name)) return
  const source = context.createBufferSource()
  source.buffer = shots[name]
  const gain = context.createGain()
  gain.gain.value = volume
  const to = SHOT_BUS[name] ? bus(SHOT_BUS[name]) : (master as GainNode)
  if (lowpass) {
    const filter = context.createBiquadFilter()
    filter.type = 'lowpass'
    filter.frequency.value = lowpass
    source.connect(filter).connect(gain).connect(to)
  } else source.connect(gain).connect(to)
  source.start(now() + (delay || 0))
}

// ---------------------------------------------------------------- exports

// alarm_tone holds the cockpit's warning tone at a moment, with none silent.
function alarm_tone(alarm: Alarm | null, t: number): void {
  if (alarm && !tone) {
    const c = context as AudioContext
    const source = c.createOscillator()
    source.type = 'triangle'
    const gain = c.createGain()
    gain.gain.value = 0
    source.connect(gain).connect(bus('alerts'))
    source.start()
    tone = { source, gain }
  }
  if (!tone) return
  if (alarm) tone.source.frequency.setTargetAtTime(TONES[alarm].pitch, t, 0.005)
  tone.gain.gain.setTargetAtTime(sounding(alarm, t), t, 0.008)
}

// audio_frame drives the continuous voices from the flight state.
export function audio_frame(state: {
  spool: number // achieved engine fraction 0..1
  stage: number // reheat fraction 0..1
  speed: number // airspeed m/s
  height?: number // m over the sea
  kind?: string // the aircraft flown, whose engines are heard
  count?: number // and how many it has
  powers?: readonly number[] // each engine's own power and reheat, where they are known apart
  reheats?: readonly number[]
  canopy?: number // how far open it stands, 0..1
  alpha: number // deg
  wow: boolean
  drag?: number // gear extension 0..1: the hung gear's rough wind roar (#88)
  burn: number // max fire intensity 0..1
  harm: [number, number] // per-engine thrust loss (dying engines fade and detune)
  piston?: Sound | null // a piston engine's, in place of the two turbofans, and a light aircraft's cabin round it
  rough?: number // how hard rough air shakes the airframe, 0..1
  buffet?: number // and its own buffet, 0..1; a recording from before it was kept has none, and it is told from the angle of attack
  shake?: Rhythm // the beat its airframe shakes with
  heard?: Heard | null // what such a cabin's own machinery does
  rotors?: Rotorcraft | null // a helicopter's, in place of the two turbofans
  alarm?: Alarm | null // the tone its cockpit sounds
  gone?: boolean // the jet is destroyed, and nothing of it sounds
  turn?: [number, number] // per-engine rotor speed as a share of ground idle (#133): 0 stopped, 1 at idle or above; a cold jet is silent and a start winds its voice up
}): void {
  seaOn = state.wow && state.speed < 30
  const running = !state.piston && !state.rotors && state.spool > 0.05 // a helicopter's cabin has no such air, and its wind and its shaking are its own (rotorcraft.ts)
  if (running !== ecsOn) {
    ecsOn = running
    const log = (globalThis as any).dev_sounds
    if (log) log.push(running ? 'ecs' : 'ecs-off') // the intent surface for headless probes, like play()
  }
  if (!context || context.state !== 'running') return
  const t = now()
  const jet = !state.piston && !state.rotors && !state.gone
  const count = state.count ?? 2
  const kind = `${state.kind} ${count}`
  if (jet && seat?.kind !== kind) {
    seat?.voice.drop()
    seat = { voice: aboard(context, engine(state.kind ?? ''), count, interior as GainNode), kind }
  }
  const height = state.height ?? 0
  const mach = state.speed / pace_of_sound(height)
  // A dying engine loses its thrust, and below idle its voice falls with its shafts.
  const each = Array.from({ length: count }, (_, e): Working => {
    const health = state.powers ? 1 : 0.25 + 0.75 * (1 - (state.harm[e] || 0))
    return { power: (state.powers?.[e] ?? state.spool) * health, reheat: (state.reheats?.[e] ?? state.stage) * health, turning: Math.min(1, Math.max(0, state.turn?.[e] ?? 1)) }
  })
  seat?.voice.set(jet && !outsideView ? each : null, mach, t)
  // The reheat catches with a thump, felt in the seat; outside it comes from the jet itself.
  const burning = jet && state.stage > 0.05
  if (burning && !lit && !outsideView) play('lit', 0.5)
  lit = burning
  open = Math.min(1, Math.max(0, state.canopy ?? 0))
  canopy_mix(t)
  if (state.piston && piston?.blades !== state.piston.blades) {
    if (piston) airscrew_drop(piston)
    piston = airscrew(state.piston.blades, plant as GainNode)
  }
  if (piston) airscrew_mix(piston, state.piston ?? null, outsideView, outsideView ? bent : 1)
  if (state.rotors) rotors ??= voiced(context, H125, plant as GainNode)
  rotors?.set(state.rotors ?? null, outsideView, t, outsideView ? bent : 1)
  alarm_tone(state.alarm ?? null, t)
  const heard = state.piston ? (state.heard ?? null) : null
  motor_mix(heard, outsideView)
  if (wind) {
    const light = state.piston ? rush(state.speed) : null
    const by = airstream(state.speed, height, state.drag ?? 0) // hung gear: louder, lower, rougher
    wind.filter.frequency.setTargetAtTime(light ? light.top : by.top, t, smooth)
    wind.gain.gain.setTargetAtTime(state.rotors ? 0 : (light ? light.gain : by.gain) * (jet && outsideView ? 0.3 : 1), t, smooth)
  }
  const rough = state.rotors ? 0 : state.rough ?? 0 // a helicopter's shaking has its own voice
  if (buffet) {
    const own = state.rotors ? 0 : (state.buffet ?? Math.max(0, Math.min(1, (state.alpha - 14) / 12)))
    const { rumble, beat, hum } = sound(own, rough, state.shake)
    buffet.gain.gain.setTargetAtTime(rumble, t, rough > 0.3 ? 0.015 : smooth) // the thump of a vortex, crossed in a twentieth of a second
    buffet.wobble.frequency.setTargetAtTime(beat, t, smooth)
    if (state.shake?.hum) buffet.hum.frequency.setTargetAtTime(state.shake.hum, t, smooth)
    buffet.tone.gain.setTargetAtTime(hum, t, smooth)
  }
  ecs?.gain.gain.setTargetAtTime(
    ecsOn && !outsideView ? (state.wow ? 0.045 + 0.02 * state.spool : 0.11) : 0, // in flight a steady rush, the loudest thing in the seat at a cruise
    t,
    1.2
  ) // interior-only: the air-conditioning does not follow the camera outside
  sea?.gain.gain.setTargetAtTime(seaOn ? 0.06 : 0, t, 1.5)
  fire?.gain.gain.setTargetAtTime(0.7 * state.burn, t, smooth)
  deck?.gain.gain.setTargetAtTime(state.wow ? 0.12 : 0, t, 0.4)
}

// The gun loops while held: restartable half-second burr segments.
// audio_wrecked ends what the seat hears of its own jet, which is gone.
export function audio_wrecked(): void {
  audio_frame({ spool: 0, stage: 0, speed: 0, alpha: 0, wow: false, burn: 0, harm: [1, 1], rotors: null, piston: null, powers: [0, 0], reheats: [0, 0], turn: [0, 0], gone: true })
  audio_gun(false)
  audio_remote_drop('own')
}

// audio_view: chase and flypast hear the jet from OUTSIDE - the interior
// balance fades, the jet is heard as any other is (audio_remote's 'own'), and
// the ECS stays behind in the cockpit. beside is for a camera that flies along
// with the jet, to which its sound is as it is made; to one that stands, or
// follows a weapon, it comes in its own time.
export function audio_view(outside: boolean, beside = true): void {
  follows = beside
  if (outside !== outsideView) {
    outsideView = outside
    for (const s of sources.values()) s.track.cut()
    const log = (globalThis as any).dev_sounds
    if (log) log.push(outside ? 'outside' : 'inside')
  }
  if (!context || context.state !== 'running') return
  const t = now()
  interior?.gain.setTargetAtTime(outside ? 0 : 1, t, 0.15)
  exterior?.gain.setTargetAtTime(outside ? 1 : 0, t, 0.15)
  gunGain?.gain.setTargetAtTime(outside ? 0 : 1, t, 0.05)
  canopy_mix(t)
}

// canopy_mix sets how much of the world outside comes to the ear: through the
// canopy the low half of it, all of it with the canopy open or from outside.
const CANOPY = 1500 // Hz
let open = 0
function canopy_mix(t: number): void {
  const clear = outsideView ? 1 : open
  for (const way of Object.values(outdoors)) {
    way.canopy.frequency.setTargetAtTime(CANOPY * 12 ** clear, t, 0.1)
    way.gain.gain.setTargetAtTime(0.85 + 0.35 * clear, t, 0.1)
  }
}

// burst is a gun's loop, made the first time a gun of its rate fires.
function burst(c: AudioContext, rate: number): AudioBuffer {
  const name = `gun ${rate}`
  if (!shots[name]) {
    const buffer = c.createBuffer(
      1,
      Math.round(c.sampleRate * burst_length(rate)),
      c.sampleRate
    )
    ;(rate >= ROTARY ? cluster_shape : burst_shape)(buffer.getChannelData(0), c.sampleRate, rate)
    shots[name] = buffer
  }
  return shots[name]
}

// audio_gun sounds the gun while it fires; rate is its rounds a second, the
// M61's for a caller that knows no other.
export function audio_gun(firing: boolean, rate = 100): void {
  const rotary = rate >= ROTARY
  if (firing !== gunFiring) {
    gunFiring = firing
    if (firing) {
      const log = (globalThis as any).dev_sounds
      if (log) log.push('gunloop')
    } else if (rotary && !outsideView) play('gunspin', 0.5) // the cluster winds down on release
  }
  if (!context || context.state !== 'running') return
  if (firing && !gunLoop && shots.gun) {
    gunLoop = context.createBufferSource()
    gunLoop.buffer = rate === 100 ? shots.gun : burst(context, rate)
    gunLoop.loop = true
    const gain = context.createGain()
    gain.gain.value = 1.0 // the M61 dominates: it measured quieter than a caution beep (#88 mix audit)
    gunLoop.connect(gain).connect(bus('weapons'))
    if (outsideView) gain.gain.value = 0 // out there it is heard from the jet itself
    gunGain = gain
    gunLoop.start()
  } else if (!firing && gunLoop) {
    gunLoop.stop()
    gunLoop = null
    gunGain = null
  }
}

const SPINUP = 0.4 // s the barrels take to wind up, a guess
const FOLLOWS = 0.12 // s: a burst due this near the end of the last goes on from it

// Stream is a ship's gun as it is heard: until when, on the audio clock, and
// what winds down after it.
interface Stream {
  until: number
  tail: AudioBufferSourceNode | null
}
const streams = new Map<string, Stream>()

// follow is when a burst that should be heard from `due` begins, after one
// heard until `until`: straight on from it where they meet, or null where the
// last still has long to run, as when the world runs fast.
export function follow(due: number, until: number): { at: number; on: boolean } | null {
  if (until - due > FOLLOWS) return null
  return due - until < FOLLOWS ? { at: until, on: true } : { at: due, on: false }
}

// audio_battery sounds a burst of a ship's fast gun, some way off: its barrels
// wind up before the first round, bursts that follow on run into each other,
// and they wind down after the last. gun names which it is.
export function audio_battery(
  gun: string,
  rounds: number,
  rate: number,
  distance: number,
  x: number,
  y: number,
  z: number
): void {
  const way = travel(distance, x, y, z)
  const level = way ? blast_level(way.distance) : 0
  if (!way || level <= 0 || rounds <= 0) return
  const log = (globalThis as any).dev_sounds
  if (log) log.push('battery')
  if (!context || !master || context.state !== 'running') return
  const c = context
  const last = streams.get(gun)
  const next = follow(now() + way.delay, last?.until ?? -Infinity)
  if (!next) return
  const at = Math.max(next.at, now())
  const name = `stream ${rate} ${rounds}`
  if (!shots[name]) {
    const buffer = c.createBuffer(1, Math.max(1, Math.round((c.sampleRate * rounds) / rate)), c.sampleRate)
    stream_shape(buffer.getChannelData(0), c.sampleRate, rate)
    shots[name] = buffer
  }
  const cutoff = dulled(way.distance)
  const sound = (buffer: AudioBuffer, volume: number, start: number) => {
    const source = c.createBufferSource()
    source.buffer = buffer
    const filter = c.createBiquadFilter()
    filter.type = 'lowpass'
    filter.frequency.value = cutoff
    const gain = c.createGain()
    gain.gain.value = volume
    source.connect(filter).connect(gain).connect(placing(x, y, z, start + buffer.duration)).connect(out('explosion'))
    source.start(start)
    return source
  }
  if (next.on) last?.tail?.stop()
  else if (at - now() >= SPINUP) sound(shots.spinup, 0.4 * level, at - SPINUP)
  sound(shots[name], 0.8 * level, at)
  const until = at + rounds / rate
  streams.set(gun, { until, tail: sound(shots.gunspin, 0.4 * level, until) })
}

export function audio_hit(count: number): void {
  play('hit', Math.min(0.8, 0.3 + count * 0.1))
}

// Detonation acoustics (#66): kilograms of high explosive inside 50 m is a
// sharp CRACK and a felt thump through the airframe; by 600 m it is a dull
// thud at the edge of the cockpit ambient, and beyond that nothing survives
// canopy, engines and helmet. Sound is slow, so it arrives late.
// How far a detonation carries. Artillery is heard tens of kilometres away; 5 km
// is the conservative end of honest for a missile warhead, and past it the
// report is lost under the engine anyway.
export const BLAST_REACH = 5000
// The warhead itself. This opened on 30 ms of noise at 1.2 over a low rumble
// at 3.2 decaying across 0.7 s: by energy the rumble was six times the crack
// and twenty times its length, so a heater fusing 9 m off the canopy arrived
// as a rumble with a tick on the front, and the pilot it killed reported a
// crash with no crack (recording 01a0c91b, 2026-09-22). Kilograms of high
// explosive at nine metres is an impulse first: the crack carries the
// buffer's energy and its peak, and a thump follows it through the structure.
// The rumble stays at 3.2 because it is all a distant burst is made of: the
// play-time lowpass closes toward 180 Hz past 150 m and removes the crack, so
// cutting the rumble to make room for the crack made every far burst about
// 3 dB quieter on a small speaker. The crack and thump are sized to leave the
// peak inside the headroom with the rumble at full strength. `random` is the
// noise source, so a test can draw the same buffer twice.
export function blast_shape(
  d: Float32Array,
  rate: number,
  random: () => number = Math.random
): void {
  detonation_shape(d, rate, 1, 'air', random)
}

// blast_level is the gain a burst at `distance` plays at. Pressure falls as
// 1/r from the near field, over a floor that keeps a far burst audible, faded
// to nothing at BLAST_REACH so the gate is a horizon rather than a wall. The
// near field is held at NEAR: a close burst at that level already peaks at the
// limiter (the buffer's 2.3 x 1.4 x the 0.33 headroom, panned), so a louder
// close burst would only be squashed. The floor was 0.1, and a pilot listening
// on headphones found the far bursts too quiet: 0.3 lifts a burst 600 m off by
// 3.4 dB and one 3 km off by 6.9 dB, and leaves everything inside 150 m as it was.
export const NEAR = 1.4
export function blast_level(distance: number): number {
  const near = 150 / Math.max(distance, 150)
  const fade = Math.max(0, Math.min(1, 1 - distance / BLAST_REACH))
  return Math.min(NEAR, (0.3 + 1.3 * near) * fade)
}

export function audio_explosion(
  distance: number,
  x?: number,
  y?: number,
  z?: number,
  muffled = false, // the jet's own fireball: the burst that killed it has already cracked, and a crash is felt, not heard sharp
  magnitude = 1, // the burst's size against a missile's warhead (blast.ts magnitude): a bigger charge is heard as one that far nearer
  medium: Medium = 'air', // what it went off in, or on
  height = 0 // m over the surface, which sends its echoes back
): void {
  // #192: a pilot who had fought for weeks had never heard one. The chain was
  // intact; the reach was the defect. A warhead this size carries for miles in
  // open air, and the old gate went silent past 700 m — inside a missile fight
  // almost every burst is further out than that, so the cue effectively never
  // fired. It also fell off a cliff: 0.4 at 699 m, nothing at 701.
  // A charge `magnitude` times the warhead's size carries its overpressure,
  // and so its loudness, that many times as far (#44): it is heard as the
  // warhead's burst at its distance over the magnitude. The report still
  // takes its own distance's time to arrive.
  const way = travel(distance, x, y, z)
  if (!way) return
  const heard = way.distance / Math.max(magnitude, 1e-3)
  if (heard > BLAST_REACH) return
  if (outsideView) muffled = false // the camera stands outside, and hears the jet itself go
  const fade = Math.max(0, Math.min(1, 1 - heard / BLAST_REACH))
  // Only a genuinely close burst keeps the impulsive edge: the lowpass opens
  // toward the raw buffer inside 150 m. Beyond it the air itself eats the highs,
  // so a distant burst arrives as a rumble, not a quiet crack.
  const crack = muffled ? 0 : Math.max(0, Math.min(1, 1 - heard / 150))
  const level = blast_level(heard)
  const cutoff = muffled ? 180 + 1200 * fade * fade : Math.max(180 + 7800 * crack, Math.min(1400, dulled(way.distance)))
  if (x !== undefined) {
    playAt('explosion', level, x, y as number, z as number, cutoff, way.delay, crack > 0, blast(sized(magnitude), medium))
    echo(level * rolling(way.distance, height), cutoff, way.delay)
  } else play('explosion', level, cutoff, way.delay)
  if (crack > 0 && !outsideView) play('hit', 0.5 * crack, undefined, way.delay) // the blast overpressure felt through the structure, on the same channel as taking rounds
}

// echo is a burst's roll coming round after it, from no one side.
function echo(level: number, cutoff: number, delay: number): void {
  if (level < 0.02 || !context || !shots.roll || context.state !== 'running') return
  const source = context.createBufferSource()
  source.buffer = shots.roll
  const filter = context.createBiquadFilter()
  filter.type = 'lowpass'
  filter.frequency.value = cutoff
  const gain = context.createGain()
  gain.gain.value = level
  source.connect(filter).connect(gain).connect(out('explosion'))
  source.playbackRate.value = 0.85 + 0.3 * Math.random() // no two alike
  source.start(now() + delay)
}

// audio_splash is something heavy going into the sea at a place, size 1 for a missile.
export function audio_splash(x: number, y: number, z: number, size = 1): void {
  const way = ear && travel(0, x, y, z)
  const level = way ? splashed(way.distance, size) : 0
  if (way && level > 0.01) playAt('splash', level, x, y, z, dulled(way.distance), way.delay)
}

// the pilot's own missile as it leaves, felt in the seat (outside, its motor is heard), or one that leaves something else (a ship) some way off
export function audio_launch(distance?: number, x = 0, y = 0, z = 0): void {
  if (distance === undefined) {
    if (!outsideView) play('launch', 1.0)
    return
  }
  const way = travel(distance, x, y, z)
  const level = way ? blast_level(way.distance) : 0
  if (way && level > 0) playAt('launch', level, x, y, z, dulled(way.distance), way.delay)
}
export function audio_flare(): void {
  play('flare', 0.35)
}
export function audio_catapult(): void {
  play('catapult', 1.3) // the stroke measured 15 dB under the LAW beep — the most violent event in naval aviation was the quietest (#88 mix audit)
}
export function audio_trap(): void {
  play('trap', 1.1)
}
export function audio_touchdown(): void {
  play('touchdown', 0.85)
}
let servoAt = -1
// The flaps running out or in, repeated through the travel like the gear pump
// (#193). It was one fixed shot on the KEYPRESS: the same length whichever way
// the switch moved, however far the surfaces actually went — and silent for the
// AUTO schedule, which moves the same surfaces. What the pilot hears now is the
// travel itself, so a selection that the schedule has already flown (HALF at
// rotation alpha, per #91) is properly quiet.
export function audio_servo(travel: boolean): void {
  if (!travel) return
  const t = performance.now() / 1000 // wall time, the one clock: the audio context's starts at zero when it is built and stops while suspended, so a stamp from either clock read against the other held the cadence shut
  if (servoAt < 0 || t - servoAt > 0.42) {
    servoAt = t
    play('servo', 0.55)
  }
}
let pumpAt = -1
// The transit's hydraulic pump, repeated horn-style while the gear travels.
export function audio_gear(travel: boolean): void {
  if (!travel) return
  const t = performance.now() / 1000 // wall time, as audio_servo
  if (pumpAt < 0 || t - pumpAt > 0.48) {
    pumpAt = t
    play('pump', 0.9)
  }
}
export function audio_gearlock(): void {
  play('lock', 0.8)
  play('lock', 0.7, undefined, 0.13)
  play('lock', 0.75, undefined, 0.27) // nose and mains home at staggered moments
}
export function audio_geardoor(): void {
  play('door', 1.1)
}
export function audio_eject(): void {
  play('eject', 1.0)
}
// audio_parachute follows the aircraft's own parachute each frame, by how long ago it
// was pulled, null while it is not: the rocket, the lines, the canopy filling and the
// drop to level as each comes, and the canopy overhead till the aircraft is down.
export function audio_parachute(
  state: { seconds: number; torn: number } | null,
  stages: readonly (readonly [number, string])[] = [],
  cut = 0,
  down = false
): void {
  const seconds = state?.seconds ?? 0
  for (const cue of cues(pulled, seconds, stages, cut)) play(cue, cue === 'rocket' ? 1 : 0.8)
  pulled = seconds
  if (!context || context.state !== 'running' || (!canopy && !state)) return
  if (!canopy) {
    const filter = context.createBiquadFilter(), swing = context.createOscillator(), depth = context.createGain(), carrier = context.createGain()
    filter.type = 'lowpass'
    filter.frequency.value = 420
    swing.frequency.value = 0.45
    depth.gain.value = 0.3
    carrier.gain.value = 0.7
    canopy = context.createGain()
    canopy.gain.value = 0
    swing.connect(depth).connect(carrier.gain)
    swing.start()
    looper(noiseBuffer as AudioBuffer).connect(filter).connect(carrier).connect(canopy).connect(bus('aircraft'))
  }
  canopy.gain.setTargetAtTime(state ? flutter(seconds, stages[stages.length - 1]?.[0] ?? 8, state.torn, down) : 0, now(), 0.3)
}
// The alert tones sit 7 to 10 dB over the engine at full afterburner, A-weighted
// at the output, where the voice alerts sit (voicecheck.py measures both): the
// caution about 7, held to the loudness the mix audit froze so the law stays
// over it, the gear horn 7 and the law 10. The 250 Hz horn needs the most gain:
// A-weighting takes 8.6 dB off it.
// audio_caution sounds the master caution tone and returns its length in
// seconds, so a compressed world can wait it out before sounding the next.
export function audio_caution(): number {
  if (!fitted) return 0
  play('caution', 3.4)
  return shots.caution?.duration ?? 0
}

// audio_voiced reports whether the voice alert a condition sets off is ready to play.
export function audio_voiced(condition: Condition): boolean {
  return fitted && voices.has(condition)
}

// audio_voice plays the voice alert a condition sets off on the alerts bus and
// returns its length in seconds, which the queue waits out whether or not the
// context is running.
export function audio_voice(condition: Condition): number {
  const log = (globalThis as any).dev_sounds
  if (log) log.push(`voice:${condition}`)
  return speak(voices.get(condition))
}

function speak(buffer: AudioBuffer | undefined): number {
  if (!buffer) return 0
  if (context && context.state === 'running') {
    const source = context.createBufferSource()
    source.buffer = buffer
    const gain = context.createGain()
    gain.gain.value = 1.8 // 8 dB over the engine at full afterburner: speech needs a clearer margin than a tone
    source.connect(gain).connect(bus('alerts'))
    source.start()
  }
  return buffer.duration
}

// audio_say plays one of the aircraft's own recordings, or a voice alert by its
// message, on the alerts bus, as loud as the voice alerts.
export function audio_say(name: string): void {
  if (!sounds.has(name)) {
    audio_voice(name as Condition)
    return
  }
  const log = (globalThis as any).dev_sounds
  if (log) log.push(`voice:${name}`)
  speak(sounds.get(name))
}

// audio_radio plays another crew's call over the radio, put together from
// recordings audio_crew was given, one after another. A call waits for the one
// before it; one pressed 0 is dropped instead, and one pressed 2 cuts it short.
let crew: Readonly<Record<string, string>> = {}
const calls = new Map<string, AudioBuffer>()
let radio: { until: number; playing: AudioBufferSourceNode[] } = { until: 0, playing: [] }
const SENTENCE = 0.2 // s between recordings; none after a figure's thousands, which its hundreds run on from

export function audio_crew(set: Readonly<Record<string, string>>): void {
  crew = set
  emptied(calls)
  if (context) void fetch_crew()
}

// The crew's calls are many, and hold nothing above 5 kHz: they are kept at half
// the usual rate.
const fetch_crew = async () => {
  if (Object.keys(crew).length) await fetched(crew, calls, () => crew, new OfflineAudioContext(1, 1, 24000))
}

// span is where a recording's sound starts and ends in it, s: a packed one has a
// little silence at either end, how much depending on the browser.
const spans = new WeakMap<AudioBuffer, readonly [number, number]>()
export function span(buffer: AudioBuffer): readonly [number, number] {
  let found = spans.get(buffer)
  if (!found) {
    const d = buffer.getChannelData(0)
    let from = 0
    let to = d.length
    while (from < to && Math.abs(d[from]) < 0.003) from++
    while (to > from && Math.abs(d[to - 1]) < 0.003) to--
    found = from < to ? [from / buffer.sampleRate, to / buffer.sampleRate] : [0, buffer.duration]
    spans.set(buffer, found)
  }
  return found
}

export function audio_radio(names: string[], pressed: 0 | 1 | 2 = 1): void {
  const log = (globalThis as any).dev_sounds
  if (log) log.push(`radio:${names.join(' ')}`)
  if (!context || context.state !== 'running') return
  const start = context.currentTime
  if (pressed === 0 && radio.until > start) return
  if (pressed === 2) {
    for (const source of radio.playing) source.stop()
    radio = { until: 0, playing: [] }
  }
  let at = Math.max(start, radio.until && radio.until + 0.3)
  if (at <= start) radio.playing = []
  for (const name of names) {
    const buffer = calls.get(name)
    if (!buffer) continue
    const source = context.createBufferSource()
    source.buffer = buffer
    const gain = context.createGain()
    gain.gain.value = 1.4 // under the jet's own voice alerts
    source.connect(gain).connect(bus('alerts'))
    const [from, to] = span(buffer)
    source.start(at, from, to - from)
    radio.playing.push(source)
    at += to - from + (name.endsWith('-thousand') ? 0 : SENTENCE)
  }
  radio.until = at
}

// audio_ring sounds a tone by its name: the aircraft's own recording of it, or
// the game's caution or altitude warning.
export function audio_ring(name: string): void {
  if (sounds.has(name)) audio_say(name)
  else if (name === 'caution') audio_caution()
  else if (name === 'altitude') audio_law()
}

// audio_departure drives the departure/AoA warning each frame (NATOPS
// 2.8.2.5): yawing is the 0..1 intensity from the 40°/s onset to the 60°/s
// ceiling (tone pitch rises with it); steady holds the constant above-35°-AoA
// tone. Both zero = silent.
export function audio_departure(yawing: number, steady: boolean): void {
  if (!departure || !context || context.state !== 'running') return
  const t = now()
  const active = fitted && (steady || yawing > 0)
  departure.osc.frequency.setTargetAtTime(
    yawing > 0 ? 500 + 500 * Math.min(yawing, 1) : 600,
    t,
    0.05
  )
  departure.gain.gain.setTargetAtTime(active ? 0.07 : 0, t, 0.05)
}

// The near pass, the shot itself: a round that MISSES must not sound like one
// that fused. This opened on a 12 ms white transient at 1.4, which is an
// impulsive crack, which is what a warhead sounds like — and a pilot duly
// reported hearing a missile "detonate not far from me" about a pair that
// passed at 43 and 48 m and never armed (recording 01a0b090, 2026-09-17).
// Nothing in that fight fused at all. What a pass actually gives the ear is
// doppler: a rush that swells, sweeps DOWN through the moment of closest
// approach, and recedes. So there is no transient, and the sweep is baked into
// the buffer, because play() can only hang a STATIC filter on a shot.
export function flyby_shape(d: Float32Array, rate: number): void {
  void rate // the shape is a function of position through the buffer, not of the sample rate
  let last = 0
  let slow = 0
  for (let i = 0; i < d.length; i++) {
    const position = i / d.length
    // The pass sits at 30% of the buffer: everything before it is approach.
    const swell =
      position < 0.3
        ? Math.sin((position / 0.3) * Math.PI * 0.5)
        : Math.exp(-(position - 0.3) * 4.2)
    // Doppler on a noise band: a one-pole's coefficient IS its brightness, so
    // sweeping the coefficient through the pass is the pitch falling. Swept,
    // rather than decayed away from an attack, which is what reads as a crack.
    const bright = 0.06 + 0.69 / (1 + Math.exp((position - 0.32) * 14))
    const white = Math.random() * 2 - 1
    last = last + (white - last) * bright
    slow = slow + (last - slow) * 0.01 // shed the rumble: this should read as air, not thunder
    // 0.95 keeps the worst peak near 0.88 and the mean near 0.82 over repeated
    // renders. The old shot peaked at 2.16 and clipped hard, and that clipping
    // was itself part of the crack; the level it lost here is given back in
    // flyby_voice, where it can be set against range rather than by accident.
    d[i] = (last - slow) * swell * 0.95
  }
}

// audio_flyby (#80): an enemy round passing close without fusing. distance is
// the closest approach in metres; a burning motor arrives louder and brighter.
// flyby_voice is the decision on its own, so the character can be asserted
// without a browser (audio.ts logs only the NAME to dev_sounds, which cannot
// tell a pass from a detonation — the very confusion this cue caused).
export function flyby_voice(
  distance: number,
  burning: boolean
): { volume: number; cutoff: number } | null {
  const range = Math.max(0, Math.min(1, 1 - distance / 200))
  if (range <= 0) return null
  const near = Math.max(0, Math.min(1, 1 - distance / 60))
  return {
    // A round crossing inside 60 m should be startling: this reached 0.89 at
    // the 43 m pass the pilot reported as "not very loud", and now reaches
    // about 1.21 there with no transient carrying it.
    volume: (0.32 + 1.05 * range * range) * (burning ? 1.25 : 1),
    // Air absorption over the last stretch only. The old cue drove this to
    // 9.9 kHz close in, which sharpened the attack into the crack above; the
    // sweep in the buffer now carries the character, so this stays gentle.
    cutoff: 1200 + 3600 * near + 2400 * range,
  }
}

export function audio_flyby(
  distance: number,
  burning: boolean,
  x?: number,
  y?: number,
  z?: number
): void {
  const voice = flyby_voice(distance, burning)
  if (!voice) return
  const way = travel(distance, x, y, z)
  if (!way) return
  if (x !== undefined) playAt('flyby', voice.volume, x, y as number, z as number, voice.cutoff, way.delay, true)
  else play('flyby', voice.volume, voice.cutoff, way.delay)
}

// audio_seeker drives the 9M tone each frame: 0 silent, 1 search growl,
// 2 lock. strength (0..1) is how much heat the seeker is drinking — how deep
// inside its brightness-conditioned reach the target sits — and it makes the
// growl louder, higher and angrier as the shot improves, in both states.
// level (0..1) is the WPN volume control's.
export function audio_seeker(state: number, strength = 0, level = 1): void {
  if (!seeker || !context || context.state !== 'running') return
  const t = now()
  const lock = state === 2
  const heat = Math.max(0, Math.min(1, strength))
  // Growl: ~700 Hz rising toward ~950 as the seeker drinks (the real F-16 tape sits
  // at 700-990), with a small unsteady wander; the 64 Hz chop stays hard. Lock: the
  // ~2,956 Hz SEAM sing, steady, warbled at 242 Hz with a shallower swing.
  const base = lock
    ? 2956
    : 700 + heat * 250 + Math.sin(t * 3.1) * 12 + Math.sin(t * 7.7) * 6
  seeker.carrier.frequency.setTargetAtTime(base, t, 0.03)
  seeker.second.frequency.setTargetAtTime(base * 2, t, 0.03)
  seeker.chop.frequency.setTargetAtTime(lock ? 242 : 64, t, 0.05)
  // Growl: mostly closed between reticle passes (the pulse comb is the rasp).
  // Lock: a higher floor and shallower pulse — the sing with a warble on it.
  seeker.chopped.gain.setTargetAtTime(lock ? 0.45 : 0.12, t, 0.05)
  seeker.depth.gain.setTargetAtTime(lock ? 0.55 : 0.88, t, 0.05)
  // A ~3 kHz sine reads far louder than 700 Hz at equal amplitude: the lock
  // level sits lower.
  seeker.gain.gain.setTargetAtTime(
    state === 0 ? 0 : (lock ? 0.09 : 0.13) * (0.7 + 0.5 * heat) * level,
    t,
    0.05
  )
}

// The RWR in the headset (#28, #241): call every frame like the seeker with the
// set's alarm (rwr.ts) - 0 quiet, 1 a lock, 2 a threat engaging us - and the
// RWR volume control's level (0..1). The ALR-67's slow warbling, alternating
// tone marks a threat in the critical band and its fast one a threat actively
// engaging us; the pitches and rates are ours, the manuals giving none.
export const RWR_WARBLE = { low: 1050, high: 1400, slow: 4, fast: 12 } // Hz, Hz, and pitch changes a second
export function rwr_pitch(alarm: number, t: number): number {
  const rate = alarm >= 2 ? RWR_WARBLE.fast : RWR_WARBLE.slow
  return Math.floor(t * rate) % 2 ? RWR_WARBLE.high : RWR_WARBLE.low
}
export function audio_rwr(alarm: number, level: number): void {
  if (!alr || !context || context.state !== 'running') return
  const t = now()
  if (!fitted) alarm = 0
  if (alarm > 0) alr.osc.frequency.setTargetAtTime(rwr_pitch(alarm, t), t, 0.004)
  alr.gain.gain.setTargetAtTime(alarm > 0 ? 0.08 * level : 0, t, 0.02)
}

// The TACAN's identity in the headset: call every frame with whether the station's tone is keyed now and the TCN
// volume control's level (0..1). A quiet tone under the voice and the alerts, its edges eased over a few
// milliseconds so the keying does not click.
export function audio_tacan(keyed: boolean, level: number): void {
  if (!ident || !context || context.state !== 'running') return
  if (!fitted) keyed = false
  ident.gain.gain.setTargetAtTime(keyed ? 0.05 * level : 0, now(), 0.004)
}

// The release tone in the headset (#22): call every frame with the level of the radio it plays on, 0 for silence.
export function audio_pickle(level: number): void {
  if (!pickle || !context || context.state !== 'running') return
  pickle.gain.gain.setTargetAtTime(0.05 * level, now(), 0.004)
}

// New-threat tone (#28, #241): the ALR-67's single short tone, for a symbol
// that appears on the ring or moves to another band — rate-limited so a busy
// sky cannot machine-gun the headset.
let alrAt = 0
export function audio_rwr_paint(level: number): void {
  if (!context || context.state !== 'running' || level <= 0) return
  if (!fitted) return
  if (now() - alrAt < 0.6) return
  alrAt = now()
  const t = now()
  const osc = context.createOscillator()
  osc.type = 'triangle'
  osc.frequency.value = 2400
  const gain = context.createGain()
  gain.gain.value = 0
  osc.connect(gain).connect(bus('alerts'))
  gain.gain.setValueAtTime(0.001, t)
  gain.gain.exponentialRampToValueAtTime(0.001 + 0.109 * level, t + 0.02)
  gain.gain.exponentialRampToValueAtTime(0.001, t + 0.12)
  osc.start(t)
  osc.stop(t + 0.2)
}

// The low-altitude warning REPEATS while the condition holds (NATOPS
// 2.12.5.1: "continuously repeated until reset"), like the gear horn.
let lawAt = 0
export function audio_law(): void {
  if (!fitted || !context || context.state !== 'running') return
  if (now() - lawAt > 1.6) {
    lawAt = now()
    play('law', 2.2)
  }
}

// The gear horn repeats while the condition holds.
let hornAt = 0
export function audio_horn(active: boolean): void {
  if (!active || !fitted || !context || context.state !== 'running') return
  if (now() - hornAt > 1.1) {
    hornAt = now()
    play('horn', 7.0) // 7 dB over the engine at full afterburner, A-weighted: a 250 Hz sine gives up 8.6 dB to the weighting, and at 8.0 it passed full scale as it began
  }
}

// ---------------------------------------------------------------- remotes
// What flies and makes a noise: every other aircraft, the player's own as an
// outside view hears it, and each missile while its motor's sound is on its way.
// Its past is kept (hearing.ts), and what is heard of it now is where it was,
// and how hard it worked, when that sound left it. A voice is built only for one
// near enough to be heard.
interface Source {
  track: Track
  flying: Flying
  told: number // the world's time it was last told of
  ended: number | null // and when it made its last sound, once it is gone
  voice: Distant | null
  lit: boolean
}
interface Distant {
  kind: string
  dull: BiquadFilterNode // what the air takes on the way
  gain: GainNode
  panner: PannerNode
  jet: Aloud | null
  piston: Piston | null
  rotors: Voiced | null
  rocket: Loop | null
  gun: (Loop & { rate: number }) | null
}
interface Loop {
  source: AudioBufferSourceNode
  gain: GainNode
}
const sources = new Map<string, Source>()

// Flying is what a source's sound follows from.
export interface Flying {
  kind: string // its aircraft, or 'rocket' for a missile
  count: number // engines
  at: Place
  going: Place // its velocity, m/s
  nose: Place // the way it points
  power: number // thrust, a share of full dry power; 1 for a motor that burns
  reheat: number
  gun?: number // rounds a second while it fires
  piston?: Sound | null
  rotors?: Rotorcraft | null
}
const REACH = 9000 // m a jet is heard from at most
const VOICES = 12 // how many at once: past the nearest dozen, one more is lost among them
const NEAR_BY = 60 // m within which it grows no louder
const FADING = 0.8 // the power of the distance it falls by: a little under the air's own 1, as a recording is levelled
const OUT = 1.5 // how loud one engine of the F/A-18C is there at full dry power
let follows = true // whether an outside view's camera flies along with the jet
let bent = 1 // the pitch of the player's own as an outside view hears it

// audio_pass judges a close pass from a jet's range to the pilot at each world
// step: the moment the range starts opening after closing inside 180 m at a
// real speed between the two, the passer gets the same near-pass roar a
// missile earned in #80 — the Doppler hum alone undersold a jet tearing past.
// Judged once a frame, time compression put the pass between two looks: at 64×
// a head-on pair closes a kilometre a frame. The speed is the two jets'
// relative speed, not the closure along the line between them: that falls
// through zero at the closest point, so a pass judged on it at 80 m/s almost
// never sounded.
type Pass = { range?: number; at?: number }
const passes = new Map<string, Pass>()
// passed reads one look at a jet's range and the two jets' relative speed at
// time (seconds), and returns the closest range of a pass that has just
// opened, or null: inside 180 m at over 80 m/s, at most one pass in 5 s.
export function passed(p: Pass, range: number, speed: number, time: number): number | null {
  const last = p.range
  p.range = range
  if (last === undefined || range <= last || last >= 180 || speed <= 80 || time - (p.at ?? -9) <= 5) return null
  p.at = time
  return last
}
export function audio_pass(
  key: string,
  range: number,
  speed: number,
  reheat: boolean,
  x: number,
  y: number,
  z: number
): void {
  if (!context || !master || context.state !== 'running') return
  const p = passes.get(key) ?? {}
  passes.set(key, p)
  const closest = passed(p, range, speed, now())
  if (closest !== null) audio_flyby(closest, reheat, x, y, z)
}

// audio_remote tells of a source, once a frame, at the world's time; its close
// passes are the caller's to judge with audio_pass. What of it is heard is worked
// out as the ear is placed (audio_listener).
export function audio_remote(key: string, flying: Flying, time: number): void {
  heat.set(key, flying.reheat > 0.3) // the ledger a probe can read: which contacts are audibly in reheat
  let s = sources.get(key)
  if (!s) sources.set(key, (s = { track: new Track(), flying, told: time, ended: null, voice: null, lit: flying.reheat > 0.05 }))
  s.flying = flying
  s.told = time
  s.ended = null
  s.track.note(time, flying.at, flying.going, flying.nose, [flying.power, flying.reheat, flying.gun ?? 0])
}

// audio_motor tells of a missile, once a frame: where it is, the way it points,
// and whether its motor burns. Its velocity is read from its places.
const rounds = new Map<string, { at: Place; time: number; going: Place }>()
export function audio_motor(key: string, at: Place, nose: Place, burning: boolean, time: number): void {
  const last = rounds.get(key)
  if (!burning) {
    if (last) audio_remote_drop(key)
    return
  }
  const gone = last ? time - last.time : 0
  let going = last?.going ?? { x: nose.x * 300, y: nose.y * 300, z: nose.z * 300 }
  if (last && gone > 1e-4 && gone < 1) {
    const now = { x: (at.x - last.at.x) / gone, y: (at.y - last.at.y) / gone, z: (at.z - last.at.z) / gone }
    if (Math.hypot(now.x, now.y, now.z) < 2500) going = { x: (going.x + now.x) / 2, y: (going.y + now.y) / 2, z: (going.z + now.z) / 2 }
  }
  if (!last || gone > 1e-4) rounds.set(key, { at: { x: at.x, y: at.y, z: at.z }, time, going })
  audio_remote(key, { kind: 'rocket', count: 1, at: { x: at.x, y: at.y, z: at.z }, going, nose, power: 1, reheat: 0 }, time)
}

// audio_remote_drop says a source is gone: what sound it made is heard till the
// last of it has come.
export function audio_remote_drop(key: string): void {
  heat.delete(key)
  passes.delete(key)
  rounds.delete(key)
  const s = sources.get(key)
  if (!s) return
  if (s.voice) s.ended ??= s.told
  else sources.delete(key)
}

function silence(key: string): void {
  const s = sources.get(key)
  if (s?.voice) distant_drop(s.voice)
  sources.delete(key)
}

function distant(c: AudioContext, flying: Flying): Distant {
  const dull = c.createBiquadFilter()
  dull.type = 'lowpass'
  const gain = c.createGain()
  gain.gain.value = 0
  const panner = c.createPanner()
  panner.panningModel = 'equalpower'
  panner.distanceModel = 'exponential'
  panner.refDistance = NEAR_BY
  panner.rolloffFactor = FADING
  dull.connect(gain).connect(panner).connect(out('boom'))
  const light = flying.piston || flying.rotors
  return {
    kind: voice_kind(flying),
    dull,
    gain,
    panner,
    jet: light || flying.kind === 'rocket' ? null : aloud(c, engine(flying.kind), flying.count, dull),
    piston: flying.piston ? airscrew(flying.piston.blades, dull) : null,
    rotors: flying.rotors ? voiced(c, H125, dull, false) : null,
    rocket: flying.kind === 'rocket' ? quiet(c, laid(c, 'motor', motor_shape), dull) : null,
    gun: null,
  }
}
const voice_kind = (f: Flying) => `${f.kind} ${f.piston?.blades ?? 0} ${!!f.rotors}`

// quiet is a loop that plays unheard till its gain is raised.
function quiet(c: AudioContext, buffer: AudioBuffer, to: AudioNode): Loop {
  const gain = c.createGain()
  gain.gain.value = 0
  gain.connect(to)
  return { source: looping(c, buffer, gain), gain }
}
function loop_drop(l: Loop | null): void {
  if (!l) return
  l.source.stop()
  l.source.disconnect()
  l.gain.disconnect()
}

function distant_drop(d: Distant): void {
  d.gain.gain.value = 0
  d.jet?.drop()
  if (d.piston) airscrew_drop(d.piston)
  d.rotors?.drop()
  loop_drop(d.rocket)
  loop_drop(d.gun)
  for (const node of [d.dull, d.gain, d.panner]) node.disconnect()
}

// distant_mix sets what is heard of a source now.
function distant_mix(key: string, s: Source, at: Place, moving: Place, time: number, voiced: boolean): void {
  const c = context as AudioContext
  const t = now()
  const f = s.flying
  const mine = key === 'own'
  if (mine && !outsideView) {
    if (s.voice) distant_drop(s.voice)
    s.voice = null
    s.lit = f.reheat > 0.05
    bent = 1
    return
  }
  let h = s.track.heard(time, at, moving)
  if (mine && follows) {
    // the camera flies with the jet: what it hears is as it is made. So near, the
    // whole length of the exhaust is beside it, and it hears no less than 40
    // degrees off the tail would.
    const way = { x: at.x - f.at.x, y: at.y - f.at.y, z: at.z - f.at.z }
    const distance = Math.hypot(way.x, way.y, way.z)
    const over = distance * Math.hypot(f.nose.x, f.nose.y, f.nose.z)
    h = { at: f.at, time, distance, bend: 1, bearing: Math.min((140 * Math.PI) / 180, over > 0 ? Math.acos(Math.min(1, Math.max(-1, (way.x * f.nose.x + way.y * f.nose.y + way.z * f.nose.z) / over))) : Math.PI), speed: 0, state: [f.power, f.reheat, f.gun ?? 0], boom: 0 }
  }
  if (s.ended !== null && (h ? h.time >= s.ended - 0.05 : time - s.ended > REACH / 300)) return silence(key)
  if (mine) bent = h ? h.bend : 1
  if (h?.boom && f.kind !== 'rocket') playAt('boom', boomed(h.distance, h.boom), h.at.x, h.at.y, h.at.z, dulled(h.distance))
  if (mine && (f.piston || f.rotors)) {
    // a propeller's engine and a helicopter's have their own way out (exteriorPan)
    if (h && exteriorPan) place(exteriorPan, h.at, t)
    return
  }
  if (!h || h.distance > REACH || !voiced) {
    s.voice?.gain.gain.setTargetAtTime(0, t, 0.02)
    if (s.voice && h) {
      distant_drop(s.voice)
      s.voice = null
    }
    return
  }
  if (s.voice && s.voice.kind !== voice_kind(f)) {
    distant_drop(s.voice)
    s.voice = null
  }
  const d = (s.voice ??= distant(c, f))
  const [power, reheat, rate] = h.state
  place(d.panner, h.at, t)
  d.dull.frequency.setTargetAtTime(dulled(h.distance), t, smooth)
  d.gain.gain.setTargetAtTime(f.piston || f.rotors ? 0.8 : OUT, t, 0.02)
  d.jet?.set({ power, reheat }, h.bearing, h.speed, h.bend, t)
  if (d.piston) airscrew_mix(d.piston, f.piston ?? null, true, h.bend)
  d.rotors?.set(f.rotors ?? null, true, t, h.bend)
  if (d.rocket) {
    d.rocket.gain.gain.setTargetAtTime(0.35 * power * (0.35 + 0.65 * Math.min(1, h.bearing / 2)), t, 0.03)
    d.rocket.source.playbackRate.setTargetAtTime(Math.max(0.3, h.bend), t, smooth)
  }
  if (rate && d.gun?.rate !== rate) {
    loop_drop(d.gun)
    d.gun = { ...quiet(c, stream(c, rate), d.dull), rate }
  }
  d.gun?.gain.gain.setTargetAtTime(rate ? 1 : 0, t, 0.015)
  const burning = reheat > 0.05
  if (burning && !s.lit && d.jet) playAt('lit', Math.min(0.9, (0.9 * NEAR_BY) / Math.max(h.distance, NEAR_BY)), h.at.x, h.at.y, h.at.z, dulled(h.distance))
  s.lit = burning
}

// stream is half a second and more of a gun's shots as they are heard outside
// its jet, a loop of whole ones.
function stream(c: AudioContext, rate: number): AudioBuffer {
  const name = `outside ${rate}`
  if (!shots[name]) {
    const buffer = c.createBuffer(1, Math.round(c.sampleRate * burst_length(rate)), c.sampleRate)
    stream_shape(buffer.getChannelData(0), c.sampleRate, rate)
    shots[name] = buffer
  }
  return shots[name]
}

function place(panner: PannerNode, at: Place, t: number): void {
  panner.positionX.setTargetAtTime(at.x, t, smooth)
  panner.positionY.setTargetAtTime(at.y, t, smooth)
  panner.positionZ.setTargetAtTime(at.z, t, smooth)
}

// audio_carry moves all that is heard of the world into another frame, with it.
export function audio_carry(moved: (p: Place) => Place, turned: (p: Place) => Place): void {
  for (const s of sources.values()) s.track.carry(moved, turned)
  for (const r of rounds.values()) {
    r.at = moved({ ...r.at })
    r.going = turned({ ...r.going })
  }
  for (const p of placed) {
    p.at = moved({ ...p.at })
    p.panner.positionX.value = p.at.x
    p.panner.positionY.value = p.at.y
    p.panner.positionZ.value = p.at.z
  }
  if (ear) ear = { at: moved({ ...ear.at }), moving: turned({ ...ear.moving }) }
}

// audio_reset ends what one mission left playing before the next begins, or
// the page moves on: every source's voice (each a looping source that would
// otherwise sound from its last place for as long as the page lives), the gun's
// loop, and the pass, reheat and cadence ledgers.
export function audio_reset(): void {
  for (const key of [...sources.keys()]) silence(key)
  rounds.clear()
  placed = []
  ear = null
  lit = false
  passes.clear()
  heat.clear()
  if (gunLoop) {
    gunLoop.stop()
    gunLoop.disconnect()
    gunLoop = null
    gunGain = null
  }
  if (tone) tone.gain.gain.value = 0
  rotors?.set(null, false, now()) // and forgets whether it stood
  gunFiring = false
  for (const { tail } of streams.values()) tail?.stop()
  streams.clear()
  servoAt = -1
  pumpAt = -1
  pulled = 0
  canopy?.gain.setTargetAtTime(0, now(), 0.05)
  if (motors) motor_mix(null, false)
}

// The listener rides the camera, or sits in the pilot's seat where nothing is
// drawn from one. moving is its velocity, and time the world's, by which all
// that is on its way to it is heard.
export function audio_listener(
  x: number,
  y: number,
  z: number,
  fx: number,
  fy: number,
  fz: number,
  ux: number,
  uy: number,
  uz: number,
  moving: Place = { x: 0, y: 0, z: 0 },
  time = 0
): void {
  const at = { x, y, z }
  // put elsewhere, as a flypast's camera is ahead of the jet again, it hears no boom of the leap
  if (ear && Math.hypot(x - ear.at.x, y - ear.at.y, z - ear.at.z) > 100) for (const s of sources.values()) s.track.cut()
  ear = { at, moving: { x: moving.x, y: moving.y, z: moving.z } }
  // one no longer told of is gone, or the world has stopped telling
  for (const [key, s] of sources) if (s.ended === null && time - s.told > 0.5 * Math.max(1, pace)) audio_remote_drop(key)
  if (!context || context.state !== 'running') return
  const l = context.listener
  const t = now()
  const away = (s: Source) => Math.hypot(s.flying.at.x - x, s.flying.at.y - y, s.flying.at.z - z)
  const nearest = [...sources].sort((a, b) => away(a[1]) - away(b[1]))
  nearest.forEach(([key, s], n) => distant_mix(key, s, at, ear!.moving, time, n < VOICES))
  if (l.positionX) {
    l.positionX.setTargetAtTime(x, t, smooth)
    l.positionY.setTargetAtTime(y, t, smooth)
    l.positionZ.setTargetAtTime(z, t, smooth)
    l.forwardX.setTargetAtTime(fx, t, smooth)
    l.forwardY.setTargetAtTime(fy, t, smooth)
    l.forwardZ.setTargetAtTime(fz, t, smooth)
    l.upX.setTargetAtTime(ux, t, smooth)
    l.upY.setTargetAtTime(uy, t, smooth)
    l.upZ.setTargetAtTime(uz, t, smooth)
  } else {
    // A listener without the AudioParams (Firefox's) is placed by the older
    // calls, as three.js's own AudioListener does: left alone it heard
    // everything from the frame's anchor, up to 4 km from the pilot.
    l.setPosition(x, y, z)
    l.setOrientation(fx, fy, fz, ux, uy, uz)
  }
}
