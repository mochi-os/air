// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Chinese characters of the cockpits that are lettered in Chinese
// (claude/plans/air-j20.md, Groundwork 7), which neither the panels' face nor the
// displays' font has. tools/chinese.py writes them as outlines, those in use and no
// others. Importing this adds them to the panels' face (legends.ts); write puts them
// on a display. Only those cockpits import it, so nobody else fetches it.
import * as THREE from 'three'

import file from '../assets/chinese.json'
import { adopt, type Glyph } from './legends'

// OUTLINES are each character's closed lines, x and y in turn, thousandths of its
// square: x from its left edge, y up from its foot.
export const OUTLINES = file as unknown as Record<string, number[][]>

// SQUARE is a character's square on a panel, capitals' heights, as the photos of
// Chinese cockpits show them beside Latin ones; the square stands with its middle at
// theirs.
export const SQUARE = 1.5

// triangles cut a character's outlines into triangles, anticlockwise, in thousandths
// of its square: each outer line with the holes that lie in it.
export function triangles(character: string): number[][] {
  const rings = (OUTLINES[character] ?? []).map((flat) => {
    const points: THREE.Vector2[] = []
    for (let i = 0; i + 1 < flat.length; i += 2) points.push(new THREE.Vector2(flat[i], flat[i + 1]))
    return { points, area: THREE.ShapeUtils.area(points) }
  })
  if (!rings.length) return []
  const outward = Math.sign(rings.reduce((most, r) => (Math.abs(r.area) > Math.abs(most.area) ? r : most)).area) // the font winds every outer line one way and every hole the other
  const outers = rings.filter((r) => Math.sign(r.area) === outward).sort((a, b) => Math.abs(a.area) - Math.abs(b.area))
  const holes = new Map(outers.map((o) => [o, [] as THREE.Vector2[][]]))
  for (const hole of rings.filter((r) => Math.sign(r.area) === -outward)) {
    const around = outers.find((o) => Math.abs(o.area) > Math.abs(hole.area) && within(hole.points[0], o.points)) // the smallest that holds it
    if (around) holes.get(around)!.push(hole.points)
  }
  return outers.flatMap((outer) => {
    const inside = holes.get(outer)!
    const all = [outer.points, ...inside].flat()
    return THREE.ShapeUtils.triangulateShape(outer.points, inside).map(([a, b, c]) => {
      const [p, q, r] = [all[a], all[b], all[c]]
      const left = (q.x - p.x) * (r.y - p.y) - (q.y - p.y) * (r.x - p.x) >= 0
      return left ? [p.x, p.y, q.x, q.y, r.x, r.y] : [p.x, p.y, r.x, r.y, q.x, q.y]
    })
  })
}

function within(p: THREE.Vector2, ring: THREE.Vector2[]): boolean {
  let odd = false
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const a = ring[i], b = ring[j]
    if (a.y > p.y !== b.y > p.y && p.x < ((b.x - a.x) * (p.y - a.y)) / (b.y - a.y) + a.x) odd = !odd
  }
  return odd
}

const glyphs = new Map<string, Glyph>()
adopt((character) => {
  if (!(character in OUTLINES)) return undefined
  let glyph = glyphs.get(character)
  if (!glyph) {
    const foot = 0.5 - SQUARE / 2
    const fill = triangles(character).map((t) => t.map((v, i) => (v / 1000) * SQUARE + (i % 2 ? foot : 0)))
    glyphs.set(character, (glyph = { advance: SQUARE, width: SQUARE, strokes: [], fill }))
  }
  return glyph
})

type Paper = Pick<CanvasRenderingContext2D, 'beginPath' | 'moveTo' | 'lineTo' | 'closePath' | 'fill' | 'fillText' | 'measureText' | 'save' | 'restore'> & {
  font: string
  textAlign: CanvasTextAlign
  textBaseline: CanvasTextBaseline
}

// SHARE is a character's square on a display, of the font's size beside it: SQUARE
// of its capitals.
export const SHARE = 1.05

// write puts words on a display with their middle at y, in the paper's fill: the
// Chinese ones from their outlines, any others in the font. x is their left end,
// middle or right end, by align. It answers how wide they are.
export function write(on: Paper, words: string, x: number, y: number, size: number, font: string, align: 'left' | 'center' | 'right' = 'left'): number {
  on.save()
  on.font = `${size}px ${font}`
  on.textAlign = 'left'
  on.textBaseline = 'middle'
  const runs = words.match(/[\u4e00-\u9fff]|[^\u4e00-\u9fff]+/g) ?? []
  const widths = runs.map((run) => ((run in OUTLINES) ? size * SHARE : on.measureText(run).width))
  const whole = widths.reduce((sum, w) => sum + w, 0)
  let at = x - (align === 'center' ? whole / 2 : align === 'right' ? whole : 0)
  const scale = (size * SHARE) / 1000, foot = y + (size * SHARE) / 2
  runs.forEach((run, i) => {
    if (!(run in OUTLINES)) on.fillText(run, at, y)
    else {
      on.beginPath()
      for (const ring of OUTLINES[run]) {
        for (let k = 0; k + 1 < ring.length; k += 2) on[k ? 'lineTo' : 'moveTo'](at + ring[k] * scale, foot - ring[k + 1] * scale)
        on.closePath()
      }
      on.fill()
    }
    at += widths[i]
  })
  on.restore()
  return whole
}
