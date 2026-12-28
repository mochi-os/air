// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// A place written the way the pilot has chosen (2-98, 2-99): latitude and longitude, or
// one of the grids. A place outside a national grid is written as latitude and longitude.
// The grids are worked by the usual series for the transverse Mercator projection on
// each grid's own ellipsoid, and the shift between datums by the published seven figures.

import type { Place } from '../../earth'
import { D } from '../paint'
import { place as written } from '../units'
import type { Settings } from './state'

interface Ellipsoid { a: number; f: number }
const EARTH: Ellipsoid = { a: 6378137, f: 1 / 298.257223563 }, AIRY: Ellipsoid = { a: 6377563.396, f: 1 / 299.3249646 }, MODIFIED: Ellipsoid = { a: 6377340.189, f: 1 / 299.3249646 }
interface Shift { move: readonly [number, number, number]; turn: readonly [number, number, number]; scale: number } // m, arc seconds and parts in a million, from the satellites' datum
const BRITAIN: Shift = { move: [-446.448, 125.157, -542.06], turn: [-0.1502, -0.247, -0.8421], scale: 20.4894 }
const IRELAND: Shift = { move: [-482.53, 130.596, -564.557], turn: [1.042, 0.214, 0.631], scale: -8.15 }

type Angles = { latitude: number; longitude: number }
function shifted(p: Angles, to: Ellipsoid, s: Shift): Angles { // the same place on another datum
  const e = EARTH.f * (2 - EARTH.f), sin = Math.sin(p.latitude), cos = Math.cos(p.latitude), n = EARTH.a / Math.sqrt(1 - e * sin * sin)
  const x = n * cos * Math.cos(p.longitude), y = n * cos * Math.sin(p.longitude), z = n * (1 - e) * sin, [rx, ry, rz] = s.turn.map((t) => (t / 3600) * D), k = 1 + s.scale / 1e6
  const u = s.move[0] + k * x - rz * y + ry * z, v = s.move[1] + rz * x + k * y - rx * z, w = s.move[2] - ry * x + rx * y + k * z
  const g = to.f * (2 - to.f), flat = Math.hypot(u, v)
  let latitude = Math.atan2(w, flat * (1 - g))
  for (let i = 0; i < 6; i++) latitude = Math.atan2(w + (g * to.a * Math.sin(latitude)) / Math.sqrt(1 - g * Math.sin(latitude) ** 2), flat)
  return { latitude, longitude: Math.atan2(v, u) }
}
// mercator is a place's easting and northing on a transverse Mercator grid.
export function mercator(p: Angles, on: Ellipsoid, scale: number, middle: Angles, east: number, north: number): { east: number; north: number } {
  const b = on.a * (1 - on.f), e = 1 - (b * b) / (on.a * on.a), n = (on.a - b) / (on.a + b), sin = Math.sin(p.latitude), cos = Math.cos(p.latitude), tan = sin / cos
  const v = (on.a * scale) / Math.sqrt(1 - e * sin * sin), r = (on.a * scale * (1 - e)) / (1 - e * sin * sin) ** 1.5, h = v / r - 1, less = p.latitude - middle.latitude, more = p.latitude + middle.latitude
  const arc = b * scale * ((1 + n + 1.25 * n * n + 1.25 * n ** 3) * less - (3 * n + 3 * n * n + 2.625 * n ** 3) * Math.sin(less) * Math.cos(more) + (1.875 * n * n + 1.875 * n ** 3) * Math.sin(2 * less) * Math.cos(2 * more) - (35 / 24) * n ** 3 * Math.sin(3 * less) * Math.cos(3 * more))
  const x = Math.atan2(Math.sin(p.longitude - middle.longitude), Math.cos(p.longitude - middle.longitude)), t = tan * tan
  return {
    north: arc + north + (v / 2) * sin * cos * x ** 2 + (v / 24) * sin * cos ** 3 * (5 - t + 9 * h) * x ** 4 + (v / 720) * sin * cos ** 5 * (61 - 58 * t + t * t) * x ** 6,
    east: east + v * cos * x + (v / 6) * cos ** 3 * (v / r - t) * x ** 3 + (v / 120) * cos ** 5 * (5 - 18 * t + t * t + 14 * h - 58 * t * h) * x ** 5,
  }
}
const BANDS = 'CDEFGHJKLMNPQRSTUVWX', ROWS = 'ABCDEFGHJKLMNPQRSTUV'
const five = (n: number) => String(Math.floor(n)).padStart(5, '0')
const letters = (east: number, north: number): string => { // the national grids' squares: each of 500 km, then each of 100
  const column = Math.floor(east / 1e5), row = Math.floor(north / 1e5), LETTERS = 'ABCDEFGHJKLMNOPQRSTUVWXYZ'
  return LETTERS[(3 - Math.floor(row / 5)) * 5 + Math.floor(column / 5) + 2] + LETTERS[(4 - (row % 5)) * 5 + (column % 5)]
}
// zoned is the world's own grid: sixty zones of six degrees, with the exceptions about Norway and Svalbard.
export function zoned(p: Angles): { zone: number; band: string; east: number; north: number } | null {
  const latitude = p.latitude / D, longitude = ((p.longitude / D + 540) % 360) - 180
  if (latitude < -80 || latitude > 84) return null
  let zone = Math.floor((longitude + 180) / 6) + 1
  if (latitude >= 56 && latitude < 64 && longitude >= 3 && longitude < 12) zone = 32
  if (latitude >= 72 && longitude >= 0 && longitude < 42) zone = longitude < 9 ? 31 : longitude < 21 ? 33 : longitude < 33 ? 35 : 37
  const at = mercator(p, EARTH, 0.9996, { latitude: 0, longitude: (zone * 6 - 183) * D }, 500000, latitude < 0 ? 1e7 : 0)
  return { zone, band: BANDS[Math.min(19, Math.floor((latitude + 80) / 8))], ...at }
}
export function position(p: Place, form: Settings['form']): [string, string] {
  const degrees = (): [string, string] => written(p, 'minutes')
  if (form === 'minutes' || form === 'seconds' || form === 'degrees') return written(p, form)
  if (form === 'swiss') { // the Swiss survey's own approximation, good to a metre
    const a = ((p.latitude / D) * 3600 - 169028.66) / 1e4, b = ((p.longitude / D) * 3600 - 26782.5) / 1e4
    const east = 2600072.37 + 211455.93 * b - 10938.51 * b * a - 0.36 * b * a * a - 44.54 * b ** 3, north = 1200147.07 + 308807.95 * a + 3745.25 * b * b + 76.63 * a * a - 194.56 * b * b * a + 119.79 * a ** 3
    return east > 2480000 && east < 2840000 && north > 1070000 && north < 1300000 ? [String(Math.round(east)), String(Math.round(north))] : degrees()
  }
  if (form === 'british') {
    const g = mercator(shifted(p, AIRY, BRITAIN), AIRY, 0.9996012717, { latitude: 49 * D, longitude: -2 * D }, 400000, -100000)
    return g.east >= 0 && g.east < 700000 && g.north >= 0 && g.north < 1300000 ? [`${letters(g.east, g.north)} ${five(g.east % 1e5)}`, five(g.north % 1e5)] : degrees()
  }
  if (form === 'irish') {
    const g = mercator(shifted(p, MODIFIED, IRELAND), MODIFIED, 1.000035, { latitude: 53.5 * D, longitude: -8 * D }, 200000, 250000)
    return g.east >= 0 && g.east < 400000 && g.north >= 0 && g.north < 500000 ? [`${'ABCDEFGHJKLMNOPQRSTUVWXYZ'[(4 - Math.floor(g.north / 1e5)) * 5 + Math.floor(g.east / 1e5)]} ${five(g.east % 1e5)}`, five(g.north % 1e5)] : degrees()
  }
  const g = zoned(p)
  if (!g) return degrees()
  if (form === 'mercator') return [`${String(g.zone).padStart(2, '0')} ${g.band} ${String(Math.round(g.east)).padStart(6, '0')}E`, `${String(Math.round(g.north)).padStart(7, '0')}N`]
  const column = 'ABCDEFGHJKLMNPQRSTUVWXYZ'[((g.zone - 1) % 3) * 8 + Math.floor(g.east / 1e5) - 1], row = ROWS[(Math.floor(g.north / 1e5) + (g.zone % 2 ? 0 : 5)) % 20]
  return [`${String(g.zone).padStart(2, '0')}${g.band} ${column}${row} ${five(g.east % 1e5)}`, five(g.north % 1e5)]
}
