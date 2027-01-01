// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { Exhausts, gas, REACH, way, type Gas } from './exhaust'
import { FUNNELS, Shimmer } from './funnel'

const V = (x: number, y: number, z: number) => new THREE.Vector3(x, y, z)

describe('the gas behind an engine', () => {
  it('bends the light a little at dry power, much more in reheat, and not at all from a stopped engine', () => {
    const [idle, dry, least, full] = [gas(0.06, 0, 1, 0, 0), gas(1, 0, 1, 0, 0), gas(1, 0.1, 1, 0, 0), gas(1, 1, 1, 0, 0)]
    expect(gas(0, 0, 1, 0, 0).bend).toBe(0)
    expect(idle.bend).toBeGreaterThan(0.2)
    expect(dry.bend).toBeGreaterThan(1.3 * idle.bend)
    expect(least.bend).toBeGreaterThan(1.5 * dry.bend)
    expect(full.bend).toBeGreaterThan(3 * dry.bend)
    expect(full.long).toBeGreaterThan(1.5 * dry.long)
    expect(dry.long).toBeGreaterThan(1.5 * idle.long)
  })

  it('is longer and thinner the faster the jet flies, wider behind a wider nozzle, and fainter in thin air', () => {
    const [still, fast] = [gas(0.06, 0, 1, 0, 0), gas(0.06, 0, 1, 100, 0)]
    expect(fast.spread).toBeLessThan(0.5 * still.spread)
    expect(fast.long).toBeGreaterThan(1.5 * still.long)
    expect(gas(1, 0, 1.56, 0, 0).radius).toBeCloseTo(1.56 * gas(1, 0, 1, 0, 0).radius, 6)
    expect(gas(1, 1, 1, 200, 11000).bend / gas(1, 1, 1, 200, 0).bend).toBeCloseTo(0.297, 2)
  })

  it('goes out along the nozzle, and part of the way over to the air streaming past', () => {
    const [aft, past] = [V(-1, 0, 0), V(-190, 70, 0)] // 20 degrees of incidence
    expect(way(aft, V(0, 0, 0), 1, V(0, 0, 0)).toArray()).toEqual([-1, 0, 0])
    expect(way(aft, past, 1, V(0, 0, 0)).y).toBeCloseTo(0, 6) // far faster than the air
    const turned = way(aft, past, 0.4, V(0, 0, 0))
    expect(turned.length()).toBeCloseTo(1, 6)
    expect(turned.y).toBeGreaterThan(0.05)
    expect(turned.y).toBeLessThan(0.5 * (70 / past.length()))
  })
})

describe('the bodies of gas', () => {
  const full = gas(1, 1, 1, 0, 0)
  const view = (at: THREE.Vector3, to: THREE.Vector3) => {
    const camera = new THREE.PerspectiveCamera(60, 2, 0.5, 5000)
    camera.position.copy(at)
    camera.lookAt(to)
    camera.updateMatrixWorld()
    return camera
  }
  // a jet at the origin that points along x, its nozzles a metre apart
  const seen = (at: THREE.Vector3, to: THREE.Vector3, engines: [Gas, Gas] = [full, full], gap = 0.5) => {
    const made = new Exhausts({ u_frame: { value: null } })
    const camera = view(at, to)
    made.add([V(-6, 0, -gap), V(-6, 0, gap)], V(-1, 0, 0), V(0, 0, 1), V(0, 0, 0), engines, at)
    const [low, high] = [new THREE.Vector2(Infinity, Infinity), new THREE.Vector2(-Infinity, -Infinity)]
    const drawn = made.bounded(camera, 2000, 1000, low, high)
    const bodies = made.root.children.map((o) => o as THREE.Mesh<THREE.InstancedBufferGeometry, THREE.ShaderMaterial>)
    return { made, drawn, low, high, bodies, counts: bodies.map((b) => b.geometry.instanceCount) }
  }

  it('covers the pixels the gas stands in, from the side', () => {
    const { drawn, low, high, counts } = seen(V(-20, 0, 60), V(-20, 0, 0))
    expect(drawn).toBe(true)
    expect(counts).toEqual([1, 0])
    const metre = 1000 / (2 * Math.tan(Math.PI / 6) * 60) // pixels, at the jet
    expect(high.x).toBeGreaterThan(1000 + 13.5 * metre) // the nozzle, 14 m to the right of the middle
    expect(high.x).toBeLessThan(1000 + 15.5 * metre)
    expect(low.x).toBeLessThan(1000 - (full.long - 14) * metre) // and to the left as far as it goes
    expect(low.x).toBeGreaterThan(1000 - 1.3 * (full.long - 14) * metre)
    expect(high.y - low.y).toBeGreaterThan(2 * full.radius * metre)
    expect((high.y + low.y) / 2).toBeCloseTo(500, 0)
  })

  it('draws the near side from outside it and the far side, whatever stands behind, from within', () => {
    const [outside, inside] = [seen(V(-20, 12, 0), V(-6, 0, 0)), seen(V(-20, 1, 0), V(-6, 0, 0))]
    expect(outside.counts).toEqual([1, 0])
    expect(inside.counts).toEqual([0, 1])
    expect(inside.bodies.map((b) => b.material.side)).toEqual([THREE.FrontSide, THREE.BackSide])
    expect(inside.bodies.map((b) => b.material.depthTest)).toEqual([true, false])
    expect(seen(V(1, 0, 0), V(-6, 0, 0)).counts).toEqual([1, 0]) // ahead of the nozzles
  })

  it('draws none behind the eye, off the screen, far off, or of engines that are stopped', () => {
    expect(seen(V(0, 0, 0), V(20, 0, 0)).drawn).toBe(false)
    expect(seen(V(-100, 0, 200), V(0, 0, 200)).drawn).toBe(false)
    expect(seen(V(-20, 0, 60), V(100, 0, 60)).drawn).toBe(false) // abeam: partly behind the eye, and wide of the screen
    expect(seen(V(-20, 0, REACH + 30), V(-20, 0, 0)).made.count).toBe(0)
    const stopped = gas(0, 0, 1, 0, 0)
    expect(seen(V(-20, 0, 60), V(-20, 0, 0), [stopped, stopped]).made.count).toBe(0)
    expect(seen(V(-20, 0, 60), V(-20, 0, 0), [stopped, full]).made.count).toBe(1)
  })

  it('counts a jet with one engine once, and fades towards its reach', () => {
    const bends = (s: ReturnType<typeof seen>) => [...(s.bodies[0].geometry.getAttribute('engines').array as Float32Array).slice(0, 2)]
    const [two, one] = [bends(seen(V(-20, 0, 60), V(-20, 0, 0))), bends(seen(V(-20, 0, 60), V(-20, 0, 0), [full, full], 0))]
    expect(two[0]).toBeCloseTo(full.bend, 5)
    expect(two[1]).toBeCloseTo(full.bend, 5)
    expect(one[1]).toBe(0)
    const far = bends(seen(V(-6, 0, 0.9 * REACH), V(-6, 0, 0)))
    expect(far[0] / full.bend).toBeCloseTo(0.2, 1)
  })

  it('has every face turned outwards, so that one side of it is its near side', () => {
    const { geometry } = seen(V(-20, 0, 60), V(-20, 0, 0)).bodies[0]
    const [ring, index] = [geometry.getAttribute('ring'), geometry.getIndex()!]
    const [along, across] = [V(-1, 0, 0), V(0, 0, 1)]
    const over = across.clone().cross(along)
    const corner = (k: number) => V(0, 0, 0).addScaledVector(across, ring.getX(k)).addScaledVector(over, ring.getY(k)).addScaledVector(along, 5 * ring.getZ(k))
    for (let f = 0; f < index.count; f += 3) {
      const [a, b, c] = [0, 1, 2].map((k) => corner(index.getX(f + k)))
      const out = b.clone().sub(a).cross(c.clone().sub(a))
      expect(out.length()).toBeGreaterThan(1e-3)
      expect(out.dot(a.clone().add(b).add(c).divideScalar(3).addScaledVector(along, -2.5))).toBeGreaterThan(0)
    }
  })

  // the shader's own weights for each size of eddy, by its level: size is how fine the eddies are to be where the gas is as wide as it is there
  it('passes from one size of eddy to the next without a break as the gas widens', () => {
    const shader = (new Exhausts({}).root.children[0] as THREE.Mesh<THREE.BufferGeometry, THREE.ShaderMaterial>).material.fragmentShader
    const [whole, part, push] = [/whole=([^,;]+)/, /part=([^,;]+)/, /vec2 push=([^;]+);/].map((line) => line.exec(shader)![1])
    const weight = (size: number, wanted: number) =>
      new Function('floor', 'layer', 'size', 'q', `const whole=${whole}, part=${part}; return ${push}`)(Math.floor, (_: unknown, level: number) => (level === wanted ? 1 : 0), size, 0) as number
    for (const edge of [-2, -1, 0, 1]) {
      const levels = [-3, -2, -1, 0, 1, 2, 3, 4]
      for (const level of levels) expect(weight(edge + 1e-7, level), `level ${level} at ${edge}`).toBeCloseTo(weight(edge - 1e-7, level), 5)
      expect(levels.reduce((sum, level) => sum + weight(edge, level), 0)).toBeCloseTo(1.5, 5)
    }
  })

  // the shader's own weight for the gas t along a ray that meets a nozzle at stands (jet 1), or misses the jet (jet 0)
  it('moves the nozzles seen through it less the nearer it lies to them, and what stands far beyond it in full', () => {
    const shader = (new Exhausts({}).root.children[0] as THREE.Mesh<THREE.BufferGeometry, THREE.ShaderMaterial>).material.fragmentShader
    const weight = new Function('min', 'jet', 't', 'stands', `return ${/w\*=([^;]+);/.exec(shader)![1]}`) as (...values: unknown[]) => number
    expect([0, 10, 20, 25].map((t) => weight(Math.min, 1, t, 20))).toEqual([1, 0.5, 0, 0])
    expect(weight(Math.min, 0, 15, 20)).toBe(1)
  })

  it('is drawn by the shimmer with no funnel in sight, from no more of the frame than it needs, until it is cleared', () => {
    const view = new THREE.PerspectiveCamera(60, 2, 0.5, 5000)
    view.position.set(-20, 0, 150)
    view.updateMatrixWorld()
    const [copies, order]: [number[][], THREE.Object3D[]] = [[], []]
    const renderer = {
      autoClear: true,
      copyFramebufferToTexture: (_: THREE.Vector2, copy: THREE.Texture) => copies.push([copy.image.width, copy.image.height]),
      initTexture: () => {},
      render: (scene: THREE.Object3D) => order.push(scene),
    } as unknown as THREE.WebGLRenderer
    const shimmer = new Shimmer()
    const lay = () => shimmer.exhausts.add([V(0, 0, -1), V(0, 0, 1)], V(-1, 0, 0), V(0, 0, 1), V(0, 0, 0), [full, full], view.position)
    const draw = () => shimmer.draw(renderer, view, 10, 3840, 1920, null)
    lay()
    draw()
    expect(copies).toHaveLength(1)
    expect(Math.max(...copies[0])).toBeLessThan(1024)
    expect(order).toHaveLength(1)
    expect(shimmer.exhausts.root.parent).toBe(order[0])
    shimmer.clear()
    draw()
    expect(order).toHaveLength(1)
    // a ship's funnel behind the eye asks for no more of the frame
    shimmer.add(FUNNELS.wales.mouths[0], [-20, 0, 300], { x: -15, z: 0 }, 1, view.position)
    lay()
    draw()
    expect(copies).toEqual([copies[0], copies[0]])
  })

  // A driver may finish a program only as it is first drawn with: the gas's held a frame as the first jet came within reach.
  it('can be drawn with before any is in sight, a step for each thing it is drawn with, and is left as it was', () => {
    const shimmer = new Shimmer(), meshes: THREE.Mesh[] = []
    shimmer.scene.traverse((o) => { if ((o as THREE.Mesh).isMesh) meshes.push(o as THREE.Mesh) })
    const state = () => meshes.map((m) => [m.geometry.drawRange.start, m.geometry.drawRange.count, (m.geometry as THREE.InstancedBufferGeometry).instanceCount])
    const was = state(), drawn: [THREE.Mesh, number, number][] = []
    const steps: number[] = []
    for (const _ of shimmer.ahead((m) => drawn.push([m, m.geometry.drawRange.count, (m.geometry as THREE.InstancedBufferGeometry).instanceCount ?? 1]))) {
      steps.push(drawn.length)
      expect(state()).toEqual(was)
    }
    expect(drawn.map(([m]) => m)).toEqual(meshes)
    expect(steps).toEqual([1, 2, 3])
    for (const [, count, jets] of drawn) expect([count > 0, jets]).toEqual([true, 1]) // nothing is asked of the card for none
  })
})
