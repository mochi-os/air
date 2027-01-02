// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The loadout model (#17): per-station fixtures and stores over the flight
// core's fitment catalog. A station holds one FIXTURE exposing a place for each
// store it takes. What each aircraft's stations take comes from the server's own
// catalogue (airframes.ts) and every number from the core's at runtime, so
// neither can drift. A function that depends on the aircraft takes its kind
// last, the standard aircraft where none is given.
import { developing } from '../lib/developer'
import { airframe, CLASS, known, STANDARD, type Class, type Fixture, type Loadout, type Slot } from './airframes'
import { MISSILES as RECORDS } from './missiles'
import { pounds, tank } from './units'

export type { Loadout, Slot }

// One fitment-catalog entry, as the flight core publishes it: the
// world-owned property table (this module deliberately does NOT import the
// flight module — the core hands its catalog to resolve() at the call site,
// which keeps this file pure for unit tests). An entry is one store on one
// point, named as entries() names it: the core's mask has a bit per point,
// and its fitting says which store each point carries.
export interface Fitment {
  name: string
  bit: number // the point's bit in the core's masks
  kind: number // the store's index among the core's stores: the fitting's value
  station: number
  mass: number // kg (dry mass for tanks)
  area: number // m² flat plate, as the point carries it
  fuel: number // kg usable capacity; 0 = dry store
  lateral: number // m buttline arm, signed port-negative — asymmetry arithmetic
  fixture: boolean // fixture hardware: a rail, twin, pylon or ejector, never a store that hangs on one
}

// The stations of an aircraft, by number from 1. The F/A-18C's run from the port
// tip to the starboard one, 1 to 9 (NATOPS numbering); its fixtures are "" none
// | "rail" single launcher | "twin" dual adapter | "pylon" wet pylon.
function stations(kind: string = STANDARD): number[] {
  return airframe(kind).stores.stations.map((_, at) => at + 1)
}
function station_of(station: number, kind: string = STANDARD) {
  return airframe(kind).stores.stations[station - 1]
}
function fixture_of(station: number, name: string | undefined, kind: string = STANDARD): Fixture | undefined {
  return station_of(station, kind)?.fixtures.find((fixture) => fixture.name === name)
}
// attached is the entries a store attaches in one of a fixture's places, the
// store's own first; undefined for one the place does not take. An own key: a
// request can name anything, a prototype's among them.
function attached(fixture: Fixture | undefined, place: number, id: string | undefined): string[] | undefined {
  const takes = fixture?.places?.[place]
  return takes && id && Object.prototype.hasOwnProperty.call(takes, id) ? takes[id] : undefined
}

// fixtures lists the fixtures a station accepts, as normalize allows them.
export function fixtures(station: number, kind: string = STANDARD): string[] {
  return station_of(station, kind)?.fixtures.map((fixture) => fixture.name) ?? []
}

// places is how many stores a station's fixture holds.
export function places(station: number, fixture: string, kind: string = STANDARD): number {
  return fixture_of(station, fixture, kind)?.places?.length ?? 0
}

// ORDNANCE is the air-to-ground stores, by loadout id: the stores page's
// mnemonic for each (#20), whether its tail can retard it, and its explosive
// charge in kilograms, which sizes its burst on screen and in the ear (#44) as
// it sizes its blast in world/games/air/battle/bomb.go Bombs. 82LD, 83LD and
// 84LD are the page's names for a low-drag Mk 82, Mk 83 and Mk 84 (the jet's
// own codes for the BLU-111A/B, BLU-110A/B and BLU-117A/B are not public; the
// DCS F/A-18C names them so). bsu86 is the BLU-111 on its BSU-86/B retarding
// fin, whose blades open on a retarded release (DRAG RET), 82XT as the DCS
// F/A-18C names a Mk 82 on a fin of that kind. gbu38, gbu32 and gbu31 are the
// BLU-111, BLU-110 and BLU-117 with the JDAM kit, J-82, J-83 and J-84 as the
// DCS F/A-18C names them; gbu12, gbu16 and gbu10 the BLU-111, BLU-110 and
// BLU-117 with the Paveway II laser kit, 82LG, 83LG and 84LG, the guide's
// codes for them. gbu54 is the GBU-38 with a laser seeker beside its satellite
// guidance; no source shows the F/A-18's page with one, so it takes J82L, the
// name the DCS AV-8B shows for it. Only a match open to
// air-to-ground grants them (granted). Its diameter in metres closes the BRU-32's sway braces onto
// it (hang.ts braced): the flight catalogue's (world/games/air/aircraft/fa18c
// fa18c.go), a Mk 82's 10.75 in, which NAVEDTRA 14313 fig 1-14 gives to the
// inch as 11, a Mk 83's 14.0 in, and the BLU-117's coated 18.3 in.
// mk82 and mk84 are the Air Force's plain bombs, which the F-16C carries by the
// names its stores page gives them.
// name and pounds are its setup label, the designation and its weight class:
// `BLU-111 · 500lb`, with `high drag` before the weight of one whose tail can
// retard it and its guidance after the weight of a guided one, `GBU-38 ·
// 500lb GPS`, `GBU-12 · 500lb laser`, `GBU-54 ·
// 500lb laser and GPS` (MissionSetup.tsx label).
// lau61 is the LAU-61C/A pod of nineteen 2.75 in rockets, a dispenser of them (below),
// which has no charge or weight class of its own: its label counts its rockets,
// `LAU-61 · 19 rockets 2.75in`. The guide's page writes the seven-round LAU-68 68S,
// so this is 61S. hydra70 is one of them in flight, which no station takes: rocket
// marks what flies on a motor and is aimed at where it comes down, and is the
// furthest it is worth firing at a point, m of slant range, which IN RNG and SHOOT
// show: the 2.75 in rocket's maximum range as the Navy's makers of it give it (Hawley,
// Naval Surface Warfare Center, 2003), some 6 km. It flies on past that, too scattered
// to aim. calibre is its size in inches, as the setup writes it.
// lau10 is the LAU-10C/A pod of four 5 in Zunis, 10S by the same rule, and zuni one of
// them in flight, whose range is given as 5 miles (Designation-Systems).
// lau68 is the LAU-68F/A, the Navy's LAU-131A/A under a thermal coating, 68S as the
// guide writes a LAU-68. It is offered with seven APKWS alone (apkws, below), the
// LAU-61 serving for the plain rockets, so its label names them.
// lau131 is the A-10C's LAU-131A/A launcher of seven 2.75 in rockets and lau131-apkws
// the same with seven APKWS, which steer to the point the jet designates (world
// battle/guided.go), though the sight still ranges them as plain rockets.
// yj83k is the J-15T's and J-35's anti-ship missile, let go as these are and
// without its own flight as yet; missile marks one launched by hand and not aimed by
// its fall, ship one that goes only with a ship held on the radar (engine.ts
// ship_held).
// hammer is the Rafale's AASM 250, without its guidance as yet, and paveway4 the
// Typhoon's Paveway IV, which steers as the GBU-54 until it is given its own (world
// battle/guided.go); PWIV is no source's, its pages showing it by its name. agm88 is the
// HARM, a missile let go as these are, which flies on its motor unguided as yet;
// AG88 is the F-16's stores page's name for it, guessed, and HARM the F/A-18C's (the
// guide), which only carries it (captive, below): mnemonics is what a jet calls one by
// a name of its own. kh58 and kh69 are the
// Su-57's from its forward main bay: the first flies as the HARM does, and the
// second falls with its engine unlit, as the YJ-83K, without its flight as yet.
// bsu49 is the Mk 82 on its BSU-49/B ballute, and cbu87 to cbu105 the cluster
// bombs, which the A-10C carries; a cluster bomb has no charge of its own to burst:
// cluster is what its pieces do where they land, burst or fire a plate down.
// agm65d to agm65l are its Mavericks, captive: carried and shown, but not yet let
// go, the server having no flight for one, so it stands by whatever is armed
// (engine.ts release_ready). agm65e is the F/A-18C's, the Marine Corps' laser-guided
// one, captive too, MAV on its stores page (the guide). agm84d is the F/A-18C's
// Harpoon, hung on the pylon's BRU-32 by its own lugs, HPD on its stores page (the
// guide). The server flies it and lets it go (world round.Kinds and battle.Bombs
// agm84d), and its charge is that record's; it stays captive here, with no ship of
// the YJ-83K's kind, until its cockpit pages are wired, which is what ends the
// pilot's half (task #75 of the weapons session). Flipping it then means dropping
// captive and marking it ship, so that it too goes only with a ship held on the
// radar: three assertions read it as carried only (stores, delivery and aiming),
// and the STORES page's harness needs ship_held, which release_ready asks for
// before it looks at captive (armament-cockpit.test.ts). suu25 is its dispenser of eight LUU-2
// illumination flares: holds is what a dispenser lets go one at a time, staying on
// the jet, and how many it is filled with (world/games/air/battle/flare.go
// Magazines). luu2 is one of them on its way down, which no station takes.
export const ORDNANCE: Record<string, { mnemonic: string; retard: boolean; charge?: number; diameter: number; name: string; pounds?: number; ship?: boolean; guidance?: 'gps' | 'laser' | 'dual' | 'wind'; rocket?: number; calibre?: number; missile?: boolean; captive?: boolean; mnemonics?: Record<string, string>; holds?: { store: string; count: number }; cluster?: 'burst' | 'plate' }> = {
  blu111: { mnemonic: '82LD', retard: false, charge: 89, diameter: 0.273, name: 'BLU-111', pounds: 500 },
  bsu86: { mnemonic: '82XT', retard: true, charge: 89, diameter: 0.273, name: 'BLU-111', pounds: 500 },
  gbu38: { mnemonic: 'J-82', retard: false, charge: 89, diameter: 0.273, name: 'GBU-38', pounds: 500, guidance: 'gps' },
  gbu12: { mnemonic: '82LG', retard: false, charge: 89, diameter: 0.273, name: 'GBU-12', pounds: 500, guidance: 'laser' },
  gbu54: { mnemonic: 'J82L', retard: false, charge: 89, diameter: 0.273, name: 'GBU-54', pounds: 500, guidance: 'dual' },
  blu110: { mnemonic: '83LD', retard: false, charge: 202, diameter: 0.356, name: 'BLU-110', pounds: 1000 },
  gbu32: { mnemonic: 'J-83', retard: false, charge: 202, diameter: 0.356, name: 'GBU-32', pounds: 1000, guidance: 'gps' },
  gbu16: { mnemonic: '83LG', retard: false, charge: 202, diameter: 0.356, name: 'GBU-16', pounds: 1000, guidance: 'laser' },
  blu117: { mnemonic: '84LD', retard: false, charge: 409, diameter: 0.465, name: 'BLU-117', pounds: 2000 },
  gbu31: { mnemonic: 'J-84', retard: false, charge: 409, diameter: 0.465, name: 'GBU-31', pounds: 2000, guidance: 'gps' },
  gbu10: { mnemonic: '84LG', retard: false, charge: 409, diameter: 0.465, name: 'GBU-10', pounds: 2000, guidance: 'laser' },
  mk82: { mnemonic: 'MK82', retard: false, charge: 87, diameter: 0.274, name: 'Mk 82', pounds: 500 },
  mk84: { mnemonic: 'MK84', retard: false, charge: 429, diameter: 0.457, name: 'Mk 84', pounds: 2000 },
  lau61: { mnemonic: '61S', retard: false, diameter: 0.406, name: 'LAU-61', holds: { store: 'hydra70', count: 19 } },
  hydra70: { mnemonic: 'RKT', retard: false, charge: 1.04, diameter: 0.07, name: 'Hydra 70', rocket: 6000, calibre: 2.75 },
  lau10: { mnemonic: '10S', retard: false, diameter: 0.353, name: 'LAU-10', holds: { store: 'zuni', count: 4 } },
  zuni: { mnemonic: 'RKT', retard: false, charge: 4.31, diameter: 0.13, name: 'Zuni', rocket: 8000, calibre: 5 },
  lau68: { mnemonic: '68S', retard: false, diameter: 0.257, name: 'LAU-68 APKWS', holds: { store: 'apkws', count: 7 } },
  lau131: { mnemonic: '131S', retard: false, diameter: 0.257, name: 'LAU-131', holds: { store: 'hydra70', count: 7 } },
  'lau131-apkws': { mnemonic: 'APKWS', retard: false, diameter: 0.257, name: 'LAU-131 APKWS', holds: { store: 'apkws', count: 7 } },
  apkws: { mnemonic: 'RKT', retard: false, charge: 1.04, diameter: 0.07, name: 'APKWS', rocket: 6000, calibre: 2.75, guidance: 'laser' },
  yj83k: { mnemonic: 'YJ83', retard: false, charge: 90, diameter: 0.36, name: 'YJ-83K', pounds: 1600, ship: true, missile: true },
  hammer: { mnemonic: 'AASM', retard: false, charge: 89, diameter: 0.273, name: 'HAMMER', pounds: 500 },
  paveway4: { mnemonic: 'PWIV', retard: false, charge: 89, diameter: 0.274, name: 'Paveway IV', pounds: 500, guidance: 'dual' },
  agm84d: { mnemonic: 'HPD', retard: false, charge: 97.5, diameter: 0.343, name: 'AGM-84D', pounds: 1200, missile: true, captive: true },
  agm88: { mnemonic: 'AG88', mnemonics: { [STANDARD]: 'HARM' }, retard: false, charge: 23, diameter: 0.254, name: 'AGM-88', pounds: 800, missile: true },
  kh58: { mnemonic: 'KH58', retard: false, charge: 60, diameter: 0.38, name: 'Kh-58UShK', pounds: 1400, missile: true },
  kh69: { mnemonic: 'KH69', retard: false, charge: 90, diameter: 0.4, name: 'Kh-69', pounds: 1700, missile: true },
  bsu49: { mnemonic: 'MK82AIR', retard: true, charge: 87, diameter: 0.274, name: 'Mk 82', pounds: 500 },
  cbu87: { mnemonic: 'CBU87', retard: false, diameter: 0.396, name: 'CBU-87', pounds: 1000, cluster: 'burst' },
  cbu97: { mnemonic: 'CBU97', retard: false, diameter: 0.396, name: 'CBU-97', pounds: 1000, cluster: 'plate' },
  cbu103: { mnemonic: 'CBU103', retard: false, diameter: 0.396, name: 'CBU-103', pounds: 1000, cluster: 'burst', guidance: 'wind' },
  cbu105: { mnemonic: 'CBU105', retard: false, diameter: 0.396, name: 'CBU-105', pounds: 1000, cluster: 'plate', guidance: 'wind' },
  agm65d: { mnemonic: 'AGM65D', retard: false, charge: 31, diameter: 0.305, name: 'AGM-65D', missile: true, captive: true },
  agm65e: { mnemonic: 'MAV', retard: false, charge: 46, diameter: 0.305, name: 'AGM-65E', missile: true, captive: true },
  agm65g: { mnemonic: 'AGM65G', retard: false, charge: 46, diameter: 0.305, name: 'AGM-65G', missile: true, captive: true },
  agm65h: { mnemonic: 'AGM65H', retard: false, charge: 31, diameter: 0.305, name: 'AGM-65H', missile: true, captive: true },
  agm65l: { mnemonic: 'AGM65L', retard: false, charge: 31, diameter: 0.305, name: 'AGM-65L', missile: true, captive: true },
  suu25: { mnemonic: 'SUU25', retard: false, diameter: 0.356, name: 'SUU-25', holds: { store: 'luu2', count: 8 } },
  luu2: { mnemonic: 'LUU2', retard: false, diameter: 0.124, name: 'LUU-2' },
}

// mnemonic is what a jet's stores page and HUD call an air-to-ground store.
export function mnemonic(id: string, kind: string = STANDARD): string {
  return ORDNANCE[id].mnemonics?.[kind] ?? ORDNANCE[id].mnemonic
}

// captive is whether a jet carries a store without ever letting it go: one that no
// jet launches yet, or one that each of this jet's fixtures taking it only carries.
export function captive(id: string, kind: string = STANDARD): boolean {
  if (ORDNANCE[id]?.captive) return true
  const holders = airframe(kind).stores.stations.flatMap((station) => station.fixtures.filter((fixture) => fixture.places?.some((place) => id in place)))
  return holders.length > 0 && holders.every((fixture) => fixture.captive)
}

// rockets is how many rockets a pod is filled with, 0 for a store that is no pod.
export function rockets(id: string): number {
  const holds = ORDNANCE[id]?.holds
  return holds && ORDNANCE[holds.store]?.rocket ? holds.count : 0
}

// reach is the furthest a pod's rockets are worth firing, m of slant range; 0 for a
// store that is no pod.
export function reach(id: string): number {
  return ORDNANCE[ORDNANCE[id]?.holds?.store ?? '']?.rocket ?? 0
}

// MISSILES is how the game's own furniture writes each missile, by loadout id:
// name in full, as the recording and the weapon view carry it, and label short,
// for the counters. A jet's own displays keep their own words for them. A
// missile without a row here is written as the F/A-18C's of its class (called).
export const MISSILES: Record<string, { name: string; label: string }> = {
  '9m': { name: 'AIM-9M', label: '9M' },
  '9x': { name: 'AIM-9X', label: '9X' },
  '120c': { name: 'AIM-120C', label: '120C' },
  'mica-infrared': { name: 'MICA IR', label: 'MICA IR' },
  'mica-radar': { name: 'MICA RF', label: 'MICA RF' },
  meteor: { name: 'Meteor', label: 'METEOR' },
  asraam: { name: 'ASRAAM', label: 'ASRAAM' },
  pl10: { name: 'PL-10', label: 'PL-10' },
  pl15: { name: 'PL-15', label: 'PL-15' },
  r74m2: { name: 'R-74M2', label: 'R-74M2' },
  r77m: { name: 'R-77M', label: 'R-77M' },
  // The ships' own, which hang on no jet: a recording names each as it names a
  // jet's, and a replay reads which it was back from that.
  rim162: { name: 'RIM-162', label: 'ESSM' },
  rim116: { name: 'RIM-116', label: 'RAM' },
  aster30: { name: 'Aster 30', label: 'ASTER 30' },
  ceptor: { name: 'Sea Ceptor', label: 'CEPTOR' },
  hhq9: { name: 'HHQ-9', label: 'HHQ-9' },
  hq10: { name: 'HQ-10', label: 'HQ-10' },
  sm2: { name: 'SM-2', label: 'SM-2' },
  sm6: { name: 'SM-6', label: 'SM-6' },
  yj83k: { name: 'YJ-83K', label: 'YJ-83K' },
  agm84d: { name: 'AGM-84D', label: 'HARPOON' },
}
export type Guidance = 'heater' | 'radar'
const PLAIN: Record<Guidance, string> = { heater: '9m', radar: '120c' }
function called(id: string | undefined, wanted: Guidance): { name: string; label: string } {
  return MISSILES[id && Object.prototype.hasOwnProperty.call(MISSILES, id) ? id : PLAIN[wanted]]
}

// guidance is the class of a missile by its name in full, as a recording gives
// it back; undefined for a name no missile here goes by. A ship's is in no jet's
// catalogue, so its own record says (missiles.json).
export function guidance(name: unknown): Guidance | undefined {
  const id = identity(name)
  if (!id) return undefined
  const its = CLASS[id]
  if (its === 'heater' || its === 'radar') return its
  return RECORDS[id]?.radar ? 'radar' : 'heater'
}

// written is how a ship's missile is written, by its store id.
export function written(id: string): { name: string; label: string } {
  return called(id, 'radar')
}

// identity is the store id of a missile by its name in full.
export function identity(name: unknown): string | undefined {
  return Object.keys(MISSILES).find((key) => MISSILES[key].name === name)
}

// RANK is every store id in the order the setup lists them: fuel, the missiles,
// infrared before radar, then the air-to-ground stores as ORDNANCE orders them.
const RANK: string[] = (() => {
  const classes: Class[] = ['fuel', 'heater', 'radar', 'ground']
  const ground = Object.keys(ORDNANCE)
  return Object.keys(CLASS).sort((a, b) => classes.indexOf(CLASS[a]) - classes.indexOf(CLASS[b]) || ground.indexOf(a) - ground.indexOf(b))
})()

// options lists the store ids one place of a station's fixture accepts, always
// including empty. The F/A-18C's cheeks and inboard pylons take the AIM-120C and
// no Sidewinder, its outboard stations both, and its centreline never carries a
// missile. A bomb hangs on a wing pylon's BRU-32,
// stations 2, 3, 7 and 8, and some of them in a pair on a BRU-33 hung there,
// which alone carries rocket pods, or the GBU-38 on a BRU-55.
export function options(station: number, fixture: string, kind: string = STANDARD, place = 0): string[] {
  const held = fixture_of(station, fixture, kind)
  return ['', ...RANK.filter((id) => attached(held, place, id))]
}

// carried lists the stores a station's slot carries, each with the entry
// entries() names for it: the store's own id, not a prefix of the entry's
// name, is what tells one weapon's entries from another's (a store whose id
// begins another's, or the empty id, would otherwise take both).
export function carried(station: number, slot: Slot, kind: string = STANDARD): { name: string; store: string }[] {
  const fixture = fixture_of(station, slot.fixture, kind)
  return slot.stores.flatMap((id, place) => {
    const names = attached(fixture, place, id)
    return names ? [{ name: names[0], store: id }] : []
  })
}

// entries names the catalog entries a station's slot attaches, each a store
// on a point: the fixture's hardware (the F/A-18C's tips: none, the integral
// rail lives in the empty weight), then each occupied place's store and what
// comes with it (a single AIM-9 on a wing pylon rides the outboard LAU-7 and
// leaves the empty one on its inboard shoulder). A twin's outer point is first,
// matching the firing order.
export function entries(station: number, slot: Slot, kind: string = STANDARD): string[] {
  const fixture = fixture_of(station, slot.fixture, kind)
  if (!fixture) return []
  return [...(fixture.hardware ?? []), ...slot.stores.flatMap((id, place) => attached(fixture, place, id) ?? [])]
}

// joined names the entries of a station that fall as one body: a fuel tank and the
// pylon that goes with it however it is thrown off, as the F-16's wing tanks' and the
// Typhoon's do. None where no tank hangs, or where its pylon is another piece or stays.
export function joined(station: number, slot: Slot, kind: string = STANDARD): string[] {
  const fixture = fixture_of(station, slot.fixture, kind), place = slot.stores.findIndex((id) => CLASS[id] === 'fuel')
  if (place < 0) return []
  const names = [...(fixture?.whole ? (fixture.hardware ?? []) : []), ...(attached(fixture, place, slot.stores[place]) ?? [])]
  return names.length > 1 ? names : []
}

// emptied is a loadout less the one store an entry names: its place on the
// station's fixture is empty, and all else as it was. A name nothing there
// goes by changes nothing.
export function emptied(loadout: Loadout, station: number, name: string, kind: string = STANDARD): Loadout {
  const out = normalize(loadout, kind)
  const slot = out[String(station)]
  if (!slot) return out
  const place = place_of(station, slot, name, kind)
  if (place >= 0) slot.stores[place] = ''
  return out
}

// place_of is the place on a station's fixture whose store goes by a name, -1 for none.
export function place_of(station: number, slot: Slot, name: string, kind: string = STANDARD): number {
  const fixture = fixture_of(station, slot.fixture, kind)
  return slot.stores.findIndex((id, at) => attached(fixture, at, id)?.[0] === name)
}

// left is how many things a place can still let go: one for a store that goes
// whole, what is left in a dispenser, none for an empty place.
export function left(slot: Slot, place: number): number {
  const id = slot.stores[place], holds = ORDNANCE[id]?.holds
  return !id ? 0 : holds ? Math.max(0, holds.count - (slot.spent?.[place] ?? 0)) : 1
}

// stocked is a station's stores as carried() lists them, each once for everything
// it can still let go: a dispenser once a flare or a rocket, and an empty one not at
// all. They come in the order the station lets them go, each time from the place with
// the most left, the first of two alike, so a rack's two pods empty side by side
// (world/games/air/stores.go release).
export function stocked(station: number, slot: Slot, kind: string = STANDARD): { name: string; store: string }[] {
  const fixture = fixture_of(station, slot.fixture, kind)
  const held = slot.stores.flatMap((id, place) => {
    const names = attached(fixture, place, id)
    return names ? Array.from({ length: left(slot, place) }, (_, at) => ({ name: names[0], store: id, rank: left(slot, place) - at })) : []
  })
  return held.sort((a, b) => b.rank - a.rank).map(({ name, store }) => ({ name, store }))
}

// taken is a loadout less what one release from an entry lets go: the store
// itself, or one of those in a dispenser, which stays.
export function taken(loadout: Loadout, station: number, name: string, kind: string = STANDARD): Loadout {
  const slot = loadout[String(station)], place = slot ? place_of(station, slot, name, kind) : -1
  if (place < 0 || !ORDNANCE[slot.stores[place]]?.holds) return emptied(loadout, station, name, kind)
  const out = normalize(loadout, kind), changed = out[String(station)]
  if (left(changed, place) > 0) changed.spent = changed.stores.map((_, at) => (changed.spent?.[at] ?? 0) + (at === place ? 1 : 0))
  return out
}

// hardware reports whether an entry is a station's fixture: the F/A-18C's rail,
// twin, pylon, rack, the cheeks' ejector or the centreline's pylon.
export function hardware(name: string, kind: string = STANDARD): boolean {
  return airframe(kind).stores.stations.some((station) => station.fixtures.some((fixture) => fixture.hardware?.includes(name)))
}

// bare is a station with nothing on it.
function bare(station: number, kind: string): Slot {
  const [fixture] = station_of(station, kind).fixtures
  return { fixture: fixture.name, stores: (fixture.places ?? []).map(() => '') }
}

// jams reports whether a jet with this loadout has a jammer: one built in, or the
// pod its own comes in. Mirrors world/games/air/stores/stores.go Jams.
export function jams(loadout: Loadout, kind: string = STANDARD): boolean {
  const pods = airframe(kind).stores.stations.flatMap((station, at) => station.fixtures.filter((fixture) => fixture.jammer).map((fixture) => fixture.name === loadout[String(at + 1)]?.fixture))
  return pods.length === 0 || pods.includes(true)
}

// put is a loadout with one station's slot changed, as the setup changes it:
// where two stations leave each other no room, or both ask for what a jet
// carries one of, the one just chosen keeps its stores and the other gives them up.
export function put(loadout: Loadout, station: number, slot: Slot, kind: string = STANDARD): Loadout {
  const out = { ...loadout, [String(station)]: structuredClone(slot) }
  if (entries(station, slot, kind).length) for (const other of stations(kind)) if (station_of(other, kind).blocks?.includes(station)) out[String(other)] = bare(other, kind)
  if (fixture_of(station, slot.fixture, kind)?.sole) for (const other of stations(kind)) if (other !== station && out[String(other)]?.fixture === slot.fixture) out[String(other)] = bare(other, kind)
  return normalize(out, kind)
}

// normalize coerces arbitrary persisted or wire data into a legal loadout: all
// the aircraft's stations present, unknown fixtures and stores dropped, a store
// for each of the fixture's places, none beside one that leaves no room, and
// what a jet carries one of on the first station that asks for it alone.
export function normalize(raw: unknown, kind: string = STANDARD): Loadout {
  const source = (raw && typeof raw === 'object' ? raw : {}) as Record<
    string,
    unknown
  >
  const out: Loadout = {}
  for (const station of stations(kind)) {
    const entry = (source[String(station)] ?? {}) as {
      fixture?: unknown
      stores?: unknown
      spent?: unknown
      jammed?: unknown
    }
    const fixture =
      (typeof entry.fixture === 'string' ? fixture_of(station, entry.fixture, kind) : undefined) ??
      station_of(station, kind).fixtures[0]
    const wanted = Array.isArray(entry.stores) ? entry.stores : []
    const stores = (fixture.places ?? []).map((_, place) => {
      const id = typeof wanted[place] === 'string' ? (wanted[place] as string) : ''
      return attached(fixture, place, id) ? id : ''
    })
    const first = stores.find((id) => id !== '')
    out[String(station)] = { fixture: fixture.name, stores: fixture.alike ? stores.map((id) => (id === first ? id : '')) : stores }
    const spent = stores.map((id, place) => {
      const count = Array.isArray(entry.spent) ? Number(entry.spent[place]) : 0
      return Number.isInteger(count) ? Math.min(Math.max(count, 0), ORDNANCE[id]?.holds?.count ?? 0) : 0
    })
    if (spent.some((count) => count > 0)) out[String(station)].spent = spent
    if (entry.jammed === true) out[String(station)].jammed = true
  }
  for (const station of stations(kind)) {
    const { blocks } = station_of(station, kind)
    if (blocks && entries(station, out[String(station)], kind).length) for (const other of blocks) out[String(other)] = bare(other, kind)
  }
  const sole = new Set<string>()
  for (const station of stations(kind)) {
    const { fixture } = out[String(station)]
    if (!fixture_of(station, fixture, kind)?.sole) continue
    if (sole.has(fixture)) out[String(station)] = bare(station, kind)
    sole.add(fixture)
  }
  return out
}

export const PRESETS: Record<string, Loadout> = {
  gun: normalize({}),
  // Six Sidewinders, the tips' and a pair on each outboard station, as the
  // server's own Fox 2 fit (world/games/air/aircraft/fa18c/stations.go).
  fox2: normalize({
    1: { fixture: 'rail', stores: ['9m'] },
    2: { fixture: 'twin', stores: ['9m', '9m'] },
    8: { fixture: 'twin', stores: ['9m', '9m'] },
    9: { fixture: 'rail', stores: ['9m'] },
  }),
  // Ten AMRAAMs and no tank (#234): twins on both wing stations each side and
  // the cheeks. The server's beyond-visual-range bot flies the same fit
  // (world/games/air/stores.go bots_loadout).
  fox3: normalize({
    1: { fixture: 'rail', stores: ['9m'] },
    2: { fixture: 'twin', stores: ['120c', '120c'] },
    3: { fixture: 'twin', stores: ['120c', '120c'] },
    4: { fixture: 'rail', stores: ['120c'] },
    6: { fixture: 'rail', stores: ['120c'] },
    7: { fixture: 'twin', stores: ['120c', '120c'] },
    8: { fixture: 'twin', stores: ['120c', '120c'] },
    9: { fixture: 'rail', stores: ['9m'] },
  }),
  // Four 500 lb bombs with a Sidewinder on each wingtip to come home behind, for
  // a mission open to air-to-ground.
  strike: normalize({
    1: { fixture: 'rail', stores: ['9m'] },
    2: { fixture: 'pylon', stores: ['blu111'] },
    3: { fixture: 'pylon', stores: ['blu111'] },
    7: { fixture: 'pylon', stores: ['blu111'] },
    8: { fixture: 'pylon', stores: ['blu111'] },
    9: { fixture: 'rail', stores: ['9m'] },
  }),
  // Laser-guided bombs in pairs with the pod that finds their target on the
  // centreline, rockets in pairs outboard for what needs no laser, and a missile
  // on each cheek and wingtip.
  support: normalize({
    1: { fixture: 'rail', stores: ['9m'] },
    2: { fixture: 'bru33', stores: ['lau61', 'lau61'] },
    3: { fixture: 'bru33', stores: ['gbu12', 'gbu12'] },
    4: { fixture: 'rail', stores: ['120c'] },
    5: { fixture: 'litening', stores: [] },
    6: { fixture: 'rail', stores: ['120c'] },
    7: { fixture: 'bru33', stores: ['gbu12', 'gbu12'] },
    8: { fixture: 'bru33', stores: ['lau61', 'lau61'] },
    9: { fixture: 'rail', stores: ['9m'] },
  }),
}

// SHOWCASE hangs each kind of store the jet carries, for the model viewer: a
// twin with an AIM-9M on its LAU-7 and an AIM-120C on its LAU-127, a LAU-115
// with its own AIM-120C and another with an AIM-9M on its LAU-7, both cheeks'
// LAU-116s (one empty), a wing tank and the centreline tank on their pylons.
export const SHOWCASE: Loadout = normalize({
  1: { fixture: 'rail', stores: ['9m'] },
  2: { fixture: 'twin', stores: ['9m', '120c'] },
  3: { fixture: 'pylon', stores: ['120c'] },
  4: { fixture: 'rail', stores: ['120c'] },
  5: { fixture: 'pylon', stores: ['tank'] },
  6: { fixture: 'rail', stores: [''] },
  7: { fixture: 'pylon', stores: ['tank'] },
  8: { fixture: 'rail', stores: ['9m'] },
  9: { fixture: 'rail', stores: ['9m'] },
})

// FITS are a developer's loadouts beyond the presets (#17): three tanks, a
// starboard-only tank (the port/starboard sign check), the ten-round AMRAAM
// twin fit, and the JDAMs on the wing pylons, GBU-38s
// outboard and GBU-32s inboard, pairs on BRU-33 racks, BLU-111s outboard and
// GBU-12s inboard, pairs of GBU-38s on BRU-55s, pairs of rocket pods outboard of BLU-111s, and the targeting
// pod on the left cheek and on the centreline, all flown only where
// air-to-ground is open (#20).
const FITS: Record<string, Loadout> = {
  tanks: normalize({
    1: { fixture: 'rail', stores: ['9m'] },
    3: { fixture: 'pylon', stores: ['tank'] },
    5: { fixture: 'pylon', stores: ['tank'] },
    7: { fixture: 'pylon', stores: ['tank'] },
    9: { fixture: 'rail', stores: ['9m'] },
  }),
  right: normalize({ 7: { fixture: 'pylon', stores: ['tank'] } }),
  spam: normalize({
    1: { fixture: 'rail', stores: ['9m'] },
    2: { fixture: 'twin', stores: ['120c', '120c'] },
    3: { fixture: 'twin', stores: ['120c', '120c'] },
    4: { fixture: 'rail', stores: ['120c'] },
    6: { fixture: 'rail', stores: ['120c'] },
    7: { fixture: 'twin', stores: ['120c', '120c'] },
    8: { fixture: 'twin', stores: ['120c', '120c'] },
    9: { fixture: 'rail', stores: ['9m'] },
  }),
  guided: normalize({
    1: { fixture: 'rail', stores: ['9m'] },
    2: { fixture: 'pylon', stores: ['gbu38'] },
    3: { fixture: 'pylon', stores: ['gbu32'] },
    7: { fixture: 'pylon', stores: ['gbu32'] },
    8: { fixture: 'pylon', stores: ['gbu38'] },
    9: { fixture: 'rail', stores: ['9m'] },
  }),
  pairs: normalize({
    1: { fixture: 'rail', stores: ['9m'] },
    2: { fixture: 'bru33', stores: ['blu111', 'blu111'] },
    3: { fixture: 'bru33', stores: ['gbu12', 'gbu12'] },
    7: { fixture: 'bru33', stores: ['gbu12', 'gbu12'] },
    8: { fixture: 'bru33', stores: ['blu111', 'blu111'] },
    9: { fixture: 'rail', stores: ['9m'] },
  }),
  smart: normalize({
    1: { fixture: 'rail', stores: ['9m'] },
    2: { fixture: 'bru55', stores: ['gbu38', 'gbu38'] },
    3: { fixture: 'bru55', stores: ['gbu38', 'gbu38'] },
    7: { fixture: 'bru55', stores: ['gbu38', 'gbu38'] },
    8: { fixture: 'bru55', stores: ['gbu38', 'gbu38'] },
    9: { fixture: 'rail', stores: ['9m'] },
  }),
  rockets: normalize({
    1: { fixture: 'rail', stores: ['9m'] },
    2: { fixture: 'bru33', stores: ['lau61', 'lau61'] },
    3: { fixture: 'pylon', stores: ['blu111'] },
    7: { fixture: 'pylon', stores: ['blu111'] },
    8: { fixture: 'bru33', stores: ['lau61', 'lau61'] },
    9: { fixture: 'rail', stores: ['9m'] },
  }),
  cheek: normalize({
    1: { fixture: 'rail', stores: ['9m'] },
    4: { fixture: 'litening', stores: [] },
    6: { fixture: 'rail', stores: ['120c'] },
    9: { fixture: 'rail', stores: ['9m'] },
  }),
  centreline: normalize({
    1: { fixture: 'rail', stores: ['9m'] },
    4: { fixture: 'rail', stores: ['120c'] },
    5: { fixture: 'litening', stores: [] },
    6: { fixture: 'rail', stores: ['120c'] },
    9: { fixture: 'rail', stores: ['9m'] },
  }),
}

// developer is the loadout a developer names with &stores=<name>, a preset or
// one of FITS, or null with Development features off and for any other name. Single
// player flies it as its own; a match's join asks for it, and the engine flies
// the join's request, so the jet flown is the one the server grants (#599).
export function developer(
  search: string = window.location.search,
  kind: string = STANDARD
): Loadout | null {
  if (!developing()) return null
  const name = new URLSearchParams(search).get('stores') ?? ''
  const own = (table: Record<string, Loadout>) =>
    Object.prototype.hasOwnProperty.call(table, name) ? table[name] : null
  const fit = own(setup(kind).presets) ?? own(PRESETS) ?? own(FITS)
  return fit ? normalize(fit, kind) : null
}

// The internal fuel each preset loads, in pounds (decided 2026-10-12): a
// round figure just above the most that leaves the fit at the weight the
// 7.5 g placard is written at, so the run-in to the merge burns it down to
// about the best. The Fox 3 fit flies full internal: its fight opens beyond
// visual range, where nobody pulls the placard for minutes; so do the Strike
// and close air support fits, which have their target to reach. The bandit takes
// the exact figure for its own fit from the server.
export const FUEL: Record<string, number> = {
  gun: 9000,
  fox2: 6500,
  fox3: 10800,
  strike: 10800,
  support: 10800,
}

// Setup is what the setup page starts an aircraft from: its presets, their fuel
// in pounds, what it holds full and what a recovery starts with. The F/A-18C's
// is written out above; another aircraft's presets are the fits its bot flies in
// each class of match, with those ROLES gives it in their place or beside them,
// on full internal fuel but where LOADS has a figure.
export interface Setup {
  presets: Record<string, Loadout>
  fuel: Record<string, number>
  full: number
  recovery: number
}
// falcon is either F-16C's load against the ground: three bombs on the rack under
// each wing's middle, a tank inboard of it and its four AMRAAMs outboard.
const falcon = (bomb: string): Loadout => ({
  1: { fixture: 'rail', stores: ['120c'] },
  2: { fixture: 'rail', stores: ['120c'] },
  3: { fixture: 'ter9a', stores: [bomb, bomb, bomb] },
  4: { fixture: 'pylon', stores: ['tank'] },
  6: { fixture: 'pylon', stores: ['tank'] },
  7: { fixture: 'ter9a', stores: [bomb, bomb, bomb] },
  8: { fixture: 'rail', stores: ['120c'] },
  9: { fixture: 'rail', stores: ['120c'] },
})
const SNIPER: Loadout = { 11: { fixture: 'sniper', stores: [] } }, CONFORMAL: Loadout = { 12: { fixture: 'conformal', stores: [] } }

// ROLES are another aircraft's own presets: strike, bombs that need no guidance;
// support, laser-guided ones with the pod that finds their target; ships, anti-ship
// missiles; and any its bot's fit does not suit.
const ROLES: Record<string, Record<string, Loadout>> = {
  a10c: {
    // its bot leaves the jammer pod off in a fight of heat-seekers
    fox2: {
      1: { fixture: 'alq184', stores: [] },
      11: { fixture: 'twin', stores: ['9m', '9m'] },
    },
    // three Mk 82s on the rack under each wing's root, a CBU-87 outboard of it and
    // a launcher of rockets outboard of that, between its jammer pod and its pair
    // of Sidewinders
    strike: {
      1: { fixture: 'alq184', stores: [] },
      2: { fixture: 'pylon', stores: ['lau131'] },
      3: { fixture: 'pylon', stores: ['cbu87'] },
      4: { fixture: 'ter9a', stores: ['mk82', 'mk82', 'mk82'] },
      8: { fixture: 'ter9a', stores: ['mk82', 'mk82', 'mk82'] },
      9: { fixture: 'pylon', stores: ['cbu87'] },
      10: { fixture: 'pylon', stores: ['lau131'] },
      11: { fixture: 'twin', stores: ['9m', '9m'] },
    },
    support: {
      1: { fixture: 'alq184', stores: [] },
      2: { fixture: 'pylon', stores: ['lau131'] },
      3: { fixture: 'pylon', stores: ['lau131'] },
      4: { fixture: 'ter9a', stores: ['gbu12', 'gbu12', 'gbu12'] },
      8: { fixture: 'ter9a', stores: ['gbu12', 'gbu12', 'gbu12'] },
      9: { fixture: 'pylon', stores: ['lau131'] },
      10: { fixture: 'litening', stores: [] },
      11: { fixture: 'twin', stores: ['9m', '9m'] },
    },
  },
  f16c52: { strike: falcon('mk82'), support: { ...falcon('gbu12'), ...SNIPER } },
  f16c52plus: { strike: { ...falcon('mk82'), ...CONFORMAL }, support: { ...falcon('gbu12'), ...SNIPER, ...CONFORMAL } },
  // its HAMMERs fall as plain bombs for now
  rafale: {
    strike: {
      1: { fixture: 'rail', stores: ['mica-infrared'] },
      3: { fixture: 'at730', stores: ['hammer', 'hammer', 'hammer'] },
      4: { fixture: 'pylon', stores: ['tank'] },
      5: { fixture: 'ejector', stores: ['meteor'] },
      10: { fixture: 'ejector', stores: ['meteor'] },
      11: { fixture: 'pylon', stores: ['tank'] },
      12: { fixture: 'at730', stores: ['hammer', 'hammer', 'hammer'] },
      14: { fixture: 'rail', stores: ['mica-infrared'] },
    },
  },
  j15t: {
    ships: {
      1: { fixture: 'rail', stores: ['pl10'] },
      2: { fixture: 'launcher', stores: ['pl10'] },
      3: { fixture: 'rack', stores: ['yj83k'] },
      4: { fixture: 'rack', stores: ['yj83k'] },
      5: { fixture: 'ejector', stores: ['pl15'] },
      6: { fixture: 'ejector', stores: ['pl15'] },
      7: { fixture: 'ejector', stores: ['pl15'] },
      8: { fixture: 'ejector', stores: ['pl15'] },
      9: { fixture: 'rack', stores: ['yj83k'] },
      10: { fixture: 'rack', stores: ['yj83k'] },
      11: { fixture: 'launcher', stores: ['pl10'] },
      12: { fixture: 'rail', stores: ['pl10'] },
    },
  },
  j35: {
    ships: {
      2: { fixture: 'rack', stores: ['yj83k'] },
      3: { fixture: 'rack', stores: ['yj83k'] },
      4: { fixture: 'bay', stores: ['pl15'] },
      5: { fixture: 'bay', stores: ['pl10'] },
      6: { fixture: 'bay', stores: ['pl15'] },
      7: { fixture: 'bay', stores: ['pl15'] },
      8: { fixture: 'bay', stores: ['pl10'] },
      9: { fixture: 'bay', stores: ['pl15'] },
      10: { fixture: 'rack', stores: ['yj83k'] },
      11: { fixture: 'rack', stores: ['yj83k'] },
    },
  },
}

// LOADS are the presets another aircraft loads less than full, in its own fuel
// unit: a round figure just above what its bot of that fight carries, which leaves
// it at the weight it pulls its most at (world/games/air/stores.go bots_fuel). An
// aircraft without one pulls the same at any weight, or is at it on full tanks.
const LOADS: Record<string, Record<string, number>> = {
  j15t: { gun: 6000, fox2: 5300 },
  j35: { fox2: 3200 },
  su57: { gun: 8000, fox2: 7800 },
}
const SETUP: Record<string, Setup> = { [STANDARD]: { presets: PRESETS, fuel: FUEL, full: 10800, recovery: 4500 } }
export function setup(kind: string = STANDARD): Setup {
  if (!known(kind)) return SETUP[STANDARD]
  return (SETUP[kind] ??= (() => {
    const { fits } = airframe(kind).stores, { most, step } = tank(kind), full = pounds(most, kind)
    const presets = { gun: fits.guns, fox2: fits.fox2, fox3: fits.open, ...ROLES[kind] }
    return {
      presets: Object.fromEntries(Object.entries(presets).map(([name, fit]) => [name, normalize(fit, kind)])),
      fuel: Object.fromEntries(Object.keys(presets).map((name) => [name, LOADS[kind]?.[name] ? pounds(LOADS[kind][name], kind) : full])),
      full,
      recovery: pounds(Math.round((most * 0.4) / step) * step, kind),
    }
  })())
}

// offers is whether an aircraft has a preset to offer that arms it with what it is
// named for: none for a gun where it has none, nor for missiles where the fit its
// bot flies in that fight holds none.
export function offers(name: string, kind: string = STANDARD): boolean {
  const preset = setup(kind).presets[name]
  if (!preset) return false
  if (name === 'gun') return airframe(kind).gun !== null
  if (name === 'fox2') return rounds(preset, kind).length > 0
  return name !== 'fox3' || amraams(preset, kind).length > 0
}

// bots is what a bot of an aircraft carries in a match of these weapons, as the
// server arms it (stores.Catalogue.Fit).
export function bots(weapons: string, kind: string = STANDARD): Loadout {
  const { fits } = airframe(kind).stores
  return normalize(fits[weapons] ?? fits.fox2, kind)
}

// standard is what a jet carries where nothing says otherwise: the server's grant
// to a join that asks for none, the F/A-18C's wingtip pair.
export function standard(kind: string = STANDARD): Loadout {
  return (STANDARDS[known(kind) ? kind : STANDARD] ??= normalize(airframe(kind).stores.standard, kind))
}
const STANDARDS: Record<string, Loadout> = {}

// request is the stores map a join carries (#17): the stations, with the fuel
// (#221) and the dispenser split (#233) riding in the same map rather than
// fields of their own - the world server passes it through verbatim, and air's
// normalizer walks stations 1..9 and ignores every other key, so neither needed
// a protocol change. A value left out takes the match's own.
export function request(
  loadout: Record<string, { fixture: string; stores: string[] }> | undefined,
  fuel?: number,
  chaff?: number | null
): Record<string, unknown> {
  return {
    ...(loadout ?? {}),
    ...(fuel ? { fuel } : {}),
    ...(typeof chaff === 'number' && Number.isFinite(chaff) ? { chaff } : {}), // none, null or garbage: the match's own load
  }
}

// migrate maps the retired boolean to its preset: armed configs become
// Fox 2, guns-only becomes Gun.
export function migrate(missiles: boolean): Loadout {
  return structuredClone(missiles ? PRESETS.fox2 : PRESETS.gun)
}

// FORMER is the F/A-18C's Fox 2 as it was saved until 2026-12-29: single
// Sidewinders on all four wing stations, the inboard two of which take none now.
const FORMER: Record<string, { fixture: string; stores: string[] }> = {
  1: { fixture: 'rail', stores: ['9m'] },
  2: { fixture: 'rail', stores: ['9m'] },
  3: { fixture: 'pylon', stores: ['9m'] },
  7: { fixture: 'pylon', stores: ['9m'] },
  8: { fixture: 'rail', stores: ['9m'] },
  9: { fixture: 'rail', stores: ['9m'] },
}

// updated is a saved loadout brought up to the present presets: one saved as the
// former Fox 2 is the Fox 2 of today, so it keeps its six rounds, and any other is
// as it was.
export function updated(raw: unknown, kind: string = STANDARD): unknown {
  if (kind !== STANDARD || !raw || typeof raw !== 'object') return raw
  const saved = raw as Record<string, { fixture?: unknown; stores?: unknown } | undefined>
  const same = stations(kind).every((station) => {
    const slot = saved[String(station)], was = FORMER[station]
    const held = Array.isArray(slot?.stores) ? slot.stores.filter(Boolean) : []
    return (slot?.fixture || '') === (was?.fixture ?? '') && held.join() === (was?.stores ?? []).join()
  })
  return same ? PRESETS.fox2 : raw
}

// matches reports which preset a loadout equals, or "" for a custom fill: the
// fit alone, which a launch start reads to seed the preset's fuel.
export function matches(loadout: Loadout, kind: string = STANDARD): string {
  for (const [name, preset] of Object.entries(setup(kind).presets)) {
    if (JSON.stringify(normalize(loadout, kind)) === JSON.stringify(preset))
      return name
  }
  return ''
}

// missiles_loaded: the derived predicate that replaced cfg.missiles — it
// feeds the trigger gate and the master at spawn. Heaters and the AMRAAM
// count alike (#27).
export function missiles_loaded(loadout: Loadout): boolean {
  return Object.values(loadout).some((slot) => slot?.stores?.some((id) => CLASS[id] === 'heater' || CLASS[id] === 'radar'))
}

// without empties the places holding stores of some classes and keeps the
// fixtures: an empty rail still weighs and drags.
function without(loadout: Loadout, classes: Class[], kind: string): Loadout {
  const out = normalize(loadout, kind)
  for (const slot of Object.values(out)) slot.stores = slot.stores.map((id) => (classes.includes(CLASS[id]) ? '' : id))
  return out
}

// strip removes every missile, for lobbies whose match rule forbids them, and
// hangs the pod a jet's gun comes in, on a jet that has one.
// The persisted choice is never written back — the clamp is spawn-level.
export function strip(loadout: Loadout, kind: string = STANDARD): Loadout {
  const out = without(loadout, ['heater', 'radar'], kind)
  for (const station of stations(kind)) {
    const pod = station_of(station, kind).fixtures.find((fixture) => fixture.gun)
    if (pod) out[String(station)] = { fixture: pod.name, stores: (pod.places ?? []).map(() => '') }
  }
  return out
}

// heaters removes the radar missiles and keeps everything else - the Fox 2
// class clamp.
export function heaters(loadout: Loadout, kind: string = STANDARD): Loadout {
  return without(loadout, ['radar'], kind)
}

// air removes the air-to-ground stores, and the fixtures that carry nothing
// else (the F/A-18C's outboard pylons): the clamp for a mission not open to
// air-to-ground.
export function air(loadout: Loadout, kind: string = STANDARD): Loadout {
  const out = without(loadout, ['ground'], kind)
  for (const station of stations(kind))
    if (fixture_of(station, out[String(station)].fixture, kind)?.ground) out[String(station)] = { fixture: '', stores: [] }
  return out
}

// granted is what the match actually lets this loadout fly, and it MIRRORS the
// server's grant (world/games/air/stores/stores.go Grant): guns -> strip, fox2 -> heaters,
// open -> untouched, and the air-to-ground stores only where the mission is
// open to them (ground). The persisted choice is never written back; the clamp
// is spawn-level, so one guns-only match cannot disarm it.
//
// Reading the weapons CLASS rather than the missiles boolean is what makes a
// Fox 2 match honest here: `missiles` is true for both fox2 and open, so the
// boolean left the client flying AMRAAMs the server had already stripped.
export function granted(loadout: Loadout, weapons: string, ground: boolean, kind: string = STANDARD): Loadout {
  const open = ground ? loadout : air(loadout, kind)
  if (weapons === 'guns') return strip(open, kind)
  if (weapons === 'fox2') return heaters(open, kind)
  return open
}

// permitted reports whether a fight of these weapons flies a loadout whole,
// taking nothing from it: what a loadout editor may offer in one (#358). ground:
// whether it is open to air-to-ground.
export function permitted(loadout: Loadout, weapons: string, kind: string = STANDARD, ground: boolean = true): boolean {
  const whole = normalize(loadout, kind)
  return JSON.stringify(normalize(granted(whole, weapons, ground, kind), kind)) === JSON.stringify(whole)
}

// fired lists a loadout's rounds of a class in the order they leave: ring by
// ring, a round from each of a ring's stations in turn, so a full expenditure
// stays balanced. Mirrors world/games/air/stores/stores.go Rounds.
function fired(loadout: Loadout, wanted: Class, kind: string): { station: number; name: string; store: string }[] {
  const { heaters, radars } = airframe(kind).stores
  const out: { station: number; name: string; store: string }[] = []
  for (const ring of wanted === 'radar' ? radars : heaters) {
    const queues = ring.map((station) => carried(station, loadout[String(station)] ?? { fixture: '', stores: [] }, kind).filter((e) => CLASS[e.store] === wanted))
    for (let round = 0; queues.some((q) => round < q.length); round++)
      ring.forEach((station, q) => {
        if (round < queues[q].length) out.push({ station, ...queues[q][round] })
      })
  }
  return out
}

// amraams lists the loadout's radar missiles in firing order: the F/A-18C's
// AIM-120s from the cheeks, then outboard rails, then inboard pylons,
// alternating port-first within each ring. The k-th launch takes amraams[k].
export function amraams(loadout: Loadout, kind: string = STANDARD): string[] {
  return fired(loadout, 'radar', kind).map((e) => e.name)
}

// eject reports whether a radar missile's entry leaves on an EJECTOR (the
// F/A-18C's cheek LAU-116 and the inboard pylon's LAU-115C punch the round
// down) rather than sliding off a rail (its LAU-127s: the wing rails and every
// twin point).
export function eject(loadout: Loadout, name: string, kind: string = STANDARD): boolean {
  return stations(kind).some((station) => {
    const slot = loadout[String(station)]
    return !!slot && !!fixture_of(station, slot.fixture, kind)?.ejector && carried(station, slot, kind).some((e) => e.name === name)
  })
}

// throws reports whether a station lets anything go in a jettison: a fixed one
// (the F/A-18C's wingtips) never does.
export function throws(station: number, kind: string = STANDARD): boolean {
  const held = station_of(station, kind)
  return !!held && !held.fixed
}

// tanked is the stations a loadout hangs a fuel tank on, which the key that drops the tanks clears.
export function tanked(loadout: Loadout, kind: string = STANDARD): number[] {
  return stations(kind).filter((station) => throws(station, kind) && !!loadout[String(station)]?.stores?.some((id) => CLASS[id] === 'fuel'))
}

// jettison returns a new loadout with a station's departure applied: 'stores'
// empties the mounts and the fixture stays, 'rack' clears the fixture with
// everything on it (the real RACK/LCHR position — rail missiles leave only
// this way, the rail has no ejector), down to the pylon where it hangs on one
// that stays, as all the F/A-18C's do. A jammed rack keeps its stores and goes with them. Mirrors
// world/games/air/stores/stores.go Jettison, and
// world/games/air/stores.go for the jam.
export function jettison(
  loadout: Loadout,
  station: number,
  what: 'stores' | 'rack',
  kind: string = STANDARD
): Loadout {
  const out = normalize(loadout, kind)
  if (!throws(station, kind)) return out
  const slot = out[String(station)]
  if (slot.jammed && what === 'stores') return out
  delete slot.jammed
  const fixture = fixture_of(station, slot.fixture, kind), whole = !!fixture?.whole && slot.stores.some(Boolean) // an F-16 wing tank's pylon goes with it either way
  slot.stores = slot.stores.map(() => '')
  if (what === 'rack' || whole) slot.fixture = fixture?.leaves ?? ''
  return normalize(out, kind) // a cleared fixture exposes zero points — keep the shape legal
}

// jammed returns a loadout with the racks some stations carry marked jammed, the
// same one when that changes nothing.
export function jammed(loadout: Loadout, numbers: readonly number[], kind: string = STANDARD): Loadout {
  const out = normalize(loadout, kind), fresh = numbers.filter((station) => out[String(station)] && !out[String(station)].jammed)
  for (const station of fresh) out[String(station)].jammed = true
  return fresh.length ? out : loadout
}

// shear returns a loadout less all that some stations carry, fixed ones too, each
// left bare: what goes with the outer half of a wing that breaks off. Mirrors
// world/games/air/stores Shear.
export function shear(loadout: Loadout, numbers: readonly number[], kind: string = STANDARD): Loadout {
  return normalize(Object.fromEntries(Object.entries(loadout).filter(([key]) => !numbers.includes(Number(key)))), kind)
}

// LIMITS carries each store's carriage envelope, keyed by catalog entry name,
// from NATOPS figure 4-4 (A1-F18AC-NFM-000): wing tanks 635 KCAS / Mach 1.6,
// the centreline tank Mach 1.8 with no KCAS figure. Missiles, rails and pylons
// are limit-basic-aircraft and get no entry. RELEASE is the same figure's
// clean-jettison window, which every aircraft takes until its own is known.
export const LIMITS: Record<string, { knots?: number; mach?: number }> = {
  tank3: { knots: 635, mach: 1.6 },
  tank7: { knots: 635, mach: 1.6 },
  tank5: { mach: 1.8 },
}
export const RELEASE = { knots: 575, mach: 0.95, low: 1.0, high: 2.0 }
const CARRIAGE: Record<string, typeof LIMITS> = { [STANDARD]: LIMITS }
// limits is an aircraft's own, none for one whose are not known.
export function limits(kind: string = STANDARD): typeof LIMITS {
  return known(kind) ? (CARRIAGE[kind] ?? {}) : LIMITS
}

// rounds lists the infrared missiles' entries in firing order: the F/A-18C's SMS
// priority, wingtips first, alternating to the opposite station at each level
// before stepping inboard, starboard tip seeding. Twins fire outer before
// inner; the k-th launch takes rounds[k].
export function rounds(loadout: Loadout, kind: string = STANDARD): { station: number; name: string }[] {
  return fired(loadout, 'heater', kind).map(({ station, name }) => ({ station, name }))
}

// missile is how a round is written, by the entry it left from: where that is not
// known, as the first of its class the loadout carries.
export function missile(loadout: Loadout, wanted: Guidance, entry?: string, kind: string = STANDARD): { name: string; label: string } {
  return called(designation(loadout, wanted, entry, kind), wanted)
}

// designation is a round's store id, by the entry it left from: where that is not
// known, the first of its class the loadout carries, undefined with none.
export function designation(loadout: Loadout, wanted: Guidance, entry?: string, kind: string = STANDARD): string | undefined {
  const all = fired(loadout, wanted, kind)
  return (all.find((e) => e.name === entry) ?? all[0])?.store
}

// Magazine is one kind of missile a loadout carries: how it is written, how many
// of it are still aboard, and whether the next round to leave is one.
export interface Magazine {
  name: string
  label: string
  count: number
  next: boolean
}

// usual is an aircraft's own missile of a class: its standard loadout's, or with
// none there the first its stations take (the F-35's standard is radar missiles
// alone, and its outer pylons take the AIM-9X).
function usual(wanted: Guidance, kind: string): string | undefined {
  return (
    fired(standard(kind), wanted, kind)[0]?.store ??
    stations(kind)
      .flatMap((station) => fixtures(station, kind).flatMap((fixture) => options(station, fixture, kind)))
      .find((id) => CLASS[id] === wanted)
  )
}

// magazine lists the kinds of missile a loadout carries of a class, by the order
// they leave in: list is that class's launch order (sequence) and left how many
// of it remain. One kind alone, or none, takes left itself, which a match's
// server keeps; with none, it goes by the aircraft's own missile. Remembered
// until any of them changes: the counters ask for it every frame.
const magazines = new WeakMap<string[], { loadout: Loadout; left: number; rows: Magazine[] }>()
export function magazine(loadout: Loadout, wanted: Guidance, list: string[], left = 0, kind: string = STANDARD): Magazine[] {
  const was = magazines.get(list)
  if (was && was.loadout === loadout && was.left === left) return was.rows
  const store = new Map(fired(loadout, wanted, kind).map((e) => [e.name, e.store]))
  const gone = departed(list, left)
  const rows: Magazine[] = []
  list.forEach((entry, at) => {
    const words = called(store.get(entry), wanted)
    let row = rows.find((each) => each.label === words.label)
    if (!row) rows.push((row = { ...words, count: 0, next: false }))
    if (at >= gone) row.count++
    if (at === Math.min(gone, list.length - 1)) row.next = true
  })
  if (!rows.length) rows.push({ ...called(usual(wanted, kind), wanted), count: 0, next: true })
  if (rows.length === 1) rows[0].count = Math.max(0, left | 0)
  magazines.set(list, { loadout, left, rows })
  return rows
}

// The setup presents each station as ONE dropdown of end states with the
// fixture derived underneath: players choose outcomes, never fixture
// vocabulary. A hidden entry renders only when it is the current value, keeping
// older slots representable.
export interface Outcome {
  id: string
  slot: Slot
  hidden?: boolean
}

// PODS names the pods a jet's gun comes in, by their fixtures.
export const PODS: Record<string, string> = { gpu8: 'GPU-8/A · 25mm', gpu9: 'GPU-9/A · 25mm' }

// FAMILIES orders a station's choices in the setup by kind, each under its
// own heading where a station mixes kinds: the empty station first, then the
// gun pods, the missiles, the air-to-ground stores, the targeting pod and the fuel tanks,
// and last the rarely wanted empty pylons ('other'). Equipment, a fixture of use by itself,
// comes after the stores.
export const FAMILIES = ['', 'guns', 'missiles', 'bombs', 'pods', 'tanks', 'equipment', 'other']

// EQUIPMENT names the fixtures that are of use with no store on them, by their outcomes.
export const EQUIPMENT = ['sling:']

// JAMMERS names the pods a jet's jammer comes in, by their fixtures.
export const JAMMERS: Record<string, string> = { alq184: 'ALQ-184' }

// podded is the name of the gun pod an outcome hangs, undefined for any other.
export function podded(id: string): string | undefined {
  const fixture = id.split(':', 1)[0]
  return Object.prototype.hasOwnProperty.call(PODS, fixture) ? PODS[fixture] : undefined
}

// family is the kind of store an outcome hangs: '' for an empty station,
// 'other' for an empty pylon or twin launcher.
export function family(id: string): string {
  if (id === '') return ''
  if (podded(id)) return 'guns'
  if (id.split(':', 1)[0] === 'litening') return 'pods'
  if (EQUIPMENT.includes(id)) return 'equipment'
  if (id === 'pylon' || id === 'twin0' || id.endsWith(':')) return 'other'
  const wanted = CLASS[id.slice(id.indexOf(':') + 1).split(/[+@]/)[0]]
  if (wanted === 'ground') return 'bombs'
  if (wanted === 'fuel') return 'tanks'
  return 'missiles'
}

// TWINS are the F/A-18C's canted twin racks, which hang from a pylon's
// BRU-32: the BRU-33, and the BRU-55, which takes the GBU-38.
export const TWINS = ['bru33', 'bru55']

// bombs are the air-to-ground choices of a wing station or the centreline: each
// store alone, on the pylon's own BRU-32 where that hangs it and else on a twin
// rack or its own launcher (lau117, a Maverick's, and lau118, a HARM's), and then
// its pair on the twin rack that takes it. They are hidden but where air-to-ground is open (ground), so a loadout that
// carries one still reads as its outcome, as does every other mix a twin rack can
// be left with and the launcher empty, always hidden.
function bombs(station: number, ground: boolean): Outcome[] {
  const racked = hung(station, ground, STANDARD).filter((o) => ['lau117', 'lau118'].includes(o.slot.fixture) || TWINS.includes(o.slot.fixture))
  const single = options(station, 'pylon')
  const offered = Object.keys(ORDNANCE).flatMap((id): Outcome[] => {
    const alone = racked.filter((o) => !single.includes(id) && o.slot.stores[0] === id && !o.slot.stores[1])
    const pair = racked.filter((o) => o.slot.stores.length > 1 && o.slot.stores.every((store) => store === id))
    return [...(single.includes(id) ? [{ id, slot: { fixture: 'pylon', stores: [id] } }] : alone), ...pair]
  })
  const shown = new Set(offered.map((o) => o.id))
  return [
    ...offered.map(({ id, slot }) => ({ id, slot, ...(ground ? {} : { hidden: true }) })),
    ...racked.filter((o) => !shown.has(o.id)).map((o) => ({ ...o, hidden: true })),
  ]
}

// hung are the outcomes of a station of an aircraft without its own table
// (CHOICES): each of its fixtures empty, with every place holding the same
// store, and in every other mix, which is hidden but where it is what a loadout
// carries, as an air-to-ground fixture is empty, and a targeting pod where
// air-to-ground is not open. An id is '' for the station as it stands empty, else
// the fixture, a colon and the stores it holds.
function hung(station: number, ground: boolean, kind: string): Outcome[] {
  return (station_of(station, kind)?.fixtures ?? []).flatMap((fixture, at) => {
    let mixes: string[][] = [[]]
    fixture.places?.forEach((_, place) => {
      mixes = mixes.flatMap((mix) => options(station, fixture.name, kind, place).map((id) => [...mix, id]))
    })
    if (fixture.alike) mixes = mixes.filter((mix) => new Set(mix.filter(Boolean)).size < 2)
    return mixes.map((stores) => {
      const same = stores.every((id) => id === stores[0])
      const hidden = !same || (fixture.ground && (fixture.sole ? !ground : !stores.some(Boolean))) || (!ground && stores.some((id) => CLASS[id] === 'ground'))
      const held = stores.filter(Boolean).join('+') + (same ? '' : `@${stores.map((id) => (id ? 1 : 0)).join('')}`) // which places hold them, where not all do or not the same
      return { id: at === 0 && !held ? '' : `${fixture.name}:${held}`, slot: { fixture: fixture.name, stores }, ...(hidden ? { hidden: true } : {}) }
    })
  })
}

// CHOICES are the aircraft whose outcomes are written out, in an order and under
// ids of their own.
const CHOICES: Record<string, (station: number, ground: boolean) => Outcome[]> = { [STANDARD]: hornet }
export function outcomes(station: number, ground = false, kind: string = STANDARD): Outcome[] {
  return known(kind) && !CHOICES[kind] ? hung(station, ground, kind) : (CHOICES[kind] ?? hornet)(station, ground)
}

function hornet(station: number, ground: boolean): Outcome[] {
  const litening: Outcome = { id: 'litening', slot: { fixture: 'litening', stores: [] }, ...(ground ? {} : { hidden: true }) } // the targeting pod, offered as the bombs are
  if (station === 1 || station === 9) {
    return [
      { id: '', slot: { fixture: 'rail', stores: [''] } },
      { id: '9m', slot: { fixture: 'rail', stores: ['9m'] } },
    ]
  }
  if (station === 2 || station === 8) {
    return [
      { id: '', slot: { fixture: '', stores: [] } },
      { id: '9m', slot: { fixture: 'rail', stores: ['9m'] } },
      { id: '9m2', slot: { fixture: 'twin', stores: ['9m', '9m'] } },
      { id: '120c', slot: { fixture: 'rail', stores: ['120c'] } },
      { id: '120c2', slot: { fixture: 'twin', stores: ['120c', '120c'] } },
      { id: 'pylon', slot: { fixture: 'rail', stores: [''] } },
      {
        id: 'twin1',
        slot: { fixture: 'twin', stores: ['9m', ''] },
        hidden: true,
      },
      {
        id: 'twin1b',
        slot: { fixture: 'twin', stores: ['', '9m'] },
        hidden: true,
      },
      {
        id: '120c1',
        slot: { fixture: 'twin', stores: ['120c', ''] },
        hidden: true,
      },
      {
        id: '120c1b',
        slot: { fixture: 'twin', stores: ['', '120c'] },
        hidden: true,
      },
      {
        id: 'mixed',
        slot: { fixture: 'twin', stores: ['9m', '120c'] },
        hidden: true,
      },
      {
        id: 'mixedb',
        slot: { fixture: 'twin', stores: ['120c', '9m'] },
        hidden: true,
      },
      {
        id: 'twin0',
        slot: { fixture: 'twin', stores: ['', ''] },
      },
      ...bombs(station, ground),
    ]
  }
  if (station === 4 || station === 6) {
    return [
      { id: '', slot: { fixture: '', stores: [] } },
      { id: '120c', slot: { fixture: 'rail', stores: ['120c'] } },
      ...(station === 4 ? [litening] : []),
    ]
  }
  if (station === 3 || station === 7) {
    return [
      { id: '', slot: { fixture: '', stores: [] } },
      { id: 'tank', slot: { fixture: 'pylon', stores: ['tank'] } },
      { id: '120c', slot: { fixture: 'pylon', stores: ['120c'] } },
      { id: '120c2', slot: { fixture: 'twin', stores: ['120c', '120c'] } },
      { id: 'pylon', slot: { fixture: 'pylon', stores: [''] } },
      {
        id: '120c1',
        slot: { fixture: 'twin', stores: ['120c', ''] },
        hidden: true,
      },
      {
        id: '120c1b',
        slot: { fixture: 'twin', stores: ['', '120c'] },
        hidden: true,
      },
      {
        id: 'twin0',
        slot: { fixture: 'twin', stores: ['', ''] },
      },
      ...bombs(station, ground),
    ]
  }
  if (station === 5) {
    return [
      { id: '', slot: { fixture: '', stores: [] } },
      { id: 'tank', slot: { fixture: 'pylon', stores: ['tank'] } },
      { id: 'pylon', slot: { fixture: 'pylon', stores: [''] } },
      litening,
      ...bombs(station, ground),
    ]
  }
  return [{ id: '', slot: { fixture: '', stores: [] } }]
}

// outcome names the entry a station's slot currently matches ('' = the
// station's empty state; every normalized slot matches something).
export function outcome(station: number, slot: Slot, kind: string = STANDARD): string {
  const key = JSON.stringify(slot)
  for (const entry of outcomes(station, false, kind)) {
    if (JSON.stringify(entry.slot) === key) return entry.id
  }
  return ''
}

// Catalog access: the caller reads the core's raw catalog (flight_catalog)
// and resolve() adds the name -> entry index map for mask and weight
// arithmetic.
export interface Catalog {
  aircraft: string // whose catalogue it is: the loadouts read against it are of that aircraft
  stores: Fitment[]
  points: number // the core's point count: a fitting's length
  default: string[] // the bare jet's entries
  internal: number
  empty: number
  index: Map<string, number>
}

export function resolve(raw: {
  stores: Fitment[]
  points: number
  default: string[]
  internal: number
  empty: number
}, kind: string = STANDARD): Catalog {
  const index = new Map<string, number>()
  raw.stores.forEach((entry, i) => index.set(entry.name, i))
  return { ...raw, aircraft: kind, index }
}

// Firing is a jet's launch order: its heaters and its AMRAAMs in the SMS
// priority order its loadout gives (rounds(), amraams()), with a round burning
// on the rail moved to the head of the rounds still carried, so the next press
// of the trigger fires it off. The rounds already fired are the first ones of
// each list. Mirrors world/games/air/stores.go firing.
export interface Firing {
  heaters: string[]
  amraams: string[]
}

// order is a loadout's launch order before anything has burned.
export function order(loadout: Loadout, kind: string = STANDARD): Firing {
  return {
    heaters: rounds(loadout, kind).map((r) => r.name),
    amraams: amraams(loadout, kind),
  }
}

// promote moves name to index fired in list - the head of the rounds still to
// fire - when it is still carried, and returns the list unchanged otherwise.
export function promote(list: string[], fired: number, name: string): string[] {
  const at = list.lastIndexOf(name)
  if (at < 0 || at < fired) return list
  return [
    ...list.slice(0, fired),
    name,
    ...list.slice(fired, at),
    ...list.slice(at + 1),
  ]
}

// kept is a launch order after a jettison: the same sequence, a burning
// round's promotion included, less the rounds that went with their stations.
// A loadout carrying a round the sequence never held is a new grant, not a
// jettison, and starts its own order.
export function kept(sequence: Firing, loadout: Loadout, kind: string = STANDARD): Firing {
  const carried = order(loadout, kind)
  const heaters = new Set(carried.heaters)
  const amraam = new Set(carried.amraams)
  const held = new Set([...sequence.heaters, ...sequence.amraams])
  if ([...heaters, ...amraam].some((name) => !held.has(name))) return carried
  return {
    heaters: sequence.heaters.filter((name) => heaters.has(name)),
    amraams: sequence.amraams.filter((name) => amraam.has(name)),
  }
}

// Rails is the part of a jet's state its launch order reads: the aircraft it is
// (none: the standard one), the loadout, the
// heaters and AMRAAMs still carried (no count: all of them), the order itself
// and the rounds whose motors burn on the rails.
export interface Rails {
  aircraft?: string
  loadout?: Loadout
  msl?: number
  amraam?: number
  order?: Firing
  cooking?: Set<string>
}

// revision counts every change to any jet's launch order: the attach masks
// memoise on it.
let revision = 0
export function revised(): number {
  return revision
}

// sequence is a jet's launch order, seeded from its loadout the first time a
// life asks for it: the rails empty, the masks clear and the next round leaves
// in this order.
export function sequence(st: Rails): Firing {
  if (!st.order) {
    st.order = order(st.loadout ?? {}, st.aircraft)
    revision++
  }
  return st.order
}

// rearm starts a fresh life's launch order: the loadout's own, nothing burning.
export function rearm(st: Rails): void {
  st.order = undefined
  st.cooking = new Set()
  revision++
}

// departed counts the rounds of a launch order already away, with `left`
// still carried.
export function departed(list: string[], left?: number): number {
  return Math.max(0, list.length - Math.max(0, (left ?? list.length) | 0))
}

// laden is what the stores a jet still carries add to its radar signature, m²:
// its loadout's entries less the rounds away, remembered until any of them
// changes. Nothing on an aircraft whose signature counts its stores already.
const burdens = new WeakMap<Rails, { loadout?: Loadout; order: Firing; msl?: number; amraam?: number; value: number }>()
export function laden(st: Rails): number {
  const echoes = airframe(st.aircraft).echoes
  if (!Object.keys(echoes).length) return 0
  const order = sequence(st)
  const was = burdens.get(st)
  if (was && was.loadout === st.loadout && was.order === order && was.msl === st.msl && was.amraam === st.amraam) return was.value
  const away = new Set([
    ...order.heaters.slice(0, departed(order.heaters, st.msl)),
    ...order.amraams.slice(0, departed(order.amraams, st.amraam)),
  ])
  let value = 0
  for (const [station, slot] of Object.entries(st.loadout ?? {}))
    for (const name of entries(Number(station), slot, st.aircraft)) if (!away.has(name)) value += echoes[name] ?? 0
  burdens.set(st, { loadout: st.loadout, order, msl: st.msl, amraam: st.amraam, value })
  return value
}

// ignite moves a round whose motor has caught fire on the rail to the head of
// the rounds still carried, as the server's and the battle core's copies do,
// so the trigger fires it off next, and marks it burning.
export function ignite(st: Rails, name: string): void {
  const s = sequence(st)
  const heaters = promote(s.heaters, departed(s.heaters, st.msl), name)
  const amraams = promote(s.amraams, departed(s.amraams, st.amraam), name)
  if (heaters !== s.heaters || amraams !== s.amraams) {
    st.order = { heaters, amraams }
    revision++
  }
  ;(st.cooking ??= new Set()).add(name)
}

// adopt makes names the rounds burning on a jet's rails: each new one jumps
// the launch order.
export function adopt(st: Rails, names: string[]): void {
  for (const name of names) if (!st.cooking?.has(name)) ignite(st, name)
  st.cooking = new Set(names)
}

// renamed reads a round's entry name from a recording made before the
// catalogue split, which named a wingtip's round tipN and a single AIM-9 on a
// wing station 9mN, as today's (9mN, and 9mNa on its outboard LAU-7); any
// other name is today's already. A replay reads the Cooking channel through it.
export function renamed(name: string): string {
  const tip = /^tip([19])$/.exec(name)
  if (tip) return '9m' + tip[1]
  return /^9m[2378]$/.test(name) ? name + 'a' : name
}

// burning lists the rounds and pods burning on a jet that it still carries,
// forgetting any that have left: fired off, jettisoned or gone with the jet.
export function burning(st: Rails): string[] {
  if (!st.cooking?.size) return []
  const s = sequence(st)
  const live = new Set(Object.entries(st.loadout ?? {}).flatMap(([station, slot]) => entries(Number(station), slot, st.aircraft)))
  for (const name of s.heaters.slice(0, departed(s.heaters, st.msl))) live.delete(name)
  for (const name of s.amraams.slice(0, departed(s.amraams, st.amraam))) live.delete(name)
  for (const name of st.cooking) if (!live.has(name)) st.cooking.delete(name)
  return [...st.cooking]
}

// retain gives a jet that has jettisoned stations its launch order from
// before, less the rounds that went with them, and keeps its fires burning.
export function retain(
  st: Rails,
  before: Firing,
  cooking: Set<string> | undefined
): void {
  st.order = kept(before, st.loadout ?? {}, st.aircraft)
  st.cooking = cooking ?? new Set()
  revision++
}

// masked names the loadout's entries a mask carries: bit i the core's point
// i, as a float64 the way the battle core's masks cross.
export function masked(
  mask: number,
  loadout: Loadout,
  book: Catalog
): string[] {
  const out: string[] = []
  if (mask > 0)
    for (const station of stations(book.aircraft))
      for (const name of entries(
        station,
        loadout[String(station)] ?? { fixture: '', stores: [] },
        book.aircraft
      )) {
        const row = book.index.get(name)
        if (row !== undefined && Math.floor(mask / 2 ** book.stores[row].bit) % 2 === 1)
          out.push(name)
      }
  return out
}

// seized lists the stations whose racks a mask of the core's points names.
export function seized(mask: number, loadout: Loadout, book: Catalog): number[] {
  const names = masked(mask, loadout, book)
  return stations(book.aircraft).filter((station) => entries(station, loadout[String(station)] ?? { fixture: '', stores: [] }, book.aircraft).some((name) => names.includes(name)))
}

// fitting is the core's fitting for a loadout: by point, the store its entry
// puts there, -1 for none. An entry the catalog has no row for is left off,
// as mask() leaves it.
export function fitting(loadout: Loadout, book: Catalog): number[] {
  const out = new Array<number>(book.points).fill(-1)
  for (const station of stations(book.aircraft))
    for (const name of entries(
      station,
      loadout[String(station)] ?? { fixture: '', stores: [] },
      book.aircraft
    )) {
      const row = book.index.get(name)
      if (row !== undefined && out[book.stores[row].bit] < 0)
        out[book.stores[row].bit] = book.stores[row].kind
    }
  return out
}

// spent is how many of what it holds the dispenser on each of the core's points has
// let go, by point as fitting() is: what the core takes off its weight and fires the
// next one by.
export function spent(loadout: Loadout, book: Catalog): number[] {
  const out = new Array<number>(book.points).fill(0)
  for (const station of stations(book.aircraft)) {
    const slot = loadout[String(station)]
    slot?.spent?.forEach((count, place) => {
      const row = book.index.get(attached(fixture_of(station, slot.fixture, book.aircraft), place, slot.stores[place])?.[0] ?? '')
      if (count > 0 && row !== undefined) out[book.stores[row].bit] = count
    })
  }
  return out
}

// mask computes the core attach bitmask for a loadout with `fired` heaters
// and `expended` AMRAAMs already away, in the jet's launch order (the
// loadout's own order when none is given). Fixtures and tanks always attach;
// tips ride their catalog bits so the bare jet stays a subset.
export function mask(
  loadout: Loadout,
  fired: number,
  book: Catalog,
  expended = 0,
  sequence: Firing = order(loadout, book.aircraft)
): number {
  let bits = 0
  const spent = new Set(sequence.heaters.slice(0, Math.max(0, fired)))
  for (const name of sequence.amraams.slice(0, Math.max(0, expended)))
    spent.add(name)
  for (const station of stations(book.aircraft)) {
    for (const name of entries(
      station,
      loadout[String(station)] ?? { fixture: '', stores: [] },
      book.aircraft
    )) {
      if (spent.has(name)) continue
      const row = book.index.get(name)
      if (row !== undefined) bits += 2 ** book.stores[row].bit // NOT |=: JS bitwise is int32; f64 addition is exact here (a loadout names each point once, bits far below 2^53)
    }
  }
  return bits
}

// weight sums the loadout's hardware and full-tank fuel in kg — the setup's
// gross-weight line and the CHKLST page both build on it. Fired rounds and
// burned external fuel are the caller's concern (they pass fired > 0 or read
// the live external state instead).
export function weight(
  loadout: Loadout,
  book: Catalog
): { hardware: number; fuel: number } {
  let hardware = 0
  let fuel = 0
  for (const station of stations(book.aircraft)) {
    for (const name of entries(
      station,
      loadout[String(station)] ?? { fixture: '', stores: [] },
      book.aircraft
    )) {
      const bit = book.index.get(name)
      if (bit === undefined) continue
      hardware += book.stores[bit].mass
      fuel += book.stores[bit].fuel
    }
  }
  return { hardware, fuel }
}

// asymmetry sums the loadout's lateral moment in kg·m, signed port-negative,
// tanks full like weight(). NATOPS 4.1.5 states its limits in ft·lb — the
// display converts (kg·m × 7.233).
export function asymmetry(loadout: Loadout, book: Catalog): number {
  let moment = 0
  for (const station of stations(book.aircraft)) {
    for (const name of entries(
      station,
      loadout[String(station)] ?? { fixture: '', stores: [] },
      book.aircraft
    )) {
      const bit = book.index.get(name)
      if (bit === undefined) continue
      moment +=
        (book.stores[bit].mass + book.stores[bit].fuel) *
        (book.stores[bit].lateral ?? 0)
    }
  }
  return moment
}
