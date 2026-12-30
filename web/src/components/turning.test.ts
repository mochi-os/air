// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest'
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { part, turning } from './turning'

const [WIDE, HIGH] = [1900, 1000]

beforeAll(() => vi.stubGlobal('document', { addEventListener: () => {}, removeEventListener: () => {} })) // the controls listen there for the control key
afterAll(() => vi.unstubAllGlobals())

// A store 6 m long and 0.4 m through, seen from 5 m off its side, under the
// real controls on an element that only keeps their listeners.
function stage() {
  const listeners: Record<string, ((e: unknown) => void)[]> = {}
  const element = {
    style: {},
    clientWidth: WIDE,
    clientHeight: HIGH,
    addEventListener: (name: string, f: (e: unknown) => void) => (listeners[name] ??= []).push(f),
    removeEventListener: () => {},
    getRootNode: () => ({ addEventListener: () => {}, removeEventListener: () => {} }),
    getBoundingClientRect: () => ({ left: 0, top: 0, width: WIDE, height: HIGH }),
    setPointerCapture: () => {},
    releasePointerCapture: () => {},
  }
  const camera = new THREE.PerspectiveCamera(45, WIDE / HIGH, 0.1, 1000)
  camera.position.set(0, 0, 5)
  const controls = new OrbitControls(camera, element as unknown as HTMLElement)
  controls.zoomToCursor = true
  const store = new THREE.Mesh(new THREE.BoxGeometry(6, 0.4, 0.4), new THREE.MeshStandardMaterial())
  store.updateMatrixWorld(true)
  const turns = turning(camera, controls)
  turns.about(store, new THREE.Vector3())
  controls.update()
  camera.updateMatrixWorld()
  const send = (name: string, x: number, y: number, more = {}) => {
    const event = { pointerId: 1, pointerType: 'mouse', button: 0, clientX: x, clientY: y, pageX: x, pageY: y, deltaMode: 0, preventDefault: () => {}, ...more }
    for (const f of [...(listeners[name] ?? [])]) f(event)
    camera.updateMatrixWorld()
  }
  const seen = (p: THREE.Vector3): [number, number] => {
    const q = p.clone().project(camera)
    return [((q.x + 1) / 2) * WIDE, ((1 - q.y) / 2) * HIGH]
  }
  const zoom = (p: THREE.Vector3, steps: number, way = -100) => {
    for (let i = 0; i < steps; i++) send('wheel', ...seen(p), { deltaY: way })
  }
  const drag = (x: number, y: number, more = {}) => {
    send('pointerdown', 900, 500, more)
    send('pointermove', 900 + x / 2, 500 + y / 2, more)
    send('pointermove', 900 + x, 500 + y, more)
    send('pointerup', 900 + x, 500 + y, more)
  }
  return { camera, controls, store, seen, zoom, drag }
}

const near = (a: [number, number], b: [number, number]) => {
  expect(a[0]).toBeCloseTo(b[0], 3)
  expect(a[1]).toBeCloseTo(b[1], 3)
}

describe('turning', () => {
  it('turns about the middle of a model wholly in view, wherever the wheel last pointed', () => {
    const { camera, zoom, drag, seen } = stage()
    zoom(new THREE.Vector3(-2.9, 0, 0.2), 2)
    const [was, from] = [seen(new THREE.Vector3()), camera.position.clone()]
    drag(200, 80)
    expect(camera.position.distanceTo(from)).toBeGreaterThan(1)
    near(seen(new THREE.Vector3()), was)
  })

  // after 9 steps the camera is still far from the store's middle, with its other end off the screen
  it.each([9, 30])('turns about the part zoomed in on by %i steps, which keeps its place and its distance', (steps) => {
    const { camera, zoom, drag, seen } = stage()
    const tail = new THREE.Vector3(-2.9, 0.1, 0.2)
    zoom(tail, steps)
    const [was, off, from] = [seen(tail), camera.position.distanceTo(tail), camera.position.clone()]
    drag(150, 60)
    drag(40, -20)
    expect(camera.position.distanceTo(from)).toBeGreaterThan(0.3)
    near(seen(tail), was)
    expect(camera.position.distanceTo(tail)).toBeCloseTo(off, 6)
  })

  it('turns about what is in the middle of the screen once the view is moved sideways', () => {
    const { camera, zoom, drag, seen } = stage()
    zoom(new THREE.Vector3(-2.9, 0.1, 0.2), 30)
    drag(-300, 0, { button: 2 })
    const middle = new THREE.Raycaster(camera.position, new THREE.Vector3(0, 0, -1).applyQuaternion(camera.quaternion))
    const spot = middle.ray.at((camera.position.z - 0.2) / -middle.ray.direction.z, new THREE.Vector3())
    expect(Math.abs(spot.x)).toBeLessThan(3)
    drag(150, 0)
    near(seen(spot), [WIDE / 2, HIGH / 2])
  })

  it('goes back to the middle of the model as the whole of it comes back into view', () => {
    const { zoom, drag, seen } = stage()
    const tail = new THREE.Vector3(-2.9, 0.1, 0.2)
    zoom(tail, 30)
    drag(20, 0)
    zoom(tail, 40, 100)
    const was = seen(new THREE.Vector3())
    drag(150, 40)
    near(seen(new THREE.Vector3()), was)
  })
})

describe('part', () => {
  const box = (x: number, z: number, material = new THREE.MeshStandardMaterial()) => {
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 0.2), material)
    mesh.position.set(x, 0, z)
    return mesh
  }
  const eye = new THREE.Vector3(0, 0, 5)
  const ahead = new THREE.Vector3(0, 0, -1)
  const group = (...meshes: THREE.Object3D[]) => {
    const root = new THREE.Group().add(...meshes)
    root.updateMatrixWorld(true)
    return root
  }

  it('looks through glass at what stands behind it, and takes the glass alone', () => {
    const pane = new THREE.MeshStandardMaterial()
    pane.userData.glass = true
    expect(part(group(box(0, 2, pane), box(0, 0)), eye, ahead)!.z).toBeCloseTo(0.1)
    expect(part(group(box(0, 2, pane)), eye, ahead)!.z).toBeCloseTo(2.1)
  })

  it('takes the nearest vertex where nothing is hit, and passes over what is hidden or behind', () => {
    const hidden = box(0, 0)
    hidden.visible = false
    const found = part(group(hidden, box(0, 8), box(4, 0), box(-2, 0)), eye, ahead)!
    expect(found.x).toBeCloseTo(-1.5)
    expect(part(group(hidden, box(0, 8)), eye, ahead)).toBeNull()
  })
})
