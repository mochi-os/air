// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The GMA 350H audio panel (190-01134-14 Rev D): which radio the pilot speaks on and
// who hears what. It has no screen: its keys' lamps are its face, and what it answers
// is how loud each thing is to the pilot, on the cabin's speaker, and where his voice
// goes. COM 3, the telephone and the music have nothing connected, so they light and
// are silent.

import { clamp, D } from '../paint'
import { ring, say, type Suite, type World } from '../suite'
import { type Com, type Command, heed, type Level, type Position, type Quiet } from './voice'

export type { Com, Level, Position, Quiet }
export const KEYS = ['com_1', 'com_2', 'com_3', 'microphone_1', 'microphone_2', 'microphone_3', 'nav_1', 'nav_2', 'marker', 'auxiliary', 'speaker', 'telephone', 'music', 'pilot', 'copilot', 'passengers', 'squelch'] as const
export type Key = (typeof KEYS)[number]
export type Source = 'com_1' | 'com_2' | 'com_3' | 'nav_1' | 'nav_2' | 'marker' | 'auxiliary' | 'telephone' | 'music' | 'copilot' | 'passengers' | 'recorder' | 'alerts'
type Chosen = 'nav_1' | 'nav_2' | 'marker' | 'auxiliary' | 'speaker' | 'telephone' | 'music'
const COMS: readonly Com[] = [1, 2, 3]

// Block is one stretch of what was received, kept to be played again.
export interface Block { com: Com; since: number; length: number }
export interface Unit {
  powered: boolean // without power the pilot is wired straight to COM 1
  begun: number // when the self-test began
  transmitter: Com[] // one, or the pilot's and the copilot's
  added: Com[] // heard by their own keys
  chosen: Record<Chosen, boolean>
  quiet: Record<Quiet, boolean> // muted while the radio is heard
  hushed: 'O' | 'M' | 'I' | null // the marker muted, until another is heard
  shared: Record<Position, boolean> // who is on the intercom
  crew: boolean // the copilot's seat is a pilot's and not a passenger's
  address: boolean // passenger address
  spatial: boolean // 3D audio
  manual: boolean // the intercom's squelch
  volume: Record<Level, number> // shares
  distribution: Record<'telephone' | 'music', Record<Position, boolean>>
  cursor: { at: Level; blue: boolean; since: number } | null
  recorder: { blocks: Block[]; receiving: boolean; playing: { at: number; since: number } | null } // the newest block first
  pressed: Record<string, { since: number; used: boolean }>
  last: { com: Com; since: number } | null // the microphone key pressed last
  listening: string[] | null // what was said with Push-to-Command held
  alarm: number // until when an alert is being spoken
  // what the aircraft tells it
  incoming: Record<Com, boolean> // somebody is heard on the radio
  talking: Record<'pilot' | 'copilot', boolean> // his transmit key is held
  connected: Record<'com_3' | 'auxiliary' | 'telephone' | 'music', boolean>
}

const TEST = 2 // s every lamp is lit (5)
const HOLD = 2 // s
const CURSOR = 5, BLUE = 10 // s until the cursor goes out; the first a guess for "a few"
const TOGETHER = 0.5 // s between two microphone keys that still count as pressed together, so that one finger can do it: a guess
const TAPE = 150 // s the recorder keeps
const OWN = /^(Mute |Copilot |3D audio|Standard audio|Monitor|Tel and jack|Music mute|Passenger mute)/ // what it says itself, which is no alert
const CLICK = 0.05 // of the volume, a click of the small knob: a guess

export function fresh(s: Suite, _w: World): Unit {
  const everyone = () => ({ pilot: true, copilot: true, passengers: true })
  return {
    powered: true, begun: s.time, transmitter: [1], added: [], chosen: { nav_1: false, nav_2: false, marker: true, auxiliary: false, speaker: false, telephone: false, music: false },
    quiet: { monitored: true, telephone: true, music: true, passengers: false }, hushed: null, shared: everyone(), crew: true, address: false, spatial: false, manual: false,
    volume: { pilot: 0.7, copilot: 0.7, passengers: 0.7, speaker: 0.6, marker: 0.5, auxiliary: 0.6, telephone: 0.6, music: 0.5, squelch: 0.4 }, distribution: { telephone: everyone(), music: everyone() },
    cursor: null, recorder: { blocks: [], receiving: false, playing: null }, pressed: {}, last: null, listening: null, alarm: -Infinity,
    incoming: { 1: false, 2: false, 3: false }, talking: { pilot: false, copilot: false }, connected: { com_3: false, auxiliary: true, telephone: false, music: false },
  }
}
// power switches it on or off. What was recorded is lost; the rest is as it was left (5, 21).
export function power(u: Unit, s: Suite, on: boolean): void {
  if (u.powered === on) return
  Object.assign(u, { powered: on, begun: s.time, address: false, cursor: null, recorder: { blocks: [], receiving: false, playing: null }, pressed: {}, last: null, listening: null, hushed: null })
}
export const testing = (u: Unit, s: Suite): boolean => u.powered && s.time - u.begun < TEST
const works = (u: Unit, s: Suite): boolean => u.powered && !testing(u, s)
export const split = (u: Unit): boolean => u.transmitter.length > 1
export const selected = (u: Unit, com: Com): boolean => u.transmitter.includes(com) || u.added.includes(com)
const number = (key: string): Com => Number(key.slice(-1)) as Com

// ---- each frame ----

export function step(u: Unit, s: Suite, _w: World, seconds: number): void {
  if (!u.powered) return
  for (const [key, p] of Object.entries(u.pressed)) if (!p.used && s.time - p.since >= HOLD && works(u, s) && held(u, s, key)) p.used = true
  if (u.cursor && s.time - u.cursor.since > (u.cursor.blue ? BLUE : CURSOR)) u.cursor = null
  if (s.heard.marker !== u.hushed) u.hushed = null // the next one is heard again
  for (const x of s.sounds) if ('say' in x && !OWN.test(x.say)) u.alarm = Math.max(u.alarm, s.time + 0.5 + x.say.length * 0.07)
  record(u, s, seconds)
}
// record keeps what the pilot's radio receives, a block for each time it is heard, until the oldest has to go (21).
function record(u: Unit, s: Suite, seconds: number): void {
  const r = u.recorder, com = u.transmitter[0], heard = u.incoming[com]
  if (heard && (!r.receiving || r.blocks[0]?.com !== com)) { r.blocks.unshift({ com, since: s.time, length: 0 }); r.playing = null }
  r.receiving = heard
  if (heard) r.blocks[0].length = Math.min(TAPE, r.blocks[0].length + seconds)
  let room = TAPE
  r.blocks = r.blocks.filter((b) => (room -= b.length) >= 0 || b === r.blocks[0])
  if (r.playing && s.time - r.playing.since > (r.blocks[r.playing.at]?.length ?? 0)) r.playing = null
}
// play is the Play button: the latest block, and pressed again while it plays, the one before (21).
export function play(u: Unit, s: Suite): void {
  const r = u.recorder, at = r.playing ? r.playing.at + 1 : 0
  if (r.receiving) return
  if (at < r.blocks.length) r.playing = { at, since: s.time }
  else ring(s, 'fail')
}

// ---- the keys ----

const LONG = new Set<string>(['com_1', 'com_2', 'com_3', 'telephone', 'music', 'pilot', 'copilot', 'passengers', 'speaker']) // those with something else to do when held
// push is a key going down or up, by the names above; "push" the knob's own. "talk" and "converse" are the pilot's and copilot's transmit keys, "play" the recorder's button and "command" Push-to-Command, which stand elsewhere in the cockpit.
export function push(u: Unit, s: Suite, _w: World, key: string, down: boolean): void {
  if (key === 'talk') { u.talking.pilot = down; return }
  if (key === 'converse') { u.talking.copilot = down; return }
  if (!works(u, s)) return
  if (key === 'command') {
    if (down) u.listening = []
    else if (u.listening) { const said = u.listening.join(' '); u.listening = null; command(u, s, said) }
    return
  }
  if (down) {
    u.pressed[key] = { since: s.time, used: false }
    if (!LONG.has(key)) short(u, s, key)
    return
  }
  const p = u.pressed[key]
  delete u.pressed[key]
  if (!p || p.used || !LONG.has(key)) return
  if (s.time - p.since < HOLD || !held(u, s, key)) short(u, s, key)
}
// short is a key pressed and let go.
function short(u: Unit, s: Suite, key: string): void {
  if (u.cursor?.blue && key !== 'push') {
    if (key === 'telephone' || key === 'music') { u.cursor = { at: key, blue: true, since: s.time }; return }
    if (key === 'pilot' || key === 'copilot' || key === 'passengers') {
      const to = u.distribution[u.cursor.at as 'telephone' | 'music']
      if (key !== 'copilot' || u.crew) to[key] = !to[key]
      u.cursor.since = s.time
      return
    }
    u.cursor = null // any other key ends it (16)
  }
  switch (key) {
    case 'com_1': case 'com_2': case 'com_3': {
      const com = number(key)
      u.added = u.added.includes(com) ? u.added.filter((x) => x !== com) : [...u.added, com]
      break
    }
    case 'microphone_1': case 'microphone_2': case 'microphone_3': {
      const com = number(key), other = COMS.find((x) => x !== com && u.pressed[`microphone_${x}`]) ?? (u.last && u.last.com !== com && s.time - u.last.since < TOGETHER ? u.last.com : null)
      if (other && !split(u)) divide(u, com, other)
      else transmit(u, com)
      u.last = { com, since: s.time }
      break
    }
    case 'nav_1': case 'nav_2': case 'auxiliary': case 'telephone': case 'music': u.chosen[key] = !u.chosen[key]; break
    case 'marker': // while one is heard the first press mutes it (9); while the recorder plays it stops that
      if (u.recorder.playing) u.recorder.playing = null
      else if (u.chosen.marker && s.heard.marker && !u.hushed) u.hushed = s.heard.marker
      else { u.chosen.marker = !u.chosen.marker; u.hushed = null }
      break
    case 'speaker': if (u.address) u.address = false; else u.chosen.speaker = !u.chosen.speaker; break
    case 'pilot': case 'passengers': u.shared[key] = !u.shared[key]; break
    case 'copilot': if (u.crew) u.shared.copilot = !u.shared.copilot; break // disabled while the seat is a passenger's (10)
    case 'squelch': u.manual = !u.manual; if (!u.manual && u.cursor?.at === 'squelch') u.cursor = null; break
    case 'push': u.cursor = u.cursor ? null : { at: 'telephone', blue: true, since: s.time }; break
    case 'play': play(u, s); break
  }
}
// held is what a key does when it is kept down two seconds, and whether it does anything.
function held(u: Unit, s: Suite, key: string): boolean {
  const mute = (what: Quiet, words: string) => { u.quiet[what] = !u.quiet[what]; say(s, `${words} ${u.quiet[what] ? 'enabled' : 'disabled'}`) }
  switch (key) {
    case 'com_1': case 'com_2': case 'com_3': mute('monitored', 'Mute monitored COM on primary COM reception'); return true
    case 'telephone': mute('telephone', 'Mute tel and jack on reception'); return true
    case 'music': mute('music', 'Mute music on reception'); return true
    case 'passengers': mute('passengers', 'Mute passengers on reception'); return true // its words a guess, after the others'
    case 'pilot': around(u, s, !u.spatial); return true
    case 'copilot': seat(u, !u.crew); say(s, `Copilot configured as ${u.crew ? 'crew' : 'passenger'}`); return true
    case 'speaker': u.address = !u.address; return true
  }
  return false
}
function transmit(u: Unit, com: Com): void { u.transmitter = [com] }
function divide(u: Unit, one: Com, two: Com): void { u.transmitter = [one, two].sort((a, b) => a - b) as Com[] }
function seat(u: Unit, crew: boolean): void { u.crew = crew; if (u.cursor?.at === 'copilot') u.cursor = null }
function around(u: Unit, s: Suite, on: boolean): void {
  u.spatial = on
  if (on) { say(s, '3D audio left'); say(s, '3D audio right') } else say(s, 'Standard audio')
}

// ---- the knobs ----

const ORDER: readonly Level[] = ['pilot', 'copilot', 'passengers', 'speaker', 'marker', 'auxiliary', 'telephone', 'music', 'squelch'] // as the cursor goes round them: a guess
const stops = (u: Unit): Level[] => ORDER.filter((x) => (x !== 'squelch' || u.manual) && (x !== 'copilot' || u.crew))
// knob is the dual knob: the large ring brings up the cursor and moves it, the small one turns up what it stands on, the pilot's own where there is none (15).
export function knob(u: Unit, s: Suite, _w: World, which: string, clicks: number): void {
  if (!works(u, s) || !clicks) return
  const list = u.cursor?.blue ? (['telephone', 'music'] as Level[]) : stops(u)
  if (which === 'outer') {
    if (!u.cursor) { u.cursor = { at: 'pilot', blue: false, since: s.time }; clicks -= Math.sign(clicks) }
    u.cursor = { ...u.cursor, since: s.time, at: list[(((list.indexOf(u.cursor.at) + clicks) % list.length) + list.length) % list.length] }
    return
  }
  if (which !== 'inner') return
  u.cursor = u.cursor ? { ...u.cursor, since: s.time } : { at: 'pilot', blue: false, since: s.time }
  louder(u, u.cursor.at, clicks)
}
const louder = (u: Unit, of: Level, clicks: number): void => { u.volume[of] = clamp(Math.round((u.volume[of] + clicks * CLICK) * 100) / 100, 0, 1) }

// ---- the voice ----

// utter is something said while Push-to-Command is held.
export const utter = (u: Unit, words: string): void => { u.listening?.push(words) }
// command does what a phrase asks, with a chime or an answer, and answers whether it was understood (21).
export function command(u: Unit, s: Suite, words: string): boolean {
  const c = works(u, s) ? heed(words) : null
  if (!c) { ring(s, 'fail'); return false }
  obey(u, s, c)
  return true
}
const ANSWERS: Record<Quiet, [string, string]> = { monitored: ['Monitor mute enabled', 'Monitored mute disabled'], telephone: ['Tel and jack mute enabled', 'Tel and jack mute disabled'], music: ['Music mute enabled', 'Music mute disabled'], passengers: ['Passenger mute enabled', 'Passenger mute disabled'] }
function obey(u: Unit, s: Suite, c: Command): void {
  switch (c.kind) {
    case 'quiet': u.quiet[c.what] = c.on; say(s, ANSWERS[c.what][c.on ? 0 : 1]); return
    case 'crew': seat(u, c.on); say(s, `Copilot is ${c.on ? 'crew' : 'passenger'}`); return
    case 'spatial': around(u, s, c.on); return
    case 'play': play(u, s); return
    case 'press': short(u, s, c.key); break
    case 'transmit': transmit(u, c.com); break
    case 'split': divide(u, c.pair[0], c.pair[1]); break
    case 'address': u.address = !u.address; break
    case 'cancel': u.cursor = null; break
    case 'volume':
      if (c.of === 'squelch') u.manual = true
      u.cursor = { at: c.of, blue: false, since: s.time }
      louder(u, c.of, c.way * 3) // up and down are three clicks each (27)
      break
    case 'distribute': for (const x of ['pilot', 'copilot', 'passengers'] as const) u.distribution[c.what][x] = c.to.includes(x); break
  }
  ring(s, 'pass')
}

// ---- its lamps ----

export type Colour = 'green' | 'blue' | 'amber' | 'white'
const lit = (seconds: number, times: number): boolean => Math.floor(seconds * times * 2) % 2 === 0
// colours is what each lamp shows: null where it is dark. The marker's three lamps work whatever is chosen (8), and "airway" is the inner marker's.
export function colours(u: Unit, s: Suite): Record<string, Colour | null> {
  const out: Record<string, Colour | null> = {}, t = s.time, heard = u.powered ? s.heard.marker : null
  for (const key of KEYS) out[key] = testing(u, s) ? 'green' : null
  // keyed as their tones are: two dashes a second, dots and dashes by turns, six dots a second
  Object.assign(out, { outer: heard === 'O' && t * 2 % 1 < 0.75 ? 'blue' : null, middle: heard === 'M' && (t * 1.5 % 1 < 0.5 || (t * 1.5 % 1 > 0.66 && t * 1.5 % 1 < 0.83)) ? 'amber' : null, airway: heard === 'I' && t * 6 % 1 < 0.5 ? 'white' : null })
  if (!works(u, s)) return out
  const on = (key: Key, so: boolean) => { out[key] = so ? 'green' : null }
  for (const com of COMS) {
    const at = u.transmitter.indexOf(com), talking = at >= 0 && speaks(u, at === 0 ? 'pilot' : 'copilot').radio === com || (at === 0 && !split(u) && speaks(u, 'copilot').radio === com)
    on(`com_${com}`, selected(u, com))
    on(`microphone_${com}`, at >= 0 && (!talking || lit(t, 1))) // about once a second while transmitting (7)
  }
  for (const key of ['nav_1', 'nav_2', 'marker', 'auxiliary', 'telephone', 'music'] as const) on(key, u.chosen[key])
  on('speaker', u.address ? lit(t, 4) : u.chosen.speaker)
  on('pilot', u.shared.pilot)
  on('copilot', u.crew && u.shared.copilot)
  on('passengers', u.shared.passengers)
  on('squelch', u.manual)
  if (u.cursor?.blue) {
    const what = u.cursor.at as 'telephone' | 'music'
    for (const x of ['pilot', 'copilot', 'passengers'] as const) out[x] = gets(u, what, x) && (x !== 'copilot' || u.crew) ? 'blue' : null
    out[what] = lit(t, 2) ? 'blue' : null
  } else if (u.cursor) out[u.cursor.at] = lit(t, 2) ? 'green' : null
  return out
}
export const lamps = (u: Unit, s: Suite): Record<string, boolean> => Object.fromEntries(Object.entries(colours(u, s)).map(([name, colour]) => [name, colour !== null]))
// scale is the column of lights by the knob: the share of full scale of what the cursor stands on (2).
export const scale = (u: Unit, s: Suite): number => (!u.powered ? 0 : testing(u, s) ? 1 : u.volume[u.cursor?.at ?? 'pilot'])

// ---- who hears what ----

const gets = (u: Unit, what: 'telephone' | 'music', who: Position): boolean => u.distribution[what][who === 'copilot' && !u.crew ? 'passengers' : who]
const primary = (u: Unit): boolean => u.incoming[u.transmitter[0]] || (split(u) && u.incoming[u.transmitter[1]])
const receiving = (u: Unit): boolean => COMS.some((c) => selected(u, c) && u.incoming[c])
const radio = (u: Unit, s: Suite, com: Com): number => (com === 3 ? (u.connected.com_3 ? 0.6 : 0) : s.radio.volume[com === 1 ? 'com1' : 'com2'])
// through is how loud each radio comes out of the panel, before who it is for: muted where the radio the pilot speaks on is heard, and while he speaks on it.
function through(u: Unit, s: Suite): Record<'com_1' | 'com_2' | 'com_3' | 'nav_1' | 'nav_2' | 'marker' | 'auxiliary', number> {
  const com = (n: Com) => {
    const own = u.transmitter.includes(n)
    if (!selected(u, n) || (!own && u.quiet.monitored && primary(u))) return 0
    return speaks(u, 'pilot').radio === n || speaks(u, 'copilot').radio === n ? 0 : radio(u, s, n)
  }
  const nav = (n: 1 | 2) => (u.chosen[`nav_${n}`] && s.heard[`nav${n}`] && s.radio.morse[`nav${n}`] ? s.radio.volume[`nav${n}`] : 0)
  return { com_1: com(1), com_2: com(2), com_3: com(3), nav_1: nav(1), nav_2: nav(2), marker: u.chosen.marker && !u.hushed && s.heard.marker ? u.volume.marker : 0, auxiliary: u.chosen.auxiliary && u.connected.auxiliary ? u.volume.auxiliary : 0 }
}
// hears is what a seat hears of each source, in shares of full volume: the pilot's unless another is asked for. A radio's share is how loud it would be were somebody speaking on it.
export function hears(u: Unit, s: Suite, who: Position = 'pilot'): Record<Source, number> {
  const none = Object.fromEntries((['com_1', 'com_2', 'com_3', 'nav_1', 'nav_2', 'marker', 'auxiliary', 'telephone', 'music', 'copilot', 'passengers', 'recorder', 'alerts'] as const).map((x) => [x, 0])) as Record<Source, number>
  if (!u.powered) return who === 'pilot' ? { ...none, com_1: u.talking.pilot ? 0 : s.radio.volume.com1 } : none // the fail-safe (28)
  const seated = who === 'copilot' && !u.crew ? 'passengers' : who, sharing = u.shared[seated], spoken = s.time < u.alarm, quiet = (what: Quiet) => (u.quiet[what] && receiving(u)) || spoken
  // the pilot always hears the aircraft, the others while they are not cut off (11 to 15); a copilot with a radio of his own hears that
  const aircraft = who === 'pilot' || sharing, all = through(u, s), own = `com_${u.transmitter[1]}` as Source
  const out = { ...none, ...(aircraft ? all : who === 'copilot' && split(u) ? { [own]: all[own as keyof typeof all] } : {}) }
  if (split(u) && who !== 'passengers') out[`com_${u.transmitter[who === 'pilot' ? 1 : 0]}`] = 0 // each hears his own radio
  const level = u.volume[seated]
  for (const x of ['telephone', 'music'] as const) out[x] = u.chosen[x] && u.connected[x] && gets(u, x, who) && !quiet(x) ? u.volume[x] : 0
  if (who !== 'copilot') out.copilot = talks(u, 'copilot', who) ? level : 0
  out.passengers = talks(u, 'passengers', who) && !(u.quiet.passengers && receiving(u)) ? level : 0
  out.recorder = who === 'pilot' && u.recorder.playing ? level : 0
  out.alerts = who === 'pilot' || (who === 'copilot' && u.crew) ? 1 : 0 // the crew's alone, as it is set up (11)
  return out
}
// talks is whether two seats are on the intercom together. The passengers always are among themselves.
function talks(u: Unit, one: Position, other: Position): boolean {
  const a = one === 'copilot' && !u.crew ? 'passengers' : one, b = other === 'copilot' && !u.crew ? 'passengers' : other
  return a === b || (u.shared[a] && u.shared[b])
}
// aloud is what the cabin's speaker gives: the radios while it is chosen and nobody is speaking, and the alerts always (17).
export function aloud(u: Unit, s: Suite): Record<Source, number> {
  const out = Object.fromEntries(Object.keys(hears(u, s)).map((x) => [x, 0])) as Record<Source, number>
  if (!u.powered) return out
  out.alerts = 1
  if (!u.chosen.speaker || u.talking.pilot || u.talking.copilot) return out
  const all = through(u, s)
  for (const x of Object.keys(all) as (keyof typeof all)[]) out[x] = all[x] * u.volume.speaker
  return out
}
// speaks is where a pilot's voice goes: out on a radio while he transmits, over the cabin's address, or to the others on the intercom.
export function speaks(u: Unit, who: 'pilot' | 'copilot'): { radio: Com | null; address: boolean; intercom: Position[] } {
  const none = { radio: null, address: false, intercom: [] as Position[] }
  if (!u.powered) return who === 'pilot' && u.talking.pilot ? { ...none, radio: 1 } : none
  if (!u.talking[who]) return { ...none, intercom: (['pilot', 'copilot', 'passengers'] as const).filter((x) => x !== who && talks(u, who, x)) }
  if (u.address && (!split(u) || who === 'copilot')) return { ...none, address: true } // with the radios split the copilot has the address and the pilot his radio (18)
  if (who === 'copilot' && !u.crew) return none
  return { ...none, radio: u.transmitter[who === 'copilot' && split(u) ? 1 : 0] }
}
// bearings is where each source seems to come from with 3D audio, clockwise from ahead: the radios about twelve o'clock by their numbers, the seats where they are, the pilot's on the right (18). Without it all are in the middle.
export function bearings(u: Unit): Record<Source, number> {
  const all = Object.fromEntries((['com_1', 'com_2', 'com_3', 'nav_1', 'nav_2', 'marker', 'auxiliary', 'telephone', 'music', 'copilot', 'passengers', 'recorder', 'alerts'] as const).map((x) => [x, 0])) as Record<Source, number>
  if (!u.powered || !u.spatial) return all
  const on = COMS.filter((c) => selected(u, c)), hours = on.length === 1 ? [0] : on.length === 2 ? [-1, 1] : [-1, 0, 1]
  on.forEach((c, i) => { all[`com_${c}`] = hours[i] * 30 * D })
  all.copilot = -90 * D
  all.passengers = 180 * D
  return all
}
