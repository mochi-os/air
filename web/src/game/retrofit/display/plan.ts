// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The active flight plan as the navigator flies it: every leg with the three columns the
// pilot has chosen, its procedures and airways under their own headings, and the descent
// to the next altitude at the foot. It is only read here: the navigator is where it is
// changed.
// (190-01717-10 Rev U, 5-39 to 5-46.)

import type { Database } from '../../garmin/database'
import { targets, trip, vertical } from '../../garmin/guidance'
import { at, signed } from '../../garmin/path'
import type { Leg, Loaded } from '../../garmin/plan'
import { box, type Context, D, decimals, FOOT, INK, line, put, shape, width, write } from '../paint'
import { here } from '../suite'
import { key, type Layout, type List, type Widget, words, zone } from '../touch'
import { altitude, angle, climb, distance, type Figure, hour, span, speed } from '../units'
import { foot, ground, list } from './frame'
import type { Room } from './state'
import { type Choices, menu, type Menus, opens, setting, STRIP, toggle } from './windows'
import { cased, icon, show } from './waypoints'

const MOST = 100 // legs shown (5-39)
const COLUMNS: Record<string, string> = { ALT: 'Altitude Constraint', CUM: 'Cumulative Distance', DIS: 'Distance', DTK: 'Desired Track', ETA: 'Est. Time of Arrival', ETE: 'Est. Time En Route', FPA: 'Flight Path Angle', SPD: 'Speed Constraint' }
const DEFAULTS = ['DTK', 'DIS', 'CUM']
const ROLES: Record<string, string> = { initial: 'iaf', final: 'faf', missed: 'map' }
const HEADER = 66, ROW = 66, RULE = '#59616a'

// Line is one row of the list: a procedure's heading, an airway's, or a leg.
type Line = { kind: 'procedure'; text: string; airport: string } | { kind: 'airway'; text: string; shut: boolean } | { kind: 'leg'; leg: Leg; index: number; along: boolean }
export function lines(r: Room): Line[] {
  const { u, s } = r, n = s.navigator, plan = n.plan, out: Line[] = [], legs = n.legs.slice(0, MOST), active = legs.findIndex((l) => l.key === n.active)
  const of: Record<string, [string, Loaded | null]> = { departure: ['Departure', plan.departure], arrival: ['Arrival', plan.arrival], approach: ['Approach', plan.approach] }
  let segment = '', airway = ''
  legs.forEach((leg, index) => {
    const own = leg.segment === 'missed' ? 'approach' : leg.segment
    if (own !== segment) { segment = own; airway = ''; const [title, loaded] = of[own] ?? []; if (loaded) out.push({ kind: 'procedure', text: `${title} – ${loaded.airport} ${loaded.name}${loaded.transition && own !== 'approach' ? `.${loaded.transition}` : ''}`, airport: loaded.airport }) }
    const road = own === 'enroute' ? leg.airway : ''
    let last = index
    while (road && legs[last + 1]?.airway === road && legs[last + 1].segment === leg.segment) last++
    const shut = !!road && u.setup.collapsed && !(active >= 0 && legs[active].airway === road && legs[active].segment === 'enroute' && active <= last)
    if (road && road !== airway) out.push({ kind: 'airway', text: `Airway – ${road}.${legs[last].name}`, shut })
    airway = road
    if (!shut || index === last) out.push({ kind: 'leg', leg, index, along: !!road })
  })
  return out
}

// bars is a leg's altitude or speed with the lines that say which way it binds.
function bars(c: Context, rule: string, text: Figure, x: number, y: number, ink: string): void {
  const wide = width(c, text.text, 17) + width(c, text.unit, 11) + 3
  put(c, text, x, y, 17, ink, 'right')
  if (rule !== 'below') line(c, [[x - wide, y + 12], [x, y + 12]], ink, 1.5)
  if (rule !== 'above') line(c, [[x - wide, y - 12], [x, y - 12]], ink, 1.5)
}
const NONE = '____'
interface Known { track: number | null; length: number | null; total: number | null; time: number | null; whole: number | null; angle: number | null; invalid: boolean }
// known is what there is to say of each leg: nothing of one already flown but its track.
export function known(r: Room): Known[] {
  const n = r.s.navigator, place = here(r.s), ahead = trip(n, place), down = targets(n, place), now = n.legs.findIndex((l) => l.key === n.active)
  return n.legs.map((leg, i) => {
    const t = ahead.find((x) => x.index === i), before = ahead.find((x) => x.index === i - 1), own = n.stretches[i]?.own ?? n.stretches[i]?.pieces[0] ?? null, target = down.find((x) => x.index === i)
    return {
      track: own ? at(own, 0).course : leg.course ?? null, length: t ? t.distance - (before?.distance ?? 0) : null, total: t?.distance ?? null, whole: t?.time ?? null, time: t?.time != null ? t.time - (before?.time ?? 0) : null,
      angle: target ? -target.angle : leg.slope && leg.segment === 'approach' ? -leg.slope : null, invalid: !!leg.chosen && i >= now && now >= 0 && !target && leg.chosen.rule !== 'above' && leg.chosen.altitude > place.place.altitude + 100 * FOOT,
    }
  })
}
function cell(c: Context, r: Room, name: string, leg: Leg, k: Known, x: number, y: number, live: boolean): void {
  const { s, u } = r, room = u.setup.units, ink = live ? INK.magenta : INK.white, say = (f: Figure) => put(c, f, x, y, 17, ink, 'right'), clock = u.setup.clock
  if (name === 'ALT') {
    const l = leg.chosen ?? leg.limit, own = leg.chosen ? (vertical(s.navigator, here(s))?.target.leg.key === leg.key ? INK.magenta : INK.cyan) : INK.white
    if (!l) { write(c, NONE, x, y, 17, INK.white, 'right'); return }
    if (l.rule === 'between' && l.floor !== undefined) { bars(c, 'below', altitude(l.altitude, room), x, y - 11, own); bars(c, 'above', altitude(l.floor, room), x, y + 11, own) } else bars(c, l.rule, altitude(l.altitude, room), x, y, own)
    if (k.invalid) { line(c, [[x - 58, y - 12], [x, y + 12]], own, 1.6); line(c, [[x - 58, y + 12], [x, y - 12]], own, 1.6) }
    // the pencil: the pilot's own figure and not the chart's
    if (leg.chosen && (!leg.limit || Math.abs(leg.limit.altitude - leg.chosen.altitude) > 1)) { line(c, [[x - 2, y + 24], [x - 9, y + 17]], '#9fd0f0', 3); shape(c, [[x - 12, y + 14], [x - 11, y + 18], [x - 8, y + 15]], INK.white) }
  } else if (name === 'SPD') { if (leg.speed) bars(c, 'below', speed(leg.speed, room), x, y, INK.white); else write(c, NONE, x, y, 17, INK.white, 'right') }
  else if (name === 'DTK') say(k.track === null ? { text: '___°', unit: '' } : angle(k.track, s.variation, room))
  else if (name === 'DIS' || name === 'CUM') { const f = distance(name === 'DIS' ? k.length : k.total, room); say(k.total === null ? { text: NONE, unit: f.unit } : f) }
  else if (name === 'ETE') say(k.time === null ? { text: '__:__', unit: '' } : { text: span(k.time), unit: '' })
  else if (name === 'ETA') say(k.whole === null ? { text: '__:__', unit: '' } : hour(s.flight.time + k.whole, { kind: clock.form, offset: clock.offset }))
  else say(k.angle === null ? { text: '_.__°', unit: '' } : { text: `${decimals(k.angle / D, 2)}°`, unit: '' })
}
const waypoint = (d: Database | null, leg: Leg) => (leg.place && leg.kind !== 'runway' && leg.kind !== 'point' ? d?.named(leg.name, leg.place).filter((e) => Math.abs(signed(e.longitude - leg.place!.longitude)) < 0.01 && Math.abs(e.latitude - leg.place!.latitude) < 0.01)[0] : undefined)

export function plan(r: Room): Layout {
  const { u, s, w } = r, n = s.navigator, rotor = s.profile.rotor, all = lines(r), facts = known(r), down = vertical(n, here(s)), room = u.setup.units, base = STRIP - 83, shown = down ? 88 : 0, wide = r.wide - 12, inner = wide - 14, first = Math.min(190, inner * 0.4)
  const column = (inner - first - 6) / 3, right = (i: number) => first + (i + 1) * column + 2, top = 56, high = base - top - shown - 6
  const out: Widget[] = [ground(r, 'Active Flight Plan', 'plan')], made: Widget[] = [], spots: Record<number, number> = {}
  let y = 0
  for (const l of all) {
    const from = y
    if (l.kind !== 'leg') {
      const airport = l.kind === 'procedure' ? w.database?.named(l.airport, s.flight.place).find((e) => e.kind === 'airport' || e.kind === 'heliport') : undefined
      made.push(zone(0, from, inner, HEADER - 4, { name: `heading ${l.text}`, paint: (c) => {
        box(c, 0, 0, inner, HEADER - 4, 6, '#0d0f12', RULE, 1.4)
        const space = inner - (l.kind === 'procedure' ? 110 : 20), text = l.kind === 'airway' && l.shut ? `${l.text} (collapsed)` : l.text, size = Math.min(19, (19 * space) / width(c, text, 19))
        write(c, text, 10 + space / 2, HEADER / 2 - 2, size, INK.white, 'center')
      } }))
      if (l.kind === 'procedure') made.push(key(inner - 98, from + 3, 94, HEADER - 10, 'APT Info', airport ? () => show(r, airport) : null, { size: 18, name: `APT Info ${l.text}` }))
      y += HEADER
      continue
    }
    const { leg, index } = l, live = leg.key === n.active, entry = waypoint(w.database, leg), left = l.along ? 14 : 0, k = facts[index]
    spots[index] = from + (ROW - 4) / 2
    made.push(key(left, from, first - left, ROW - 4, '', entry ? () => show(r, entry) : null, { name: `leg ${index} ${leg.name}`, ink: INK.white }))
    made.push(zone(0, from, inner, ROW - 4, { name: `row ${index}`, words: leg.name, paint: (c) => {
      const role = ROLES[leg.role ?? ''] ?? '', mark = leg.kind === 'runway' || leg.kind === 'point' ? 'fix' : leg.kind, title = entry?.name ? cased(entry.name) : ''
      const size = Math.min(21, (21 * (first - left - (role ? 62 : 36))) / width(c, leg.name, 21))
      write(c, leg.name, left + 10, 21, size, live ? INK.magenta : INK.white)
      if (role) write(c, role, first - 28, 21, 15, INK.white, 'right')
      if (leg.place) icon(c, mark, 13, [first - 15, 20], rotor)
      write(c, title.slice(0, 20), left + 10, 45, 14, INK.white)
      box(c, first + 3, 0, inner - first - 3, ROW - 4, 5, '#050608', RULE, 1)
      u.setup.columns.forEach((name, i) => { if (i) line(c, [[right(i - 1) + 3, 8], [right(i - 1) + 3, ROW - 12]], RULE, 1); cell(c, r, name, leg, k, right(i) - 4, (ROW - 4) / 2, live) })
      if (l.along) line(c, [[5, -4], [5, ROW - 4]], '#c8d0d8', 2.4)
    } }))
    y += ROW
  }
  // the leg being flown: an arrow from the one before it down to it
  const live = n.legs.findIndex((l) => l.key === n.active)
  if (live > 0 && spots[live] !== undefined && spots[live - 1] !== undefined) {
    const a = spots[live - 1], b = spots[live]
    made.push(zone(0, a, 14, b - a + 8, { name: 'flown', paint: (c) => { line(c, [[8, 0], [2, 4], [2, b - a - 4], [6, b - a]], INK.magenta, 3); shape(c, [[13, b - a], [5, b - a - 6], [5, b - a + 6]], INK.magenta) } }))
  }
  const lists: List[] = all.length ? [list('plan', 6, top, wide, high, y, made)] : []
  if (!all.length) out.push(words(r.wide / 2, 300, 'No Active Flight Plan', 21, { align: 'center' }), words(r.wide / 2, 334, 'Create a flight plan on the navigator', 17, { align: 'center', ink: INK.label }))
  else out.push(zone(6, 34, wide, 20, { name: 'columns', paint: (c) => u.setup.columns.forEach((name, i) => write(c, name, first + (i + 0.5) * column + 4, 11, 15, INK.label, 'center')) }))
  if (down) out.push(zone(6, base - shown - 2, wide, shown, { name: 'constraint', paint: (c) => {
    const l = down.target.leg.chosen!, end = wide - 12, middle = wide * 0.62
    box(c, 0, 10, wide, shown - 12, 6, '#07090b', '#8b949d', 1.2)
    const title = 'Active VNAV Constraint', broad = width(c, title, 14) + 10
    box(c, 12, 2, broad, 16, 0, '#25282d'); write(c, title, 17, 10, 14, INK.white)
    write(c, down.target.leg.name, 12, 50, 19, INK.white)
    bars(c, l.rule, altitude(down.target.altitude, room), wide * 0.3 + 12, 50, INK.magenta)
    ;([['VS TGT', climb(down.path, room)], ['VS REQ', climb(down.required, room)], ['V DEV', altitude(down.deviation, room)]] as [string, Figure][]).forEach(([name, f], i) => { write(c, name, wide * 0.36, 29 + i * 21, 15, INK.label); put(c, f, middle, 29 + i * 21, 17, INK.white, 'right') })
    const until = down.descent > 0 ? down.time : s.flight.speed > 10 ? down.target.distance / s.flight.speed : null
    write(c, down.descent > 0 ? 'TOD' : 'BOD', middle + 22, 36, 15, INK.label); write(c, until === null ? '__:__' : span(until), end, 36, 17, INK.white, 'right')
    write(c, 'FPA', middle + 22, 62, 15, INK.label); write(c, `${decimals(-down.target.angle / D, 2)}°`, end, 62, 17, INK.white, 'right')
  } }))
  out.push(...foot(r, 'menu:plan'))
  return { widgets: out, lists }
}

export const MENUS: Menus = {
  plan: (r) => { const { u } = r, w = Math.min(r.wide, 512); return menu(r, 'Flight Plan Menu', 210, [key(10, 44, (w - 30) / 2, 74, 'Edit Data Fields', opens(r, 'menu:columns'), { size: 19 }), toggle(20 + (w - 30) / 2, 44, (w - 30) / 2, 74, 'Collapse All\nAirways', u.setup.collapsed, () => { u.setup.collapsed = !u.setup.collapsed })]) },
  columns: (r) => { const { u } = r, w = Math.min(r.wide, 512), each = (w - 40) / 3; return menu(r, 'Edit Data Fields', 290, [...u.setup.columns.map((name, i) => setting(10 + i * (each + 10), 48, each, 78, `Column ${i + 1}`, name, opens(r, `choice:column/${i}`))), key(w / 2 - 65, 206, 130, 78, 'Restore\nDefaults', () => { u.setup.columns = [...DEFAULTS] }, { size: 18 })]) },
}
export const CHOICES: Choices = {
  column: ({ u }, detail) => { const i = Number(detail); return { title: `Column ${i + 1}`, items: Object.entries(COLUMNS).map(([name, title]) => ({ words: name, value: title, chosen: u.setup.columns[i] === name, pick: () => { u.setup.columns = u.setup.columns.map((o, k) => (k === i ? name : o)) } })) } },
}
