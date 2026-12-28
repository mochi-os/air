// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Default Navigation page of the smaller units (1-6, 3-47, 3-128, 3-129): the needle
// large, the leg being flown, six fields of the pilot's choice, and the keys that choose
// the needle's source and hold the leg.

import { observe, read } from '../../garmin/guidance'
import { box, type Context, INK, line, shape, write } from '../paint'
import { here, needle } from '../suite'
import { key, type Layout, zone } from '../touch'
import * as units from '../units'
import { item, PAGE, quit, setting, type Sheet, slide } from './frame'
import { corner, deed, fielding, titled } from './map'
import { status } from './mapping'
import { bearing, degrees } from './patterns'
import { ask, type Desk, open, type Page, settings } from './state'

const FIELD = { w: PAGE.w / 3, h: 84 }
export function needles(d: Desk, p: Page): Sheet {
  const { u, s } = d, set = u.settings, n = s.navigator, setup = p.ask === 'fields' || p.ask.startsWith('field '), observed = n.observed
  if (p.ask === 'course') return bearing(d, 'OBS Course', (v) => observe(n, v), quit(d))
  const at = (i: number): [number, number] => [PAGE.x + (i % 3) * FIELD.w, i < 3 ? 6 : 300], over = ((): Layout | null => {
    if (p.ask === 'menu') return slide(d, 'Default Navigation Menu', [{ columns: 2, high: 92, items: [item('Configure User Fields', () => ask(d, 'fields')), item('CDI Scale', () => { quit(d)(); open(d, 'scale') }, { value: n.unit.width === null ? 'Auto' : `${units.joined(units.distance(n.unit.width, set.units))}`, size: 21, large: 26 })] }])
    if (p.ask.startsWith('field ')) { const i = Number(p.ask.slice(6)); return fielding(d, set.fields[i], (f) => { set.fields = set.fields.map((o, k) => (k === i ? f : o)); p.ask = 'fields' }, i > 2) }
    return null
  })()
  const source = deed(d, 'needle'), obs = deed(d, 'observe'), third = (PAGE.w - 28) / 3
  return {
    ground: 'black', over, menu: () => ask(d, 'menu'), back: setup ? quit(d) : undefined,
    widgets: [
      ...set.fields.flatMap((f, i) => { const [x, y] = at(i); return setup ? [key(x + 4, y + 2, FIELD.w - 8, FIELD.h - 4, titled(f), () => ask(d, `field ${i}`), { size: 23, ink: INK.cyan, name: `field ${i}` })] : corner(d, f, x, y, FIELD.w, FIELD.h, s.flight.track, 'rgba(0,0,0,0)') }),
      zone(PAGE.x + 8, 98, PAGE.w - 16, 66, { name: 'status', press: () => open(d, 'plan'), paint: (c) => status(c, d, 0, 0, PAGE.w - 16, 132) }), zone(PAGE.x + 8, 168, PAGE.w - 16, 124, { name: 'needle', paint: (c) => scale(c, d, PAGE.w - 16, 124) }),
      ...(setup ? [key(PAGE.x + 8, 394, PAGE.w / 2 - 14, 84, 'Restore Defaults', () => { set.fields = settings().fields }, { size: 25 }), key(PAGE.x + PAGE.w / 2 + 6, 394, PAGE.w / 2 - 14, 84, 'Done', quit(d), { size: 27 })]
        : [setting(PAGE.x + 8, 394, third, 84, 'CDI', source.value!, source.press), key(PAGE.x + 14 + third, 394, third, 84, obs.words, obs.words === 'OBS' && observed === null && obs.press ? () => { obs.press!(); ask(d, 'course', degrees(d, n.observed ?? 0)) } : obs.press, { lamp: obs.words === 'Unsuspend' ? undefined : (obs.lamp ?? false), size: 25, name: 'observe' }), setting(PAGE.x + 20 + third * 2, 394, third, 84, 'OBS Course', units.angle(observed, s.variation, set.units), observed === null ? null : () => ask(d, 'course', degrees(d, observed)))]),
    ],
  }
}
// scale is the needle over its dots, wide enough to fly by, with the flag that says to or from and what full scale is.
function scale(c: Context, d: Desk, w: number, h: number): void {
  const { s, u } = d, o = needle(s), gps = o.source === 'gps', r = gps ? read(s.navigator, here(s)) : null, middle = w / 2, y = 46, reach = w * 0.4, ink = gps ? INK.magenta : INK.green
  box(c, 0, 0, w, h, 5, '#05070a', INK.edge, 1.4)
  for (const k of [-1, -0.5, 0.5, 1]) { c.beginPath(); c.arc(middle + k * reach, y, 7, 0, 7); c.strokeStyle = INK.white; c.lineWidth = 2.4; c.stroke() }
  line(c, [[middle, 10], [middle, 82]], INK.white, 2)
  if (o.across !== null) {
    const x = middle - Math.max(-1, Math.min(1, o.across)) * reach
    line(c, [[x, 8], [x, 84]], ink, 7)
    shape(c, o.from ? [[middle - 13, 30], [middle + 13, 30], [middle, 54]] : [[middle - 13, 58], [middle + 13, 58], [middle, 34]], INK.white, INK.black, 1)
  }
  const wide = gps ? (r ? r.scale : s.navigator.scale) : null
  write(c, gps ? 'GPS' : o.localiser ? 'LOC' : 'VOR', 18, 104, 21, ink)
  write(c, o.name || '______', middle - 130, 104, 21, ink, 'right')
  write(c, o.across === null ? '' : o.from ? 'FROM' : 'TO', middle, 104, 21, INK.white, 'center')
  if (wide !== null) write(c, `Scale ${units.joined(units.distance(wide, u.settings.units))}`, w - 18, 104, 21, INK.label, 'right')
  else write(c, units.joined(units.angle(o.course + s.variation, s.variation, u.settings.units)), w - 18, 104, 21, INK.label, 'right')
}
