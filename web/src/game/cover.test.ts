// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { CELL, cells, Cover, COVER_LEAST, COVERED, hides, margin, Shroud, stir } from './cover'

const OWN = 1
const part = (material: THREE.Material | THREE.Material[] = new THREE.MeshStandardMaterial(), size = 1) => new THREE.Mesh(new THREE.BoxGeometry(size, size, size), material)
function jet(...parts: THREE.Object3D[]) {
  const root = new THREE.Group()
  root.add(...parts)
  root.position.set(500, 3000, -20)
  root.traverse((o) => o.layers.set(OWN))
  root.updateMatrixWorld(true)
  const eye = new THREE.PerspectiveCamera()
  eye.layers.set(OWN)
  eye.position.copy(root.position).add(new THREE.Vector3(0, 0, 3))
  return { root, eye }
}

describe('hides', () => {
  it('takes a solid surface, and nothing the world shows through or that may stand elsewhere than its shape', () => {
    const standard = (o: THREE.MeshStandardMaterialParameters) => new THREE.MeshStandardMaterial(o)
    expect(hides(part())).toBe(true)
    expect(hides(part(new THREE.MeshBasicMaterial()))).toBe(true) // a display's face
    const not: Record<string, THREE.Object3D> = {
      glass: part(standard({ transparent: true })),
      'cut out': part(standard({ alphaTest: 0.5 })),
      'refracting glass': part(new THREE.MeshPhysicalMaterial({ transmission: 1 })),
      'a glow': part(standard({ blending: THREE.AdditiveBlending })),
      'a mask': part(standard({ colorWrite: false })),
      stencilled: part(standard({ stencilWrite: true })),
      'the game\'s own shader': part(new THREE.ShaderMaterial()),
      cut: part(standard({ clippingPlanes: [new THREE.Plane()] })),
      'several finishes': part([new THREE.MeshStandardMaterial(), standard({ transparent: true })]),
      copies: new THREE.InstancedMesh(new THREE.BoxGeometry(), new THREE.MeshStandardMaterial(), 2),
      points: new THREE.Points(),
      group: new THREE.Group(),
    }
    for (const [name, o] of Object.entries(not)) expect(hides(o), name).toBe(false)
  })
})

describe('the cover', () => {
  it('stands where the parts shown stand, in their shapes and on their sides', () => {
    const panel = part(), lining = part(new THREE.MeshStandardMaterial({ side: THREE.BackSide })), hidden = part(), glass = part(new THREE.MeshStandardMaterial({ transparent: true }))
    hidden.visible = false
    const holder = new THREE.Group()
    holder.add(part())
    holder.visible = false
    lining.position.set(0, 1, 0)
    const { root, eye } = jet(panel, lining, hidden, glass, holder), cover = new Cover()
    expect(cover.stand(root, eye)).toBe(2)
    const stands = cover.scene.children as THREE.Mesh[]
    expect(stands.map((p) => p.geometry)).toEqual([panel.geometry, lining.geometry])
    expect(stands.map((p) => (p.material as THREE.Material).side)).toEqual([THREE.FrontSide, THREE.BackSide])
    expect(stands.map((p) => p.matrixWorld.toArray())).toEqual([panel.matrixWorld.toArray(), lining.matrixWorld.toArray()])
    expect(stands.every((p) => p.layers.test(eye.layers))).toBe(true)
    // drawn as it was placed: the scene is not walked again, which would send each back to the middle of the world
    expect(cover.scene.matrixWorldAutoUpdate).toBe(false)
  })

  it('follows a part that moves, and lets go of one that is hidden or gone', () => {
    const stick = part(), hatch = part(), { root, eye } = jet(stick, hatch), cover = new Cover()
    cover.stand(root, eye)
    const [first] = cover.scene.children
    stick.position.x = 0.4
    hatch.visible = false
    root.updateMatrixWorld(true)
    expect(cover.stand(root, eye)).toBe(1)
    expect(cover.scene.children).toEqual([first]) // the same stand-in, not one made each frame
    expect(first.matrixWorld.toArray()).toEqual(stick.matrixWorld.toArray())
    root.remove(stick)
    expect(cover.stand(root, eye)).toBe(0)
    expect(cover.scene.children).toEqual([])
  })

  it('leaves out what is on another layer, and what is too small to be worth its draw', () => {
    const knob = part(undefined, 0.01), other = part(), { root, eye } = jet(knob, other), cover = new Cover()
    other.layers.set(0)
    expect(cover.stand(root, eye)).toBe(0)
    eye.position.copy(root.position).add(new THREE.Vector3(0, 0, (0.01 * Math.sqrt(3) / 2 / COVER_LEAST) * 0.9)) // near enough to
    expect(cover.stand(root, eye)).toBe(1)
  })

  it('skins a part on its own bones, in the way it is bound', () => {
    const bone = new THREE.Bone(), geometry = new THREE.BoxGeometry(), n = geometry.attributes.position.count
    geometry.setAttribute('skinIndex', new THREE.Uint16BufferAttribute(new Uint16Array(n * 4), 4))
    geometry.setAttribute('skinWeight', new THREE.Float32BufferAttribute(new Float32Array(n * 4).map((_, i) => +(i % 4 === 0)), 4))
    const panels = new THREE.SkinnedMesh(geometry, new THREE.MeshStandardMaterial())
    panels.add(bone)
    panels.bind(new THREE.Skeleton([bone]))
    panels.bindMode = THREE.DetachedBindMode // as cockpit.ts binds them
    const { root, eye } = jet(panels), cover = new Cover()
    cover.stand(root, eye)
    const stand = cover.scene.children[0] as THREE.SkinnedMesh
    expect(stand.isSkinnedMesh).toBe(true)
    expect([stand.skeleton, stand.bindMode, stand.bindMatrix, stand.bindMatrixInverse]).toEqual([panels.skeleton, panels.bindMode, panels.bindMatrix, panels.bindMatrixInverse])
    expect(stand.skeleton).toBe(panels.skeleton)
    expect(stand.frustumCulled).toBe(false)
  })

  it('places its corners by the steps three places every other material\'s by, so that both cover the same pixels', () => {
    const { root, eye } = jet(part()), cover = new Cover()
    cover.stand(root, eye)
    const text = ((cover.scene.children[0] as THREE.Mesh).material as THREE.ShaderMaterial).vertexShader
    const steps = (shader: string) => [...shader.matchAll(/#include <(begin_vertex|skinbase_vertex|skinning_vertex|project_vertex)>/g)].map((m) => m[1])
    const theirs = steps(THREE.ShaderLib.standard.vertexShader)
    expect([...steps(text)].sort()).toEqual([...theirs].sort())
    expect(steps(text).indexOf('project_vertex')).toBe(3)
    expect(theirs.indexOf('project_vertex')).toBe(3)
  })
})

describe('laying the cover', () => {
  it('puts it nearer than anything can be, and gives the depths their range back, whatever happens', () => {
    const log: unknown[] = [], gl = { depthRange: (near: number, far: number) => log.push([near, far]) }, cover = new Cover(), eye = new THREE.PerspectiveCamera()
    let lost = false
    const renderer = { getContext: () => gl, render: (s: unknown, view: unknown) => { log.push([s === cover.scene, view === eye]); if (lost) throw new Error('lost') } } as unknown as THREE.WebGLRenderer
    cover.lay(renderer, eye)
    expect(log).toEqual([[0, 0], [true, true], [0, 1]])
    lost = true
    expect(() => cover.lay(renderer, eye)).toThrow('lost')
    expect(log[log.length - 1]).toEqual([0, 1])
    expect(cover.colour.toArray()).toEqual([0, 0, 0, 0]) // neither colour nor alpha (sharp_lift)
  })
})

describe('the margin the clouds are marched in', () => {
  const view = (yaw = 0, ahead = 0) => {
    const c = new THREE.PerspectiveCamera(45, 2, 3, 130000)
    c.position.set(0, 3000, -ahead)
    c.rotation.y = yaw
    c.updateMatrixWorld()
    c.updateProjectionMatrix()
    return { at: c.position, whole: new THREE.Matrix4().multiplyMatrices(c.projectionMatrix, c.matrixWorldInverse) }
  }
  const moved = (was: ReturnType<typeof view>, now: ReturnType<typeof view>) => stir(was.whole, now.whole.clone().invert(), now.at, 2)

  it('is told how far the picture moved, by the turn of the head or the jet, and by the flight past what is near', () => {
    expect(moved(view(), view())).toBeLessThan(1e-4)
    const degree = Math.PI / 180, middle = Math.tan(degree) / Math.tan(22.5 * degree) / 2 // a degree at the middle of a view 45 degrees high
    expect(moved(view(), view(degree))).toBeGreaterThan(middle)
    expect(moved(view(), view(degree))).toBeLessThan(middle * 2) // more at its sides
    expect(moved(view(), view(0, 15))).toBeGreaterThan(0.002) // 15 m on, a kilometre off
    expect(moved(view(), view(0, 15))).toBeLessThan(0.02)
    expect(moved(view(), view(Math.PI))).toBe(1) // turned about: what was ahead was not in the picture
  })

  it('widens at once, holds within its bounds, and narrows little by little', () => {
    expect(margin(0, 0)).toBe(0.04)
    expect(margin(0.04, 0.02)).toBeCloseTo(0.12, 9) // six frames of it
    expect(margin(0.04, 1)).toBe(0.35)
    expect(margin(0.35, 0)).toBeCloseTo(0.34, 9)
    expect(margin(0.045, 0)).toBe(0.04)
    expect([cells(0.04, 1882), cells(0.35, 1882), cells(0.04, 100), cells(0.35, 4000)]).toEqual([3, 21, 1, 22])
  })
})

describe('the shroud', () => {
  const run = (width: number, height: number, reach: number, shroud = new Shroud()) => {
    const draws: { into: THREE.WebGLRenderTarget; cover: boolean; colour: number[]; step: number; from: unknown; reach: number }[] = [], cover = new Cover()
    let into: THREE.WebGLRenderTarget
    const renderer = {
      setRenderTarget: (t: THREE.WebGLRenderTarget) => { into = t },
      render: (s: THREE.Scene) => { const u = s === cover.scene ? null : ((s.children[0] as THREE.Mesh).material as THREE.ShaderMaterial).uniforms; draws.push({ into, cover: !u, colour: cover.colour.toArray(), step: u?.u_step.value, from: u?.u_from.value, reach: u?.u_reach.value }) },
    } as unknown as THREE.WebGLRenderer
    return { shroud, draws, cover, found: shroud.find(renderer, cover, new THREE.Camera(), width, height, reach) }
  }

  it('draws the outline, takes it square by square, and leaves only the squares with none open within reach', () => {
    const { draws, cover, found } = run(3840, 1882, 3)
    expect(draws.map((d) => [d.into.width, d.into.height, d.cover])).toEqual([[1920, 941, true], [120, 59, false], [120, 59, false], [120, 59, false]])
    expect(draws[0].colour).toEqual([1, 1, 1, 1])
    expect(cover.colour.toArray()).toEqual([0, 0, 0, 0]) // as the frame wants it
    expect(draws.slice(1).map((d) => [d.step, d.reach])).toEqual([[0, 3], [1, 3], [2, 3]])
    expect(draws.slice(1).map((d) => d.from)).toEqual(draws.slice(0, 3).map((d) => d.into.texture)) // each from the last
    expect(found).toBe(draws[3].into.texture)
    expect(draws[3].into).not.toBe(draws[2].into)
    for (const d of draws) expect([d.into.texture.magFilter, d.into.depthBuffer]).toEqual([THREE.NearestFilter, false])
  })

  it('follows the frame to another size', () => {
    const first = run(640, 320, 1), again = run(961, 545, 1, first.shroud)
    expect(again.draws.map((d) => [d.into.width, d.into.height])).toEqual([[481, 273], [31, 18], [31, 18], [31, 18]])
    expect(again.draws[0].into).toBe(first.draws[0].into)
  })

  it('is read by the square a pixel lies in', () => {
    expect(COVERED).toContain(`texelFetch(tCover,at/${CELL},0)`)
  })
})
