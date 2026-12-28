// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The five units of one cockpit, run together: the aircraft says each frame which of
// them it feeds, hands on what the pilot's hands do, and takes what is to be drawn and
// heard. What a unit without power had to give, the others lose.

import { navigator as navigate, type Navigator } from '../garmin/guidance'
import { fresh } from '../garmin/plan'
import * as audio from './audio'
import { type Kit } from './chart'
import * as display from './display'
import type { Flight, Profile } from './flight'
import * as navigator from './navigator'
import type { Context } from './paint'
import * as radio from './radio'
import * as standby from './standby'
import { begin as shared, type Sound, step as pass, type Suite, type World } from './suite'

export type Screen = 'display' | 'navigator' | 'standby' | 'radio'
export type Name = Screen | 'audio'
export type Phase = 'down' | 'move' | 'up' | 'wheel'
export const FACES: Readonly<Record<Screen, { width: number; height: number; round: boolean }>> = {
  display: { width: display.WIDE, height: display.HIGH, round: false },
  navigator: { width: navigator.WIDE, height: navigator.HIGH, round: false },
  standby: { width: standby.WIDE, height: standby.HIGH, round: true },
  radio: { width: radio.WIDE, height: radio.HIGH, round: false },
}
// Supply is what the aircraft feeds. The transponder, which hears the other aircraft too, has no face of its own.
export type Supply = Record<Name | 'transponder', boolean>

export interface Whole {
  suite: Suite
  world: World
  kit: Kit
  supply: Supply
  display: display.Unit
  navigator: navigator.Unit
  standby: standby.Unit
  radio: radio.Unit
  audio: audio.Unit
  bare: Navigator // one with no plan
}

const seen = (w: World, supply: Supply): World => (supply.navigator ? w : { ...w, relief: null }) // the ground's warnings are the navigator's
export function begin(profile: Profile, flight: Flight, callsign: string, world: World, kit: Kit): Whole {
  const s = shared(profile, flight, callsign, world)
  return {
    suite: s, world, kit, supply: { display: true, navigator: true, standby: true, radio: true, audio: true, transponder: true },
    display: display.fresh(s, world), navigator: navigator.fresh(s, world), standby: standby.fresh(s, world), radio: radio.fresh(s, world), audio: audio.fresh(s, world), bare: navigate(s.navigator.unit, fresh()),
  }
}

// alone runs a unit as it stands with the navigator dark: with no flight plan and no path to show.
function alone(w: Whole, unit: Name, work: () => void): void {
  const s = w.suite, held = s.navigator
  if (unit === 'navigator' || live(w, 'navigator')) { work(); return }
  s.navigator = w.bare
  try { work() } finally { s.navigator = held }
}

export function step(w: Whole, flight: Flight, supply: Supply, seconds: number): void {
  const s = w.suite
  for (const name of ['display', 'navigator', 'standby', 'radio', 'audio'] as const) if (supply[name] !== w.supply[name]) power(w, name, supply[name])
  w.supply = { ...supply }
  pass(s, supply.transponder ? flight : { ...flight, others: [] }, seen(w.world, supply), seconds)
  if (!live(w, 'navigator')) s.heard.nav1 = null
  if (!live(w, 'radio')) s.heard.nav2 = null
  alone(w, 'display', () => display.step(w.display, s, w.world, seconds))
  navigator.step(w.navigator, s, w.world, seconds)
  alone(w, 'standby', () => standby.step(w.standby, s, w.world, seconds))
  radio.step(w.radio, s, w.world, seconds)
  audio.step(w.audio, s, w.world, seconds)
}
function power(w: Whole, name: Name, on: boolean): void {
  const s = w.suite
  if (name === 'display') display.power(w.display, s, on)
  else if (name === 'navigator') navigator.power(w.navigator, s, on)
  else if (name === 'standby') standby.power(w.standby, s, on)
  else if (name === 'radio') radio.power(w.radio, s, on)
  else audio.power(w.audio, s, on)
}

export function brightness(w: Whole, name: Screen): number {
  if (name === 'display') return display.brightness(w.display)
  if (name === 'navigator') return navigator.brightness(w.navigator)
  if (name === 'standby') return standby.brightness(w.standby)
  return radio.brightness(w.radio)
}
// live is whether a unit has something on its glass, and so something to give the others.
const live = (w: Whole, name: Screen): boolean => brightness(w, name) > 0

export function draw(w: Whole, name: Screen, c: Context): void {
  alone(w, name, () => {
    if (name === 'display') display.draw(c, w.display, w.suite, w.world, w.kit)
    else if (name === 'navigator') navigator.draw(c, w.navigator, w.suite, w.world, w.kit)
    else if (name === 'standby') standby.draw(c, w.standby, w.suite, w.world, w.kit)
    else radio.draw(c, w.radio, w.suite, w.world, w.kit)
  })
}
// touch hands on what a finger does, or the wheel over a glass. The game counts the wheel's notches + away from the pilot, the units + down a list, which draws a map out.
export function touch(w: Whole, name: Screen, x: number, y: number, phase: Phase, game: number): void {
  const way = phase === 'wheel' ? -game : game
  alone(w, name, () => {
    if (name === 'display') display.touch(w.display, w.suite, w.world, w.kit, x, y, phase, way)
    else if (name === 'navigator') navigator.touch(w.navigator, w.suite, w.world, w.kit, x, y, phase, way)
    else if (name === 'standby') standby.touch(w.standby, w.suite, w.world, w.kit, x, y, phase, way)
  })
}
export function knob(w: Whole, name: Name, ring: string, clicks: number): void {
  const s = w.suite, about = w.world
  alone(w, name, () => {
    if (name === 'display') display.knob(w.display, s, about, ring, clicks)
    else if (name === 'navigator') navigator.knob(w.navigator, s, about, ring, clicks)
    else if (name === 'standby') standby.knob(w.standby, s, about, ring, clicks)
    else if (name === 'radio') radio.knob(w.radio, s, about, ring, clicks)
    else audio.knob(w.audio, s, about, ring, clicks)
  })
}
export function push(w: Whole, name: Name, key: string, down: boolean): void {
  const s = w.suite, about = w.world
  alone(w, name, () => {
    if (name === 'display') display.push(w.display, s, about, key, down)
    else if (name === 'navigator') navigator.push(w.navigator, s, about, key, down)
    else if (name === 'standby') standby.push(w.standby, s, about, key, down)
    else if (name === 'radio') radio.push(w.radio, s, about, key, down)
    else audio.push(w.audio, s, about, key, down)
  })
}

export const lamps = (w: Whole): Record<string, boolean> => audio.lamps(w.audio, w.suite)
// level is how much of the audio panel's column of lights is lit, a share.
export const level = (w: Whole): number => audio.scale(w.audio, w.suite)
// sounds takes what there is to be heard since it was last asked, as much as the audio panel lets through to the pilot.
export function sounds(w: Whole): Sound[] {
  const all = w.suite.sounds.splice(0), through = audio.hears(w.audio, w.suite).alerts > 0 || audio.aloud(w.audio, w.suite).alerts > 0
  return through ? all : []
}
