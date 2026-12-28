// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The charts, music, video and emergency pages. The world has no chart database, no
// satellite radio and no camera, so each shows what the unit shows without one, and its
// settings can be made all the same.
// (190-01717-10 Rev U, 5-34 to 5-38, 5-58 to 5-62, 10-38 to 10-40.)

import { box, craft, fall, INK, line, shape, write } from '../paint'
import type { Suite, World } from '../suite'
import { group, key, type Layout, panel, type Widget, words, zone } from '../touch'
import { foot, framed, ground, list } from './frame'
import { open, page, type Room, type Unit, visit } from './state'
import { type Choices, type Entries, menu, type Menus, opens, type Questions, setting, STRIP, toggle } from './windows'
import { cased, icon } from './waypoints'

// ---- charts ----

const PARTS = ['All', 'Header', 'Planview', 'Profile', 'Minimums'], KIND = { view: 'ChartView', flite: 'FliteCharts' }
// automatic is the field whose chart the page opens with: where the approach loaded goes to, the one the plan came from, or the
// nearest, on the ground or with no plan (5-37).
export function automatic(s: Suite, w: World): string {
  const plan = s.navigator.plan, nearest = () => w.database?.nearest(s.flight.place, ['airport', 'heliport'], 1)[0]?.record.identifier ?? ''
  if (s.flight.grounded || (!plan.destination && !plan.approach)) return nearest()
  return plan.approach?.airport ?? plan.origin?.identifier ?? nearest()
}
// condition is what that choice hangs on: the pilot's own holds until it changes.
export const condition = (s: Suite): string => { const plan = s.navigator.plan; return s.flight.grounded ? 'ground' : plan.approach ? `approach ${plan.approach.airport} ${plan.approach.name}` : plan.destination ? `plan ${plan.origin?.identifier ?? ''}` : '' }
const charted = (r: Room): string => (r.u.picture.airport && r.u.picture.condition === condition(r.s) ? r.u.picture.airport : automatic(r.s, r.w))
export function charts(r: Room): Layout {
  const { u } = r, night = u.setup.chart.night, high = STRIP - 83, name = charted(r)
  return { widgets: [
    zone(0, 0, r.wide, STRIP, { name: 'chart', paint: (c) => {
      box(c, 0, 0, r.wide, STRIP, 0, INK.black)
      box(c, 0, 0, r.wide, high, 0, night ? INK.black : INK.white)
      write(c, name ? `Chart not available for ${name}.` : 'Chart not available.', r.wide / 2, high / 2, 21, night ? INK.white : INK.black, 'center')
      // the aircraft crossed out: there is no chart to place it on (5-38)
      const x = r.wide - 32, y = high - 32, ink = night ? INK.white : INK.black
      c.save(); c.translate(x, y); craft(c, 30, r.s.profile.rotor, night ? INK.black : INK.white, ink); c.restore()
      line(c, [[x - 18, y - 18], [x + 18, y + 18]], ink, 2.4); line(c, [[x - 18, y + 18], [x + 18, y - 18]], ink, 2.4)
    } }),
    ...foot(r, 'menu:charts', [(x, y) => key(x, y, 70, 77, 'Select', opens(r, 'menu:selection'), { sign: 'chart', size: 17 })]),
  ] }
}

// ---- music ----

export const GROUPS = 6, EACH = 5 // of presets (5-58, 5-60)
const NONE = '– – –'
const seeks = (clicks: number) => (c: Parameters<NonNullable<Widget['paint']>>[0]): void => { for (const x of [0, 13]) shape(c, clicks > 0 ? [[25 + x, 20], [37 + x, 30], [25 + x, 40]] : [[48 - x, 20], [36 - x, 30], [48 - x, 40]], INK.white); const at = clicks > 0 ? 53 : 20; line(c, [[at, 20], [at, 40]], INK.white, 3) }
export function music(r: Room): Layout {
  const { u } = r, t = u.tuner, half = r.wide * 0.44, side = half + 14, w = (r.wide - side - 18) / 2, group_ = u.setup.music.group, tuned = (n: number) => () => { t.station = (n + 1000) % 1000 }
  const presets = Array.from({ length: EACH }, (_, i): Widget => {
    const at = group_ * EACH + i, held = t.presets[at] ?? null, k = i < 4 ? i : 5
    return key(side + (k % 2) * (w + 6), 234 + Math.floor(k / 2) * 100, w, 92, held === null ? NONE : String(held), () => { if (held !== null) t.station = held }, { name: `preset ${at}`, size: 24, ink: INK.white, chosen: held !== null && held === t.station })
  })
  return framed(r, 'Music', [
    zone(r.wide - 74, 4, 70, 26, { paint: (c) => { write(c, 'XM', 4, 14, 14, INK.white); for (let i = 0; i < 3; i++) box(c, 30 + i * 12, 18 - i * 3, 9, 6 + i * 3, 1, null, INK.white, 1.2) } }),
    group(6, 44, r.wide - 12, 130, 'Artist / Song'), words(16, 128, 'RADIO ID:', 20),
    group(6, 192, r.wide - 12, 356, 'Channel Selection'), zone(half + 4, 216, 2, 320, { paint: (c) => line(c, [[1, 0], [1, 320]], '#59616a', 1.4) }),
    key(16, 234, half - 24, 92, '', opens(r, 'entry:station'), { value: String(t.station), large: 30, name: 'Channel' }),
    ...[-1, 1].map((n, i) => { const wide = (half - 32) / 2, x = 16 + i * (wide + 8); return [key(x, 334, wide, 92, '', tuned(t.station + n), { name: n < 0 ? 'Channel down' : 'Channel up' }), zone(x + wide / 2 - 37, 350, 74, 60, { name: `seek ${n}`, paint: seeks(n) })] }).flat(),
    key(16, 434, half - 24, 104, 'Browse', () => visit(u, 'music/browse'), { value: u.setup.music.category, size: 17, large: 15 }),
    ...presets, key(side, 434, w, 92, 'Presets', () => { u.setup.music.group = (group_ + 1) % GROUPS }, { value: `${group_ * EACH + 1}–${(group_ + 1) * EACH}`, size: 17, large: 21 }),
    group(6, 562, r.wide - 12, 86, 'Volume'), key(16, 578, 70, 62, '', null, { sign: 'down', name: 'Volume down' }), key(r.wide - 176, 578, 70, 62, '', null, { sign: 'up', name: 'Volume up' }), key(r.wide - 98, 578, 82, 62, 'Mute', null, { lamp: false, size: 18 }),
    zone(96, 578, r.wide - 282, 62, { name: 'volume', paint: (c) => { const end = r.wide - 290; write(c, '0%', 8, 18, 16, INK.dim); shape(c, [[4, 56], [end, 56], [end, 12]], '#1b1f24') } }),
  ], [], null, [(x, y) => key(x, y, 70, 77, 'Status', () => visit(u, 'weather/sirius/status'), { sign: 'system', size: 17 })], 'headset')
}
export function browse(r: Room): Layout {
  const { u } = r, high = 560
  return framed(r, 'Browse Music Channels', [
    zone(6, 38, r.wide - 12, high, { paint: (c) => { box(c, 0, 0, r.wide - 12, high, 5, '#07090c', '#59616a', 1.3); box(c, 1, 1, r.wide - 14, 32, 4, fall(c, 0, 32, '#33383f', '#14171b')); write(c, 'Channels', 10, 17, 17, INK.white); write(c, u.setup.music.category === 'ALL CATEGORIES' ? 'All Categories' : u.setup.music.category, r.wide - 24, 17, 17, INK.cyan, 'right'); write(c, 'No Channels Available', (r.wide - 12) / 2, high / 2, 20, INK.white, 'center') } }),
    words(14, 624, `Active Channel   ${u.tuner.station}`, 17),
  ], [list('stations', 8, 74, r.wide - 16, high - 40, 0, [])], null, [(x, y) => key(x, y, 90, 77, 'Category', opens(r, 'choice:category'), { sign: 'book', size: 17 })], 'headset')
}
// listen keeps a channel on a preset whose key has been held for three seconds (5-60).
export function listen(u: Unit): void {
  const f = u.map.touching.finger
  if (!f || f.held || f.dragged || page(u) !== 'music' || !f.name.startsWith('preset ') || u.clock - f.since < 3) return
  f.held = true
  u.tuner.presets[Number(f.name.slice(7))] = u.tuner.station
}

// ---- video ----

const SETTINGS = ['Brightness', 'Contrast', 'Saturation'], LEVEL = 50
export function video(r: Room): Layout {
  const { u } = r, v = u.camera, plain = v.source < 2, name = `${v.source}/${v.setting}`, level = v.levels[name] ?? LEVEL, controls = v.controls && plain, high = controls ? 470 : STRIP
  const change = (by: number) => () => { v.levels[name] = Math.max(0, Math.min(100, level + by)) }
  const source = (x: number, y: number) => setting(x, y, 104, 77, 'Source', `Video ${v.source + 1}`, opens(r, 'choice:source'), { size: 16, large: 18 })
  return { widgets: [
    ground(r, 'Video', 'display'),
    zone(0, 32, r.wide, high - 32, { name: 'picture', paint: (c) => { c.fillStyle = INK.black; c.fillRect(0, 0, r.wide, high - 32); write(c, 'No Video Input Signal', r.wide / 2, (high - 32) / 2, 21, INK.white, 'center'); box(c, r.wide - 58, 4, 54, 24, 2, '#14202c'); write(c, '1.0X', r.wide - 31, 16, 16, INK.white, 'center') } }),
    ...(controls ? [group(6, 482, r.wide - 12, 164, `Video ${v.source + 1} Settings`), setting(16, 498, 150, 66, 'Setting', v.setting, opens(r, 'choice:setting'), { size: 16, large: 19 }),
      key(r.wide - 226, 498, 66, 66, '', change(-5), { sign: 'left', name: 'Decrease' }), words(r.wide - 120, 532, `${level}%`, 19, { align: 'center' }), key(r.wide - 80, 498, 66, 66, '', change(5), { sign: 'right', name: 'Increase' }), key(16, 572, 170, 66, 'Restore Defaults', () => open(u, r.p, 'question:levels'), { size: 18 })] : []),
    ...foot(r, null, [...(plain ? [(x: number, y: number) => key(x, y, 80, 77, v.controls ? 'Full' : 'Settings', () => { v.controls = !v.controls }, { sign: v.controls ? 'full' : 'utilities', size: 17 })] : []), (x, y) => source(x + 12, y)]),
  ] }
}

// ---- emergency ----

export function emergency(r: Room): Layout {
  return framed(r, 'Emergency', [
    panel(8, 48, r.wide - 16, 104, { tint: '#050709' }), group(8, 44, r.wide - 16, 108, 'Activate Emergency Mode'), key(r.wide / 2 - 70, 68, 140, 72, 'Smart Glide', null, { size: 20 }), // it steers aeroplanes and is not for helicopters
    panel(8, 172, r.wide - 16, 464, { tint: '#050709' }), group(8, 168, r.wide - 16, 468, 'Emergency Mode Status'), words(r.wide / 2, 300, 'No Emergency Mode Active', 20, { align: 'center' }),
  ], [], null, [], 'advisory')
}

// ---- their windows ----

export const MENUS: Menus = {
  charts: (r) => {
    const { u, s } = r, o = u.setup.chart, w = (Math.min(r.wide, 512) - 30) / 2
    return menu(r, 'Charts Menu', 292, [
      setting(10, 44, w, 76, 'Chart Information', o.part, o.kind === 'view' ? opens(r, 'choice:part') : null), key(20 + w, 44, w, 76, 'Chart Color Scheme', () => { o.night = !o.night }, { value: o.night ? 'Night' : 'Day', size: 18, large: 21 }),
      toggle(10, 126, w, 76, 'Chart Streaming', u.setup.streaming, () => { u.setup.streaming = !u.setup.streaming }), setting(20 + w, 126, w, 76, 'Chart Type', KIND[o.kind], s.flight.grounded ? opens(r, 'choice:kind') : null),
    ])
  },
  selection: (r) => {
    const w = (Math.min(r.wide, 512) - 30) / 2, id = charted(r), d = r.w.database, entry = id ? d?.named(id, r.s.flight.place).find((e) => e.kind === 'airport' || e.kind === 'heliport') : undefined
    return menu(r, 'Chart Selection Menu', 214, [
      key(10, 44, w, 82, '', opens(r, 'entry:chart'), { name: 'Airport' }), zone(10, 44, w, 82, { name: 'airport sign', paint: (c) => { write(c, 'Airport', w / 2, 14, 16, INK.label, 'center'); write(c, id || '____', 12, 40, 22, INK.cyan); if (id) icon(c, 'medium', 18, [100, 40], r.s.profile.rotor); if (entry) write(c, cased(entry.name).slice(0, 26), 12, 66, 15, INK.white) } }),
      setting(20 + w, 44, w, 82, 'Chart', '____', opens(r, 'choice:chart')),
    ], { mark: 'chart' })
  },
}
const CATEGORIES = ['ALL CATEGORIES']
export const CHOICES: Choices = {
  part: ({ u }) => ({ title: 'Chart Information', items: PARTS.map((n) => ({ words: n, chosen: u.setup.chart.part === n, pick: () => { u.setup.chart.part = n } })) }),
  kind: (r) => ({ title: 'Chart Type', items: (['view', 'flite'] as const).map((n) => ({ words: KIND[n], chosen: r.u.setup.chart.kind === n, pick: () => { if (r.u.setup.chart.kind !== n) { r.u.setup.chart.kind = n; open(r.u, r.p, 'question:restart') } } })) }),
  chart: () => ({ title: 'Select Chart', items: [], empty: 'No Charts Available' }),
  category: ({ u }) => ({ title: 'Select Category', items: CATEGORIES.map((n) => ({ words: 'All Categories', chosen: u.setup.music.category === n, pick: () => { u.setup.music.category = n } })) }),
  source: ({ u }) => ({ title: 'Select Source', items: [0, 1, 2, 3].map((n) => ({ words: `Video ${n + 1}`, chosen: u.camera.source === n, pick: () => { u.camera.source = n } })) }),
  setting: ({ u }) => ({ title: 'Select Setting', items: SETTINGS.map((n) => ({ words: n, chosen: u.camera.setting === n, pick: () => { u.camera.setting = n } })) }),
}
export const ENTRIES: Entries = {
  station: ({ u }) => ({ title: 'Channel', kind: 'number', now: String(u.tuner.station), most: 3, accept: (t) => { u.tuner.station = Number(t) } }),
  chart: (r) => ({
    title: 'Airport Identifier', kind: 'letters', now: charted(r), most: 6,
    hint: (t) => { const all = t ? r.w.database?.search(t, r.s.flight.place, ['airport', 'heliport'], 1) ?? [] : []; return { text: all[0]?.identifier ?? t, words: !t ? '' : all[0] ? cased(all[0].name) : 'No matches found' } },
    accept: (t) => { const e = r.w.database?.named(t, r.s.flight.place).find((n) => n.kind === 'airport' || n.kind === 'heliport'); if (!e) return false; r.u.picture = { airport: e.identifier, condition: condition(r.s) } },
  }),
}
export const QUESTIONS: Questions = {
  levels: ({ u }) => ({ title: 'Restore Defaults', words: `Restore the settings of Video ${u.camera.source + 1}?`, keys: [{ words: 'Yes', press: () => { for (const n of SETTINGS) delete u.camera.levels[`${u.camera.source}/${n}`] } }, { words: 'No', press: () => undefined }] }),
  restart: () => ({ title: 'Chart Type', words: 'The change takes effect when the unit is next started.', keys: [{ words: 'OK', press: () => undefined }] }),
}
