// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The J-20's helmet display (claude/plans/air-j20.md, Cockpit): what the pilot
// sees on the visor wherever the head turns. It stands beside the head-up
// display and does not replace it, so it carries the cueing the combiner cannot
// - a target behind the shoulder, the seeker sent after it - and only as much
// flight information as a pilot looking away still needs.
//
// What is known of the real thing (tools/j20/references/research/cockpit.md,
// section 8, and the sweep of 30 December 2026): the aircraft very probably
// carries a display helmet, since its tracker sits above the ejection seat's
// headrest, where our own photographs show a bar with two round lenses and the
// build already makes them (tools/j20 seat.py, seat.lens). Its field is most
// likely 40 by 30 degrees, which appears independently in AVIC's own brochure
// and in a Chinese account of the helmet's generations that names the J-20
// series; one other article says 36 degrees instead. No official source
// confirms either, and no picture of its symbols exists at all, so everything
// drawn here is a guess.
//
// Pure: places are the tangents of angles off the line the pilot looks along, x
// right and y up (station.ts Pen), so the engine lays them over the world
// wherever the head is pointed.
import { outside } from './j15t-hud'
import { FIELD as GLASS, visible } from './j20hud'
import { cue, store } from './j20screens'
import type { Keys } from './joints'
import { CAPITAL, tangents, type Attitude, type Flight, type Pen, type Vector } from './station'

const D = Math.PI / 180
const t = (angle: number) => Math.tan(angle * D)
const whole = (v: number) => String(Math.round(v) || 0)
const fixed = (v: number, places: number) => v.toFixed(places) // i18n-format-ok: the jet's own display

// FIELD is what the visor covers: 40 degrees across by 30 up and down.
export const FIELD = { left: t(-20), right: t(20), bottom: t(-15), top: t(15) }

const SIZE = t(0.75) // the letters': a capital stands 0.53 degrees high, larger than the combiner's, the visor being nearer the eye
export const LEGIBLE = { letter: SIZE * CAPITAL, middle: 0 }

// EDGE is how near the field's own edge anything is held, and HELD where a
// horizon out of sight is pinned.
const EDGE = { x: t(18.5), y: t(13.5) }
const HELD = t(12.4)

const turned = (radians: number) => String(Math.round((((radians / D) % 360) + 360) % 360) % 360 || 360).padStart(3, '0')
const inside = (x: number, y: number) => Math.abs(x) <= EDGE.x && Math.abs(y) <= EDGE.y

// AWAY is how far the head turns off the jet's own line before the visor shows
// anything, as the Typhoon's: nearer, its symbols would lie over the head-up
// display's, which says the same things. The glass reaches 14 degrees out.
export const AWAY = 23 * D

// shows is whether the visor is lit: the head turned that far, and pointed out of
// the cockpit, over the sill its build measures (tools/j20 interior.py sill), so
// nothing is drawn over the instruments.
export function shows(f: Flight, sill: Keys): boolean {
  const { body: { forward: nose }, head: { forward: eyes } } = f
  return nose.x * eyes.x + nose.y * eyes.y + nose.z * eyes.z < Math.cos(AWAY) && outside(f, sill)
}

// READINGS is the ground the readings along the visor's edges stand on, degrees from
// its middle, and RIM the combiner's glass with its frame. reads is whether none of
// the one lies on the other, which writes the same things: they show all together,
// once the head is far enough round. The marks to aim by need no such room.
const READINGS = [-18.4, -16.5, -14.5, -1.5, 1.5, 14.5, 16.5, 18.4].flatMap((x) => [-13.6, -11, 9, 12.2].map((y) => [t(x), t(y)]))
const RIM = { left: GLASS.left - t(1), right: GLASS.right + t(1), bottom: GLASS.bottom - t(1), top: GLASS.top + t(1) }
const reads = ({ body, head: { forward, right, up } }: Flight) => READINGS.every(([x, y]) => {
  const at = tangents(body, { x: forward.x + right.x * x + up.x * y, y: forward.y + right.y * x + up.y * y, z: forward.z + right.z * x + up.z * y })
  return !at.ahead || at.x < RIM.left || at.x > RIM.right || at.y < RIM.bottom || at.y > RIM.top
})

// glazed is whether a line of sight passes through the combiner, which has its own
// say about what lies there.
const glazed = (f: Flight, toward: Vector) => {
  const at = tangents(f.body, toward)
  return at.ahead && visible(at.x, at.y)
}

// horizon is the world's own, in the head's frame: the places whose line of
// sight lies level. It is a straight line there, so its ends at the field's
// sides are enough, and null where the head looks so near straight up or down
// that it has none.
export function horizon(head: Attitude, left: number, right: number): [number, number, number, number] | null {
  const up = head.up.y
  if (Math.abs(up) < 1e-3) return null
  const at = (x: number) => -(head.forward.y + head.right.y * x) / up
  return [left, at(left), right, at(right)]
}

// draw puts the display on the visor.
export function draw(on: Pen, f: Flight, scale = 1): void {
  const write = (words: string, x: number, y: number, align: 'left' | 'center' | 'right' = 'left', size = SIZE) => on.text(words, t(x), t(y), size, align, 0)

  // the world's horizon, held at the edge once it is out of sight so the pilot
  // keeps it with the head turned away
  const level = horizon(f.head, -t(10), t(10))
  if (level) {
    const middle = (level[1] + level[3]) / 2
    if (Math.abs(middle) <= HELD) on.line(level[0], level[1], level[2], level[3])
    else {
      // pinned, and drawn in pieces so it is not read for the true one
      const at = Math.sign(middle) * HELD
      for (let k = 0; k < 6; k++) {
        const from = -t(10) + (k * 2 * t(10)) / 6, to = from + t(10) / 6
        on.line(from, at, to, at)
      }
    }
  }

  // where the pilot looks: the sighting cross, left open in the middle so it
  // never hides what is being looked at
  const gap = t(0.6), arm = t(1.7)
  on.line(-arm, 0, -gap, 0)
  on.line(gap, 0, arm, 0)
  on.line(0, gap, 0, arm)
  on.line(0, -arm, 0, -gap)

  // the speed, the height and the heading, in the corners, where they do not
  // stand over what the head is pointed at
  const reading = reads(f)
  if (reading) {
    write(whole(f.airspeed * 3.6), -18.2, 11.5)
    write('KM/H', -18.2, 10.4, 'left', SIZE * 0.75)
    write(whole(f.altitude), 18.2, 11.5, 'right')
    write('M', 18.2, 10.4, 'right', SIZE * 0.75)
    if (f.radar !== null) write(`R ${whole(f.radar)}`, 18.2, 9.3, 'right', SIZE * 0.85)
    write(turned(f.heading - f.variation), 0, -13, 'center')
    write(`G ${fixed(f.load, 1)}`, -18.2, -13, 'left', SIZE * 0.85)
    write(`M ${fixed(f.mach, 2)}`, 18.2, -13, 'right', SIZE * 0.85)
  }

  // every contact a sensor holds, wherever the head is pointed, but for those seen
  // through the combiner
  for (const contact of f.contacts) {
    const at = tangents(f.head, contact.toward)
    const x = at.x / scale, y = at.y / scale
    if (!at.ahead || !inside(x, y) || glazed(f, contact.toward)) continue
    const half = t(contact.chosen ? 0.85 : 0.6)
    if (contact.ship) on.path([x - half, y - half, x + half, y - half, x + half, y + half, x - half, y + half, x - half, y - half])
    else on.ring(x, y, half)
    if (contact.kind === 'friend') on.line(x - half, y - half, x + half, y + half)
    if (contact.chosen) {
      on.ring(x, y, half * 1.9)
      write(fixed(contact.range / 1000, 1), Math.atan(x) / D + 1.6, Math.atan(y) / D - 1.5, 'left', SIZE * 0.85)
    }
  }

  // the chosen target off the visor as well: a line the way to turn the head
  const target = f.target
  if (target) {
    const at = tangents(f.head, target.toward)
    if (!at.ahead || !inside(at.x / scale, at.y / scale)) {
      const turn = Math.atan2(at.y, at.x) + (at.ahead ? 0 : Math.PI)
      on.line(Math.cos(turn) * t(3.2), Math.sin(turn) * t(3.2), Math.cos(turn) * t(6.4), Math.sin(turn) * t(6.4))
    }
  }

  // where the weapon's own seeker looks, which the helmet can send off the nose
  if (f.mode !== 'navigation' && f.weapon?.toward) {
    const at = tangents(f.head, f.weapon.toward)
    const x = at.x / scale, y = at.y / scale
    if (at.ahead && inside(x, y) && !glazed(f, f.weapon.toward)) {
      on.ring(x, y, t(1.5))
      for (const a of [0, 90, 180, 270]) {
        const c = Math.cos(a * D), s = Math.sin(a * D)
        on.line(x + c * t(1.5), y + s * t(1.5), x + c * t(2.0), y + s * t(2.0))
      }
    }
  }

  // the weapon and what the shot waits for
  if (f.mode === 'navigation' || !f.weapon) return
  if (reading) write(`${store('english', f.weapon.name)} ${f.weapon.count}`, -18.2, -11.7, 'left', SIZE * 0.85)
  const waiting = cue(f)
  if (f.armed && f.weapon.ready && Math.floor(f.time * 4) % 2 === 0) write('SHOOT', 0, -11.5, 'center', SIZE * 1.2)
  else if (waiting === 'safe') write('SAFE', 0, -11.5, 'center', SIZE * 1.2)
}
