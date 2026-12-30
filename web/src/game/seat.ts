// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The engine's half of an aircraft's own cockpit (station.ts): what its station
// draws laid on its model's glass, drawn when it is due and touched where it takes a
// hand, and its symbols on the head-up display's glass and the helmet's. The engine
// makes the canvases and the materials, as it does for the F/A-18C's own displays,
// and says where a line of sight lands on the picture.
import * as THREE from 'three'
import { disc, pane, type Fitted, type Points } from './cockpit'
import { lettered, pen, type Canvas, type Caution, type Face, type Flight, type Language, type Part, type Station, type Symbols, type Touch, type Vector } from './station'

// Drawn is a canvas on a mesh, in dots of its own, scale canvas pixels to each
// (engine.ts face_canvas and face_sharpen).
export interface Drawn {
  mesh: THREE.Mesh
  canvas: HTMLCanvasElement
  tex: THREE.Texture
  pixels: number[]
  scale: number
}

// Laid is a face on its glass: when it is next drawn, on the clock show is given, and
// how brightly it shows, NaN until it has been.
export interface Laid extends Drawn {
  face: Face
  due: number
  level: number
}

interface Glass {
  screens?: Record<string, number[][]>
  dials?: Record<string, { centre: number[]; normal: number[]; up: number[]; radius: number }>
}

// lay makes the station's faces, each on the glass the points file gives it: a
// rectangle on one of cockpit.screens, a disc on one of cockpit.dials. A face whose
// glass the model lacks is an error, not a display that never shows.
export function lay(
  faces: readonly Face[],
  points: Points,
  canvas: (width: number, height: number) => Omit<Drawn, 'mesh'>,
  material: (tex: THREE.Texture, face: Face) => THREE.Material,
): Laid[] {
  const { screens, dials } = points.cockpit as Points['cockpit'] & Glass
  return faces.map((face) => {
    if (face.parts) {
      const { shape, at } = spread(face, face.parts, screens), made = canvas(face.width, face.height)
      const mesh = new THREE.Mesh(shape, material(made.tex, face))
      mesh.name = `face_${face.glass}`
      mesh.position.copy(at.position)
      mesh.quaternion.copy(at.quaternion)
      return { ...made, mesh, face, due: -Infinity, level: NaN }
    }
    const corners = face.round ? undefined : screens?.[face.glass]
    const dial = face.round ? dials?.[face.glass] : undefined
    if (!corners && !dial) throw new Error(`cockpit: no ${face.round ? 'dial' : 'screen'} ${face.glass}`)
    const made = canvas(face.width, face.height)
    const at = dial ? disc(dial) : pane(corners!)
    const shape = 'radius' in at ? new THREE.CircleGeometry(at.radius, 48) : new THREE.PlaneGeometry(at.width, at.height)
    const mesh = new THREE.Mesh(shape, material(made.tex, face))
    mesh.name = `face_${face.glass}`
    mesh.position.copy(at.position)
    mesh.quaternion.copy(at.quaternion)
    return { ...made, mesh, face, due: -Infinity, level: NaN }
  })
}

// spread is a sheet's pieces each laid on its own glass, as one shape that stands
// where the first of them does.
function spread(face: Face, parts: readonly Part[], screens: Glass['screens']): { shape: THREE.BufferGeometry; at: ReturnType<typeof pane> } {
  const panes = parts.map(({ glass }) => {
    const corners = screens?.[glass]
    if (!corners) throw new Error(`cockpit: no screen ${glass}`)
    return pane(corners)
  })
  const [at] = panes
  if (!at) throw new Error(`cockpit: no parts of ${face.glass}`)
  const place = (glass: ReturnType<typeof pane>) => new THREE.Matrix4().compose(glass.position, glass.quaternion, new THREE.Vector3(1, 1, 1))
  const home = place(at).invert(), one = new THREE.Vector3()
  const positions: number[] = [], normals: number[] = [], sheet: number[] = [], index: number[] = []
  parts.forEach((part, k) => {
    const into = home.clone().multiply(place(panes[k])), { width, height } = panes[k]
    // its corners in a plane's order: the top from the left, then the foot
    for (const [right, down] of [[0, 0], [1, 0], [0, 1], [1, 1]]) {
      positions.push(...one.set((right - 0.5) * width, (0.5 - down) * height, 0).applyMatrix4(into).toArray())
      normals.push(...one.set(0, 0, 1).transformDirection(into).toArray())
      sheet.push((part.x + right * part.width) / face.width, 1 - (part.y + down * part.height) / face.height)
    }
    index.push(...[0, 2, 1, 2, 3, 1].map((v) => 4 * k + v))
  })
  const shape = new THREE.BufferGeometry()
  shape.setIndex(index)
  shape.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3))
  shape.setAttribute('normal', new THREE.Float32BufferAttribute(normals, 3))
  shape.setAttribute('uv', new THREE.Float32BufferAttribute(sheet, 2))
  return { shape, at }
}

// LARGE is the dots from which a display takes turns with the others so large: no
// more than one of them is drawn in a frame, or those that ask alike would all fall
// due on the same one.
const LARGE = 400_000

// turns is whether a face takes them: not one that asks for every frame, nor a dial,
// whose card would be seen to step, nor one just lit or resized, which cannot wait.
function turns({ face, due }: Laid): boolean {
  return !!face.every && !face.reflective && due !== -Infinity && face.width * face.height >= LARGE
}

// show sets each face's brightness and draws those that are due by now, seconds on a
// clock that may be set back: of the large displays, the one that has waited longest.
// One that is dark is not drawn, and is as soon as it lights. How many it drew.
export function show(laid: readonly Laid[], flight: Flight, now: number): number {
  const due: Laid[] = []
  let turn: Laid | undefined
  for (const f of laid) {
    if (!f.face.reflective) {
      const level = Math.min(1, Math.max(0, f.face.bright ? f.face.bright(flight) : 1))
      if (level !== f.level) {
        if (!(f.level > 0)) f.due = -Infinity
        f.level = level
        ;(f.mesh.material as THREE.MeshBasicMaterial).color.setScalar(level)
      }
      if (level === 0) continue
    }
    if (now < f.due && f.due - now <= (f.face.every ?? 0)) continue
    if (!turns(f)) due.push(f)
    else if (!turn || f.due < turn.due) turn = f
  }
  if (turn) due.push(turn)
  for (const f of due) {
    f.due = now + (f.face.every ?? 0)
    const on = f.canvas.getContext('2d')!
    on.setTransform(f.scale, 0, 0, f.scale, 0, 0)
    on.clearRect(0, 0, f.face.width, f.face.height)
    on.save()
    f.face.draw(on, flight)
    on.restore()
    f.tex.needsUpdate = true
  }
  return due.length
}

// touched is the face that takes a hand under a line of sight, and where on it, in its
// dots, or null. Another face in front of it takes the hand from it.
export function touched(laid: readonly Laid[], ray: THREE.Raycaster): { laid: Laid; x: number; y: number } | null {
  const hit = ray.intersectObjects(laid.map((f) => f.mesh), false)[0]
  const on = hit && laid.find((f) => f.mesh === hit.object)
  if (!on || !hit.uv || !on.face.touch || on.level === 0) return null
  return { laid: on, x: hit.uv.x * on.face.width, y: (1 - hit.uv.y) * on.face.height }
}

// Press is a hand on a cockpit while its button is down: on a face, or on a control
// that has something to do as it comes up.
export interface Press {
  face: Laid | null
  release: (() => void) | null
  way: number // the button's: +1 the right, -1 the left
  x: number // where it last was on the face
  y: number
}

// reach puts the hand on what a face shows, and moved carries it over the same face;
// off its edge it stays where it left. lifted takes the hand away, once.
export function reach(at: { laid: Laid; x: number; y: number }, way: number): Press {
  const press: Press = { face: at.laid, release: null, way, x: at.x, y: at.y }
  tell(press, 'down')
  return press
}
export function moved(press: Press, at: { laid: Laid; x: number; y: number } | null): void {
  if (!press.face || at?.laid !== press.face) return
  press.x = at.x
  press.y = at.y
  tell(press, 'move')
}
export function lifted(press: Press): void {
  tell(press, 'up')
  press.release?.()
  press.face = press.release = null
}
function tell(press: Press, phase: Touch): void {
  press.face?.face.touch?.(press.x, press.y, phase, press.way)
}

// lit refills a set with the lamps a station lights.
export function lit(into: Set<string>, station: Station, flight: Flight): Set<string> {
  into.clear()
  if (station.lamps) for (const name of station.lamps(flight)) into.add(name)
  return into
}

const NOWHERE: [number, number] = [NaN, NaN] // a canvas draws nothing there
const _line: Vector = { x: 0, y: 0, z: 0 }

// write draws a station's symbols on a picture: land is where a direction in the world
// falls on it, css px, or null behind it. The glass looks along the jet for a head-up
// display and along the head for a helmet, and what it shows stands at no distance,
// so it keeps its place in the world however the head turns. scale is how many times
// larger than life it is drawn.
export function write(on: Canvas, symbols: Symbols, flight: Flight, worn: boolean, land: (toward: Vector) => [number, number] | null, colour: string, font: string, scale = 1): void {
  const level = Math.min(1, Math.max(0, symbols.bright ? symbols.bright(flight) : 1))
  if (level === 0) return
  const { forward, right, up } = worn ? flight.head : flight.body
  const middle = symbols.legible?.middle ?? 0
  const place = (across: number, above: number): [number, number] => {
    const x = across * scale, y = middle + (above - middle) * scale
    _line.x = forward.x + right.x * x + up.x * y
    _line.y = forward.y + right.y * x + up.y * y
    _line.z = forward.z + right.z * x + up.z * y
    return land(_line) ?? NOWHERE
  }
  on.save()
  on.globalAlpha *= level
  on.strokeStyle = on.fillStyle = symbols.colour ?? colour
  on.lineWidth = 1.5
  on.setLineDash([])
  symbols.draw(pen(on, symbols.field, place, symbols.font ?? font), flight, scale)
  on.restore()
}

// enlarged is how many times larger than life the HUD view draws a display that says
// how (Symbols.legible): there no glass bounds it, and the F/A-18C's letters stand as
// high whatever the picture's size and zoom. No larger than leaves it within the
// picture, high css px tall, focal of them to a tangent.
const READ = 12 // css px, a capital's height
const ROOM = 0.85 // of the picture's half height
export function enlarged(symbols: Symbols, high: number, focal: number): number {
  if (!symbols.legible) return 1
  if (symbols.legible.fills) return high / 2 / focal / symbols.field.top
  const { letter, middle } = symbols.legible, { bottom, top } = symbols.field, room = (ROOM * high) / 2 / focal
  return Math.max(1, Math.min(READ / (letter * focal), (room + middle) / (middle - bottom), (room - middle) / (top - middle)))
}

const line = (): Vector => ({ x: 0, y: 0, z: 0 })
const attitude = () => ({ forward: { x: 0, y: 0, z: -1 }, right: { x: 1, y: 0, z: 0 }, up: { x: 0, y: 1, z: 0 } })

// blank is the record a cockpit reads, before the first frame has filled it: a cold
// jet at rest, looking north. engine.ts station_fill refills every part of it.
export function blank(): Flight {
  return {
    time: 0, clock: 0, day: 0,
    power: { battery: false, main: false },
    lights: { instrument: 0, console: 0, warning: 1, night: false, test: false },
    body: attitude(), head: attitude(), path: null,
    heading: 0, variation: 0, track: 0, pitch: 0, roll: 0, alpha: 0, slip: 0, side: 0,
    position: { latitude: 0, longitude: 0, altitude: 0 }, grounded: true,
    airspeed: 0, true: 0, groundspeed: 0, mach: 0, climb: 0, acceleration: 0, load: 1, most: 1, least: 1,
    altitude: 0, pressure: 1013.25, sea: 1013.25, outside: 15, wind: { from: 0, speed: 0 }, radar: null, floor: 0, weight: 0,
    engines: [], throttles: [],
    fuel: { inside: 0, capacity: 0, outside: 0, flow: 0, joker: 0, bingo: 0, dump: false },
    hydraulics: [], auxiliary: 0, cabin: 0,
    stick: { right: 0, aft: 0, yaw: 0 }, trim: { pitch: 0, roll: 0, yaw: 0 }, steering: false, gear: 1, drive: () => 0,
    autopilot: { on: false, throttle: false, altitude: null, heading: null, speed: null }, director: null,
    mode: 'navigation', armed: false, weapon: null, zone: null, loads: [], rounds: [], gun: 0, shots: [],
    contacts: [], target: null, scan: null, cursor: null, threats: [], countermeasures: { chaff: 0, flares: 0, jamming: false },
    route: [], steer: null, selected: { heading: 0, course: null }, beacon: null, landing: null, radios: [], code: '',
    cautions: [], caution: false, alarm: '', own: null,
  }
}

// NAMED is each of the game's own cautions, warnings and advisories, by the words the
// F/A-18C shows it in, as every cockpit knows it. The advisories that are that jet's
// alone are left out, and its one caution that is, its latched g limiter's, names none.
export const NAMED: Readonly<Record<string, readonly Caution[]>> = {
  'L ENG FIRE': ['engine_fire_left'], 'R ENG FIRE': ['engine_fire_right'], 'FUEL FIRE': ['fuel_fire'],
  FLAMEOUT: ['flameout_left', 'flameout_right'], 'L FLAMEOUT': ['flameout_left'], 'R FLAMEOUT': ['flameout_right'],
  'L ENG': ['engine_left'], 'R ENG': ['engine_right'],
  'L GEN': ['generator_left'], 'R GEN': ['generator_right'], 'DUAL GEN': ['generators'], 'BATT SW': ['battery'],
  'L BLD OFF': ['bleed_left'], 'R BLD OFF': ['bleed_right'], 'APU ACCUM': ['accumulator_auxiliary'], 'BRK ACCUM': ['accumulator_brake'],
  'FUEL LO': ['fuel_low'], BINGO: ['fuel_bingo'], 'HOME FUEL': ['fuel_home'], 'FUEL LEAK': ['fuel_leak'],
  FCS: ['flight_controls'], 'MECH ON': ['mechanical'], STRUCTURE: ['structure'],
  'NOSE GEAR': ['gear_nose'], 'L GEAR': ['gear_left'], 'R GEAR': ['gear_right'],
  'WING UNLK': ['wing_unlocked'], CANOPY: ['canopy'], 'PROBE UNLK': ['probe'], 'PARK BRK': ['brake_parking'], 'PARK BRAKE': ['brake_parking'],
  SKID: ['antiskid'], 'CHECK SEAT': ['seat'], 'AUTO PILOT': ['autopilot'], 'MC 1': ['computer_one'], 'MC 2': ['computer_two'],
  'INS ATT': ['inertial'], 'POS/ADC': ['position'], 'GPS DEGD': ['satellite'], 'IFF 4': ['identification'], IFFAI: ['identification'],
  HMD: ['helmet'], 'D LOW': ['countermeasures'], 'LIFT FAN': ['lift'], 'G-LIM OVRD': [],
}

// cautioned refills a list with the cautions some words stand for, each once, in the
// order they come and at the level it first came at.
export function cautioned(into: Flight['cautions'], rows: Iterable<readonly [words: string, level: 'warning' | 'caution' | 'advisory']>): Flight['cautions'] {
  into.length = 0
  for (const [words, level] of rows) {
    for (const name of NAMED[words] ?? []) if (!into.some((c) => c.name === name)) into.push({ name, level })
  }
  return into
}

// worn is a points file as one aircraft and one pilot have it: lettered in a language,
// and without the grips and legends of what this aircraft has not.
export function worn(points: Points, station: Station, language: Language): Points {
  const gone = new Set(station.hidden)
  const { grips, legends } = points.cockpit
  return {
    ...points,
    cockpit: {
      ...points.cockpit,
      grips: Object.fromEntries(Object.entries(grips).filter(([name, grip]) => !gone.has(name) && !gone.has(grip.on ?? ''))),
      ...(legends && { legends: lettered(legends.filter((legend) => !gone.has(legend.joint)), language) }),
    },
  }
}

// strip takes what this aircraft has not out of a cockpit fitted to it.
export function strip(f: Fitted, station: Station): void {
  if (!station.hidden?.length) return
  const gone = new Set(station.hidden)
  for (const name of gone) (f.nodes.get(name) ?? f.root.getObjectByName(name))?.scale.setScalar(1e-4) // not zero, which leaves no inverse (joints.ts COLLAPSED)
  f.posed = f.posed.filter((p) => !gone.has(p.name)) // its joint is worked no more, so nothing shows it again
}

// Motion is what the jet's speed did since the last look, for what a pilot feels.
export interface Motion { time: number; velocity: Vector; felt: Vector } // felt: m/s² through the world, eased over a third of a second
export function motion(): Motion {
  return { time: NaN, velocity: line(), felt: line() }
}
// feel takes the jet's velocity at a time and gives its acceleration. A jump of more
// than a second, or back, is a jet put somewhere else.
export function feel(m: Motion, time: number, x: number, y: number, z: number): Vector {
  const seconds = time - m.time
  if (seconds > 0 && seconds < 1) {
    const share = 1 - Math.exp(-seconds / 0.33)
    m.felt.x += ((x - m.velocity.x) / seconds - m.felt.x) * share
    m.felt.y += ((y - m.velocity.y) / seconds - m.felt.y) * share
    m.felt.z += ((z - m.velocity.z) / seconds - m.felt.z) * share
  } else if (seconds !== 0) m.felt.x = m.felt.y = m.felt.z = 0
  if (seconds !== 0) {
    m.time = time
    m.velocity.x = x
    m.velocity.y = y
    m.velocity.z = z
  }
  return m.felt
}

// fitted is where a face of some dots lies on a screen it fills as far as its shape
// lets it, px.
export function fitted(face: Face, width: number, height: number, share = 0.86): { x: number; y: number; width: number; height: number } {
  const scale = Math.min((width * share) / face.width, (height * share) / face.height)
  const w = face.width * scale, h = face.height * scale
  return { x: (width - w) / 2, y: (height - h) / 2, width: w, height: h }
}
