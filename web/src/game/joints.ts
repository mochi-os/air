// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The rig contract's joints (claude/plans/air-fa18c.md, Joints and Schedules):
// a model built by tools/fa18c writes its joints into its points file
// (fa18c.json), and these pose them. Every joint rests at identity, its
// origin on its hinge and its axis in the aircraft frame, so a joint's pose
// is its rest composed with one rotation about the axis, one slide along it,
// a bend (a turn about the axis, then a slide along its direction), a
// show or hide, a scale along the axes its axis marks with 1 (a ship's roller
// door), or its shape keys' weights. Each output is the joint's keys
// read piecewise linearly at the drive's value, held at the ends.
import * as THREE from 'three'

export type Keys = number[][]

export interface Joint {
  motion: 'rotate' | 'slide' | 'show' | 'bend' | 'scale' | 'morph'
  axis?: number[]
  direction?: number[]
  drive?: string
  keys?: Keys
  morphs?: Record<string, { drive: string; keys: Keys }>
}

// schedule reads keys [[input, output, ...], ...] at input: piecewise linear
// between keys in increasing input, held at the ends. column picks the
// output (a bend's keys carry two: turn and slide).
export function schedule(keys: Keys, input: number, column = 1): number {
  if (!keys.length || !Number.isFinite(input)) return keys.length ? keys[0][column] : 0
  if (input <= keys[0][0]) return keys[0][column]
  const last = keys[keys.length - 1]
  if (input >= last[0]) return last[column]
  for (let i = 1; i < keys.length; i++) {
    const a = keys[i - 1]
    const b = keys[i]
    if (input <= b[0]) {
      const span = b[0] - a[0]
      const f = span > 0 ? (input - a[0]) / span : 1
      return a[column] + (b[column] - a[column]) * f
    }
  }
  return last[column]
}

// roll wraps a wheel's turning angle into one turn, [-pi, pi): a wheel's
// keys span half a turn either way, and it rolls without end.
export function roll(angle: number): number {
  if (!Number.isFinite(angle)) return 0
  const turn = Math.PI * 2
  return ((((angle + Math.PI) % turn) + turn) % turn) - Math.PI
}

interface Morph {
  mesh: THREE.Mesh
  index: number
  drive: string
  keys: Keys
}

export interface Posed {
  name: string
  object: THREE.Object3D
  joint: Joint
  axis: THREE.Vector3 | null
  direction: THREE.Vector3 | null
  position: THREE.Vector3
  quaternion: THREE.Quaternion
  scale: THREE.Vector3
  morphs: Morph[]
}

// meshes are a joint's own meshes: the node itself, or the primitives the
// loader hangs under it when a mesh has several materials, never another
// joint below it.
function meshes(object: THREE.Object3D, names: Set<string>): THREE.Mesh[] {
  const own = object as THREE.Mesh
  if (own.isMesh) return [own]
  return object.children.filter(
    (c) => (c as THREE.Mesh).isMesh && !names.has(c.name)
  ) as THREE.Mesh[]
}

// rig finds each joint's node in a scene (one cloned for this aircraft) and
// records its rest. A joint whose node the scene lacks is left out: a model
// and its points file come from one build, so that is a stale copy, which
// the tests catch.
export function rig(scene: THREE.Object3D, joints: Record<string, Joint>): Posed[] {
  const names = new Set(Object.keys(joints))
  const out: Posed[] = []
  for (const [name, joint] of Object.entries(joints)) {
    const object = scene.getObjectByName(name)
    if (!object) continue
    const morphs: Morph[] = []
    for (const [key, morph] of Object.entries(joint.morphs || {})) {
      for (const mesh of meshes(object, names)) {
        const index = mesh.morphTargetDictionary?.[key]
        if (index !== undefined) morphs.push({ mesh, index, drive: morph.drive, keys: morph.keys })
      }
    }
    out.push({
      name,
      object,
      joint,
      axis: joint.axis ? new THREE.Vector3(...joint.axis).normalize() : null,
      direction: joint.direction ? new THREE.Vector3(...joint.direction).normalize() : null,
      position: object.position.clone(),
      quaternion: object.quaternion.clone(),
      scale: object.scale.clone(),
      morphs,
    })
  }
  return out
}

const turn = new THREE.Quaternion()

// pose sets every joint from its drive's value: value(drive, joint name)
// returns the drive's value, or undefined to hold the joint where it is (an
// aircraft whose state carries no such channel).
// COLLAPSED: the scale a hidden bone takes, small enough that its vertices
// gather at its head and draw nothing, and not zero, which leaves no inverse
const COLLAPSED = 1e-4

export function pose(
  posed: Posed[],
  value: (drive: string, name: string) => number | undefined
): void {
  for (const p of posed) {
    const j = p.joint
    if (j.drive && j.keys) {
      const v = value(j.drive, p.name)
      if (v !== undefined) {
        switch (j.motion) {
          case 'rotate':
            if (p.axis) p.object.quaternion.copy(p.quaternion).multiply(turn.setFromAxisAngle(p.axis, schedule(j.keys, v)))
            break
          case 'slide':
            if (p.axis) p.object.position.copy(p.position).addScaledVector(p.axis, schedule(j.keys, v))
            break
          case 'show': {
            const shown = schedule(j.keys, v) > 0.5
            // a bone's vertices are its skinned mesh's, which hiding the bone leaves drawn: they collapse to its head
            if ((p.object as THREE.Bone).isBone) p.object.scale.setScalar(shown ? 1 : COLLAPSED)
            else p.object.visible = shown
            break
          }
          case 'bend':
            if (p.axis) p.object.quaternion.copy(p.quaternion).multiply(turn.setFromAxisAngle(p.axis, schedule(j.keys, v, 1)))
            if (p.direction) p.object.position.copy(p.position).addScaledVector(p.direction, schedule(j.keys, v, 2))
            break
          case 'scale': {
            const by = schedule(j.keys, v)
            const [x, y, z] = (j.axis ?? [0, 0, 0]).map((a) => (a ? by : 1))
            p.object.scale.set(p.scale.x * x, p.scale.y * y, p.scale.z * z)
            break
          }
        }
      }
    }
    for (const m of p.morphs) {
      const v = value(m.drive, p.name)
      if (v !== undefined && m.mesh.morphTargetInfluences) m.mesh.morphTargetInfluences[m.index] = schedule(m.keys, v)
    }
  }
}

// stand poses each part a joint shows or hides as it is on an aircraft standing still: a propeller's blades and not its
// disc, no holdback and no radar reflectors. The parts its stores show are left to what it is given to carry.
export function stand(posed: Posed[]): void {
  pose(posed.filter(({ joint }) => joint.motion === 'show' && joint.drive !== 'stores'), () => 0)
}

// A bay is what doors shut away: the parts behind them, which nothing outside
// sees until the doors' drive, or the drive of a part stowed there, leaves its
// rest: a jet's legs may still be moving when its doors have shut.
export interface Bay {
  drive: string
  drives: string[]
  parts: THREE.Object3D[]
}

// BAYS are the jet's, by the drive that opens each: the drives whose joints
// stow behind its doors, but for those that are or carry a door by name, which
// close the well, and those whose door the packed file draws with them (`doors`:
// the nose gear's drag brace, whose strip closes the well's front); and the parts fixed
// in it (tools/fa18c build.py's wells, and `wells`, the gear's three as
// pack.py draws them). The probe's well shows through the slits round its
// doors, so it is always drawn.
const BAYS: Record<string, { drives: string[]; doors: string[]; parts: string[] }> = {
  'gear.doors': { drives: ['gear.nose', 'gear.main'], doors: ['gear_nose_brace'], parts: ['wells', 'well_nose', 'well_main_left', 'well_main_right'] },
  speedbrake: { drives: [], doors: [], parts: ['speedbrake_actuator', 'well_speedbrake'] },
}
const DOOR = /(^|_)doors?(_|$)/

// shuts is whether a part is a door or carries one.
function shuts(part: THREE.Object3D): boolean {
  return DOOR.test(part.name) || part.children.some(shuts)
}

// bays finds each bay's parts in a scene its joints were rigged in: a stowed
// joint with all it carries, from the first of a chain. A model's points file
// may name bays of its own (`bays`: a weapon bay's walls and launchers).
export function bays(scene: THREE.Object3D, posed: Posed[], own: typeof BAYS = {}): Bay[] {
  return Object.entries({ ...BAYS, ...own }).map(([drive, bay]) => {
    const stowed = new Set(posed.filter((p) => p.joint.drive && bay.drives.includes(p.joint.drive) && !bay.doors.includes(p.name) && !shuts(p.object)).map((p) => p.object))
    const first = [...stowed].filter((o) => {
      for (let above = o.parent; above; above = above.parent) if (stowed.has(above)) return false
      return true
    })
    const fixed = bay.parts.map((name) => scene.getObjectByName(name)).filter((o) => o !== undefined)
    return { drive, drives: bay.drives, parts: [...first, ...fixed] }
  })
}

// stow draws each bay's parts only while its doors stand open by any amount or
// one of the parts is off its stowed place.
export function stow(list: Bay[], value: (drive: string) => number | undefined): void {
  for (const bay of list) {
    const open = value(bay.drive)
    if (open === undefined) continue
    const shown = open > 0 || bay.drives.some((drive) => (value(drive) ?? 0) > 0)
    for (const part of bay.parts) part.visible = shown
  }
}
