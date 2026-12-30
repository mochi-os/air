// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The GPS weapons' cockpit side, the JDAMs (the DCS F/A-18C guide's INS/GPS
// guided weapons: the JDAM stores format, its display format, missions and
// HUD cues): the weapons' power and alignment timing, each station's
// targeting mode and mission, the pre-planned missions' targets, the stations
// a release takes, and the range status cue. Pure: the engine keeps one Kit
// beside its Delivery and draws the formats from it.
//
// The weapon is given its station's target as it leaves (engine.ts bomb_aim)
// and steers to it. The range status here is still worked from its bomb's own
// fall (range), so it understates the reach of a weapon that steers - a JDAM
// glides about twice as far as it falls - and the cockpit does not yet carry
// each weapon's own reach.

import { ORDNANCE } from './stores'

// A target as a mission holds it: its place as the navigation keeps a
// designation's (the INS's frame, m) and its elevation, m. A pre-planned
// mission is valid once it has both its position and its elevation.
export interface Target {
  x: number
  z: number
  elevation: number
}
export interface Mission {
  x: number | null
  z: number | null
  elevation: number | null
}

// The kit's state: the kind whose weapons are powered and the clock's time
// they were; the JDAM display format up over the stores format, and its
// mission or quantity page; each station's mode (pre-planned or target of
// opportunity) and the mission its pre-planned mode flies; the six missions;
// the stations boxed for a quantity release; and when ERASE was last pressed.
export interface Kit {
  powered: string
  since: number
  display: boolean
  page: '' | 'mission' | 'quantity'
  modes: Record<number, 'pp' | 'too'>
  assigned: Record<number, number>
  missions: Mission[]
  quantity: number[]
  erased: number
}

export const MISSIONS = 6 // pre-planned missions, PP1 to PP6 (the guide)
export const QUANTITY = 4 // the most stations a quantity release takes (the guide)
export const WARMUP = 150 // s from power until the weapon may be released: 2.5 minutes (the guide)
export const TIMING = 600 // the TIMING cue's start, s: 10:00, counting down, gone at 7:30 (the guide)
export const ERASED = 5 // s ERASE JDAM stays boxed (the guide)

// ZONE is half the range status's IN ZONE, s either side of the point a
// release lands the weapon at the target as it falls now: an allowance for the
// press, ours, about 125 m of ground at 480 kt.
export const ZONE = 0.5

// FUZES: the electrical fuzing a GPS weapon's stores format offers, each its
// value (delivery.ts's EFUZ names), its legend and the pushbutton it is on
// once EFUZ is pressed: OFF, INST, and VT1 with a DSU-33 in the nose, as ours
// have (the guide).
export const FUZES: readonly [string, string, number][] = [['off', 'OFF', 5], ['instant', 'INST', 3], ['proximity', 'VT1', 2]]

function blank(): Mission {
  return { x: null, z: null, elevation: null }
}

export function fresh(): Kit {
  return { powered: '', since: 0, display: false, page: '', modes: {}, assigned: {}, missions: Array.from({ length: MISSIONS }, blank), quantity: [], erased: -1e9 }
}

// guided reports whether a store is a GPS weapon, with a laser seeker beside
// it or without: one whose stations and targets its own format keeps, with no
// delivery programs to step through (delivery.ts).
export function guided(kind: string): boolean {
  const guidance = ORDNANCE[kind]?.guidance
  return guidance === 'gps' || guidance === 'dual'
}

// power follows the weapon selected on the stores format: selecting a GPS
// weapon powers every one of its kind, and warm-up and alignment begin;
// unselecting it, or selecting another weapon, takes the power off, and the
// next selection starts again (the guide). The display format closes with the
// power. True when the power changed.
export function power(state: Kit, selected: string, clock: number): boolean {
  const kind = guided(selected) ? selected : ''
  if (kind === state.powered) return false
  state.powered = kind
  state.since = clock
  state.display = false
  state.page = ''
  state.quantity = []
  return true
}

// running is how long the weapons have been powered, s; 0 unpowered.
export function running(state: Kit, clock: number): number {
  return state.powered ? Math.max(0, clock - state.since) : 0
}

// warm reports whether warm-up is complete: the weapon may be released,
// whatever its alignment's quality (the guide).
export function warm(state: Kit, clock: number): boolean {
  return !!state.powered && running(state, clock) >= WARMUP
}

// minutes writes seconds as m:ss.
export function minutes(seconds: number): string {
  const whole = Math.max(0, Math.ceil(seconds))
  return Math.floor(whole / 60) + ':' + String(whole % 60).padStart(2, '0')
}

// timing is the TIMING cue: the ten minutes counting down, until warm-up is
// complete at 7:30; '' after, and unpowered.
export function timing(state: Kit, clock: number): string {
  if (!state.powered || warm(state, clock)) return ''
  return minutes(TIMING - running(state, clock))
}

// quality is the alignment's quality, ALN QUAL: a figure from 10, the worst,
// to 01, and UNST, MARG or GOOD, by the guide's times on the TIMING count:
// 10:00 to 9:15, 10 to 7 UNST; 9:15 to 8:30, 6 to 3 MARG; from 8:30, 2 and
// then 1 GOOD (its table ends at 0 by 7:40, where its text calls 01 the best).
export function quality(state: Kit, clock: number): { figure: number; word: string } {
  const t = running(state, clock)
  if (!state.powered || t < 45) return { figure: 10 - Math.floor((Math.min(t, 44.999) / 45) * 4), word: 'UNST' }
  if (t < 90) return { figure: 6 - Math.floor(((t - 45) / 45) * 4), word: 'MARG' }
  return { figure: t < 115 ? 2 : 1, word: 'GOOD' }
}

// mode is a station's targeting mode, pre-planned until TOO is selected for it.
export function mode(state: Kit, station: number): 'pp' | 'too' {
  return state.modes[station] ?? 'pp'
}

// toggle changes a station's mode, as the stores format's mode pushbutton does
// for the priority station.
export function toggle(state: Kit, station: number): boolean {
  if (!station) return false
  state.modes[station] = mode(state, station) === 'pp' ? 'too' : 'pp'
  return true
}

// mission is the pre-planned mission a station flies, 0 for PP1.
export function mission(state: Kit, station: number): number {
  return state.assigned[station] ?? 0
}

// assign gives a station a pre-planned mission, as its PP option does.
export function assign(state: Kit, station: number, index: number): boolean {
  if (!station || !Number.isInteger(index) || index < 0 || index >= MISSIONS) return false
  state.assigned[station] = index
  return true
}

// valid reports whether a mission holds a position and an elevation; an
// invalid one's PP legend is crossed out.
export function valid(m: Mission | undefined): m is Target {
  return !!m && m.x !== null && m.z !== null && m.elevation !== null
}

// place and raise take a mission's position and its elevation from the UFC.
export function place(state: Kit, index: number, x: number, z: number): boolean {
  const m = state.missions[index]
  if (!m || !Number.isFinite(x) || !Number.isFinite(z)) return false
  m.x = x
  m.z = z
  return true
}
export function raise(state: Kit, index: number, elevation: number | null): boolean {
  const m = state.missions[index]
  if (!m || elevation === null || !Number.isFinite(elevation)) return false
  m.elevation = elevation
  return true
}

// erase clears every pre-planned mission, as ERASE JDAM does; erasing reports
// whether its legend is still boxed.
export function erase(state: Kit, clock: number): void {
  state.missions = Array.from({ length: MISSIONS }, blank)
  state.erased = clock
}
export function erasing(state: Kit, clock: number): boolean {
  return clock - state.erased >= 0 && clock - state.erased < ERASED
}

// target is where a station's weapon is sent: in TOO the designated target, in
// PP its mission's, null with none or one not yet valid.
export function target(state: Kit, station: number, designation: (Target & { stage?: string }) | null): Target | null {
  if (!station) return null
  if (mode(state, station) === 'too') {
    if (!designation || designation.stage !== 'tgt') return null
    return { x: designation.x, z: designation.z, elevation: designation.elevation }
  }
  const m = state.missions[mission(state, station)]
  return valid(m) ? { x: m.x, z: m.z, elevation: m.elevation } : null
}

// pick boxes or unboxes a station for the quantity release, QUANTITY at most.
export function pick(state: Kit, station: number): boolean {
  const at = state.quantity.indexOf(station)
  if (at >= 0) state.quantity.splice(at, 1)
  else if (state.quantity.length < QUANTITY) state.quantity.push(station)
  else return false
  return true
}

// salvo lists the stations a release takes: the priority station first, then
// the other stations boxed for the quantity that still carry the weapon, in
// the release order given; the priority station alone with none boxed.
export function salvo(state: Kit, priority: number, carrying: number[]): number[] {
  if (!priority || !carrying.includes(priority)) return []
  return [priority, ...carrying.filter((s) => s !== priority && state.quantity.includes(s))]
}

// range is the range status for the priority station from the time to the
// point a release now lands the weapon at the target, s (negative past it),
// null with no target ahead: TMR and the seconds until the zone, IN ZONE
// within ZONE of the point, nothing past it.
export interface Range {
  word: '' | 'TMR' | 'IN ZONE'
  left: number
}
export function range(go: number | null): Range {
  if (go === null || !Number.isFinite(go) || go < -ZONE) return { word: '', left: 0 }
  if (go <= ZONE) return { word: 'IN ZONE', left: 0 }
  return { word: 'TMR', left: go - ZONE }
}

// told writes the range status as the stores format does, the seconds to 99
// at most; shown as the HUD does, minutes and seconds inside ten minutes.
export function told(r: Range): string {
  if (r.word === 'TMR') return Math.min(99, Math.ceil(r.left)) + ' TMR'
  return r.word
}
export function shown(r: Range): string {
  if (r.word === 'TMR') return Math.ceil(r.left) < 600 ? minutes(r.left) + ' TMR' : '' // from 9:59 (the guide)
  return r.word
}
