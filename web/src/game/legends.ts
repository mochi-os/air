// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The cockpit's legends and placards (claude/plans/air-fa18c.md, step 6,
// Legends and placards): drawn by the engine as vector text, sharp at every
// zoom, the panels' paint carrying no lettering. The build records each
// legend's wording, height, place and lighting group (cockpit.ts Legend); this
// lays its strokes as thin quads in its plane, one skinned mesh per lighting
// group sharing the cockpit's skeleton, so a legend on a moving control (a
// lens's caption) rides its bone and the whole group draws in one call.
import * as THREE from 'three'
import face from '../assets/ms33558.json'
import type { Legend } from './cockpit'

// The face: MS33558C's letters and numerals traced into single strokes by
// tools/ms33558.py (#304). Each glyph's strokes are centrelines, in capitals'
// heights up from the baseline and across from its left ink edge; its advance
// carries the stroke's width of space after its ink (MIL-M-18012B 3.1.2.1.1),
// the space's a letter's width.
export interface Glyph {
  advance: number
  width: number
  strokes: number[][][]
  fill?: number[][] // for one drawn whole and not in strokes, its triangles, [x0, y0, x1, y1, x2, y2] each, anticlockwise
}
const FACE = face as unknown as { stroke: number; glyphs: Record<string, Glyph> }
export const STROKE = FACE.stroke // a stroke's width, of the capitals' height

// adopt adds another script's characters to the face: find gives a character's
// glyph, or undefined for one it has not (chinese.ts)
const finders: ((ch: string) => Glyph | undefined)[] = []
export function adopt(find: (ch: string) => Glyph | undefined): void {
  finders.push(find)
}

// glyph is a character's glyph; a character the face lacks throws: a legend
// drawn short would pass unseen
export function glyph(ch: string): Glyph {
  let g: Glyph | undefined = FACE.glyphs[ch.toUpperCase()]
  for (const find of finders) g ??= find(ch)
  if (g === undefined) throw new Error(`legend character ${JSON.stringify(ch)} not in the face`)
  return g
}

// span is a legend's ink width, capitals' heights: its glyphs' advances less
// the last one's space
export function span(text: string): number {
  const glyphs = [...text].map(glyph)
  return glyphs.length ? glyphs.reduce((sum, g) => sum + g.advance, 0) - glyphs[glyphs.length - 1].advance + glyphs[glyphs.length - 1].width : 0
}

// strokes are a legend's line segments in its own plane, in capitals' heights
// from its middle: [[x0, y0, x1, y1], ...], each glyph's polylines cut into
// their segments.
export function strokes(text: string): number[][] {
  const out: number[][] = []
  let x = -span(text) / 2
  for (const ch of text) {
    const g = glyph(ch)
    for (const line of g.strokes)
      for (let i = 0; i + 1 < line.length; i++) out.push([x + line[i][0], line[i][1] - 0.5, x + line[i + 1][0], line[i + 1][1] - 0.5])
    x += g.advance
  }
  return out
}

// fills are a legend's triangles in its own plane, as strokes gives its lines:
// those of the characters drawn whole
export function fills(text: string): number[][] {
  const out: number[][] = []
  let x = -span(text) / 2
  for (const ch of text) {
    const g = glyph(ch), across = x
    for (const t of g.fill ?? []) out.push(t.map((v, i) => (i % 2 ? v - 0.5 : v + across)))
    x += g.advance
  }
  return out
}

// segments are a mark's polylines ([[x, y], ...] each, in capitals' heights
// about its middle) cut into their segments, [[x0, y0, x1, y1], ...]: a ring
// painted round a control, a pointer's outline, drawn as a legend's strokes
export function segments(lines: number[][][]): number[][] {
  const out: number[][] = []
  for (const line of lines) for (let i = 0; i + 1 < line.length; i++) out.push([line[i][0], line[i][1], line[i + 1][0], line[i + 1][1]])
  return out
}

// LIFT: how far a legend stands off its panel, metres, so the depth buffer
// keeps it in front at the cockpit's ranges.
export const LIFT = 0.0002

// lay builds one lighting group's legends as a skinned mesh bound to the
// cockpit's skeleton: each stroke a quad STROKE of the height wide, its ends
// carried half a width past its points so joined strokes close their corners,
// and each character drawn whole its triangles, in the plane of its legend,
// lifted off it, every vertex following its legend's joint. origin(joint) gives the joint's rest place in the mesh's
// frame; bone(joint) its index in the skeleton.
export function lay(
  legends: Legend[],
  origin: (joint: string) => THREE.Vector3,
  bone: (joint: string) => number
): { positions: Float32Array; normals: Float32Array; indices: number[]; skins: Uint16Array; weights: Float32Array } {
  const positions: number[] = [], normals: number[] = [], indices: number[] = [], skins: number[] = [], weights: number[] = []
  const right = new THREE.Vector3(), up = new THREE.Vector3(), normal = new THREE.Vector3(), base = new THREE.Vector3()
  const a = new THREE.Vector3(), b = new THREE.Vector3(), along = new THREE.Vector3(), side = new THREE.Vector3(), p = new THREE.Vector3()
  for (const legend of legends) {
    right.fromArray(legend.right).normalize()
    up.fromArray(legend.up).normalize()
    normal.crossVectors(right, up).normalize()
    base.copy(origin(legend.joint)).add(a.fromArray(legend.at)).addScaledVector(normal, LIFT)
    const h = legend.height, half = (STROKE * h) / 2, index = bone(legend.joint)
    for (const [x0, y0, x1, y1] of legend.strokes ? segments(legend.strokes) : strokes(legend.text)) {
      a.copy(base).addScaledVector(right, x0 * h).addScaledVector(up, y0 * h)
      b.copy(base).addScaledVector(right, x1 * h).addScaledVector(up, y1 * h)
      along.subVectors(b, a).normalize().multiplyScalar(half)
      side.crossVectors(normal, along)
      const first = positions.length / 3
      for (const [end, s, t] of [[a, -1, -1], [a, -1, 1], [b, 1, 1], [b, 1, -1]] as [THREE.Vector3, number, number][]) {
        p.copy(end).addScaledVector(along, s).addScaledVector(side, t)
        positions.push(p.x, p.y, p.z)
        normals.push(normal.x, normal.y, normal.z)
        skins.push(index, 0, 0, 0)
        weights.push(1, 0, 0, 0)
      }
      indices.push(first, first + 2, first + 1, first, first + 3, first + 2) // wound to face along the legend's normal, toward the pilot
    }
    for (const t of legend.strokes ? [] : fills(legend.text)) {
      const first = positions.length / 3
      for (let i = 0; i < 6; i += 2) {
        p.copy(base).addScaledVector(right, t[i] * h).addScaledVector(up, t[i + 1] * h)
        positions.push(p.x, p.y, p.z)
        normals.push(normal.x, normal.y, normal.z)
        skins.push(index, 0, 0, 0)
        weights.push(1, 0, 0, 0)
      }
      indices.push(first, first + 1, first + 2)
    }
  }
  return { positions: new Float32Array(positions), normals: new Float32Array(normals), indices, skins: new Uint16Array(skins), weights: new Float32Array(weights) }
}

// legends builds the cockpit's legends beside its skinned panels mesh, one
// mesh per lighting group, each bound to the panels' skeleton. Returns the
// meshes by group, for the interior lights knobs to light.
export function legends(
  panels: THREE.SkinnedMesh,
  list: Legend[],
  material: (group: string) => THREE.Material
): Map<string, THREE.SkinnedMesh> {
  const skeleton = panels.skeleton
  const names = skeleton.bones.map((b) => b.name)
  const rest = new THREE.Matrix4()
  const origin = (joint: string) => {
    const i = names.indexOf(joint)
    if (i < 0) throw new Error(`legend on ${joint}, which the cockpit has no bone for`)
    return new THREE.Vector3().setFromMatrixPosition(rest.copy(skeleton.boneInverses[i]).invert())
  }
  const out = new Map<string, THREE.SkinnedMesh>()
  const groups = [...new Set(list.map((l) => l.group))].sort()
  for (const group of groups) {
    const laid = lay(list.filter((l) => l.group === group), origin, (j) => names.indexOf(j))
    const geometry = new THREE.BufferGeometry()
    geometry.setAttribute('position', new THREE.BufferAttribute(laid.positions, 3))
    geometry.setAttribute('normal', new THREE.BufferAttribute(laid.normals, 3))
    geometry.setAttribute('skinIndex', new THREE.Uint16BufferAttribute(laid.skins, 4))
    geometry.setAttribute('skinWeight', new THREE.BufferAttribute(laid.weights, 4))
    geometry.setIndex(laid.indices)
    const mesh = new THREE.SkinnedMesh(geometry, material(group))
    mesh.name = `legends_${group}`
    mesh.frustumCulled = false // its bounds move with the bones
    panels.parent?.add(mesh)
    mesh.position.copy(panels.position)
    mesh.quaternion.copy(panels.quaternion)
    mesh.scale.copy(panels.scale)
    mesh.updateMatrixWorld(true)
    mesh.bind(skeleton, panels.bindMatrix)
    out.set(group, mesh)
  }
  return out
}
