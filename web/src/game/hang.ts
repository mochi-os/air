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
import { pose as pose_joints, rig, type Joint as Rigged } from './joints'
import { fill, type Tube } from './rockets'
import { carried, entries, hardware, jettison, left, normalize, ORDNANCE, place_of, rockets, TWINS, type Loadout, type Slot } from './stores'

export type Kind = 'aim9m' | 'aim9x' | 'aim120c' | 'pl10' | 'pl15' | 'pl15e' | 'yj83k' | 'kh58' | 'kh69' | 'blu111' | 'blu110' | 'blu117' | 'bsu86' | 'gbu38' | 'gbu32' | 'gbu31' | 'gbu12' | 'gbu16' | 'gbu10' | 'gbu54' | 'mk82' | 'mk84' | 'agm88' | 'lau61' | 'hydra70' | 'lau10' | 'zuni' | 'lau68' | 'lau131' | 'lau131-apkws' | 'apkws' | 'bru33' | 'bru55' | 'r77m' | 'r74m2' | 'mica-infrared' | 'mica-radar' | 'meteor' | 'asraam' | 'hammer' | 'scalp' | 'at730' | 'paveway4' | 'bsu49' | 'cbu87' | 'cbu97' | 'cbu103' | 'cbu105' | 'gbu12_plain' | 'gbu38_plain' | 'gbu54_plain' | 'gbu10_plain' | 'gbu31_plain' | 'tank600' | 'ter9a' | 'lau105' | 'agm65d' | 'agm65e' | 'agm65g' | 'agm65h' | 'agm65l' | 'agm84d' | 'lau117' | 'lau118' | 'lau88' | 'suu25' | 'luu2' | 'alq184' | 'rim162' | 'rim116' | 'sm2' | 'sm6' | 'hhq9' | 'hq10' | 'litening-left' | 'litening-right' | 'litening-british' | 'litening-pylon'

export interface Round {
  name: string // the round as stores.ts names it: 9m1, 9m2a, 120c4, blu1112, blu1103, bsu868, gbu383
  part: string // the part it rides: rail_1, rail_2a, launcher_2b, rack_3, ejector_4, ejector_2
  kind: Kind
  rack?: Rack // the rack hung on that part which holds it
}
export interface Rack {
  name: string // the rack as stores.ts names it: bru332, at7303
  kind: Kind
  side: Side // which of its places holds the round
}
export type Side = 'left' | 'right' | 'centre'

// BOMBS are the kinds a pylon's BRU-32 hangs by their lugs, seated by the
// hardpoint's store rather than by a rail's seat, or by the rack hung there.
// bsu86 is the BLU-111 on its
// BSU-86/B retarding fin; gbu38, gbu32 and gbu31 the BLU-111, BLU-110 and
// BLU-117 with the JDAM kit; gbu12, gbu16 and gbu10 the BLU-111, BLU-110 and
// BLU-117 with the Paveway II kit, whose wings unfold on its `open` drive;
// gbu54 the GBU-38 with the laser JDAM's seeker; mk82 and mk84 the Air Force's
// plain Mk 82 and Mk 84, which the F-16C hangs; lau61 and lau10 the rocket pods, and
// hydra70 and zuni one of each's rockets, listed for its model, which hangs in no
// pylon's rack; lau68 the Navy's LAU-131, whose rockets are the APKWS below; and
// bru33 and bru55 the twin racks, the BRU-33 and the smart BRU-55, which hold two
// stores in their turn (RACKS), as lau118 holds a HARM (below), which hangs from no
// BRU-32 itself. hammer,
// scalp and at730, the rack of three, are the Rafale's (tools/rafale), hung from
// its pylons in the same way, and paveway4 and the Royal Air Force's Litening the Typhoon's from its own. The last are the A-10C's (a10c.ts): the Mk 82 on its
// ballute, the cluster bombs, the Air Force's guided bombs on bodies without the
// Navy's coat (_plain), its tank, the TER-9/A rack of three, the twin LAU-105
// launcher of its Sidewinders, the Mavericks with the LAU-117 that holds one and the
// LAU-88 that holds three, the SUU-25 flare dispenser, the LUU-2 flare it lets go,
// listed for its model as the rocket is, the ALQ-184 jammer pod, the Litening
// with its cooling duct on the other side, and the LAU-131 rocket launcher, by
// either load, with the APKWS it fires.
const BOMBS = new Set<Kind>(['blu111', 'blu110', 'blu117', 'bsu86', 'gbu38', 'gbu32', 'gbu31', 'gbu12', 'gbu16', 'gbu10', 'gbu54', 'mk82', 'mk84', 'lau61', 'hydra70', 'lau10', 'zuni', 'lau68', 'bru33', 'bru55', 'hammer', 'scalp', 'at730', 'paveway4', 'bsu49', 'cbu87', 'cbu97', 'cbu103', 'cbu105', 'gbu12_plain', 'gbu38_plain', 'gbu54_plain', 'gbu10_plain', 'gbu31_plain', 'tank600', 'ter9a', 'lau105', 'agm65d', 'agm65e', 'agm65g', 'agm65h', 'agm65l', 'agm84d', 'lau117', 'lau118', 'lau88', 'suu25', 'luu2', 'alq184', 'litening-right', 'litening-british', 'lau131', 'lau131-apkws', 'apkws'])
export const RACKS = new Set<Kind>(['bru33', 'bru55', 'at730', 'ter9a', 'lau105', 'lau117', 'lau118', 'lau88'])
// PODS are the Litening targeting pod and the short pylon that holds it off the
// F/A-18C's left cheek (tools/pods), hung where that pylon's points file says.
const PODS = new Set<Kind>(['litening-left', 'litening-pylon'])

// A round's points file, as tools/missiles and tools/bombs write it: in its own
// frame, metres, x forward, y up toward its lugs, the origin at its centre of
// gravity; `mount` is what its rail, rack or BRU-32 seats. `joints` are its
// parts' motions, as the F/A-18C's points file writes them: one that rotates
// (a retarding tail's blade) turns its node about `axis`, in its parent's
// frame through its own origin, one that slides (its collar) moves it
// along `axis`, and one that scales (a ballute filling) sizes it from its rest, by `keys`,
// [drive, radians, metres or times] read in a straight line
// and held at their ends, resting as built.
export interface Joint {
  motion: string
  drive: string
  axis?: number[]
  keys: number[][]
}
export interface Points {
  points: { length: number; mount: number[]; stations?: Record<string, { top: number[]; forward: number[]; up: number[] }>; seats?: Partial<Record<Side, { top: number[]; forward: number[]; up: number[] }>>; tubes?: Tube[]; nose?: number[]; tail?: number[] } // seats, a rack's: where the top of the store each side holds comes; tubes, a rocket pod's (rockets.ts), whose face is its nose; stations, the targeting pod's pylon's: where the pod's top comes on each station of the F/A-18C that takes it
  joints?: Record<string, Joint>
  booster?: object // the part it leaves on and lets fall, named booster in its model
  terminal?: { exit: number[] } // and what flies on without it: where its own motor burns
}

// built is each bomb's model as tools/bombs builds it, the pod's as tools/rockets
// does and the rack's as tools/racks does, with its points file. A
// build sits beside the game as <kind>-new.glb until it ships, kept out of git,
// so a clone without one hangs no bombs.
const files = import.meta.glob<string>(['../assets/blu111.glb', '../assets/blu110.glb', '../assets/blu117.glb', '../assets/bsu86.glb', '../assets/gbu38.glb', '../assets/gbu32.glb', '../assets/gbu31.glb', '../assets/gbu12.glb', '../assets/gbu16.glb', '../assets/gbu10.glb', '../assets/gbu54.glb', '../assets/mk82.glb', '../assets/mk84.glb', '../assets/{lau10,zuni,lau68,agm84d,lau61,hydra70,lau118}{,-new}.glb', '../assets/bru33.glb', '../assets/bru55.glb', '../assets/{hammer,scalp,at730,paveway4}{,-new}.glb', '../assets/bsu49.glb', '../assets/cbu87.glb', '../assets/cbu97.glb', '../assets/cbu103.glb', '../assets/cbu105.glb', '../assets/gbu12_plain.glb', '../assets/gbu38_plain.glb', '../assets/gbu54_plain.glb', '../assets/gbu10_plain.glb', '../assets/gbu31_plain.glb', '../assets/tank600.glb', '../assets/ter9a.glb', '../assets/lau105.glb', '../assets/agm65d.glb', '../assets/agm65g.glb', '../assets/agm65e.glb', '../assets/agm65h.glb', '../assets/agm65l.glb', '../assets/lau117.glb', '../assets/lau88.glb', '../assets/suu25.glb', '../assets/luu2.glb', '../assets/alq184.glb', '../assets/litening-right.glb', '../assets/litening-british.glb'], {
  query: '?url',
  import: 'default',
  eager: true,
})
const documents = import.meta.glob<Points>(['../assets/blu111.json', '../assets/blu110.json', '../assets/blu117.json', '../assets/bsu86.json', '../assets/gbu38.json', '../assets/gbu32.json', '../assets/gbu31.json', '../assets/gbu12.json', '../assets/gbu16.json', '../assets/gbu10.json', '../assets/gbu54.json', '../assets/mk82.json', '../assets/mk84.json', '../assets/{lau10,zuni,lau68,agm84d,lau61,hydra70,lau118}{,-new}.json', '../assets/bru33.json', '../assets/bru55.json', '../assets/{hammer,scalp,at730,paveway4}{,-new}.json', '../assets/bsu49.json', '../assets/cbu87.json', '../assets/cbu97.json', '../assets/cbu103.json', '../assets/cbu105.json', '../assets/gbu12_plain.json', '../assets/gbu38_plain.json', '../assets/gbu54_plain.json', '../assets/gbu10_plain.json', '../assets/gbu31_plain.json', '../assets/tank600.json', '../assets/ter9a.json', '../assets/lau105.json', '../assets/agm65d.json', '../assets/agm65g.json', '../assets/agm65e.json', '../assets/agm65h.json', '../assets/agm65l.json', '../assets/lau117.json', '../assets/lau88.json', '../assets/suu25.json', '../assets/luu2.json', '../assets/alq184.json', '../assets/litening-right.json', '../assets/litening-british.json'], {
  import: 'default',
  eager: true,
})
// `file` is its model's own name, given by one that has shipped as <kind>.glb.
export const built: Partial<Record<Kind, { url: string; points: Points; far?: string; file?: string }>> = {}
// take puts a kind among the built: its finished model where there is one, or
// the one being made.
function take(kind: Kind, urls: Record<string, string>, sheets: Record<string, Points>): void {
  const finished = `../assets/${kind}.glb` in urls
  const name = finished ? kind : `${kind}-new`
  const url = urls[`../assets/${name}.glb`]
  const points = sheets[`../assets/${name}.json`]
  if (url && points) built[kind] = { url, points, ...(finished && { file: `${kind}.glb` }) }
}
for (const kind of BOMBS) take(kind, files, documents)
// The AIM-9X, which the aircraft of the 2020s carry (raptor.ts), left out by a
// clone without its model in the same way.
const sidewinder = {
  url: Object.values(import.meta.glob<string>('../assets/aim9x.glb', { query: '?url', import: 'default', eager: true }))[0],
  points: Object.values(import.meta.glob<Points>('../assets/aim9x.json', { import: 'default', eager: true }))[0],
}
if (sidewinder.url && sidewinder.points) built.aim9x = { ...sidewinder, file: 'aim9x.glb' }
// The Chinese navy jets' missiles (tools/j15t/missiles), and pl15e, the PL-15
// whose tail fins fold for the J-35's bays (tools/j35 round.py), in the same way.
const chinese = {
  urls: import.meta.glob<string>(['../assets/{pl10,pl15,pl15e,yj83k}{,-new}.glb'], { query: '?url', import: 'default', eager: true }),
  points: import.meta.glob<Points>(['../assets/{pl10,pl15,pl15e,yj83k}{,-new}.json'], { import: 'default', eager: true }),
}
for (const kind of ['pl10', 'pl15', 'pl15e', 'yj83k'] as const) take(kind, chinese.urls, chinese.points)
// The Su-57's missiles (su57.ts), in the same way.
const russian = {
  urls: import.meta.glob<string>('../assets/{r77m,r74m2,kh58,kh69}.glb', { query: '?url', import: 'default', eager: true }),
  points: import.meta.glob<Points>('../assets/{r77m,r74m2,kh58,kh69}.json', { import: 'default', eager: true }),
}
for (const kind of ['r77m', 'r74m2', 'kh58', 'kh69'] as const) take(kind, russian.urls, russian.points)
// The Rafale's missiles (rafale.ts), in the same way; the Meteor is the Typhoon's too.
const european = {
  urls: import.meta.glob<string>(['../assets/mica-{infrared,radar}{,-new}.glb', '../assets/meteor{,-new}.glb'], { query: '?url', import: 'default', eager: true }),
  points: import.meta.glob<Points>(['../assets/mica-{infrared,radar}{,-new}.json', '../assets/meteor{,-new}.json'], { import: 'default', eager: true }),
}
for (const kind of ['mica-infrared', 'mica-radar', 'meteor'] as const) take(kind, european.urls, european.points)
// The A-10C's rocket launcher and the APKWS (tools/rockets), in the same way.
// lau131-apkws is the launcher loaded with those, by a points file of its own.
const launcher = {
  urls: import.meta.glob<string>('../assets/{lau131,apkws}{,-new}.glb', { query: '?url', import: 'default', eager: true }),
  points: import.meta.glob<Points>('../assets/{lau131,lau131-apkws,apkws}{,-new}.json', { import: 'default', eager: true }),
}
for (const [kind, model] of [['lau131', 'lau131'], ['lau131-apkws', 'lau131'], ['apkws', 'apkws']] as const) {
  const finished = `../assets/${model}.glb` in launcher.urls
  const end = finished ? '' : '-new'
  const url = launcher.urls[`../assets/${model}${end}.glb`]
  const points = launcher.points[`../assets/${kind}${end}.json`]
  if (url && points) built[kind] = { url, points, ...(finished && { file: `${model}.glb` }) }
}
// The Ford's missiles (tools/ford/missiles), which no jet hangs: her launchers send them (ford.ts), in the same way.
const carrier = {
  urls: import.meta.glob<string>(['../assets/rim162.glb', '../assets/rim116.glb'], { query: '?url', import: 'default', eager: true }),
  points: import.meta.glob<Points>(['../assets/rim162.json', '../assets/rim116.json'], { import: 'default', eager: true }),
}
for (const kind of ['rim162', 'rim116'] as const) {
  const url = carrier.urls[`../assets/${kind}.glb`]
  const points = carrier.points[`../assets/${kind}.json`]
  if (url && points) built[kind] = { url, points, file: `${kind}.glb` }
}
// The Type 055's HHQ-9 (tools/type055/missiles), which no jet hangs either: her
// launch cells send it (type055.ts), in the same way.
const destroyer = {
  url: Object.values(import.meta.glob<string>('../assets/hhq9.glb', { query: '?url', import: 'default', eager: true }))[0],
  points: Object.values(import.meta.glob<Points>('../assets/hhq9.json', { import: 'default', eager: true }))[0],
  file: 'hhq9.glb',
}
if (destroyer.url && destroyer.points) built.hhq9 = destroyer
// The Arleigh Burkes' Standard Missiles 2 and 6 (tools/burke/missiles), which their
// launch cells send (burke.ts), in the same way; their Sea Sparrow is the Ford's.
const standard = {
  urls: import.meta.glob<string>('../assets/{sm2,sm6}.glb', { query: '?url', import: 'default', eager: true }),
  points: import.meta.glob<Points>('../assets/{sm2,sm6}.json', { import: 'default', eager: true }),
}
for (const kind of ['sm2', 'sm6'] as const) take(kind, standard.urls, standard.points)

// Her HQ-10 (tools/fujian/missiles), which her launcher on the hangar roof sends
// at what is thrown at her or at the ships with her, and the Fujian's four the same.
const roof = {
  url: Object.values(import.meta.glob<string>('../assets/hq10.glb', { query: '?url', import: 'default', eager: true }))[0],
  points: Object.values(import.meta.glob<Points>('../assets/hq10.json', { import: 'default', eager: true }))[0],
  file: 'hq10.glb',
}
if (roof.url && roof.points) built.hq10 = roof

// The HARM (tools/f16 agm88.py), which the F-16C and the F/A-18C carry, in the same way.
const radiation = {
  urls: import.meta.glob<string>('../assets/agm88{,-new}.glb', { query: '?url', import: 'default', eager: true }),
  points: import.meta.glob<Points>('../assets/agm88{,-new}.json', { import: 'default', eager: true }),
}
take('agm88', radiation.urls, radiation.points)

// The targeting pod and its pylon (tools/pods), in the same way.
const targeting = {
  urls: import.meta.glob<string>('../assets/litening-{left,pylon}.glb', { query: '?url', import: 'default', eager: true }),
  points: import.meta.glob<Points>('../assets/litening-{left,pylon}.json', { import: 'default', eager: true }),
}
for (const kind of ['litening-left', 'litening-pylon'] as const) take(kind, targeting.urls, targeting.points)

// The Typhoon's ASRAAM (tools/typhoon), in the same way.
const british = {
  urls: import.meta.glob<string>('../assets/asraam{,-new}.glb', { query: '?url', import: 'default', eager: true }),
  points: import.meta.glob<Points>('../assets/asraam{,-new}.json', { import: 'default', eager: true }),
}
take('asraam', british.urls, british.points)

// Each one's distant stage, in a file of its own until it ships in
// rounds-far.glb, holding one part named as its kind (tools/fa18c stages.py
// rounds): the engine fetches it with the model.
const distant = import.meta.glob<string>(['../assets/*-far-new.glb', '../assets/{at730,hammer,paveway4,hhq9,hq10,mica-infrared,mica-radar,meteor,asraam,pl10,pl15,rim116,rim162,scalp,yj83k,r77m,r74m2,kh58,kh69,lau10,lau68,zuni,sm2,sm6,lau131,lau131-apkws,apkws,agm84d,agm88,lau61,hydra70,lau118,litening-left,litening-right,litening-british,agm65d,agm65e,agm65g,agm65h,agm65l,cbu87,cbu97,cbu103,cbu105,ter9a,lau105,suu25,alq184,tank600,blu111,blu110,blu117,bsu86,mk82,mk84,gbu38,gbu32,gbu31,gbu12,gbu16,gbu10,gbu54,bru33,bru55,bsu49,gbu10_plain,gbu12_plain,gbu31_plain,gbu38_plain,gbu54_plain,lau117,lau88}-far.glb'], { query: '?url', import: 'default', eager: true })
for (const [kind, one] of Object.entries(built)) one.far = distant[`../assets/${kind}-far.glb`] ?? distant[`../assets/${kind}-far-new.glb`]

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
export const KINDS: Record<string, Kind> = { '9m': 'aim9m', '120c': 'aim120c', pl10: 'pl10', pl15: 'pl15', yj83k: 'yj83k', kh58: 'kh58', kh69: 'kh69', 'mica-infrared': 'mica-infrared', 'mica-radar': 'mica-radar', meteor: 'meteor', asraam: 'asraam', hammer: 'hammer', scalp: 'scalp', at730: 'at730', paveway4: 'paveway4', blu111: 'blu111', blu110: 'blu110', blu117: 'blu117', bsu86: 'bsu86', gbu38: 'gbu38', gbu32: 'gbu32', gbu31: 'gbu31', gbu12: 'gbu12', gbu16: 'gbu16', gbu10: 'gbu10', gbu54: 'gbu54', mk82: 'mk82', mk84: 'mk84', agm88: 'agm88', lau61: 'lau61', hydra70: 'hydra70', lau10: 'lau10', zuni: 'zuni', lau68: 'lau68', lau131: 'lau131', 'lau131-apkws': 'lau131-apkws', apkws: 'apkws', bru33: 'bru33', bru55: 'bru55', r77m: 'r77m', r74m2: 'r74m2', bsu49: 'bsu49', cbu87: 'cbu87', cbu97: 'cbu97', cbu103: 'cbu103', cbu105: 'cbu105', ter9a: 'ter9a', agm65d: 'agm65d', agm65e: 'agm65e', agm65g: 'agm65g', agm65h: 'agm65h', agm65l: 'agm65l', agm84d: 'agm84d', lau117: 'lau117', lau118: 'lau118', lau88: 'lau88', suu25: 'suu25', luu2: 'luu2', alq184: 'alq184', rim162: 'rim162', rim116: 'rim116', sm2: 'sm2', sm6: 'sm6', hhq9: 'hhq9', hq10: 'hq10', litening: 'litening-left', 'litening-pylon': 'litening-pylon' }

// needed is the models a round of a kind is drawn from: its own, and for a pod its
// rockets'.
export function needed(kind: Kind): Kind[] {
  return rockets(kind) ? [kind, KINDS[ORDNANCE[kind].holds!.store]] : [kind]
}

// stock stands the rockets left in a station's pod, named by its entry, in its tubes,
// from the rocket's model; nothing for any other store.
export function stock(piece: THREE.Object3D, kind: Kind, name: string, station: number, slot: Slot, model: THREE.Object3D | undefined, aircraft?: string): void {
  stand(piece, kind, model, left(slot, place_of(station, slot, name, aircraft)))
}

// stand stands so many rockets in a pod's tubes, or one in each.
export function stand(piece: THREE.Object3D, kind: Kind, model: THREE.Object3D | undefined, count = Infinity): void {
  const { tubes, nose } = (rockets(kind) && built[kind]?.points.points) || {}
  if (tubes && nose && model) fill(piece, model, tubes, nose[0], count)
}

// flown is the model a round of a store code flies as: the kind's own, but from a
// jet whose stations (its carriage) hang another of its class, that one: an
// AIM-9X, a missile of the Su-57's, the Chinese navy jets' or the Rafale's, or a
// guided bomb on the Air Force's body. A
// jet may hang two kinds of one class, so the entry it left from says which
// where that is known, and where it is not it is the first of them named here.
const FLOWN: Record<string, Kind[]> = { aim9m: ['aim9x', 'r74m2', 'pl10', 'mica-infrared', 'asraam'], aim120c: ['r77m', 'pl15', 'meteor', 'mica-radar'], gbu12: ['gbu12_plain'], gbu38: ['gbu38_plain'], gbu54: ['gbu54_plain'], gbu10: ['gbu10_plain'], gbu31: ['gbu31_plain'] }
export function flown(store: string, stations: Carriage['parts'] = {}, entry = '', loadout?: Loadout): string {
  const own = KINDS[store] ?? store
  const held = loadout && Object.values(loadout).flatMap((slot) => slot.stores.filter(Boolean)) // what it carries, where that is known, of all its stations could
  const holds = (name: string) => !held || held.some((id) => name.startsWith(id) && /^\d+[a-d]?$/.test(name.slice(id.length))) // by its own id: gbu125 is a gbu12 on station 5
  const hung = new Set(Object.entries(stations).flatMap(([name, each]) => (each.round && holds(name) ? [each.round.kind] : [])))
  const left = stations[entry]?.round?.kind
  return (left && (left === own || FLOWN[own]?.includes(left)) ? left : FLOWN[own]?.find((kind) => hung.has(kind))) ?? own
}

// Carriage is how another aircraft's own model carries its stores, from its
// points file: for each entry stores.ts names, the parts it shows, and for a
// round the part it rides and its model. The F/A-18C's is the rules below.
export interface Carriage {
  aircraft: string
  parts: Record<string, { parts?: string[]; round?: { part: string; kind: Kind; rack?: Rack } }>
}

// rounds lists each round a station's slot carries and the part it rides. A
// twin's side carries its round on the rail that suits it (a LAU-7 for an
// AIM-9, a LAU-127 for an AIM-120); a single AIM-9 rides the outboard LAU-7, a
// single AIM-120 the LAU-115's own rail (both decided 2026-11-08); the cheek's
// on its LAU-116; a bomb on its pylon's BRU-32, and so a twin rack, listed
// before the stores it holds, the outboard one first, and a Maverick's or a HARM's
// launcher before the missile under it; the targeting pod beside
// the centreline's pylon, or with its own pylon beside the left cheek's LAU-116,
// which then stays hidden.
export function rounds(station: number, slot: Slot, carriage?: Carriage): Round[] {
  if (carriage)
    return entries(station, slot, carriage.aircraft).flatMap((name) => {
      const round = carriage.parts[name]?.round
      return round ? [{ name, ...round }] : []
    })
  const out: Round[] = []
  for (const name of entries(station, slot)) {
    const m = /^(9m|120c|blu111|blu110|blu117|bsu86|gbu38|gbu32|gbu31|gbu12|gbu16|gbu10|gbu54|lau61|lau10|lau68|agm65e|agm84d|agm88|bru33|bru55|lau117|lau118|litening|litening-pylon)(\d)([a-f]?)$/.exec(name)
    if (!m) continue
    const kind = KINDS[m[1]]
    const point = m[3]
    let part: string
    if (PODS.has(kind)) part = station === 5 ? 'pylon_5' : `ejector_${station}`
    else if (BOMBS.has(kind) || kind === 'agm88') {
      const holder = (RACKS as Set<string>).has(slot.fixture)
      if (!braced(station, slot) || !!point !== (holder && !RACKS.has(kind))) continue // only a pylon's own BRU-32 hangs a bomb, or the rack on it
      part = `ejector_${station}`
      if (point) {
        const side: Side = 'ef'.includes(point) ? 'centre' : (point === 'c') === station <= 5 ? 'left' : 'right' // c the outboard place: to port on the port wing, and on the centreline; e and f a missile launcher's, under it
        out.push({ name, part, kind, rack: { name: `${slot.fixture}${station}`, kind: slot.fixture as Kind, side } })
        continue
      }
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
// (NAVEDTRA 14313 fig 15-20), so the inboard LAU-7 stays. A pylon's own
// BRU-32 bomb rack (its ejector) shows below it under an air-to-ground store or a
// twin rack, and on a bare pylon where `ground` opens air-to-ground to this page;
// a LAU-115 or a tank covers it. The targeting pod hangs from the centreline's,
// and off the left cheek on one of its own, no part of the jet.
export function parts(station: number, slot: Slot, ground = false, carriage?: Carriage): string[] {
  if (carriage) return [...new Set(entries(station, slot, carriage.aircraft).flatMap((name) => carriage.parts[name]?.parts ?? []))]
  if (station === 1 || station === 9 || !slot.fixture) return []
  if (station === 4 || station === 6) return slot.fixture === 'litening' ? [] : [`ejector_${station}`]
  const shown = new Set<string>([`pylon_${station}`])
  if (braced(station, slot) > 0 || (ground && slot.fixture === 'pylon' && !slot.stores[0]))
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

// owned is which of the parts a station shows fall with one of its entries: a
// tank's its own; the pylon's itself and its BRU-32, which are the jet's and
// stay whatever else is thrown off; and a LAU-115 with its launchers, or a
// cheek's ejector, with the fixture that names it, or with the AIM-120 an
// inboard pylon hangs on one. The racks and the pods are models of their own.
export function owned(station: number, slot: Slot, name: string, shown: readonly string[], aircraft?: string): string[] {
  const tank = (part: string) => part.startsWith('tank'), pylon = (part: string) => station !== 4 && station !== 6 && /^(pylon|ejector)_/.test(part)
  if (name.startsWith('tank')) return shown.filter(tank)
  if (name === `pylon${station}` || name === `centreline${station}`) return shown.filter(pylon)
  const fixture = hardware(name, aircraft) && !KINDS[name.slice(0, -1)]
  return fixture || slot.fixture === 'pylon' ? shown.filter((part) => !tank(part) && !pylon(part)) : []
}

// falls is owned for another aircraft: the parts its entry draws, less those of
// what a jettison leaves, since a launcher's entry draws the pylon it hangs from.
export function falls(station: number, slot: Slot, name: string, carriage: Carriage): string[] {
  const own = (entry: string) => carriage.parts[entry]?.parts ?? []
  const key = String(station), left = entries(station, jettison({ [key]: slot }, station, 'rack', carriage.aircraft)[key], carriage.aircraft)
  const stays = left.includes(name) ? [] : left.flatMap(own)
  return own(name).filter((part) => !stays.includes(part))
}

// braced is the diameter in metres of the store a wing pylon's or the centreline's BRU-32 hangs,
// which its sway brace pads close down onto (the points file's braces.<station>
// drive), or 0 where the station's rack holds no air-to-ground store. A twin rack's
// flat top takes the pads as the widest store they are keyed for does, sunk
// 0.11 in (2.8 mm) into it, and the arched ones of the Maverick's and the HARM's
// launchers as stores 0.368 m and 0.662 m across do, touching the pads some 60 mm out
// from the middle. The targeting pod on the centreline is 16 in across.
export function braced(station: number, slot: Slot): number {
  if (![2, 3, 5, 7, 8].includes(station)) return 0
  if (slot.fixture === 'litening') return 0.4064
  if (TWINS.includes(slot.fixture)) return FLAT
  if (ARCHES[slot.fixture]) return ARCHES[slot.fixture]
  return slot.fixture === 'pylon' ? (ORDNANCE[slot.stores[0]]?.diameter ?? 0) : 0
}
const FLAT = 0.762
const ARCHES: Record<string, number> = { lau117: 0.368, lau118: 0.662 }

// closed is how a jet's own pylon stands its sway braces on what hangs right
// under it: the values of its joints' `braces.` drives, from its hardpoint's
// `braces` for that store or for the rack holding it. A bare pylon's stand at
// rest, as do those of one with a store its points file does not list.
export function closed(station: number, slot: Slot, hardpoint?: Hardpoint): Record<string, number> {
  const held = hardpoint?.braces?.[slot.fixture] ?? hardpoint?.braces?.[slot.stores[0]] ?? {}
  return Object.fromEntries(Object.entries(held).flatMap(([pair, [reach, tilt]]) => [[`${station}.${pair}`, reach], [`${station}.${pair}.tilt`, tilt]]))
}

// grip closes a rack's own sway braces onto the stores a slot hangs on it, each
// side's pads by its store's diameter, or stands them open where it is empty.
export function grip(rack: THREE.Object3D, station: number, slot: Slot, carriage?: Carriage): void {
  const points = built[slot.fixture as Kind]?.points
  if (!Object.values(points?.joints ?? {}).some((joint) => joint.drive.startsWith('braces.'))) return // a rack without braces of its own
  const stores = Object.fromEntries(carried(station, slot, carriage?.aircraft).map(({ name, store }) => [name, store]))
  const held = Object.fromEntries(rounds(station, slot, carriage).flatMap((r) => (r.rack ? [[r.rack.side, ORDNANCE[stores[r.name]]?.diameter ?? 0]] : [])))
  for (const side of ['left', 'centre', 'right']) pose(rack, points!, `braces.${side}`, held[side] ?? 0)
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
// part it rides, and on a pylon where its BRU-32 hangs a store: the
// store's top at the rack's middle, on its feet's ends, and the rack's forward
// and up.
export interface Hardpoint {
  rounds: Record<string, Seat>
  store?: { top: number[]; forward: number[]; up: number[] }
  // How its sway braces close on each store or rack: how far each pair's screws
  // run down, metres, and how their pads tilt, radians
  braces?: Record<string, Record<string, number[]>>
}

// seat is where a round sits on its hardpoint: a missile on its rail's or
// rack's seat, a bomb with its own mount (the top of its body between its
// lugs) at the top of the store its BRU-32 hangs, and one a BRU-33 holds at the
// top of the store on that side of it, the rack itself hung as a bomb is; a
// missile on a launcher that hangs so (the A-10C's twin) likewise. The targeting
// pod, and the pylon that holds it, sit where that pylon's points file puts the
// pod's top on the station.
export function seat(hardpoint: Hardpoint | undefined, round: Round): Seat | undefined {
  if (PODS.has(round.kind)) {
    const at = built['litening-pylon']?.points.points.stations?.[round.name.slice(-1)]
    return at && { kind: round.kind, mount: at.top, forward: at.forward, up: at.up }
  }
  if (!BOMBS.has(round.kind) && !round.rack) return hardpoint?.rounds[round.part]
  const store = hardpoint?.store
  if (!store) return undefined
  const own = { kind: round.kind, mount: store.top, forward: store.forward, up: store.up }
  if (!round.rack) return own
  const points = built[round.rack.kind]?.points.points
  const held = points?.seats?.[round.rack.side]
  if (!points || !held) return undefined
  const at = place(own, points.mount)
  const turned = (v: number[]) => new THREE.Vector3().fromArray(v).applyQuaternion(at.quaternion)
  return { kind: round.kind, mount: turned(held.top).add(at.position).toArray(), forward: turned(held.forward).toArray(), up: turned(held.up).toArray() }
}

// within is a round's place in the frame of the rack holding it, from both
// their places in the aircraft's frame: it hangs on the rack, and goes with it.
export function within(at: ReturnType<typeof place>, rack: ReturnType<typeof place>): ReturnType<typeof place> {
  const turn = rack.quaternion.clone().invert()
  return { position: at.position.clone().sub(rack.position).applyQuaternion(turn), quaternion: turn.multiply(at.quaternion) }
}

// The points outfit reads: the jet's store parts and its hardpoints
// (fa18c.json), and each round's own mount (its points file's).
export interface Fittings {
  stores: string[]
  hardpoints: Record<string, Hardpoint>
  mounts: Partial<Record<Kind, number[]>>
  carriage?: Carriage
  joints?: Record<string, Rigged> // the jet's own, for its pylons' braces
}

// origin is a node's origin at rest in the jet's frame: every part rests
// unturned, so it is the sum of the rest positions up to the jet's root. A part
// a page has posed keeps its own as userData.rest.
const _rest = new THREE.Vector3()
function origin(node: THREE.Object3D, root: THREE.Object3D): THREE.Vector3 {
  const at = new THREE.Vector3()
  for (let o: THREE.Object3D | null = node; o && o !== root; o = o.parent)
    at.add(o.userData.rest ? _rest.fromArray(o.userData.rest) : o.position)
  return at
}

// outfit hangs a loadout on a jet as the flight does: the store parts its
// stations show, the rest hidden, and each round, a clone of its kind's model,
// laid on its seat beside its part, or on the rack that holds it, that rack's
// braces and the jet's own pylons' closed onto their stores, or on another aircraft's launcher itself, which
// runs out with its round. The rounds of the loadout it wore before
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
  const braces: Record<string, number> = {}
  for (const station of Object.keys(loadout).map(Number)) {
    const slot = loadout[String(station)]
    for (const part of parts(station, slot, ground, fittings.carriage)) shown.add(part)
    const hardpoint = fittings.hardpoints[String(station)]
    Object.assign(braces, closed(station, slot, hardpoint))
    const racks = new Map<string, { piece: THREE.Object3D; at: ReturnType<typeof place> }>()
    for (const r of rounds(station, slot, fittings.carriage)) {
      const part = jet.getObjectByName(r.part)
      const where = seat(hardpoint, r)
      const model = models?.[r.kind]
      const mount = fittings.mounts[r.kind]
      if (!part?.parent || !where || !model || !mount) continue
      const piece = model.clone(true)
      const own = built[r.kind]?.points
      if (own) pose(piece, own, 'fold', 1) // one whose wings fold is carried with them folded
      const at = place(where, mount)
      const rack = r.rack && racks.get(r.rack.name)
      const host = fittings.carriage ? part : part.parent
      const local = rack ? within(at, rack.at) : { position: at.position.clone().sub(origin(host, jet)), quaternion: at.quaternion }
      piece.position.copy(local.position)
      piece.quaternion.copy(local.quaternion)
      ;(rack?.piece ?? host).add(piece)
      stock(piece, r.kind, r.name, station, slot, models?.[needed(r.kind)[1]], fittings.carriage?.aircraft)
      if (RACKS.has(r.kind)) {
        grip(piece, station, slot, fittings.carriage)
        racks.set(r.name, { piece, at })
      }
      hung.push(piece)
    }
  }
  for (const name of fittings.stores) {
    const part = jet.getObjectByName(name)
    if (part) part.visible = shown.has(name)
  }
  const pylons = Object.entries(fittings.joints ?? {}).filter(([, joint]) => joint.motion === 'morph' && Object.values(joint.morphs ?? {}).some(({ drive }) => drive.startsWith('braces.')))
  if (pylons.length) pose_joints(rig(jet, Object.fromEntries(pylons)), (drive) => (drive.startsWith('braces.') ? (braces[drive.slice(7)] ?? 0) : undefined))
  jet.userData.rounds = hung
}

// pose sets the round's moving parts on a drive (a retarding tail's `open`,
// 0 to 1): each such joint's node under root turned about its axis, slid along
// it, or sized, by its schedule. A joint whose node root lacks is passed over.
export function pose(root: THREE.Object3D, points: Points, drive: string, input: number): void {
  for (const [name, joint] of Object.entries(points.joints ?? {})) {
    if (!['rotate', 'slide', 'scale'].includes(joint.motion) || joint.drive !== drive || joint.axis?.length !== 3 || !joint.keys.length) continue
    const node = root.getObjectByName(name)
    if (!node) continue
    const amount = scheduled(joint.keys, input)
    if (joint.motion === 'scale') {
      // times its rest size, kept the first time it is posed: a ballute rests
      // packed at a thousandth of its own
      const size = (node.userData.size ??= node.scale.toArray()) as number[]
      node.scale.fromArray(size).multiplyScalar(amount)
      continue
    }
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
