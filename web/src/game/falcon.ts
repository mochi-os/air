// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The F-16C Block 52 and Block 52+ (claude/plans/air-f16.md), as tools/f16
// builds them. Their cockpit, the HARM and the plain bombs are still made as
// <name>-new, kept out of git, so a clone without a build lists none of those.
import type { Object3D } from 'three'
import { clone as skinned } from 'three/examples/jsm/utils/SkeletonUtils.js'

import { built as rounds, type Carriage, type Kind, type Seat, type Side } from './hang'
import { pose, rig, type Joint } from './joints'
import type { Jet } from './raptor'

const files = import.meta.glob<string>(['../assets/f16c52{,plus}{,-far}{,-new}.glb', '../assets/f16-cockpit-new.glb', '../assets/agm88-new.glb', '../assets/mk82-new.glb', '../assets/mk84-new.glb'], {
  query: '?url',
  import: 'default',
  eager: true,
})

// built is each model tools/f16 has built, by its file's name, to its url.
export const built: Record<string, string> = Object.fromEntries(Object.entries(files).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))

// file is a jet's model, or its distant stage's, by its own name or as <name>-new.
const file = (name: string): string => (`${name}.glb` in built ? `${name}.glb` : `${name}-new.glb`)

// Points is what is read here of a model's points file (tools/f16 build.py),
// metres in the jet's frame: x forward, y up, z to starboard.
export interface Points {
  hardpoints: Record<string, { parts: string[]; rounds?: Record<string, Seat>; store?: unknown }>
  gear: Record<string, { static: number }>
  stores: string[]
  conformal?: string[]
  [name: string]: unknown
}
type Document = { points: Points; joints: Record<string, Joint>; motion?: unknown; stages?: Record<string, number> }

const documents = Object.fromEntries(
  Object.entries(import.meta.glob<Document>('../assets/f16c52{,plus}{,-new}.json', { import: 'default', eager: true })).map(([path, document]) => [
    path.slice(path.lastIndexOf('/') + 1).replace(/(-new)?\.json$/, ''),
    document,
  ])
)

// clean is a jet as it flies with nothing hung outside but its wingtip
// launchers and, on Pakistan's, the conformal tanks.
export function clean(scene: Object3D, points?: Pick<Points, 'stores' | 'conformal'>): Object3D {
  const jet = scene.clone(true)
  const own = new Set(points?.conformal ?? [])
  for (const name of points?.stores ?? []) {
    const part = jet.getObjectByName(name)
    if (part && !own.has(name)) part.visible = false
  }
  return jet
}

// parked is a jet as it stands: its legs down under its weight, its doors open
// and every pylon, tank and pod on. posed answers its joints as they were at
// rest, for the viewer to move them from there.
export function parked(scene: Object3D, document: Pick<Document, 'joints' | 'points'>): Object3D {
  const jet = scene.clone(true)
  const { gear } = document.points
  const joints = rig(jet, document.joints)
  jet.userData.posed = () => joints
  pose(joints, (drive) => {
    if (drive.startsWith('oleo.')) return gear[drive.slice(5)]?.static
    return drive.startsWith('gear.') || drive === 'stores' ? 1 : undefined
  })
  return jet
}

// views is what the model viewer shows: each jet standing, and clean in
// flight; the cockpit as the pilot sees it, from aft and above; the HARM; and
// the Air Force's plain bombs.
interface View {
  name: string
  url: string
  prepare: (scene: Object3D) => Object3D
  along?: [number, number, number]
}
export const views: View[] = [
  ...Object.entries(documents).flatMap(([kind, document]): View[] => {
    const name = file(kind)
    const url = built[name]
    if (!url) return []
    return [
      { name, url, prepare: (scene) => parked(scene, document) },
      { name: `${name} (clean)`, url, prepare: (scene) => clean(scene, document.points) },
    ]
  }),
  ...['f16-cockpit-new.glb', 'agm88-new.glb', 'mk82-new.glb', 'mk84-new.glb'].flatMap((name): View[] => {
    const url = built[name]
    if (!url) return []
    const prepare = (scene: Object3D) => {
      const model = skinned(scene)
      model.updateMatrixWorld(true)
      return model
    }
    return [{ name, url, prepare, along: name.includes('cockpit') ? [-1, 0.45, 0.15] : undefined }]
  }),
]

// value is a drive's setting that the F/A-18C has no such joint for, and
// undefined for any other.
export function value(drive: string, jet: Jet): number | undefined {
  return drive === 'receptacle' ? Math.min(Math.max(jet.receptacle ?? 0, 0), 1) : undefined
}

// CODES are the store codes the loadout uses for each missile a launcher seats.
const CODES: Partial<Record<Kind, string>> = { aim9m: '9m', aim9x: '9x', aim120c: '120c', agm88: 'agm88' }
const TIPS = ['1', '9'] // whose launchers never come off

// BOMBS are the bombs a middle pylon takes, those in kits on the Air Force's plain
// bodies, and HELD what hangs from the triple rack or the Maverick's launcher there:
// where on it each place the stations name by a letter is, and the stores it takes.
const BOMBS: Record<string, Kind> = { mk82: 'mk82', mk84: 'mk84', gbu10: 'gbu10_plain', gbu12: 'gbu12_plain', gbu31: 'gbu31_plain', gbu38: 'gbu38_plain', cbu87: 'cbu87', cbu105: 'cbu105' }
const HELD: { kind: Kind; sides: Record<string, Side>; stores: Record<string, Kind> }[] = [
  { kind: 'ter9a', sides: { a: 'centre', b: 'left', c: 'right' }, stores: { mk82: 'mk82', gbu12: 'gbu12_plain' } },
  { kind: 'lau117', sides: { d: 'centre' }, stores: { agm65g: 'agm65g' } },
]

// carriage is what each entry of the jet's stations (world games/air/aircraft/f16
// stations.go) shows: a missile on the seat its kind has on a launcher (its own
// node, but the AIM-9M's is the launcher's), the HARM's own launcher, a pylon, alone where bombs hang on
// it, its tank (the middle line's a smaller one of its own, "belly"), the pod
// beside the intake, and Pakistan's conformal tanks; and on the middle pylons a rack
// or a launcher and what it holds. An
// AIM-9X is drawn as an AIM-9M where that model is not built.
export function carriage(points: Points): Carriage['parts'] {
  const parts: Carriage['parts'] = { sniper11: { parts: ['pod_5r'] } }
  if (points.conformal) parts.conformal12 = { parts: points.conformal }
  for (const [number, point] of Object.entries(points.hardpoints)) {
    for (const part of point.parts) if (part.startsWith('tank_')) parts[`${number === '5' ? 'belly' : 'tank'}${number}`] = { parts: [part] }
    const pylon = point.parts.filter((part) => part.startsWith('pylon_'))
    if (pylon.length && (!point.rounds || point.store)) parts[`pylon${number}`] = { parts: pylon }
    if (pylon.length && point.store) {
      const part = pylon[0]
      for (const [code, kind] of Object.entries(BOMBS)) if (rounds[kind]) parts[`${code}${number}`] = { round: { part, kind } }
      for (const { kind: holder, sides, stores } of HELD) {
        if (!rounds[holder]) continue
        const name = `${holder}${number}`
        parts[name] = { round: { part, kind: holder } }
        for (const [letter, side] of Object.entries(sides))
          for (const [code, kind] of Object.entries(stores)) if (rounds[kind]) parts[`${code}${number}${letter}`] = { round: { part, kind, rack: { name, kind: holder, side } } }
      }
    }
    if (!point.rounds) continue
    const launcher = TIPS.includes(number) ? [] : point.parts
    if (launcher.length) parts[`${Object.values(point.rounds).some(({ kind }) => kind === 'agm88') ? 'launcher' : 'rail'}${number}`] = { parts: launcher }
    for (const [seat, { kind }] of Object.entries(point.rounds)) {
      const code = kind === 'agm88' && !rounds.agm88 ? undefined : CODES[kind as Kind]
      if (code) parts[`${code}${number}`] = { parts: launcher, round: { part: seat, kind: kind === 'aim9x' && !rounds.aim9x ? 'aim9m' : (kind as Kind) } }
    }
  }
  return parts
}

// CONTACTS is where the physics presses each leg on the ground, its strut's
// travel and spring (the aircraft's Gear in the flight core, f16.go), and the
// drawn tyre's radius. The tyres are drawn as they stand loaded, so none
// flattens further (limit 0).
type Contact = { attach: number[]; radius: number; travel: number; strut: number; tyre: number; limit: number }
const contacts = (nose: number, main: number): Record<'nose' | 'left' | 'right', Contact> => ({
  nose: { attach: [3.43548, nose, 0], radius: 0.2286, travel: 0.4, strut: 4e5, tyre: 1e6, limit: 0 },
  left: { attach: [-0.60058, main, -1.1938], radius: 0.3523, travel: 0.45, strut: 8e5, tyre: 1.3e6, limit: 0 },
  right: { attach: [-0.60058, main, 1.1938], radius: 0.3523, travel: 0.45, strut: 8e5, tyre: 1.3e6, limit: 0 },
})

// SIZES are each one's contacts, and its weight at mid fuel, N, with the
// conformal tanks' on Pakistan's.
const SIZES: Record<string, { contacts: ReturnType<typeof contacts>; weight: number }> = {
  f16c52: { contacts: contacts(-1.9692, -1.9499), weight: 10600 * 9.81 },
  f16c52plus: { contacts: contacts(-1.9709, -1.9516), weight: 12050 * 9.81 },
}
export const CONTACTS = Object.fromEntries(Object.entries(SIZES).map(([kind, size]) => [kind, size.contacts]))

function row(kind: string) {
  const document = documents[kind]
  const url = built[file(kind)]
  if (!document || !url) return null
  document.points.carriage = carriage(document.points)
  return {
    stages: document.stages,
    length: 15.06,
    far: built[file(`${kind}-far`)], // its distant stages, once built
    exterior: { url, points: document },
    nose: SIZES[kind].contacts.nose.attach[0],
    stance: 1.89, // the height its origin stands at with full internal fuel
    flames: true,
    flame: 1.28, // its one flame's width over an F/A-18C's: the root of their engines' thrusts in full reheat, 29,100 lbf to 17,700
    contacts: SIZES[kind].contacts,
    value,
    // by the pilot's lights' order (engine.ts exterior_lights)
    lights: {
      position: ['position_tip_left', 'position_tip_right', 'position_tail', 'position_intake_left', 'position_intake_right'],
      strobe: ['strobe_fin'],
      landing: 'landing',
    },
    wing: { weight: SIZES[kind].weight, area: 27.87 }, // 300 ft²
    cockpit: () => import('./falcon-station').then((m) => m.cockpit), // both jets', loaded for the pilot's own alone (station.ts)
  }
}

// rows are the jets' entries in engine.ts AIRCRAFT_MODELS, by their names in the
// catalogue: those whose model and points file are built.
export const rows: Record<string, NonNullable<ReturnType<typeof row>>> = Object.fromEntries(
  Object.keys(SIZES).flatMap((kind) => {
    const entry = row(kind)
    return entry ? [[kind, entry]] : []
  })
)
