// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { built, KINDS, needed, stock } from './hang'
import { fill, type Tube } from './rockets'
import { normalize } from './stores'

// A rocket: a triangle at its nose, one astride the pod's face, one just inside it and one at its tail, and a seal, each of one paint.
const FRONT = 0.5 // where that face crosses it
const FACE = FRONT + 0.02 // and in the pod's own frame, by the tubes below
const paint = new THREE.MeshStandardMaterial()
const part = (name: string, triangles: number[][][]) => {
  const geometry = new THREE.BufferGeometry(), corners = triangles.flat()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(corners.flat(), 3))
  geometry.setAttribute('normal', new THREE.Float32BufferAttribute(corners.flatMap(() => [0, 1, 0]), 3))
  geometry.setAttribute('uv', new THREE.Float32BufferAttribute(corners.flatMap((_, at) => [at / 10, 0.5]), 2))
  geometry.setIndex(corners.map((_, at) => at))
  const mesh = new THREE.Mesh(geometry, paint)
  mesh.name = name
  return mesh
}
const across = (x: number, to = x) => [[x, 0.03, 0], [to, 0, 0.03], [x, -0.03, 0]]
const rocket = () => {
  const root = new THREE.Group()
  root.add(part('body', [across(FRONT + 0.3), across(FRONT - 0.1, FRONT + 0.01), across(FRONT - 0.03, FRONT - 0.01), across(-0.7)]), part('seal', [across(-0.75)]))
  return root
}
const tubes: Tube[] = [{ number: 1, place: [0.02, 0, 0] }, { number: 2, place: [0.02, 0.1, 0] }, { number: 3, place: [0.02, 0, 0.1] }]
const drawn = (pod: THREE.Object3D) => {
  const mesh = pod.getObjectByName('rockets') as THREE.Mesh | undefined
  if (!mesh) return null
  const { position } = mesh.geometry.attributes, index = mesh.geometry.index!, { start, count } = mesh.geometry.drawRange
  const corners = Array.from({ length: count }, (_, at) => new THREE.Vector3().fromBufferAttribute(position, index.getX(start + at)))
  return { mesh, corners, triangles: count / 3 }
}
// where the middles of the noses stand across the pod's face
const faces = (pod: THREE.Object3D) => {
  const { corners } = drawn(pod)!, out: string[] = []
  for (let k = 0; k < corners.length; k += 9) {
    const [a, , c] = corners.slice(k, k + 3)
    out.push([(a.y + c.y) / 2, (a.z + c.z) / 2].map((v) => (Math.round(v * 1000) / 1000 + 0).toFixed(1)).join(' '))
  }
  return out
}

describe('the rockets in a pod', () => {
  it('show in each tube still loaded, the part ahead of its face and the seal behind, and none past the last', () => {
    const pod = new THREE.Group(), model = rocket()
    fill(pod, model, tubes, FACE, 3)
    const full = drawn(pod)!
    expect(full.triangles).toBe(3 * 3) // a nose, what crosses the face and a seal each: what the tube hides is left out
    expect([full.mesh.material, full.mesh.parent]).toEqual([paint, pod])
    expect([...new Set(full.corners.map((corner) => Math.round(corner.x * 1000) / 1000))].sort((a, b) => a - b)).toEqual([-0.73, 0.42, 0.53, 0.82])
    expect(new Set(faces(pod))).toEqual(new Set(['0.0 0.0', '0.1 0.0', '0.0 0.1']))
    fill(pod, model, tubes, FACE, 2)
    expect(new Set(faces(pod))).toEqual(new Set(['0.1 0.0', '0.0 0.1'])) // the first tube fired first
    fill(pod, model, tubes, FACE, 1)
    expect(faces(pod)).toEqual(['0.0 0.1'])
    fill(pod, model, tubes, FACE, 0)
    expect([drawn(pod), pod.children.length]).toEqual([null, 0])
  })
  it('share one geometry\'s corners among every pod, however many each has left', () => {
    const model = rocket(), [one, other] = [new THREE.Group(), new THREE.Group()]
    fill(one, model, tubes, FACE, 3)
    fill(other, model, tubes, FACE, 1)
    const [a, b] = [one, other].map((pod) => drawn(pod)!.mesh.geometry)
    expect([a.attributes.position === b.attributes.position, a.index === b.index, a === b]).toEqual([true, true, false])
    fill(new THREE.Group(), model, tubes, FACE, 3)
    const again = new THREE.Group()
    fill(again, model, tubes, FACE, 3)
    expect(drawn(again)!.mesh.geometry).toBe(a)
  })
  it('turn their light with them, each at a roll of its own', () => {
    const pod = new THREE.Group()
    fill(pod, rocket(), tubes, FACE, 3)
    const { normal } = drawn(pod)!.mesh.geometry.attributes, first = Array.from({ length: 3 }, (_, at) => new THREE.Vector3().fromBufferAttribute(normal, at * normal.count / 3))
    for (const light of first) expect(light.length()).toBeCloseTo(1, 5)
    expect(new Set(first.map((light) => light.y.toFixed(3))).size).toBe(3)
  })
  it('stand in the tubes of each kind of pod that holds them', () => {
    const model = rocket(), [large, small] = [new THREE.Group(), new THREE.Group()]
    fill(large, model, tubes, FACE, 3)
    fill(small, model, [{ number: 1, place: [0.02, 0.2, 0] }, { number: 2, place: [0.02, 0, 0.2] }], FACE, 2)
    expect([new Set(faces(large)), new Set(faces(small))]).toEqual([new Set(['0.0 0.0', '0.1 0.0', '0.0 0.1']), new Set(['0.2 0.0', '0.0 0.2'])])
  })
  it('leave a pod empty whose rocket has no body to show', () => {
    const pod = new THREE.Group()
    fill(pod, new THREE.Group(), tubes, FACE, 3)
    expect(pod.children).toEqual([])
  })
})

describe('a pod on the jet', () => {
  it('needs its rockets\' model beside its own, and no other store does', () => {
    expect(['lau61', 'lau10', 'lau68', 'lau131', 'lau131-apkws', 'blu111', 'suu25'].map((kind) => needed(KINDS[kind]))).toEqual([['lau61', 'hydra70'], ['lau10', 'zuni'], ['lau68', 'apkws'], ['lau131', 'hydra70'], ['lau131-apkws', 'apkws'], ['blu111'], ['suu25']])
  })
  it.skipIf(!built.lau61)('takes the rockets its own place has left, one of two on a rack told from the other', () => {
    const load = normalize({ 2: { fixture: 'bru33', stores: ['lau61', 'lau61'], spent: [18, 4] } }), model = rocket()
    const shown = (name: string, kind: 'lau61' | 'blu111' = 'lau61') => {
      const pod = new THREE.Group()
      stock(pod, KINDS[kind], name, 2, load['2'], model)
      return (drawn(pod)?.triangles ?? 0) / 2 // a nose and a seal each, the real pods' faces lying further forward
    }
    expect([shown('lau612c'), shown('lau612d'), shown('lau612c', 'blu111')]).toEqual([1, 15, 0])
    const pod = new THREE.Group()
    stock(pod, 'lau61', 'lau612c', 2, load['2'], undefined) // not landed yet
    expect(pod.children).toEqual([])
  })
  it.skipIf(!built.lau10)('shows a longer rocket from its own pod\'s face', () => {
    const pod = new THREE.Group()
    stock(pod, 'lau10', 'lau102d', 2, normalize({ 2: { fixture: 'bru33', stores: ['lau61', 'lau10'], spent: [0, 1] } })['2'], rocket())
    expect(drawn(pod)!.triangles / 2).toBe(3)
    const { nose, tubes } = built.lau10!.points.points
    expect(nose![0] - tubes![0].place[0]).toBeCloseTo(0.69, 2) // the Zuni\'s warhead crosses it there
  })
  it.skipIf(!built.lau131 || !built['lau131-apkws'])('is the one launcher with either rocket, the longer standing further out of the same tubes', () => {
    const [plain, guided] = [built.lau131!, built['lau131-apkws']!], places = (one: typeof plain) => one.points.points.tubes!.map(({ number, place }) => [number, ...place.slice(1)])
    expect([guided.url, guided.points.points.mount, places(guided)]).toEqual([plain.url, plain.points.points.mount, places(plain)])
    expect(guided.points.points.tubes![0].place[0] - plain.points.points.tubes![0].place[0]).toBeCloseTo(0.29, 2)
    const pod = new THREE.Group()
    stock(pod, 'lau131-apkws', 'lau131-apkws2', 2, normalize({ 2: { fixture: 'pylon', stores: ['lau131-apkws'], spent: [2] } }, 'a10c')['2'], rocket(), 'a10c')
    expect(drawn(pod)!.triangles / 2).toBe(5)
  })
  it.skipIf(!built.lau68 || !built['lau131-apkws'])('hangs the Navy\'s launcher as its twin, the same tubes with the same rockets as far out', () => {
    const [navy, twin] = [built.lau68!.points.points, built['lau131-apkws']!.points.points]
    const from = (one: typeof navy, x: number) => one.nose![0] - x // of its own front face: a heavier launcher's centre lies elsewhere
    expect(navy.tubes!.map(({ number }) => number)).toEqual(twin.tubes!.map(({ number }) => number))
    navy.tubes!.forEach(({ place }, k) => {
      expect(place.slice(1)).toEqual(twin.tubes![k].place.slice(1))
      expect(from(navy, place[0])).toBeCloseTo(from(twin, twin.tubes![k].place[0]), 4)
    })
    expect(from(navy, navy.mount[0])).toBeCloseTo(from(twin, twin.mount[0]), 4)
    expect(built.lau68!.url).not.toBe(built['lau131-apkws']!.url)
    const pod = new THREE.Group()
    stock(pod, 'lau68', 'lau682d', 2, normalize({ 2: { fixture: 'bru33', stores: ['lau68', 'lau68'], spent: [0, 3] } })['2'], rocket())
    expect(drawn(pod)!.triangles / 2).toBe(4)
  })
  it('is listed with its rocket where they are built', () => {
    for (const kind of ['lau61', 'hydra70', 'lau10', 'zuni', 'lau68', 'lau131', 'apkws'] as const) {
      const there = [kind, `${kind}-new`].some((name) => existsSync(fileURLToPath(new URL(`../assets/${name}.glb`, import.meta.url))))
      expect(!!built[kind], kind).toBe(there)
    }
  })
})
