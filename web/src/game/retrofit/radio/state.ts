// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the second radio keeps to itself, as one plain value, and the small questions
// its pages and its face both ask of it. What it is tuned to is the suite's.

import type { Heard } from '../../garmin/beacon'
import { signed, turned } from '../../garmin/path'
import { clamp, D } from '../paint'
import type { Station, Suite } from '../suite'
import { UNITS, type Units } from '../units'

export type Focus = 'com' | 'nav' | 'timer' | 'course' | 'volume' // what the dual knob works on the home page
export type Shortcut = 'find' | 'volume' | 'intercom' | 'talk' | 'blank'
export const SHORTCUTS: readonly [Shortcut, string][] = [['find', 'Find'], ['volume', 'NAV VOL'], ['intercom', 'ICS'], ['talk', 'PTT'], ['blank', 'Blank']] // (2-19)
// Entry is a station being written: a user's frequency with its name, or an identifier looked for.
export interface Entry { frequency: number; words: string; place: number | null; old: Station | null }
// Sheet is a page opened over the home page: where its cursor and its tab stand.
export interface Sheet { name: string; at: number; tab: number; entry: Entry | null; items: Item[] }
// Item is one thing a search found, with every frequency it has.
export interface Item { title: string; words: string; distance: number | null; bearing: number | null; stations: Station[] }
export interface Timer {
  down: boolean
  running: boolean
  elapsed: number // s, of all its runs
  start: number // s it counts down from
  digits: number | null // which of hours, minutes and seconds is being set
  entry: number // s, as it is being set
  told: boolean // its end was announced
}
export interface Unit {
  powered: boolean
  begun: number // when it was switched on
  leaving: number | null // when it was turned past the detent
  focus: Focus
  turned: number // when a standby frequency was last changed
  used: number // when a knob was last worked
  louder: number // when the volume was last changed
  shows: 'frequency' | 'course' | 'timer' // what stands below the NAV's frequency
  info: 'off' | 'to' | 'from'
  keys: [Shortcut, Shortcut]
  monitor: { com: boolean; nav: boolean }
  other: Heard | null // the station heard on the NAV's standby frequency
  looked: number
  decoding: { identifier: string; since: number } // the station whose letters are being made out
  names: Record<string, { name: string; use: string } | null> // whose each frequency is, by band and frequency
  timer: Timer
  threshold: number | null // of the squelch, null where it is automatic
  sidetone: { linked: boolean; offset: number }
  spatial: { com: boolean; intercom: boolean } // 3D audio
  mutes: { intercom: boolean; music: boolean; talk: boolean } // the radio mutes the intercom and the music, and the intercom mutes the music
  noise: 'normal' | 'high'
  intercom: { volume: number; squelch: { pilot: number | null; copilot: number | null }; morse: boolean }
  units: Units
  offset: number // of the backlight, a share
  light: number // that falls on the panel, a share: the aircraft's to set
  wireless: { on: boolean; pairing: boolean }
  searched: { com: number; nav: number } // the category last looked at
  found: { name: string; time: number; error: string | null; items: Item[] }
  sheets: Sheet[] // the last is the one shown
  pressed: Record<string, { since: number; used: boolean }>
  // what the aircraft tells it
  incoming: { active: boolean; standby: boolean } // somebody is heard
  talking: boolean // it is being spoken on
  sending: number // when that began
  failed: { com: boolean; nav: boolean }
}

export const sheet = (name: string, more: Partial<Sheet> = {}): Sheet => ({ name, at: 0, tab: 0, entry: null, items: [], ...more })
export function begin(s: Suite): Unit {
  return {
    powered: true, begun: -Infinity, leaving: null, focus: 'com', turned: -Infinity, used: -Infinity, louder: -Infinity, shows: 'frequency', info: 'to', keys: ['find', 'volume'], monitor: { com: false, nav: false },
    other: null, looked: -Infinity, decoding: { identifier: '', since: s.time }, names: {}, timer: { down: false, running: false, elapsed: 0, start: 60, digits: null, entry: 60, told: false },
    threshold: null, sidetone: { linked: false, offset: 0 }, spatial: { com: false, intercom: false }, mutes: { intercom: false, music: true, talk: false }, noise: 'normal', intercom: { volume: 0.5, squelch: { pilot: null, copilot: null }, morse: false },
    units: { ...UNITS }, offset: 0, light: 1, wireless: { on: false, pairing: false }, searched: { com: 0, nav: 0 }, found: { name: '', time: -Infinity, error: null, items: [] }, sheets: [], pressed: {},
    incoming: { active: false, standby: false }, talking: false, sending: -Infinity, failed: { com: false, nav: false },
  }
}

export const EXPIRE = 30 // s the NAV's knob stays its own (4-5, 4-11)
export const DECODE = 8 // s a station's letters take to make out: a guess
export const TIMEOUT = 30 // s it will transmit without a break (3-27)
// written is a frequency as this radio writes it: three places for a COM, whatever its spacing.
export const written = (band: 'com' | 'nav', frequency: number): string => { const n = Math.round(frequency / 1000), all = `${Math.floor(n / 1000)}.${String(n % 1000).padStart(3, '0')}`; return band === 'com' ? all : all.slice(0, -1) }
export const sending = (u: Unit, s: Suite): boolean => u.powered && u.talking && !u.failed.com && s.time - u.sending < TIMEOUT
// decoded is whether the station's own letters have been made out, which names it in green.
export const decoded = (u: Unit, s: Suite): boolean => !!s.heard.nav2 && u.decoding.identifier === s.heard.nav2.identifier && s.time - u.decoding.since > DECODE
// external is whether the flight display's course needle shows NAV 2, and so sets its course: then this radio cannot (4-10).
export const external = (s: Suite): boolean => s.source === 'nav2'
// off is how far to the side of the course chosen the aircraft is, right of it positive, and whether the station lies behind.
export function off(s: Suite): { angle: number; from: boolean; full: number; kind: 'VOR' | 'LOC' } | null {
  const h = s.heard.nav2
  if (!h) return null
  const course = h.course === null ? s.course.nav2 : turned(h.course - h.variation), inbound = turned(h.radial + Math.PI - h.variation), error = signed(inbound - course)
  const from = h.kind === 'VOR' && Math.abs(error) > Math.PI / 2
  return { angle: from ? signed(h.radial - h.variation - course) : -error, from, full: h.kind === 'LOC' ? 2.5 * D : 11 * D, kind: h.kind }
}
// count is what the timer shows, s: below nought once a countdown has run out.
export const count = (t: Timer): number => (t.digits !== null ? t.entry : t.down ? t.start - t.elapsed : t.elapsed)
export const idle = (t: Timer): boolean => !t.running && t.elapsed === 0
// brightness is the share of full light its glass gives, by the cell in its face and the pilot's offset (2-21): none where it is off.
export const brightness = (u: Unit): number => !u.powered ? 0 : clamp(0.15 + 0.85 * u.light + u.offset, 0.08, 1)
// listening is which of the two COM frequencies is heard: the standby one while it is monitored and the active one is quiet (3-11).
export const listening = (u: Unit): 'active' | 'standby' => (u.monitor.com && !u.incoming.active ? 'standby' : 'active')
// cycle is a database's name by its date: the year and the number of its 28 days in it.
export function cycle(effective: string): string {
  const m = /^(\d{4})-(\d\d)-(\d\d)/.exec(effective)
  if (!m) return '____'
  const year = Number(m[1]), before = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334][Number(m[2]) - 1], leap = Number(m[2]) > 2 && year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0) ? 1 : 0
  return `${m[1].slice(2)}${String(Math.floor((before + leap + Number(m[3]) - 1) / 28) + 1).padStart(2, '0')}`
}
const MONTHS = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC']
export function date(day: string): string {
  const m = /^(\d{4})-(\d\d)-(\d\d)/.exec(day)
  return m ? `${m[3]}-${MONTHS[Number(m[2]) - 1]}-${m[1].slice(2)}` : '__-___-__'
}
