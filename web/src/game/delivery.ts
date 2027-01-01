// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Air-to-ground stores management (#20): the weapons the jet carries for the
// ground, the one selected, its delivery programs and the order its stations
// release in, as the stores page's A/G format shows and sets them (DCS F/A-18C
// guide, the A/G stores page and A/G stores programming). Pure: the engine
// keeps one Delivery and draws the page from it.

import { guided } from './jdam'
import { airframe, STANDARD } from './airframes'
import { captive, left, ORDNANCE, rockets, stocked, type Loadout } from './stores'

// A delivery program: the release mode, the mechanical and electronic fuzing,
// the drag the tail gives, and the quantity, multiples, interval and manual
// reticle's depression entered on the UFC. interval is feet of ground spacing,
// milliseconds in MAN; reticle is mils.
export interface Program {
  mode: string
  mechanical: string
  electronic: string
  drag: string
  quantity: number
  multiple: number
  interval: number
  reticle: number
}

// The gun as the A/G format works it (#21, the DCS guide's A/G gun SMS page):
// GUN boxed or not, its delivery mode (CCIP or MAN) and the manual reticle's
// depression, mils, which no program keeps.
export interface Gun {
  boxed: boolean
  mode: string
  reticle: number
}

// The page's state: the weapon selected, each weapon's five programs and the
// one in use, the option whose choices the left pushbuttons show, the station
// a STEP chose (0: the release order's first), the radio TONE plays the
// release tone on ('' unboxed, 'one' COMM 1, 'two' COMM 2), and the gun.
export interface Delivery {
  selected: string
  programs: Record<string, Program[]>
  program: Record<string, number>
  option: string
  station: number
  tone: string
  gun: Gun
}

// OPTIONS: each delivery program option, its legend and its choices, each a
// value and its legend, in the order the left pushbuttons offer them from the
// top. FD is left off: the jet here has no flight director delivery. EFUZ's
// VT (variable time, the guide's name for proximity) has the DSU-33 sensor in
// the bomb's nose fire its fuze over the surface, at the height the sensor is
// made with: the guide's HT option sets a height only for canister munitions.
export const OPTIONS: Record<string, { legend: string; choices: [string, string][] }> = {
  mode: { legend: 'MODE', choices: [['auto', 'AUTO'], ['ccip', 'CCIP'], ['manual', 'MAN']] },
  mechanical: { legend: 'MFUZ', choices: [['off', 'OFF'], ['nose', 'NOSE'], ['tail', 'TAIL'], ['both', 'NT']] },
  electronic: { legend: 'EFUZ', choices: [['off', 'OFF'], ['proximity', 'VT'], ['instant', 'INST'], ['delay1', 'DLY1'], ['delay2', 'DLY2']] },
  drag: { legend: 'DRAG', choices: [['free', 'FF'], ['retarded', 'RET']] },
}

export const PROGRAMS = 5 // up to five delivery programs a weapon (the guide's PROG)
export const QUANTITY = 30 // bombs a program releases, 1 to 30 (the guide's QTY)
export const INTERVAL = 9999 // the most the UFC's four interval digits hold
export const RETICLE = 270 // the most the manual reticle is depressed, mils (the guide's RTCL, 0 to 270)

// standard is a fresh program: CCIP, the general purpose bombs' fuzing (MFUZ
// NOSE and EFUZ INST, the guide's settings for the Mk 80 series), free fall,
// one bomb at 100 ft, the manual reticle undepressed. A GPS weapon's (jdam.ts)
// is released by hand, MAN the one release type the guide's simulator has,
// its tail fuze set electrically, INST (the guide's EFUZ for the JDAM), one a
// press: its stations and targets are its own format's. A laser-guided bomb
// is delivered as a general purpose one, on the guide's MFUZ OFF and EFUZ
// INST for it: its seeker fills the nose well. A missile is launched, not aimed
// by its fall: MAN too, one a press; and so does a dispenser let its flares go.
// Rockets are aimed as the gun is, CCIP or MAN, one a press, their fuzes in their
// noses with nothing to set (the guide's rockets page has no programs: what is
// chosen there is kept as the first one's). The Mk 82 on its ballute is let go
// retarded: only the A-10C carries it, whose pages have no DRAG to set, and its
// plain Mk 82 falls free.
export function standard(kind = ''): Program {
  if (rockets(kind)) return { mode: 'ccip', mechanical: 'nose', electronic: 'off', drag: 'free', quantity: 1, multiple: 1, interval: 0, reticle: 0 }
  if (guided(kind) || ORDNANCE[kind]?.missile || ORDNANCE[kind]?.holds) return { mode: 'manual', mechanical: 'off', electronic: 'instant', drag: 'free', quantity: 1, multiple: 1, interval: 0, reticle: 0 }
  return { mode: 'ccip', mechanical: ORDNANCE[kind]?.guidance === 'laser' ? 'off' : 'nose', electronic: 'instant', drag: kind === 'bsu49' ? 'retarded' : 'free', quantity: 1, multiple: 1, interval: 100, reticle: 0 }
}

export function fresh(): Delivery {
  return { selected: '', programs: {}, program: {}, option: '', station: 0, tone: '', gun: { boxed: false, mode: 'ccip', reticle: 0 } }
}

// gunnery is the gun's part in A/G (the guide's GUN option): 'priority' with
// GUN boxed and no other weapon selected, the gun the A/G weapon; 'hot' boxed
// beside a weapon selected, HOT GUN, the gun firing on its fixed cross while
// the weapon is delivered; '' unboxed.
export function gunnery(state: Delivery): string {
  if (!state.gun.boxed) return ''
  return state.selected ? 'hot' : 'priority'
}

// gun boxes or unboxes GUN.
export function gun(state: Delivery): boolean {
  state.gun.boxed = !state.gun.boxed
  state.option = ''
  return true
}

// aim sets the delivery mode, CCIP or MAN, on its own pushbuttons: the gun's while
// it is the A/G weapon, or the rockets' selected.
export function aim(state: Delivery, mode: string): boolean {
  if (mode !== 'ccip' && mode !== 'manual') return false
  const aimed = gunnery(state) === 'priority' ? state.gun : rockets(state.selected) ? current(state) : null
  if (!aimed) return false
  aimed.mode = mode
  return true
}

// pods lists the pods with any of the rockets selected left, each by the entry that
// fires, the one a press takes next first.
function pods(state: Delivery, loadout: Loadout, aircraft: string): { station: number; name: string }[] {
  const first = rockets(state.selected) ? next(state, loadout, aircraft) : null
  if (!first) return []
  return [first, ...order(loadout, state.selected, aircraft)].filter((e, at, all) => all.findIndex((other) => other.name === e.name) === at)
}

// firing is how many rockets a press fires, as the page's SGL and SAL choose it (the
// guide: one, or two from different pods): 'single' or 'salvo', and '' with no rockets
// selected or one pod of them left, which fires one.
export function firing(state: Delivery, loadout: Loadout, aircraft: string = STANDARD): string {
  if (pods(state, loadout, aircraft).length < 2) return ''
  return current(state)!.multiple > 1 ? 'salvo' : 'single'
}

// fire chooses SGL or SAL. SAL has no STEP (the guide), and forgets the station one chose.
export function fire(state: Delivery, loadout: Loadout, choice: string, aircraft: string = STANDARD): boolean {
  if (!firing(state, loadout, aircraft) || (choice !== 'single' && choice !== 'salvo')) return false
  const program = current(state)!
  program.quantity = program.multiple = choice === 'salvo' ? 2 : 1
  if (choice === 'salvo') state.station = 0
  return true
}

// TONES: the TONE option's settings in the order its pushbutton cycles them,
// TONE1, TONE2 and unboxed (the DCS F/A-18C guide, the A/G stores page).
export const TONES = ['one', 'two', '']

// tone steps the TONE option to its next setting.
export function tone(state: Delivery): void {
  state.tone = TONES[(TONES.indexOf(state.tone) + 1) % TONES.length]
}

// weapons lists the air-to-ground stores aboard that can be released, one option
// each, in the order their first station comes from port: at most five, the
// page's top row. A dispenser with nothing left in it, flares or rockets, is none.
export function weapons(loadout: Loadout): string[] {
  const out: string[] = []
  for (const station of Object.keys(loadout).map(Number).sort((a, b) => a - b))
    for (const [place, id] of (loadout[String(station)]?.stores ?? []).entries())
      if (id in ORDNANCE && !out.includes(id) && left(loadout[String(station)], place) > 0) out.push(id)
  return out.slice(0, 5)
}

// rings are an aircraft's stations in release order, outboard pair first, so a run
// of single releases keeps the wings in balance (NATOPS 4.1.5 limits the asymmetry;
// it gives the SMS's own sequence no further), each pair port first. A pair is two
// stations as far out on either side, however the jet numbers them: the F/A-18C from
// one tip to the other, the Typhoon odd to starboard.
const ALIKE = 0.1 // m, how far apart a pair's distances out may be
const paired = new Map<string, number[][]>()
function rings(aircraft: string): number[][] {
  const known = paired.get(aircraft)
  if (known) return known
  const { across } = airframe(aircraft), out: number[][] = []
  const left = across.map((_, at) => at).sort((a, b) => Math.abs(across[b]) - Math.abs(across[a]) || a - b)
  while (left.length) {
    const one = left.shift()!, [other] = across[one] ? left.filter((at) => Math.abs(across[at] + across[one]) < ALIKE).slice(-1) : []
    if (other !== undefined) left.splice(left.indexOf(other), 1)
    out.push([one, ...(other === undefined ? [] : [other])].sort((a, b) => across[a] - across[b]).map((at) => at + 1))
  }
  paired.set(aircraft, out)
  return out
}

// order lists the entries carrying a weapon, in the order the stations release
// them: ring by ring, each time from the ring's station with the most left, the
// port one of two alike, so a pair of twin racks lets go side by side; and from
// a station as entries() names its places, a rack's outer first.
// Each is told by the store it carries (carried), so no weapon, and no empty
// kind, takes another's entries by a prefix of their names. A jammed rack lets
// nothing go, so its station has no place in the order. aircraft is the jet
// carrying them, whose stations and fixtures they are, here and in all below.
export function order(loadout: Loadout, kind: string, aircraft: string = STANDARD): { station: number; name: string }[] {
  const out: { station: number; name: string }[] = []
  for (const ring of rings(aircraft)) {
    const lists = ring.map((station) => {
      const slot = loadout[String(station)]
      return slot && !slot.jammed ? stocked(station, slot, aircraft).flatMap((e) => (e.store === kind ? [{ station, name: e.name }] : [])) : []
    })
    while (lists.some((entries) => entries.length)) out.push(lists.reduce((most, entries) => (entries.length > most.length ? entries : most)).shift()!)
  }
  return out
}

// count is how many of a weapon are aboard and can be let go.
export function count(loadout: Loadout, kind: string, aircraft: string = STANDARD): number {
  return order(loadout, kind, aircraft).length
}

// next is the entry the selected weapon releases next, and its station: the
// first of the station a STEP chose while it still carries the weapon, else the
// order's first; null with nothing selected or none left.
export function next(state: Delivery, loadout: Loadout, aircraft: string = STANDARD): { station: number; name: string } | null {
  if (!state.selected) return null
  const list = order(loadout, state.selected, aircraft)
  return list.find((e) => e.station === state.station) ?? list[0] ?? null
}

// priority is the station that releases next, 0 with none.
export function priority(state: Delivery, loadout: Loadout, aircraft: string = STANDARD): number {
  return next(state, loadout, aircraft)?.station ?? 0
}

// released tells the page a station let one go. A STEP chose the station of one
// release: the next goes by the order, which keeps the wings in balance.
export function released(state: Delivery, station: number): void {
  if (state.station === station) state.station = 0
}

// stations lists the stations carrying a weapon, in release order.
export function stations(loadout: Loadout, kind: string, aircraft: string = STANDARD): number[] {
  return [...new Set(order(loadout, kind, aircraft).map((e) => e.station))]
}

// salvo lists the stations one release takes (#22): the next count of those
// carrying the selected weapon, from the one releasing next round the release
// order, so MULT 2 from the default order lets a pair go, port and starboard. A
// station lets one go at a time, a twin rack's two on two releases; but rockets go one
// from each of count pods, and a station with two of them is named twice.
export function salvo(state: Delivery, loadout: Loadout, count: number, aircraft: string = STANDARD): number[] {
  if (rockets(state.selected)) return pods(state, loadout, aircraft).slice(0, count).map((e) => e.station)
  const list = stations(loadout, state.selected, aircraft), first = list.indexOf(priority(state, loadout, aircraft))
  if (first < 0) return []
  return Array.from({ length: Math.min(count, list.length) }, (_, k) => list[(first + k) % list.length])
}

// step moves the selected weapon's priority to the next station carrying it,
// round the release order. STEP is offered with the weapon on more than one, and not
// for rockets on SAL.
export function step(state: Delivery, loadout: Loadout, aircraft: string = STANDARD): boolean {
  if (firing(state, loadout, aircraft) === 'salvo') return false
  const list = stations(loadout, state.selected, aircraft)
  if (list.length < 2) return false
  state.station = list[(list.indexOf(priority(state, loadout, aircraft)) + 1) % list.length]
  return true
}

// select selects a weapon aboard, or unselects the one selected, as its
// pushbutton does; any option's choices close and the station a STEP chose is
// forgotten.
export function select(state: Delivery, loadout: Loadout, kind: string): boolean {
  if (!weapons(loadout).includes(kind)) return false
  state.selected = state.selected === kind ? '' : kind
  state.option = ''
  state.station = 0
  return true
}

// sync unselects a weapon no longer aboard, the last of it released or
// jettisoned, and closes its option's choices; true when it unselected one.
export function sync(state: Delivery, loadout: Loadout): boolean {
  if (!state.selected || weapons(loadout).includes(state.selected)) return false
  state.selected = ''
  state.option = ''
  state.station = 0
  return true
}

// current is the selected weapon's program in use, made fresh the first time
// it is asked for; null with nothing selected.
export function current(state: Delivery): Program | null {
  if (!state.selected) return null
  const list = (state.programs[state.selected] ??= Array.from({ length: PROGRAMS }, () => standard(state.selected)))
  return list[state.program[state.selected] ?? 0]
}

// cycle selects the selected weapon's next program, 1 to 5 and round again. A
// GPS weapon has none to step through, nor have rockets or a captive missile.
export function cycle(state: Delivery, aircraft: string = STANDARD): boolean {
  if (!state.selected || guided(state.selected) || rockets(state.selected) || captive(state.selected, aircraft)) return false
  state.program[state.selected] = ((state.program[state.selected] ?? 0) + 1) % PROGRAMS
  return true
}

// offered lists the program options the selected weapon has: DRAG only for a
// weapon whose tail can retard it, and for a GPS weapon its electrical fuzing
// alone. Rockets have none: CCIP and MAN stand on buttons of their own (aim). Nor
// has a captive missile, which has no release to set.
export function offered(state: Delivery, aircraft: string = STANDARD): string[] {
  if (!state.selected || rockets(state.selected) || captive(state.selected, aircraft)) return []
  if (guided(state.selected)) return ['electronic']
  return Object.keys(OPTIONS).filter((o) => o !== 'drag' || ORDNANCE[state.selected]?.retard)
}

// choices lists the open option's choices the selected weapon can take, in
// the order the left pushbuttons offer them: EFUZ VT only for a bomb with the
// DSU-33 in its nose, which a laser seeker's place leaves out.
export function choices(state: Delivery): [string, string][] {
  const option = OPTIONS[state.option]
  if (!option) return []
  if (state.option === 'electronic' && ORDNANCE[state.selected]?.guidance === 'laser') return option.choices.filter((c) => c[0] !== 'proximity')
  return option.choices
}

// open shows an option's choices on the left pushbuttons, or closes them.
export function open(state: Delivery, option: string, aircraft: string = STANDARD): boolean {
  if (!offered(state, aircraft).includes(option)) return false
  state.option = state.option === option ? '' : option
  return true
}

// choose sets the open option to one of its choices and closes the choices.
export function choose(state: Delivery, value: string): boolean {
  const program = current(state)
  if (!program || !choices(state).some((c) => c[0] === value)) return false
  ;(program as unknown as Record<string, string>)[state.option] = value
  state.option = ''
  return true
}

// enter takes a UFC entry for the selected weapon's program: QTY 1 to 30,
// MULT at least 1 and at most the quantity's worth, INT to the four digits,
// RTCL 0 to 270 mils in MAN; with the gun the A/G weapon, or rockets, RTCL in MAN
// alone. false: nothing selected or a value the field cannot take (the UFC's
// ERROR).
export function enter(state: Delivery, field: string, value: number): boolean {
  if (!Number.isInteger(value)) return false
  if (gunnery(state) === 'priority') {
    if (field !== 'RTCL' || state.gun.mode !== 'manual' || value < 0 || value > RETICLE) return false
    state.gun.reticle = value
    return true
  }
  const program = current(state)
  if (!program || guided(state.selected)) return false // a GPS weapon's quantity is the stations its format boxes
  if (rockets(state.selected) && field !== 'RTCL') return false // and the rockets' is SGL or SAL
  if (field === 'QTY' && value >= 1 && value <= QUANTITY) program.quantity = value
  else if (field === 'MULT' && value >= 1 && value <= QUANTITY) program.multiple = value
  else if (field === 'INT' && value >= 0 && value <= INTERVAL) program.interval = value
  else if (field === 'RTCL' && program.mode === 'manual' && value >= 0 && value <= RETICLE) program.reticle = value
  else return false
  return true
}

// valid reports whether a program can release: some fuzing set, no more
// multiples than the quantity, retarded drag only from a tail that can give
// it, and VT only from a nose with the DSU-33. An invalid program's PROG is
// crossed out.
export function valid(program: Program, kind: string): boolean {
  if (program.mechanical === 'off' && program.electronic === 'off') return false
  if (program.multiple > program.quantity) return false
  if (program.drag === 'retarded' && !ORDNANCE[kind]?.retard) return false
  if (program.electronic === 'proximity' && ORDNANCE[kind]?.guidance === 'laser') return false
  return true
}

// legend is a program option's value as the page writes it.
export function legend(option: string, value: string): string {
  return OPTIONS[option]?.choices.find((c) => c[0] === value)?.[1] ?? ''
}
