// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// A targeting pod: where it looks, what it holds, its range and its laser's
// states (claude/plans/air-ground.md, The targeting pod's picture). Shared by every
// aircraft that carries one. What draws its picture is the engine's; its page, its
// buttons and its marks on the HUD are each aircraft's own. Pure: the jet, the
// ground and the things on it are handed in.
//
// Places and directions are the world's, metres: x east, y up, z south. The jet's
// own frame is its points file's: x forward, y up, z right.

export interface Vector {
  x: number
  y: number
  z: number
}
export type Triple = readonly [number, number, number]
export type Sensor = 'infrared' | 'television'
export type Hold = 'slave' | 'place' | 'area' | 'point' | 'rates'

// Sight is what the aircraft says of its pod: metres and degrees, as its points file
// has them. middle, forward and up are the pod's middle and the ways it points, in
// the jet's frame; pivot the point its head turns about, in the pod's own; pitch the
// head's travel off the pod's nose, and as it rolls all the way round, the cone it
// reaches; fields how far across each picture sees; hidden the elevations the jet
// covers, a list for each step of bearing off the nose (tools/f16/hides.py).
export interface Sight {
  middle: Triple
  forward: Triple
  up: Triple
  pivot: Triple
  pitch: readonly [number, number]
  fields: Record<Sensor, { wide: number; narrow: number }>
  hidden: {
    step: number
    clean: readonly (readonly (readonly [number, number])[])[]
    laden: readonly (readonly (readonly [number, number])[])[]
  }
}

// Own is the jet this moment: forward, up and right are the ways its axes point.
export interface Own {
  position: Vector
  forward: Vector
  up: Vector
  right: Vector
  laden: boolean // its tanks, launchers and pylons on
  switch: 'off' | 'standby' | 'on'
  shut: boolean // the head is to stay turned in, as this aircraft has it: the Litening's with the gear down or stopped on the ground
  laser: 'safe' | 'armed' | 'training'
  trigger: boolean // the laser asked to fire
}

// Thing is what a point track can hold: a vehicle, a ship, an aircraft.
export interface Thing {
  id: number | string
  position: Vector
  velocity: Vector
  size: number // m, half its length
}

// World is what the pod looks at. meet is where a line of sight first strikes the
// ground or the sea, null in the sky; clear whether nothing solid stands between.
export interface World {
  meet(from: Vector, toward: Vector): Vector | null
  clear(from: Vector, to: Vector): boolean
  things: readonly Thing[]
}

// Cue is what a slaved pod follows: a place, or a direction in the world.
export type Cue = { place: Vector } | { toward: Vector }

export interface Pod {
  power: 'off' | 'warming' | 'standby' | 'operating'
  stowed: boolean // its windows turned in: no picture
  sensor: Sensor
  polarity: 'white' | 'black' // how hot shows, in infrared
  gain: number | null // the picture's contrast, 0 to 1, null for automatic
  level: number | null // and its brightness, the same
  narrow: boolean
  zoom: number // times the field's own, 1 up
  field: number // rad, across the picture as it is now
  hold: Hold
  coasting: boolean // what it held is out of its sight, and it goes on as that was moving
  masked: boolean // the jet is in its way, or the place is past its head's reach
  place: Vector | null // where it looks: the ground there, or the thing held. x grows to the east and z to the south, so metres north are -z
  bearing: number // rad off the jet's nose, + right
  elevation: number // rad, + up
  north: number // rad, which way north lies on the picture, clockwise from up
  range: number | null // m, slant
  measured: boolean // the laser gave the range
  half: { x: number; y: number } | null // the held thing's box, shares of the picture's half
  laser: { armed: boolean; training: boolean; firing: boolean; code: number }

  eye: Vector // the point it looks from
  look: Vector | null // the way it looks, null before anything has sent it anywhere
  crown: Vector // the way the picture's top points
  warmth: number // s since its power came on
  cue: Cue | null
  held: Thing['id'] | null
  drift: Vector // how the thing held was last moving, m/s
  push: { x: number; y: number } // the slew control, -1 to 1, right and up
}

// prism is how far along a line (a unit vector) from a point it first meets an
// upright block, given by its outline (x and z, corner by corner) and the height of
// its flat top; null where it misses, or meets it past reach or from inside.
export function prism(from: Vector, toward: Vector, outline: readonly (readonly number[])[], top: number, reach: number): number | null {
  let best: number | null = null,
    inside = false
  const take = (t: number): void => {
    if (t >= 0 && t <= reach && (best === null || t < best)) best = t
  }
  const roof = toward.y < 0 ? (top - from.y) / toward.y : -1,
    x = from.x + toward.x * roof,
    z = from.z + toward.z * roof
  for (let i = 0, j = outline.length - 1; i < outline.length; j = i++) {
    const [ax, az] = outline[j],
      [bx, bz] = outline[i]
    if (az > z !== bz > z && x < ((bx - ax) * (z - az)) / (bz - az) + ax) inside = !inside
    const ex = bx - ax,
      ez = bz - az,
      across = toward.x * ez - toward.z * ex
    if (Math.abs(across) < 1e-12) continue
    const t = ((ax - from.x) * ez - (az - from.z) * ex) / across,
      along = ((ax - from.x) * toward.z - (az - from.z) * toward.x) / across
    if (along >= 0 && along <= 1 && from.y + toward.y * t <= top) take(t)
  }
  if (roof >= 0 && inside) take(roof)
  return best
}

const D = Math.PI / 180
// Guesses, no source giving them: how long the pod takes to cool its infrared camera
// and start, how fast its head turns, how fast the slew control moves the picture,
// how near the cross a thing must be to be taken, and how far its laser ranges.
export const WARM = 30 // s
export const TURN = 60 * D // rad/s
export const SLEW = 0.6 // of the field across, a second, at full deflection
export const GATE = 0.1 // of the field across, either side of the cross
export const REACH = 25_000 // m
export const CODE = 1688 // the laser's code as the pre-flight leaves it
// coded is whether a laser code is one the sets will take: four digits, the first a 1 and the rest 1 to 8, since the
// sets read the three after the leading 1 as octal. It is the code that pairs a spot with the weapons allowed to take
// it, this pilot's own and any wingman's on the same one, so the server checks the same rule (world battle.Codes) and
// refuses a sample or an event carrying anything else.
export function coded(code: unknown): boolean {
  if (typeof code !== 'number' || !Number.isInteger(code) || Math.floor(code / 1000) !== 1) return false
  for (const place of [1, 10, 100]) {
    const digit = Math.floor(code / place) % 10
    if (digit < 1 || digit > 8) return false
  }
  return true
}
export const ZOOM = 2 // the most a picture is magnified (the DCS F/A-18C guide: twice)
const SMALLEST = 0.03 // of the picture's half: the least box drawn round a thing

const v = (x: number, y: number, z: number): Vector => ({ x, y, z })
const add = (a: Vector, b: Vector, k = 1): Vector =>
  v(a.x + b.x * k, a.y + b.y * k, a.z + b.z * k)
const dot = (a: Vector, b: Vector): number => a.x * b.x + a.y * b.y + a.z * b.z
const cross = (a: Vector, b: Vector): Vector =>
  v(a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x)
const size = (a: Vector): number => Math.hypot(a.x, a.y, a.z)
const unit = (a: Vector): Vector => {
  const n = size(a) || 1
  return v(a.x / n, a.y / n, a.z / n)
}
const between = (a: Vector, b: Vector): number =>
  Math.atan2(size(cross(a, b)), dot(a, b))
const limit = (x: number, low: number, high: number): number =>
  Math.min(high, Math.max(low, x))
const triple = (t: Triple): Vector => v(t[0], t[1], t[2])

// fresh is a pod with its power off, as it hangs on the jet before a flight.
export function fresh(): Pod {
  return {
    power: 'off',
    stowed: true,
    sensor: 'infrared',
    polarity: 'white',
    gain: null,
    level: null,
    narrow: false,
    zoom: 1,
    field: 0,
    hold: 'slave',
    coasting: false,
    masked: false,
    place: null,
    bearing: 0,
    elevation: 0,
    north: 0,
    range: null,
    measured: false,
    half: null,
    laser: { armed: false, training: false, firing: false, code: CODE },
    eye: v(0, 0, 0),
    look: null,
    crown: v(0, 1, 0),
    warmth: 0,
    cue: null,
    held: null,
    drift: v(0, 0, 0),
    push: { x: 0, y: 0 },
  }
}

// outward takes a vector of the jet's own frame into the world's.
function outward(own: Own, a: Vector): Vector {
  return add(
    add(add(v(0, 0, 0), own.forward, a.x), own.up, a.y),
    own.right,
    a.z
  )
}

// pivot is where the pod looks from, in the world.
export function pivot(sight: Sight, own: Own): Vector {
  const forward = triple(sight.forward),
    up = triple(sight.up),
    right = cross(forward, up),
    p = sight.pivot
  return add(
    own.position,
    outward(
      own,
      add(add(add(triple(sight.middle), forward, p[0]), up, p[1]), right, p[2])
    )
  )
}

// hidden is whether the pod cannot see that way: past its head's reach, or through
// the jet. bearing and elevation are off the jet's nose and in its own level, rad.
export function hidden(
  sight: Sight,
  laden: boolean,
  bearing: number,
  elevation: number
): boolean {
  const way = v(
    Math.cos(elevation) * Math.cos(bearing),
    Math.sin(elevation),
    Math.cos(elevation) * Math.sin(bearing)
  )
  if (
    between(way, triple(sight.forward)) >
    Math.max(-sight.pitch[0], sight.pitch[1]) * D
  )
    return true
  const lists = laden ? sight.hidden.laden : sight.hidden.clean,
    count = lists.length
  if (!count) return false
  const spans =
    lists[
      ((Math.round(bearing / D / sight.hidden.step) % count) + count) % count
    ]
  return spans.some(
    ([from, to]) => elevation / D >= from && elevation / D <= to
  )
}

// looks is whether the pod shows a picture: working, its head out, and sent somewhere.
export function looks(pod: Pod): boolean {
  return pod.power === 'operating' && !pod.stowed && pod.look !== null
}

// slave sends the pod after what the aircraft points it at, or with nothing to
// follow, leaves it as it lies.
export function slave(pod: Pod, cue: Cue | null): void {
  pod.cue = cue
}

// slew is the control that moves the picture, -1 to 1 each way. Moving it takes a
// slaved pod off what it follows; a pod holding an area or a thing keeps to it.
export function slew(pod: Pod, x: number, y: number): void {
  pod.push = { x: limit(x, -1, 1), y: limit(y, -1, 1) }
  if ((x || y) && pod.hold === 'slave' && looks(pod)) pod.hold = 'place'
}

// field shows the narrow picture or the wide one, and zoom magnifies either.
export function field(pod: Pod, narrow: boolean): void {
  pod.narrow = narrow
}
export function zoom(pod: Pod, times: number): void {
  pod.zoom = limit(times, 1, ZOOM)
}

// sense changes the camera and which way round the infrared one shows heat.
export function sense(
  pod: Pod,
  sensor: Sensor,
  polarity: Pod['polarity'] = pod.polarity
): void {
  pod.sensor = sensor
  pod.polarity = polarity
}

// hold asks the pod to keep to something: the place it looks at, the area round it,
// or the thing nearest its cross. False, and nothing changed, where it cannot.
export function hold(pod: Pod, kind: Hold, world: World): boolean {
  if (kind === 'slave') {
    release(pod, kind)
    return true
  }
  if (!looks(pod)) return false
  if (kind === 'point') {
    const one = nearest(pod, world)
    if (!one) return false
    release(pod, kind)
    pod.held = one.id
    pod.place = { ...one.position }
    pod.drift = { ...one.velocity }
    return true
  }
  if (kind !== 'rates' && !pod.place) return false
  release(pod, kind)
  return true
}

function release(pod: Pod, kind: Hold): void {
  pod.hold = kind
  pod.held = null
  pod.coasting = false
  pod.drift = v(0, 0, 0)
  pod.half = null
}

// nearest is the thing closest to the cross that a point track would take: in the
// gate or spread across it, and in plain sight.
function nearest(pod: Pod, world: World): Thing | null {
  let best: Thing | null = null,
    least = Infinity
  for (const one of world.things) {
    const to = add(one.position, pod.eye, -1),
      off = between(to, pod.look!),
      wide = Math.atan2(one.size, size(to))
    if (
      off > Math.max(wide, pod.field * GATE) ||
      off >= least ||
      !world.clear(pod.eye, one.position)
    )
      continue
    best = one
    least = off
  }
  return best
}

// mark is the place under the cross, for the aircraft to designate or store.
export function mark(pod: Pod): Vector | null {
  return looks(pod) && !pod.masked && pod.place ? { ...pod.place } : null
}

// step carries the pod on by dt seconds.
export function step(
  pod: Pod,
  sight: Sight,
  own: Own,
  world: World,
  dt: number
): void {
  pod.warmth = own.switch === 'off' ? 0 : pod.warmth + dt
  pod.power =
    own.switch === 'off'
      ? 'off'
      : pod.warmth < WARM
        ? 'warming'
        : own.switch === 'standby'
          ? 'standby'
          : 'operating'
  pod.stowed = pod.power !== 'operating' || own.shut
  pod.field =
    (sight.fields[pod.sensor][pod.narrow ? 'narrow' : 'wide'] * D) / pod.zoom
  pod.eye = pivot(sight, own)
  pod.laser.armed = own.laser === 'armed'
  pod.laser.training = own.laser === 'training'
  if (pod.power === 'off') {
    release(pod, 'slave')
    pod.look = pod.place = pod.cue = null
  }
  if (pod.stowed) {
    pod.range = null
    pod.measured = pod.laser.firing = pod.masked = false
    pod.half = null
    return
  }
  follow(pod, own, world, dt)
  if (!pod.look) {
    pod.range = null
    pod.measured = pod.laser.firing = pod.masked = false
    return
  }

  const ahead = dot(pod.look, own.forward),
    right = dot(pod.look, own.right),
    above = dot(pod.look, own.up)
  pod.bearing = Math.atan2(right, ahead)
  pod.elevation = Math.asin(limit(above, -1, 1))
  pod.masked = hidden(sight, own.laden, pod.bearing, pod.elevation)

  // the picture stands upright however the jet rolls; looking straight down, its top
  // is the way the jet goes
  const top = add(v(0, 1, 0), own.forward, 0.02),
    side = unit(cross(pod.look, top))
  pod.crown = cross(side, pod.look)
  pod.north = Math.atan2(-side.z, -pod.crown.z)

  const far = pod.place ? size(add(pod.place, pod.eye, -1)) : null
  pod.laser.firing = own.trigger && own.laser !== 'safe' && !pod.masked
  pod.measured = pod.laser.firing && far !== null && far <= REACH
  pod.range = far
  if (pod.hold === 'point' && far) {
    const one = world.things.find((thing) => thing.id === pod.held)
    if (one) {
      const share = limit(
        Math.tan(Math.atan2(one.size, far)) / Math.tan(pod.field / 2),
        SMALLEST,
        1
      )
      pod.half = { x: share, y: share }
    }
  }
}

// follow moves the line of sight: after its cue, or with what it holds, no faster
// than the head turns.
function follow(pod: Pod, own: Own, world: World, dt: number): void {
  let want: Vector | null = pod.look
  if (pod.hold === 'slave') {
    if (!pod.cue) want = pod.look
    else
      want =
        'place' in pod.cue
          ? unit(add(pod.cue.place, pod.eye, -1))
          : unit(pod.cue.toward)
  } else if (pod.hold === 'point') {
    const one = world.things.find((thing) => thing.id === pod.held)
    if (one && !blocked(pod, world, one)) {
      pod.place = { ...one.position }
      pod.drift = { ...one.velocity }
      pod.coasting = false
    } else {
      pod.coasting = true
      pod.place = add(pod.place!, pod.drift, dt)
    }
    want = unit(add(pod.place, pod.eye, -1))
  } else if (pod.hold === 'area' || pod.hold === 'place') {
    if (pod.place) want = unit(add(pod.place, pod.eye, -1))
    pod.coasting =
      pod.hold === 'area' &&
      (pod.masked || !pod.place || !world.clear(pod.eye, pod.place))
  }
  if (!want) return
  const pushed =
    (pod.hold === 'place' || pod.hold === 'rates') && (pod.push.x || pod.push.y)
  if (pushed) {
    const side = unit(cross(want, add(v(0, 1, 0), own.forward, 0.02))),
      top = cross(side, want),
      k = pod.field * SLEW * dt
    want = unit(add(add(want, side, pod.push.x * k), top, pod.push.y * k))
  }
  if (!pod.look) pod.look = own.forward
  const off = between(pod.look, want),
    most = TURN * dt,
    arrived = off <= most
  pod.look = arrived
    ? want
    : unit(
        add(
          add(v(0, 0, 0), pod.look, Math.sin(off - most)),
          want,
          Math.sin(most)
        )
      )
  // the ground under the cross is the place, but where the pod is keeping to one
  if (pod.hold === 'slave' && pod.cue && 'place' in pod.cue && arrived)
    pod.place = { ...pod.cue.place }
  else if (
    pod.hold === 'slave' ||
    pod.hold === 'rates' ||
    (pod.hold === 'place' && (pushed || !pod.place))
  )
    pod.place = world.meet(pod.eye, pod.look)
}

// blocked is whether a thing lost to a point track is still out of the pod's sight:
// it is taken up again once it shows near where the pod went on looking.
function blocked(pod: Pod, world: World, one: Thing): boolean {
  if (pod.masked || !world.clear(pod.eye, one.position)) return true
  if (!pod.coasting) return false
  const to = add(one.position, pod.eye, -1)
  return (
    between(to, pod.look!) >
    Math.max(Math.atan2(one.size, size(to)), pod.field * GATE)
  )
}
