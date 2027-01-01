// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { closeSync, existsSync, openSync, readFileSync, readSync, readdirSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'

import points from '../assets/fa18c.json'
import { type Timeline, advance, settled } from './gear'
import { type Joint, bays, pose, rig, roll, schedule, stand, stow } from './joints'

const close = (a: number, b: number) => expect(a).toBeCloseTo(b, 6)

describe('schedule', () => {
  const keys = [
    [0, 0],
    [0.5, 1],
    [1, 4],
  ]
  it('reads piecewise linearly between keys', () => {
    close(schedule(keys, 0.25), 0.5)
    close(schedule(keys, 0.75), 2.5)
    close(schedule(keys, 0.5), 1)
  })
  it('holds at the ends', () => {
    close(schedule(keys, -3), 0)
    close(schedule(keys, 9), 4)
  })
  it('reads the column asked for', () => {
    const bend = [
      [-3, -0.3, -0.03],
      [7.5, 0.75, 0.075],
    ]
    close(schedule(bend, 1, 1), 0.1)
    close(schedule(bend, 1, 2), 0.01)
  })
  it('holds the first key for no input', () => {
    close(schedule(keys, NaN), 0)
  })
})

describe('roll', () => {
  it('wraps a turning angle into one turn', () => {
    close(roll(0.5), 0.5)
    close(roll(Math.PI * 2 + 0.5), 0.5)
    close(roll(-Math.PI * 2 - 0.5), -0.5)
    close(roll(Math.PI * 7), -Math.PI)
    expect(roll(Math.PI * 40 + 0.25)).toBeGreaterThanOrEqual(-Math.PI)
    expect(roll(Math.PI * 40 + 0.25)).toBeLessThan(Math.PI)
  })
})

// scene builds a small rig: a hinge with a child, a slide, a shown part, a bend
// and a mesh with a shape key, each at the place the contract puts its origin.
function scene() {
  const root = new THREE.Group()
  const hinge = new THREE.Group()
  hinge.name = 'flap'
  hinge.position.set(1, 0, 0)
  const tip = new THREE.Group()
  tip.name = 'tip'
  tip.position.set(0, 0, 1)
  hinge.add(tip)
  const slide = new THREE.Group()
  slide.name = 'oleo'
  const shown = new THREE.Group()
  shown.name = 'brace'
  const bend = new THREE.Group()
  bend.name = 'flex'
  bend.position.set(0, 0, 2)
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute([0, 0, 0, 1, 0, 0, 0, 1, 0], 3))
  geometry.morphAttributes.position = [new THREE.Float32BufferAttribute([0, 0, 0, 0, 0.1, 0, 0, 0, 0], 3)]
  const skin = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial())
  skin.name = 'skin'
  skin.updateMorphTargets()
  skin.morphTargetDictionary = { flex: 0 }
  root.add(hinge, slide, shown, bend, skin)
  return root
}

const joints: Record<string, Joint> = {
  flap: { motion: 'rotate', axis: [1, 0, 0], drive: 'flaperon', keys: [[-1, -1], [1, 1]] },
  oleo: { motion: 'slide', axis: [0, 2, 0], drive: 'oleo', keys: [[0, 0], [1, 0.5]] },
  brace: { motion: 'show', drive: 'gear', keys: [[0, 0], [1, 1]] },
  flex: { motion: 'bend', axis: [1, 0, 0], direction: [0, 1, 0], drive: 'load', keys: [[0, 0, 0], [1, 0.1, 0.02]] },
  skin: { motion: 'morph', morphs: { flex: { drive: 'load', keys: [[0, 0], [1, 1]] } } },
  missing: { motion: 'rotate', axis: [0, 1, 0], drive: 'rudder', keys: [[-1, -1], [1, 1]] },
}

describe('rig and pose', () => {
  it('finds each joint on the scene and leaves out what it lacks', () => {
    const posed = rig(scene(), joints)
    expect(posed.map((p) => p.name).sort()).toEqual(['brace', 'flap', 'flex', 'oleo', 'skin'])
    expect(posed.find((p) => p.name === 'skin')!.morphs).toHaveLength(1)
  })
  it('turns, slides, shows, bends and weights each joint by its keys', () => {
    const root = scene()
    const posed = rig(root, joints)
    const values: Record<string, number> = { flaperon: 0.3, oleo: 0.5, gear: 1, load: 0.5 }
    pose(posed, (drive) => values[drive])
    root.updateMatrixWorld(true)
    const tip = root.getObjectByName('tip')!.getWorldPosition(new THREE.Vector3())
    close(tip.x, 1)
    close(tip.y, -Math.sin(0.3))   // a turn about x carries the child's +z toward -y
    close(tip.z, Math.cos(0.3))
    const oleo = root.getObjectByName('oleo')!
    close(oleo.position.y, 0.25)   // half the travel, along the unit axis however it was written
    expect(root.getObjectByName('brace')!.visible).toBe(true)
    const flex = root.getObjectByName('flex')!
    close(new THREE.Euler().setFromQuaternion(flex.quaternion).x, 0.05)
    close(flex.position.y, 0.01)
    close(flex.position.z, 2)   // the slide starts from the joint's rest, not the origin
    close((root.getObjectByName('skin') as THREE.Mesh).morphTargetInfluences![0], 0.5)
  })
  it('poses from the rest every time rather than stacking', () => {
    const root = scene()
    const posed = rig(root, joints)
    for (let i = 0; i < 5; i++) pose(posed, (drive) => (drive === 'flaperon' ? 0.2 : undefined))
    close(new THREE.Euler().setFromQuaternion(root.getObjectByName('flap')!.quaternion).x, 0.2)
  })
  it('holds a joint whose drive has no value', () => {
    const root = scene()
    const posed = rig(root, joints)
    pose(posed, (drive) => (drive === 'oleo' ? 1 : undefined))
    pose(posed, () => undefined)
    close(root.getObjectByName('oleo')!.position.y, 0.5)
    expect(root.getObjectByName('brace')!.visible).toBe(true)
  })
  it('hides a shown part below half its keys', () => {
    const root = scene()
    const posed = rig(root, joints)
    pose(posed, (drive) => (drive === 'gear' ? 0.2 : undefined))
    expect(root.getObjectByName('brace')!.visible).toBe(false)
  })
  // A skinned mesh draws a bone's vertices whatever the bone's visible says (the cockpit's flags and stowed parts, #335)
  it('scales a joint along the axes its axis marks, and no other', () => {
    const scene = new THREE.Group()
    const door = new THREE.Object3D()
    door.name = 'door'
    scene.add(door)
    const posed = rig(scene, { door: { motion: 'scale', axis: [0, 1, 0], drive: 'opened', keys: [[0, 1], [1, 0.06]] } })
    pose(posed, () => 1)
    expect(door.scale.toArray()).toEqual([1, 0.06, 1])
    pose(posed, () => 0)
    expect(door.scale.toArray()).toEqual([1, 1, 1])
  })
  it('collapses a shown bone to its head instead, and opens it again', () => {
    const root = new THREE.Group(), bone = new THREE.Bone()
    bone.name = 'flag'
    root.add(bone)
    const posed = rig(root, { flag: { motion: 'show', drive: 'flag', keys: [[0, 0], [1, 1]] } })
    pose(posed, () => 0)
    expect([bone.visible, bone.scale.x, bone.scale.y, bone.scale.z].map((v) => +v)).toEqual([1, 1e-4, 1e-4, 1e-4])
    pose(posed, () => 1)
    expect(bone.scale.toArray()).toEqual([1, 1, 1])
  })
})

// A bay's parts are drawn only while its doors stand open (bays, stow).
describe('an aircraft standing still', () => {
  const shown = (drive: string, keys: number[][]) => ({ motion: 'show', drive, keys }) as unknown as Joint
  it('wears its blades and not their disc, no holdback, and leaves what its stores show and what turns as they were', () => {
    const parts: Record<string, Joint> = {
      blades: shown('propeller.speed', [[0, 1], [31.9, 1], [32, 0]]),
      disc: shown('propeller.speed', [[0, 0], [31.9, 0], [32, 1]]),
      holdback: shown('holdback', [[0, 0], [1, 1]]),
      pylon: shown('stores', [[0, 0], [1, 1]]),
      door: { motion: 'rotate', axis: [1, 0, 0], drive: 'gear', keys: [[0, 1], [1, 0]] } as unknown as Joint,
    }
    const root = new THREE.Group()
    for (const name of Object.keys(parts)) root.add(Object.assign(new THREE.Mesh(), { name }))
    stand(rig(root, parts))
    expect(root.children.filter((part) => part.visible).map((part) => part.name)).toEqual(['blades', 'pylon', 'door'])
    expect(root.getObjectByName('door')!.quaternion.w).toBe(1)
  })
  it("leaves off each model's own disc, holdback and reflectors, and keeps its blades and covers", () => {
    const folder = fileURLToPath(new URL('../assets/', import.meta.url))
    const off: Record<string, string[]> = { h125: ['rotor_main_disc', 'rotor_tail_disc'], sr22: ['propeller_disc'], sr22t: ['propeller_disc'], j15t: ['holdback'], f35a: ['reflectors'], f35b: ['reflectors'], f35c: ['reflectors'] }
    const on = /^(rotor_(main|tail)_blades|propeller_blades|parachute_cover|strap_cover_(left|right))$/
    for (const [kind, hidden] of Object.entries(off)) {
      const file = [kind, `${kind}-new`].map((name) => `${folder}${name}.json`).find((path) => existsSync(path))
      if (!file) continue
      const { joints: own } = JSON.parse(readFileSync(file, 'utf8')) as { joints: Record<string, Joint> }
      const root = new THREE.Group()
      for (const name of Object.keys(own)) root.add(Object.assign(new THREE.Mesh(), { name }))
      stand(rig(root, own))
      expect(root.children.filter((part) => !part.visible).map((part) => part.name).sort(), kind).toEqual(hidden)
      expect(root.children.filter((part) => on.test(part.name)).every((part) => part.visible), kind).toBe(true)
    }
  })
})

describe('what doors shut away', () => {
  const all = (points as unknown as { joints: Record<string, Joint> }).joints
  const folder = fileURLToPath(new URL('../assets/', import.meta.url))
  // a jet's own nodes, from the model the game draws: names and places in the tree, no meshes
  const jet = (name = 'fa18c') => {
    const file = openSync(`${folder}${name}.glb`, 'r'), head = Buffer.alloc(20)
    readSync(file, head, 0, 20, 0)
    const text = Buffer.alloc(head.readUInt32LE(12))
    readSync(file, text, 0, text.length, 20)
    closeSync(file)
    const { nodes } = JSON.parse(text.toString('utf8')) as { nodes: { name: string; mesh?: number; children?: number[] }[] }
    const made = nodes.map((n) => { const o = new THREE.Object3D(); o.name = n.name; o.userData.drawn = n.mesh !== undefined; return o })
    const root = new THREE.Group()
    nodes.forEach((n, i) => { for (const c of n.children || []) made[i].add(made[c]) })
    for (const o of made) if (!o.parent) root.add(o)
    return root
  }
  // the parts drawn: those with a mesh whose every ancestor shows
  const drawn = (root: THREE.Object3D) => { const out: string[] = []; root.traverseVisible((o) => { if (o.userData.drawn) out.push(o.name) }); return out }
  it('leaves the stowed gear and its wells undrawn while the doors are shut, and the doors and everything else drawn', () => {
    const root = jet(), posed = rig(root, all), list = bays(root, posed)
    const whole = drawn(root)
    stow(list, () => 0)
    const shut = drawn(root), gone = whole.filter((n) => !shut.includes(n))
    expect(gone.length).toBeGreaterThan(30)
    for (const n of gone) expect(n).toMatch(/^(gear_(left|right|nose)_|well|launch_bar|lamp_gear_nose|lamp_approach_|speedbrake_(actuator|hose))/)
    expect(gone.filter((n) => /door/.test(n))).toEqual([])   // the drag brace's own, the strip that closes the nose well's front, among those drawn
    if (whole.includes('gear_nose_door_brace')) expect(shut).toContain('gear_nose_door_brace')
    expect(shut).toContain('gear_nose_brace')   // which holds it, and draws it in the packed file
    if (whole.includes('well_probe')) expect(shut).toContain('well_probe')   // the packed file draws it with the airframe
    for (const n of shut) expect(n).not.toMatch(/^(gear_(left|right)_|gear_nose_(strut|wheel|oleo|brace_rod)|well_(nose|main|speedbrake))/)
    stow(list, () => 1)
    expect(drawn(root)).toEqual(whole)
  })
  it('shows a bay as soon as its doors stir, by their own drive, and holds it where the drive has no value', () => {
    const root = jet(), list = bays(root, rig(root, all)), strut = root.getObjectByName('gear_left_strut')!, lamp = root.getObjectByName('speedbrake_actuator')!
    stow(list, () => 0)
    expect([strut.visible, lamp.visible]).toEqual([false, false])
    stow(list, (drive) => (drive === 'gear.doors' ? 0.001 : drive === 'speedbrake' ? 0 : undefined))
    expect([strut.visible, lamp.visible]).toEqual([true, false])
    stow(list, () => undefined)
    expect([strut.visible, lamp.visible]).toEqual([true, false])
  })
  it('hides a chain of joints from its first, once', () => {
    const root = jet(), gear = bays(root, rig(root, all)).find((b) => b.drive === 'gear.doors')!
    for (const part of gear.parts) for (let above = part.parent; above; above = above.parent) expect(gear.parts, part.name).not.toContain(above)
    expect(gear.parts.some((p) => p.name.startsWith('well'))).toBe(true)
  })
  // every jet with a model and a points file here whose gear stows, in the game yet or not
  type Points = { joints?: Record<string, Joint>; motion?: { gear?: { up: Timeline['up']; down: Timeline['down'] } } }
  const jets = readdirSync(folder).filter((f) => f.endsWith('.json') && existsSync(`${folder}${f.slice(0, -5)}.glb`))
    .map((f) => ({ name: f.slice(0, -5), points: JSON.parse(readFileSync(folder + f, 'utf8')) as Points }))
    .filter(({ points }) => Object.values(points.joints ?? {}).some((j) => j.drive === 'gear.main'))
  it("draws every jet's doors with its gear up, whichever drive swings them, and not its legs", () => {
    expect(jets.map((j) => j.name)).toContain('fa18c')
    for (const { name, points } of jets) {
      const root = jet(name), list = bays(root, rig(root, points.joints!)), whole = drawn(root)
      stow(list, () => 0)
      const shut = drawn(root), gone = whole.filter((n) => !shut.includes(n))
      expect(gone.filter((n) => /door/.test(n)), name).toEqual([])
      expect(gone.length, name).toBeGreaterThan(0)
    }
  })
  it("draws every jet's gear until its doors are shut and its legs home, whichever is last, and the F/A-18C's just as long as its doors stand open", () => {
    for (const { name, points } of jets) {
      const line = points.motion?.gear as Timeline | undefined
      if (!line) continue
      const root = jet(name), gear = bays(root, rig(root, points.joints!)).find((b) => b.drive === 'gear.doors')!
      const state = settled(line, 1), value = (drive: string) => (drive.startsWith('gear.') ? state[drive.slice(5)] : undefined)
      const seen = new Set<boolean>()
      // up, down, and both ways turned back part way
      for (const [down, steps] of [[false, 120], [true, 120], [false, 40], [true, 30], [false, 120], [true, 25], [false, 120]] as const)
        for (let i = 0; i < steps; i++) {
          advance(line, state, down, 0.01, 1)
          stow([gear], value)
          const home = state.doors === 0 && state.nose === 0 && state.main === 0
          expect(gear.parts.map((p) => p.visible).every((v) => v === !home), `${name} ${JSON.stringify(state)}`).toBe(true)
          if (name === 'fa18c') expect(gear.parts[0].visible).toBe(state.doors > 0)
          seen.add(home)
        }
      expect(seen.size, name).toBe(2)
    }
  })
  it("leaves drawn a door on a leg's drive, and a leg that carries one", () => {
    const root = new THREE.Group()
    const part = (name: string, above: THREE.Object3D = root) => { const o = new THREE.Group(); o.name = name; above.add(o); return o }
    const strut = part('gear_left_strut'), door = part('gear_left_door_outer'), carrier = part('gear_right_strut'), wheel = part('gear_right_wheel', carrier), indoor = part('gear_right_indoor')
    part('leg_door', carrier)
    const turn: Joint = { motion: 'rotate', axis: [1, 0, 0], drive: 'gear.main', keys: [[0, 0], [1, 1]] } as unknown as Joint
    const joints = Object.fromEntries([strut, door, carrier, wheel, indoor].map((o) => [o.name, turn]))
    stow(bays(root, rig(root, joints)), () => 0)
    expect([strut, door, carrier, wheel, indoor].map((o) => o.visible)).toEqual([false, true, true, false, false])
  })
  it('finds nothing where a model has none of it', () => {
    expect(bays(scene(), rig(scene(), joints)).flatMap((b) => b.parts)).toEqual([])
  })
  it("finds the bays a model's points file names, and leaves out what they hold while their doors are shut", () => {
    const root = new THREE.Group(), wall = new THREE.Group(), held = new THREE.Group(), launcher = new THREE.Group()
    wall.name = 'bay_left_well'
    held.name = 'stowed_inner_left'
    launcher.visible = false   // nothing hung on it
    held.add(launcher)
    root.add(wall, held)
    const list = bays(root, [], { 'bay.left': { drives: [], doors: [], parts: ['bay_left_well', 'stowed_inner_left'] } })
    stow(list, () => 0)
    expect([wall.visible, held.visible]).toEqual([false, false])
    stow(list, (drive) => (drive === 'bay.left' ? 0.01 : 0))
    expect([wall.visible, held.visible, launcher.visible]).toEqual([true, true, false])
  })
})

// The points file is the build's (tools/fa18c/build.py), copied beside the
// model: every joint it names must be posable as the contract says.
describe('fa18c.json', () => {
  const all = (points as unknown as { joints: Record<string, Joint> }).joints
  it('gives every joint a motion the engine poses, and keys or morphs to pose it by', () => {
    for (const [name, joint] of Object.entries(all)) {
      expect(['rotate', 'slide', 'show', 'bend', 'morph'], name).toContain(joint.motion)
      if (joint.motion === 'morph') expect(Object.keys(joint.morphs || {}).length, name).toBeGreaterThan(0)
      else expect(joint.keys && joint.drive, name).toBeTruthy()
      if (joint.motion === 'rotate' || joint.motion === 'slide' || joint.motion === 'bend') expect(joint.axis, name).toHaveLength(3)
    }
  })
  it('lets the nosewheel steer 75 deg and the wheels roll half a turn either way', () => {
    for (const name of ['gear_nose_steering', 'gear_nose_wheel', 'gear_left_wheel', 'gear_right_wheel']) {
      const keys = all[name].keys!
      expect(keys[keys.length - 1][0], name).toBeGreaterThanOrEqual(Math.PI - 1e-6)
      expect(keys[0][0], name).toBeLessThanOrEqual(-Math.PI + 1e-6)
    }
  })
  // Every drive the points file names is one the engine computes: a joint on a
  // drive exterior_pose does not know would hold its rest for ever.
  it('names only drives the engine poses', () => {
    const engine = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
    const body = engine.slice(engine.indexOf('function exterior_pose('), engine.indexOf('// shift_node moves a node'))
    const drives = new Set<string>()
    for (const joint of Object.values(all)) {
      if (joint.drive) drives.add(joint.drive)
      for (const morph of Object.values(joint.morphs || {})) drives.add(morph.drive)
    }
    const braces = 'if(drive.startsWith("braces."))' // one case for every pylon's sway braces
    for (const drive of drives) expect(body, drive).toContain(drive.startsWith('braces.') ? braces : `case "${drive}":`)
  })
})

// The engine's side (engine.ts, claude/plans/air-fa18c.md step 4): our model on
// every jet and in every external view, the old one on the pilot's jet in first
// person, and the joints driven from the jet's state. AIR_ENGINE_SOURCE points a negative control at a scratch copy of engine.ts.
const engine = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
function lift(name: string): string {
  const start = engine.indexOf(`function ${name}(`)
  if (start < 0) throw new Error(`${name} not found in engine.ts`)
  const rest = engine.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  return end ? rest.slice(0, end.index + 1) : rest
}

describe('the airframe each view draws', () => {
  // our model's airframe: a part, a painted part, the simple cockpit and pilot (simple), and the canopy's glass (a pane, model.ts)
  const jet = (player: boolean) => {
    const node = (material?: object, simple = false) => ({ visible: true, userData: { simple }, material })
    return { userData: { player, exterior: { object: node(), airframe: [node(), node([{ name: 'paint', userData: {} }]), node({ name: 'pilot', userData: {} }, true), node({ name: 'glass', userData: { pane: true } })] },
      pitnew: [{ visible: false }] } }
  }
  const run = new Function(`const cfg={ view:"chase" }, seat_lamps=()=>{};
    ${lift('airframe_show')}
    ${lift('airframe_seen')}
    return (g,view,force)=>{ cfg.view=view; airframe_show(g,force); const u=g.userData; return { ours:u.exterior.object.visible, frame:u.exterior.airframe.map((o)=>o.visible), pit:u.pitnew[0].visible }; };`)() as (
    g: ReturnType<typeof jet>, view: string, force?: boolean) => { ours: boolean; frame: boolean[]; pit: boolean }
  it('draws our whole model outside, and in first person on the pilot\'s jet the detailed cockpit in place of the simple one and the pilot, through no glass', () => {
    const g = jet(true)
    expect(run(g, 'chase', true)).toEqual({ ours: true, frame: [true, true, true, true], pit: false })
    expect(run(g, 'cockpit')).toEqual({ ours: true, frame: [true, true, false, false], pit: true })
    expect(run(g, 'hud')).toEqual({ ours: true, frame: [true, true, true, true], pit: false })
  })
  it('redraws only when the view crosses into or out of the cockpit, or is made to', () => {
    const g = jet(true)
    run(g, 'chase', true)
    g.userData.exterior.airframe[2].visible = false
    expect(run(g, 'flypast').frame[2]).toBe(false)   // outside to outside: left as it is
    expect(run(g, 'flypast', true).frame[2]).toBe(true)
  })
  it('never touches another jet\'s meshes, and leaves its model to the distance stages', () => {
    const g = jet(false)
    g.userData.exterior.object.visible = false   // a distant stage has it hidden
    g.userData.exterior.airframe[3].visible = true
    expect(run(g, 'cockpit', true)).toEqual({ ours: false, frame: [true, true, true, true], pit: false })
  })
})

// exterior_pose poses the joints and then leaves each shut bay undrawn, after
// airframe_show, which shows every part of the pilot's airframe as his view
// crosses into or out of the cockpit.
describe('the bays as the engine poses a jet', () => {
  const part = () => ({ visible: true })
  const posing = () => {
    const gear = part(), brake = part()
    const x = { joints: [], legs: [], bays: [{ drive: 'gear.doors', drives: ['gear.nose', 'gear.main'], parts: [gear] }, { drive: 'speedbrake', drives: [], parts: [brake] }] }
    const g = { userData: { player: true, exterior: x } }
    const run = new Function('THREE', 'airframe_show', 'joints_pose', 'joints_stow', 'gear_settled', 'gear_advance', 'ground_height',
      `const D2R=Math.PI/180, MOTION={ toe:0, gear:{} }, HOOK_DECK_CAP=1, GEAR_RATE=0.2, PACE=1, ownship={}, burners=()=>[0], exterior_load_factor=()=>0, oleo=()=>0, flatten=()=>0;
      const _pose={}, _exterior_wheel=null, _exterior_contact=null, pit_module=null;
      const exterior_value=(drive)=>drive==="gear.doors"?_pose.st.mechanisms.doors:drive==="speedbrake"?_pose.st.speedbrake:undefined;
      ${lift('exterior_pose')}
      return exterior_pose;`)(THREE, (jet: typeof g) => { for (const b of jet.userData.exterior.bays) for (const p of b.parts) p.visible = true }, () => {}, stow,
      (_line: unknown, down: number) => ({ doors: down, nose: down, main: down }), () => {}, () => -1e9) as (st: object, g: object, dt: number) => void
    return { gear, brake, run: (st: object) => { run({ pos: new THREE.Vector3(), ...st }, g, 1 / 60); return [gear.visible, brake.visible] } }
  }
  it('draws the gear while it is down, the speedbrake\'s well while it is out, and neither shut away', () => {
    const { run } = posing()
    expect(run({ gear: 1, speedbrake: 0 })).toEqual([false, false])   // the engine's gear value: 1 up
    expect(run({ gear: 0, speedbrake: 0 })).toEqual([true, false])
    expect(run({ gear: 1, speedbrake: 0.2 })).toEqual([false, true])
  })
  it("finds them in each jet's own exterior, as it is hung", () => {
    const hung = lift('apply_model_to'), found = hung.indexOf('g.userData.exterior.bays=joints_bays(e,g.userData.exterior.joints,x.points.bays);')
    expect(found).toBeGreaterThan(hung.indexOf('joints:joints_rig(e,x.joints)'))   // once its joints are rigged
  })
})

// The hook on a caught wire (engine.ts hook_swing): the shank trails the pull of
// the pendant's two legs, positive with the claw to starboard (the build's
// hook_swing sense), and holds within its travel (points file motion.swing).
// Every jet's hook reads its own axes: another player's as well as the pilot's.
describe('the hook on a wire', () => {
  const swing = (fwd: number[], right: number[], travel = 20) => {
    const run = new Function('THREE', 'carrier_rig', 'MOTION', 'D2R', '_swing_q', '_swing_fwd', '_swing_right', `${lift('hook_swing')}\nreturn hook_swing`)(
      THREE, { getWorldQuaternion: (q: THREE.Quaternion) => q.identity() },
      { swing: travel }, Math.PI / 180, new THREE.Quaternion(), new THREE.Vector3(), new THREE.Vector3()
    ) as (st: unknown, ax: number, az: number, bx: number, bz: number) => number
    const st = { fwd: new THREE.Vector3(...fwd), right: new THREE.Vector3(...right) }
    return (ax: number, az: number, bx: number, bz: number) => run(st, ax, az, bx, bz)
  }
  const along = swing([1, 0, 0], [0, 0, 1])
  it('trails straight aft from a jet on the pendant\'s middle', () => {
    close(along(-30, -15, -30, 15), 0)
  })
  it('swings toward the middle from a jet off to one side', () => {
    // 5 m to starboard, 30 m past the sheaves: the port leg's longer pull
    // leans the bisector to port
    const a = Math.hypot(30, 20), b = Math.hypot(30, 10)
    close(along(-30, -20, -30, 10), -Math.atan2(20 / a - 10 / b, 30 / a + 30 / b))
    expect(along(-30, -10, -30, 20)).toBeGreaterThan(0)
  })
  it('reads the pull in the jet\'s own axes, turned on the deck', () => {
    const c = Math.cos(0.3), s = Math.sin(0.3)
    const turned = swing([c, 0, s], [-s, 0, c])
    const a = [-30 * c + 15 * s, -30 * s - 15 * c], b = [-30 * c - 15 * s, -30 * s + 15 * c]
    close(turned(a[0], a[1], b[0], b[1]), 0)
  })
  it('holds within its travel, and centres with the pull ahead of it', () => {
    close(along(-3, -40, -3, 1), -20 * Math.PI / 180)
    close(along(30, -15, 30, 15), 0)
  })
})

// The wire each jet's hook holds (engine.ts wire_holders): the pilot's own from
// his core while trapped, every other jet's from its pose record, each counted
// from 1. The first claim on a wire wins, the pilot's own first.
describe('the jets holding the wires', () => {
  const ownship = { trapped: true, wire: 2 }
  const holders = new Function('ownship', `${lift('wire_holders')}\nreturn wire_holders`)(ownship) as (jets: unknown[], count: number) => unknown[]
  it('gives each wire the jet whose hook holds it', () => {
    const other = { wire: 3 }, free = { wire: 0 }
    expect(holders([ownship, free, other], 3)).toEqual([null, ownship, other])
  })
  it('leaves the pilot\'s own last wire once he is off it', () => {
    const own = { trapped: false, wire: 2 }
    const run = new Function('ownship', `${lift('wire_holders')}\nreturn wire_holders`)(own) as (jets: unknown[], count: number) => unknown[]
    expect(run([own], 3)).toEqual([null, null, null])
  })
  it('keeps the first claim on a wire, and ignores a wire the ship lacks', () => {
    const late = { wire: 2 }, beyond = { wire: 4 }
    expect(holders([ownship, late, beyond], 3)).toEqual([null, ownship, null])
  })
})

// Every caught wire drawn (engine.ts update_wire_drag): each wire a hook holds,
// the pilot's own or another player's, is dragged into a V under that jet's
// claw and his hook's pull taken from it; a free wire stays straight, every
// other jet's pull falls to centre, and a jet not drawn has its hook centred.
describe('the wires the hooks hold', () => {
  const D2R = Math.PI / 180
  const mesh = () => new THREE.Object3D()
  type Jet = { pos: THREE.Vector3; fwd: THREE.Vector3; right: THREE.Vector3; group: { visible: boolean; updateMatrixWorld(): void }; pull?: number; swing?: number; wire?: number; trapped?: boolean }
  const jet = (x: number, z: number, extra: Partial<Jet> = {}): Jet => ({
    pos: new THREE.Vector3(x, 0, z), fwd: new THREE.Vector3(1, 0, 0), right: new THREE.Vector3(0, 0, 1),
    group: { visible: true, updateMatrixWorld() {} }, ...extra,
  })
  // frame: the rig's frame against the frame flown (both decks at 0 unless given); claw: each jet's claw, or null before its model resolves
  type Frame = { flown: number; ship: number; shift: THREE.Vector3 }
  const level: Frame = { flown: 0, ship: 0, shift: new THREE.Vector3() }
  const aft = (st: { pos: THREE.Vector3 }, out: THREE.Vector3): THREE.Vector3 | null => out.set(st.pos.x - 6, st.pos.y, st.pos.z)   // the claw 6 m aft of each jet
  const run = (ownship: Jet, remotes: Map<number, Jet>, lost = false, frame = level, claw = aft) => {
    const wires = [0, 1, 2].map((i) => ({ ax: -10 * i, az: -15, bx: -10 * i, bz: 15, mesh: { visible: true }, vsegs: [mesh(), mesh()] }))
    const carrier = { wires, dy: frame.flown, chart: { dy: frame.ship } }
    const update = new Function('THREE', 'ownship', 'remotes', 'carrier_ols', 'claw_world', 'rig_local', '_wireApex', 'carrier_rig', 'MOTION', 'D2R', '_swing_q', '_swing_fwd', '_swing_right', 'lost',
      `${lift('seg_between')}\n${lift('wire_holders')}\n${lift('hook_swing')}\nconst hand={}, ships_each=(f)=>f(hand), ship_under=()=>hand;   // every jet over the one ship\n${lift('wires_draw')}\n${lift('update_wire_drag')}\nreturn update_wire_drag`)(
      THREE, ownship, remotes, carrier, claw,
      (v: THREE.Vector3) => v.add(frame.shift), new THREE.Vector3(), { getWorldQuaternion: (q: THREE.Quaternion) => q.identity() },
      { swing: 20 }, D2R, new THREE.Quaternion(), new THREE.Vector3(), new THREE.Vector3(), () => lost
    ) as () => void
    update()
    return wires
  }
  it('drags each held wire into a V under the jet holding it, and leaves a free one straight', () => {
    const own = jet(30, 0, { trapped: true, wire: 1 })
    const other = jet(40, 4, { wire: 3 })
    const wires = run(own, new Map([[5, other]]))
    expect(wires.map((w) => w.mesh.visible)).toEqual([false, true, false])
    expect(wires.map((w) => w.vsegs[0].visible && w.vsegs[1].visible)).toEqual([true, false, true])
    // the V's apex lies under each holder's claw: the legs meet there
    expect(wires[2].vsegs[0].position.x).toBeCloseTo((-20 + 34) / 2, 6)
  })
  // On the curved earth the ship's deck stands 1.29 m higher in her rig's frame than in the frame flown (the
  // curve between the frame's anchor and her, measured on a trap), and the rig is moved 3 m along x besides.
  const curved: Frame = { flown: 16.98, ship: 18.27, shift: new THREE.Vector3(3, 1.29, 0) }
  it('hangs the V on the ship\'s deck in her own frame, where the frame flown stands apart from it', () => {
    const own = jet(30, 0, { trapped: true, wire: 1 })
    own.pos.y = 17.5   // the claw half a metre over the deck in the frame flown
    const [held] = run(own, new Map(), false, curved)
    expect(held.vsegs[0].position.y).toBeCloseTo(18.79, 6)   // half a metre over her deck in hers
    expect(held.vsegs[1].position.y).toBeCloseTo(18.79, 6)
    expect(held.vsegs[0].position.x).toBeCloseTo((0 + 24 + 3) / 2, 6)   // and its place carried into her frame
    const low = jet(30, 0, { trapped: true, wire: 1 })
    low.pos.y = 16.9   // the mesh's tip dipping below the deck
    expect(run(low, new Map(), false, curved)[0].vsegs[0].position.y).toBeCloseTo(18.32, 6)   // rides on top of hers
  })
  it('hangs the V half a metre over her deck before the jet\'s model resolves', () => {
    const own = jet(30, 0, { trapped: true, wire: 1 })
    own.pos.y = 19
    const [held] = run(own, new Map(), false, curved, () => null)
    expect(held.vsegs[0].position.y).toBeCloseTo(18.77, 6)
    expect(held.vsegs[0].position.x).toBeCloseTo((0 + 23.5 + 3) / 2, 6)   // 6.5 m aft of the jet, in her frame
  })
  it('swings each holder\'s hook to its own wire\'s pull and centres every other jet', () => {
    const own = jet(30, 0, { trapped: true, wire: 1 })
    const other = jet(40, 4, { wire: 3 })   // 4 m to starboard of the pendant's middle
    const idle = jet(50, 0, { wire: 0, pull: 0.3 })
    run(own, new Map([[5, other], [6, idle]]))
    expect(own.pull).toBeCloseTo(0, 6)   // on the middle: straight aft
    expect(other.pull!).toBeLessThan(0)   // the port leg's longer pull leans it to port
    expect(idle.pull).toBe(0)
  })
  it('lets go of the pilot\'s wire once his jet is lost, so it is not drawn out to where the jet is put away', () => {
    const own = jet(30, 0, { trapped: true, wire: 1, pull: 0.3 })
    const other = jet(40, 4, { wire: 3 })
    const wires = run(own, new Map([[5, other]]), true)
    expect(wires.map((w) => w.mesh.visible)).toEqual([true, true, false])
    expect(own.pull).toBe(0)
  })
  it('centres the hook of a jet not drawn, and gives it no wire', () => {
    const own = jet(30, 0, { trapped: false, wire: 0 })
    const gone = jet(40, 0, { wire: 2, pull: 0.2, swing: 0.3 })
    gone.group.visible = false
    const wires = run(own, new Map([[5, gone]]))
    expect(wires.map((w) => w.mesh.visible)).toEqual([true, true, true])
    expect(gone.pull).toBe(0)
    expect(gone.swing).toBe(0)
  })
})

// The hook's sideways swing (engine.ts update_anim): its liquid spring damps it
// toward the pull of the wire it holds and back to centre once the wire lets
// go, at the points file's rate, the travel each way in motion.seconds.swing.
describe('the hook\'s swing', () => {
  const line = /\n\t\{ const rate=MOTION\.swing\*D2R\/MOTION\.seconds\.swing[^\n]*\n/.exec(engine)?.[0] ?? ''
  const MOTION = (points as unknown as { motion: { swing: number; seconds: { swing: number } } }).motion
  const D2R = Math.PI / 180
  const run = (st: Record<string, number>, seconds: number) => {
    if (!line) throw new Error('the swing line not found in update_anim')
    const dt = 1 / 60
    for (let i = 0; i < Math.round(seconds / dt); i++) new Function('st', 'dt', 'MOTION', 'D2R', 'THREE', line)(st, dt, MOTION, D2R, THREE)
    return st.swing
  }
  const stop = MOTION.swing * D2R
  it('reaches a pull at the stop in its time, not at once', () => {
    const st = { swing: 0, pull: stop }
    expect(run(st, MOTION.seconds.swing / 2)).toBeCloseTo(stop / 2, 6)
    expect(run(st, MOTION.seconds.swing / 2)).toBeCloseTo(stop, 6)
  })
  it('poses every jet\'s hook from its own swing, another jet\'s wire read off his pose', () => {
    expect(engine).toContain('case "swing": return st.swing??0;')
    expect(engine).toContain('st.wire=pose.wire||0;')
  })
  it('returns to centre in its time once the wire lets go', () => {
    const st = { swing: -stop, pull: 0 }
    expect(run(st, MOTION.seconds.swing / 2)).toBeCloseTo(-stop / 2, 6)
    expect(run(st, MOTION.seconds.swing)).toBeCloseTo(0, 6)
  })
})

// The canopy (engine.ts update_anim), as public-domain videos time it: opening
// a 2.3 s slide aft and a 6.9 s rise at one pace through its drive, the slide
// the drive's first quarter; closing a 4.5 s fall, then a 2.0 s slide forward
// to lock.
describe('the canopy', () => {
  const lines = /\n\tif\(st\.canopy===undefined\)[^\n]*\n\t\{ const c=pace\.canopy[^\n]*\n[^\n]*\n/.exec(engine)?.[0] ?? ''
  const MOTION = { seconds: { canopy: 9.2 }, canopy: { unlatch: 0.25, fall: 4.5, lock: 2 } }
  const run = (st: Record<string, number>, seconds: number) => {
    if (!lines) throw new Error('the canopy lines not found in update_anim')
    const dt = 1 / 60
    for (let i = 0; i < Math.round(seconds / dt); i++) new Function('st', 'dt', 'pace', 'taken', 'THREE', lines)(st, dt, MOTION, (name: 'canopy') => MOTION.seconds[name], THREE)
    return st.canopy
  }
  it('opens through its slide in 2.3 s and is up in 9.2', () => {
    const st = { canopy: 0, canopyTarget: 1 }
    expect(run(st, 2.3)).toBeCloseTo(0.25, 2)
    expect(run(st, 6.9)).toBeCloseTo(1, 2)
  })
  it('closes its fall in 4.5 s and locks 2.0 s after', () => {
    const st = { canopy: 1, canopyTarget: 0 }
    expect(run(st, 4.5)).toBeCloseTo(0.25, 2)
    expect(run(st, 1)).toBeCloseTo(0.125, 2)
    expect(run(st, 1)).toBeCloseTo(0, 2)
  })
})

// The FCS ram air scoop (engine.ts update_anim, NATOPS 2.16.7): AV COOL
// EMERG deploys it on the pilot's jet, it cannot be closed in flight, and a
// plane captain restows it by hand once the jet is stopped on the deck with
// the switch back at NORM.
describe('the ram air scoop', () => {
  const lines = /\n\tif\(st===ownship\)\{ if\(travel_at\("avcool"\)[^\n]*\n\tif\(st\.scoop===undefined\)[^\n]*\n/.exec(engine)?.[0] ?? ''
  const step = (st: Record<string, unknown>, avcool: number, dt: number, own = true) => {
    if (!lines) throw new Error('the scoop lines not found in update_anim')
    const ownship = own ? st : {}
    new Function('st', 'ownship', 'travel_at', 'dt', 'MOTION', 'THREE', lines)(st, ownship, (name: string) => (name === 'avcool' ? avcool : 0), dt, { seconds: { scoop: 1 } }, THREE)
    return st.scoop as number
  }
  it('deploys on AV COOL EMERG, over its stroke', () => {
    const st = { squish: 0, speed: 150, scoop: 0 }
    close(step(st, 1, 0.5), 0.5)
    close(step(st, 1, 1), 1)
  })
  it('stays stowed at NORM, and on another jet', () => {
    close(step({ squish: 0, speed: 150, scoop: 0 }, 0, 1), 0)
    close(step({ squish: 1, speed: 0, scoop: 0 }, 1, 1, false), 0)
  })
  it('stays out in flight and rolling once deployed, the switch back at NORM', () => {
    const st = { squish: 0, speed: 150, scoop: 0 }
    step(st, 1, 1)
    close(step(st, 0, 1), 1)
    st.squish = 1
    st.speed = 5
    close(step(st, 0, 1), 1)
  })
  it('is restowed stopped on the deck at NORM', () => {
    const st = { squish: 0, speed: 150, scoop: 0 }
    step(st, 1, 1)
    st.squish = 1
    st.speed = 0
    close(step(st, 0, 0.5), 0.5)
  })
})

// The cabin ram air scoop (engine.ts update_anim; tools/fa18c facts
// layout.cabin): open on the pilot's jet while no bleed air reaches the ECS,
// as on every cold jet in the photos, shut once it does; it takes its state
// from the core's first output, so a jet starting in the air never shows it
// open, and another jet's stays shut.
describe('the cabin ram air scoop', () => {
  const lines = /\n\tif\(st===ownship&&last_out\) st\.cabinTarget[^\n]*\n\tif\(st\.cabinTarget!==undefined\)[^\n]*\n/.exec(engine)?.[0] ?? ''
  const step = (st: Record<string, unknown>, bleed: boolean | null, dt: number, own = true) => {
    if (!lines) throw new Error('the cabin scoop lines not found in update_anim')
    const ownship = own ? st : {}
    const out = bleed === null ? null : []
    new Function('st', 'ownship', 'last_out', 'pressurized', 'dt', 'MOTION', 'THREE', lines)(st, ownship, out, () => bleed, dt, { seconds: { cabin: 1 } }, THREE)
    return st.cabin as number | undefined
  }
  it('stands open on a cold jet from its first frame, and shuts over its stroke once bleed air flows', () => {
    const st: Record<string, unknown> = {}
    close(step(st, false, 0.5)!, 1)
    close(step(st, true, 0.5)!, 0.5)
    close(step(st, true, 0.5)!, 0)
    close(step(st, false, 0.25)!, 0.25)
  })
  it('starts shut on a jet with bleed air, as one starting in the air', () => {
    close(step({}, true, 0.5)!, 0)
  })
  it("waits for the core's first output, and leaves another jet's shut", () => {
    expect(step({}, null, 0.5)).toBeUndefined()
    expect(step({}, false, 0.5, false)).toBeUndefined()
  })
})

describe('the lights on our model', () => {
  it('ride the outer panels where they sit on them', () => {
    const lights = (points as unknown as { points: { lights: Record<string, { node?: string }> } }).points.lights
    for (const side of ['left', 'right']) {
      for (const name of [`position_fold_${side}`, `formation_tip_${side}`, `formation_undertip_${side}`]) expect(lights[name]?.node, name).toBe(`wing_${side}`)
    }
    expect(lights.landing?.node).toBe('gear_nose_strut')
  })
})
