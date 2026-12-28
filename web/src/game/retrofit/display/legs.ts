// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The shared chart with the legs already flown in grey, as this display shows them on
// every map it has: magenta the one being flown, white what is still to come (5-47).

import { type Chart, type Kit, type Look, plot as chart, type Sight } from '../chart'
import { type Context, line, within } from '../paint'
import type { Suite, World } from '../suite'
import { trail } from '../../garmin/map'

const PAST = '#8d949b', CLEAR = 9 // dots left free at each end, for the mark there
type Points = [number, number][]
function shortened(points: Points): Points {
  if (points.length < 2) return points
  const pull = ([x, y]: [number, number], [u, v]: [number, number]): [number, number] => { const long = Math.hypot(u - x, v - y), share = Math.min(CLEAR / (long || 1), 0.45); return [x + (u - x) * share, y + (v - y) * share] }
  const last = points.length - 1
  return [pull(points[0], points[1]), ...points.slice(1, last), pull(points[last], points[last - 1])]
}
export function plot(c: Context, k: Kit, s: Suite, w: World, m: Chart, a: Look, now = s.time): Sight {
  const n = s.navigator, at = n.stretches.findIndex((x) => x.leg.key === n.active)
  if (at < 1) return chart(c, k, s, w, m, a, now)
  const past = n.stretches.slice(0, at), sight = chart(c, k, { ...s, navigator: { ...n, stretches: n.stretches.map((x, i) => (i < at ? { ...x, pieces: [], round: [] } : x)) } }, w, m, a, now)
  c.save()
  c.translate(a.x, a.y)
  within(c, 0, 0, a.w, a.h, () => { for (const x of past) for (const piece of [...x.pieces, ...x.round]) for (const points of trail(sight.view, piece)) if (points.length > 1) line(c, shortened(points.map((p) => [p.x, p.y])), PAST, 3) })
  c.restore()
  return sight
}
