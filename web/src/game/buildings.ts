// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// A map's buildings, from their outlines, heights and kinds of wall and roof:
// one mesh for each kind, tinted building by building, with walls drawn storey
// by storey in whole bays so that no window is cut at a corner.
import * as THREE from 'three'

export type Wall = 'house' | 'barracks' | 'block' | 'clad' | 'hangar' | 'concrete' | 'tank' | 'screen' | 'cable' | 'canopy' | 'ruin'

export interface Building {
  points: number[][] // its outline in the chart, m
  wall: Wall
  roof: 'flat' | 'gable' | 'hip'
  height: number // to its eaves, m over the ground
  ridge?: number // to its roof's ridge
  base?: number // where it begins, over the ground: it stands on another
  colour: string // its walls'
  top: string // its roof's
  dark?: boolean // no light in its windows
  doors?: boolean // hangar doors across its ends
}

export interface Pier {
  points: number[][]
  width: number
  top: number // m over the sea
  on: 'piles' | 'wall'
}

type Point = [number, number, number]

// Sheets holds a growing mesh for each material.
class Sheet {
  position: number[] = []
  normal: number[] = []
  uv: number[] = []
  colour: number[] = []

  // face adds a flat polygon, wound either way, that faces out
  face(corners: Point[], uv: number[][], colour: THREE.Color, out: Point) {
    const [a, b, c] = corners
    const u = [b[0] - a[0], b[1] - a[1], b[2] - a[2]]
    const v = [c[0] - a[0], c[1] - a[1], c[2] - a[2]]
    let n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
    const l = Math.hypot(...n) || 1
    const turned = n[0] * out[0] + n[1] * out[1] + n[2] * out[2] < 0
    n = n.map((w) => (turned ? -w : w) / l)
    for (let k = 1; k < corners.length - 1; k++)
      for (const m of turned ? [0, k + 1, k] : [0, k, k + 1]) {
        this.position.push(...corners[m])
        this.normal.push(...n)
        this.uv.push(...uv[m])
        this.colour.push(colour.r, colour.g, colour.b)
      }
  }

  // box adds an upright box: its middle, half sizes, the way its length runs
  box(x: number, low: number, z: number, long: number, high: number, wide: number, ux: number, uz: number, colour: THREE.Color, uv: number[] = [0.5, 0.5], laid = 0) {
    const at = (s: number, t: number, y: number): Point => [x + ux * s * long - uz * t * wide, y, z + uz * s * long + ux * t * wide]
    const flat = [uv, uv, uv, uv]
    for (const [s, t, out] of [[0, 1, [-uz, 0, ux]], [0, -1, [uz, 0, -ux]], [1, 0, [ux, 0, uz]], [-1, 0, [-ux, 0, -uz]]] as [number, number, Point][]) {
      const [p, q] = t ? [[-1, t], [1, t]] : [[s, -1], [s, 1]]
      this.face([at(p[0], p[1], low), at(q[0], q[1], low), at(q[0], q[1], high), at(p[0], p[1], high)], flat, colour, out)
    }
    const [u, v] = laid ? [(2 * long) / laid, (2 * wide) / laid] : [0, 0]
    this.face([at(-1, -1, high), at(1, -1, high), at(1, 1, high), at(-1, 1, high)], laid ? [[0, 0], [u, 0], [u, v], [0, v]] : flat, colour, [0, 1, 0])
  }

  geometry(): THREE.BufferGeometry {
    const geometry = new THREE.BufferGeometry()
    geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(this.position), 3))
    geometry.setAttribute('normal', new THREE.BufferAttribute(new Float32Array(this.normal), 3))
    geometry.setAttribute('uv', new THREE.BufferAttribute(new Float32Array(this.uv), 2))
    geometry.setAttribute('color', new THREE.BufferAttribute(new Float32Array(this.colour), 3))
    geometry.computeBoundingSphere()
    return geometry
  }
}

// How each kind of wall is drawn: its bay and storey in metres. A wall's
// picture is eight bays wide and two storeys high, the ground's below.
const BAYS = 8
const WALLS: Record<Exclude<Wall, 'canopy' | 'ruin'>, { bay: number; storey: number }> = {
  house: { bay: 2.6, storey: 3.4 },
  barracks: { bay: 3.4, storey: 3.1 },
  block: { bay: 3.8, storey: 4.2 },
  clad: { bay: 5, storey: 5.6 },
  hangar: { bay: 7, storey: 17.5 },
  concrete: { bay: 6, storey: 6 },
  tank: { bay: 5, storey: 12.4 },
  screen: { bay: 3, storey: 3.2 },
  cable: { bay: 3.2, storey: 3.5 },
}

// facing is the frame of an outline's longest side.
export function facing(points: number[][]): [number, number] {
  let best = 0
  let way: [number, number] = [1, 0]
  points.forEach((a, k) => {
    const b = points[(k + 1) % points.length]
    const l = Math.hypot(b[0] - a[0], b[1] - a[1])
    if (l > best) {
      best = l
      way = [(b[0] - a[0]) / l, (b[1] - a[1]) / l]
    }
  })
  return way
}

// wings are the greatest rectangles a square-cornered outline holds, in the
// frame of its longest side: [low u, high u, low v, high v] each.
export function wings(points: number[][], [ux, uz]: [number, number]): number[][] {
  const local = points.map(([x, z]) => [x * ux + z * uz, -x * uz + z * ux])
  const steps = (axis: number) => {
    const list = local.map((p) => p[axis]).sort((a, b) => a - b)
    return list.filter((v, k) => k === 0 || v - list[k - 1] > 0.7)
  }
  const us = steps(0)
  const vs = steps(1)
  const within = (u: number, v: number) => {
    let inside = false
    for (let i = 0, j = local.length - 1; i < local.length; j = i++) {
      const [a, b] = local[i]
      const [c, d] = local[j]
      if (b > v !== d > v && u < ((c - a) * (v - b)) / (d - b) + a) inside = !inside
    }
    return inside
  }
  const held = (a: number, b: number, c: number, d: number) => {
    for (let i = a; i < b; i++) for (let j = c; j < d; j++) if (!within((us[i] + us[i + 1]) / 2, (vs[j] + vs[j + 1]) / 2)) return false
    return true
  }
  const all: number[][] = []
  for (let a = 0; a < us.length; a++)
    for (let b = a + 1; b < us.length; b++)
      for (let c = 0; c < vs.length; c++) for (let d = c + 1; d < vs.length; d++) if (held(a, b, c, d)) all.push([a, b, c, d])
  return all
    .filter((w) => !all.some((o) => o !== w && o[0] <= w[0] && o[1] >= w[1] && o[2] <= w[2] && o[3] >= w[3]))
    .map(([a, b, c, d]) => [us[a], us[b], vs[c], vs[d]])
    .filter(([a, b, c, d]) => Math.min(b - a, d - c) > 1.5)
}

const ROOF_TILE = 12 // m its picture covers, a sheet to each

export interface Town {
  walls: Map<string, THREE.BufferGeometry> // by the wall's kind, ' dark' after it where no window is lit
  roofs: THREE.BufferGeometry
}

// town_build raises the buildings from the ground, which floor gives.
export function town_build(buildings: Building[], piers: Pier[], floor: (points: number[][]) => number): Town {
  const sheets = new Map<string, Sheet>()
  const sheet = (key: string) => {
    let held = sheets.get(key)
    if (!held) sheets.set(key, (held = new Sheet()))
    return held
  }
  const roofs = sheet('roofs')
  let draw = 7
  const random = () => (draw = (draw * 16807) % 2147483647) / 2147483647
  for (const b of buildings) {
    const ground = floor(b.points)
    const low = ground + (b.base ?? 0)
    const eaves = ground + (b.base ?? 0) + b.height
    const colour = new THREE.Color(b.colour)
    const top = new THREE.Color(b.top)
    const trim = colour.clone().multiplyScalar(0.8)
    const [ux, uz] = facing(b.points)
    const laid = ROOF_TILE * (b.wall === 'clad' || b.wall === 'hangar' || b.wall === 'canopy' ? 1 : 5) // metal sheets, or felt in strips five times as wide
    const roof_uv = (p: Point) => [(p[0] * ux + p[2] * uz) / laid, (p[2] * ux - p[0] * uz) / laid]
    let area = 0
    b.points.forEach((p, k) => {
      const q = b.points[(k + 1) % b.points.length]
      area += p[0] * q[1] - q[0] * p[1]
    })
    const turn = area > 0 ? 1 : -1
    if (b.wall === 'canopy') {
      cap(roofs, b.points, eaves, 0.35, top, roof_uv)
      for (const [x, z] of b.points) roofs.box(x, low - 0.5, z, 0.14, eaves, 0.14, 1, 0, trim)
      continue
    }
    if (b.wall === 'ruin') {
      ruin(sheet('concrete dark'), roofs, b, low, ux, uz, random)
      continue
    }
    const { storey } = WALLS[b.wall]
    const ends = b.wall === 'hangar' || b.doors
    const floors = Math.max(1, Math.round(b.height / storey))
    b.points.forEach((p, k) => {
      const q = b.points[(k + 1) % b.points.length]
      const l = Math.hypot(q[0] - p[0], q[1] - p[1])
      if (l < 0.05) return
      const wx = (q[0] - p[0]) / l
      const wz = (q[1] - p[1]) / l
      const out: Point = [wz * turn, 0, -wx * turn]
      // hangar doors: down the hangar's long sides, or across a small one's ends
      const long = Math.abs(wx * ux + wz * uz) > 0.7
      const doors = ends && (b.wall === 'hangar' ? long : !long)
      const wall: keyof typeof WALLS = b.wall === 'hangar' && !doors ? 'concrete' : doors ? 'hangar' : (b.wall as keyof typeof WALLS)
      const { bay: wide } = WALLS[wall]
      const on = sheet(wall + (b.dark || doors ? ' dark' : ''))
      const bays = Math.max(1, Math.round(l / wide))
      const from = Math.floor(random() * BAYS)
      const skirt = 1.5 // the wall goes on down into the ground, which may fall away along it
      on.face([[p[0], low - skirt, p[1]], [q[0], low - skirt, q[1]], [q[0], low, q[1]], [p[0], low, p[1]]], [[0.01, 0.002], [0.02, 0.002], [0.02, 0.004], [0.01, 0.004]], trim, out)
      const levels = wall === 'hangar' ? 1 : floors
      for (let f = 0; f < levels; f++) {
        const y0 = low + ((eaves - low) * f) / levels
        const y1 = low + ((eaves - low) * (f + 1)) / levels
        const v = f === 0 ? 0 : 0.5
        const shift = (from + f * 3) / BAYS
        on.face(
          [[p[0], y0, p[1]], [q[0], y0, q[1]], [q[0], y1, q[1]], [p[0], y1, p[1]]],
          [[shift, v + 0.002], [shift + bays / BAYS, v + 0.002], [shift + bays / BAYS, v + 0.498], [shift, v + 0.498]],
          colour,
          out
        )
      }
    })
    if (b.roof === 'flat' || b.ridge === undefined) {
      const rim = b.wall === 'tank' ? 0 : 0.35
      cap(roofs, b.points, eaves + (rim ? 0.02 : 0.12), rim, top, roof_uv)
      if (rim && b.height > 3.5 && !b.base && b.wall !== 'concrete') {
        // what stands on a flat roof: fans, tanks and cooling plant
        const [x, z] = middle(b.points)
        const reach = Math.sqrt(Math.abs(area) / 2) * 0.32
        for (let n = 0; n < Math.min(5, Math.abs(area) / 500); n++)
          roofs.box(x + (random() - 0.5) * reach, eaves, z + (random() - 0.5) * reach, 0.7 + random() * 0.9, eaves + 0.7 + random() * 0.8, 0.6 + random() * 0.6, ux, uz, top.clone().multiplyScalar(0.75 + random() * 0.4))
      }
      continue
    }
    const parts = wings(b.points, [ux, uz])
    const half = Math.max(...parts.map(([a, c, d, e]) => Math.min(c - a, e - d) / 2))
    const pitch = (b.ridge - b.height) / half
    const over = Math.min(0.6, half * 0.12)
    for (const [a, c, d, e] of parts) pitched(roofs, b.roof, [a - over, c + over, d - over, e + over], ux, uz, eaves - pitch * over, pitch, top, trim, b.wall === 'cable' ? 0 : over)
  }
  for (const pier of piers) jetty(roofs, pier)
  const walls = new Map<string, THREE.BufferGeometry>()
  for (const [key, held] of sheets) if (key !== 'roofs' && held.position.length) walls.set(key, held.geometry())
  return { walls, roofs: roofs.geometry() }
}

function middle(points: number[][]): [number, number] {
  return [points.reduce((s, p) => s + p[0], 0) / points.length, points.reduce((s, p) => s + p[1], 0) / points.length]
}

// cap lays a flat roof, with a low wall round its edge.
function cap(on: Sheet, points: number[][], height: number, rim: number, colour: THREE.Color, uv: (p: Point) => number[]) {
  const outline = points.map(([x, z]) => new THREE.Vector2(x, z))
  for (const [a, b, c] of THREE.ShapeUtils.triangulateShape(outline, [])) {
    const corners = [a, b, c].map((k): Point => [points[k][0], height, points[k][1]])
    on.face(corners, corners.map(uv), colour, [0, 1, 0])
  }
  if (!rim) return
  const edge = colour.clone().multiplyScalar(0.92)
  points.forEach((p, k) => {
    const q = points[(k + 1) % points.length]
    const l = Math.hypot(q[0] - p[0], q[1] - p[1])
    if (l > 0.3) on.box((p[0] + q[0]) / 2, height - 0.1, (p[1] + q[1]) / 2, l / 2 + 0.12, height + rim, 0.14, (q[0] - p[0]) / l, (q[1] - p[1]) / l, edge)
  })
}

// pitched raises a gable or a hip over a rectangle of the frame (ux, uz).
function pitched(on: Sheet, kind: 'gable' | 'hip', [a, b, c, d]: number[], ux: number, uz: number, eaves: number, pitch: number, colour: THREE.Color, trim: THREE.Color, over: number) {
  const across = d - c > b - a
  const at = (u: number, v: number, y: number): Point => (across ? [c0(v, u, 0), y, c0(v, u, 1)] : [c0(u, v, 0), y, c0(u, v, 1)])
  const c0 = (u: number, v: number, axis: number) => (axis === 0 ? u * ux - v * uz : u * uz + v * ux)
  const [s0, s1, t0, t1] = across ? [c, d, a, b] : [a, b, c, d]
  const half = (t1 - t0) / 2
  const mid = (t0 + t1) / 2
  const top = eaves + pitch * half
  const run = kind === 'hip' ? Math.min(half, (s1 - s0) / 2) : 0
  const slope = Math.hypot(1, pitch)
  const uv = (s: number, t: number) => [s / ROOF_TILE, (t * slope) / ROOF_TILE]
  for (const side of [t0, t1]) {
    on.face([at(s0, side, eaves), at(s1, side, eaves), at(s1 - run, mid, top), at(s0 + run, mid, top)], [uv(s0, 0), uv(s1, 0), uv(s1 - run, half), uv(s0 + run, half)], colour, [0, 1, 0])
    if (over > 0) on.face([at(s0, side, eaves - 0.18), at(s1, side, eaves - 0.18), at(s1, side, eaves), at(s0, side, eaves)], [uv(0, 0), uv(0, 0), uv(0, 0), uv(0, 0)], trim, outward(at(s0, side, 0), at(s0, mid, 0)))
  }
  for (const [end, ridge] of [[s0, s0 + run], [s1, s1 - run]]) {
    const out: Point = kind === 'hip' ? [0, 1, 0] : outward(at(end, mid, 0), at((s0 + s1) / 2, mid, 0))
    on.face([at(end, t0, eaves), at(end, t1, eaves), at(ridge, mid, top)], [uv(t0, 0), uv(t1, 0), uv(mid, half)], kind === 'hip' ? colour : trim, out)
  }
}

function outward(from: Point, inner: Point): Point {
  return [from[0] - inner[0], 0, from[2] - inner[2]]
}

// ruin is a hangar the wind has brought down: the stumps of its frame, and its
// roof's iron heaped and leaning over the floor.
function ruin(walls: Sheet, iron: Sheet, b: Building, low: number, ux: number, uz: number, random: () => number) {
  const colour = new THREE.Color(b.colour)
  const rust = new THREE.Color(b.top)
  const local = b.points.map(([x, z]) => [x * ux + z * uz, -x * uz + z * ux])
  const u0 = Math.min(...local.map((p) => p[0]))
  const u1 = Math.max(...local.map((p) => p[0]))
  const v0 = Math.min(...local.map((p) => p[1]))
  const v1 = Math.max(...local.map((p) => p[1]))
  const at = (u: number, v: number, y: number): Point => [u * ux - v * uz, y, u * uz + v * ux]
  for (let k = 0; k <= 10; k++)
    for (const v of [v0, v1]) {
      const height = random() < 0.35 ? 9 + random() * 4 : 1.5 + random() * 5
      const p = at(u0 + ((u1 - u0) * k) / 10, v, 0)
      iron.box(p[0], low - 0.5, p[2], 0.25, low + height, 0.25, ux, uz, colour)
    }
  for (const u of [u0, u1]) {
    // the low blocks at each end, which still stand in part
    const p = at(u + (u === u0 ? 4 : -4), (v0 + v1) / 2, 0)
    walls.box(p[0], low - 0.5, p[2], 4, low + 4.2, (v1 - v0) * 0.36, ux, uz, new THREE.Color('#a59f90'), [0.3, 0.3])
  }
  for (let k = 0; k < 260; k++) {
    const u = u0 + random() * (u1 - u0)
    const v = v0 + random() * (v1 - v0)
    const heap = 2.6 * Math.exp(-(((v - (v0 + v1) / 2) / ((v1 - v0) * 0.33)) ** 2)) * (0.4 + 0.6 * random())
    const long = 1.5 + random() * 6
    const wide = 0.8 + random() * 2.4
    const way = random() * Math.PI
    const lean = (random() - 0.5) * 0.9
    const y = low + 0.15 + heap
    const cu = Math.cos(way)
    const cv = Math.sin(way)
    const corner = (s: number, t: number): Point => at(u + cu * s * long - cv * t * wide, v + cv * s * long + cu * t * wide, Math.max(low + 0.03, y + lean * s * long * 0.5 + (random() - 0.5) * 0.3))
    iron.face([corner(-1, -1), corner(1, -1), corner(1, 1), corner(-1, 1)], [[0, 0], [long / 2, 0], [long / 2, wide / 2], [0, wide / 2]], rust.clone().multiplyScalar(0.5 + random() * 0.9), [0, 1, 0])
  }
}

// jetty builds a pier on piles, or a wall down into the water.
function jetty(on: Sheet, { points, width, top, on: held }: Pier) {
  const deck = new THREE.Color(held === 'wall' ? '#a9a598' : '#a39d8e')
  const pile = new THREE.Color('#5d584e')
  for (let k = 0; k < points.length - 1; k++) {
    const [ax, az] = points[k]
    const [bx, bz] = points[k + 1]
    const l = Math.hypot(bx - ax, bz - az)
    const ux = (bx - ax) / l
    const uz = (bz - az) / l
    const grow = held === 'wall' ? width / 2 : 0
    on.box((ax + bx) / 2, held === 'wall' ? -3 : top - 0.7, (az + bz) / 2, l / 2 + grow, top, width / 2, ux, uz, deck, [0.5, 0.5], ROOF_TILE * 4) // slabs laid across it
    if (held === 'wall') continue
    for (let s = 1; s < l; s += 6)
      for (const t of width > 5 ? [-0.42, 0, 0.42] : [0]) on.box(ax + ux * s - uz * t * width, -3, az + uz * s + ux * t * width, 0.22, top - 0.6, 0.22, ux, uz, pile)
  }
}

// The walls' pictures: what a kind of wall looks like, bay by bay, its glass
// apart from it, and which panes are lit after dark.
export interface Picture {
  map: THREE.Texture
  rough: THREE.Texture
  lit: THREE.Texture
}

const WIDE = 128 // pixels a bay
const TALL = 256 // pixels a storey

export function wall_picture(wall: Exclude<Wall, 'canopy' | 'ruin'>, anisotropy: number): Picture {
  const make = () => {
    const c = document.createElement('canvas')
    c.width = WIDE * BAYS
    c.height = TALL * 2
    return c.getContext('2d')!
  }
  const map = make()
  const rough = make()
  const lit = make()
  let draw = 11
  const random = () => (draw = (draw * 16807) % 2147483647) / 2147483647
  for (const [x, shade] of [[map, '#ffffff'], [rough, '#e6e6e6'], [lit, '#000000']] as [CanvasRenderingContext2D, string][]) {
    x.fillStyle = shade
    x.fillRect(0, 0, WIDE * BAYS, TALL * 2)
  }
  const { bay, storey } = WALLS[wall]
  // rect fills metres of a bay: from its left and up from its floor
  const rect = (x: CanvasRenderingContext2D, shade: string, n: number, up: number, left: number, low: number, wide: number, high: number) => {
    x.fillStyle = shade
    x.fillRect((n + left / bay) * WIDE, TALL * 2 - (up + (low + high) / storey) * TALL, (wide / bay) * WIDE, (high / storey) * TALL)
  }
  const glass = (n: number, up: number, left: number, low: number, wide: number, high: number, across: number, down: number) => {
    rect(map, '#8d8a80', n, up, left - 0.09, low - 0.09, wide + 0.18, high + 0.18)
    rect(map, '#ffffff', n, up, left - 0.16, low - 0.2, wide + 0.32, 0.1) // its sill
    const on = random() < 0.3
    const warm = random() < 0.75
    const bright = 0.55 + random() * 0.45
    const shade = `rgb(${Math.round((warm ? 255 : 205) * bright)},${Math.round((warm ? 190 : 222) * bright)},${Math.round((warm ? 112 : 255) * bright)})`
    const w = wide / across
    const h = high / down
    const dim = 26 + random() * 26
    for (let i = 0; i < across; i++)
      for (let j = 0; j < down; j++) {
        rect(map, `rgb(${dim},${dim + 7},${dim + 12})`, n, up, left + i * w + 0.03, low + j * h + 0.03, w - 0.06, h - 0.06)
        rect(rough, '#242424', n, up, left + i * w + 0.03, low + j * h + 0.03, w - 0.06, h - 0.06)
        if (on) rect(lit, shade, n, up, left + i * w + 0.03, low + j * h + 0.03, w - 0.06, h - 0.06)
      }
    // the rain's streaks from its sill
    for (const s of [0, wide]) {
      const run = map.createLinearGradient(0, TALL * 2 - (up + (low - 0.1) / storey) * TALL, 0, TALL * 2 - (up + Math.max(0, low - 1.4) / storey) * TALL)
      run.addColorStop(0, 'rgba(70,60,45,0.28)')
      run.addColorStop(1, 'rgba(70,60,45,0)')
      map.fillStyle = run
      map.fillRect((n + (left + s - 0.05) / bay) * WIDE, TALL * 2 - (up + (low - 0.1) / storey) * TALL, (0.12 / bay) * WIDE, (Math.min(1.3, low) / storey) * TALL)
    }
  }
  const door = (n: number, left: number, wide: number, high: number, shade: string) => {
    rect(map, '#77746b', n, 0, left - 0.08, 0, wide + 0.16, high + 0.08)
    rect(map, shade, n, 0, left, 0, wide, high)
  }
  const ribs = (gap: number, dark: string) => {
    for (let u = 0; u < bay * BAYS; u += gap) {
      map.fillStyle = dark
      map.fillRect((u / bay) * WIDE, 0, Math.max(1, ((gap * 0.35) / bay) * WIDE), TALL * 2)
    }
  }
  for (let up = 0; up < 2; up++)
    for (let n = 0; n < BAYS; n++) {
      if (wall === 'house') {
        if (up === 0 && n === 0) for (let h = 0; h < storey * 2; h += 0.2) for (let k = 0; k < BAYS; k++) rect(map, 'rgba(60,55,45,0.22)', k, 0, 0, h, bay, 0.03) // its boards' shadow lines
        if (up === 0 && n === 3) door(n, 0.75, 1, 2.15, '#5d6b66')
        else if (n % 4 !== 1) glass(n, up, 0.7, 0.95, 1.2, 1.45, 1, 2)
      } else if (wall === 'barracks') {
        rect(map, 'rgba(90,82,66,0.35)', n, up, 0, 0, bay, 0.3) // the floor's edge
        if (up === 0 && n === 5) door(n, 0.7, 1.9, 2.3, '#6a7470')
        else glass(n, up, 0.35, 0.95, 2.7, 1.45, 3, 1)
      } else if (wall === 'block') {
        for (let h = 0.2; h < storey; h += 0.4) rect(map, 'rgba(80,75,62,0.10)', n, up, 0, h, bay, 0.025)
        if (up === 0 && n === 2) door(n, 1.2, 1.1, 2.2, '#6d6f69')
        else if (up === 0 && n === 6) door(n, 0.4, 2.9, 3, '#a5a59d')
        else if (n % 2 === 0) glass(n, up, 0.8, 1.2, 2, 1.2, 2, 1)
      } else if (wall === 'clad') {
        if (up === 0 && n === 0) ribs(0.3, 'rgba(60,62,60,0.24)')
        if (up === 0 && n === 4) {
          door(n, 0.5, 4, 4.2, '#b7b8b1')
          for (let h = 0.3; h < 4.2; h += 0.3) rect(map, 'rgba(50,52,50,0.35)', n, 0, 0.5, h, 4, 0.04)
        } else if (up === 0 && n === 1) door(n, 2, 1, 2.15, '#5f6a6b')
        else if (n === 6 || n === 7) glass(n, up, 1.2, 1.5, 2.6, 1.1, 2, 1)
      } else if (wall === 'hangar') {
        // a sliding leaf each bay, glazed across its upper part
        const tint = 0.9 + random() * 0.1
        const shade = (c: number) => Math.round(c * tint)
        rect(map, `rgb(${shade(236)},${shade(234)},${shade(226)})`, n, 0, 0, 0, bay, storey * 2)
        for (let h = 0; h < 14.5; h += 1.45) rect(map, 'rgba(60,58,50,0.30)', n, 0, 0, h, bay, 0.07)
        for (const u of [0, 2.33, 4.66]) rect(map, 'rgba(50,48,42,0.38)', n, 0, u, 0, 0.09, 14.5)
        rect(map, '#3a3a36', n, 0, 0, 0, 0.16, 14.5)
        for (const h of [7.4, 8.9]) for (const u of [0.2, 2.5, 4.8]) if (random() < 0.85) rect(map, `rgb(${40 + random() * 40},${46 + random() * 40},${50 + random() * 40})`, n, 0, u, h, 2, 1.25)
        rect(map, 'rgba(70,66,56,0.55)', n, 0, 0, 14.5, bay, 0.5) // the doors' track, and the wall above
        for (let u = 0; u < bay; u += 0.35) rect(map, 'rgba(60,60,54,0.22)', n, 0, u, 15, 0.1, 2.5)
        if (random() < 0.6) rect(map, 'rgba(120,72,38,0.25)', n, 0, random() * 5, 0, 0.6 + random(), 2 + random() * 5) // rust
      } else if (wall === 'concrete') {
        for (let h = 0; h < storey; h += 1.2) rect(map, 'rgba(50,46,38,0.16)', n, up, 0, h, bay, 0.05)
        for (const u of [0, 2, 4]) rect(map, 'rgba(50,46,38,0.13)', n, up, u, 0, 0.05, storey)
        if (up === 0 && n === 5) door(n, 1, 1.6, 2.3, '#4c4a43')
      } else if (wall === 'tank') {
        rect(map, 'rgba(60,60,56,0.20)', n, up, 0, 0, 0.05, storey)
        for (let h = 0; h < storey; h += 2.4) rect(map, 'rgba(60,60,56,0.22)', n, up, 0, h, bay, 0.06)
        if (up === 0 && n === 3) for (let h = 0.3; h < storey; h += 0.4) rect(map, 'rgba(40,40,36,0.6)', n, 0, 2, h, 0.6, 0.06)
      } else if (wall === 'screen') {
        rect(map, 'rgba(110,125,115,0.55)', n, up, 0, 0, bay, storey)
        for (const u of [0, 1, 2]) rect(map, 'rgba(40,44,40,0.5)', n, up, u, 0, 0.06, storey)
        rect(map, 'rgba(40,44,40,0.5)', n, up, 0, 1.6, bay, 0.06)
      } else if (wall === 'cable') {
        // a deep veranda: posts, a rail, and the dark behind
        rect(map, '#3b3831', n, up, 0.22, 0.15, bay - 0.44, storey - 0.75)
        rect(map, '#8f897a', n, up, 0.22, 0.95, bay - 0.44, 0.1)
        for (let u = 0.35; u < bay - 0.25; u += 0.3) rect(map, '#7f796b', n, up, u, 0.15, 0.06, 0.8)
        if (n % 2) rect(map, '#26241f', n, up, 0.9, 0.15, 1.2, 2.2)
      }
    }
  // dirt rising from the ground, and the weather's own patches
  const dirt = map.createLinearGradient(0, TALL * 2, 0, TALL * 2 - TALL * 0.35)
  dirt.addColorStop(0, 'rgba(92,78,55,0.42)')
  dirt.addColorStop(1, 'rgba(92,78,55,0)')
  map.fillStyle = dirt
  map.fillRect(0, 0, WIDE * BAYS, TALL * 2)
  const worn = wall === 'concrete' || wall === 'cable' ? 90 : wall === 'hangar' ? 60 : 26
  for (let k = 0; k < worn; k++) {
    const u = random() * WIDE * BAYS
    const v = random() * TALL * 2
    const r = 14 + random() * 70
    const patch = map.createRadialGradient(u, v, 0, u, v, r)
    const dark = random() < 0.7
    patch.addColorStop(0, dark ? 'rgba(60,54,42,0.13)' : 'rgba(255,255,255,0.12)')
    patch.addColorStop(1, dark ? 'rgba(60,54,42,0)' : 'rgba(255,255,255,0)')
    map.fillStyle = patch
    map.fillRect(u - r, v - r, 2 * r, 2 * r)
  }
  const texture = (x: CanvasRenderingContext2D, colour: boolean) => {
    const t = new THREE.CanvasTexture(x.canvas)
    t.colorSpace = colour ? THREE.SRGBColorSpace : THREE.NoColorSpace
    t.wrapS = THREE.RepeatWrapping
    t.anisotropy = anisotropy
    return t
  }
  return { map: texture(map, true), rough: texture(rough, false), lit: texture(lit, true) }
}

// roof_picture is a roof's own surface: ribbed sheets and their laps, or the
// same seen from afar as an even roof, weathered.
export function roof_picture(anisotropy: number): THREE.Texture {
  const size = 1024
  const c = document.createElement('canvas')
  c.width = c.height = size
  const x = c.getContext('2d')!
  x.fillStyle = '#fff'
  x.fillRect(0, 0, size, size)
  let draw = 5
  const random = () => (draw = (draw * 16807) % 2147483647) / 2147483647
  // sheets a metre wide, each weathered in its own way, and their ribs
  const sheets = ROOF_TILE
  for (let k = 0; k < sheets; k++)
    for (const [from, to] of [[0, 0.5], [0.5, 1]]) {
      x.fillStyle = `rgba(48,46,40,${random() * 0.13})`
      x.fillRect((k * size) / sheets, from * size, size / sheets, (to - from) * size)
    }
  const ribs = sheets * 3
  for (let k = 0; k < ribs; k++) {
    x.fillStyle = `rgba(40,40,38,${k % 3 ? 0.12 : 0.24})`
    x.fillRect((k * size) / ribs, 0, 6, size)
    x.fillStyle = 'rgba(255,255,255,0.35)'
    x.fillRect((k * size) / ribs + 7, 0, 5, size)
  }
  for (const v of [0, size / 2]) {
    x.fillStyle = 'rgba(40,38,34,0.22)'
    x.fillRect(0, v, size, 2)
  }
  // rust and dirt, run down the slope
  for (let k = 0; k < 40; k++) {
    const u = random() * size
    const v = random() * size
    const wide = 14 + random() * 60
    const tall = wide * (1.5 + random() * 3)
    for (const [du, dv] of [[0, 0], [size, 0], [-size, 0], [0, size], [0, -size]]) {
      x.save()
      x.translate(u + du, v + dv)
      x.scale(wide, tall)
      const patch = x.createRadialGradient(0, 0, 0, 0, 0, 1)
      const shade = k % 3 === 0 ? '110,72,44' : k % 3 === 1 ? '60,58,52' : '255,255,255'
      patch.addColorStop(0, `rgba(${shade},0.11)`)
      patch.addColorStop(1, `rgba(${shade},0)`)
      x.fillStyle = patch
      x.fillRect(-1, -1, 2, 2)
      x.restore()
    }
  }
  const t = new THREE.CanvasTexture(c)
  t.colorSpace = THREE.SRGBColorSpace
  t.wrapS = t.wrapT = THREE.RepeatWrapping
  t.anisotropy = anisotropy
  return t
}
