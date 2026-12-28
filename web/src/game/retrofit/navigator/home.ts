// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The pages that are only signs to touch: Home itself, and the ones it leads to that
// lead on - Utilities, System, Setup, Services, Weather, Waypoint Info and Nearest
// (1-10). Eight stand on a pane; a swipe or the inner ring goes to the next.

import { INK } from '../paint'
import { type Widget, zone } from '../touch'
import { HEAD, PAGE, type Sheet } from './frame'
import { icon } from './icons'
import type { Name } from './pages'
import { type About, type Desk, open, type Page } from './state'

export interface App { name: string; sign: string; page?: Name; about?: About; press?: (() => void) | null; lamp?: boolean }
export function shelf(d: Desk, p: Page, title: string, sign: string, apps: readonly App[], more: Partial<Sheet> = {}): Sheet {
  const panes = Math.max(1, Math.ceil(apps.length / 8)), now = Math.min(panes - 1, Number(p.tab) || 0), gap = 12, w = (PAGE.w - 28 - gap * 3) / 4, h = (PAGE.h - HEAD - 40 - gap) / 2
  const go = (way: number): void => { p.tab = String(Math.max(0, Math.min(panes - 1, now + way))) }
  const widgets: Widget[] = []
  if (panes > 1) widgets.push(zone(PAGE.x, HEAD, PAGE.w, PAGE.h - HEAD, {
    name: `swipe ${now}`, move: () => {
      const f = d.u.touching.finger
      if (!f || f.held || Math.abs(f.x - f.from.x) < 70) return
      f.held = true // one pane to a swipe
      go(f.x < f.from.x ? 1 : -1)
    },
  }))
  apps.slice(now * 8, now * 8 + 8).forEach((a, i) => widgets.push(icon(PAGE.x + 14 + (i % 4) * (w + gap), HEAD + 6 + Math.floor(i / 4) * (h + gap), w, h, a.name, a.sign, a.press === undefined ? () => open(d, a.page!, { ...a.about }) : a.press, { size: 25, lamp: a.lamp })))
  if (panes > 1) widgets.push(zone(PAGE.x + PAGE.w / 2 - 60, PAGE.h - 34, 120, 32, {
    name: 'panes', press: () => { p.tab = String((now + 1) % panes) },
    paint: (c) => { for (let k = 0; k < panes; k++) { c.beginPath(); c.arc(60 + (k - (panes - 1) / 2) * 24, 18, k === now ? 7 : 6, 0, 7); c.fillStyle = k === now ? INK.cyan : INK.white; c.fill() } },
  }))
  return { title, sign, widgets, turn: panes > 1 ? (_, clicks) => go(Math.sign(clicks)) : undefined, ...more }
}

// closed are the signs that go grey in demo mode (10-3).
const closed = (d: Desk, apps: App[]): App[] => (d.u.demo ? apps.map((a) => (['Traffic', 'Weather', 'Services'].includes(a.name) ? { ...a, press: null } : a)) : apps)
export const home = (d: Desk, p: Page): Sheet => shelf(d, p, 'Home', 'home', closed(d, [
  { name: 'Map', sign: 'globe', page: 'map' }, { name: 'Traffic', sign: 'traffic', page: 'traffic' }, { name: 'Terrain', sign: 'terrain', page: 'terrain' }, { name: 'Weather', sign: 'weather', page: 'sources' },
  { name: 'Default NAV', sign: 'dial', page: 'needles' }, { name: 'Flight Plan', sign: 'plan', page: 'plan' }, { name: 'PROC', sign: 'procedure', page: 'procedures' }, { name: 'Nearest', sign: 'nearest', page: 'nearest' },
  { name: 'Waypoint Info', sign: 'waypoint', page: 'waypoints' }, { name: 'Services', sign: 'services', page: 'services' }, { name: 'Utilities', sign: 'utilities', page: 'utilities' }, { name: 'System', sign: 'system', page: 'system' }, { name: 'Emergency', sign: 'emergency', page: 'emergency' },
]), d.u.demo ? { first: { words: 'Demo', sign: 'demo', press: () => open(d, 'demo') } } : {})
export const sources = (d: Desk, p: Page): Sheet => shelf(d, p, 'Weather', 'weather', [
  { name: 'FIS-B Weather', sign: 'antenna', page: 'weather', about: { source: 'broadcast' } }, { name: 'SiriusXM Weather', sign: 'satellite', page: 'weather', about: { source: 'satellite' } }, { name: 'Connext Weather', sign: 'link', page: 'weather', about: { source: 'connext' } }, { name: 'Stormscope', sign: 'storm', page: 'weather', about: { source: 'storm' } },
])
export const waypoints = (d: Desk, p: Page): Sheet => shelf(d, p, 'Waypoint Info', 'waypoint', [
  { name: 'Airport', sign: 'airport', page: 'waypoint', about: { kind: 'airport' } }, { name: 'INT', sign: 'fix', page: 'waypoint', about: { kind: 'fix' } }, { name: 'VOR', sign: 'vor', page: 'waypoint', about: { kind: 'vor' } }, { name: 'VRP', sign: 'visual', page: 'waypoint', about: { kind: 'visual' } }, { name: 'NDB', sign: 'ndb', page: 'waypoint', about: { kind: 'ndb' } },
  { name: 'User WPT', sign: 'user', page: 'waypoint', about: { kind: 'user' } }, { name: 'Create WPT', sign: 'create', page: 'create' }, { name: 'Search by Name', sign: 'title', press: () => open(d, 'search', {}, 'Search Name') }, { name: 'Search by City', sign: 'city', press: () => open(d, 'search', {}, 'Search City') },
])
export const nearest = (d: Desk, p: Page): Sheet => shelf(d, p, 'Nearest', 'nearest', ([
  ['Airport', 'airport', 'airport'], ['INT', 'fix', 'fix'], ['VOR', 'vor', 'vor'], ['VRP', 'visual', 'visual'], ['NDB', 'ndb', 'ndb'], ['User WPT', 'user', 'user'], ['Airspace', 'airspace', 'airspace'], ['ARTCC', 'centre', 'centre'], ['FSS', 'station', 'station'], ['WX FREQ', 'vane', 'weather'],
] as const).map(([name, sign, kind]) => ({ name, sign, page: 'near' as const, about: { kind } })))
export const utilities = (d: Desk, p: Page): Sheet => shelf(d, p, 'Utilities', 'utilities', [
  { name: 'VCALC', sign: 'profile', page: 'descent' }, { name: 'Trip Planning', sign: 'suitcase', page: 'trip' }, { name: 'Fuel Planning', sign: 'pump', page: 'fuel' }, { name: 'DALT/TAS/ Winds', sign: 'calculator', page: 'air' }, { name: 'Flight Timers', sign: 'timer', page: 'timers' }, { name: 'RAIM Prediction', sign: 'integrity', page: 'raim' },
  { name: 'Checklists', sign: 'checklist', page: 'checklist' }, { name: 'Scheduled Messages', sign: 'note', page: 'notices' }, { name: 'Logs', sign: 'log', page: 'logs' }, { name: 'CO Monitor', sign: 'gas', page: 'monoxide' },
])
export const system = (d: Desk, p: Page): Sheet => shelf(d, p, 'System', 'system', [
  { name: 'Status', sign: 'chip', page: 'status' }, { name: 'GPS Status', sign: 'satellite', page: 'satellites' }, { name: 'External LRUs', sign: 'boxes', page: 'equipment' }, { name: 'Setup', sign: 'setup', page: 'setup' }, { name: 'Alerts', sign: 'bell', page: 'alerts' }, { name: 'Units', sign: 'ruler', page: 'units' }, { name: 'Audio', sign: 'speaker', page: 'audio' }, { name: 'Backlight', sign: 'light', page: 'light' },
  { name: 'User Fields', sign: 'fields', page: 'fields' }, { name: 'Page Shortcuts', sign: 'slots', page: 'slots' }, { name: 'Connext Setup', sign: 'link', page: 'connext' }, { name: 'Voice Commands', sign: 'voice', press: null },
])
export const services = (d: Desk, p: Page): Sheet => shelf(d, p, 'Services', 'services', [
  { name: 'Music', sign: 'music', page: 'music' }, { name: 'Phone', sign: 'phone', page: 'phone' }, { name: 'SMS Text', sign: 'mail', page: 'text' }, { name: 'Position Reports', sign: 'report', page: 'reports' }, { name: 'Contacts', sign: 'person', page: 'contacts' },
])
