// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// An airway loaded into the plan from a waypoint on it (3-84, 3-85, 3-112): the airway,
// where to leave it, and what lies between.

import { geodesic, type Place } from '../../earth'
import type { Airway } from '../../garmin/database'
import { along, follow, type Plan, route } from '../../garmin/plan'
import { INK } from '../paint'
import { key, type Widget, words } from '../touch'
import * as units from '../units'
import { MOST } from './editing'
import { choose, identity, list, off, PAGE, quit, setting, type Sheet, well } from './frame'
import { board, spotted } from './plans'
import { ask, type Desk, leave, type Page, type Spot } from './state'
import { naturally } from './words'

const NEAR = 500 // m that a fix may lie from where the map has the airway bend
// serving is the airways that pass a place, by name.
export const serving = (d: Desk, place: Place): string[] => [...new Set((d.w.database?.ways(place, 4 * NEAR) ?? []).filter((w) => geodesic(w.from, place).distance < NEAR || geodesic(w.to, place).distance < NEAR).map((w) => w.airway))].sort(naturally)
export function airway(d: Desk, p: Page): Sheet {
  const { u } = d, b = board(d, p), entry = route(b.plan).find((l) => l.key === p.about.key), at = entry && spotted(d, entry), old = p.about.source, way: Airway | null = u.airway?.name === p.about.name ? u.airway : null, exit = p.about.kind ?? '', all = at ? serving(d, at.place) : [], x = PAGE.x + 6, w = PAGE.w - 12, third = (w - 16) / 3
  const bare = (plan: Plan): Plan => { // without the airway that this one is to stand in place of
    if (!old || !entry) return plan
    const i = plan.enroute.findIndex((l) => l.key === entry.key) + 1, run = plan.enroute.slice(i).findIndex((l) => l.airway !== old), end = run < 0 ? plan.enroute.length : i + run
    return { ...plan, enroute: plan.enroute.filter((_, k) => k < i || k >= end) }
  }
  const choice = (name: string): void => {
    p.about = { ...p.about, name, kind: '' }
    u.airway = null
    void d.w.database?.airway(name).then((found) => { if (p.about.name === name) u.airway = found })
  }
  const fixes = way?.fixes.filter((f) => f.identifier !== entry?.name) ?? [], far = (place: Place): number => (at ? geodesic(at.place, place).distance : 0), sorted = [...fixes].sort((a, c) => (p.tab === 'name' ? naturally(a.identifier, c.identifier) : far(a.place) - far(c.place)))
  const run = way && entry && exit ? along(way, entry.name, exit) : null, plan = way && entry && exit ? follow(bare(b.plan), entry.key, way, exit) : null, room = plan && route(plan).length <= MOST
  const body = (run ?? sorted).flatMap((f, i): Widget[] => { const spot: Spot = { kind: 'fix', name: f.identifier, title: '', region: f.region, place: f.place }, g = geodesic(at?.place ?? f.place, f.place); return [identity(d, 2, i * 62 + 2, 300, 56, spot, run ? undefined : () => { p.about = { ...p.about, kind: f.identifier } }), ...off(d, 330, i * 62 + 30, g.distance, g.bearing, 23, 110)] })
  const over = p.ask === 'airway' ? choose(d, 'Select Airway', all.map((name) => [name, name] as const), way?.name ?? null, choice) : p.ask === 'exit' ? choose(d, 'Select Exit', sorted.map((f) => [`${f.identifier}   ${units.joined(units.distance(far(f.place), u.settings.units))}`, f.identifier] as const), exit || null, (name) => { p.about = { ...p.about, kind: name } }) : null
  return {
    title: 'Load Airway', sign: 'plan', over,
    widgets: [
      identity(d, x, 50, third, 84, at ?? null), setting(x + third + 8, 50, third, 84, 'Airway', way?.name ?? '______', all.length ? () => ask(d, 'airway') : null), setting(x + 2 * (third + 8), 50, third, 84, 'Exit', exit || '______', way ? () => ask(d, 'exit') : null),
      well(x, 142, w - third - 8, 338), ...(body.length ? [] : [words(x + (w - third) / 2, 300, all.length ? '' : `No airways at ${entry?.name ?? 'waypoint'}`, 24, { align: 'center', ink: INK.grey })]), words(x + 14, 160, run ? 'Sequence' : way ? 'Exit' : '', 19, { ink: INK.label }),
      setting(x + 2 * (third + 8), 142, third, 84, 'Sort', p.tab === 'name' ? 'A–Z' : 'Distance', way && !run ? () => { p.tab = p.tab === 'name' ? '' : 'name' } : null), key(x + 2 * (third + 8), 234, third, 84, 'Select Exit', run ? () => { p.about = { ...p.about, kind: '' } } : null, { size: 24 }),
      key(x + 2 * (third + 8), 368, third, 112, 'Load Airway', plan && room ? () => { b.set(plan); u.airway = null; leave(d) } : null, { size: 27 }),
    ], lists: body.length ? [list(d, 'airway', x + 8, 176, w - third - 24, 300, body)] : [],
    back: () => { u.airway = null; if (p.ask) quit(d)(); else leave(d) },
  }
}
