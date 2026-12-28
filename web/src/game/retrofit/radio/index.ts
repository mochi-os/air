// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The GNC 215, the helicopter's second radio: COM 2 and NAV 2 (190-02766-02 Rev C). It
// has no touch screen: soft keys beside it, keys and two knobs work it. Its one transfer
// key works whichever radio the knob is on.

import { receive } from '../../garmin/beacon'
import type { Kit } from '../chart'
import { EMERGENCY } from '../channel'
import { clamp, type Context } from '../paint'
import { dial, ring, type Suite, swap, tell, tune, type World } from '../suite'
import { whose } from './find'
import { HIGH, paint, WIDE } from './face'
import { confirm, find, home, open, page, PAGES, rotate, soft } from './pages'
import { begin, brightness, count, decoded, EXPIRE, listening, sending, TIMEOUT, type Unit } from './state'

export { brightness, HIGH, listening, open, page, PAGES, sending, soft, type Unit, WIDE }
export const fresh = (s: Suite, _w: World): Unit => begin(s)
export const HOLD = 1.5 // s, for the emergency channel and for finding (1-4)
export const LEAVE = 3 // s it counts before it goes off
export const SPLASH = 3 // s its maker's name stands as it starts: a guess
const STUCK = 30 // s a key may be held (10-8)
const NAMES: Record<string, string> = { volume: 'Volume knob push', knob: 'Dual concentric inner knob push', menu: 'Menu key', monitor: 'MON key', transfer: 'Flip-flop key', top: 'Top soft key', bottom: 'Bottom soft key' }
export const starting = (u: Unit, s: Suite): boolean => u.powered && s.time - u.begun < SPLASH
const works = (u: Unit, s: Suite): boolean => u.powered && !starting(u, s)

// power switches it on or off. What it was set to is kept.
export function power(u: Unit, s: Suite, on: boolean): void {
  if (u.powered === on) return
  Object.assign(u, { powered: on, begun: s.time, leaving: null, pressed: {}, monitor: { com: false, nav: false }, talking: false })
  home(u)
  Object.assign(u.timer, { running: false, elapsed: 0, told: false })
}
export function step(u: Unit, s: Suite, w: World, seconds: number): void {
  if (!u.powered) return
  if (u.leaving !== null && s.time - u.leaving >= LEAVE) { power(u, s, false); return }
  if (s.time - u.looked > 0.5) look(u, s, w)
  const h = s.heard.nav2
  if (h?.identifier !== u.decoding.identifier) u.decoding = { identifier: h?.identifier ?? '', since: s.time }
  if (!u.talking) u.sending = s.time
  // the NAV's side of the knob is given up when it is let alone, and the volume's sooner
  if (!u.sheets.length && u.focus !== 'com' && u.focus !== 'timer' && s.time - u.used > EXPIRE) u.focus = 'com'
  for (const [key, p] of Object.entries(u.pressed)) {
    if (!p.used && s.time - p.since >= HOLD && held(u, s, key)) p.used = true
  }
  if (u.timer.running) {
    u.timer.elapsed += seconds
    if (u.timer.down && !u.timer.told && count(u.timer) <= 0) { u.timer.told = true; ring(s, 'timer') }
  }
  tell(s, 'radio', 'timer', u.timer.told, 'Timer has expired.', 'Timer has expired.')
  tell(s, 'radio', 'microphone', u.talking && s.time - u.sending >= TIMEOUT, 'COM MIC 2 key is stuck.', 'COM MIC 2 key is stuck.')
  tell(s, 'radio', 'database', !w.database, 'Active DB corrupt.', 'Active DB corrupt. Remove or replace.')
  const stuck = Object.entries(u.pressed).find(([, p]) => s.time - p.since >= STUCK)
  tell(s, 'radio', 'key', !!stuck, 'Key stuck', `${NAMES[stuck?.[0] ?? ''] ?? ''} is stuck.`)
}
// look asks whose the four frequencies are and what is heard on the NAV's standby one.
function look(u: Unit, s: Suite, w: World): void {
  u.looked = s.time
  const { com2, nav2 } = s.radio.tuned, old = u.names
  u.names = {}
  for (const [band, f] of [['com', com2.active], ['com', com2.standby], ['nav', nav2.active], ['nav', nav2.standby]] as const) {
    const name = `${band} ${f}`
    u.names[name] = Math.floor(s.time / 5) !== Math.floor((s.time - 0.6) / 5) || !(name in old) ? whose(s, w, band, f) : old[name]
  }
  u.other = u.monitor.nav ? receive(nav2.standby, w.database, s.flight.place) : null
}

// ---- its keys and knobs ----

// knob is a knob turned: the volume's, or the outer or inner ring of the dual one.
export function knob(u: Unit, s: Suite, w: World, which: string, clicks: number): void {
  if (!clicks) return
  if (which === 'volume') {
    if (!u.powered) { if (clicks > 0) power(u, s, true); return }
    if (u.leaving !== null) { if (clicks > 0) u.leaving = null; return }
    if (clicks < 0 && s.radio.volume.com2 === 0) { u.leaving = s.time; return } // past the detent
    s.radio.volume.com2 = clamp(Math.round(s.radio.volume.com2 * 100 + clicks * 5) / 100, 0, 1)
    u.louder = s.time
    return
  }
  if (!works(u, s) || (which !== 'outer' && which !== 'inner')) return
  u.used = s.time
  if (u.focus === 'com' && !u.sheets.length) u.louder = -Infinity
  rotate(u, s, w, which, clicks, (set, ring_, n) => dial(s, set, ring_, n))
}
// push is a key or a knob's push going down or up. "top" and "bottom" are the two soft keys, "talk" the transmit key on the stick.
export function push(u: Unit, s: Suite, w: World, key: string, down: boolean): void {
  if (key === 'talk') { u.talking = down && u.powered; return }
  if (!works(u, s)) return
  const at = key === 'top' ? 0 : key === 'bottom' ? 1 : null
  if (down) {
    u.pressed[key] = { since: s.time, used: false }
    const one = at === null ? null : soft(u, s, w)[at]
    if (one) { u.used = s.time; if (one.hold) one.hold(true); else one.press() }
    else if (key === 'menu') { if (u.sheets.length) home(u); else open(u, 'menu') }
    else if (key === 'monitor') monitor(u, s)
    return
  }
  const p = u.pressed[key]
  delete u.pressed[key]
  if (at !== null) { soft(u, s, w)[at]?.hold?.(false); return }
  if (!p || p.used) return
  if (s.time - p.since >= HOLD && held(u, s, key)) return
  if (key === 'volume') s.radio.squelch.com2 = !s.radio.squelch.com2 // opened over the automatic (3-6)
  else if (key === 'transfer') { const nav = u.focus === 'nav' && !u.sheets.length; if (!(nav ? u.failed.nav : u.failed.com)) { swap(s, nav ? 'nav2' : 'com2'); u.looked = -Infinity } }
  else if (key === 'knob') { u.used = s.time; confirm(u, s, w) }
}
// held is what a key does when it is kept down, and whether it does anything.
function held(u: Unit, s: Suite, key: string): boolean {
  if ((key === 'volume' || key === 'transfer') && !u.failed.com) { tune(s, 'com2', 'standby', EMERGENCY, ''); swap(s, 'com2'); u.looked = -Infinity; return true }
  if (key === 'knob') { u.used = s.time; find(u, u.focus === 'nav' ? 'nav' : 'com'); return true }
  return false
}
function monitor(u: Unit, s: Suite): void { // of the radio the knob is on (3-11, 4-6)
  if (u.focus === 'nav' && !u.sheets.length) { u.monitor.nav = !u.monitor.nav; u.used = s.time } else u.monitor.com = !u.monitor.com
  u.looked = -Infinity
}

// hears is what it gives the audio panel: which COM frequency is listened to and whether the station's letters are heard.
export const hears = (u: Unit, s: Suite): { frequency: number; open: boolean; letters: boolean } => ({ frequency: s.radio.tuned.com2[listening(u)], open: !s.radio.squelch.com2, letters: s.radio.morse.nav2 && !u.monitor.nav && decoded(u, s) })
export function draw(c: Context, u: Unit, s: Suite, w: World, _k: Kit): void { paint(c, u, s, w, starting(u, s), LEAVE) }
