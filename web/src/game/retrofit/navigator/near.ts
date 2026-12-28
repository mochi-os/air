// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The nearest of everything (3-75 to 3-77): waypoints of every kind, airspaces, and those
// to talk to, within 200 NM and the closest first.

import { geodesic } from '../../earth'
import { type Airport, FAR } from '../../garmin/database'
import { INK } from '../paint'
import { key, panel, type Widget, words } from '../touch'
import * as units from '../units'
import { kept, nearest, rows } from './finder'
import { identity, list, off, PAGE, setting, type Sheet, trimmed, well } from './frame'
import { kindred } from './map'
import { limits, sort } from './mapping'
import { channel, offers, offered, station } from './radios'
import { edge, KINDS, lying, tint, watched } from './spaces'
import { airport, type Desk, open, type Page, record, remember, type Spot } from './state'
import { firm, SORTS } from './waypoints'

const TITLES: Record<string, string> = { airport: 'Nearest Airport', fix: 'Nearest INT', vor: 'Nearest VOR', visual: 'Nearest VRP', ndb: 'Nearest NDB', user: 'Nearest User WPT', airspace: 'Nearest Airspace', centre: 'Nearest ARTCC', station: 'Nearest FSS', weather: 'Nearest WX FREQ' }
const longest = (a: Airport): number => a.runways.reduce((m, r) => Math.max(m, r.length), 0)
// fits is whether a field has a runway the pilot can use, by what he has set (2-85).
function fits(d: Desk, p: Spot): boolean {
  const { surface, length } = d.u.settings.nearest, a = airport(d, p)
  if (!a) return false
  if (surface === 'any' && !length) return true
  return a.runways.some((r) => { const k = firm(r.surface); return (length ? r.length >= length : true) && (surface === 'any' || k === surface || (surface === 'soft' && k === 'hard')) })
}
// airfields is the nearest airports by those criteria, the pilot's own among them where he has asked for them.
export const airfields = (d: Desk): Spot[] => kept(d, `fields ${JSON.stringify(d.u.settings.nearest)}`, () => nearest(d, ['airport', 'heliport', ...(d.u.settings.nearest.own ? ['user' as const] : [])], d.s.flight.place, 300).filter((p) => fits(d, p)).slice(0, 25))
const best = (a: Airport): string => { const all = a.procedures.filter((o) => o.kind === 'approach').map((o) => o.guidance); return ([['ils', 'ILS'], ['gps', 'RNAV'], ['localiser', 'LOC'], ['vor', 'VOR'], ['ndb', 'NDB']] as const).find(([k]) => all.includes(k))?.[1] ?? 'VFR' }

export function near(d: Desk, p: Page): Sheet {
  const { u, s } = d, kind = p.about.kind ?? 'airport', set = u.settings.units, x = PAGE.x + 6, w = PAGE.w - 12, inner = w - 24, look = (o: Spot): void => { remember(u, o); open(d, 'waypoint', { kind: kindred(o), spot: o }) }
  const head = (names: readonly (readonly [number, string])[]): Widget[] => names.map(([at, name]) => words(x + 8 + at, 62, name, 18, { ink: INK.label })), top = 50
  const sheet = (out: Widget[], body: Widget[], none: string, high = 0): Sheet => ({ title: TITLES[kind], sign: kind === 'weather' ? 'vane' : kind, widgets: [well(x, top + high, w, 480 - top - high), ...out, ...(body.length ? [] : [words(PAGE.x + PAGE.w / 2, 240, none, 25, { align: 'center', ink: INK.grey })])], lists: body.length ? [list(d, `near ${kind}`, x + 8, top + high + 6, w - 16, 468 - top - high, body)] : [], over: offered(d) })
  const lost = d.w.database ? 'None within 200 NM' : 'No Navigation Database'
  switch (kind) {
    case 'airport': return sheet(head([[280, 'BRG'], [410, 'DIS'], [540, 'APPR'], [660, 'RWY']]), airfields(d).flatMap((o, i) => {
      const g = geodesic(s.flight.place, o.place), a = airport(d, o), y = i * 80 + 2
      return [identity(d, 2, y, 256, 74, o, () => look(o)), ...off(d, 272, y + 37, g.distance, g.bearing, 24, 108), words(540, y + 37, a ? best(a) : '', 24), { ...words(660, y + 37, '', 24), value: units.altitude(a && longest(a) ? longest(a) : null, set) }]
    }), lost, 26)
    case 'airspace': {
      const all = (d.w.database?.airspaces(s.flight.place, FAR) ?? []).filter((a) => watched(d, a)).map((a) => ({ a, far: edge(s.flight.place, a.ring) })).sort((m, n) => m.far - n.far).slice(0, 20).map((o) => lying(d, o.a)).sort((m, n) => m.edge - n.edge)
      return sheet([], all.flatMap((o, i) => {
        const y = i * 80 + 2, [ceiling, floor] = limits(o.space)
        return [key(2, y, 470, 74, '', () => open(d, 'airspace', { name: o.space.identifier }), { name: `space ${o.space.name}` }), words(16, y + 25, trimmed(o.space.name, 32), 24, { ink: INK.cyan }), words(16, y + 55, `${KINDS[sort(o.space)]}   ${floor} - ${ceiling}`, 18), words(490, y + 25, o.words ? (o.inside ? 'Inside' : o.time !== null && o.time < 600 ? 'Ahead' : 'Within 2 NM') : '', 22, { ink: tint(o.words) }), { ...words(490, y + 55, '', 22), value: units.distance(o.edge, set) }, ...(o.time !== null && o.time > 0 && o.time < 600 ? [words(610, y + 55, units.span(o.time), 22)] : [])]
      }), lost)
    }
    case 'centre': return sheet([setting(x + w - 214, 52, 206, 70, 'Filter', 'Auto', null)], [], 'No Data', 76)
    case 'station': return sheet([], [], 'No Data')
    case 'weather': {
      const all = nearest(d, ['airport', 'heliport'], s.flight.place, 200).flatMap((o) => { const a = airport(d, o), f = (a?.frequencies ?? []).filter((q) => /ATIS|ASOS|AWOS|AWIS|WX/.test(q.use.toUpperCase()) && q.value >= 108 && q.value < 137); return f.length ? [{ o, f: f.map((q) => station(q, o.name)) }] : [] }).slice(0, 25)
      return sheet([], all.flatMap(({ o, f }, i) => { const y = i * 80 + 2, g = geodesic(s.flight.place, o.place); return [panel(2, y, 300, 74, { tint: '#0b0e13', name: `facility ${o.name}` }), words(16, y + 26, o.name, 25), words(16, y + 55, trimmed(o.title, 28), 17, { ink: INK.label }), ...off(d, 318, y + 37, g.distance, g.bearing, 24, 108), f.length > 1 ? key(inner - 190, y, 184, 74, 'Multiple FREQ', () => offers(d, f), { size: 22, name: `multiple ${o.name}` }) : channel(d, inner - 190, y, 184, 74, f[0])] }), lost)
    }
    case 'vor': case 'ndb': return sheet([], nearest(d, SORTS[kind].sorts).flatMap((o, i) => {
      const y = i * 80 + 2, g = geodesic(s.flight.place, o.place), r = record(d, o), f = r && 'ranging' in r ? r.frequency : null
      return [identity(d, 2, y, 300, 74, o, () => look(o)), ...off(d, 318, y + 37, g.distance, g.bearing, 24, 108), kind === 'vor' && f ? channel(d, inner - 190, y, 184, 74, { band: 'nav', frequency: Math.round(f * 1000) * 1000, name: `${o.name} VOR` }) : words(inner - 100, y + 37, f ? `${Math.round(f)}.0` : '____._', 26, { align: 'center' })]
    }), lost)
    default: return sheet([], rows(d, nearest(d, SORTS[kind]?.sorts ?? []), inner, look), kind === 'user' ? 'No User Waypoints' : lost)
  }
}
