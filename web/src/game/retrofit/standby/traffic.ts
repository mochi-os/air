// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The GI 275's Traffic page (187 to 204) and its lightning page (169 to 173): both show
// what is about the aircraft on rings, with the nose at the top.

import type { Contact } from '../../garmin/traffic'
import { box, type Context, D, FOOT, INK, line, put, width, write } from '../paint'
import { style } from '../symbols'
import type { Widget } from '../touch'
import { near, speed } from '../units'
import { MIDDLE, own, press, TONE } from './glass'
import { type At, focused, headed, located, nose, type Unit, written } from './state'

const RING = 160, RADIUS = 164
export const TEST = 10 // s (200)
// The heights each filter lets through, feet above and below (191).
const HEIGHTS: Record<Unit['traffic']['filter'], [number, number]> = { Normal: [2700, -2700], Above: [9000, -2700], Below: [2700, -9000], Unrestricted: [9900, -9900] }
export const FILTERS = Object.keys(HEIGHTS) as Unit['traffic']['filter'][]
const NAMES: Record<Unit['traffic']['filter'], string> = { Normal: 'NML', Above: 'ABV', Below: 'BLW', Unrestricted: 'UNR' }
export const testing = (x: At): boolean => x.s.time - x.u.tested.traffic < TEST

interface Shown { contact: Contact; group: boolean }
// about is what the page has to show: by the filter, and those close together as one where the pilot wants that (199).
export function shown(x: At): Shown[] {
  const { s, u } = x, [above, below] = HEIGHTS[u.traffic.filter]
  if (testing(x)) return pattern(x)
  if (!s.receiving || !u.traffic.display || !located(u)) return []
  const rank = { advisory: 0, near: 1, other: 2 }, all = s.contacts.filter((n) => n.level !== 'other' || n.height === null || (n.height <= above * FOOT && n.height >= below * FOOT)).sort((a, b) => rank[a.level] - rank[b.level] || a.distance - b.distance)
  const out: Shown[] = []
  for (const contact of all) {
    const other = u.traffic.grouping ? out.find((o) => { const dx = o.contact.distance * Math.sin(o.contact.bearing) - contact.distance * Math.sin(contact.bearing), dy = o.contact.distance * Math.cos(o.contact.bearing) - contact.distance * Math.cos(contact.bearing); return (Math.hypot(dx, dy) * RING) / u.traffic.range < 13 }) : undefined
    if (other) other.group = true; else out.push({ contact, group: false })
  }
  return out
}
// pattern is what a test puts up: one of each kind.
function pattern(x: At): Shown[] {
  const one = (level: Contact['level'], clock: number, share: number, height: number, trend: -1 | 0 | 1): Shown => ({ group: false, contact: { identifier: `TEST ${level}`, level, place: x.s.flight.place, distance: share * x.u.traffic.range, bearing: nose(x.u, x.s) + clock * D, relative: clock * D, height: height * 30.48, trend, track: null, speed: 0 } })
  return [one('advisory', -90, 0.6, -2, 1), one('near', 35, 0.65, 10, -1), one('other', 60, 0.8, -10, 0)]
}
const spot = (x: At, n: Contact): { x: number; y: number; beyond: number | null } => {
  const angle = n.bearing - nose(x.u, x.s), r = Math.min(RADIUS, (n.distance / x.u.traffic.range) * RING)
  return { x: MIDDLE + r * Math.sin(angle), y: MIDDLE - r * Math.cos(angle), beyond: (n.distance / x.u.traffic.range) * RING > RADIUS ? angle : null }
}
function target(c: Context, x: At, o: Shown): void {
  const { s, u } = x, n = o.contact, at = spot(x, n), colour = n.level === 'advisory' ? TONE.yellow : INK.white, turn = n.track === null ? null : n.track - nose(u, s)
  if (at.beyond !== null && n.level !== 'advisory') return // only a warning is held at the ring (194)
  if (u.traffic.motion !== 'none' && n.track !== null && n.speed > 5) {
    // where it goes over the ground, or against this aircraft
    const f = s.flight, east = n.speed * Math.sin(n.track) - (u.traffic.motion === 'relative' ? f.speed * Math.sin(f.track) : 0), north = n.speed * Math.cos(n.track) - (u.traffic.motion === 'relative' ? f.speed * Math.cos(f.track) : 0)
    const way = Math.atan2(east, north) - nose(u, s), r = Math.min(120, (Math.hypot(east, north) * u.traffic.seconds * RING) / u.traffic.range)
    line(c, [[at.x, at.y], [at.x + r * Math.sin(way), at.y - r * Math.cos(way)]], colour, 3)
  }
  if (n.identifier === u.chosen) { c.beginPath(); c.arc(at.x, at.y, 20, 0, 7); c.fillStyle = '#5c54b8'; c.fill() }
  c.save()
  c.translate(at.x, at.y)
  if (turn !== null) c.rotate(turn)
  style(s.profile.rotor, 18, 19).symbols[n.level](c, 19, { colour, lit: false, pointed: turn !== null, beyond: at.beyond === null ? null : at.beyond - (turn ?? 0) })
  c.restore()
  if (n.height !== null) {
    const hundreds = Math.round(n.height / 30.48), over = hundreds > 0 || (hundreds === 0 && n.height >= 0)
    write(c, `${over ? '+' : '−'}${String(Math.abs(hundreds)).padStart(2, '0')}${o.group ? '*' : ''}`, at.x, at.y + (over ? -23 : 23), 20, colour, 'center')
  } else if (o.group) write(c, '*', at.x + 14, at.y - 12, 20, colour)
  if (n.trend) write(c, n.trend > 0 ? '↑' : '↓', at.x + 19, at.y, 22, colour, 'center')
}

const kind = (category: string): string => (category === 'Rotor' ? 'Rotorcraft' : `${category} ACFT`)
export const banner = (x: At): Contact | null => shown(x).find((o) => o.contact.identifier === x.u.chosen)?.contact ?? null
export function paint(c: Context, x: At): void {
  const { s, u } = x, f = s.flight, all = shown(x), warned = all.some((o) => o.contact.level === 'advisory'), told = banner(x)
  c.fillStyle = '#363e44'
  c.fillRect(0, 0, 480, 480)
  c.beginPath()
  c.arc(MIDDLE, MIDDLE, RADIUS, 0, 7)
  c.fillStyle = INK.black
  c.fill()
  c.beginPath()
  c.arc(MIDDLE, MIDDLE, RING, 0, 7)
  c.strokeStyle = INK.white
  c.lineWidth = 2.4
  c.stroke()
  for (let k = 0; k < 12; k++) for (const [r, size] of [[RING, 5], [RING / 2, 2]]) { c.beginPath(); c.arc(MIDDLE + r * Math.sin(k * 30 * D), MIDDLE - r * Math.cos(k * 30 * D), size, 0, 7); c.fillStyle = INK.white; c.fill() }
  own(c, s.profile.rotor)
  for (const o of [...all].reverse()) target(c, x, o)
  const half = near(u.traffic.range / 2, u.units), wide = width(c, `${half.text}${half.unit}`, 17) + 6
  box(c, MIDDLE + 88 - wide / 2, MIDDLE + 26, wide, 23, 3, INK.black, INK.white, 1.4)
  put(c, half, MIDDLE + 88, MIDDLE + 38, 18, INK.white, 'center')
  // the state of it down the left of the ring (192)
  const rows: [string, string, number][] = [['ALT:', NAMES[u.traffic.filter], 144], ['ADS:', !u.traffic.display ? 'Off' : f.grounded ? 'On\n+SURF' : 'On', 216]]
  for (const [name, value, y] of rows) {
    line(c, [[22, y - 26], [74, y - 26]], '#7f8a93', 1.2)
    write(c, name, 48, y - 9, 19, TONE.label, 'center')
    value.split('\n').forEach((t, i) => write(c, t, 47, y + 13 + i * 20, 19, INK.white, 'center'))
  }
  if (u.traffic.motion !== 'none') { write(c, 'Motion:', 96, 393, 19, TONE.label, 'center'); write(c, `${u.traffic.motion === 'absolute' ? 'ABS' : 'REL'}−${u.traffic.seconds < 60 ? `${u.traffic.seconds}sec` : `${u.traffic.seconds / 60}min`}`, 164, 416, 19, INK.white, 'center') }
  write(c, headed(u) ? 'HDG ↑' : 'TRK ↑', 330, 416, 19, INK.white, 'center')
  if (told) {
    write(c, 'TRK:', 212, 24, 18, TONE.label, 'right'); put(c, written(u, s, told.track), 220, 24, 19, INK.white)
    // how fast it closes, along the line between
    const g = told.bearing, closing = f.speed * Math.cos(f.track - g) - told.speed * Math.cos((told.track ?? f.track) - g)
    write(c, 'CR:', 186, 45, 18, TONE.label, 'right'); put(c, speed(closing, u.units), 192, 45, 19, INK.white)
    write(c, 'GS:', 272, 45, 18, TONE.label, 'right'); put(c, speed(told.speed, u.units), 278, 45, 19, INK.white)
    write(c, `${told.identifier}${told.category ? ` ${kind(told.category)}` : ''}`, MIDDLE, 66, 18, '#8f86ff', 'center')
  } else if (warned) write(c, 'TRAFFIC', MIDDLE, 24, 25, TONE.yellow, 'center', 600)
  if (testing(x)) write(c, 'TEST', 114, 78, 20, INK.white, 'center')
  const word = !located(u) ? 'UNAVAIL' : !s.receiving ? 'STANDBY' : ''
  if (word && !testing(x)) { box(c, MIDDLE - 70, MIDDLE - 78, 140, 38, 3, INK.black, TONE.yellow, 1.6); write(c, word, MIDDLE, MIDDLE - 58, 25, TONE.yellow, 'center', 600) }
}
// keys are its range, and what a finger on the ring picks out for the banner (189).
export function keys(x: At, set: () => void): Widget[] {
  const { u } = x
  return [
    { kind: 'zone', x: MIDDLE - RADIUS, y: MIDDLE - RADIUS, w: 2 * RADIUS, h: 2 * RADIUS, name: 'targets', tap: (across, down) => {
      const hit = shown(x).map((o) => ({ o, at: spot(x, o.contact) })).map(({ o, at }) => ({ o, off: Math.hypot(at.x - (across + MIDDLE - RADIUS), at.y - (down + MIDDLE - RADIUS)) })).sort((a, b) => a.off - b.off)[0]
      u.chosen = hit && hit.off < 30 && hit.o.contact.identifier !== u.chosen ? hit.o.contact.identifier : ''
    } },
    press('range', 345, 330, 105, 44, { value: near(u.traffic.range, u.units), size: 25, tint: INK.white, bright: focused(u) === 'range' }, set),
  ]
}

// ---- the lightning ----

const LARGE = 163
// storms is the Stormscope's page. Air has no lightning, so its rings are always empty (169).
export function storms(c: Context, x: At): void {
  const { u } = x, arc = u.storm.view === 'arc', y = arc ? 372 : 246, r = arc ? 288 : LARGE, from = arc ? -150 : 0, to = arc ? -30 : 360
  write(c, 'Stormscope®', MIDDLE, 34, 25, INK.white, 'center')
  write(c, headed(u) ? 'HDG UP' : 'TRK UP', MIDDLE, 60, 23, INK.white, 'center')
  for (const k of [1, 0.5]) { c.beginPath(); c.arc(MIDDLE, y, r * k, from * D, to * D); if (arc && k === 1) c.lineTo(MIDDLE, y); c.strokeStyle = INK.white; c.lineWidth = 2.4; if (arc && k === 1) c.closePath(); c.stroke() }
  const half = near(u.storm.range / 2, u.units), across = arc ? MIDDLE : MIDDLE - LARGE / 2, up = arc ? y - r / 2 : MIDDLE - 14
  box(c, across - 22, up - 13, 44, 26, 3, INK.black, INK.white, 1.4)
  write(c, half.text, across, up + 1, 19, INK.white, 'center')
  own(c, x.s.profile.rotor, MIDDLE, y)
  write(c, 'Rate:', 104, 420, 23, TONE.label); write(c, '0', 164, 420, 23, INK.white)
  write(c, 'Mode:', 236, 420, 23, TONE.label); write(c, u.storm.mode, 308, 420, 23, INK.white)
}
export const strikes = (x: At, set: () => void): Widget[] => [
  press('range', 6, 208, 108, 44, { value: near(x.u.storm.range, x.u.units), size: 25, tint: INK.white, bright: focused(x.u) === 'range' }, set),
  press('Clear', 364, 256, 116, 60, { label: 'Clear\nStrikes', size: 24 }), // with none there are none to clear
]
