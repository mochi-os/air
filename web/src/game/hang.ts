// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The F/A-18C's stores as our own model carries them (claude/plans/air-fa18c.md
// #9 and the contract's Stores): which of fa18c.glb's store parts a station's
// slot shows, which part carries each of its rounds, and where a missile's own
// model hangs on its part. The engine and the setup preview both hang the
// loadout through here, so the two cannot disagree.
import * as THREE from 'three'
import { entries, normalize, ORDNANCE, type Slot } from './stores'

export type Kind = 'aim9m' | 'aim9x' | 'aim120c' | 'blu111' | 'blu110' | 'blu117' | 'bsu86' | 'gbu38' | 'gbu32' | 'gbu31' | 'gbu12' | 'gbu16' | 'gbu10' | 'gbu54' | 'r77m' | 'r74m2'

export interface Round {
  name: string // the round as stores.ts names it: 9m1, 9m2a, 120c4, blu1112, blu1103, bsu868, gbu383
  part: string // the part it rides: rail_1, rail_2a, launcher_2b, rack_3, ejector_4, ejector_2
  kind: Kind
}

// BOMBS are the kinds a wing pylon's BRU-32 hangs by their lugs, seated by the
// hardpoint's store rather than by a rail's seat. bsu86 is the BLU-111 on its
// BSU-86/B retarding fin; gbu38, gbu32 and gbu31 the BLU-111, BLU-110 and
// BLU-117 with the JDAM kit; gbu12, gbu16 and gbu10 the BLU-111, BLU-110 and
// BLU-117 with the Paveway II kit, whose wings unfold on its `open` drive;
// gbu54 the GBU-38 with the laser JDAM's seeker.
const BOMBS = new Set<Kind>(['blu111', 'blu110', 'blu117', 'bsu86', 'gbu38', 'gbu32', 'gbu31', 'gbu12', 'gbu16', 'gbu10', 'gbu54'])

// A round's points file, as tools/missiles and tools/bombs write it: in its own
// frame, metres, x forward, y up toward its lugs, the origin at its centre of
// gravity; `mount` is what its rail, rack or BRU-32 seats. `joints` are its
// parts' motions, as the F/A-18C's points file writes them: one that rotates
// (a retarding tail's blade) turns its node about `axis`, in its parent's
// frame through its own origin, and one that slides (its collar) moves it
// along `axis`, by `keys`, [drive, radians or metres] read in a straight line
// and held at their ends, resting as built.
export interface Joint {
  motion: string
  drive: string
  axis?: number[]
  keys: number[][]
}
export interface Points {
  points: { length: number; mount: number[] }
  joints?: Record<string, Joint>
}

// built is each bomb's model as tools/bombs builds it, with its points file. A
// build sits beside the game as <kind>-new.glb until it ships, kept out of git,
// so a clone without one hangs no bombs.
const files = import.meta.glob<string>(['../assets/blu111-new.glb', '../assets/blu110-new.glb', '../assets/blu117-new.glb', '../assets/bsu86-new.glb', '../assets/gbu38-new.glb', '../assets/gbu32-new.glb', '../assets/gbu31-new.glb', '../assets/gbu12-new.glb', '../assets/gbu16-new.glb', '../assets/gbu10-new.glb', '../assets/gbu54-new.glb'], {
  query: '?url',
  import: 'default',
  eager: true,
})
const documents = import.meta.glob<Points>(['../assets/blu111-new.json', '../assets/blu110-new.json', '../assets/blu117-new.json', '../assets/bsu86-new.json', '../assets/gbu38-new.json', '../assets/gbu32-new.json', '../assets/gbu31-new.json', '../assets/gbu12-new.json', '../assets/gbu16-new.json', '../assets/gbu10-new.json', '../assets/gbu54-new.json'], {
  import: 'default',
  eager: true,
})
export const built: Partial<Record<Kind, { url: string; points: Points }>> = {}
for (const kind of BOMBS) {
  const url = files[`../assets/${kind}-new.glb`]
  const points = documents[`../assets/${kind}-new.json`]
  if (url && points) built[kind] = { url, points }
}
// The AIM-9X, which the aircraft of the 2020s carry (raptor.ts), left out by a
// clone without its model in the same way.
const sidewinder = {
  url: Object.values(import.meta.glob<string>('../assets/aim9x.glb', { query: '?url', import: 'default', eager: true }))[0],
  points: Object.values(import.meta.glob<Points>('../assets/aim9x.json', { import: 'default', eager: true }))[0],
}
if (sidewinder.url && sidewinder.points) built.aim9x = sidewinder
// The Su-57's missiles (su57.ts), in the same way.
const arms = import.meta.glob<string>(['../assets/r77m-new.glb', '../assets/r74m2-new.glb'], { query: '?url', import: 'default', eager: true })
const sheets = import.meta.glob<Points>(['../assets/r77m-new.json', '../assets/r74m2-new.json'], { import: 'default', eager: true })
for (const kind of ['r77m', 'r74m2'] as const) {
  const url = arms[`../assets/${kind}-new.glb`]
  const points = sheets[`../assets/${kind}-new.json`]
  if (url && points) built[kind] = { url, points }
}

// A hardpoint's round on its part, at rest in the aircraft's frame: where the
// missile's own mount sits, where its nose points, and the side its lugs face.
export interface Seat {
  kind: string
  mount: number[]
  forward: number[]
  up: number[]
}

// KINDS names each round's model by the store code the loadout and the sim
// use for it.
export const KINDS: Record<string, Kind> = { '9m': 'aim9m', '120c': 'aim120c', blu111: 'blu111', blu110: 'blu110', blu117: 'blu117', bsu86: 'bsu86', gbu38: 'gbu38', gbu32: 'gbu32', gbu31: 'gbu31', gbu12: 'gbu12', gbu16: 'gbu16', gbu10: 'gbu10', gbu54: 'gbu54', r77m: 'r77m', r74m2: 'r74m2' }

// flown is the model a round of a store code flies as: the kind's own, but from a
// jet whose stations (its carriage) hang another of its class, that one: an
// AIM-9X, or a missile of the Su-57's.
const FLOWN: Record<string, Kind[]> = { aim9m: ['aim9x', 'r74m2'], aim120c: ['r77m'] }
export function flown(store: string, stations?: Carriage['parts']): string {
  const own = KINDS[store] ?? store
  return Object.values(stations ?? {}).find((entry) => entry.round && FLOWN[own]?.includes(entry.round.kind))?.round?.kind ?? own
}

// Carriage is how another aircraft's own model carries its stores, from its
// points file: for each entry stores.ts names, the parts it shows, and for a
// round the part it rides and its model. The F/A-18C's is the rules below.
export interface Carriage {
  aircraft: string
  parts: Record<string, { parts?: string[]; round?: { part: string; kind: Kind } }>
}

// rounds lists each round a station's slot carries and the part it rides. A
// twin's side carries its round on the rail that suits it (a LAU-7 for an
// AIM-9, a LAU-127 for an AIM-120); a single AIM-9 rides the outboard LAU-7, a
// single AIM-120 the LAU-115's own rail (both decided 2026-11-08); the cheek's
// on its LAU-116; a bomb on its wing pylon's BRU-32.
export function rounds(station: number, slot: Slot, carriage?: Carriage): Round[] {
  if (carriage)
    return entries(station, slot, carriage.aircraft).flatMap((name) => {
      const round = carriage.parts[name]?.round
      return round ? [{ name, ...round }] : []
    })
  const out: Round[] = []
  for (const name of entries(station, slot)) {
    const m = /^(9m|120c|blu111|blu110|blu117|bsu86|gbu38|gbu32|gbu31|gbu12|gbu16|gbu10|gbu54)(\d)([ab]?)$/.exec(name)
    if (!m) continue
    const kind = KINDS[m[1]]
    const point = m[3]
    let part: string
    if (BOMBS.has(kind)) {
      if (point || !braced(station, slot)) continue // only a wing pylon's own BRU-32 hangs a bomb
      part = `ejector_${station}`
    } else if (station === 1 || station === 9) part = `rail_${station}`
    else if (station === 4 || station === 6) part = `ejector_${station}`
    else if (point)
      part = `${kind === 'aim9m' ? 'rail' : 'launcher'}_${station}${point}`
    else part = kind === 'aim9m' ? `rail_${station}a` : `rack_${station}`
    out.push({ name, part, kind })
  }
  return out
}

// parts lists the store parts a station's slot shows: the wing stations'
// pylon, its LAU-115 when it carries a missile, each round's rail, a tank on
// its pylon; the cheek's LAU-116. The wingtip rails are always fitted, so
// they are never listed. A twin's empty side keeps the rail its other side's
// round needs, a LAU-7 when both are empty. A single AIM-9 is a twin with its
// inboard side empty: the LAU-115C/A carries its side launchers in pairs
// (NAVEDTRA 14313 fig 15-20), so the inboard LAU-7 stays. A wing pylon's own
// BRU-32 bomb rack (its ejector) shows below it under an air-to-ground store,
// and on a bare wing pylon where `ground` opens air-to-ground to this page; a
// LAU-115 or a tank covers it. The centreline's is not built.
export function parts(station: number, slot: Slot, ground = false, carriage?: Carriage): string[] {
  if (carriage) return [...new Set(entries(station, slot, carriage.aircraft).flatMap((name) => carriage.parts[name]?.parts ?? []))]
  if (station === 1 || station === 9 || !slot.fixture) return []
  if (station === 4 || station === 6) return [`ejector_${station}`]
  const shown = new Set<string>([`pylon_${station}`])
  if (braced(station, slot) > 0 || (ground && slot.fixture === 'pylon' && station !== 5 && !slot.stores[0]))
    return [`pylon_${station}`, `ejector_${station}`]
  if (slot.fixture === 'twin') {
    shown.add(`rack_${station}`)
    ;(['a', 'b'] as const).forEach((point, i) => {
      const kind = slot.stores[i] || slot.stores[1 - i] || '9m'
      shown.add(`${kind === '120c' ? 'launcher' : 'rail'}_${station}${point}`)
    })
  } else {
    const store = slot.stores[0]
    if (store === 'tank') shown.add(`tank_${station}`)
    else if (store === '9m')
      shown.add(`rack_${station}`).add(`rail_${station}a`).add(`rail_${station}b`)
    else if (store === '120c' || slot.fixture === 'rail')
      shown.add(`rack_${station}`)
  }
  return [...shown]
}

// braced is the diameter in metres of the store a wing pylon's BRU-32 hangs,
// which its sway brace pads close down onto (the points file's braces.<station>
// drive), or 0 where the station's rack holds no air-to-ground store.
export function braced(station: number, slot: Slot): number {
  if (slot.fixture !== 'pylon' || ![2, 3, 7, 8].includes(station)) return 0
  return ORDNANCE[slot.stores[0]]?.diameter ?? 0
}

const _f = new THREE.Vector3()
const _u = new THREE.Vector3()
const _z = new THREE.Vector3()
const _m = new THREE.Matrix4()

// place lays a round's own mount (its points file's, in its frame: x forward,
// y up toward its lugs) on its seat: the round's position and turn in the
// aircraft's frame at rest.
export function place(
  seat: Seat,
  mount: number[]
): { position: THREE.Vector3; quaternion: THREE.Quaternion } {
  _f.fromArray(seat.forward).normalize()
  _u.fromArray(seat.up)
  _u.addScaledVector(_f, -_u.dot(_f)).normalize()
  _z.crossVectors(_f, _u)
  const quaternion = new THREE.Quaternion().setFromRotationMatrix(
    _m.makeBasis(_f, _u, _z)
  )
  const position = new THREE.Vector3()
    .fromArray(seat.mount)
    .sub(new THREE.Vector3().fromArray(mount).applyQuaternion(quaternion))
  return { position, quaternion }
}

// A hardpoint as the jet's points file gives it: each missile's seat by the
// part it rides, and on a wing pylon where its BRU-32 hangs a store: the
// store's top at the rack's middle, on its feet's ends, and the rack's forward
// and up.
export interface Hardpoint {
  rounds: Record<string, Seat>
  store?: { top: number[]; forward: number[]; up: number[] }
}

// seat is where a round sits on its hardpoint: a missile on its rail's or
// rack's seat, a bomb with its own mount (the top of its body between its
// lugs) at the top of the store its BRU-32 hangs.
export function seat(hardpoint: Hardpoint | undefined, round: Round): Seat | undefined {
  if (!BOMBS.has(round.kind)) return hardpoint?.rounds[round.part]
  const store = hardpoint?.store
  return store && { kind: round.kind, mount: store.top, forward: store.forward, up: store.up }
}

// The points outfit reads: the jet's store parts and its hardpoints
// (fa18c.json), and each round's own mount (its points file's).
export interface Fittings {
  stores: string[]
  hardpoints: Record<string, Hardpoint>
  mounts: Partial<Record<Kind, number[]>>
  carriage?: Carriage
}

// origin is a node's origin at rest in the jet's frame: every part rests
// unturned, so it is the sum of the rest positions up to the jet's root.
function origin(node: THREE.Object3D, root: THREE.Object3D): THREE.Vector3 {
  const at = new THREE.Vector3()
  for (let o: THREE.Object3D | null = node; o && o !== root; o = o.parent)
    at.add(o.position)
  return at
}

// outfit hangs a loadout on a jet as the flight does: the store parts its
// stations show, the rest hidden, and each round, a clone of its kind's model,
// laid on its seat beside its part. The rounds of the loadout it wore before
// are taken away first. A round whose model or mount has not loaded yet is
// left off, and with none loaded it shows the parts alone.
// `ground` is parts' own: whether air-to-ground is open to the page.
export function outfit(
  jet: THREE.Object3D,
  stores: Record<string, Slot>,
  models: Partial<Record<Kind, THREE.Object3D>> | null,
  fittings: Fittings,
  ground = false
): void {
  for (const old of (jet.userData.rounds as THREE.Object3D[] | undefined) ?? [])
    old.parent?.remove(old)
  const hung: THREE.Object3D[] = []
  const loadout = normalize(stores, fittings.carriage?.aircraft)
  const shown = new Set<string>()
  for (const station of Object.keys(loadout).map(Number)) {
    const slot = loadout[String(station)]
    for (const part of parts(station, slot, ground, fittings.carriage)) shown.add(part)
    const hardpoint = fittings.hardpoints[String(station)]
    for (const r of rounds(station, slot, fittings.carriage)) {
      const part = jet.getObjectByName(r.part)
      const where = seat(hardpoint, r)
      const model = models?.[r.kind]
      const mount = fittings.mounts[r.kind]
      if (!part?.parent || !where || !model || !mount) continue
      const piece = model.clone(true)
      const at = place(where, mount)
      piece.position.copy(at.position).sub(origin(part.parent, jet))
      piece.quaternion.copy(at.quaternion)
      part.parent.add(piece)
      hung.push(piece)
    }
  }
  for (const name of fittings.stores) {
    const part = jet.getObjectByName(name)
    if (part) part.visible = shown.has(name)
  }
  jet.userData.rounds = hung
}

// pose sets the round's moving parts on a drive (a retarding tail's `open`,
// 0 to 1): each such joint's node under root turned about its axis, or slid
// along it, by its schedule. A joint whose node root lacks is passed over.
export function pose(root: THREE.Object3D, points: Points, drive: string, input: number): void {
  for (const [name, joint] of Object.entries(points.joints ?? {})) {
    if ((joint.motion !== 'rotate' && joint.motion !== 'slide') || joint.drive !== drive || joint.axis?.length !== 3 || !joint.keys.length) continue
    const node = root.getObjectByName(name)
    if (!node) continue
    const amount = scheduled(joint.keys, input)
    _axis.fromArray(joint.axis).normalize()
    if (joint.motion === 'rotate') {
      node.quaternion.setFromAxisAngle(_axis, amount)
    } else {
      // a slide: its rest place, kept the first time it is posed, moved
      // along its axis
      const rest = (node.userData.rest ??= node.position.toArray()) as number[]
      node.position.fromArray(rest).addScaledVector(_axis, amount)
    }
  }
}
const _axis = new THREE.Vector3()

// scheduled is a schedule's output for an input: between its keys in a
// straight line, held at its ends.
export function scheduled(keys: number[][], input: number): number {
  if (input <= keys[0][0]) return keys[0][1]
  for (let k = 1; k < keys.length; k++) {
    if (input <= keys[k][0]) {
      const [x0, y0] = keys[k - 1], [x1, y1] = keys[k]
      return x1 > x0 ? y0 + ((input - x0) / (x1 - x0)) * (y1 - y0) : y1
    }
  }
  return keys[keys.length - 1][1]
}
