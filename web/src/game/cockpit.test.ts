// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { CLICK, GLASS_LIFT, LAMP_LIFT, NOTCH, STANDOFF, WINDOWS, bounds, disc, fit, fly, follow, glass, local, pane, pick, point, press, release, rings, shade, shine, sight, step, turn, type Control, type Lamp, type Points, type Ring, wheel, wired } from './cockpit'

// A pilot's eye at the origin looking forward (+x), a 1000 x 500 screen.
function camera(fov = 45): THREE.PerspectiveCamera {
  const c = new THREE.PerspectiveCamera(fov, 2, 0.01, 100)
  c.position.set(0, 0, 0)
  c.lookAt(1, 0, 0)
  c.updateMatrixWorld(true)
  c.updateProjectionMatrix()
  return c
}

// a panel a metre ahead: a knob's joint at (1, 0, 0), its grip 1 cm out of
// the panel toward the eye; a switch's 10 cm to starboard
function panel(): { nodes: Map<string, THREE.Object3D>; points: Points } {
  const knob = new THREE.Object3D()
  knob.position.set(1, 0, 0)
  const toggle = new THREE.Object3D()
  toggle.position.set(1, 0, 0.1)
  const root = new THREE.Group()
  root.add(knob, toggle)
  root.updateMatrixWorld(true)
  const points: Points = {
    joints: {},
    cockpit: {
      grips: {
        knob: { centre: [-0.01, 0, 0], radius: 0.008, size: 'medium' },
        toggle: { centre: [-0.01, 0, 0], radius: 0.004, size: 'small' },
      },
      sizes: { small: { radius: 0.005, bound: 0.006 }, medium: { radius: 0.012, bound: null } },
      legends: [],
    },
  }
  return { nodes: new Map([['knob', knob], ['toggle', toggle]]), points }
}

describe('rings', () => {
  it("lands each grip's ring on the grip, its radius its size's ring as a sphere seen at its depth", () => {
    const { nodes, points } = panel()
    const c = camera()
    const found = rings(nodes, points, c, 1000, 500)
    const knob = found.find((r) => r.name === 'knob')!
    expect(knob.x).toBeCloseTo(500, 6)
    expect(knob.y).toBeCloseTo(250, 6)
    expect(knob.depth).toBeCloseTo(0.99, 6)
    const focal = 250 / Math.tan((45 / 2) * (Math.PI / 180))
    expect(knob.radius).toBeCloseTo((0.012 * focal) / 0.99, 6)
    const toggle = found.find((r) => r.name === 'toggle')!
    expect(toggle.x).toBeGreaterThan(500) // starboard is to the right
    expect(toggle.radius).toBeCloseTo((0.005 * focal) / 0.99, 6)
  })

  it('grows with the zoom as the grip does', () => {
    const { nodes, points } = panel()
    const c = camera()
    const at1 = rings(nodes, points, c, 1000, 500)[0].radius
    c.zoom = 4
    c.updateProjectionMatrix()
    expect(rings(nodes, points, c, 1000, 500)[0].radius).toBeCloseTo(4 * at1, 6)
  })

  it('rides its joint as the control moves', () => {
    const { nodes, points } = panel()
    const knob = nodes.get('knob')!
    knob.position.y = 0.05
    knob.updateMatrixWorld(true)
    const r = rings(nodes, points, camera(), 1000, 500).find((k) => k.name === 'knob')!
    expect(r.y).toBeLessThan(250) // up the screen
  })

  it('rides the joint a grip names in on, so turning its own leaves it where the pilot sees it', () => {
    // an outer knob's grip off its shaft rides its mount (#337): the knob's own turn must not carry it round
    const { nodes, points } = panel()
    points.cockpit.grips.knob = { centre: [-0.01, 0.005, 0], radius: 0.008, size: 'medium', on: 'toggle' }
    const before = rings(nodes, points, camera(), 1000, 500).find((k) => k.name === 'knob')!
    const knob = nodes.get('knob')!
    knob.rotation.x = Math.PI / 2
    knob.updateMatrixWorld(true)
    const after = rings(nodes, points, camera(), 1000, 500).find((k) => k.name === 'knob')!
    expect([after.x, after.y]).toEqual([before.x, before.y])
    const toggle = nodes.get('toggle')!
    toggle.position.y = 0.05
    toggle.updateMatrixWorld(true)
    expect(rings(nodes, points, camera(), 1000, 500).find((k) => k.name === 'knob')!.y).toBeLessThan(before.y) // with the joint it rides
    // or on the cockpit's fixed bone, which every joint hangs from but which is no joint itself
    const fixed = new THREE.Bone()
    fixed.name = 'fixed'
    const parent = toggle.parent!
    parent.add(fixed)
    fixed.add(toggle, nodes.get('knob')!)
    fixed.position.y = -0.05
    parent.updateMatrixWorld(true)
    points.cockpit.grips.knob = { centre: [1 - 0.01, 0.05, 0], radius: 0.008, size: 'medium', on: 'fixed' }
    const fixedRing = rings(nodes, points, camera(), 1000, 500).find((k) => k.name === 'knob')
    expect(fixedRing).toBeDefined()
    expect(fixedRing!.y).toBeCloseTo(250, 6) // the fixed bone's 5 cm down takes its 5 cm up back to the middle of the view
  })

  it('gives a grip behind the eye no ring', () => {
    const { nodes, points } = panel()
    const c = camera()
    c.lookAt(-1, 0, 0)
    c.updateMatrixWorld(true)
    expect(rings(nodes, points, c, 1000, 500)).toEqual([])
  })
})

// follow: one grip's ring found again where its joint has carried it, as
// rings finds it, with no sight line (#23)
describe('follow', () => {
  it("finds one grip's ring where its joint has carried it, and none for a grip unknown or behind the eye", () => {
    const { nodes, points } = panel(), f = { nodes, points } as never, c = camera()
    const knob = nodes.get('knob')!
    knob.position.set(1, 0.05, -0.02)
    knob.parent!.updateMatrixWorld(true)
    const ring = follow(f, c, 1000, 500, 'knob')
    expect(ring).toEqual(rings(nodes, points, c, 1000, 500).find((r) => r.name === 'knob'))
    expect(ring!.y).toBeLessThan(250) // carried up with its joint
    expect(follow(f, c, 1000, 500, 'toggle')!.name).toBe('toggle')
    expect(follow(f, c, 1000, 500, 'nothing')).toBeNull()
    knob.position.set(-1, 0, 0)
    knob.parent!.updateMatrixWorld(true)
    expect(follow(f, c, 1000, 500, 'knob')).toBeNull()
  })
})

describe('pick', () => {
  const ring = (name: string, x: number, radius: number, depth = 1): Ring => ({ name, x, y: 100, radius, depth, world: new THREE.Vector3(x, 100, -depth), reach: radius })

  it('takes the ring holding the pointer, and none where no ring does', () => {
    const list = [ring('a', 100, 10), ring('b', 200, 10)]
    expect(pick(list, 105, 100)?.name).toBe('a')
    expect(pick(list, 150, 100)).toBeNull()
  })

  it('takes the nearer centre where two rings overlap', () => {
    const list = [ring('large', 100, 40), ring('small', 120, 8)]
    expect(pick(list, 118, 100)?.name).toBe('small')
    expect(pick(list, 105, 100)?.name).toBe('large')
  })

  it('gives a button in the middle of a knob all of its own ring, whichever centre is nearer', () => {
    // RUD TRIM and the T/O TRIM button in it, as the pilot's eye saw them
    const list = [ring('knob', 100, 9.8), ring('button', 100.4, 5.6)]
    for (const x of [95, 98, 99, 100, 100.4, 102, 105.9]) expect(pick(list, x, 100)?.name, String(x)).toBe('button')
    for (const x of [91, 94.5, 106.1, 109]) expect(pick(list, x, 100)?.name, String(x)).toBe('knob')
    expect(pick([...list, ring('pointer', 101, 3)], 99.9, 100)?.name).toBe('pointer') // and a smaller one yet in that, though its centre is farthest
    expect(pick(list, 100, 100, (r) => r.name !== 'button')?.name).toBe('knob') // a button out of sight leaves its place to the knob
  })

  it('leaves a large control its own middle where a small one beside it, or far behind it, has its ring inside its own', () => {
    // the fire extinguisher's button and A/A beside it, then the stick's switch and a knob on the panel past it
    const beside = [ring('extinguisher', 100, 17), ring('air', 105.2, 5.1)]
    for (const x of [90, 100, 101, 102.5]) expect(pick(beside, x, 100)?.name, String(x)).toBe('extinguisher')
    for (const x of [102.7, 105, 110]) expect(pick(beside, x, 100)?.name, String(x)).toBe('air')
    const behind = [ring('stick', 100, 10), ring('panel', 100.5, 6, 25)]
    for (const x of [92, 99, 100.2]) expect(pick(behind, x, 100)?.name, String(x)).toBe('stick')
  })

  it('passes over a grip the pilot cannot see', () => {
    const list = [ring('hidden', 100, 10), ring('behind', 104, 10)]
    expect(pick(list, 101, 100, (r) => r.name !== 'hidden')?.name).toBe('behind')
  })
})

describe('step and turn', () => {
  const toggle: Control = { motion: 'rotate', positions: 2 }
  const knob: Control = { motion: 'rotate', positions: 4 }
  const smooth: Control = { motion: 'rotate', smooth: true }
  const button: Control = { motion: 'slide', momentary: true }

  it('flips a two-position control on either button', () => {
    expect([step(toggle, 0, 1), step(toggle, 0, -1), step(toggle, 1, 1), step(toggle, 1, -1)]).toEqual([1, 1, 0, 0])
  })

  it('steps a detented knob a detent, held at its stops', () => {
    expect([step(knob, 1, 1), step(knob, 1, -1), step(knob, 3, 1), step(knob, 0, -1)]).toEqual([2, 0, 3, 0])
  })

  it('turns a smooth knob a fifth a click, held at its ends', () => {
    expect(step(smooth, 0.5, 1)).toBeCloseTo(0.5 + CLICK)
    expect(step(smooth, 0.1, -1)).toBe(0)
  })

  it('presses a momentary control', () => {
    expect(step(button, 0, -1)).toBe(1)
  })

  it("presses a hat's axis either way, as its keys run both sides of its rest", () => {
    const hat: Control = { motion: 'rotate', keys: [[-1, 0.2], [0, 0], [1, -0.2]], momentary: true }
    expect([step(hat, 0, 1), step(hat, 0, -1)]).toEqual([1, -1])
  })

  it('turns a knob with the wheel, a detent or a little a notch, and nothing else', () => {
    expect(turn(knob, 1, 1)).toBe(2)
    expect(turn(knob, 1, -2)).toBe(0) // held at its stop
    expect(turn(smooth, 0.5, 2)).toBeCloseTo(0.5 + 2 * NOTCH)
    expect(turn(toggle, 0, 1)).toBe(0)
    expect(turn(button, 0, 1)).toBe(0)
  })
})

describe('sight', () => {
  // a ring's grip a metre ahead of the eye, and a plate 10 cm square across
  // the sight line half way there
  const eye = new THREE.Vector3()
  const ring: Ring = { name: 'switch', x: 0, y: 0, radius: 5, depth: 1, world: new THREE.Vector3(1, 0, 0), reach: 0.01 }
  function plate(at: number): THREE.Mesh {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(0.1, 0.1), new THREE.MeshBasicMaterial({ side: THREE.DoubleSide }))
    m.rotation.y = Math.PI / 2
    m.position.x = at
    m.updateMatrixWorld(true)
    return m
  }

  it('sees a grip nothing stands in front of', () => {
    expect(sight(ring, eye, [plate(1.5)])).toBe(true)
  })

  it('hides a grip behind another part', () => {
    expect(sight(ring, eye, [plate(0.5)])).toBe(false)
  })

  it('hides a grip behind a part drawn on another layer, as the ownship draws its own', () => {
    const p = plate(0.5)
    p.layers.set(5)
    expect(sight(ring, eye, [p])).toBe(false)
  })

  it("sees through the control's own parts, its grip's centre inside them", () => {
    // a skinned plate following the switch's own bone, in front of its grip
    const bone = new THREE.Bone()
    bone.name = 'switch'
    const other = new THREE.Bone()
    other.name = 'guard'
    const geometry = new THREE.PlaneGeometry(0.1, 0.1)
    geometry.rotateY(Math.PI / 2)
    geometry.translate(0.9, 0, 0)
    const count = geometry.attributes.position.count
    const skin = (index: number) => {
      geometry.setAttribute('skinIndex', new THREE.Uint16BufferAttribute(new Uint16Array(count * 4).map((_, i) => (i % 4 ? 0 : index)), 4))
      geometry.setAttribute('skinWeight', new THREE.BufferAttribute(new Float32Array(count * 4).map((_, i) => (i % 4 ? 0 : 1)), 4))
    }
    skin(0)
    const mesh = new THREE.SkinnedMesh(geometry, new THREE.MeshBasicMaterial({ side: THREE.DoubleSide }))
    const root = new THREE.Group()
    root.add(bone, other, mesh)
    root.updateMatrixWorld(true)
    mesh.bind(new THREE.Skeleton([bone, other]))
    expect(sight(ring, eye, [mesh])).toBe(true)
    skin(1) // the same plate on the guard's bone: it hides the switch
    expect(sight(ring, eye, [mesh])).toBe(false)
    // and on a part a hand reaches round (the stick's, the throttles', the seat's: #337) it hides nothing
    expect(sight(ring, eye, [mesh], undefined, new Set(['guard']))).toBe(true)
    expect(sight(ring, eye, [mesh], undefined, new Set(['stick']))).toBe(false)
  })
})

describe('a fitted cockpit', () => {
  // a cockpit with a toggle, a detented knob, a momentary button, a flown
  // lever (a throttle's), a three-way rocker sprung to its middle and a guard
  // holding the toggle at its second position, each a bone of one skinned
  // panels mesh, as cockpit.py builds them, and a lamp the toggle lights at
  // its first
  function built(): { root: THREE.Group; points: Points } {
    const root = new THREE.Group()
    const fixed = new THREE.Bone()
    fixed.name = 'fixed'
    root.add(fixed)
    const bones = [fixed]
    for (const [name, x] of [['toggle', 1], ['knob', 1.1], ['button', 1.2], ['lever', 1.3], ['rocker', 1.4], ['guard', 1.5], ['three', 1.6]] as [string, number][]) {
      const b = new THREE.Bone()
      b.name = name
      b.position.set(x, 0, 0)
      fixed.add(b)
      bones.push(b)
    }
    const geometry = new THREE.BufferGeometry()
    geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(9), 3))
    geometry.setAttribute('skinIndex', new THREE.Uint16BufferAttribute(new Uint16Array(12), 4))
    geometry.setAttribute('skinWeight', new THREE.BufferAttribute(new Float32Array([1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0]), 4))
    const panels = new THREE.SkinnedMesh(geometry, new THREE.MeshBasicMaterial())
    panels.name = 'panels'
    root.add(panels)
    root.updateMatrixWorld(true)
    panels.bind(new THREE.Skeleton(bones))
    const points: Points = {
      joints: {
        toggle: { motion: 'rotate', axis: [0, 0, 1], drive: 'cockpit.toggle', keys: [[0, -0.3], [1, 0.3]], positions: 2 },
        knob: { motion: 'rotate', axis: [-1, 0, 0], drive: 'cockpit.knob', keys: [[0, 0], [3, -1.5]], positions: 4 },
        button: { motion: 'slide', axis: [-1, 0, 0], drive: 'cockpit.button', keys: [[0, 0], [1, -0.003]], momentary: true },
        lever: { motion: 'rotate', axis: [0, 0, -1], drive: 'cockpit.lever', keys: [[-0.1, -0.04], [0, 0], [0.75, 0.2], [1, 0.4]], flown: true },
        rocker: { motion: 'rotate', axis: [0, 0, 1], drive: 'cockpit.rocker', keys: [[0, -0.2], [1, 0], [2, 0.2]], positions: 3, rest: 1, springs: [0, 2] },
        guard: { motion: 'rotate', axis: [0, 0, -1], drive: 'cockpit.guard', keys: [[0, 0], [1, 1.5]], positions: 2, holds: { drive: 'cockpit.toggle', value: 1 } },
        // a three-way lever standing out toward the pilot, its positions running from the top down
        three: { motion: 'rotate', axis: [0, 0, 1], drive: 'cockpit.three', keys: [[0, -0.3], [1, 0], [2, 0.3]], positions: 3, rest: 1 },
      },
      cockpit: {
        // the lever's grip at its tip, off its axis; the knob's on its axis
        grips: { three: { centre: [-0.02, 0, 0], radius: 0.005, size: 'small' }, knob: { centre: [0, 0, 0], radius: 0.005, size: 'small' } },
        sizes: {}, legends: [{ text: 'ON', at: [0, 0.01, 0], right: [0, 0, 1], up: [0, 1, 0], height: 0.004, group: 'panel', joint: 'fixed' }],
        lamps: {
          toggle_light: { at: [-0.01, 0.02, 0], normal: [-1, 0, 0], right: [0, 0, 1], up: [0, 1, 0], size: [0.008, 0.005], colour: 'amber', joint: 'fixed', lit: { drive: 'cockpit.toggle', value: 0 } },
          fire: { at: [-0.01, 0.03, 0], normal: [-1, 0, 0], right: [0, 0, 1], up: [0, 1, 0], size: [0.01, 0.006], colour: 'red', joint: 'toggle' },
        },
      },
    }
    return { root, points }
  }
  const ring = (name: string): Ring => ({ name, x: 0, y: 0, radius: 1, depth: 1, world: new THREE.Vector3(), reach: 1 })

  it('rigs its joints and lays its legends', () => {
    const { root, points } = built()
    const f = fit(root, points, () => new THREE.MeshBasicMaterial())
    expect([...f.nodes.keys()].sort()).toEqual(['button', 'guard', 'knob', 'lever', 'rocker', 'three', 'toggle'])
    expect([...f.legends.keys()]).toEqual(['panel'])
  })

  it('skins its panels and legends in their own frame (local)', () => {
    const { root, points } = built()
    const f = fit(root, points, () => new THREE.MeshBasicMaterial(), () => new THREE.MeshBasicMaterial())
    const skinned: THREE.SkinnedMesh[] = []
    root.traverse((o) => { if ((o as THREE.SkinnedMesh).isSkinnedMesh) skinned.push(o as THREE.SkinnedMesh) })
    expect(skinned.map((m) => m.name).sort()).toEqual(['legends_panel', 'panels'])
    for (const m of skinned) expect(m.bindMode).toBe(THREE.DetachedBindMode)
    expect(f.legends.get('panel')!.skeleton).toBe(skinned.find((m) => m.name === 'panels')!.skeleton)
  })

  it('works a control a click asks for, and moves its bone', () => {
    const { root, points } = built()
    const f = fit(root, points, () => new THREE.MeshBasicMaterial())
    const toggle = f.nodes.get('toggle')!
    const rest = toggle.quaternion.clone()
    expect(press(f, ring('toggle'), -1)).toBe(true)
    expect(f.values['cockpit.toggle']).toBe(1)
    expect(toggle.quaternion.angleTo(rest)).toBeCloseTo(0.6, 6) // from its first position's lean to its second's
    expect(press(f, null, 1)).toBe(false)
    expect(press(f, ring('toggle'), 0)).toBe(false) // the middle button pushes and pulls: nothing here does
  })

  it('opens with every control posed at its rest, its first position where it has none', () => {
    const { root, points } = built()
    const f = fit(root, points, () => new THREE.MeshBasicMaterial())
    expect(f.values['cockpit.rocker']).toBe(1)
    expect(f.values['cockpit.toggle']).toBe(0)
    // the toggle drawn straight out leans to its first position, the rocker stands at its middle
    expect(f.nodes.get('toggle')!.quaternion.angleTo(new THREE.Quaternion())).toBeCloseTo(0.3, 6)
    expect(f.nodes.get('rocker')!.quaternion.angleTo(new THREE.Quaternion())).toBeCloseTo(0, 6)
  })

  it('holds a control moved into a sprung position, then lets it spring back to its rest', () => {
    const { root, points } = built()
    const f = fit(root, points, () => new THREE.MeshBasicMaterial())
    for (const [direction, held] of [[1, 2], [-1, 0]]) {
      press(f, ring('rocker'), direction)
      expect(f.values['cockpit.rocker']).toBe(held)
      expect(f.nodes.get('rocker')!.quaternion.angleTo(new THREE.Quaternion())).toBeCloseTo(0.2, 6)
      expect(release(f)).toBe(true)
      expect(f.values['cockpit.rocker']).toBe(1)
      expect(f.nodes.get('rocker')!.quaternion.angleTo(new THREE.Quaternion())).toBeCloseTo(0, 6)
    }
    // a position it does not spring from stays: the toggle's second
    press(f, ring('toggle'), 1)
    expect(release(f)).toBe(false)
    expect(f.values['cockpit.toggle']).toBe(1)
  })

  it('finds a control a pilot leans to see through what hides it, but not through a guard closed over it', () => {
    const { root, points } = built()
    points.cockpit.grips = { toggle: { centre: [0, 0, 0], radius: 0.005, size: 'small' } }
    points.cockpit.sizes = { small: { radius: 0.01, bound: null } }
    const f = fit(root, points, () => new THREE.MeshBasicMaterial())
    // a plate half way there, on the cockpit's fixed bone
    const plate = f.meshes[0] as THREE.SkinnedMesh
    plate.material = new THREE.MeshBasicMaterial({ side: THREE.DoubleSide })
    plate.geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array([0.5, -1, -1, 0.5, -1, 1, 0.5, 2, 0]), 3))
    plate.computeBoundingBox()
    plate.computeBoundingSphere()
    const camera = new THREE.PerspectiveCamera(60, 1, 0.01, 10)
    camera.lookAt(1, 0, 0)
    camera.updateMatrixWorld(true)
    const found = () => point(f, camera, 100, 100, 50, 50)?.name
    expect(found()).toBeUndefined()
    points.cockpit.leaned = ['toggle']
    expect(found()).toBe('toggle')
    const bones = plate.geometry.attributes.skinIndex as THREE.BufferAttribute
    for (let i = 0; i < bones.count; i++) bones.setX(i, plate.skeleton.bones.findIndex((b) => b.name === 'guard'))
    expect(found()).toBeUndefined()
  })

  it('moves a control up, forward, right or clockwise on the right button, whichever way its positions run', () => {
    const { root, points } = built()
    const f = fit(root, points, () => new THREE.MeshBasicMaterial())
    expect(f.sense).toEqual({ three: -1 }) // the lever's positions run down; the knob's grip barely moves, so it keeps its clockwise order
    // an outer knob's grip on its ring, riding its mount (#337), does not turn with the knob: read as turning, below its
    // shaft it would move to the left and reverse the knob's clockwise order
    const outer = built()
    outer.points.cockpit.grips.knob = { centre: [1.09, -0.02, 0], radius: 0.005, size: 'small', on: 'fixed' }
    expect(fit(outer.root, outer.points, () => new THREE.MeshBasicMaterial()).sense).toEqual({ three: -1 })
    press(f, ring('three'), 1)
    expect(f.values['cockpit.three']).toBe(0) // up, to its first
    press(f, ring('three'), -1)
    press(f, ring('three'), -1)
    expect(f.values['cockpit.three']).toBe(2)
    press(f, ring('knob'), 1)
    expect(f.values['cockpit.knob']).toBe(1) // clockwise, to its next
    expect(wheel(f, ring('three'), 1)).toBe(true)
    expect(f.values['cockpit.three']).toBe(1) // the wheel away from the pilot moves it up too
  })

  it('puts the switch a guard holds at its position as the guard closes, and leaves it as the guard opens', () => {
    const { root, points } = built()
    const f = fit(root, points, () => new THREE.MeshBasicMaterial())
    press(f, ring('guard'), 1) // open
    expect(f.values['cockpit.toggle']).toBe(0)
    press(f, ring('guard'), 1) // closed
    expect(f.values['cockpit.guard']).toBe(0)
    expect(f.values['cockpit.toggle']).toBe(1)
    expect(f.nodes.get('toggle')!.quaternion.angleTo(new THREE.Quaternion())).toBeCloseTo(0.3, 6)
  })

  it("lays each lamp's glow on its lens riding its joint, hidden, and lights one its switch alone lights at its position", () => {
    const { root, points } = built()
    const f = fit(root, points, () => new THREE.MeshBasicMaterial(), (colour) => new THREE.MeshBasicMaterial({ name: colour }))
    const light = f.lamps.get('toggle_light')!, fire = f.lamps.get('fire')!
    expect([...f.lamps.keys()].sort()).toEqual(['fire', 'toggle_light'])
    expect(light.visible).toBe(false)
    expect((light.material as THREE.Material).name).toBe('amber')
    root.updateMatrixWorld(true)
    const where = new THREE.Vector3().setFromMatrixPosition(light.matrixWorld)
    expect(where.x).toBeCloseTo(-0.01 - LAMP_LIFT, 6) // lifted toward the pilot
    expect(where.y).toBeCloseTo(0.02, 6)
    expect(new THREE.Vector3(0, 0, 1).applyQuaternion(light.getWorldQuaternion(new THREE.Quaternion())).x).toBeCloseTo(-1, 6) // facing the pilot
    expect(fire.parent).toBe(f.nodes.get('toggle'))
    const on = (_: string, lamp?: Lamp) => !!lamp && wired(f, lamp)
    expect(shine(f, on)).toBe(true)
    expect([light.visible, fire.visible]).toEqual([true, false]) // the toggle at its first; the fire light the engine's
    press(f, ring('toggle'), 1)
    expect(shine(f, on)).toBe(true)
    expect(light.visible).toBe(false)
    expect(shine(f, on)).toBe(false)
  })

  it('lays a round lamp\'s glow as a disc of its lens\'s size, and any other\'s as a plate', () => {
    const { root, points } = built()
    Object.assign(points.cockpit.lamps!.fire, { size: [0.006, 0.006], round: true })
    const f = fit(root, points, () => new THREE.MeshBasicMaterial(), () => new THREE.MeshBasicMaterial())
    const corners = (name: string) => { const p = f.lamps.get(name)!.geometry.getAttribute('position'); return Array.from({ length: p.count }, (_, i) => Math.hypot(p.getX(i), p.getY(i))) }
    expect(Math.max(...corners('fire'))).toBeCloseTo(0.003, 6)
    expect(corners('fire').length).toBeGreaterThan(12)
    expect(corners('toggle_light')).toHaveLength(4)
  })

  it("gives the glow round a lamp its lens's size and the share of it the lens fills, whatever its shape", () => {
    const { root, points } = built()
    Object.assign(points.cockpit.lamps!.fire, { size: [0.006, 0.006], outline: [[-0.003, 0.003], [0.003, 0.003], [0, -0.003]] })
    const lamps = () => fit(root, points, () => new THREE.MeshBasicMaterial(), () => new THREE.MeshBasicMaterial()).lamps
    const fire = lamps().get('fire')!
    expect(fire.geometry.getAttribute('position').count).toBe(3)
    expect(fire.userData.size).toEqual([0.006, 0.006])
    expect(fire.userData.cover).toBeCloseTo(0.5, 9)
    expect(lamps().get('toggle_light')!.userData.cover).toBe(1)
    delete points.cockpit.lamps!.fire.outline
    Object.assign(points.cockpit.lamps!.fire, { size: [0.006], round: true })
    expect(lamps().get('fire')!.userData).toMatchObject({ size: [0.006, 0.006], cover: Math.PI / 4 })
  })

  it("lights a lamp's words alone where they are its own colour, and over its lens where they are not", () => {
    for (const [colour, lens] of [['red', false], ['white', true]] as const) {
      const { root, points } = built()
      points.cockpit.legends.push({ text: 'ON', at: [-0.01, 0.03, 0], right: [0, 0, 1], up: [0, 1, 0], height: 0.004, group: 'panel', joint: 'toggle', lamp: 'fire', colour })
      const f = fit(root, points, () => new THREE.MeshBasicMaterial(), (name) => new THREE.MeshBasicMaterial({ name }))
      const on = (name: string, lamp?: Lamp) => name === 'fire' && lamp === points.cockpit.lamps!.fire
      expect(shine(f, on)).toBe(true)
      expect([f.lamps.get('fire')!.visible, f.lit.get('fire')!.visible, f.lamps.get('toggle_light')!.visible]).toEqual([lens, true, false])
      expect(shine(f, on)).toBe(false)
      expect(shine(f, () => false)).toBe(true)
      expect([f.lamps.get('fire')!.visible, f.lit.get('fire')!.visible]).toEqual([false, false])
    }
  })

  it('holds a momentary control while pressed and lets it spring back', () => {
    const { root, points } = built()
    const f = fit(root, points, () => new THREE.MeshBasicMaterial())
    const button = f.nodes.get('button')!
    press(f, ring('button'), -1)
    expect(button.position.x).toBeCloseTo(1.2 + 0.003, 6)
    expect(release(f)).toBe(true)
    expect(button.position.x).toBeCloseTo(1.2, 6)
    expect(release(f)).toBe(false)
  })

  it('lets a held control go when another is pressed before its spring, so one release leaves both at rest', () => {
    const { root, points } = built()
    const f = fit(root, points, () => new THREE.MeshBasicMaterial())
    press(f, ring('button'), 1)
    press(f, ring('rocker'), 1) // into its sprung position 2
    expect([f.values['cockpit.button'], f.values['cockpit.rocker']]).toEqual([0, 2])
    expect(release(f)).toBe(true)
    expect([f.values['cockpit.button'], f.values['cockpit.rocker']]).toEqual([0, 1])
    expect(f.nodes.get('button')!.position.x).toBeCloseTo(1.2, 6)
  })

  it("springs back only the control its click pressed, never one pressed since (the engine's pit_new_spring)", () => {
    const engine = readFileSync(new URL('./engine.ts', import.meta.url), 'utf8')
    const start = engine.indexOf('function pit_new_spring(')
    const text = engine.slice(start, engine.indexOf('\n', start))
    const timers: (() => void)[] = []
    const let_go: string[] = []
    const spring = new Function('setTimeout', 'pit_let', `${text}\nreturn pit_new_spring`)((fn: () => void) => timers.push(fn), (f: { held: string | null }) => { let_go.push(f.held!); f.held = null }) as (f: { held: string | null }) => void
    const f: { held: string | null } = { held: 'first' }
    spring(f)
    f.held = 'second' // pressed inside the first's spring
    spring(f)
    timers[0]()
    expect(f.held).toBe('second') // the first timer leaves the second alone
    timers[1]()
    expect(let_go).toEqual(['second'])
  })

  it('turns a detented knob with the wheel, and leaves the wheel to the view elsewhere', () => {
    const { root, points } = built()
    const f = fit(root, points, () => new THREE.MeshBasicMaterial())
    expect(wheel(f, ring('knob'), 1)).toBe(true)
    expect(f.values['cockpit.knob']).toBe(1)
    expect(wheel(f, ring('toggle'), 1)).toBe(false)
    expect(wheel(f, ring('button'), 1)).toBe(false)
    expect(wheel(f, null, 1)).toBe(false)
  })

  it('moves a flown control from the flight alone, never by a click or the wheel', () => {
    const { root, points } = built()
    const f = fit(root, points, () => new THREE.MeshBasicMaterial())
    const lever = f.nodes.get('lever')!
    const rest = lever.quaternion.clone()
    expect(fly(f, { 'cockpit.lever': 0.75 })).toBe(true)
    expect(lever.quaternion.angleTo(rest)).toBeCloseTo(0.2, 6)
    expect(fly(f, { 'cockpit.lever': 0.75 })).toBe(false) // unchanged, so not posed again
    expect(fly(f, { 'cockpit.lever': -0.1 })).toBe(true)
    expect(lever.quaternion.angleTo(rest)).toBeCloseTo(0.04, 6)
    expect(press(f, ring('lever'), 1)).toBe(false)
    expect(wheel(f, ring('lever'), 1)).toBe(false)
    expect(f.values['cockpit.lever']).toBe(-0.1)
  })
})

describe('shade', () => {
  // the F-22's cockpit, the longest that shows its footwells: its bounds in the jet's frame
  const box = new THREE.Box3(new THREE.Vector3(5.48, 0.1, -0.62), new THREE.Vector3(8.92, 1.32, 0.62))
  const jet = (heading: number, pitch: number, roll: number) =>
    new THREE.Matrix4().compose(new THREE.Vector3(1200, 340, -8000), new THREE.Quaternion().setFromEuler(new THREE.Euler(roll, heading, pitch, 'YZX')), new THREE.Vector3(1, 1, 1))
  const suns = [[0, 1, 0], [0.7, 0.7, 0], [-0.7, 0.7, 0], [0, 0.3, 0.9], [0.98, 0.2, 0], [1, 0, 0], [0.4, 0.5, -0.6]].map(([x, y, z]) => new THREE.Vector3(x, y, z))
  // where a point of the jet falls on the map as three draws it: within 1 each way on it, and in its depth
  const mapped = (light: THREE.DirectionalLight, m: THREE.Matrix4, p: THREE.Vector3) => {
    light.shadow.updateMatrices(light)
    return p.clone().applyMatrix4(m).project(light.shadow.camera)
  }
  it('holds every corner of the cockpit on the map, however the jet and the sun lie', () => {
    const light = new THREE.DirectionalLight()
    for (const m of [jet(0, 0, 0), jet(1.2, 0.6, 0), jet(-2, -0.4, 1.4), jet(0.3, 1.5, 3)])
      for (const sun of suns) {
        shade(light, m, box, sun)
        for (const x of [box.min.x, box.max.x])
          for (const y of [box.min.y, box.max.y])
            for (const z of [box.min.z, box.max.z]) {
              const q = mapped(light, m, new THREE.Vector3(x, y, z))
              expect(Math.max(Math.abs(q.x), Math.abs(q.y), Math.abs(q.z))).toBeLessThan(1)
            }
      }
  })
  it("looks along the sun's rays, with room for the airframe to cast from outside the box", () => {
    const light = new THREE.DirectionalLight(), m = jet(1.2, 0.6, 0), sun = new THREE.Vector3(0.2, 2, 0.1)
    shade(light, m, box, sun)
    const along = light.position.clone().sub(light.target.position)
    expect(along.length()).toBeCloseTo(STANDOFF, 6)
    expect(along.normalize().dot(sun.clone().normalize())).toBeCloseTo(1, 9)
    const over = box.getCenter(new THREE.Vector3()).applyMatrix4(m).addScaledVector(sun.clone().normalize(), 3)
    const q = over.project(light.shadow.camera)
    expect(Math.abs(q.z)).toBeLessThan(1)
  })
  it('lays the map along the jet, as small as holds the cockpit', () => {
    const light = new THREE.DirectionalLight(), m = jet(0.8, 0, 0)
    shade(light, m, box, new THREE.Vector3(0, 1, 0))
    const c = light.shadow.camera
    expect(c.top).toBeCloseTo(1.01 * 1.72, 3)
    expect(c.right).toBeCloseTo(1.01 * 0.62, 3)
    expect([c.left, c.bottom]).toEqual([-c.right, -c.top])
  })
  it("reads the cockpit's bounds in the jet's frame, a skinned part's at rest", () => {
    const group = new THREE.Group(), root = new THREE.Group()
    group.position.set(900, 40, -300)
    group.rotation.set(0.3, 1.1, -0.2)
    group.add(root)
    const plate = new THREE.Mesh(new THREE.BoxGeometry(2, 1, 1))
    plate.position.set(7, 0.5, 0)
    const bone = new THREE.Bone(), skin = new THREE.SkinnedMesh(new THREE.BoxGeometry(0.2, 0.2, 2), new THREE.MeshBasicMaterial())
    const { count } = skin.geometry.attributes.position
    skin.geometry.setAttribute('skinIndex', new THREE.Uint16BufferAttribute(new Uint16Array(4 * count), 4))
    skin.geometry.setAttribute('skinWeight', new THREE.Float32BufferAttribute(Array.from({ length: 4 * count }, (_, k) => (k % 4 ? 0 : 1)), 4))
    skin.add(bone)
    skin.bind(new THREE.Skeleton([bone]))
    skin.boundingBox = new THREE.Box3(new THREE.Vector3(-9, -9, -9), new THREE.Vector3(9, 9, 9)) // as skins.ts grows it
    skin.position.set(7, 0, 0)
    root.add(plate, skin)
    const { min, max } = bounds(root)
    for (const [got, want] of [[min, [6, -0.1, -1]], [max, [8, 1, 1]]] as const)
      got.toArray().forEach((v, k) => expect(v).toBeCloseTo(want[k], 6))
  })
})

describe('glass', () => {
  // a display's glass facing aft (-x) and leaning back, its top forward:
  // corners top left, top right, bottom right, bottom left as the pilot sees them
  const corners = [[5.6, 1.05, -0.23], [5.6, 1.05, -0.1], [5.53, 0.95, -0.1], [5.53, 0.95, -0.23]]

  it('lays its picture on the glass, lifted toward the pilot', () => {
    const g = glass(corners)
    const p = g.attributes.position
    const normal = new THREE.Vector3(-0.1, 0.07, 0).normalize()
    for (let k = 0; k < 4; k++) {
      const v = new THREE.Vector3().fromBufferAttribute(p, k).sub(new THREE.Vector3(...corners[k]))
      expect(v.length()).toBeCloseTo(GLASS_LIFT, 6)
      expect(v.dot(normal)).toBeCloseTo(GLASS_LIFT, 6)
    }
  })

  it("turns its picture upright, top left to the glass's top left, and faces the pilot", () => {
    const g = glass(corners)
    const uv = g.attributes.uv
    expect([uv.getX(0), uv.getY(0)]).toEqual([0, 1])
    expect([uv.getX(2), uv.getY(2)]).toEqual([1, 0])
    const n = new THREE.Vector3().fromBufferAttribute(g.attributes.normal, 0)
    expect(n.x).toBeLessThan(-0.5)
  })
})

describe('WINDOWS', () => {
  it("draws every glass the cockpit's points name that no display's pages fill, and no other", () => {
    const points = JSON.parse(readFileSync(new URL('../assets/fa18c-cockpit.json', import.meta.url), 'utf8'))
    const displays = new Set(['display_left', 'display_right', 'display_centre'])
    expect(Object.keys(points.cockpit.screens).filter((name) => !displays.has(name)).sort()).toEqual(Object.keys(WINDOWS).sort())
  })
})

describe('disc', () => {
  // a dial on a panel leaning back 30 deg from the pilot (who looks along +x, starboard +z), its up given a little off square
  const lean = Math.PI / 6
  const normal = [-Math.cos(lean), Math.sin(lean), 0]
  const dial = { centre: [5.5, 0.7, 0.2], normal, up: [Math.sin(lean) + 0.05, Math.cos(lean), 0], radius: 0.0254 }

  it("lays a disc on the dial's centre, lifted toward the pilot, its own size", () => {
    const d = disc(dial)
    const lift = d.position.clone().sub(new THREE.Vector3(...dial.centre))
    expect(lift.length()).toBeCloseTo(GLASS_LIFT, 9)
    expect(lift.dot(new THREE.Vector3(...normal))).toBeCloseTo(GLASS_LIFT, 9)
    expect(d.radius).toBe(0.0254)
  })

  it('faces the pilot, its picture upright and the right way round', () => {
    const d = disc(dial)
    const face = new THREE.Vector3(0, 0, 1).applyQuaternion(d.quaternion)
    expect(face.distanceTo(new THREE.Vector3(...normal))).toBeCloseTo(0, 6)
    const top = new THREE.Vector3(0, 1, 0).applyQuaternion(d.quaternion)
    expect(top.dot(face)).toBeCloseTo(0, 9)   // the given up squared to the face
    expect(top.distanceTo(new THREE.Vector3(Math.sin(lean), Math.cos(lean), 0))).toBeCloseTo(0, 6)
    expect(new THREE.Vector3(1, 0, 0).applyQuaternion(d.quaternion).z).toBeCloseTo(1, 6)   // the picture's right to starboard, as the pilot sees it
  })
})

describe('pane', () => {
  // the same glass: 0.13 m across, its height along its lean
  const corners = [[5.6, 1.05, -0.23], [5.6, 1.05, -0.1], [5.53, 0.95, -0.1], [5.53, 0.95, -0.23]]
  const lay = (corner: number[], p: ReturnType<typeof pane>) =>
    new THREE.Vector3(corner[0] * p.width, corner[1] * p.height, 0).applyQuaternion(p.quaternion).add(p.position)

  it("lays a plane's corners on the glass's, lifted toward the pilot", () => {
    const p = pane(corners)
    expect(p.width).toBeCloseTo(0.13, 6)
    expect(p.height).toBeCloseTo(Math.hypot(0.07, 0.1), 6)
    const normal = new THREE.Vector3(-0.1, 0.07, 0).normalize()
    // the plane's top left (-w/2, h/2) on the glass's top left, round to its bottom left
    const plane = [[-0.5, 0.5], [0.5, 0.5], [0.5, -0.5], [-0.5, -0.5]]
    plane.forEach((c, k) => {
      const v = lay(c, p).sub(new THREE.Vector3(...corners[k]))
      expect(v.length()).toBeCloseTo(GLASS_LIFT, 6)
      expect(v.dot(normal)).toBeCloseTo(GLASS_LIFT, 6)
    })
  })

  it('faces the pilot, its picture upright', () => {
    const p = pane(corners)
    expect(new THREE.Vector3(0, 0, 1).applyQuaternion(p.quaternion).x).toBeLessThan(-0.5)
    expect(new THREE.Vector3(0, 1, 0).applyQuaternion(p.quaternion).y).toBeGreaterThan(0.5)
    expect(new THREE.Vector3(1, 0, 0).applyQuaternion(p.quaternion).z).toBeCloseTo(1, 6)
  })
})


describe('local', () => {
  const f = Math.fround
  // a column-major matrix of single-precision numbers times a point, each
  // product and sum rounded to single precision, as the graphics card does it
  function times(e: ArrayLike<number>, v: number[]): number[] {
    return [0, 1, 2, 3].map((r) => [0, 1, 2, 3].reduce((sum, c) => f(sum + f(f(e[c * 4 + r]) * v[c])), 0))
  }
  // a skinned vertex where three's skinning shader puts it in the eye's frame
  function card(mesh: THREE.SkinnedMesh, eye: THREE.Camera, index: number): THREE.Vector3 {
    mesh.skeleton.update()
    const position = mesh.geometry.attributes.position, skins = mesh.geometry.attributes.skinIndex as THREE.BufferAttribute, weights = mesh.geometry.attributes.skinWeight as THREE.BufferAttribute
    const bound = times(mesh.bindMatrix.elements, [f(position.getX(index)), f(position.getY(index)), f(position.getZ(index)), 1])
    const sum = [0, 0, 0, 0]
    for (let k = 0; k < 4; k++) {
      const w = f(weights.getComponent(index, k))
      if (!w) continue
      const placed = times(mesh.skeleton.boneMatrices!.subarray(skins.getComponent(index, k) * 16), bound)
      for (let i = 0; i < 4; i++) sum[i] = f(sum[i] + f(placed[i] * w))
    }
    const back = times(mesh.bindMatrixInverse.elements, sum)
    const view = new THREE.Matrix4().multiplyMatrices(eye.matrixWorldInverse, mesh.matrixWorld) // three's model-view matrix, made in double precision
    return new THREE.Vector3(...times(view.elements, back).slice(0, 3))
  }
  // where it truly is in the eye's frame: its bones' places blended by its
  // weights, which single precision leaves summing to a hair over or under one
  function exact(mesh: THREE.SkinnedMesh, eye: THREE.Camera, index: number): THREE.Vector3 {
    const at = new THREE.Vector3().fromBufferAttribute(mesh.geometry.attributes.position as THREE.BufferAttribute, index).applyMatrix4(mesh.bindMatrix)
    const out = new THREE.Vector3(), skins = mesh.geometry.attributes.skinIndex as THREE.BufferAttribute, weights = mesh.geometry.attributes.skinWeight as THREE.BufferAttribute, m = new THREE.Matrix4()
    let total = 0
    for (let k = 0; k < 4; k++) {
      const w = weights.getComponent(index, k), i = skins.getComponent(index, k)
      if (!w) continue
      out.addScaledVector(at.clone().applyMatrix4(m.multiplyMatrices(mesh.skeleton.bones[i].matrixWorld, mesh.skeleton.boneInverses[i])).applyMatrix4(eye.matrixWorldInverse), w)
      total += w
    }
    return out.multiplyScalar(1 / total)
  }
  // a cockpit 13 km up as the engine hangs it: a root under the jet, its
  // panels and a legend sharing a skeleton, a switch's bone thrown, and the
  // pilot's eye half a metre from the panel
  function cockpit(height: number) {
    const jet = new THREE.Group()
    const root = new THREE.Group(), fixed = new THREE.Bone(), toggle = new THREE.Bone()
    fixed.name = 'fixed'
    toggle.name = 'toggle'
    toggle.position.set(0.61, -0.12, 0.07)
    fixed.add(toggle)
    root.add(fixed)
    jet.add(root)
    const geometry = new THREE.BufferGeometry()
    geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array([0.6, -0.1, 0.05, 0.63, -0.13, 0.09, 0.58, -0.08, -0.04, 0.62, -0.11, 0.08]), 3))
    geometry.setAttribute('skinIndex', new THREE.Uint16BufferAttribute(new Uint16Array([0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 1, 0, 0, 0]), 4))
    geometry.setAttribute('skinWeight', new THREE.BufferAttribute(new Float32Array([1, 0, 0, 0, 1, 0, 0, 0, 0.4, 0.6, 0, 0, 1, 0, 0, 0]), 4))
    geometry.setIndex([0, 1, 2, 0, 3, 1])
    const panels = new THREE.SkinnedMesh(geometry, new THREE.MeshBasicMaterial({ side: THREE.DoubleSide }))
    const legend = new THREE.SkinnedMesh(geometry.clone(), new THREE.MeshBasicMaterial({ side: THREE.DoubleSide }))
    root.add(panels, legend)
    jet.updateMatrixWorld(true)
    const skeleton = new THREE.Skeleton([fixed, toggle]) // bound at the model's origin, as the file binds it
    panels.bind(skeleton, new THREE.Matrix4())
    jet.position.set(120.37, height + 0.413, -41.92) // then hung under the jet
    jet.rotation.set(0.05, 1.2, -0.1)
    jet.updateMatrixWorld(true)
    legend.bind(skeleton, panels.bindMatrix) // the legends bound there, to the panels' skeleton (legends.ts)
    toggle.rotation.set(0.3, 0, -0.25) // thrown
    const eye = new THREE.PerspectiveCamera(70, 1.5, 0.05, 1000)
    root.add(eye)
    eye.position.set(0.1, 0.05, 0)
    eye.lookAt(new THREE.Vector3(0.6, -0.1, 0.05).applyMatrix4(root.matrixWorld))
    jet.updateMatrixWorld(true)
    return { jet, root, panels, legend, toggle, eye }
  }
  const worst = (mesh: THREE.SkinnedMesh, eye: THREE.Camera) =>
    Math.max(...[0, 1, 2, 3].map((i) => card(mesh, eye, i).distanceTo(exact(mesh, eye, i))))

  // A pilot's sphere, read by three as he is first drawn, took a seventh of a second over all his points.
  it("finds a large skinned shape's sphere from a few of its points, and holds every one of them", () => {
    const { root, panels } = cockpit(0), many = 20000, geometry = new THREE.BufferGeometry(), at = new Float32Array(many * 3)
    for (let i = 0; i < many; i++) at.set([0.3 * Math.sin(i), 0.2 * Math.cos(i * 1.7), 0.9 * Math.sin(i * 0.013)], i * 3)
    geometry.setAttribute('position', new THREE.BufferAttribute(at, 3))
    geometry.setAttribute('skinIndex', new THREE.BufferAttribute(new Uint16Array(many * 4), 4))
    geometry.setAttribute('skinWeight', new THREE.BufferAttribute(Float32Array.from({ length: many * 4 }, (_, i) => (i % 4 ? 0 : 1)), 4))
    const pilot = new THREE.SkinnedMesh(geometry, panels.material)
    panels.parent!.add(pilot)
    pilot.bind(panels.skeleton, panels.bindMatrix)
    expect(local(root)).toBe(true)
    let read = 0
    const vertex = pilot.getVertexPosition
    pilot.getVertexPosition = function (this: THREE.SkinnedMesh, i: number, into: THREE.Vector3) { read++; return vertex.call(this, i, into) }
    pilot.computeBoundingSphere()
    expect(read).toBeLessThan(many / 10)
    const sphere = pilot.boundingSphere!, whole = new THREE.Sphere().setFromPoints(Array.from({ length: many }, (_, i) => vertex.call(pilot, i, new THREE.Vector3())))
    for (let i = 0; i < many; i++) expect(sphere.containsPoint(vertex.call(pilot, i, new THREE.Vector3()))).toBe(true)
    expect(sphere.radius).toBeLessThan(1.3 * whole.radius)
  })

  it("skins the cockpit to well under a millimetre at 13 km, where world skinning rounds every vertex its own way by up to one", () => {
    const world = cockpit(13000)
    const before = worst(world.panels, world.eye)
    expect(before).toBeGreaterThan(2e-4) // the shimmer: world skinning at this height
    expect(local(world.root)).toBe(true)
    expect(worst(world.panels, world.eye)).toBeLessThan(1e-5)
    expect(worst(world.legend, world.eye)).toBeLessThan(1e-5) // and the legends bound to the panels' skeleton
    // the jet moves on and the switch is thrown back: still exact, the bones' matrices made afresh each frame
    world.jet.position.y += 0.3171
    world.toggle.rotation.set(-0.3, 0, 0.25)
    world.jet.updateMatrixWorld(true)
    expect(worst(world.panels, world.eye)).toBeLessThan(1e-5)
  })

  it("keeps three's own reading of a skinned vertex in the mesh's frame, so picking and bounds stay where they were", () => {
    const world = cockpit(13000), plain = cockpit(13000)
    expect(local(world.root)).toBe(true)
    for (const c of [world, plain]) {
      c.toggle.rotation.set(-0.2, 0.1, 0.35)
      c.jet.updateMatrixWorld(true)
    }
    for (let i = 0; i < 4; i++) expect(world.panels.getVertexPosition(i, new THREE.Vector3()).distanceTo(plain.panels.getVertexPosition(i, new THREE.Vector3()))).toBeLessThan(1e-9)
    world.panels.computeBoundingSphere()
    plain.panels.computeBoundingSphere()
    expect(world.panels.boundingSphere!.center.distanceTo(plain.panels.boundingSphere!.center)).toBeLessThan(1e-9)
    const at = new THREE.Vector3(), aim = new THREE.Vector3()
    plain.panels.getVertexPosition(0, at).add(plain.panels.getVertexPosition(1, aim)).add(plain.panels.getVertexPosition(2, new THREE.Vector3())).multiplyScalar(1 / 3).applyMatrix4(plain.panels.matrixWorld)
    const from = plain.eye.getWorldPosition(new THREE.Vector3())
    const ray = new THREE.Raycaster(from, at.clone().sub(from).normalize())
    const hit = ray.intersectObject(world.panels)[0], seen = ray.intersectObject(plain.panels)[0]
    expect(seen).toBeDefined()
    expect(hit?.point.distanceTo(seen.point)).toBeLessThan(1e-6)
    expect(world.panels.bindMode).toBe(THREE.DetachedBindMode)
  })

  it("casts at the runs of triangles the ray passes near alone, and answers as three's own reading does", () => {
    // three rough sheets of 3,200 triangles, each on a bone of its own that has moved since it was bound, and a last triangle across two
    const made = (): THREE.SkinnedMesh => {
      const place: number[] = [], index: number[] = [], bone: number[] = [], weight: number[] = []
      for (let k = 0; k < 3; k++)
        for (let row = 0; row <= 40; row++)
          for (let column = 0; column <= 40; column++) {
            if (row < 40 && column < 40) { const at = place.length / 3; index.push(at, at + 1, at + 41, at + 1, at + 42, at + 41) }
            place.push(k * 0.3 + 0.02 * Math.sin(row * 7 + column * 3 + k), row * 0.02 - 0.4, column * 0.02 - 0.4)
            bone.push(k, 0, 0, 0)
            weight.push(1, 0, 0, 0)
          }
      const last = place.length / 3
      place.push(-0.1, -0.3, -0.3, -0.1, 0.4, -0.3, -0.1, -0.3, 0.4)
      index.push(last, last + 1, last + 2)
      bone.push(0, 1, 0, 0, 1, 2, 0, 0, 2, 0, 0, 0)
      weight.push(0.5, 0.5, 0, 0, 0.5, 0.5, 0, 0, 0.5, 0.5, 0, 0)
      const geometry = new THREE.BufferGeometry()
      geometry.setAttribute('position', new THREE.Float32BufferAttribute(place, 3))
      geometry.setAttribute('skinIndex', new THREE.Uint16BufferAttribute(bone, 4))
      geometry.setAttribute('skinWeight', new THREE.Float32BufferAttribute(weight, 4))
      geometry.setIndex(index)
      const root = new THREE.Group(), bones = [0, 1, 2].map(() => new THREE.Bone())
      const mesh = new THREE.SkinnedMesh(geometry, new THREE.MeshBasicMaterial({ side: THREE.DoubleSide }))
      root.add(...bones, mesh)
      root.position.set(120, 9000, -40)
      root.updateMatrixWorld(true)
      mesh.bind(new THREE.Skeleton(bones))
      bones[1].position.set(0.05, 0.45, 0.1)
      bones[1].rotation.set(0.4, 0.2, -0.3)
      bones[2].position.set(-0.1, -0.5, 0)
      root.updateMatrixWorld(true)
      return mesh
    }
    const mesh = made(), plain = made()
    expect(local(mesh.parent!)).toBe(true)
    let read = 0
    const vertex = mesh.getVertexPosition
    mesh.getVertexPosition = function (this: THREE.SkinnedMesh, i: number, to: THREE.Vector3) { read++; return vertex.call(this, i, to) }
    const ray = new THREE.Raycaster()
    let hits = 0, casts = 0
    for (let y = -0.9; y < 0.95; y += 0.083)
      for (let z = -0.5; z < 0.55; z += 0.11) {
        ray.ray.origin.set(119, 9000, -40)
        ray.ray.direction.set(1, y, z).normalize()
        ray.far = casts++ % 3 ? Infinity : 1.2
        const [ours, theirs] = [mesh, plain].map((m) => ray.intersectObject(m).map((h) => [h.faceIndex, +h.distance.toFixed(6), h.face!.a]))
        expect(ours).toEqual(theirs)
        hits += ours.length
      }
    expect(hits).toBeGreaterThan(100) // every sheet met, some of them at once
    expect(read / casts).toBeLessThan(0.25 * mesh.geometry.index!.count)
    expect(mesh.geometry.drawRange).toEqual({ start: 0, count: Infinity }) // all of it drawn again
  })

  it('reads a cast and its bounds through one swap of the matrix it skins back by, not one a vertex', () => {
    const world = cockpit(13000)
    expect(local(world.root)).toBe(true)
    const own = world.panels.bindMatrixInverse, equals = THREE.Matrix4.prototype.equals
    let checks = 0
    THREE.Matrix4.prototype.equals = function (this: THREE.Matrix4, m: THREE.Matrix4) { checks++; return equals.call(this, m) }
    try {
      const count = (read: () => void) => { checks = 0; read(); return checks }
      const from = world.eye.getWorldPosition(new THREE.Vector3()), to = world.panels.getVertexPosition(0, new THREE.Vector3()).applyMatrix4(world.panels.matrixWorld)
      const ray = new THREE.Raycaster(from, to.sub(from).normalize())
      expect(count(() => ray.intersectObject(world.panels))).toBe(1) // its bounds found and its triangles cast, six vertices read
      expect(count(() => ray.intersectObject(world.panels))).toBe(1)
      expect(count(() => world.panels.computeBoundingBox())).toBe(1)
      expect(count(() => world.panels.computeBoundingSphere())).toBe(1)
      expect(count(() => world.panels.getVertexPosition(2, new THREE.Vector3()))).toBe(1) // a vertex read alone, as the legends' are
    } finally {
      THREE.Matrix4.prototype.equals = equals
    }
    expect(world.panels.bindMatrixInverse).toBe(own) // the mesh's own, put back
  })

  it('leaves a skeleton skinning in the world when its meshes hang apart, and says so', () => {
    const c = cockpit(13000)
    c.legend.position.x += 0.01
    c.jet.updateMatrixWorld(true)
    expect(local(c.root)).toBe(false)
    expect(c.panels.bindMode).toBe(THREE.AttachedBindMode)
    expect(c.legend.bindMode).toBe(THREE.AttachedBindMode)
  })
})
