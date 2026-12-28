// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Every page of the map side by its name, with the home page they are all reached from,
// every window of either side by its own, and what the knobs do on a page.
// (190-01717-10 Rev U, 1-21 to 1-24, 5-4, 5-5.)

import { RANGES } from '../chart'
import { box, fall } from '../paint'
import { key, type Layout, zone } from '../touch'
import { advisory, stops, strip } from './frame'
import * as hazard from './hazards'
import * as map from './map'
import * as route from './plan'
import * as flight from './menus'
import { closing } from './power'
import { page, type Page, type Room, visit } from './state'
import * as system from './system'
import * as extra from './utilities'
import * as waypoint from './waypoints'
import { FOOTER, type Choices, type Entries, type Menus, type Questions, STRIP } from './windows'
import * as sky from './weather'

// ---- home ----

const APPS: [string, string, string][] = [['Map', 'mapped', 'map'], ['Traffic', 'traffic', 'traffic'], ['Terrain', 'terrain', 'terrain'], ['Charts', 'chart', 'charts'], ['Flight Plan', 'plan', 'plan'], ['Weather', 'weather', 'weather'], ['Waypoint Info', 'waypoint', 'waypoint'], ['Music', 'headset', 'music'], ['Video', 'display', 'video'], ['Emergency', 'advisory', 'emergency'], ['System', 'system', 'system']]
export const grain = (w: number, h: number) => zone(0, 0, w, h, { name: 'ground', paint: (c) => { box(c, 0, 0, w, h, 0, fall(c, 0, h, '#3b444d', '#1d2329')); for (let y = 3; y < h; y += 5) box(c, 0, y, w, 1, 0, y % 3 ? 'rgba(255,255,255,0.03)' : 'rgba(0,0,0,0.12)') } })
function home(r: Room): Layout {
  const { u } = r, across = r.wide > 600 ? 5 : 4, each = 116, gap = (r.wide - across * each) / (across + 1)
  return { widgets: [
    grain(r.wide, STRIP),
    ...APPS.map(([name, sign, to], i) => key(gap + (i % across) * (each + gap), 24 + Math.floor(i / across) * 142, each, 124, name, () => visit(u, to), { sign, size: 17, large: 58 })),
    ...advisory(r, 5, FOOTER),
    key(r.wide - 76, FOOTER, 70, 77, 'Resize', () => { u.split = u.split === 'narrow' ? 'wide' : 'narrow' }, { sign: u.split === 'narrow' ? 'split' : 'full', size: 16 }),
    strip(r),
  ] }
}

// ---- the names ----

const PAGES: Record<string, Page> = { home, map: map.mapped, 'map/setup': map.setup, airspace: map.airspace, traffic: hazard.traffic, terrain: hazard.terrain,
  weather: sky.weather, 'weather/broadcast': sky.datalink, 'weather/sirius': sky.datalink, 'weather/connext': sky.datalink, 'weather/scope': sky.scope, 'weather/radar': sky.radar, 'weather/sirius/status': sky.sirius, 'weather/connext/status': sky.iridium, 'weather/connext/settings': sky.requests,
  'system/broadcast': sky.broadcast, 'broadcast/reports': sky.reports, 'broadcast/stations': sky.stations,
  plan: route.plan, waypoint: waypoint.groups, 'waypoint/airport': waypoint.waypoint, 'waypoint/fix': waypoint.waypoint, 'waypoint/vor': waypoint.waypoint, 'waypoint/point': waypoint.waypoint, 'waypoint/ndb': waypoint.waypoint, find: waypoint.finder,
  charts: extra.charts, music: extra.music, 'music/browse': extra.browse, video: extra.video, emergency: extra.emergency,
  system: system.system, 'system/status': system.status, 'system/copyrights': system.copyrights, 'system/update': system.update, 'system/connected': system.connected, 'system/setup': system.setup, 'system/units': system.units, 'system/backlight': system.backlight, 'system/crew': system.crew,
  'system/stream': system.stream, 'system/logs': system.logs, 'system/hours': system.hours, advisories: system.advisories,
}
export const MENUS: { map: Menus; flight: Menus } = { map: { ...map.MENUS, ...hazard.MENUS, ...sky.MENUS, ...route.MENUS, ...waypoint.MENUS, ...extra.MENUS, ...system.MENUS, display: closing }, flight: { ...flight.MENUS, display: closing } }
export const CHOICES: Choices = { ...flight.CHOICES, ...map.CHOICES, ...hazard.CHOICES, ...sky.CHOICES, ...route.CHOICES, ...waypoint.CHOICES, ...extra.CHOICES, ...system.CHOICES }
export const ENTRIES: Entries = { ...flight.ENTRIES, ...map.ENTRIES, ...sky.ENTRIES, ...waypoint.ENTRIES, ...extra.ENTRIES, ...system.ENTRIES }
export const QUESTIONS: Questions = { ...map.QUESTIONS, ...extra.QUESTIONS, ...system.QUESTIONS,
  refused: (_, title) => ({ title, words: 'The value entered is not valid', keys: [{ words: 'OK', press: () => undefined }] }),
}
export const names = Object.keys(PAGES)
export const paged = (r: Room): Layout => (PAGES[page(r.u)] ?? home)(r)
export { alerted, forget } from './hazards'
export { listen } from './utilities'
export { advise } from './system'
// zoom is the inner knob, or two fingers, on a page that has a range: a positive click is a longer one. It answers false for one that has none.
export function zoom({ u, s }: Room, clicks: number): boolean {
  const at = page(u), o = u.setup
  if (at === 'map') map.zoomed(u, s, clicks)
  else if (at === 'traffic') o.traffic.range = hazard.stepped(hazard.AROUND, o.traffic.range, clicks)
  else if (at === 'terrain') o.terrain.range = hazard.stepped(hazard.GROUND, o.terrain.range, clicks)
  else if (/^weather\/(broadcast|sirius|connext)$/.test(at)) sky.ranged(u, s, clicks)
  else if (at === 'weather/scope') o.scope.range = hazard.stepped(sky.STORMS, o.scope.range, clicks)
  else if (at === 'weather/radar') u.antenna.range = hazard.stepped(sky.SWEEPS, u.antenna.range, clicks)
  else if (/^waypoint\/(airport|fix|vor|ndb)$/.test(at)) u.span = hazard.stepped(RANGES, u.span, clicks)
  else return false
  return true
}
// shortcut is the outer knob: it goes along the names in the bar, from page to page.
export function shortcut({ u }: Room, clicks: number): void {
  const all = stops(u).map(([, to]) => to), at = all.indexOf(page(u)), to = all[at < 0 ? (clicks > 0 ? 0 : all.length - 1) : Math.min(all.length - 1, Math.max(0, at + clicks))]
  if (to !== page(u)) { u.trail = ['home']; visit(u, to) }
}
