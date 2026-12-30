// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// Replay: a stored flight recording (the ACMI text the recorder writes,
// acmi.ts) read back into one track per object, and the scene at any moment of
// it - every jet and missile where the recording had it, interpolated between
// the samples. The engine draws what this returns; nothing here flies.
// Dependency-free so it unit-tests without WebGL.
import { BOMB_KIND, EARTH, metres } from './acmi'

interface Frame {
  time: number // s from the start of the recording
  x: number // world frame metres (earth.ts EARTH); the engine carries them into its own
  y: number
  z: number
  roll: number // degrees, the recorder's own conventions
  pitch: number
  yaw: number
  properties: Record<string, string> // everything the object carries at this sample, the delta-suppressed ones carried forward
}

interface Track {
  id: number
  samples: number[] // the recording's sample indices this object appears in, ascending
  frames: Frame[] // one per entry in samples
  rates?: number[][] // each frame's velocity, m/s, fitted when first drawn (rate)
}

export interface Playback {
  information: Record<string, string> // the header's global properties: Title, ReferenceTime, Match_*
  times: number[] // every sample's time, s from the start
  tracks: Map<number, Track>
  own: number // the recorded id of the pilot's own jet, -1 when there is none
  duration: number // s
}

export interface Pose {
  id: number
  x: number
  y: number
  z: number
  roll: number
  pitch: number
  yaw: number
  vx: number // m/s, from the samples either side
  vy: number
  vz: number
  properties: Record<string, string>
  over: boolean // the last sample of one of its lives: the recording's next is without it
  since: number // s since that sample, 0 while there is a next: how long ago it was last seen
  final: boolean // the object's last sample: it is gone after this one
}

// Death is how, when and where one of an aircraft's lives ended.
export interface Death {
  id: number
  time: number // s from the start of the recording
  x: number // world frame metres
  y: number
  z: number
  properties: Record<string, string>
}

// EVENTS are the channels that happen rather than hold: written on the sample
// they happened on and never carried forward, so a replay raises each once.
const EVENTS = ['Radio', 'Notice']
// ENDINGS are the channels that say how a life ended. They hold to the end of
// that life: an object that comes back after a sample without it - a pilot who
// respawned - is alive again, and the death before is not his.
const ENDINGS = ['Fate', 'Killer', 'Intact', 'Eject', 'Wreck']
// LISTS hold several texts joined by semicolons (acmi.ts list), kept escaped
// so items can split them.
const LISTS = ['Radio', 'Notice']
// SENSED is the sensor picture, which the recorder writes whole whenever any
// part of it changes (acmi.ts): a line carrying any of it carries every part
// that holds, so a part it leaves out - the lock, the boxed jet - has gone.
const SENSED = [
  'Radar',
  'Antenna',
  'Bars',
  'Lock',
  'RwrLock',
  'RwrMissile',
  'Jammer',
  'Target',
]

// split cuts a line at the separators a backslash does not escape.
function split(line: string, separator: string): string[] {
  const parts: string[] = []
  let part = ''
  for (let i = 0; i < line.length; i++) {
    const c = line[i]
    if (c === '\\' && i + 1 < line.length) {
      part += c + line[i + 1]
      i++
    } else if (c === separator) {
      parts.push(part)
      part = ''
    } else part += c
  }
  parts.push(part)
  return parts
}

// unescape undoes acmi.ts text and field: the three sequences they write, a
// doubled backslash and an escaped comma or semicolon. Any other backslash is
// the text's own, as a recording written before the escaping keeps it.
function unescape(value: string): string {
  return value.replace(/\\([\\,;])/g, '$1')
}

// items reads a list channel (Radio, Notice) back into its texts.
export function items(value: string | undefined): string[] {
  if (!value) return []
  return split(value, ';').map(unescape)
}

// parse reads a recording. It never throws: a line it cannot read is skipped,
// and text with no samples at all is an empty playback of no duration.
export function parse(text: string): Playback {
  const information: Record<string, string> = {}
  const times: number[] = []
  const tracks = new Map<number, Track>()
  const latest = new Map<number, Frame>() // each object's newest frame, whose properties carry forward
  const degrees = new Map<number, [number, number, number]>() // each object's last longitude, latitude and height
  for (const raw of text.split('\n')) {
    const line = raw.replace(/\r$/, '')
    if (!line) continue
    if (line.startsWith('#')) {
      const time = parseFloat(line.slice(1))
      if (Number.isFinite(time)) times.push(time)
      continue
    }
    if (line.startsWith('0,')) {
      // Global properties: the header's, and any written between samples.
      // Escaped as every other value is (acmi.ts field), so a title or a
      // match's name shows its own backslash, not a doubled one.
      const at = line.indexOf('=')
      if (at > 2 && !times.length)
        information[line.slice(2, at)] = unescape(line.slice(at + 1))
      continue
    }
    // A removal line says the object is gone; the recorder writes every live
    // object at every sample, so its absence from the next one says the same.
    if (!times.length || line.startsWith('-')) continue
    const comma = line.indexOf(',')
    if (comma < 1) continue
    const id = parseInt(line.slice(0, comma), 16)
    if (!Number.isFinite(id)) continue
    const previous = latest.get(id)
    const frame: Frame = {
      time: times[times.length - 1],
      x: previous?.x ?? 0,
      y: previous?.y ?? 0,
      z: previous?.z ?? 0,
      roll: previous?.roll ?? 0,
      pitch: previous?.pitch ?? 0,
      yaw: previous?.yaw ?? 0,
      properties: { ...(previous?.properties ?? {}) },
    }
    for (const event of EVENTS) delete frame.properties[event]
    const seen = tracks.get(id)?.samples
    if (seen && seen[seen.length - 1] < times.length - 2)
      for (const ending of ENDINGS) delete frame.properties[ending]
    const parts = split(line.slice(comma + 1), ',')
    if (parts.some((part) => SENSED.includes(part.slice(0, part.indexOf('=')))))
      for (const key of SENSED) delete frame.properties[key]
    for (const part of parts) {
      const at = part.indexOf('=')
      if (at < 1) continue
      const key = part.slice(0, at)
      const value = part.slice(at + 1)
      if (key !== 'T') {
        frame.properties[key] = LISTS.includes(key) ? value : unescape(value)
        continue
      }
      // T=longitude|latitude|altitude|roll|pitch|yaw; an empty field is
      // unchanged since the object's last sample.
      const fields = value.split('|')
      const number = (i: number) => {
        const v = fields[i]
        if (v === undefined || v === '') return null
        const n = parseFloat(v)
        return Number.isFinite(n) ? n : null
      }
      const last = degrees.get(id)
      const longitude = number(0) ?? last?.[0]
      const latitude = number(1) ?? last?.[1]
      const altitude = number(2) ?? last?.[2] ?? 0
      if (longitude !== undefined && latitude !== undefined) {
        degrees.set(id, [longitude, latitude, altitude])
        const at = metres(longitude, latitude, altitude, information.Earth === EARTH)
        frame.x = at.x
        frame.y = at.y
        frame.z = at.z
      }
      if (fields.length >= 6) {
        frame.roll = number(3) ?? frame.roll
        frame.pitch = number(4) ?? frame.pitch
        frame.yaw = number(5) ?? frame.yaw
      }
    }
    let track = tracks.get(id)
    if (!track) {
      track = { id, samples: [], frames: [] }
      tracks.set(id, track)
    }
    const sample = times.length - 1
    if (track.samples[track.samples.length - 1] === sample)
      track.frames[track.frames.length - 1] = frame
    else {
      track.samples.push(sample)
      track.frames.push(frame)
    }
    latest.set(id, frame)
  }
  // The pilot's own jet is recorded as 1; a recording without it follows the
  // first aircraft there is.
  let own = tracks.has(1) ? 1 : -1
  if (own < 0) {
    for (const track of tracks.values()) {
      if ((track.frames[0].properties.Type ?? '').includes('Air')) {
        own = track.id
        break
      }
    }
  }
  return {
    information,
    times,
    tracks,
    own,
    duration: times.length ? times[times.length - 1] : 0,
  }
}

// turn folds an angle difference into -180..180, so a heading through north
// interpolates the short way round.
function turn(degrees: number): number {
  return ((((degrees + 180) % 360) + 360) % 360) - 180
}

// search finds value in an ascending array, -1 when it is not there.
function search(values: number[], value: number): number {
  let low = 0
  let high = values.length - 1
  while (low <= high) {
    const middle = (low + high) >> 1
    if (values[middle] === value) return middle
    if (values[middle] < value) low = middle + 1
    else high = middle - 1
  }
  return -1
}

// sample is the index of the last sample at or before time.
function sample(times: number[], time: number): number {
  let low = 0
  let high = times.length - 1
  if (high < 0) return -1
  if (time <= times[0]) return 0
  while (low < high) {
    const middle = (low + high + 1) >> 1
    if (times[middle] <= time) low = middle
    else high = middle - 1
  }
  return low
}

// REACH is how many samples either side of one its velocity is fitted over:
// seven samples, 0.6 s, average the writer's rounding out, and the fit is
// centred, so it lags nothing.
const REACH = 3

// rate fits every frame's velocity: the least-squares slope of the track's
// positions over the samples within REACH either side that it appears in
// without a break, so a jet that vanished and came back is never fitted
// across the gap. Fitted once per track, on first use.
function rate(track: Track): number[][] {
  if (track.rates) return track.rates
  const rates: number[][] = []
  for (let i = 0; i < track.frames.length; i++) {
    let low = i
    let high = i
    while (
      low > i - REACH &&
      low > 0 &&
      track.samples[low - 1] === track.samples[low] - 1
    )
      low--
    while (
      high < i + REACH &&
      high < track.frames.length - 1 &&
      track.samples[high + 1] === track.samples[high] + 1
    )
      high++
    const centre = track.frames[i]
    if (high === low) {
      rates.push([0, 0, 0])
      continue
    }
    let mean = 0
    for (let j = low; j <= high; j++) mean += track.frames[j].time
    mean /= high - low + 1
    let spread = 0
    const slope = [0, 0, 0]
    for (let j = low; j <= high; j++) {
      const frame = track.frames[j]
      const dt = frame.time - mean
      spread += dt * dt
      slope[0] += dt * (frame.x - centre.x)
      slope[1] += dt * (frame.y - centre.y)
      slope[2] += dt * (frame.z - centre.z)
    }
    rates.push(spread > 0 ? slope.map((v) => v / spread) : [0, 0, 0])
  }
  track.rates = rates
  return rates
}

// CONTINUOUS are the channels a replay reads as quantities, blended between
// samples so the HUD's numbers and the engines move rather than step ten
// times a second.
const CONTINUOUS = [
  'AOA',
  'Beta',
  'YawRate',
  'G',
  'TAS',
  'IAS',
  'Mach',
  'FuelWeight',
  'FuelWeight2',
  'FuelWeight3',
  'Throttle',
  'Afterburner',
  'Gear',
  'Hook',
  'Open',
  'Stress',
  'Spool',
  'Thrust',
  'SpeedBrake',
  'Buffet',
  'Tremor',
  'Stick',
  'Lateral',
  'Pedal',
  'Surfaces',
  'Hoses',
  'Boom',
  'Parachute',
  'Propeller',
]

// blend is a frame's properties with its continuous channels carried the
// fraction f of the way to the next frame's. A channel holding several
// numbers (Surfaces) is carried number by number.
function blend(
  a: Record<string, string>,
  b: Record<string, string>,
  f: number
): Record<string, string> {
  let out: Record<string, string> | null = null
  for (const key of CONTINUOUS) {
    const from = a[key]
    const to = b[key]
    if (from === undefined || to === undefined || from === to) continue
    const x = from.split('|').map(Number)
    const y = to.split('|').map(Number)
    if (x.length !== y.length || ![...x, ...y].every(Number.isFinite)) continue
    out ??= { ...a }
    out[key] = x.map((v, i) => v + (y[i] - v) * f).join('|')
  }
  return out ?? a
}

// scene is every object present at time, each interpolated toward its next
// sample. An object is present from its first sample to its last, and between
// two samples when it appears in the earlier one. Positions and velocities
// are the world frame's.
export function scene(p: Playback, time: number): Pose[] {
  const k = sample(p.times, time)
  if (k < 0) return []
  const poses: Pose[] = []
  for (const track of p.tracks.values()) {
    const i = search(track.samples, k)
    if (i < 0) continue
    const a = track.frames[i]
    const next = track.samples[i + 1] === k + 1 ? track.frames[i + 1] : null
    const span = next ? next.time - a.time : 0
    const f =
      next && span > 0 ? Math.min(1, Math.max(0, (time - a.time) / span)) : 0
    const dx = next ? next.x - a.x : 0
    const dy = next ? next.y - a.y : 0
    const dz = next ? next.z - a.z : 0
    // The velocity is each sample's fitted rate, blended across the interval,
    // not the step between two samples: that difference carried the writer's
    // rounding (altitude to a decimetre, 0.1 s apart, is a metre a second of
    // vertical speed) and changed at every sample, and the flight path marker
    // and the vertical speed drawn from it jumped by degrees and thousands of
    // feet a minute in a frame.
    const rates = rate(track)
    const va = rates[i]
    const vb = next ? rates[i + 1] : va
    const properties = next
      ? blend(a.properties, next.properties, f)
      : a.properties
    poses.push({
      id: track.id,
      x: a.x + dx * f,
      y: a.y + dy * f,
      z: a.z + dz * f,
      roll: next ? a.roll + turn(next.roll - a.roll) * f : a.roll,
      pitch: next ? a.pitch + (next.pitch - a.pitch) * f : a.pitch,
      yaw: next ? (a.yaw + turn(next.yaw - a.yaw) * f + 360) % 360 : a.yaw,
      vx: va[0] + (vb[0] - va[0]) * f,
      vy: va[1] + (vb[1] - va[1]) * f,
      vz: va[2] + (vb[2] - va[2]) * f,
      properties,
      over: !next,
      since: next ? 0 : Math.max(0, time - a.time),
      final: !next && i === track.frames.length - 1,
    })
  }
  return poses
}

// deaths is every death a recording holds, in the order they happened: each
// aircraft's last sample before the recording loses it, where that sample says
// how the life ended. A pilot who respawns is one object with several. One
// that says nothing - a jet out of range, one still flying at the end, another
// pilot's in a recording from before his were kept - is no death.
export function deaths(p: Playback): Death[] {
  const list: Death[] = []
  for (const track of p.tracks.values())
    track.frames.forEach((frame, i) => {
      const { x, y, z, time, properties } = frame
      if (!properties.Fate || !(properties.Type ?? '').startsWith('Air')) return
      if (track.samples[i + 1] === track.samples[i] + 1) return
      list.push({ id: track.id, time, x, y, z, properties })
    })
  return list.sort((a, b) => a.time - b.time)
}

// released names the stores a jet let go as bombs after one moment and by
// another: each is an object of its own from the sample its place is empty on.
export function released(p: Playback, jet: number, from: number, to: number): string[] {
  const names: string[] = []
  for (const track of p.tracks.values()) {
    const { time, properties } = track.frames[0]
    if (properties.Type !== BOMB_KIND || time <= from || time > to) continue
    if (parseInt(properties.Parent ?? '', 16) === jet) names.push(properties.Name)
  }
  return names
}

// number reads a numeric property, or the fallback when it is absent or empty.
export function number(
  properties: Record<string, string>,
  key: string,
  fallback: number
): number {
  const raw = properties[key]
  if (raw === undefined || raw === '') return fallback
  const value = parseFloat(raw)
  return Number.isFinite(value) ? value : fallback
}
