// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The shapes a flight plan's path is made of: lines along the earth's great
// circles and arcs about a point, on the ellipsoid, and the turns that join
// one to the next. Lengths are metres, angles radians, courses true. Across
// is how far right of the path a place lies.

import { destination, geodesic, type Place } from '../earth'

const MEAN = 6371008.8 // the earth's mean radius
const FULL = 2 * Math.PI

// turned brings an angle into one turn from north; signed into half a turn either way.
export const turned = (angle: number) => ((angle % FULL) + FULL) % FULL
export const signed = (angle: number) => {
  const a = turned(angle)
  return a > Math.PI ? a - FULL : a
}

// Line runs along a great circle: from start to end, measured from its origin the way it points. Either may be behind the origin.
export interface Line {
  kind: 'line'
  origin: Place
  bearing: number // at the origin
  start: number
  end: number
}
// Arc runs about a centre from one bearing of it, clockwise where its sweep is positive: a turn to the right.
export interface Arc {
  kind: 'arc'
  centre: Place
  radius: number
  start: number
  sweep: number
}
export type Piece = Line | Arc
// State is where something is and the way it moves.
export interface State {
  place: Place
  course: number
}
export interface Near {
  along: number // from the piece's beginning, before it where negative
  across: number // right of it
  course: number // the piece's own there
}

// ahead is the place a distance along a bearing, behind where it is negative.
export const ahead = (from: Place, bearing: number, distance: number): Place => (distance < 0 ? destination(from, bearing + Math.PI, -distance) : distance === 0 ? from : destination(from, bearing, distance))

// slant is a line's course a distance from its origin: a great circle's bearing changes along it.
function slant(line: Line, s: number): number {
  if (Math.abs(s) < 1) return turned(line.bearing)
  const g = geodesic(line.origin, ahead(line.origin, line.bearing, s))
  return turned(s < 0 ? g.arrival + Math.PI : g.arrival)
}

export const length = (piece: Piece) => (piece.kind === 'line' ? piece.end - piece.start : piece.radius * Math.abs(piece.sweep))

// at is the state a distance along a piece, past either end too.
export function at(piece: Piece, s: number): State {
  if (piece.kind === 'line') return { place: ahead(piece.origin, piece.bearing, piece.start + s), course: slant(piece, piece.start + s) }
  const side = piece.sweep < 0 ? -1 : 1
  const place = destination(piece.centre, piece.start + (side * s) / piece.radius, piece.radius)
  return { place, course: turned(geodesic(place, piece.centre).bearing - (side * Math.PI) / 2) }
}
export const begin = (piece: Piece) => at(piece, 0)
export const finish = (piece: Piece) => at(piece, length(piece))

// near is where a place stands against a piece, or against the line or circle it is part of beyond its ends.
export function near(piece: Piece, place: Place): Near {
  if (piece.kind === 'arc') {
    const g = geodesic(piece.centre, place)
    const side = piece.sweep < 0 ? -1 : 1
    const from = turned(side * (g.bearing - piece.start))
    const spare = FULL - Math.abs(piece.sweep) // the part of the circle that is not the arc: its nearer half is before the beginning
    const angle = from > Math.abs(piece.sweep) + spare / 2 ? from - FULL : from
    return { along: angle * piece.radius, across: side * (piece.radius - g.distance), course: turned(g.bearing + (side * Math.PI) / 2) }
  }
  let s = 0, across = 0, course = piece.bearing
  for (let k = 0; k < 8; k++) {
    const here = k === 0 ? { place: piece.origin, course: piece.bearing } : { place: ahead(piece.origin, piece.bearing, s), course: slant(piece, s) }
    const g = geodesic(here.place, place)
    const angle = g.distance / MEAN, off = g.bearing - here.course
    const step = MEAN * Math.atan2(Math.sin(angle) * Math.cos(off), Math.cos(angle))
    across = g.distance === 0 ? 0 : MEAN * Math.asin(Math.sin(angle) * Math.sin(off))
    course = here.course
    s += step
    if (Math.abs(step) < 0.005) break
  }
  return { along: s - piece.start, across, course: turned(course) }
}

// between is the line from one place to another.
export function between(from: Place, to: Place): Line {
  const g = geodesic(from, to)
  return { kind: 'line', origin: from, bearing: g.bearing, start: 0, end: g.distance }
}
// into is a line that ends at a place on a course; out is one that leaves it.
export const into = (to: Place, course: number, distance: number): Line => ({ kind: 'line', origin: to, bearing: turned(course), start: -distance, end: 0 })
export const out = (from: Place, course: number, distance: number): Line => ({ kind: 'line', origin: from, bearing: turned(course), start: 0, end: distance })

// curve is the arc that turns a state by an angle, right where it is positive.
export function curve(from: State, sweep: number, radius: number): Arc {
  const side = sweep < 0 ? -1 : 1
  const centre = destination(from.place, from.course + (side * Math.PI) / 2, radius)
  return { kind: 'arc', centre, radius, start: geodesic(centre, from.place).bearing, sweep }
}

// clip is a piece with its ends moved in.
export function clip(piece: Piece, before: number, after: number): Piece {
  if (piece.kind === 'line') return { ...piece, start: piece.start + before, end: piece.end - after }
  const side = piece.sweep < 0 ? -1 : 1
  return { ...piece, start: turned(piece.start + (side * before) / piece.radius), sweep: piece.sweep - (side * (before + after)) / piece.radius }
}

export type Side = 'left' | 'right'
const SLIGHT = 0.0005 // a turn or an offset too small to draw: rad, and below METRE m
const METRE = 1

// straight turns a state toward a place and runs to it: the way named, or the shorter. A place inside the turn is reached
// by turning the other way.
export function straight(from: State, to: Place, radius: number, side: Side | null = null): Piece[] {
  const g = geodesic(from.place, to)
  if (g.distance < METRE) return []
  const off = signed(g.bearing - from.course)
  if (Math.abs(off) < SLIGHT) return [between(from.place, to)]
  const way = (sign: number): Piece[] | null => {
    const centre = destination(from.place, from.course + (sign * Math.PI) / 2, radius)
    const c = geodesic(centre, to)
    if (c.distance <= radius) return null
    const tangent = c.bearing - sign * Math.acos(Math.tan(radius / MEAN) / Math.tan(Math.min(c.distance / MEAN, Math.PI / 2 - 1e-6)))
    const start = geodesic(centre, from.place).bearing
    const arc: Arc = { kind: 'arc', centre, radius, start, sweep: sign * turned(sign * (tangent - start)) }
    return [arc, between(finish(arc).place, to)]
  }
  const sign = side ? (side === 'left' ? -1 : 1) : off < 0 ? -1 : 1
  return way(sign) ?? way(-sign) ?? [between(from.place, to)]
}

export const INTERCEPT = Math.PI / 4 // the angle a path closes on a course from the side

// join takes a state onto a line: a turn to close on it at an angle, a straight run, and a turn along it. It answers those
// pieces and how far along the line, from its origin, they come out. The angle is less where the line is too near for it.
// Told no way to turn, it takes the shorter.
export function join(from: State, line: Line, radius: number, side: Side | null = null, angle = INTERCEPT): { pieces: Piece[]; along: number } {
  const start = near(line, from.place)
  const x = start.along + line.start, y = start.across
  // the line's own way as it is where the state is: north there is not quite north at the line
  const across = Math.abs(y) < METRE ? null : geodesic(ahead(line.origin, line.bearing, x), from.place)
  const off = signed(from.course - (across ? across.arrival - (Math.sign(y) * Math.PI) / 2 : start.course))
  if (Math.abs(y) < METRE && Math.abs(off) < SLIGHT) return { pieces: [], along: x }
  // how far right a turn from a to b moves, one way or the other, and how far along
  const drift = (a: number, b: number, sign: number) => sign * radius * (Math.cos(a) - Math.cos(b))
  const reach = (a: number, b: number, sign: number) => sign * radius * (Math.sin(b) - Math.sin(a))
  // way is the first turn, the angle it closes at and the run between the turns, for a first turn right (1) or left (-1)
  const way = (sign: number) => {
    const toward = y + drift(off, 0, sign) > 0 ? -1 : 1 // the side it must close from
    const left = (close: number) => (y + drift(off, toward * close, sign) + drift(toward * close, 0, -toward)) * -toward // how much is still to close: positive needs a straight run
    let close = angle, run = left(close) / Math.sin(close)
    if (run < 0) {
      let low = 0, high = close
      for (let k = 0; k < 40; k++) {
        const middle = (low + high) / 2
        if (left(middle) > 0) low = middle
        else high = middle
      }
      close = low
      run = 0
    }
    const to = toward * close, short = signed(to - off)
    const first = Math.abs(short) < SLIGHT ? short : sign * turned(sign * short)
    return { sign, toward, close, run, to, first, whole: (Math.abs(first) + close) * radius + run }
  }
  const ways = (side ? [side === 'left' ? -1 : 1] : [1, -1]).map(way)
  const { sign, toward, close, run, to, first } = ways.length > 1 && ways[1].whole < ways[0].whole ? ways[1] : ways[0]
  const along = x + reach(off, to, sign) + run * Math.cos(to) + reach(to, 0, -toward)
  const pieces: Piece[] = []
  let state = from
  if (Math.abs(first) >= SLIGHT) {
    const arc = curve(state, first, radius)
    pieces.push(arc)
    state = finish(arc)
  }
  let last: Arc | null = null
  if (close >= SLIGHT) {
    // the second turn is laid from the line back, so that what it joins it joins exactly
    const onto = { place: ahead(line.origin, line.bearing, along), course: slant(line, along) }
    const back = curve({ place: onto.place, course: onto.course + Math.PI }, toward * close, radius)
    last = { ...back, start: turned(back.start + back.sweep), sweep: -back.sweep }
  }
  const target = last ? begin(last).place : ahead(line.origin, line.bearing, along)
  if (run >= METRE) pieces.push(between(state.place, target))
  if (last) pieces.push(last)
  return { pieces, along }
}

export const SHARPEST = (120 * Math.PI) / 180 // the most a turn may begin ahead of its fix for

// corner is the turn that begins ahead of where two pieces meet and ends past it: how much of each it takes, or null where
// it does not fit in the room each has, or is too sharp, and the fix is flown over instead.
export function corner(a: Piece, b: Piece, radius: number, before = length(a), after = length(b)): { arc: Arc; before: number; after: number } | null {
  const from = finish(a), to = begin(b)
  const angle = signed(to.course - from.course)
  if (Math.abs(angle) < 0.002 || Math.abs(angle) > SHARPEST) return null
  const sign = angle < 0 ? -1 : 1
  // the turn's centre lies a radius to the side of both: walk along the second until the first is a radius off too
  const centre = (s: number) => {
    const on = at(b, s)
    return destination(on.place, on.course + (sign * Math.PI) / 2, radius)
  }
  const miss = (s: number) => sign * near(a, centre(s)).across - radius
  let s = radius * Math.tan(Math.abs(angle) / 2), step = Math.max(1, s * 0.01)
  for (let k = 0; k < 20; k++) {
    const m = miss(s)
    if (Math.abs(m) < 0.01) break
    const slope = (miss(s + step) - m) / step
    if (!Number.isFinite(slope) || Math.abs(slope) < 1e-6) return null
    s -= m / slope
    step = 1
  }
  const middle = centre(s), n = near(a, middle)
  const lead = length(a) - n.along
  if (!(Math.abs(sign * n.across - radius) < 1) || !(lead > 0) || !(s > 0) || lead > before || s > after) return null
  const start = geodesic(middle, at(a, n.along).place).bearing, end = geodesic(middle, at(b, s).place).bearing
  return { arc: { kind: 'arc', centre: middle, radius, start, sweep: sign * turned(sign * (end - start)) }, before: lead, after: s }
}
