// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Trip Planning, Fuel Planning, the air data calculator and RAIM Prediction (4-7 to 4-19).
// On this size of unit what is put in and what comes of it have a page each.

import { destination, geodesic, type Place } from '../../earth'
import { trip as ahead } from '../../garmin/guidance'
import { at } from '../../garmin/path'
import { route, type Plan } from '../../garmin/plan'
import { D, decimals, INK, MILE } from '../paint'
import { here } from '../suite'
import { key, panel, type Widget, words, zone } from '../touch'
import type { Figure } from '../units'
import * as units from '../units'
import { safe, written } from './fields'
import { pick } from './finder'
import { choose, PAGE, quit, setting, type Sheet, toggle } from './frame'
import { position } from './grid'
import { way } from './icons'
import { clock, date, digits, number } from './keypad'
import { amount, keyed } from './measures'
import { bearing, degrees } from './patterns'
import { ends } from './plans'
import { aboard, tank, weighed } from './start'
import { ask, type Desk, type Page, type Spot, type Unit } from './state'
import { dated, day, midnight } from './words'

// cell is a place on these pages: four across, with a key as wide as some of them.
const GAP = 8, WIDTH = (PAGE.w - 12 - 3 * GAP) / 4, TALL = 96
const cell = (column: number, row: number, span = 1): [number, number, number, number] => [PAGE.x + 6 + column * (WIDTH + GAP), 52 + row * (TALL + GAP), WIDTH * span + GAP * (span - 1), TALL]

// ---- where to and from ----

type Journey = Unit['journey'] | Unit['fuel']
export interface Stage { from: string; to: string; start: Place; end: Place; distance: number; course: number } // m, and the course it sets out on
const named = (d: Desk, index: number): Plan | null => (index < 0 ? d.s.navigator.plan : (d.u.catalogue[index] ?? null))
// stages is the legs of the journey: one between two places, or those of a plan - of the active one, what is left of it from here.
export function stages(d: Desk, o: Journey): Stage[] {
  const { s } = d, from = s.flight.place
  if (!o.route) {
    const start = o.here ? from : o.from?.place, g = start && o.to ? geodesic(start, o.to.place) : null
    return g ? [{ from: o.here ? 'P. POS' : o.from!.name, to: o.to!.name, start: start!, end: o.to!.place, distance: g.distance, course: g.bearing }] : []
  }
  const plan = named(d, o.plan)
  if (!plan) return []
  if (o.plan >= 0) {
    const all = route(plan).filter((l) => l.place && l.path[0] !== 'H')
    return all.slice(1).map((l, i) => { const g = geodesic(all[i].place!, l.place!); return { from: all[i].name, to: l.name, start: all[i].place!, end: l.place!, distance: g.distance, course: g.bearing } })
  }
  const n = s.navigator, out: Stage[] = []
  let last = { name: 'P. POS', place: from, distance: 0 }
  for (const t of ahead(n, here(s)).filter((o) => o.leg.place && o.leg.segment !== 'missed')) {
    const line = n.stretches[t.index]?.own
    out.push({ from: last.name, to: t.leg.name, start: last.place, end: t.leg.place!, distance: Math.max(0, t.distance - last.distance), course: out.length && line ? at(line, 0).course : geodesic(last.place, t.leg.place!).bearing })
    last = { name: t.leg.name, place: t.leg.place!, distance: t.distance }
  }
  return out
}
// chosen is the stage looked at, or all of them as one.
function chosen(d: Desk, o: Journey): { stage: Stage; before: number } | null {
  const all = stages(d, o), one = o.leg < 0 ? null : all[Math.min(o.leg, all.length - 1)], sum = (list: Stage[]): number => list.reduce((n, q) => n + q.distance, 0)
  if (!all.length) return null
  if (one) return { stage: one, before: sum(all.slice(0, all.indexOf(one))) }
  const last = all[all.length - 1]
  return { stage: { ...last, from: all[0].from, start: all[0].start, distance: sum(all), course: all.length === 1 ? last.course : geodesic(all[0].start, last.end).bearing }, before: 0 }
}
const speed = (d: Desk, o: Journey): number => (o.sensors ? d.s.flight.speed : o.speed)
// setout is what trip and fuel begin with alike: the mode, and the places or the plan and its leg.
function setout(d: Desk, o: Journey): Widget[] {
  const plan = named(d, o.plan), all = stages(d, o), spot = (p: Spot | null): string => p?.name ?? '______', [one, two] = position(d.s.flight.place, d.u.settings.form)
  const mode = setting(...cell(0, 0), 'Mode', o.route ? 'Flight Plan' : 'Point to Point', () => { o.route = !o.route; o.leg = -1 }, { large: 24 })
  if (o.route) return [mode, setting(...cell(1, 0, 2), 'Flight Plan', o.plan < 0 ? `Active${plan && ends(plan) ? ` (${ends(plan)})` : ''}` : (plan ? plan.name || ends(plan) : '______'), () => ask(d, 'plan'), { large: 24 }), setting(...cell(3, 0), 'Leg', o.leg < 0 || !all[o.leg] ? 'Cumulative' : `${all[o.leg].from} – ${all[o.leg].to}`, all.length ? () => ask(d, 'leg') : null, { large: 22 })]
  return [mode, toggle(...cell(1, 0), 'P. Position', o.here, () => { o.here = !o.here }), o.here ? panel(...cell(2, 0), { tint: INK.black, name: 'from', words: '', paint: undefined }) : setting(...cell(2, 0), 'From', spot(o.from), () => ask(d, 'from')), ...(o.here ? [words(cell(2, 0)[0] + WIDTH / 2, 82, one, 22, { align: 'center' }), words(cell(2, 0)[0] + WIDTH / 2, 118, two, 22, { align: 'center' })] : []), setting(...cell(3, 0), 'To', spot(o.to), () => ask(d, 'to'))]
}
// asked is the keypads and windows those keys open.
function asked(d: Desk, p: Page, o: Journey): Sheet | null {
  if (p.ask === 'from' || p.ask === 'to') { const which = p.ask; return pick(d, { leave: quit(d), done: (q) => { o[which] = q; p.ask = '' } }) }
  if (p.ask === 'speed') return amount(d, 'speed', { title: 'Ground Speed', most: 3, least: 1, shut: quit(d), done: (v) => { o.speed = v } })
  return null
}
const windows = (d: Desk, p: Page, o: Journey): Sheet['over'] => (p.ask === 'plan' ? choose(d, 'Select Flight Plan', [['Active Flight Plan', -1] as const, ...d.u.catalogue.map((q, i) => [q.name || ends(q), i] as const)], o.plan, (i) => { o.plan = i; o.leg = -1 }, 600)
  : p.ask === 'leg' ? choose(d, 'Select Leg', [['Cumulative', -1] as const, ...stages(d, o).map((q, i) => [`${q.from} – ${q.to}`, i] as const)], o.leg, (i) => { o.leg = i }, 560) : null)
const sensed = (d: Desk, o: Journey, column: number, row: number): Widget[] => [toggle(...cell(column, row), 'Use Sensor Data', o.sensors, () => { o.sensors = !o.sensors }), setting(...cell(column + 1, row), 'Ground Speed', units.speed(speed(d, o), d.u.settings.units), o.sensors ? null : () => ask(d, 'speed', keyed(d, 'speed', o.speed)))]
// steps is the foot of a page of answers: back to what was put in, and on to the next leg.
function steps(d: Desk, o: Journey, then: () => void = () => undefined): Widget[] {
  const all = stages(d, o), move = (way: number) => () => { o.leg = Math.max(0, Math.min(all.length - 1, (o.leg < 0 ? (way > 0 ? -1 : all.length) : o.leg) + way)); then() }
  return [key(PAGE.x + 6, 396, 250, 84, 'Edit Input Data', quit(d), { size: 25 }), ...(o.route ? [key(PAGE.x + PAGE.w - 346, 396, 166, 84, 'Prev', all.length > 1 && o.leg !== 0 ? move(-1) : null, { size: 25 }), key(PAGE.x + PAGE.w - 172, 396, 166, 84, 'Next', all.length > 1 && o.leg < all.length - 1 ? move(1) : null, { size: 25 })] : [])]
}
// answer is one figure of a page of them, its name over it.
const answer = (x: number, y: number, name: string, value: Figure | string, size = 32): Widget[] => [words(x, y, name, 20, { align: 'center', ink: INK.label }), { ...words(x, y + 34, typeof value === 'string' ? value : '', size, { align: 'center' }), ...(typeof value === 'string' ? {} : { value }) }]
const heads = (o: { from: string; to: string }): Widget[] => [words(PAGE.x + PAGE.w * 0.3, 76, o.from, 32, { align: 'center' }), words(PAGE.x + PAGE.w * 0.7, 76, o.to, 32, { align: 'center' }), zone(PAGE.x + PAGE.w / 2 - 40, 56, 80, 40, { paint: (c) => way(c, 40, 20, 54, Math.PI / 2, INK.white) })]
// whole is a span with its hours, minutes and seconds.
export const whole = (seconds: number | null): string => { if (seconds === null || !Number.isFinite(seconds)) return '__:__:__'; const n = Math.max(0, Math.round(seconds)), two = (v: number): string => String(v).padStart(2, '0'); return `${two(Math.floor(n / 3600))}:${two(Math.floor(n / 60) % 60)}:${two(n % 60)}` }

// ---- the trip ----

// sun is when it rises and sets at a place on the day a time falls in, to about a minute: null where it does neither that day.
export function sun(place: Place, time: number): { rise: number; set: number } | null {
  const start = Math.floor((time + (place.longitude / (2 * Math.PI)) * 86400) / 86400) * 86400, noon = start + 43200 - (place.longitude / (2 * Math.PI)) * 86400, days = (noon - 946728000) / 86400
  const mean = (357.5291 + 0.98560028 * days) * D, centre = (1.9148 * Math.sin(mean) + 0.02 * Math.sin(2 * mean) + 0.0003 * Math.sin(3 * mean)) * D, along = mean + centre + (180 + 102.9372) * D, tilt = Math.asin(Math.sin(along) * Math.sin(23.4397 * D))
  const transit = noon + (0.0053 * Math.sin(mean) - 0.0069 * Math.sin(2 * along)) * 86400, half = (Math.sin(-0.833 * D) - Math.sin(place.latitude) * Math.sin(tilt)) / (Math.cos(place.latitude) * Math.cos(tilt))
  return Math.abs(half) > 1 ? null : { rise: transit - (Math.acos(half) / (2 * Math.PI)) * 86400, set: transit + (Math.acos(half) / (2 * Math.PI)) * 86400 }
}
// highest is the en route safe altitude over a stage, looked at every ten miles, or at twenty places on a long one.
function highest(d: Desk, o: Stage): number | null {
  const count = Math.max(1, Math.min(20, Math.ceil(o.distance / (10 * MILE)))), g = geodesic(o.start, o.end)
  const all = Array.from({ length: count + 1 }, (_, i) => safe(d, destination(o.start, g.bearing, (g.distance * i) / count))).filter((v): v is number => v !== null)
  return all.length ? Math.max(...all) : null
}
export function trip(d: Desk, p: Page): Sheet {
  const { u, s } = d, o = u.journey, set = u.settings, title = 'Utilities – Trip Planning', keypad = asked(d, p, o)
  if (keypad) return keypad
  const local = set.clock.kind === 'utc' ? 0 : set.clock.offset * 3600, now = midnight(day(o.time + local))
  if (p.ask === 'time') return clock(d, { title: 'Depart Time', day: true, shut: quit(d), done: (v) => { o.time = now + v - local } })
  if (p.ask === 'date') return date(d, { title: 'Depart Date', shut: quit(d), done: (v) => { o.time = midnight(v) + (o.time + local - now) - local } })
  const one = chosen(d, o), work = (): void => { const now = chosen(d, o); o.safe = now ? highest(d, now.stage) : null }
  if (p.ask === 'data' && one) {
    const fast = speed(d, o), { stage, before } = one, time = fast > 0.5 ? stage.distance / fast : null, arrival = time === null ? null : (o.route && o.plan < 0 ? s.flight.time : o.time) + before / fast + time, light = sun(stage.end, arrival ?? s.flight.time), at = (n: number): number => PAGE.x + PAGE.w * n, joined = (v: number | null): string => { const f = written(d, v); return `${f.text} ${f.unit}` }
    return { title, sign: 'suitcase', back: quit(d), widgets: [...heads(stage), ...answer(at(0.22), 128, 'DIS', units.distance(stage.distance, set.units)), ...answer(at(0.5), 128, 'DTK', units.angle(stage.course, s.variation, set.units)), ...answer(at(0.78), 128, 'ESA', units.altitude(o.safe, set.units)), ...answer(at(0.34), 220, 'ETE', whole(time)), ...answer(at(0.66), 220, 'ETA', written(d, arrival)), ...answer(at(0.5), 312, `Sunrise / Sunset at ${stage.to}`, `${joined(light?.rise ?? null)}  /  ${joined(light?.set ?? null)}`, 28), ...steps(d, o, work)] }
  }
  return {
    title, sign: 'suitcase', over: windows(d, p, o), widgets: [
      ...setout(d, o), setting(...cell(0, 1), 'Depart Time', written(d, o.time), () => ask(d, 'time')), setting(...cell(1, 1), 'Depart Date', dated(day(o.time + local)), () => ask(d, 'date')), ...sensed(d, o, 2, 1),
      key(...cell(1, 3, 2), 'Compute Data', one ? () => { work(); ask(d, 'data') } : null, { size: 28 }),
    ],
  }
}

// ---- the fuel ----

export function fuel(d: Desk, p: Page): Sheet {
  const { u, s } = d, o = u.fuel, set = u.settings.units, title = 'Utilities – Fuel Planning', scale = weighed(d), density = s.profile.fuel.density, keypad = asked(d, p, o), shown = (mass: number | null): Figure => units.fuel(mass, density, set), heavy = (mass: number | null): Figure => units.fuel(mass, density, { ...set, fuel: set.fuel === 'pounds' ? 'pounds' : 'kilograms' })
  if (keypad) return keypad
  const enter = (name: string, most: number, done: (mass: number) => void): Sheet => number(d, { title: name, unit: scale.unit, places: 1, most: 5, top: scale.shown(most), shut: quit(d), done: (n) => done(scale.mass(n)) })
  if (p.ask === 'mass') return enter('EST Fuel Remaining', tank(d), (m) => { o.mass = m })
  if (p.ask === 'flow') return enter('Fuel Flow', tank(d) * 2, (m) => { o.flow = m / 3600 })
  if (p.ask === 'empty') { const each = set.fuel === 'pounds' ? 0.45359237 : 1; return number(d, { title: 'Zero Fuel Weight', unit: heavy(0).unit, most: 5, top: s.profile.weight.most / each, shut: quit(d), done: (n) => { o.empty = n * each } }) }
  const have = aboard(d), flow = o.sensors ? s.flight.fuel.flow : o.flow, fast = speed(d, o), one = chosen(d, o), unit = units.distance(0, set).unit, rate: Figure = { ...shown(flow * 3600), unit: `${scale.unit}/H` }
  if (p.ask === 'data' && one) {
    const { stage, before } = one, may = fast > 0.5, need = may ? (stage.distance / fast) * flow : null, left = need === null ? null : have - need - (before / fast) * flow, end = may ? chosen(d, { ...o, leg: -1 })!.stage.distance : null, last = end === null ? null : have - (end / fast) * flow, second = p.tab === '2', at = (n: number): number => PAGE.x + PAGE.w * n, step = Number(units.distance(1e6, set).text) / 1e6
    const thrift = flow > 0 ? (fast * step) / scale.shown(flow) : null, span = (mass: number | null): string => (mass === null || flow <= 0 ? '__:__:__' : whole(mass / flow))
    return {
      title, sign: 'pump', back: quit(d), turn: (_, clicks) => { p.tab = clicks > 0 ? '2' : '' }, widgets: [
        words(PAGE.x + PAGE.w / 2, 50, 'FOR PLANNING PURPOSES ONLY', 17, { align: 'center', ink: INK.label }), ...heads(stage).map((w) => ({ ...w, y: w.y + 16 })), panel(PAGE.x + 6, 122, PAGE.w - 12, 262, { tint: INK.black, name: 'answers' }),
        ...(second ? [...answer(at(0.3), 170, 'EST Current Weight', heavy(o.empty + have)), ...answer(at(0.7), 170, 'EST Weight at DEST', heavy(last === null || last < 0 ? null : o.empty + last))]
          : [...answer(at(0.18), 150, `Fuel Req to ${stage.to}`, shown(need)), ...answer(at(0.5), 150, `Fuel at ${stage.to}`, shown(left === null ? null : Math.max(0, left))), ...answer(at(0.82), 150, `Reserve at ${stage.to}`, span(left === null ? null : Math.max(0, left))), ...answer(at(0.18), 250, 'Range', units.distance(flow > 0 && may ? (have / flow) * fast : null, set)), ...answer(at(0.5), 250, 'Efficiency', { text: thrift === null || !may ? '__._' : decimals(thrift, 1), unit: `${unit}/${scale.unit}` }), ...answer(at(0.82), 250, 'Endurance', span(have))]),
        zone(PAGE.x + PAGE.w / 2 - 60, 342, 120, 40, { name: 'panes', press: () => { p.tab = second ? '' : '2' }, paint: (c) => { for (let k = 0; k < 2; k++) { c.beginPath(); c.arc(48 + k * 24, 20, 6.5, 0, 7); c.fillStyle = (k === 1) === second ? INK.cyan : INK.white; c.fill() } } }),
        ...steps(d, o),
      ],
    }
  }
  return {
    title, sign: 'pump', over: windows(d, p, o), widgets: [
      ...setout(d, o), setting(...cell(0, 1), 'Zero Fuel Weight', heavy(o.empty), u.settings.weight ? () => ask(d, 'empty', digits(set.fuel === 'pounds' ? o.empty / 0.45359237 : o.empty)) : null), setting(...cell(1, 1), 'EST Fuel Remaining', shown(have), o.sensors ? null : () => ask(d, 'mass', digits(scale.shown(o.mass), 1))), setting(...cell(2, 1), 'Fuel Flow', rate, o.sensors ? null : () => ask(d, 'flow', digits(scale.shown(o.flow * 3600), 1))),
      ...sensed(d, o, 0, 2), key(...cell(1, 3, 2), 'Compute Data', one ? () => { p.tab = ''; ask(d, 'data') } : null, { size: 28 }),
    ],
  }
}

// ---- the air ----

const SEA = 101325, WARM = 288.15, SOUND = 340.294 // the standard air at sea level, and how fast sound goes in it
// flown is what the page works from: the aircraft's sensors, or what the pilot has keyed.
function flown(d: Desk) {
  const { u, s } = d, f = s.flight, o = u.air
  if (!o.sensors) { const high = o.altitude + 44330.8 * (1 - (o.pressure / SEA) ** 0.190263); return { ...o, high } }
  const high = f.pressure, m = mach(f.airspeed, high)
  return { altitude: high, high, pressure: f.setting, airspeed: f.airspeed, outside: (f.outside + 273.15) * (1 + 0.2 * m * m) - 273.15, heading: f.heading, track: f.track, speed: f.speed }
}
const ratio = (high: number): number => Math.max(0.01, 1 - high / 44330.8) ** 5.25588 // the air's pressure at a pressure altitude, against sea level's
const mach = (calibrated: number, high: number): number => { const push = (1 + 0.2 * (calibrated / SOUND) ** 2) ** 3.5 - 1; return Math.sqrt(5 * ((push / ratio(high) + 1) ** (2 / 7) - 1)) }
// aired is the density altitude, the true airspeed and the wind that come of it (4-17).
export function aired(d: Desk): { density: number; true: number; from: number | null; wind: number; head: number } {
  const o = flown(d), m = mach(o.airspeed, o.high), still = (o.outside + 273.15) / (1 + 0.2 * m * m), thin = ratio(o.high) / (still / WARM), fast = m * SOUND * Math.sqrt(still / WARM)
  const east = o.speed * Math.sin(o.track) - fast * Math.sin(o.heading), north = o.speed * Math.cos(o.track) - fast * Math.cos(o.heading), wind = Math.hypot(east, north)
  return { density: 44330.8 * (1 - thin ** 0.234969), true: fast, from: wind < 0.26 ? null : Math.atan2(-east, -north), wind, head: -(east * Math.sin(o.heading) + north * Math.cos(o.heading)) }
}
export function air(d: Desk, p: Page): Sheet {
  const { u, s } = d, o = u.air, set = u.settings.units, title = 'Utilities – DALT/TAS/Winds', shut = quit(d), now = flown(d), celsius = set.temperature === 'celsius'
  switch (p.ask) {
    case 'altitude': return amount(d, 'altitude', { title: 'Indicated ALT', most: 5, least: -600, top: 15000, negative: true, shut, done: (v) => { o.altitude = v } })
    case 'pressure': return amount(d, 'pressure', { title: 'BARO', most: 4, least: 80000, top: 110000, shut, done: (v) => { o.pressure = v } })
    case 'airspeed': return amount(d, 'speed', { title: 'CAS', most: 3, top: 300, shut, done: (v) => { o.airspeed = v } })
    case 'speed': return amount(d, 'speed', { title: 'Ground Speed', most: 3, top: 500, shut, done: (v) => { o.speed = v } })
    case 'outside': return number(d, { title: 'TAT', unit: celsius ? '°C' : '°F', most: 3, least: -99, top: celsius ? 99 : 210, negative: true, shut, done: (v) => { o.outside = celsius ? v : (v - 32) / 1.8 } })
    case 'heading': case 'track': { const which = p.ask; return bearing(d, which === 'heading' ? 'HDG' : 'TRK', (v) => { o[which] = v }, shut) }
    case 'data': {
      const r = aired(d), at = (n: number): number => PAGE.x + PAGE.w * n, bad = now.airspeed <= 0
      return { title, sign: 'calculator', back: shut, widgets: [panel(PAGE.x + 6, 52, PAGE.w - 12, 330, { tint: INK.black, name: 'answers' }), ...answer(at(0.3), 100, 'Density ALT', units.altitude(r.density, set)), ...answer(at(0.7), 100, 'TAS', units.speed(r.true, set)), ...answer(at(0.2), 230, 'Wind DIR', units.angle(bad ? null : r.from, s.variation, set)), ...answer(at(0.5), 230, 'Wind Speed', units.wind(bad ? null : r.wind, set)), ...answer(at(0.8), 230, r.head < 0 ? 'Tail Wind' : 'Head Wind', units.wind(bad ? null : Math.abs(r.head), set)), key(PAGE.x + 6, 396, 250, 84, 'Edit Input Data', shut, { size: 25 })] }
    }
  }
  const put = (what: string, text: string) => (o.sensors ? null : () => ask(d, what, text))
  return {
    title, sign: 'calculator', widgets: [
      setting(...cell(0, 0), o.sensors ? 'Pressure ALT' : 'Indicated ALT', units.altitude(now.altitude, set), put('altitude', keyed(d, 'altitude', o.altitude))), ...(o.sensors ? [] : [setting(...cell(1, 0), 'BARO', units.pressure(o.pressure, set), put('pressure', keyed(d, 'pressure', o.pressure)))]), setting(...cell(2, 0), 'CAS', units.speed(now.airspeed, set), put('airspeed', keyed(d, 'speed', o.airspeed))), setting(...cell(3, 0), 'TAT', units.temperature(now.outside, set), put('outside', digits(celsius ? o.outside : o.outside * 1.8 + 32))),
      setting(...cell(0, 1), 'HDG', units.angle(now.heading, s.variation, set), put('heading', degrees(d, o.heading))), setting(...cell(1, 1), 'TRK', units.angle(now.track, s.variation, set), put('track', degrees(d, o.track))), setting(...cell(2, 1), 'Ground Speed', units.speed(now.speed, set), put('speed', keyed(d, 'speed', o.speed))), toggle(...cell(3, 1), 'Use Sensor Data', o.sensors, () => { o.sensors = !o.sensors }),
      key(...cell(1, 3, 2), 'Compute Data', () => ask(d, 'data'), { size: 28 }),
    ],
  }
}

// ---- the satellites to come ----

const THINKING = 3 // s the unit takes over it (a guess)
// raim says whether there will be satellites enough at a place and time. Air's are never short, so there always are (4-18).
export function raim(d: Desk, p: Page): Sheet {
  const { u, s } = d, o = u.raim, set = u.settings, local = set.clock.kind === 'utc' ? 0 : set.clock.offset * 3600, now = midnight(day(o.time + local)), shut = quit(d)
  if (p.about.source !== 'begun') { // the end of the plan, and when it will be come to, until the pilot says another
    p.about.source = 'begun'
    const last = ahead(s.navigator, here(s)).filter((t) => t.leg.place && t.leg.segment !== 'missed').pop(), end = s.navigator.plan.destination
    if (last && !o.spot) o.spot = end ? { kind: end.kind, name: end.identifier, title: end.name, region: end.region, place: end.place } : null
    o.time = s.flight.time + (last?.time ?? 0)
    o.asked = -Infinity
  }
  if (p.ask === 'spot') return pick(d, { leave: shut, done: (q) => { o.spot = q; o.asked = -Infinity; p.ask = '' } })
  if (p.ask === 'time') return clock(d, { title: 'Arrival Time', day: true, shut, done: (v) => { o.time = now + v - local; o.asked = -Infinity } })
  if (p.ask === 'date') return date(d, { title: 'Arrival Date', shut, done: (v) => { o.time = midnight(v) + (o.time + local - now) - local; o.asked = -Infinity } })
  const since = s.time - o.asked, status = !o.spot || since > 1e8 ? '____________' : since < THINKING ? 'Computing' : 'RAIM Available', x = PAGE.x + 130, w = PAGE.w - 260
  return {
    title: 'Utilities – RAIM Prediction', sign: 'integrity', widgets: [
      setting(x, 58, w, 86, 'Waypoint Identifier', o.spot?.name ?? '______', () => ask(d, 'spot'), { large: 30 }), setting(x, 154, w / 2 - 5, 86, 'Arrival Date', dated(day(o.time + local)), () => ask(d, 'date')), setting(x + w / 2 + 5, 154, w / 2 - 5, 86, 'Arrival Time', written(d, o.time), () => ask(d, 'time')),
      panel(x, 254, w, 110, { tint: INK.black, name: 'status' }), words(x + w / 2, 280, 'RAIM Status', 20, { align: 'center', ink: INK.label }), words(x + w / 2, 322, status, 32, { align: 'center' }), key(x, 378, w, 98, 'Compute RAIM', o.spot ? () => { o.asked = s.time } : null, { size: 28 }),
    ],
  }
}
