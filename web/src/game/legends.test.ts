// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import type { Legend } from './cockpit'
import { LIFT, STROKE, glyph, lay, legends, segments, span, strokes } from './legends'

describe('strokes', () => {
  it("lays a legend's characters side by side about its middle, capitals one high, the traced face's strokes", () => {
    const s = strokes('LT')
    const xs = s.flatMap(([x0, , x1]) => [x0, x1]), ys = s.flatMap(([, y0, , y1]) => [y0, y1])
    // centrelines: the L's upright and the T's bar's end half a stroke inside the legend's ink
    expect(Math.min(...xs)).toBeCloseTo(-span('LT') / 2 + STROKE / 2, 1)
    expect(Math.max(...xs)).toBeCloseTo(span('LT') / 2 - STROKE / 2, 1)
    expect(Math.min(...ys)).toBeCloseTo(-0.5 + STROKE / 2, 1)
    expect(Math.max(...ys)).toBeCloseTo(0.5 - STROKE / 2, 1)
    // the T after the L by the L's advance: a stroke's width between their inks
    expect(span('LT')).toBeCloseTo(glyph('L').advance + glyph('T').width, 6)
    expect(glyph('L').advance - glyph('L').width).toBeCloseTo(STROKE, 6)
  })

  it('draws a round letter in many short segments and a straight one in few', () => {
    expect(strokes('O').length).toBeGreaterThan(12)
    expect(strokes('I')).toHaveLength(1)
  })

  it('draws an up arrow headed at its top and a down arrow at its bottom', () => {
    for (const [ch, sign] of [['↑', 1], ['↓', -1]] as const) {
      const lines = strokes(ch), ends = lines.flatMap(([x0, y0, x1, y1]) => [[x0, y0], [x1, y1]])
      const tip = ends.reduce((a, b) => (sign * b[1] > sign * a[1] ? b : a))
      // the head's two arms leave the stem's tip, one to each side, back along the stem
      const arms = lines.filter(([x0, y0, x1, y1]) => (x0 === tip[0] && y0 === tip[1]) || (x1 === tip[0] && y1 === tip[1]))
      const far = arms.map(([x0, y0, x1, y1]) => (x0 === tip[0] && y0 === tip[1] ? [x1, y1] : [x0, y0]))
      expect(far.filter(([x]) => x < tip[0] - 0.1)).toHaveLength(1)
      expect(far.filter(([x]) => x > tip[0] + 0.1)).toHaveLength(1)
      for (const [, y] of far.filter(([x]) => Math.abs(x - tip[0]) > 0.1)) expect(Math.sign(y - tip[1])).toBe(-sign)
    }
  })

  it("draws every legend the cockpit's facts hold", () => {
    // tools/fa18c/facts.json's layout.panel: each module's legends, its parts', and its unit's parts'
    const panel = JSON.parse(readFileSync(new URL('../../../tools/fa18c/facts.json', import.meta.url), 'utf8')).layout.panel
    type Part = { legends?: [string, number[], number][] }
    type Holder = { legends?: [string, number[], number][]; parts?: Part[] }
    const holders: Holder[] = [...Object.values(panel.modules as Record<string, Holder>), ...Object.values((panel.units ?? {}) as Record<string, Holder>)]
    const texts = holders.flatMap((m) => [...(m.legends ?? []), ...(m.parts ?? []).flatMap((p) => p.legends ?? [])]).map(([text]) => text)
    expect(texts.length).toBeGreaterThan(100)
    for (const text of texts) expect(() => strokes(text), text).not.toThrow()
  })

  it('draws a space as a gap a letter wide, and refuses a character the face lacks', () => {
    const a = strokes('A'), two = strokes('A A')
    expect(two).toHaveLength(2 * a.length)
    // the second A the first's advance and the space's past the first
    const shift = two[a.length][0] - two[0][0]
    expect(shift).toBeCloseTo(glyph('A').advance + glyph(' ').advance, 6)
    expect(glyph(' ').advance).toBeGreaterThan(0.5)
    expect(() => strokes('A%')).toThrow(/not in the face/)
  })
})

// a legend facing aft (-x), its right starboard (+z) and its up up, as on a
// panel in front of the pilot
const legend = (text: string, joint = 'fixed', at = [0, 0, 0]): Legend => ({ text, at, right: [0, 0, 1], up: [0, 1, 0], height: 0.004, group: 'panel', joint })

describe('lay', () => {
  it('lays each stroke as a quad of the stroke width in the legend\'s plane, lifted off it toward the pilot', () => {
    const laid = lay([legend('I')], () => new THREE.Vector3(1, 0, 0), () => 0)
    expect(laid.indices).toHaveLength(6 * strokes('I').length)
    for (let i = 0; i < laid.positions.length; i += 3) expect(laid.positions[i]).toBeCloseTo(1 - LIFT, 6)
    // the I's upright: its centreline's length plus half a stroke beyond either end, a stroke wide
    const zs: number[] = [], ys: number[] = []
    for (let i = 0; i < laid.positions.length; i += 3) { ys.push(laid.positions[i + 1]); zs.push(laid.positions[i + 2]) }
    // (the traced upright leans a hair: a rectangle's reach along each axis)
    const [[x0, y0, x1, y1]] = strokes('I'), dx = Math.abs(x1 - x0), dy = Math.abs(y1 - y0), slant = STROKE * (dx + dy) / Math.hypot(dx, dy)
    expect(Math.max(...ys) - Math.min(...ys)).toBeCloseTo(0.004 * (dy + slant), 6)
    expect(Math.max(...zs) - Math.min(...zs)).toBeCloseTo(0.004 * (dx + slant), 6)
    expect(laid.normals[0]).toBeCloseTo(-1) // facing aft
    // and every triangle wound to face that way, or it is culled from the pilot's side
    const p = (i: number) => new THREE.Vector3(laid.positions[3 * i], laid.positions[3 * i + 1], laid.positions[3 * i + 2])
    for (let t = 0; t < laid.indices.length; t += 3) {
      const [a, b, c] = [p(laid.indices[t]), p(laid.indices[t + 1]), p(laid.indices[t + 2])]
      expect(new THREE.Vector3().crossVectors(b.clone().sub(a), c.clone().sub(a)).x).toBeLessThan(0)
    }
  })

  it("lays a mark's polylines in place of text: each segment a quad in its stroke about the legend's middle", () => {
    // a ring of 48 sides, 2.5 heights of 4 mm about the legend's middle, and a line across it
    const ring = Array.from({ length: 49 }, (_, k) => [2.5 * Math.cos((2 * Math.PI * k) / 48), 2.5 * Math.sin((2 * Math.PI * k) / 48)])
    const mark = { ...legend(''), at: [0, 0.01, 0.02], strokes: [ring, [[-1, 0], [1, 0]]] }
    expect(segments(mark.strokes)).toHaveLength(49)
    const laid = lay([mark], () => new THREE.Vector3(), () => 0)
    expect(laid.indices).toHaveLength(6 * 49)
    // each of the ring's quads' middles on the circle, every way round it
    const bearings: number[] = []
    for (let q = 0; q < 48; q++) {
      let y = 0, z = 0
      for (let k = 0; k < 4; k++) { y += laid.positions[3 * (4 * q + k) + 1] / 4; z += laid.positions[3 * (4 * q + k) + 2] / 4 }
      expect(Math.hypot(y - 0.01, z - 0.02)).toBeCloseTo(0.01 * Math.cos(Math.PI / 48), 5)
      bearings.push(Math.atan2(y - 0.01, z - 0.02))
    }
    expect(Math.max(...bearings) - Math.min(...bearings)).toBeGreaterThan(2 * Math.PI * (1 - 2 / 48))
    // a stroke wide: the band's reach in from the circle
    const radii: number[] = []
    for (let i = 0; i < 4 * 48 * 3; i += 3) radii.push(Math.hypot(laid.positions[i + 1] - 0.01, laid.positions[i + 2] - 0.02))
    expect(Math.min(...radii)).toBeCloseTo(0.01 * Math.cos(Math.PI / 48) - (STROKE * 0.004) / 2, 4)
    // the line across it: from 4 mm one side of the middle to 4 mm the other, along the legend's right (z)
    const line = laid.positions.slice(4 * 48 * 3), zs = Array.from({ length: 4 }, (_, k) => line[3 * k + 2])
    expect(Math.max(...zs) - Math.min(...zs)).toBeCloseTo(0.008 + STROKE * 0.004, 6)
  })

  it("rides its legend's joint: every vertex weighted wholly to its bone", () => {
    const laid = lay([legend('A', 'button')], () => new THREE.Vector3(), (j) => (j === 'button' ? 3 : 0))
    for (let i = 0; i < laid.skins.length; i += 4) {
      expect([...laid.skins.slice(i, i + 4)]).toEqual([3, 0, 0, 0])
      expect([...laid.weights.slice(i, i + 4)]).toEqual([1, 0, 0, 0])
    }
  })
})

describe('legends', () => {
  // a cockpit's panels mesh with two bones: fixed at the origin, a button a
  // metre forward, both at rest unrotated as the build writes them
  function cockpit(): { root: THREE.Group; panels: THREE.SkinnedMesh; button: THREE.Bone } {
    const fixed = new THREE.Bone(), button = new THREE.Bone()
    fixed.name = 'fixed'
    button.name = 'button'
    button.position.set(1, 0, 0)
    fixed.add(button)
    const root = new THREE.Group()
    root.add(fixed)
    const geometry = new THREE.BufferGeometry()
    geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(9), 3))
    geometry.setAttribute('skinIndex', new THREE.Uint16BufferAttribute(new Uint16Array(12), 4))
    geometry.setAttribute('skinWeight', new THREE.BufferAttribute(new Float32Array([1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0]), 4))
    const panels = new THREE.SkinnedMesh(geometry, new THREE.MeshBasicMaterial())
    root.add(panels)
    root.updateMatrixWorld(true)
    panels.bind(new THREE.Skeleton([fixed, button]))
    return { root, panels, button }
  }

  it('makes one mesh a lighting group, bound to the cockpit\'s skeleton', () => {
    const { panels } = cockpit()
    const made = legends(panels, [legend('ON'), { ...legend('TEST'), group: 'caution' }, legend('OFF')], () => new THREE.MeshBasicMaterial())
    expect([...made.keys()]).toEqual(['caution', 'panel'])
    expect(made.get('panel')!.skeleton).toBe(panels.skeleton)
    expect(made.get('panel')!.geometry.index!.count).toBe(6 * (strokes('ON').length + strokes('OFF').length))
  })

  it("carries a legend on a moving control with it", () => {
    const { root, panels, button } = cockpit()
    const mesh = legends(panels, [legend('A', 'button', [-0.01, 0, 0])], () => new THREE.MeshBasicMaterial()).get('panel')!
    const where = () => {
      root.updateMatrixWorld(true)
      mesh.skeleton.update()
      const v = new THREE.Vector3().fromBufferAttribute(mesh.geometry.attributes.position as THREE.BufferAttribute, 0)
      return mesh.applyBoneTransform(0, v).applyMatrix4(mesh.matrixWorld)
    }
    const rest = where()
    expect(rest.x).toBeCloseTo(1 - 0.01 - LIFT, 6) // at the button, a centimetre toward the pilot
    button.position.x -= 0.003 // pressed in... toward the panel is +x; a press along -x is out
    const moved = where()
    expect(moved.x - rest.x).toBeCloseTo(-0.003, 6)
  })

  it('refuses a legend on a joint the cockpit has no bone for', () => {
    const { panels } = cockpit()
    expect(() => legends(panels, [legend('A', 'missing')], () => new THREE.MeshBasicMaterial())).toThrow(/no bone/)
  })
})
