// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The flight display's menus, which slide up over its foot: what the compass shows, the
// reference speeds, the minimums, the ground ahead, the tests, the sensors and the
// setting up of the rest.
// (190-01717-10 Rev U, 3-2 to 3-11, 3-28 to 3-34, 3-72 to 3-95, 4-2 to 4-6, 4-13.)

import { clamp, type Context, D, decimals, FOOT, INK, KNOT, line } from '../paint'
import { awareness } from '../suite'
import { key, type Widget, words } from '../touch'
import { altitude } from '../units'
import { CHOICES as SETTINGS, ENTRIES as FIGURES, basis } from './controls'
import { choose, ranged, SOURCES } from './rose'
import { STABLE } from './steady'
import { type Room, type Setup, shut } from './state'
import { testing } from './tapes'
import { type Choices, type Entries, menu, type Menus, opens, setting, toggle } from './windows'

const arrow = (c: Context, x: number, y: number, double: boolean): void => {
  for (const at of double ? [-4, 4] : [0]) line(c, [[x + at, y + 18], [x + at, y - (double ? 8 : 14)]], INK.cyan, 2.6)
  line(c, [[x - 12, y - 3], [x, y - 16], [x + 12, y - 3]], INK.cyan, 2.6)
}
const GAP = 6, TALL = 74
// grid lays keys out in rows from a menu's top left.
export function grid(r: Room, across: number, keys: ((x: number, y: number, w: number, h: number) => Widget)[], high = TALL): Widget[] {
  const w = (Math.min(r.wide, 512) - 10 - (across - 1) * GAP) / across
  return keys.map((k, i) => k(5 + (i % across) * (w + GAP), 40 + Math.floor(i / across) * (high + GAP), w, high))
}
type Cell = (x: number, y: number, w: number, h: number) => Widget
const plain = (text: string, press: (() => void) | null, more: Partial<Widget> = {}): Cell => (x, y, w, h) => key(x, y, w, h, text, press, { size: 19, ...more })
const lamp = (text: string, on: boolean, press: (() => void) | null, more: Partial<Widget> = {}): Cell => (x, y, w, h) => toggle(x, y, w, h, text, on, press, more)
const value = (text: string, v: string, press: (() => void) | null, more: Partial<Widget> = {}): Cell => (x, y, w, h) => setting(x, y, w, h, text, v, press, more)
const rows = (n: number): number => 40 + n * (TALL + GAP) + 84
const flip = <K extends string>(o: Record<K, boolean>, k: K) => (): void => { o[k] = !o[k] }

const WAITS = [0, 10, 20, 30, 45, 60]
const LINKS: [Setup['rose']['link'], string][] = [['broadcast', 'FIS-B'], ['sirius', 'SiriusXM'], ['connext', 'Garmin Connext']]

export const MENUS: Menus = {
  primary: (r) => menu(r, 'Menu', rows(2), grid(r, 4, [
    plain('HSI Setup', opens(r, 'menu:compass')), plain('Airspeeds', opens(r, 'menu:speeds')), value('Minimums', basis(r.u, r.s), opens(r, 'entry:minimums'), { large: 17 }), plain('Terrain/SVT', opens(r, 'menu:terrain')),
    plain('Test', opens(r, 'menu:test')), plain('Sensors', opens(r, 'menu:sensors')), plain('ATT SYNC', r.s.profile.rotor ? () => { r.u.attitude = r.u.attitude ? 0 : clamp(r.s.flight.pitch, -8 * D, 8 * D) } : null, { lamp: r.u.attitude !== 0 }), plain('PFD Setup', opens(r, 'menu:setup')),
  ])),
  compass: (r) => {
    const o = r.u.setup.rose
    return menu(r, 'HSI Setup', rows(1), grid(r, 4, [
      lamp('HSI Map', o.map, flip(o, 'map')), plain('Overlays', o.map ? opens(r, 'menu:overlays') : null), plain('Bearing Pointers', o.map ? null : opens(r, 'menu:pointers')), value('Wx Datalink', LINKS.find(([l]) => l === o.link)![1], opens(r, 'choice:link'), { large: 15, size: 16 }),
    ]))
  },
  overlays: (r) => {
    const o = r.u.setup.rose
    // the ground's colours and the rain's are too alike to be shown together (4-5)
    return menu(r, 'Overlays', rows(2), grid(r, 3, [
      lamp('TOPO', o.topography, () => { o.topography = !o.topography; if (o.topography) o.terrain = false }), lamp('Terrain', o.terrain, () => { o.terrain = !o.terrain; if (o.terrain) o.weather = o.topography = false }), lamp('Obstacles & Wires', o.obstacles, flip(o, 'obstacles'), { size: 17 }),
      lamp('Traffic', o.traffic, flip(o, 'traffic')), (x, y, w, h) => toggle(x, y, w, h, 'NEXRAD\nNo Data', o.weather, () => { o.weather = !o.weather; if (o.weather) o.terrain = false }, { size: 16 }), (x, y, w, h) => toggle(x, y, w, h, 'Lightning\nNo Data', o.lightning, flip(o, 'lightning'), { size: 16 }),
    ]))
  },
  pointers: (r) => menu(r, 'Bearing Pointers', rows(2), grid(r, 4, r.u.setup.pointers.flatMap((p, i): Cell[] => {
    const nav = i ? 'nav2' as const : 'nav1' as const
    return [(x, y, w, h) => toggle(x, y, w, h, '', p.on, () => { p.on = !p.on }, { name: `pointer ${i + 1}`, paint: (c) => arrow(c, w / 2, 32, i === 1) }), lamp('GPS1', p.source === 'gps', () => { p.source = 'gps' }, { name: `pointer ${i + 1} GPS1` }), lamp(`NAV${i + 1}`, p.source === nav, () => { p.source = nav }), lamp(`ADF${i + 1}`, false, null)]
  }))),
  speeds: (r) => {
    const own = r.u.setup.speeds, all = r.s.profile.speeds, every = all.every((v) => own[v.label]?.on)
    const wide = Math.min(r.wide, 512), half = (wide - 16) / 2, high = 40 + Math.ceil(all.length / 2) * (TALL + GAP) + 84
    return menu(r, 'Airspeeds', high, [
      ...all.flatMap((v, i) => {
        const x = 5 + (i % 2) * (half + GAP), y = 40 + Math.floor(i / 2) * (TALL + GAP), mine = own[v.label] ??= { on: true, speed: v.speed }, off = Math.round(mine.speed - v.speed)
        return [toggle(x, y, half * 0.52 - 3, TALL, v.name, mine.on, () => { mine.on = !mine.on }), setting(x + half * 0.52, y, half * 0.48, TALL, off ? `(${off > 0 ? '+' : ''}${off})` : '', { text: String(Math.round(mine.speed)), unit: 'KT' }, opens(r, `entry:speed/${v.label}`), { name: `${v.label} speed`, size: 15 })]
      }),
      key(wide - 283, high - 82, 136, 77, 'Restore All Defaults', () => { for (const v of all) own[v.label].speed = v.speed }, { size: 17 }), key(wide - 141, high - 82, 136, 77, every ? 'All Off' : 'All On', () => { for (const v of all) own[v.label].on = !every }, { size: 18 }),
    ])
  },
  terrain: (r) => {
    const { s, w } = r, o = r.u.setup.vision, state = awareness(s, w)
    return menu(r, 'Terrain/SVT', rows(1), grid(r, 4, [
      lamp('Synthetic Terrain', o.on, w.relief ? flip(o, 'on') : null, { size: 17 }), plain('Settings', o.on && w.relief ? opens(r, 'menu:vision') : null), lamp('Terrain Inhibit', s.terrain.inhibited, state === 'TER N/A' ? null : flip(s.terrain, 'inhibited'), { size: 17 }), lamp('RP Mode', s.terrain.reduced, state === 'TER N/A' ? null : flip(s.terrain, 'reduced')),
    ]))
  },
  vision: (r) => menu(r, 'Synthetic Terrain Settings', rows(1), grid(r, 3, [lamp('Horizon Headings', r.u.setup.vision.headings, flip(r.u.setup.vision, 'headings'), { size: 17 }), lamp('Airport Signs', r.u.setup.vision.signs, flip(r.u.setup.vision, 'signs'), { size: 17 })])),
  test: (r) => menu(r, 'Test', rows(1), grid(r, 4, [lamp('RA Test', testing(r.u), r.s.flight.height === null && !r.s.flight.grounded && r.s.flight.pressure < 0 ? null : () => { r.u.radar = testing(r.u) ? null : r.u.clock }), lamp('HTerrain Test', awareness(r.s, r.w) === 'TER TEST', r.s.flight.grounded && r.w.relief ? () => { r.s.terrain.tested = r.s.time; r.s.sounds.push({ say: 'HTerrain system test OK' }) } : null, { size: 17 })])),
  // one of each is fitted, and it cannot be left without
  sensors: (r) => menu(r, 'Sensors', rows(2), grid(r, 4, [
    plain('AHRS 1', null, { lamp: true }), plain('AHRS 2', null, { lamp: false }), plain('Standby AHRS', null, { lamp: false, size: 17 }), plain('AHRS GPS Aiding', null, { lamp: true, size: 16 }), plain('ADC 1', null, { lamp: true }), plain('ADC 2', null, { lamp: false }), plain('Standby ADC', null, { lamp: false, size: 17 }),
  ])),
  setup: (r) => {
    const o = r.u.setup
    return menu(r, 'PFD Setup', rows(4), grid(r, 4, [
      plain('Clock/Timer', opens(r, 'menu:time'), { size: 17 }), plain('TEMP/DALT', opens(r, 'menu:temperature'), { size: 17 }), value('Menu Timeout', o.timeout ? `${o.timeout} sec` : 'Off', opens(r, 'choice:timeout'), { size: 15, large: 17 }), lamp('LOC CDI Prompting', o.prompting, flip(o, 'prompting'), { size: 16 }),
      lamp('Wind Field', o.wind, flip(o, 'wind')), lamp('CDI/VDI Preview', o.preview, flip(o, 'preview'), { size: 16 }), plain('Stabilized Approach', opens(r, 'menu:approach'), { size: 16 }), lamp('AGL Field', o.height, flip(o, 'height')),
      lamp('GPS Roll Indicator', o.steering, flip(o, 'steering'), { size: 16 }), plain('Altitude Setup', opens(r, 'menu:altitude'), { size: 17 }), plain('G-Meter', opens(r, 'menu:load')), plain('HDG Mode', opens(r, 'menu:gyro')),
      lamp('DME Inset', o.ranging, flip(o, 'ranging')), lamp('Extreme Attitude Declutter', o.declutter, flip(o, 'declutter'), { size: 14 }), ...(r.s.profile.rotor ? [] : [value('Aircraft Symbol', o.symbol === 'chevron' ? 'Chevron' : 'Standard', () => { o.symbol = o.symbol === 'chevron' ? 'standard' : 'chevron' }, { size: 15, large: 16 })]),
    ]))
  },
  time: (r) => {
    const o = r.u.setup.clock
    return menu(r, 'Clock/Timer', rows(1), grid(r, 3, [lamp('Display Clock/Timer', o.shown, flip(o, 'shown'), { size: 17 }), value('Time Format', { utc: 'UTC', local: '24 hour', twelve: '12 hour' }[o.form], opens(r, 'choice:form'), { size: 16, large: 18 }), value('Local Offset', offset(o.offset), o.form === 'utc' ? null : opens(r, 'entry:offset'), { size: 16, large: 19 })]))
  },
  temperature: (r) => {
    const o = r.u.setup.temperature, show = (k: typeof o.show) => () => { o.show = o.show === k ? 'none' : k }
    return menu(r, 'TEMP/DALT', rows(1), grid(r, 4, [lamp('Outside Air TEMP', o.show === 'temperature', show('temperature'), { size: 16 }), lamp('Density Altitude', o.show === 'density', show('density'), { size: 16 }), value('Air TEMP REF', { static: 'SAT', total: 'TAT', standard: 'ISA' }[o.reference], opens(r, 'choice:reference'), { size: 15 }), value('TEMP Units', r.u.setup.units.temperature === 'celsius' ? '°C' : '°F', () => { r.u.setup.units.temperature = r.u.setup.units.temperature === 'celsius' ? 'fahrenheit' : 'celsius' }, { size: 16 })]))
  },
  approach: (r) => {
    const o = r.u.setup.approach, every = STABLE.every((n) => !n.able(r.s) || o[n.name])
    return menu(r, 'Stabilized Approach', rows(3), grid(r, 4, [lamp('Inhibit All', every, () => { for (const n of STABLE) o[n.name] = !every }), ...STABLE.map((n) => lamp(`${n.name} Inhibit`, !!o[n.name] && n.able(r.s), n.able(r.s) ? flip(o, n.name) : null, { size: 16 }))]))
  },
  altitude: (r) => {
    const o = r.u.setup, t = o.transition
    return menu(r, 'Altitude Setup', rows(1), grid(r, 3, [lamp('BARO Alert', t.alert, flip(t, 'alert')), value('Transition Altitude', `${altitude(t.altitude, { ...o.units, altitude: 'feet' }).text} FT`, opens(r, 'entry:transition'), { size: 15, large: 19 }), value('Altitude Knob', o.knob === 'push' ? 'Push SYNC' : 'Coarse/Fine', opens(r, 'choice:knob'), { size: 15, large: 17 })]))
  },
  load: (r) => {
    const o = r.u.setup.load, x = r.u.extreme
    return menu(r, 'G-Meter Setup', rows(1), [...grid(r, 3, [lamp('Display G-Meter', o.on, flip(o, 'on'), { size: 17 }), value('Style', o.style === 'gauge' ? 'Gauge' : 'Digital', opens(r, 'choice:style'), { large: 18 }), plain('Reset Min/Max', () => { r.u.extreme = { least: r.s.flight.load, most: r.s.flight.load } }, { size: 17 })]), words(100, 144, 'Minimum', 18), words(300, 144, `${decimals(x.least, 1)}G`, 18, { align: 'right' }), words(100, 172, 'Maximum', 18), words(300, 172, `${decimals(x.most, 1)}G`, 18, { align: 'right' })])
  },
  gyro: (r) => {
    const { u, s } = r, free = u.gyro !== null, nudge = (n: number) => free ? () => { u.gyro! += n * D } : null, slew = (to: number) => () => { u.gyro = Math.atan2(Math.sin(to - s.flight.heading), Math.cos(to - s.flight.heading)) }
    return menu(r, 'HDG Mode', rows(1), grid(r, 5, [plain('HDG -', nudge(-1)), plain('HDG +', nudge(1)), plain('SYNC to HDG Bug', free ? slew(s.bugs.heading + s.variation) : null, { size: 15 }), plain('SYNC to GPS Track', free && s.flight.speed > 5 * KNOT ? slew(s.flight.track) : null, { size: 15 }), lamp('DG', free, () => { u.gyro = free ? null : 0 })]))
  },
  // the clock's own, from its key (3-95)
  clock: (r) => {
    const { u } = r, o = u.setup.clock, t = u.timer, timed = o.mode === 'timer'
    return menu(r, timed ? 'Timer' : 'Clock', rows(1), grid(r, 4, [
      value('Mode', timed ? 'Timer' : 'Clock', () => { o.mode = timed ? 'clock' : 'timer' }), value('Format', { utc: 'UTC', local: 'LCL', twelve: '12 hour' }[o.form], timed ? null : () => { o.form = o.form === 'utc' ? 'local' : 'utc' }),
      plain(t.running ? 'Stop' : 'Start', timed ? () => { u.timer = t.running ? { running: false, since: 0, held: t.held + u.clock - t.since } : { running: true, since: u.clock, held: t.held } } : null), plain('Reset', timed ? () => { u.timer = { running: t.running, since: u.clock, held: 0 } } : null),
    ]))
  },
  // the station whose distance the window shows (3-86)
  ranging: (r) => {
    const { u, s } = r, o = u.setup.tuned, pick = (source: typeof o.source) => () => { o.source = source; o.held = null }
    return menu(r, 'DME Control', rows(1), grid(r, 4, [lamp('Auto', o.source === 'auto', pick('auto')), lamp('NAV1', o.source === 'nav1', pick('nav1')), lamp('NAV2', o.source === 'nav2', pick('nav2')), lamp('Hold', o.held !== null, () => { o.held = o.held === null ? s.radio.tuned[ranged(u, s).source].active : null })]))
  },
  source: (r) => menu(r, 'CDI Source', rows(1), grid(r, 4, SOURCES.map((x) => lamp({ gps: 'GPS1', nav1: `${r.s.heard.nav1?.kind === 'LOC' ? 'LOC' : 'VOR'}1`, nav2: `${r.s.heard.nav2?.kind === 'LOC' ? 'LOC' : 'VOR'}2` }[x], r.s.source === x, () => { shut(r.p); choose(r.s, x) })))),
}
export const offset = (minutes: number): string => { const a = Math.abs(minutes); return `${minutes < 0 ? '-' : '+'}${String(Math.floor(a / 60)).padStart(2, '0')}:${String(a % 60).padStart(2, '0')}` }

export const CHOICES: Choices = {
  ...SETTINGS,
  link: ({ u }) => ({ title: 'Wx Datalink', items: LINKS.map(([link, name]) => ({ words: name, chosen: u.setup.rose.link === link, pick: () => { u.setup.rose.link = link } })) }),
  timeout: ({ u }) => ({ title: 'Menu Timeout', items: WAITS.map((n) => ({ words: n ? `${n} sec` : 'Off', chosen: u.setup.timeout === n, pick: () => { u.setup.timeout = n } })) }),
  form: ({ u }) => ({ title: 'Select Time Format', items: (['twelve', 'local', 'utc'] as const).map((f) => ({ words: { twelve: '12 hour', local: '24 hour', utc: 'UTC' }[f], chosen: u.setup.clock.form === f, pick: () => { u.setup.clock.form = f } })) }),
  reference: ({ u }) => ({ title: 'Select Air TEMP REF', items: (['static', 'total', 'standard'] as const).map((f) => ({ words: { static: 'SAT', total: 'TAT', standard: 'ISA' }[f], chosen: u.setup.temperature.reference === f, pick: () => { u.setup.temperature.reference = f } })) }),
  knob: ({ u }) => ({ title: 'Altitude Knob', items: (['push', 'coarse'] as const).map((f) => ({ words: f === 'push' ? 'Push SYNC' : 'Coarse/Fine', chosen: u.setup.knob === f, pick: () => { u.setup.knob = f } })) }),
  style: ({ u }) => ({ title: 'Style', items: (['gauge', 'digital'] as const).map((f) => ({ words: f === 'gauge' ? 'Gauge' : 'Digital', chosen: u.setup.load.style === f, pick: () => { u.setup.load.style = f } })) }),
}
export const ENTRIES: Entries = {
  ...FIGURES,
  speed: ({ u, s }, label) => { const own = s.profile.speeds.find((v) => v.label === label), mine = u.setup.speeds[label]; return { title: own?.name ?? label, kind: 'number', now: String(Math.round(mine?.speed ?? 0)), unit: 'KT', most: 3, accept: (t) => { const n = Number(t); if (!mine || !(n >= 20 && n <= 300)) return false; mine.speed = n; mine.on = true } } },
  transition: ({ u }) => ({ title: 'Transition Altitude', kind: 'number', now: String(Math.round(u.setup.transition.altitude / FOOT)), unit: 'FT', most: 5, accept: (t) => { const n = Number(t); if (!(n >= 1000 && n <= 30000)) return false; u.setup.transition.altitude = n * FOOT } }),
  offset: ({ u }) => ({ title: 'Local Offset', kind: 'number', now: offset(u.setup.clock.offset), most: 4, signed: true, accept: (t) => { const minus = t.startsWith('-'), f = t.replace(/[^0-9]/g, '').padStart(4, '0'), h = Number(f.slice(0, -2)), m = Number(f.slice(-2)); if (h > 14 || m > 59) return false; u.setup.clock.offset = (minus ? -1 : 1) * (h * 60 + m) } }),
}
