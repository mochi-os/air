// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The flight display: the attitude over the whole of its side with the scales, the
// compass, the fields and the keys on it, and what is touched there. Its keys are the
// values themselves: a tap on one hands it the knob and opens its menu.
// (190-01717-10 Rev U, 3-9 to 3-14, 3-21, 5-3, 5-4, 11-1 to 11-3.)

import { bearing, box, type Context, fall, INK, line, MINUTE, put, shape, width, write } from '../paint'
import { awareness, needle } from '../suite'
import { key, type Layout, type Widget, zone } from '../touch'
import { pressure } from '../units'
import { attitude, type Box, extreme, frame, type Frame } from './attitude'
import { choose, controls, drawn, LABEL } from './controls'
import { deviation, prompted, ranging, reach, rose, spun, status } from './rose'
import { blinks, clear, type Control, open, type Room } from './state'
import { air, airspeed, altitudes, beacon, climbing, radar, slopes, testing } from './tapes'

// time is the clock or the timer as its key shows it.
export function time(r: Room): { name: string; text: string; unit: string } {
  const { u, s } = r, o = u.setup.clock, two = (n: number) => String(Math.floor(n)).padStart(2, '0')
  if (o.mode === 'timer') { const t = u.timer.held + (u.timer.running ? u.clock - u.timer.since : 0); return { name: 'Timer', text: `${Math.floor(t / 3600)}:${two((t / 60) % 60)}:${two(t % 60)}`, unit: '' } }
  const minutes = (((Math.floor(s.flight.time / 60) + (o.form === 'utc' ? 0 : o.offset)) % 1440) + 1440) % 1440, hour = Math.floor(minutes / 60)
  if (o.form === 'twelve') return { name: 'Clock', text: `${hour % 12 || 12}:${two(minutes % 60)}`, unit: hour < 12 ? 'AM' : 'PM' }
  return { name: 'Clock', text: `${two(hour)}:${two(minutes % 60)}`, unit: o.form === 'utc' ? 'UTC' : 'LCL' }
}
// field is a value the knob can be put to, edged and lit while it is.
function field(c: Context, b: Box, name: string, value: string, unit: string, chosen: boolean, tint: string): void {
  box(c, 1, 1, b.w - 2, b.h - 2, 5, chosen ? fall(c, 0, b.h, '#0c6d77', '#04343b') : fall(c, 0, b.h, '#232b34', '#040506'), chosen ? INK.cyan : INK.edge, chosen ? 2 : 1.5)
  if (name) write(c, name, b.w / 2, 12, 14, INK.white, 'center')
  put(c, { text: value, unit }, b.w / 2, name ? 28 : b.h / 2 + 1, name ? 20 : 19, tint, 'center')
}

function scene(r: Room, a: Frame, bare: boolean): (c: Context) => void {
  const { u, s, w, k } = r
  return (c) => {
    attitude(c, u, s, w, k, a)
    airspeed(c, u, s, a)
    const shift = !bare && slopes(c, u, s, a)
    altitudes(c, u, s, a)
    climbing(c, u, s, a)
    rose(c, k, u, s, w, a, bare)
    deviation(c, u, s, a)
    if (bare) return
    radar(c, u, s, w, a, shift)
    beacon(c, s, a)
    air(c, u, s, a)
    status(c, u, s, a.status)
    // the words that stand by the compass
    let y = a.plate.y
    const say = (text: string, ink: string, ground: string, lit = true) => { const wide = width(c, text, 17, 600) + 12; if (lit) { box(c, a.plate.x - wide / 2, y - 12, wide, 24, 2, ground); write(c, text, a.plate.x, y + 1, 17, ink, 'center', 600) } y += 29 }
    const worst = s.alerts[0], state = awareness(s, w)
    if (worst) say(worst.threat === 'terrain' ? 'TERRAIN' : worst.threat.toUpperCase(), worst.level === 'warning' ? INK.white : INK.black, worst.level === 'warning' ? '#d00000' : INK.yellow, u.clock - u.warned.terrain > 5 || blinks(u.clock))
    else if (state) say(state, state === 'TER N/A' ? INK.black : state === 'TER INHB' || state === 'TER TEST' ? INK.white : INK.green, state === 'TER N/A' ? INK.yellow : 'rgba(0,0,0,0.75)')
    if (s.contacts.some((t) => t.level === 'advisory')) say('TRAFFIC', INK.black, INK.yellow, u.clock - u.warned.traffic > 5 || blinks(u.clock))
    if (testing(u)) say('RA TEST', INK.white, 'rgba(0,0,0,0.75)')
    if (u.unstable) say(u.unstable, INK.black, INK.yellow, blinks(u.clock))
  }
}
// bar_ is the strip at the foot that says what the knob turns (1-15, 3-12).
function strip(r: Room, b: Box): Widget {
  const { u } = r
  return zone(b.x, b.y, b.w, b.h, { paint: (c) => {
    const all = controls(u), size = 14
    let x = b.w - 122 - all.reduce((n, o) => n + width(c, LABEL[o], size) + 15, 0)
    box(c, x - 4, 1, b.w - x + 4, b.h - 1, [4, 0, 0, 0], '#0a0c0f', '#555d66', 1)
    for (const o of all) {
      const wide = width(c, LABEL[o], size) + 15, on = u.control.which === o
      if (on) box(c, x, 3, wide - 2, b.h - 5, 2, '#0a5058')
      write(c, LABEL[o], x + wide / 2 - 1, b.h / 2 + 1, size, on ? INK.cyan : INK.white, 'center')
      if (o !== all[all.length - 1]) line(c, [[x + wide - 1, 5], [x + wide - 1, b.h - 4]], '#767f88', 1)
      x += wide
    }
    c.beginPath()
    c.arc(x + 13, b.h / 2 + 1, 6, 0, 7)
    c.strokeStyle = INK.cyan
    c.lineWidth = 2
    c.stroke()
    shape(c, [[x + 3, b.h / 2 + 1], [x + 10, b.h / 2 - 4], [x + 10, b.h / 2 + 6]], INK.cyan)
    const word = u.control.which === 'setting' ? 'Push STD' : u.control.which === 'altitude' && u.setup.knob === 'coarse' ? 'Push Fine' : u.control.which === 'course' ? 'Push Direct' : 'Push Sync'
    write(c, word, x + 26, b.h / 2 + 1, 14, INK.white)
  } })
}

export function primary(r: Room): Layout {
  const { u, s } = r, a = frame(u), bare = extreme(u, s), pick = (which: Control) => () => { if (u.control.which === which && u.control.open) u.control.open = false; else choose(u, which); clear(r.p) }, on = (which: Control) => u.control.which === which
  const out: Widget[] = [zone(0, 0, a.wide, 768, { name: 'attitude', paint: scene(r, a, bare), press: () => { u.control.open = false } })]
  out.push(zone(a.speed.x, a.speed.y, a.speed.w, a.speed.h, { name: 'airspeed', press: () => { u.control.open = false; open(u, r.p, 'menu:speeds') } }))
  out.push(zone(a.altitude.x, a.altitude.y + a.altitude.h / 2 + 34, a.altitude.w, a.altitude.h / 2 - 34, { name: 'minimums', press: () => { u.control.open = false; open(u, r.p, 'entry:minimums') } }))
  if (u.setup.rose.map && !bare) out.push(zone(a.rose.x - 130, a.rose.y - 110, 260, 240, { name: 'compass map', move: (_, dy) => { u.swiped -= dy; while (Math.abs(u.swiped) > 45) { reach(u, u.swiped > 0 ? -1 : 1); u.swiped -= Math.sign(u.swiped) * 45 } } })) // a finger up it closes in, and down it draws back (1-16)
  // the heading flown stays, whatever else goes
  const free = u.gyro !== null, heading = zone(a.heading.x, a.heading.y, a.heading.w, a.heading.h, { name: 'heading flown', press: () => open(u, r.p, 'menu:gyro'), paint: (c) => {
    if (free) { box(c, 14, -17, a.heading.w - 28, 17, [4, 4, 0, 0], INK.black); write(c, 'FREE', a.heading.w / 2, -8, 14, INK.white, 'center') }
    shape(c, [[1, 1], [a.heading.w - 1, 1], [a.heading.w - 1, a.heading.h - 1], [a.heading.w / 2 + 9, a.heading.h - 1], [a.heading.w / 2, a.heading.h + 8], [a.heading.w / 2 - 9, a.heading.h - 1], [1, a.heading.h - 1]], INK.black, INK.white, 1.8)
    write(c, `${bearing(spun(u, s))}°`, a.heading.w / 2 + 3, a.heading.h / 2 + 1, 33, INK.white, 'center')
  } })
  out.push(heading)
  if (!bare) {
    const n = needle(s), wide = a.altitude, tops = (which: 'altitude' | 'airspeed', b: Box) => zone(b.x, b.y - 32, b.w, 32, { name: which === 'altitude' ? 'altitude chosen' : 'airspeed chosen', press: pick(which) })
    out.push(tops('altitude', a.altitude))
    if (u.fitted.airspeed) out.push(tops('airspeed', a.speed))
    const wrong = u.pressure.since !== null, set = pressure(s.baro.pressure, u.setup.units), flash = wrong && blinks(u.clock)
    out.push(zone(wide.x, wide.y + wide.h, wide.w, 32, { name: 'setting', press: pick('setting'), paint: (c) => {
      box(c, 1, 1, wide.w - 2, 30, [0, 0, 5, 5], flash ? INK.yellow : on('setting') ? fall(c, 0, 30, '#0c6d77', '#04343b') : fall(c, 0, 30, '#232b34', '#040506'), on('setting') ? INK.cyan : INK.edge, 1.5)
      const ink = flash ? INK.black : INK.cyan
      if (s.baro.standard) write(c, 'STD BARO', wide.w / 2, 17, 18, ink, 'center'); else put(c, set, wide.w / 2, 17, 20, ink, 'center')
    } }))
    out.push(zone(a.bug.x, a.bug.y, a.bug.w, a.bug.h, { name: 'heading chosen', press: pick('heading'), paint: (c) => field(c, a.bug, 'HDG', `${bearing(s.bugs.heading)}°`, '', on('heading'), INK.cyan) }))
    const guided = s.source === 'gps' && !n.name
    out.push(zone(a.course.x, a.course.y, a.course.w, a.course.h, { name: 'course chosen', press: pick('course'), paint: (c) => field(c, a.course, 'CRS', guided ? '___°' : `${bearing(n.course)}°`, '', on('course'), s.source === 'gps' ? INK.magenta : INK.cyan) }))
    if (u.fitted.climb) out.push(zone(a.rate.x, a.rate.y, a.rate.w, a.rate.h, { name: 'climb chosen', press: pick('climb'), paint: (c) => field(c, a.rate, 'VS', s.bugs.climb === null ? '____' : String(Math.round(s.bugs.climb / MINUTE)), '', on('climb'), INK.cyan) }))
    if (u.setup.ranging) out.push(zone(a.ranging.x, a.ranging.y, a.ranging.w, a.ranging.h, { name: 'ranging', press: () => open(u, r.p, 'menu:ranging'), paint: (c) => ranging(c, u, s, { ...a.ranging, x: 0, y: 0 }) }))
    if (u.setup.clock.shown) { const t = time(r); out.push(key(a.clock.x, a.clock.y, a.clock.w, a.clock.h, t.name, () => { u.control.open = false; open(u, r.p, 'menu:clock') }, { value: { text: t.text, unit: t.unit }, size: 14, large: 17, tint: INK.white, name: 'clock' })) }
    const due = prompted(u, s) && blinks(u.clock)
    out.push(key(a.needles.key.x, a.needles.key.y, a.needles.key.w, a.needles.key.h, 'CDI', () => { u.control.open = false; open(u, r.p, 'menu:source') }, { size: 16, chosen: due }))
  }
  out.push(bare ? key(a.menu.x, a.menu.y, a.menu.w, a.menu.h, 'AHRS', () => open(u, r.p, 'menu:sensors'), { size: 17, sign: 'dial' }) : key(a.menu.x, a.menu.y, a.menu.w, a.menu.h, 'Menu', () => { u.control.open = false; open(u, r.p, 'menu:primary') }, { size: 17, sign: 'utilities' }))
  out.push(...corner(r, a), strip(r, a.bar_), ...drawn(r, a.narrow ? 91 : a.middle - 165, a.bar_.y - 122))
  return { widgets: out }
}
// corner is the key that shares out the screen. With the map put away an alert takes its place, flashing, and brings the page it belongs to (5-4, 11-3).
function corner(r: Room, a: Frame): Widget[] {
  const { u, s } = r, b = a.full, full = u.split === 'full', worst = s.alerts[0], traffic = s.contacts.some((t) => t.level === 'advisory')
  if (full && (worst || traffic)) {
    const page = worst ? 'terrain' : 'traffic', warning = worst?.level === 'warning'
    return [key(b.x, b.y, b.w, b.h, worst ? 'Terrain' : 'Traffic', () => { u.split = 'narrow'; u.trail = ['home', 'map', page]; u.map.windows = [] }, { size: 16, sign: page, paint: (c) => { if (blinks(u.clock)) box(c, 1, 1, b.w - 2, b.h - 2, 6, warning ? 'rgba(255,0,0,0.5)' : 'rgba(255,240,0,0.42)', warning ? INK.red : INK.yellow, 2.5) } })]
  }
  return [key(b.x, b.y, b.w, b.h, full ? 'Split' : 'Full', () => { u.split = full ? 'narrow' : 'full'; clear(u.flight) }, { size: 17, sign: full ? 'split' : 'full', name: 'full' })]
}
