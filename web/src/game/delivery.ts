// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Air-to-ground stores management (#20): the weapons the jet carries for the
// ground, the one selected, its delivery programs and the order its stations
// release in, as the stores page's A/G format shows and sets them (DCS F/A-18C
// guide, the A/G stores page and A/G stores programming). Pure: the engine
// keeps one Delivery and draws the page from it.

import { entries, ORDNANCE, type Loadout } from './stores'

// A delivery program: the release mode, the mechanical and electronic fuzing,
// the drag the tail gives, and the quantity, multiples and interval entered on
// the UFC. interval is feet of ground spacing, milliseconds in MAN.
export interface Program {
  mode: string
  mechanical: string
  electronic: string
  drag: string
  quantity: number
  multiple: number
  interval: number
}

// The page's state: the weapon selected, each weapon's five programs and the
// one in use, the option whose choices the left pushbuttons show, and the
// station a STEP chose (0: the release order's first).
export interface Delivery {
  selected: string
  programs: Record<string, Program[]>
  program: Record<string, number>
  option: string
  station: number
}

// OPTIONS: each delivery program option, its legend and its choices, each a
// value and its legend, in the order the left pushbuttons offer them from the
// top. FD is left off: the jet here has no flight director delivery. So is
// EFUZ's VT with its height of burst: a proximity fuze comes with canister
// munitions or a proximity sensor, which no store here carries.
export const OPTIONS: Record<string, { legend: string; choices: [string, string][] }> = {
  mode: { legend: 'MODE', choices: [['auto', 'AUTO'], ['ccip', 'CCIP'], ['manual', 'MAN']] },
  mechanical: { legend: 'MFUZ', choices: [['off', 'OFF'], ['nose', 'NOSE'], ['tail', 'TAIL'], ['both', 'NT']] },
  electronic: { legend: 'EFUZ', choices: [['off', 'OFF'], ['instant', 'INST'], ['delay1', 'DLY1'], ['delay2', 'DLY2']] },
  drag: { legend: 'DRAG', choices: [['free', 'FF'], ['retarded', 'RET']] },
}

export const PROGRAMS = 5 // up to five delivery programs a weapon (the guide's PROG)
export const QUANTITY = 30 // bombs a program releases, 1 to 30 (the guide's QTY)
export const INTERVAL = 9999 // the most the UFC's four interval digits hold

// standard is a fresh program: CCIP, the general purpose bombs' fuzing (MFUZ
// NOSE and EFUZ INST, the guide's settings for the Mk 80 series), free fall,
// one bomb at 100 ft.
export function standard(): Program {
  return { mode: 'ccip', mechanical: 'nose', electronic: 'instant', drag: 'free', quantity: 1, multiple: 1, interval: 100 }
}

export function fresh(): Delivery {
  return { selected: '', programs: {}, program: {}, option: '', station: 0 }
}

// weapons lists the air-to-ground stores aboard, one option each, in the order
// their first station comes from port: at most five, the page's top row.
export function weapons(loadout: Loadout): string[] {
  const out: string[] = []
  for (let station = 1; station <= 9; station++)
    for (const id of loadout[String(station)]?.stores ?? [])
      if (id in ORDNANCE && !out.includes(id)) out.push(id)
  return out.slice(0, 5)
}

// RINGS: the stations in release order, outboard pair first, each pair port
// first, so a run of single releases keeps the wings in balance (NATOPS 4.1.5
// limits the asymmetry; it gives the SMS's own sequence no further).
const RINGS = [2, 8, 3, 7, 4, 6, 5]

// order lists the entries carrying a weapon, in the order the stations release
// them: each station's entries as entries() names them, a twin's outer first.
export function order(loadout: Loadout, kind: string): { station: number; name: string }[] {
  const out: { station: number; name: string }[] = []
  for (const station of RINGS) {
    const slot = loadout[String(station)]
    if (!slot) continue
    for (const name of entries(station, slot)) if (name.startsWith(kind)) out.push({ station, name })
  }
  return out
}

// count is how many of a weapon are aboard.
export function count(loadout: Loadout, kind: string): number {
  return order(loadout, kind).length
}

// priority is the station that releases the selected weapon next: the one a
// STEP chose while it still carries the weapon, else the order's first; 0 with
// nothing selected or none left.
export function priority(state: Delivery, loadout: Loadout): number {
  if (!state.selected) return 0
  const list = order(loadout, state.selected)
  if (!list.length) return 0
  return list.some((e) => e.station === state.station) ? state.station : list[0].station
}

// stations lists the stations carrying a weapon, in release order.
export function stations(loadout: Loadout, kind: string): number[] {
  return [...new Set(order(loadout, kind).map((e) => e.station))]
}

// step moves the selected weapon's priority to the next station carrying it,
// round the release order. STEP is offered with the weapon on more than one.
export function step(state: Delivery, loadout: Loadout): boolean {
  const list = stations(loadout, state.selected)
  if (list.length < 2) return false
  state.station = list[(list.indexOf(priority(state, loadout)) + 1) % list.length]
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
// jettisoned, and closes its option's choices.
export function sync(state: Delivery, loadout: Loadout): void {
  if (!state.selected || weapons(loadout).includes(state.selected)) return
  state.selected = ''
  state.option = ''
  state.station = 0
}

// current is the selected weapon's program in use, made fresh the first time
// it is asked for; null with nothing selected.
export function current(state: Delivery): Program | null {
  if (!state.selected) return null
  const list = (state.programs[state.selected] ??= Array.from({ length: PROGRAMS }, standard))
  return list[state.program[state.selected] ?? 0]
}

// cycle selects the selected weapon's next program, 1 to 5 and round again.
export function cycle(state: Delivery): boolean {
  if (!state.selected) return false
  state.program[state.selected] = ((state.program[state.selected] ?? 0) + 1) % PROGRAMS
  return true
}

// offered lists the program options the selected weapon has: DRAG only for a
// weapon whose tail can retard it.
export function offered(state: Delivery): string[] {
  if (!state.selected) return []
  return Object.keys(OPTIONS).filter((o) => o !== 'drag' || ORDNANCE[state.selected]?.retard)
}

// open shows an option's choices on the left pushbuttons, or closes them.
export function open(state: Delivery, option: string): boolean {
  if (!offered(state).includes(option)) return false
  state.option = state.option === option ? '' : option
  return true
}

// choose sets the open option to one of its choices and closes the choices.
export function choose(state: Delivery, value: string): boolean {
  const program = current(state), option = OPTIONS[state.option]
  if (!program || !option || !option.choices.some((c) => c[0] === value)) return false
  ;(program as unknown as Record<string, string>)[state.option] = value
  state.option = ''
  return true
}

// enter takes a UFC entry for the selected weapon's program: QTY 1 to 30,
// MULT at least 1 and at most the quantity's worth, INT to the four digits.
// false: nothing selected or a value the field cannot take (the UFC's ERROR).
export function enter(state: Delivery, field: string, value: number): boolean {
  const program = current(state)
  if (!program || !Number.isInteger(value)) return false
  if (field === 'QTY' && value >= 1 && value <= QUANTITY) program.quantity = value
  else if (field === 'MULT' && value >= 1 && value <= QUANTITY) program.multiple = value
  else if (field === 'INT' && value >= 0 && value <= INTERVAL) program.interval = value
  else return false
  return true
}

// valid reports whether a program can release: some fuzing set, no more
// multiples than the quantity, and retarded drag only from a tail that can
// give it. An invalid program's PROG is crossed out.
export function valid(program: Program, kind: string): boolean {
  if (program.mechanical === 'off' && program.electronic === 'off') return false
  if (program.multiple > program.quantity) return false
  if (program.drag === 'retarded' && !ORDNANCE[kind]?.retard) return false
  return true
}

// legend is a program option's value as the page writes it.
export function legend(option: string, value: string): string {
  return OPTIONS[option]?.choices.find((c) => c[0] === value)?.[1] ?? ''
}
