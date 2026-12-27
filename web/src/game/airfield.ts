// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What stands about a runway besides its buildings: the edge lights' fittings,
// the taxiways' blue reflectors, the light boxes of its glide slope and the
// red signs where a jet holds before it.
import * as THREE from 'three'

export interface Hold {
  x: number // the middle of the line a jet holds behind, in the chart
  z: number
  ux: number // the way back from the runway along the taxiway
  uz: number
  half: number // half its taxiway's width, m
}

export interface Runway {
  x: number // its middle
  z: number
  fx: number // the way from its first end to its second
  fz: number
  names: [string, string] // the numbers at each end, as painted
}

type Colour = [number, number, number]
const ORANGE: Colour = [0.72, 0.17, 0.02]
const METAL: Colour = [0.42, 0.42, 0.4]
const GLASS: Colour = [0.75, 0.77, 0.74]
const BLUE: Colour = [0.02, 0.07, 0.42]

const position: number[] = []
const normal: number[] = []
const colour: number[] = []

function box(x: number, low: number, z: number, along: number, tall: number, across: number, ux: number, uz: number, shade: Colour) {
  const at = (s: number, y: number, t: number) => [x + ux * s * along - uz * t * across, low + y * tall, z + uz * s * along + ux * t * across]
  const quad = (corners: number[][], n: number[]) => {
    for (const k of [0, 1, 2, 0, 2, 3]) {
      position.push(...corners[k])
      normal.push(...n)
      colour.push(...shade)
    }
  }
  quad([at(1, 0, 1), at(1, 0, -1), at(1, 1, -1), at(1, 1, 1)], [ux, 0, uz])
  quad([at(-1, 0, -1), at(-1, 0, 1), at(-1, 1, 1), at(-1, 1, -1)], [-ux, 0, -uz])
  quad([at(-1, 0, 1), at(1, 0, 1), at(1, 1, 1), at(-1, 1, 1)], [-uz, 0, ux])
  quad([at(1, 0, -1), at(-1, 0, -1), at(-1, 1, -1), at(1, 1, -1)], [uz, 0, -ux])
  quad([at(-1, 1, 1), at(1, 1, 1), at(1, 1, -1), at(-1, 1, -1)], [0, 1, 0])
}

// fittings_build makes one mesh of them all: lights, the edge and threshold
// lights' places; boxes, the glide slope's with the way each shines; lines, the
// taxiways' middles and widths, with a reflector every so often on each side
// where paved finds no other pavement.
export function fittings_build(
  height: number,
  lights: number[][],
  boxes: { x: number; z: number; bx: number; bz: number }[],
  lines: { points: number[][]; width: number }[],
  paved: (x: number, z: number) => boolean
): THREE.BufferGeometry {
  position.length = normal.length = colour.length = 0
  for (const [x, z] of lights) {
    box(x, height, z, 0.13, 0.03, 0.13, 1, 0, METAL)
    box(x, height, z, 0.03, 0.22, 0.03, 1, 0, ORANGE)
    box(x, height + 0.2, z, 0.07, 0.16, 0.07, 1, 0, GLASS)
  }
  for (const { x, z, bx, bz } of boxes) {
    box(x, height + 0.45, z, 0.62, 0.32, 0.42, bx, bz, ORANGE)
    for (const [s, t] of [[0.5, 0.3], [0.5, -0.3], [-0.5, 0]]) box(x + bx * s - bz * t, height - 0.1, z + bz * s + bx * t, 0.03, 0.6, 0.03, bx, bz, METAL)
  }
  const SPACE = 30
  for (const { points, width } of lines) {
    let run = SPACE / 2
    for (let k = 1; k < points.length; k++) {
      const [a, b] = [points[k - 1], points[k]]
      const l = Math.hypot(b[0] - a[0], b[1] - a[1])
      const ux = (b[0] - a[0]) / l
      const uz = (b[1] - a[1]) / l
      for (; run < l; run += SPACE)
        for (const side of [-1, 1]) {
          const x = a[0] + ux * run - uz * side * (width / 2 + 1.8)
          const z = a[1] + uz * run + ux * side * (width / 2 + 1.8)
          if (!paved(x, z)) box(x, height - 0.1, z, 0.045, 0.45, 0.045, 1, 0, BLUE)
        }
      run -= l
    }
  }
  const made = new THREE.BufferGeometry()
  made.setAttribute('position', new THREE.Float32BufferAttribute(position, 3))
  made.setAttribute('normal', new THREE.Float32BufferAttribute(normal, 3))
  made.setAttribute('color', new THREE.Float32BufferAttribute(colour, 3))
  return made
}

const LONG = 3.1 // m, a sign's face
const TALL = 0.95

// signs_build stands a sign each side of every hold, facing the jet that comes
// to it, and draws their faces: the runway's numbers, that of the end on the
// pilot's left first.
export function signs_build(runway: Runway, holds: Hold[], height: number, anisotropy: number): THREE.Mesh {
  const at: number[] = []
  const out: number[] = []
  const uv: number[] = []
  const index: number[] = []
  const quad = (corners: number[][], n: number[], [u0, v0, u1, v1]: number[]) => {
    const from = at.length / 3
    corners.forEach((p, k) => {
      at.push(...p)
      out.push(...n)
      uv.push(k === 0 || k === 3 ? u0 : u1, k < 2 ? v0 : v1)
    })
    index.push(from, from + 1, from + 2, from, from + 2, from + 3)
  }
  const plain = [0.005, 0.01, 0.01, 0.02] // the frame's own black, off the faces
  for (const { x, z, ux, uz, half } of holds) {
    // facing the runway, along -u, the right hand is (uz, -ux)
    const first = -uz * -runway.fx + ux * -runway.fz > 0
    const [v0, v1] = first ? [0.52, 0.98] : [0.02, 0.48]
    for (const side of [-1, 1]) {
      const mx = x + uz * side * (half + 5)
      const mz = z - ux * side * (half + 5)
      const corner = (s: number, y: number, t: number) => [mx + (uz * s * LONG) / 2 + ux * t, height + 0.22 + y * TALL, mz - (ux * s * LONG) / 2 + uz * t]
      quad([corner(-1, 0, 0.12), corner(1, 0, 0.12), corner(1, 1, 0.12), corner(-1, 1, 0.12)], [ux, 0, uz], [0.02, v0, 0.98, v1])
      quad([corner(1, 0, -0.12), corner(-1, 0, -0.12), corner(-1, 1, -0.12), corner(1, 1, -0.12)], [-ux, 0, -uz], plain)
      quad([corner(-1, 1, 0.12), corner(1, 1, 0.12), corner(1, 1, -0.12), corner(-1, 1, -0.12)], [0, 1, 0], plain)
      quad([corner(1, 0, 0.12), corner(1, 0, -0.12), corner(1, 1, -0.12), corner(1, 1, 0.12)], [uz, 0, -ux], plain)
      quad([corner(-1, 0, -0.12), corner(-1, 0, 0.12), corner(-1, 1, 0.12), corner(-1, 1, -0.12)], [-uz, 0, ux], plain)
      for (const s of [-0.7, 0.7]) quad([corner(s - 0.05, -0.5, 0), corner(s + 0.05, -0.5, 0), corner(s + 0.05, 0, 0), corner(s - 0.05, 0, 0)], [ux, 0, uz], plain)
    }
  }
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(at, 3))
  geometry.setAttribute('normal', new THREE.Float32BufferAttribute(out, 3))
  geometry.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2))
  geometry.setIndex(index)
  const canvas = document.createElement('canvas')
  canvas.width = 512
  canvas.height = 320
  const c = canvas.getContext('2d')!
  c.fillStyle = '#0c0c0c'
  c.fillRect(0, 0, 512, 320)
  const [a, b] = runway.names.map((n) => n.replace(/^0(?=\d)/, ''))
  ;[`${a}-${b}`, `${b}-${a}`].forEach((text, k) => {
    c.fillStyle = '#b3131b'
    c.fillRect(14, k * 160 + 8, 484, 144)
    c.font = 'bold 118px Arial, Helvetica, sans-serif'
    c.textAlign = 'center'
    c.textBaseline = 'middle'
    c.lineWidth = 10
    c.strokeStyle = '#0c0c0c'
    c.strokeText(text, 256, k * 160 + 86)
    c.fillStyle = '#fff'
    c.fillText(text, 256, k * 160 + 86)
  })
  const face = new THREE.CanvasTexture(canvas)
  face.colorSpace = THREE.SRGBColorSpace
  face.anisotropy = anisotropy
  return new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({ map: face, emissive: 0xffffff, emissiveMap: face, emissiveIntensity: 0, roughness: 0.6, metalness: 0, side: THREE.DoubleSide }))
}
