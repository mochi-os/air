// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The loadout model (#17): per-station fixtures and stores over the flight
// core's fitment catalog. Stations run 1..9, port tip to starboard tip (NATOPS
// numbering); a station holds one FIXTURE exposing one or two POINTS. Structure
// lives here, every number comes from the core's catalog at runtime so the two
// cannot drift.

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

// One station's configuration. fixture: "" none | "rail" single launcher
// | "twin" dual adapter | "pylon" wet pylon. stores: one id per point,
// "" empty | "9m" AIM-9 | "120c" AIM-120C | "tank" 330 gal external tank |
// an air-to-ground store (ORDNANCE).
export interface Slot {
  fixture: string
  stores: string[]
}

// Loadout maps station number (as a string key — the shape JSON persistence
// and the wire carry) to its slot. normalize() guarantees all nine stations.
export type Loadout = Record<string, Slot>

// Which fixtures each station accepts. Tips carry the integral LAU-7 and are
// not removable, so the setup offers no fixture choice there. Cheeks 4/6 take
// the LAU-116 ejector ('rail' here, with no visual piece); inboard pylons 3/7
// also take the twin. The outboard stations' pylon alone, with its BRU-32,
// carries air-to-ground stores only (air).
const STATIONS: Record<number, { fixtures: string[]; locked?: boolean }> = {
  1: { fixtures: ['rail'], locked: true },
  2: { fixtures: ['', 'rail', 'twin', 'pylon'] },
  3: { fixtures: ['', 'pylon', 'twin'] },
  4: { fixtures: ['', 'rail'] },
  5: { fixtures: ['', 'pylon'] },
  6: { fixtures: ['', 'rail'] },
  7: { fixtures: ['', 'pylon', 'twin'] },
  8: { fixtures: ['', 'rail', 'twin', 'pylon'] },
  9: { fixtures: ['rail'], locked: true },
}

// fixtures lists the fixtures a station accepts, as normalize allows them.
export function fixtures(station: number): string[] {
  return [...(STATIONS[station]?.fixtures ?? [])]
}

// points is how many store points a fixture exposes.
export function points(fixture: string): number {
  if (fixture === 'twin') return 2
  return fixture ? 1 : 0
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
// air-to-ground grants them (granted). Mirrors world/games/air/stores.go
// stores_ground. Its diameter in metres closes the BRU-32's sway braces onto
// it (hang.ts braced): the flight catalogue's (world/games/air/aircraft/fa18c
// fa18c.go), a Mk 82's 10.75 in, which NAVEDTRA 14313 fig 1-14 gives to the
// inch as 11, a Mk 83's 14.0 in, and the BLU-117's coated 18.3 in.
// name and pounds are its setup label, the designation and its weight class:
// `BLU-111 · 500lb`, with `high drag` before the weight of one whose tail can
// retard it and its guidance after the weight of a guided one, `GBU-38 ·
// 500lb GPS`, `GBU-12 · 500lb laser`, `GBU-54 ·
// 500lb laser and GPS` (MissionSetup.tsx label).
export const ORDNANCE: Record<string, { mnemonic: string; retard: boolean; charge: number; diameter: number; name: string; pounds: number; guidance?: 'gps' | 'laser' | 'dual' }> = {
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
}

// options lists the store ids one point accepts, always including empty. The
// cheeks are radar-missile positions (AIM-120C only), the centreline never
// carries a missile, and every rail or twin point is a LAU-127 carrying both
// families. A bomb hangs singly on a wing pylon's BRU-32, stations 2, 3, 7
// and 8 (the DCS F/A-18C guide's stations for each air-to-ground store).
export function options(station: number, fixture: string): string[] {
  if (station === 1 || station === 9) return ['', '9m']
  if (station === 4 || station === 6)
    return fixture === 'rail' ? ['', '120c'] : ['']
  if (fixture === 'rail' || fixture === 'twin') return ['', '9m', '120c']
  if (fixture === 'pylon') {
    const bombs = Object.keys(ORDNANCE)
    if (station === 2 || station === 8) return ['', ...bombs]
    return station === 5 ? ['', 'tank'] : ['', 'tank', '9m', '120c', ...bombs]
  }
  return ['']
}

// entries names the catalog entries a station's slot attaches, each a store
// on a point: the fixture hardware (tips: none — the integral rail lives in
// the empty weight), then one entry per occupied point. Twin points map outer
// first ("a"), matching the firing order. A single AIM-9 on a wing pylon
// rides the outboard LAU-7 and leaves the empty one on its inboard shoulder
// (the LAU-115C/A carries its side launchers in pairs). The cheeks' rail is
// the LAU-116 ejector and the centreline's pylon the SUU-62. Mirrors
// world/games/air/stores.go stores_entries.
export function entries(station: number, slot: Slot): string[] {
  const out: string[] = []
  if (station === 1 || station === 9) return carried(station, slot).map((e) => e.name)
  if (!slot.fixture) return out
  if (slot.fixture === 'rail' && (station === 4 || station === 6))
    out.push('ejector' + station)
  else if (slot.fixture === 'pylon' && station === 5)
    out.push('centreline' + station)
  else out.push(slot.fixture + station)
  for (const e of carried(station, slot)) out.push(e.name)
  if (slot.fixture !== 'twin' && single(station, slot)) out.push('shoulder' + station + 'b')
  return out
}

// single: a lone AIM-9 on a wing station, which rides the outboard LAU-7
// with the inboard shoulder left empty
function single(station: number, slot: Slot): boolean {
  return slot.stores[0] === '9m' && station !== 4 && station !== 5 && station !== 6
}

// carried lists the stores a station's slot carries, each with the entry
// entries() names for it: the store's own id, not a prefix of the entry's
// name, is what tells one weapon's entries from another's (a store whose id
// begins another's, or the empty id, would otherwise take both).
export function carried(station: number, slot: Slot): { name: string; store: string }[] {
  if (station === 1 || station === 9) return slot.stores[0] === '9m' ? [{ name: '9m' + station, store: '9m' }] : []
  if (!slot.fixture) return []
  if (slot.fixture === 'twin') {
    const out: { name: string; store: string }[] = []
    if (slot.stores[0]) out.push({ name: slot.stores[0] + station + 'a', store: slot.stores[0] })
    if (slot.stores[1]) out.push({ name: slot.stores[1] + station + 'b', store: slot.stores[1] })
    return out
  }
  if (single(station, slot)) return [{ name: '9m' + station + 'a', store: '9m' }]
  return slot.stores[0] ? [{ name: slot.stores[0] + station, store: slot.stores[0] }] : [] // any other occupied single point: 120c2, 120c4, tank3...
}

// hardware reports whether an entry is a station's fixture: its rail,
// twin, pylon, the cheeks' ejector or the centreline's pylon.
export function hardware(name: string): boolean {
  return /^(rail|twin|pylon|ejector|centreline)\d$/.test(name)
}

// normalize coerces arbitrary persisted or wire data into a legal loadout:
// all nine stations present, unknown fixtures and stores dropped, point
// counts matched to the fixture, tips locked to their rail.
export function normalize(raw: unknown): Loadout {
  const source = (raw && typeof raw === 'object' ? raw : {}) as Record<
    string,
    unknown
  >
  const out: Loadout = {}
  for (let station = 1; station <= 9; station++) {
    const entry = (source[String(station)] ?? {}) as {
      fixture?: unknown
      stores?: unknown
    }
    const allowed = STATIONS[station].fixtures
    let fixture =
      typeof entry.fixture === 'string' && allowed.includes(entry.fixture)
        ? entry.fixture
        : allowed[0]
    if (STATIONS[station].locked) fixture = allowed[0]
    const wanted = Array.isArray(entry.stores) ? entry.stores : []
    const stores: string[] = []
    for (let p = 0; p < points(fixture); p++) {
      const id = typeof wanted[p] === 'string' ? (wanted[p] as string) : ''
      stores.push(options(station, fixture).includes(id) ? id : '')
    }
    out[String(station)] = { fixture, stores }
  }
  return out
}

export const PRESETS: Record<string, Loadout> = {
  gun: normalize({}),
  fox2: normalize({
    1: { fixture: 'rail', stores: ['9m'] },
    2: { fixture: 'rail', stores: ['9m'] },
    3: { fixture: 'pylon', stores: ['9m'] },
    7: { fixture: 'pylon', stores: ['9m'] },
    8: { fixture: 'rail', stores: ['9m'] },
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
// twin fit, the ten-heater fit (#27), four BLU-111s on the wing pylons, and the
// JDAMs there, GBU-38s outboard and GBU-32s inboard, both flown only where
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
  heat: normalize({
    1: { fixture: 'rail', stores: ['9m'] },
    2: { fixture: 'twin', stores: ['9m', '9m'] },
    3: { fixture: 'twin', stores: ['9m', '9m'] },
    7: { fixture: 'twin', stores: ['9m', '9m'] },
    8: { fixture: 'twin', stores: ['9m', '9m'] },
    9: { fixture: 'rail', stores: ['9m'] },
  }),
  strike: normalize({
    1: { fixture: 'rail', stores: ['9m'] },
    2: { fixture: 'pylon', stores: ['blu111'] },
    3: { fixture: 'pylon', stores: ['blu111'] },
    7: { fixture: 'pylon', stores: ['blu111'] },
    8: { fixture: 'pylon', stores: ['blu111'] },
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
}

// developer is the loadout a developer names with &stores=<name>, a preset or
// one of FITS, or null outside developer mode and for any other name. Single
// player flies it as its own; a match's join asks for it, and the engine flies
// the join's request, so the jet flown is the one the server grants (#599).
export function developer(
  search: string = window.location.search
): Loadout | null {
  const query = new URLSearchParams(search)
  if ((query.get('developer') ?? '').replace(/"/g, '') !== '1') return null
  const name = query.get('stores') ?? ''
  const own = (table: Record<string, Loadout>) =>
    Object.prototype.hasOwnProperty.call(table, name) ? table[name] : null
  const fit = own(PRESETS) ?? own(FITS)
  return fit ? normalize(fit) : null
}

// The internal fuel each preset loads, in pounds (decided 2026-10-12): a
// round figure just above the most that leaves the fit at the weight the
// 7.5 g placard is written at, so the run-in to the merge burns it down to
// about the best. The Fox 3 fit flies full internal: its fight opens beyond
// visual range, where nobody pulls the placard for minutes. The bandit takes
// the exact figure for its own fit from the server.
export const FUEL: Record<string, number> = {
  gun: 9000,
  fox2: 6500,
  fox3: 10800,
}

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

// matches reports which preset a loadout equals, or "" for a custom fill: the
// fit alone, which a launch start reads to seed the preset's fuel.
export function matches(loadout: Loadout): string {
  for (const [name, preset] of Object.entries(PRESETS)) {
    if (JSON.stringify(normalize(loadout)) === JSON.stringify(preset))
      return name
  }
  return ''
}

// missiles_loaded: the derived predicate that replaced cfg.missiles — it
// feeds the trigger gate, the bandit doctrine flag, and the joust rule.
// Any missile arms the fight: heaters and the AMRAAM alike (#27).
export function missiles_loaded(loadout: Loadout): boolean {
  for (let station = 1; station <= 9; station++) {
    const stores = loadout[String(station)]?.stores ?? []
    if (stores.includes('9m') || stores.includes('120c')) return true
  }
  return false
}

// strip removes every missile, for lobbies whose match rule forbids them.
// The persisted choice is never written back — the clamp is spawn-level.
export function strip(loadout: Loadout): Loadout {
  const out = normalize(loadout)
  for (let station = 1; station <= 9; station++) {
    const slot = out[String(station)]
    slot.stores = slot.stores.map((id) =>
      id === '9m' || id === '120c' ? '' : id
    )
  }
  return out
}

// heaters removes the radar missiles and keeps everything else - the Fox 2
// class clamp. Its pair is strip() above (guns only); both leave fixtures and
// tanks alone, because an empty rail still weighs and drags.
export function heaters(loadout: Loadout): Loadout {
  const out = normalize(loadout)
  for (let station = 1; station <= 9; station++) {
    const slot = out[String(station)]
    slot.stores = slot.stores.map((id) => (id === '120c' ? '' : id))
  }
  return out
}

// air removes the air-to-ground stores, and the outboard pylons that carry
// nothing else: the clamp for a mission not open to air-to-ground.
export function air(loadout: Loadout): Loadout {
  const out = normalize(loadout)
  for (let station = 1; station <= 9; station++) {
    const slot = out[String(station)]
    if (slot.fixture === 'pylon' && (station === 2 || station === 8)) {
      out[String(station)] = { fixture: '', stores: [] }
      continue
    }
    slot.stores = slot.stores.map((id) => (id in ORDNANCE ? '' : id))
  }
  return out
}

// granted is what the match actually lets this loadout fly, and it MIRRORS the
// server's grant (world/games/air/stores.go): guns -> strip, fox2 -> heaters,
// open -> untouched, and the air-to-ground stores only where the mission is
// open to them (ground). The persisted choice is never written back; the clamp
// is spawn-level, so one guns-only match cannot disarm it.
//
// Reading the weapons CLASS rather than the missiles boolean is what makes a
// Fox 2 match honest here: `missiles` is true for both fox2 and open, so the
// boolean left the client flying AMRAAMs the server had already stripped.
export function granted(loadout: Loadout, weapons: string, ground: boolean): Loadout {
  const open = ground ? loadout : air(loadout)
  if (weapons === 'guns') return strip(open)
  if (weapons === 'fox2') return heaters(open)
  return open
}

// amraams lists the loadout's AIM-120 entries in firing order - cheeks, then
// outboard rails, then inboard pylons, alternating port-first within each ring
// so a full expenditure stays balanced. The k-th launch takes amraams[k].
export function amraams(loadout: Loadout): string[] {
  const out: string[] = []
  const ring = (stations: number[]) => {
    const queues = stations.map((station) => {
      const slot = loadout[String(station)] ?? { fixture: '', stores: [] }
      const names: string[] = []
      if (slot.fixture === 'twin') {
        if (slot.stores[0] === '120c') names.push('120c' + station + 'a')
        if (slot.stores[1] === '120c') names.push('120c' + station + 'b')
      } else if (
        (slot.fixture === 'rail' || slot.fixture === 'pylon') &&
        slot.stores[0] === '120c'
      ) {
        names.push('120c' + station)
      }
      return names
    })
    for (let round = 0; queues.some((q) => round < q.length); round++) {
      for (const q of queues) {
        if (round < q.length) out.push(q[round])
      }
    }
  }
  ring([4, 6])
  ring([2, 8])
  ring([3, 7])
  return out
}

// eject reports whether an AMRAAM entry leaves on an EJECTOR (the cheek LAU-116
// and the inboard pylon's LAU-115C punch the round down) rather than sliding
// off a LAU-127 rail: the wing rails and every twin point are rails.
export function eject(loadout: Loadout, name: string): boolean {
  const station = parseInt(name.slice(4), 10)
  const slot = loadout[String(station)]
  if (!slot || slot.fixture === 'twin') return false
  return station === 3 || station === 4 || station === 6 || station === 7
}

// jettison returns a new loadout with a station's departure applied: 'stores'
// empties the mounts and the fixture stays, 'rack' clears the fixture with
// everything on it (the real RACK/LCHR position — rail missiles leave only
// this way, the rail has no ejector). Wingtips (1/9) never jettison.
export function jettison(
  loadout: Loadout,
  station: number,
  what: 'stores' | 'rack'
): Loadout {
  const out = normalize(loadout)
  if (station < 2 || station > 8) return out
  const slot = out[String(station)]
  slot.stores = slot.stores.map(() => '')
  if (what === 'rack') slot.fixture = ''
  return normalize(out) // a cleared fixture exposes zero points — keep the shape legal
}

// LIMITS carries each store's carriage envelope, keyed by catalog entry name,
// from NATOPS figure 4-4 (A1-F18AC-NFM-000): wing tanks 635 KCAS / Mach 1.6,
// the centreline tank Mach 1.8 with no KCAS figure. Missiles, rails and pylons
// are limit-basic-aircraft and get no entry. RELEASE is the same figure's
// clean-jettison window.
export const LIMITS: Record<string, { knots?: number; mach?: number }> = {
  tank3: { knots: 635, mach: 1.6 },
  tank7: { knots: 635, mach: 1.6 },
  tank5: { mach: 1.8 },
}
export const RELEASE = { knots: 575, mach: 0.95, low: 1.0, high: 2.0 }

// rounds lists the missile catalog entries in SMS priority order: wingtips
// first, alternating to the opposite station at each level before stepping
// inboard, starboard tip seeding. Twins fire outer before inner; the k-th
// launch takes rounds[k].
export function rounds(loadout: Loadout): { station: number; name: string }[] {
  const out: { station: number; name: string }[] = []
  const level = (stations: number[]) => {
    const queues = stations.map((station) => {
      const slot = loadout[String(station)] ?? { fixture: '', stores: [] }
      const names: string[] = []
      if (station === 1 || station === 9) {
        if (slot.stores[0] === '9m') names.push('9m' + station)
      } else if (slot.fixture === 'twin') {
        if (slot.stores[0] === '9m') names.push('9m' + station + 'a')
        if (slot.stores[1] === '9m') names.push('9m' + station + 'b')
      } else if (slot.stores[0] === '9m') {
        names.push('9m' + station + 'a') // a single on the wing rail or the inboard LAU-115C, on its outboard LAU-7
      }
      return { station, names }
    })
    for (let round = 0; queues.some((q) => round < q.names.length); round++) {
      for (const q of queues) {
        if (round < q.names.length)
          out.push({ station: q.station, name: q.names[round] })
      }
    }
  }
  level([9, 1])
  level([8, 2])
  level([7, 3])
  return out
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

// FAMILIES orders a station's choices in the setup by kind, each under its
// own heading where a station mixes kinds: the empty station first, then the
// missiles, the air-to-ground stores and the fuel tanks, and last the rarely
// wanted empty pylons ('other').
export const FAMILIES = ['', 'missiles', 'bombs', 'tanks', 'other']

// family is the kind of store an outcome hangs: '' for an empty station,
// 'other' for an empty pylon or twin launcher.
export function family(id: string): string {
  if (id in ORDNANCE) return 'bombs'
  if (id === 'tank') return 'tanks'
  if (id === '') return ''
  if (id === 'pylon' || id === 'twin0') return 'other'
  return 'missiles'
}

// bombs are the air-to-ground choices of a wing station's pylon, its BRU-32
// hanging one (options): hidden but where air-to-ground is open (ground), so
// a loadout that carries one still reads as its outcome.
function bombs(ground: boolean): Outcome[] {
  return Object.keys(ORDNANCE).map((id) => ({ id, slot: { fixture: 'pylon', stores: [id] }, ...(ground ? {} : { hidden: true }) }))
}

export function outcomes(station: number, ground = false): Outcome[] {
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
      ...bombs(ground),
    ]
  }
  if (station === 4 || station === 6) {
    return [
      { id: '', slot: { fixture: '', stores: [] } },
      { id: '120c', slot: { fixture: 'rail', stores: ['120c'] } },
    ]
  }
  if (station === 3 || station === 7) {
    return [
      { id: '', slot: { fixture: '', stores: [] } },
      { id: 'tank', slot: { fixture: 'pylon', stores: ['tank'] } },
      { id: '9m', slot: { fixture: 'pylon', stores: ['9m'] } },
      { id: '9m2', slot: { fixture: 'twin', stores: ['9m', '9m'] } },
      { id: '120c', slot: { fixture: 'pylon', stores: ['120c'] } },
      { id: '120c2', slot: { fixture: 'twin', stores: ['120c', '120c'] } },
      { id: 'pylon', slot: { fixture: 'pylon', stores: [''] } },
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
      ...bombs(ground),
    ]
  }
  if (station === 5) {
    return [
      { id: '', slot: { fixture: '', stores: [] } },
      { id: 'tank', slot: { fixture: 'pylon', stores: ['tank'] } },
      { id: 'pylon', slot: { fixture: 'pylon', stores: [''] } },
    ]
  }
  return [{ id: '', slot: { fixture: '', stores: [] } }]
}

// outcome names the entry a station's slot currently matches ('' = the
// station's empty state; every normalized slot matches something).
export function outcome(station: number, slot: Slot): string {
  const key = JSON.stringify(slot)
  for (const entry of outcomes(station)) {
    if (JSON.stringify(entry.slot) === key) return entry.id
  }
  return ''
}

// Catalog access: the caller reads the core's raw catalog (flight_catalog)
// and resolve() adds the name -> entry index map for mask and weight
// arithmetic.
export interface Catalog {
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
}): Catalog {
  const index = new Map<string, number>()
  raw.stores.forEach((entry, i) => index.set(entry.name, i))
  return { ...raw, index }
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
export function order(loadout: Loadout): Firing {
  return {
    heaters: rounds(loadout).map((r) => r.name),
    amraams: amraams(loadout),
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
export function kept(sequence: Firing, loadout: Loadout): Firing {
  const carried = order(loadout)
  const heaters = new Set(carried.heaters)
  const amraam = new Set(carried.amraams)
  const held = new Set([...sequence.heaters, ...sequence.amraams])
  if ([...heaters, ...amraam].some((name) => !held.has(name))) return carried
  return {
    heaters: sequence.heaters.filter((name) => heaters.has(name)),
    amraams: sequence.amraams.filter((name) => amraam.has(name)),
  }
}

// Rails is the part of a jet's state its launch order reads: the loadout, the
// heaters and AMRAAMs still carried (no count: all of them), the order itself
// and the rounds whose motors burn on the rails.
export interface Rails {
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
    st.order = order(st.loadout ?? {})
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

// burning lists the rounds burning on a jet's rails that it still carries,
// forgetting any that have left: fired off, jettisoned or gone with the jet.
export function burning(st: Rails): string[] {
  if (!st.cooking?.size) return []
  const s = sequence(st)
  const live = new Set([
    ...s.heaters.slice(departed(s.heaters, st.msl)),
    ...s.amraams.slice(departed(s.amraams, st.amraam)),
  ])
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
  st.order = kept(before, st.loadout ?? {})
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
    for (let station = 1; station <= 9; station++)
      for (const name of entries(
        station,
        loadout[String(station)] ?? { fixture: '', stores: [] }
      )) {
        const row = book.index.get(name)
        if (row !== undefined && Math.floor(mask / 2 ** book.stores[row].bit) % 2 === 1)
          out.push(name)
      }
  return out
}

// fitting is the core's fitting for a loadout: by point, the store its entry
// puts there, -1 for none. An entry the catalog has no row for is left off,
// as mask() leaves it.
export function fitting(loadout: Loadout, book: Catalog): number[] {
  const out = new Array<number>(book.points).fill(-1)
  for (let station = 1; station <= 9; station++)
    for (const name of entries(
      station,
      loadout[String(station)] ?? { fixture: '', stores: [] }
    )) {
      const row = book.index.get(name)
      if (row !== undefined && out[book.stores[row].bit] < 0)
        out[book.stores[row].bit] = book.stores[row].kind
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
  sequence: Firing = order(loadout)
): number {
  let bits = 0
  const spent = new Set(sequence.heaters.slice(0, Math.max(0, fired)))
  for (const name of sequence.amraams.slice(0, Math.max(0, expended)))
    spent.add(name)
  for (let station = 1; station <= 9; station++) {
    for (const name of entries(
      station,
      loadout[String(station)] ?? { fixture: '', stores: [] }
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
  for (let station = 1; station <= 9; station++) {
    for (const name of entries(
      station,
      loadout[String(station)] ?? { fixture: '', stores: [] }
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
  for (let station = 1; station <= 9; station++) {
    for (const name of entries(
      station,
      loadout[String(station)] ?? { fixture: '', stores: [] }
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
