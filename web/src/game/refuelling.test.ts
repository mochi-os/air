// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it, vi } from 'vitest'
import { blank, carried, carry, copied, cue, CUES, FLOOD, flooded, kit, LAMP, NODES, noted, phrase, PIECES, pressing, quit, read, REEL, replayed, sketch, spoken, Tanker, WORDS, type Kit, type Points, type State } from './refuelling'

const at = (path: string) => fileURLToPath(new URL(path, import.meta.url))
const core = readFileSync(at('../../../../../world/wasm/tanker.go'), 'utf8')
const crew = readFileSync(at('../../../../../world/games/air/tanker/crew.go'), 'utf8')
const harm = readFileSync(at('../../../../../world/games/air/tanker/harm.go'), 'utf8')
const table = readFileSync(at('../components/GameCanvas.tsx'), 'utf8')

// The calls a crew can make, as the world names them, less its first, silence.
const calls = Array.from(/var calls = \[\.\.\.\]string\{([^}]*)\}/.exec(crew)![1].matchAll(/"(\w*)"/g), (m) => m[1]).slice(1)

const POINTS = { points: { hoses: { left: { exit: [-6.5, -0.8, -19.5], direction: [-1, 0, 0] }, right: { exit: [-6.5, -0.8, 19.5], direction: [-1, 0, 0] } } } } as unknown as Points

// words is one tanker as the core writes it: turned north, its left hose out
// with a jet on it, its right wound in, its boom down and joined.
function words(): number[] {
  const w = new Array(WORDS).fill(0)
  w.splice(0, 26, 127, 100, 6000, -300, Math.SQRT1_2, 0, Math.SQRT1_2, 0, 0, 0, -160, 1.1, 0.6, 0.1, 3, -0.02, 0.03, -0.2, -0.3, 1 + 4, 2, 0.25, -0.5, 1, 40000, 1)
  w.splice(32, 11, 1, LAMP.green, 18, 3, 0, 0, -1, 5, 80.5, 5999, -293.5)
  w.splice(32 + 11, 6, 80.5, 5997, -284, 80.5, 5994, -276)
  w.splice(32 + REEL, 8, 4, LAMP.red, 0, 0, 1, 0, 0, -1)
  return w
}
const told = (): State => read(words(), 0, blank())
const near = (v: THREE.Vector3, x: number, y: number, z: number, digits = 6) => {
  expect(v.x).toBeCloseTo(x, digits)
  expect(v.y).toBeCloseTo(y, digits)
  expect(v.z).toBeCloseTo(z, digits)
}

describe("the core's words for a tanker", () => {
  it('are laid out as the core lays them', () => {
    const constant = (name: string) => new RegExp(`\\t${name}\\s*= ([^/\\n]*)`).exec(core)![1].trim()
    expect([constant('nodes'), constant('reel'), constant('head'), constant('fueler')]).toEqual([String(NODES), '8 + 3*nodes', '32', 'head + 2*reel'])
    expect([REEL, WORDS]).toEqual([8 + 3 * NODES, 32 + 2 * REEL])
  })

  it('say what has come away of it by the bits the core gives each piece', () => {
    expect(Array.from(/var Pieces = [^{]*\{([^}]*)\}/.exec(harm)![1].matchAll(/"(\w+)"/g), (m) => m[1])).toEqual([...PIECES])
    const bit = (name: string) => Number(new RegExp(`\\t${name}\\s*= (\\d+)`).exec(harm)![1])
    const of = (piece: number, side = 0) => 1 << (piece + side)
    for (const side of [0, 1]) expect([of(bit('Engine'), side), of(bit('Still'), side), of(bit('Engine'), 1 - side), of(bit('Mast'))].map((lost) => quit(lost, side))).toEqual([true, true, false, false])
  })

  it('are read into what has become of it', () => {
    const w = words()
    w.splice(25, 7, 3, 33, 0.5, 0.25, 1, 2.5, 0.5)
    const s = read(w, 0, blank())
    expect([s.flown, s.falling, s.lost, s.fires, s.burning, s.leak, s.thrust]).toEqual([true, true, 33, [0.5, 0.25], true, 2.5, 0.5])
    const whole = told()
    expect([whole.flown, whole.falling, whole.lost, whole.fires, whole.burning]).toEqual([true, false, 0, [0, 0], false])
    expect(copied(s).lost).toBe(33)
  })

  it('are read into its place, its boom, its lights and its hoses', () => {
    const s = told()
    expect(s.slot).toBe(127)
    near(s.position, 100, 6000, -300)
    near(new THREE.Vector3(1, 0, 0).applyQuaternion(s.attitude), 0, 0, -1) // its nose, north
    expect(s.boom).toEqual({ pitch: 0.6, roll: 0.1, extend: 3, nod: -0.02, turn: 0.03, left: -0.2, right: -0.3, joined: true, broken: false, passing: true, order: 2 })
    expect(s.director).toEqual({ high: 0.25, forward: -0.5, state: 1 })
    expect([s.fuel, s.flown]).toEqual([40000, true])
    const [left, right] = s.hoses
    expect([left.joined, left.stowed, left.lamp, left.out, left.places, left.slot]).toEqual([true, false, LAMP.green, 18, 3, 5])
    near(left.line[2], 80.5, 5994, -276)
    expect([right.joined, right.stowed, right.places, right.slot]).toEqual([false, true, 0, -1])
  })

  it("read a match's second tanker from its own words", () => {
    const pair = [...new Array(WORDS).fill(0), ...words()]
    expect(read(pair, WORDS, blank()).hoses[0].out).toBe(18)
  })
})

describe('a tanker moved', () => {
  it('takes its hoses with it, each place as it was against its own axes', () => {
    const s = told()
    const own = (v: THREE.Vector3) => v.clone().sub(s.position).applyQuaternion(s.attitude.clone().invert())
    const before = own(s.hoses[0].line[2])
    const speed = s.velocity.length()
    carry(s, new THREE.Vector3(5000, 6100, 40), new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), 0.3))
    const after = own(s.hoses[0].line[2])
    near(after, before.x, before.y, before.z)
    near(s.position, 5000, 6100, 40)
    expect(s.velocity.length()).toBeCloseTo(speed, 6)
    near(s.velocity.clone().normalize(), Math.cos(0.3), 0, -Math.sin(0.3))
  })

  it('leaves a copy of it where it was, its hoses let go', () => {
    const s = told()
    const wreck = copied(s)
    carry(s, new THREE.Vector3(), new THREE.Quaternion())
    near(wreck.position, 100, 6000, -300)
    near(wreck.hoses[0].line[2], 80.5, 5994, -276)
    expect([wreck.hoses[0].joined, wreck.hoses[0].out, wreck.boom.pitch]).toEqual([false, 18, 0.6])
  })
})

describe('a recorded tanker', () => {
  const properties = (s: State) => {
    const { hoses, boom, lamps, lost, fires, burning, leak, thrust } = noted(s)
    return { Hoses: hoses.join('|'), Boom: boom.join('|'), Lamps: lamps.join('|'), Lost: String(lost), Fires: fires.join('|'), Burning: burning ? '1' : '0', Leak: String(leak), Thrust: String(thrust) }
  }
  const again = (p: Record<string, string>, points: Points | null = POINTS) => {
    const s = blank()
    s.position.set(100, 6000, -300)
    s.attitude.copy(told().attitude)
    return replayed(s, p, points)
  }

  it('comes back with its boom, its lights and its drogue where they were', () => {
    const was = told()
    const s = again(properties(was))
    const { pitch, roll, extend, nod, turn, left, right } = was.boom
    expect(s.boom).toMatchObject({ pitch, roll, extend, nod, turn, left, right })
    expect(s.hoses.map((h) => [h.lamp, h.stowed, h.out])).toEqual([[LAMP.green, false, 18], [LAMP.red, true, 0]])
    near(s.hoses[0].line[NODES - 1], 80.5, 5994, -276)
    near(s.hoses[0].line[0], 100 - 19.5, 6000 - 0.8, -300 + 6.5)
    expect(s.hoses[0].axis.dot(new THREE.Vector3(0, 0, -1))).toBeGreaterThan(0.9) // from the basket toward the pod
    const run = s.hoses[0].line.slice(1).reduce((sum, p, k) => sum + p.distanceTo(s.hoses[0].line[k]), 0)
    expect(run).toBeLessThan(18.9)
  })

  it('comes back without what it had lost, burning where it burned', () => {
    const was = told()
    Object.assign(was, { lost: 36, fires: [0, 0.4], leak: 1.5, thrust: 0.5 })
    expect(again(properties(was))).toMatchObject({ lost: 36, fires: [0, 0.4], burning: false, leak: 1.5, thrust: 0.5 })
    Object.assign(was, { fires: [0, 0], burning: true })
    expect(again(properties(was))).toMatchObject({ fires: [0, 0], burning: true })
    expect(again({})).toMatchObject({ lost: 0, fires: [0, 0], burning: false, leak: 0, thrust: 0 })
  })

  it('has its hoses and its boom stowed where the recording has none, or not whole ones', () => {
    for (const p of [{}, { Hoses: '18|1|2', Boom: 'x|0|0|0|0|0|0' }, { Hoses: '', Boom: '', Lamps: '' }] as Record<string, string>[]) {
      const s = again(p)
      expect(s.hoses.every((h) => h.stowed && h.places === 0)).toBe(true)
      expect(s.boom.pitch).toBe(0)
    }
    expect(again(properties(told()), null).hoses[0].stowed).toBe(true) // a clone without the model
  })
})

describe('a tanker drawn', () => {
  // A tanker of boxes: each piece with something that rides it, and its lamps.
  const airframe = () => {
    const root = new THREE.Group()
    const add = (name: string, parent: THREE.Object3D = root) => {
      const part = new THREE.Mesh()
      part.name = name
      parent.add(part)
      return part
    }
    add('body')
    for (const piece of PIECES) add(`${piece}_rider`, add(`${piece}_node`))
    add('fan_left', root.getObjectByName('engine_left_node'))
    add('fan_right', root.getObjectByName('engine_right_node'))
    return root
  }
  const spec = { hose: { radius: 0.03 }, boot: {}, points: {} }
  const whole = () => {
    const light = (node: string) => ({ position: [0, 0, 0], direction: [1, 0, 0], colour: 'red', kind: 'position', node })
    const boom = { cable: { anchor: [0, 0, 0], fitting: [0, -5, 0], node: 'boom_rider', radius: 0.01 } }
    const joints = Object.fromEntries(['fan_left', 'fan_right'].map((name) => [name, { motion: 'rotate', axis: [1, 0, 0], drive: 'fan', keys: [[-Math.PI, -Math.PI], [Math.PI, Math.PI]] }]))
    const sheds = Object.fromEntries(PIECES.map((piece) => [piece, `${piece}_node`]))
    return new Tanker({ airframe: airframe(), drogue: new THREE.Group(), spec, points: { joints, points: { ...POINTS.points, boom, sheds, lights: { tip: light('left_rider'), tail: light('body') } } }, flood: { value: 0 } } as unknown as Kit)
  }
  const draw = (tanker: Tanker, s: State) => tanker.draw(s, 0, 0.01, new THREE.Vector3(50, 0, 0).add(s.position), 0.001, 1)
  const seen = (tanker: Tanker, name: string) => {
    for (let o: THREE.Object3D | null = tanker.group.getObjectByName(name)!; o; o = o.parent) if (!o.visible) return false
    return true
  }

  it('is without each piece it has lost, all that rides it, and the lamp on it', () => {
    const tanker = whole()
    PIECES.forEach((piece, k) => {
      const s = told()
      s.lost = 1 << k
      draw(tanker, s)
      expect(PIECES.filter((other) => !seen(tanker, `${other}_rider`))).toEqual([piece])
      expect(seen(tanker, 'body')).toBe(true)
      const sprites = tanker.group.children.filter((o) => (o as THREE.Sprite).isSprite && o.visible).length
      expect(sprites).toBe(piece === 'left' ? 1 : 2) // the lamp on that wing's tip goes with it, the one on the body stays lit
      s.lost = 0
      draw(tanker, s)
      expect(seen(tanker, `${piece}_rider`)).toBe(true) // another wears the same airframe later
    })
  })

  it('has its lamps lost with range, by day long before night', () => {
    const near = carried(200, 100, 0), far = carried(200, 1500, 0)
    expect(near).toEqual({ level: 1, wide: 3 })
    expect(far.level).toBe(0)
    expect(carried(400, 800, 0).level).toBeGreaterThan(0) // a beacon carries further than a pod's lamp does
    expect(carried(200, 800, 0).level).toBe(0)
    const night = [1000, 5000, 20000, 60000].map((range) => carried(200, range, 1).level)
    expect(night[0]).toBeGreaterThan(night[1])
    expect(night[1]).toBeGreaterThan(night[2])
    expect(night[2]).toBeGreaterThan(0.1)
    expect(night[3]).toBeLessThan(0.05)
    const tanker = whole()
    const s = told()
    const lit = (range: number, dark: number) => {
      tanker.draw(s, 0, 0.01, new THREE.Vector3(range, 0, 0).add(s.position), 0.001, dark)
      return tanker.group.children.filter((o) => (o as THREE.Sprite).isSprite && o.visible).length
    }
    expect(lit(5000, 1)).toBe(2) // both position lights
    expect(lit(60000, 1)).toBe(0)
  })

  it('draws lamps that run into one far off as one, and not as their sum', () => {
    const tanker = whole() // its two lamps stand at one place
    const s = told()
    const drawn = (lost: number) => {
      s.lost = lost
      tanker.draw(s, 0, 0.01, new THREE.Vector3(12000, 0, 0).add(s.position), 0.001, 1)
      return tanker.group.children.filter((o) => (o as THREE.Sprite).isSprite && o.visible).map((o) => (o as THREE.Sprite).material.opacity)
    }
    const [alone] = drawn(1 << PIECES.indexOf('left')) // the wing tip's gone with its wing
    const both = drawn(0)
    expect(both.length).toBe(2)
    expect((both[0] + both[1]) / alone).toBeCloseTo(2 ** 0.3, 3)
  })

  it('has a wing fall with the hose that was out of its pod, and nothing else', () => {
    const tanker = whole()
    const s = told()
    draw(tanker, s)
    const falls = (lost: number) => tanker.fall(lost).map((o) => o.name || 'hose')
    expect([falls(1), falls(2), falls(32 + 128), falls(256)]).toEqual([['left_node', 'hose'], ['right_node'], ['engine_left_node', 'boom_node'], []])
    s.lost = 1
    draw(tanker, s)
    expect(tanker.fall(0)).toEqual([])
    expect(tanker.group.children.filter((o) => o.type === 'Group' && o.name === '' && o.children.length === 2).map((o) => o.visible)).toEqual([false, false]) // neither hose is left hanging
  })

  // The same with a far model, whose boom rides two nodes of the whole one.
  const distant = (stages = { tanker: 40, drogue: 30 }) => {
    const root = airframe()
    const mast = root.getObjectByName('boom_node')!
    mast.name = 'boom_mast'
    mast.position.set(-12, 0, 0)
    const slide = new THREE.Group()
    slide.name = 'boom_tube'
    mast.add(slide)
    const far = new THREE.Group()
    for (const name of ['airframe', 'boom', 'tube', 'drogue']) {
      const part = new THREE.Mesh()
      part.name = name
      far.add(part)
    }
    const boom = { cable: { anchor: [0, 0, 0], fitting: [0, -5, 0], node: 'boom_rider', radius: 0.01 } }
    const joints = { boom_mast: { motion: 'rotate', axis: [0, 0, 1], drive: 'boom.pitch', keys: [[0, 0], [1, 1]] }, boom_tube: { motion: 'slide', axis: [-1, 0, 0], drive: 'boom.extend', keys: [[0, 0], [6, 6]] } }
    const sheds = Object.fromEntries(PIECES.map((piece) => [piece, piece === 'boom' ? 'boom_mast' : `${piece}_node`]))
    const drogue = new THREE.Group()
    drogue.name = 'whole_drogue'
    return new Tanker({ airframe: root, drogue, far, spec: { ...spec, stages: { far: stages.drogue } }, points: { joints, stages: { far: stages.tanker }, points: { ...POINTS.points, boom, sheds, lights: {} } }, flood: { value: 0 } } as unknown as Kit)
  }
  const shown = (tanker: Tanker) => {
    const names: string[] = []
    tanker.group.traverseVisible((o) => {
      if (['body', 'airframe', 'boom', 'tube', 'drogue', 'whole_drogue'].includes(o.name)) names.push(o.name)
    })
    return names
  }

  it('is drawn in full, by its far model, or by neither, as it is told to be', () => {
    const tanker = distant()
    expect(tanker.stages).toBe(true)
    expect(whole().stages).toBe(false)
    const at = [0, 1, 2, 3, 0].map((stage) => {
      tanker.show(stage)
      draw(tanker, told())
      return shown(tanker)
    })
    const near = ['body', 'whole_drogue']
    const far = ['airframe', 'boom', 'tube', 'drogue']
    expect(at).toEqual([near, far, far, [], near]) // its right hose is wound in
    const none = whole()
    none.show(1)
    draw(none, told())
    expect(seen(none, 'body')).toBe(true) // it has no far model to be drawn by
  })

  it('has the far boom stand where the whole one does', () => {
    const tanker = distant()
    tanker.show(1)
    draw(tanker, told())
    for (const [part, rider] of [['boom', 'boom_mast'], ['tube', 'boom_tube']]) {
      const [a, b] = [part, rider].map((name) => tanker.group.getObjectByName(name)!.updateWorldMatrix(true, false) ?? tanker.group.getObjectByName(name)!.matrixWorld.toArray())
      a.forEach((v, k) => expect(v).toBeCloseTo(b[k], 6))
    }
    const mast = tanker.group.getObjectByName('boom_mast')!
    expect(tanker.group.getObjectByName('boom_tube')!.getWorldPosition(new THREE.Vector3()).distanceTo(mast.getWorldPosition(new THREE.Vector3()))).toBeCloseTo(3, 6) // as far out as the core has it
  })

  it('has the far boom in place on the very frame that it is first shown', () => {
    const tanker = distant()
    draw(tanker, told())
    tanker.pair('tanker').show(1)
    tanker.group.updateMatrixWorld()
    for (const [part, rider] of [['boom', 'boom_mast'], ['tube', 'boom_tube']]) {
      const [a, b] = [part, rider].map((name) => tanker.group.getObjectByName(name)!.matrixWorld.toArray())
      a.forEach((v, k) => expect(v).toBeCloseTo(b[k], 6))
    }
  })

  it('comes back in full once it has lost a piece, which its far model has on', () => {
    const tanker = distant()
    tanker.show(1)
    const s = told()
    s.lost = 1 << 2
    draw(tanker, s)
    expect([seen(tanker, 'body'), seen(tanker, 'fin_rider'), shown(tanker).includes('airframe')]).toEqual([true, false, false])
  })

  it('draws a drogue by its far model below the size measured for it, and in full again only past a margin', () => {
    const tanker = distant()
    const s = told()
    const end = () => tanker.group.getObjectByName('whole_drogue')!.getWorldPosition(new THREE.Vector3())
    draw(tanker, s)
    const at = (size: number) => {
      // where an eye has 2.3 m cover so many pixels, each 1 mm at a metre
      tanker.draw(s, 0, 0.01, end().add(new THREE.Vector3(0, 2300 / size, 0)), 0.001, 1)
      return shown(tanker).filter((name) => name.includes('drogue'))
    }
    expect([31, 29, 31, 34, 35].map(at)).toEqual([['whole_drogue'], ['drogue'], ['drogue'], ['drogue'], ['whole_drogue']])
    const never = distant({ tanker: 40, drogue: 0 })
    never.draw(s, 0, 0.01, new THREE.Vector3(1e6, 0, 0), 0.001, 1)
    expect(shown(never)).toContain('whole_drogue') // none measured
  })

  it('wears one set of paints near and far, and goes without a far model that asks for another', async () => {
    const file = (names: Record<string, string>) => {
      const scene = new THREE.Group()
      for (const [name, paint] of Object.entries(names)) {
        const mesh = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshStandardMaterial({ name: paint }))
        mesh.name = name
        scene.add(mesh)
      }
      return scene
    }
    const load = (far: Record<string, string>) => async (url: string) => ({ scene: { near: file({ body: 'paint', pod: 'pods' }), hook: file({ drogue: 'canopy' }), far: file(far) }[url]! }) as never
    const files = { airframe: 'near', drogue: 'hook', far: 'far', points: POINTS, spec: { hose: { radius: 0.03, bands: { first: 1, length: 0.3, pitch: 3 }, stripe: { width: 0.01, roll: 90 } } } as never }
    const paint = (root: THREE.Object3D, name: string) => (root.getObjectByName(name) as THREE.Mesh).material
    const both = await kit(files, load({ airframe: 'paint', drogue: 'canopy' }))
    expect([paint(both.far!, 'airframe') === paint(both.airframe, 'body'), paint(both.far!, 'drogue') === paint(both.drogue, 'drogue')]).toEqual([true, true])
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    const odd = await kit(files, load({ airframe: 'chrome' }))
    expect([odd.far, warn.mock.calls.length]).toEqual([null, 1])
    warn.mockRestore()
    expect((await kit({ ...files, far: undefined }, load({}))).far).toBeNull()
  })

  it('has a stopped engine stand still beside one that turns', () => {
    const tanker = whole()
    const s = told()
    s.lost = 1 << 8
    draw(tanker, s)
    const turn = (name: string) => tanker.group.getObjectByName(name)!.quaternion.angleTo(new THREE.Quaternion())
    expect(turn('fan_left')).toBe(0)
    expect(turn('fan_right')).toBeGreaterThan(0.1)
  })

  it('leaves out the gear folded behind its doors, and nothing else', () => {
    const tree: Record<string, string | null> = { gear_left: null, gear_left_shrink: 'gear_left', gear_left_wheels_fore: 'gear_left_shrink', gear_left_door_leg: 'gear_left', gear_left_door: null, gear_nose: null, gear_nose_wheels: 'gear_nose', gear_nose_door_left: null, flap_inner_left: null }
    const drives: Record<string, string> = { gear_left: 'gear.main', gear_left_shrink: 'gear.main', gear_left_wheels_fore: 'wheel.left', gear_left_door: 'gear.doors', gear_nose: 'gear.nose', gear_nose_wheels: 'wheel.nose', gear_nose_door_left: 'gear.nose', flap_inner_left: 'flap' }
    const airframe = new THREE.Group()
    for (const [name, parent] of Object.entries(tree)) {
      const part = new THREE.Mesh()
      part.name = name
      ;((parent && airframe.getObjectByName(parent)) || airframe).add(part)
    }
    const joints = Object.fromEntries(Object.entries(drives).map(([name, drive]) => [name, { motion: 'rotate', axis: [1, 0, 0], drive, keys: [[0, 0], [1, 1]] }]))
    const boom = { cable: { anchor: [0, 0, 0], fitting: [0, 0, 0], node: '', radius: 0.01 } }
    const kit = { airframe, drogue: new THREE.Group(), points: { joints, points: { ...POINTS.points, boom, sheds: {}, lights: {} } }, flood: { value: 0 } } as unknown as Kit
    const { group } = new Tanker(kit)
    const drawn = (name: string) => {
      for (let o: THREE.Object3D | null = group.getObjectByName(name)!; o; o = o.parent) if (!o.visible) return false
      return true
    }
    expect(Object.keys(tree).filter((name) => !drawn(name)).sort()).toEqual(['gear_left_shrink', 'gear_left_wheels_fore', 'gear_nose', 'gear_nose_wheels'])
  })
})

describe('what stands for a tanker until its models are in', () => {
  it("is the far model's airframe all in one paint, the stocked model left as it was", () => {
    const paint = new THREE.MeshStandardMaterial(), own = new THREE.MeshStandardMaterial()
    const far = new THREE.Group(), body = new THREE.Group(), hull = new THREE.Mesh(new THREE.BufferGeometry(), own), drogue = new THREE.Mesh(new THREE.BufferGeometry(), own)
    body.name = 'airframe'
    drogue.name = 'drogue'
    far.add(body.add(hull), drogue)
    const plain = sketch(far, paint)!
    const drawn: THREE.Mesh[] = []
    plain.traverse((o) => void ((o as THREE.Mesh).isMesh && drawn.push(o as THREE.Mesh)))
    expect(drawn.map((o) => [o.geometry === hull.geometry, o.material === paint])).toEqual([[true, true]])
    expect([hull.material === own, plain.parent, body.parent === far]).toEqual([true, null, true])
    expect(sketch(new THREE.Group(), paint)).toBeNull()
  })
})

describe('the floodlights', () => {
  const lit = (part: 'airframe' | 'drogue', level = { value: 0.5 }) => {
    const material = new THREE.MeshStandardMaterial()
    const plain = material.customProgramCacheKey()
    material.onBeforeCompile = (shader) => {
      shader.uniforms.before = { value: 1 }
    }
    flooded(material, level, part)
    const shader = { uniforms: {} as Record<string, THREE.IUniform>, vertexShader: THREE.ShaderLib.standard.vertexShader, fragmentShader: THREE.ShaderLib.standard.fragmentShader }
    material.onBeforeCompile(shader as never, null as never)
    return { shader, level, key: material.customProgramCacheKey(), plain }
  }
  it('light the airframe by which way it faces and a drogue all over, by one level all its materials share', () => {
    const airframe = lit('airframe')
    const drogue = lit('drogue')
    for (const { shader, level } of [airframe, drogue]) {
      expect([shader.uniforms.flood === level, shader.uniforms.before.value]).toEqual([true, 1]) // what the material did before stands
      expect(shader.fragmentShader).toContain('uniform float flood;')
    }
    const added = (s: string) => /totalEmissiveRadiance \+= .*/.exec(s)?.[0]
    expect(added(airframe.shader.fragmentShader)).toMatch(new RegExp(`flood \\* ${FLOOD.airframe.toFixed(3)} \\* smoothstep\\(.*inverseTransformDirection\\( normal, viewMatrix \\)\\.y`))
    expect(added(drogue.shader.fragmentShader)).toBe(`totalEmissiveRadiance += diffuseColor.rgb * flood * ${FLOOD.drogue.toFixed(3)} * 1.0;`)
  })
  it("follow the flight's own level on a paint an earlier flight had lit, laid on once", () => {
    const material = new THREE.MeshStandardMaterial(), first = { value: 1 }, second = { value: 0 }
    expect(flooded(flooded(material, first, 'airframe'), second, 'airframe')).toBe(material)
    const shader = { uniforms: {} as Record<string, THREE.IUniform>, vertexShader: THREE.ShaderLib.standard.vertexShader, fragmentShader: THREE.ShaderLib.standard.fragmentShader }
    material.onBeforeCompile(shader as never, null as never)
    expect(shader.uniforms.flood).toBe(second)
    expect(shader.fragmentShader.match(/uniform float flood;/g)).toHaveLength(1)
  })
  it('make each part a program of its own, apart from the same paint unlit', () => {
    const keys = [lit('airframe'), lit('drogue')].map((l) => l.key)
    expect(new Set([...keys, lit('airframe').plain]).size).toBe(3)
  })
})

describe('the director lights', () => {
  it('light the middle lamp for no miss, and the end ones for the worst', () => {
    expect([-2, -1, -0.5, 0, 0.5, 1, 2].map(cue)).toEqual([0, 0, 2, 4, 6, 8, 8])
    expect(CUES).toBe(9)
  })
})

describe("the crew's calls", () => {
  const every = calls.flatMap((call) => [0, 1, 2].map((fitting) => ({ call, fitting })))

  it('each have words, and those words a line in the text table', () => {
    expect(calls).toHaveLength(21)
    for (const { call, fitting } of every) {
      const said = phrase(call, fitting, 3000)
      expect(said, call).not.toBeNull()
      expect(new RegExp(`\\n  '?${said!.key.replace(/[{}]/g, '\\$&')}'?: msg`).test(table), said!.key).toBe(true)
    }
    expect(table).toContain("'PROBE BROKEN': msg")
    expect([phrase('silence'), phrase('behind', 3), phrase('')]).toEqual([null, null, null])
  })

  it('give a distance as an operator calls it, and fuel to the hundred in the receiver’s own unit', () => {
    const feet = (metres: number) => phrase('forward', 2, metres)!.values!.feet
    expect([0.6, 1.5, 3.2, 7, 12, 35].map(feet)).toEqual([2, 5, 10, 25, 40, 100])
    expect(phrase('echelon', 0, 3810)!.values).toEqual({ fuel: 8400 })
    expect(phrase('echelon', 0, 3810, 'kg')!.values).toEqual({ fuel: 3800 })
  })

  it('are said in recordings there are, a figure in two that run on as one', () => {
    const wanted = new Set<string>()
    for (const { call, fitting } of every) for (let amount = 0.6; amount < 14000; amount *= 1.07) for (const name of [...spoken(call, fitting, amount), ...spoken(call, fitting, amount, 'kg')]) wanted.add(name)
    for (const name of wanted) expect(existsSync(at(`../assets/voice/tanker/${name}.mp3`)), name).toBe(true)
    expect(spoken('behind', 1)).toEqual(['cleared-astern-right-hose'])
    expect(spoken('forward', 2, 7)).toEqual(['forward-25'])
    expect(spoken('back', 2, 35)).toEqual(['back-100'])
    expect(spoken('echelon', 0, 3810)).toEqual(['move-to-the-right-wing', '8-thousand', '400-pounds-passed'])
    expect(spoken('echelon', 0, 9752)).toEqual(['move-to-the-right-wing', '21-thousand', '500-pounds-passed'])
    expect(spoken('echelon', 0, 3810, 'kg')).toEqual(['move-to-the-right-wing', '3-thousand', '800-kilograms-passed'])
    expect(spoken('echelon', 0, 4000, 'kg')).toEqual(['move-to-the-right-wing', '4-thousand', 'kilograms-passed'])
    expect(spoken('echelon', 0, 300, 'kg')).toEqual(['move-to-the-right-wing', '300-kilograms-passed'])
    expect(spoken('echelon', 0, 0)).toEqual(['move-to-the-right-wing'])
    expect(spoken('going')).toEqual(['we-are-hit-leaving-station'])
    expect(spoken('silence')).toEqual([])
  })

  it('take their turn on the radio: a direction is dropped late, a breakaway waits for nothing', () => {
    expect(['forward', 'left', 'steady', 'clear', 'echelon', 'breakaway'].map(pressing)).toEqual([0, 0, 0, 1, 1, 2])
  })
})
