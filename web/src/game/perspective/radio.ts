// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The radios, transponder and audio (section 4 of the pilot's guide), with what
// a navigation radio hears (garmin/beacon.ts). Frequencies are whole hertz, so
// that tuning never drifts.

export * from '../garmin/beacon'

export type Set = 'com1' | 'com2' | 'nav1' | 'nav2'
export type Source = Set | 'dme' | 'marker' | 'recorder' | 'music' | 'speaker' | 'clicks' | 'pilot' | 'copilot' | 'passengers'
export interface Tuner { active: number; standby: number }
export interface Station { band: 'com' | 'nav'; frequency: number; name: string }
export interface Radio {
  tuned: Record<Set, Tuner>
  tuning: Set // what the upper knob tunes
  talk: 'com1' | 'com2' // which the microphone goes to
  squelch: Record<'com1' | 'com2', boolean> // automatic
  spacing: 8330 | 25000
  heard: Record<Source, boolean>
  volume: Record<Source, number> // shares
  sensitive: boolean // the marker receiver
  ranging: 'nav1' | 'nav2' | 'hold' // what the DME is paired with
  paired: number // the frequency it was last paired with
  code: string // the transponder's, four figures 0 to 7
  mode: 'standby' | 'on' | 'altitude'
  identified: number // when its IDENT was last pressed
  links: { copilot: boolean; passengers: boolean; cabin: boolean } // the intercom's: pilot to copilot, pilot to passengers, copilot to passengers
  recent: Station[]
  favourites: Station[]
}
const all = <T>(value: T): Record<Source, T> => ({ com1: value, com2: value, nav1: value, nav2: value, dme: value, marker: value, recorder: value, music: value, speaker: value, clicks: value, pilot: value, copilot: value, passengers: value })
export const fresh = (): Radio => ({
  tuned: { com1: { active: 122800000, standby: 121500000 }, com2: { active: 121500000, standby: 122900000 }, nav1: { active: 110000000, standby: 108000000 }, nav2: { active: 110000000, standby: 108000000 } },
  tuning: 'com1', talk: 'com1', squelch: { com1: true, com2: true }, spacing: 25000,
  heard: { ...all(false), com1: true, speaker: true }, volume: all(0.8), sensitive: false,
  ranging: 'nav1', paired: 110000000, code: '1200', mode: 'altitude', identified: -Infinity,
  links: { copilot: true, passengers: true, cabin: true }, recent: [], favourites: [],
})

const band = (set: Set) => (set === 'com1' || set === 'com2' ? 'com' : 'nav')
const LEAST = { com: 118000000, nav: 108000000 }, TOP = { com: 137000000, nav: 118000000 } // the first megahertz and the one past the last
const EMERGENCY = 121500000

// steps are the channels in one megahertz. With 8.33 kHz spacing a channel is named by the 5 kHz it is dialled as, and the names ending in 20, 45, 70 and 95 are not used.
const steps = (kind: 'com' | 'nav', spacing: number): number[] => {
  if (kind === 'nav') return Array.from({ length: 20 }, (_, i) => i * 50000)
  if (spacing === 25000) return Array.from({ length: 40 }, (_, i) => i * 25000)
  return Array.from({ length: 200 }, (_, i) => i * 5000).filter((k) => k % 25000 !== 20000)
}
// legal is whether a set can be tuned to a frequency.
export function legal(kind: 'com' | 'nav', frequency: number, spacing: number): boolean {
  return frequency >= LEAST[kind] && frequency < TOP[kind] && steps(kind, spacing).includes(frequency % 1000000)
}
// turn is the upper knob on a standby frequency: the large ring its megahertz, the small one the rest. Each comes round to its beginning.
export function turn(r: Radio, set: Set, ring: 'large' | 'small', clicks: number): void {
  const kind = band(set), t = r.tuned[set], whole = Math.floor(t.standby / 1000000), rest = t.standby % 1000000
  if (ring === 'large') {
    const first = LEAST[kind] / 1000000, count = TOP[kind] / 1000000 - first
    t.standby = ((((whole - first + clicks) % count) + count) % count + first) * 1000000 + rest
    return
  }
  const list = steps(kind, r.spacing)
  const at = list.findIndex((k) => k >= rest)
  const from = at < 0 ? 0 : at
  // between two channels, as when the spacing was changed, the first click comes to the next one that way
  const by = list[from] === rest || clicks < 0 ? clicks : clicks - 1
  t.standby = whole * 1000000 + list[(((from + by) % list.length) + list.length) % list.length]
}
const remember = (r: Radio, kind: 'com' | 'nav', frequency: number, name = '') => {
  r.recent = [{ band: kind, frequency, name }, ...r.recent.filter((s) => s.band !== kind || s.frequency !== frequency)].slice(0, 40)
}
// swap exchanges the two frequencies of a set.
export function swap(r: Radio, set: Set): void {
  const t = r.tuned[set]
  r.tuned[set] = { active: t.standby, standby: t.active }
  remember(r, band(set), t.standby)
  if (r.ranging === set) r.paired = t.standby
}
export function put(r: Radio, set: Set, where: 'active' | 'standby', frequency: number, name = ''): void {
  const t = r.tuned[set]
  if (where === 'active') {
    r.tuned[set] = { active: frequency, standby: t.active }
    if (r.ranging === set) r.paired = frequency
  } else t.standby = frequency
  remember(r, band(set), frequency, name)
}
// typed is what the keypad's figures come to: "2185" and "12185" are both 121.85, as the unit fills in the leading 1 and the places after.
export function typed(kind: 'com' | 'nav', figures: string, spacing: number): number | null {
  if (!figures) return null
  return reckoned(kind, figures[0] === '1' ? figures : `1${figures}`, spacing) ?? (figures[0] === '1' ? reckoned(kind, `1${figures}`, spacing) : null)
}
function reckoned(kind: 'com' | 'nav', whole: string, spacing: number): number | null {
  const n = Number(whole.padEnd(6, '0').slice(0, 6)) * 1000
  if (legal(kind, n, spacing)) return n
  // 121.02 stands for 121.025, and 121.07 for 121.075
  const over = n + 5000
  return whole.length <= 5 && legal(kind, over, spacing) ? over : null
}
// spoken is a frequency as the unit shows it.
export function spoken(frequency: number, spacing: number, kind: 'com' | 'nav' = 'com'): string {
  const n = Math.round(frequency / 1000)
  const all = `${Math.floor(n / 1000)}.${String(n % 1000).padStart(3, '0')}`
  return kind === 'com' && spacing === 8330 ? all : all.slice(0, -1)
}
// speak gives the microphone to a radio, which is then heard as well.
export function speak(r: Radio, set: 'com1' | 'com2'): void {
  if (r.talk !== set) {
    // the one spoken on before is heard on only if it was chosen to be
    r.heard[r.talk] = r.heard[r.talk] && r.heard[set]
    r.talk = set
  }
  r.heard[set] = true
}
export function listen(r: Radio, source: Source): void {
  if (source !== r.talk) r.heard[source] = !r.heard[source]
}
// pair ties the DME to a radio, or holds it where it is.
export function pair(r: Radio, how: Radio['ranging']): void {
  r.ranging = how
  if (how !== 'hold') r.paired = r.tuned[how].active
}
export function squawk(r: Radio, code: string): boolean {
  if (!/^[0-7]{4}$/.test(code)) return false
  r.code = code
  return true
}
export const VFR = '1200'
export const IDENT = 18 // s it goes on for
export const identify = (r: Radio, now: number): void => { if (r.mode !== 'standby') r.identified = now }
export const identifying = (r: Radio, now: number): boolean => now - r.identified < IDENT
// distress is what Safe Return sets: 7700, and the distress frequency on one radio with the airport's on the other.
export function distress(r: Radio, airport: number | null): void {
  r.code = '7700'
  r.mode = 'altitude'
  put(r, 'com1', 'active', EMERGENCY)
  if (airport !== null) put(r, 'com2', 'active', airport)
  r.talk = 'com1'
  r.heard.com1 = r.heard.com2 = r.heard.speaker = true
  r.links = { copilot: true, passengers: true, cabin: true }
}
