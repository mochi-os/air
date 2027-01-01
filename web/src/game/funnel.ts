// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What comes out of the ships' funnels (claude/plans/air-ships.md): the haze, laid from
// the clock as the smoke of a ship on fire is (damage.ts), so every player sees the same
// over the same ship, and the shimmer of the hot air over what stands behind it.

import * as THREE from 'three'
import { chance } from './damage'
import { Exhausts } from './exhaust'
import type { Frame } from './merge'

type Point = [number, number, number]

// Mouth is where the gas leaves: a row of uptakes between two points, each so far across, m,
// in the ship's frame (x forward, y up from the waterline, z starboard)
export interface Mouth {
  from: Point
  to: Point
  wide: number
}

// Funnels is a ship's: what drives her, and where it breathes out. A gas turbine burns
// clean and leaves a brown tint at most; an oil-fired boiler shows more, the harder it is
// driven. How much is a guess: photographs show it, and none is measured
export interface Funnels {
  drive: 'turbine' | 'boiler'
  mouths: Mouth[]
}

const both = (from: Point, to: Point, wide: number): Mouth[] => [
  { from, to, wide },
  { from: [from[0], from[1], -from[2]], to: [to[0], to[1], -to[2]], wide },
]
const pipe = (at: Point, wide: number): Mouth => ({ from: at, to: at, wide })

// FUNNELS is by the ship's model, read off each. The Ford has none: her reactors burn nothing.
export const FUNNELS: Record<string, Funnels> = {
  burke: {
    drive: 'turbine',
    mouths: [pipe([7.35, 17.3, 0], 1.9), pipe([3.9, 17.3, 0], 1.9), pipe([-10.1, 17.3, 0], 1.9), pipe([-13.4, 17.3, 0], 1.9)],
  },
  type45: { drive: 'turbine', mouths: [...both([1.4, 18.9, 2.5], [-4, 18.7, 3.1], 1.4), pipe([-33, 17.9, 0], 2.9)] },
  type055: { drive: 'turbine', mouths: [...both([-3.67, 17.2, 1.71], [-3.67, 17.2, 1.71], 3), ...both([-16.21, 16, 1.72], [-16.21, 16, 1.72], 3)] },
  wales: { drive: 'turbine', mouths: [pipe([36, 38.8, 27.1], 2.4), { from: [-41, 36.6, 28.9], to: [-46.5, 36.6, 28.9], wide: 3 }] },
  fujian: { drive: 'boiler', mouths: [{ from: [-26, 43.6, 27.6], to: [-31, 43.6, 27.6], wide: 5 }] },
}

// Haze is one breath of it, as it is drawn: how wide it is where it is half as thick as in its
// middle, how thick that is, and the share of the light on it that it gives back
export interface Haze {
  x: number
  y: number
  z: number
  wide: number
  alpha: number
  tint: Point
  spin: number
  seed: number
  gone: number // how much of its time is over, 0 to 1
}

// KINDS is how each drive's haze looks: how long it is seen, s; the breaths in that time from
// one mouth at full detail; how thick the whole plume is where it leaves, at rest and flat out, as
// an optical depth; its colour. Guesses, but for which burn cleaner
export const KINDS = {
  turbine: { lasts: 5, breaths: 30, idle: 0.07, full: 0.2, tint: [0.16, 0.15, 0.14] as Point },
  boiler: { lasts: 24, breaths: 130, idle: 0.22, full: 0.8, tint: [0.14, 0.128, 0.115] as Point },
}
export const FULL = 15.4 // m/s: 30 kt, all of a ship's power
const LEAVES = 18 // m/s: how fast the gas comes up out of the funnel

// load is how hard she is driven at a speed, 0 at rest to 1: the water's drag goes with its square
export const load = (speed: number): number => Math.min(1, (speed / FULL) ** 2)

// climb is how far over the mouth the gas is after so long: thrown up, then rising on its own heat
export const climb = (age: number): number => LEAVES * 0.6 * (1 - Math.exp(-age / 0.6)) + 2.2 * age ** 0.75
// carried is for how much of that time it has gone with the wind, which it takes a moment to catch
export const carried = (age: number): number => age - 0.4 * (1 - Math.exp(-age / 0.4))

type Path = (time: number, at: Point) => Point | null

// haze is a mouth's breaths at a time. Each left at a whole step of the clock, from where the
// mouth was then (from, in the frame drawn in), and has since climbed, spread, thinned and
// gone with the wind
export function haze(drive: Funnels['drive'], mouth: Mouth, number: number, driven: number, time: number, from: Path, wind: { x: number; z: number }, detail: number, out: Haze[]): void {
  const kind = KINDS[drive]
  const every = kind.lasts / Math.max(1, Math.round(kind.breaths * detail))
  const last = Math.floor(time / every)
  const middle: Point = [(mouth.from[0] + mouth.to[0]) / 2, (mouth.from[1] + mouth.to[1]) / 2, (mouth.from[2] + mouth.to[2]) / 2]
  const [here, before] = [from(last * every, middle), from((last - 1) * every, middle)]
  const way = here && before ? [(here[0] - before[0]) / every, (here[2] - before[2]) / every] : [0, 0] // hers, which the gas has too until the wind takes it
  const gap = Math.hypot(way[0] - wind.x, way[1] - wind.z) * every // between one breath and the next once the wind has them, which each must reach across
  const apart = Math.max(gap, 2 * every) // and at the least the way they climb in it
  for (let k = last - Math.round(kind.lasts / every) + 1; k <= last; k++) {
    const age = time - k * every
    const [a, b, c] = [chance(k, number), chance(k, number + 7919), chance(k, number + 15838)]
    const at = from(k * every, [mouth.from[0] + (mouth.to[0] - mouth.from[0]) * a, middle[1], mouth.from[2] + (mouth.to[2] - mouth.from[2]) * a])
    if (!at) continue
    const gone = age / kind.lasts
    const spread = mouth.wide * (1.1 + 0.3 * b) + (1.5 + 0.9 * c) * age ** 0.85
    const wide = spread + gap * Math.min(1, age / 0.5)
    const wander = 0.35 * age ** 0.8
    const gust = carried(age)
    out.push({
      x: at[0] + wind.x * gust + way[0] * (age - gust) + wander * Math.sin(6.3 * b + 0.5 * age),
      y: at[1] + climb(age) * (0.85 + 0.3 * c),
      z: at[2] + wind.z * gust + way[1] * (age - gust) + wander * Math.cos(6.3 * c + 0.45 * age),
      wide,
      alpha: ((kind.idle + (kind.full - kind.idle) * driven) * Math.min(1, age / 0.15) * (mouth.wide / spread) ** 0.8 * (1 - gone) ** 0.65 * apart) / (1.064 * wide), // those that overlap add up to the plume, however many are drawn
      tint: kind.tint,
      spin: 6.3 * a + 0.2 * (c - 0.5) * age,
      seed: b,
      gone,
    })
  }
}

// Hot air bends the light through it by a few thousandths of a radian, this way and that as
// its eddies pass, so what stands behind a funnel swims. The shimmer draws the frame again
// over each plume of it from a copy, each pixel taken from a little to one side.
const BENDS = 0.0022 // radians, at the most, flat out
const AGES = [0, 0.15, 0.4, 0.8, 1.4] // s: the plume's sections, from the mouth
const MOST = 24 // mouths at once
export const NEAR = 1500 // m: past this from the eye what it bends is less than a pixel
const SIZE = 1024 // pixels: of the copy, where the plumes in sight fit it

export class Shimmer {
  private readonly place = new Float32Array(MOST * AGES.length * 2 * 3)
  private readonly gas = new Float32Array(MOST * AGES.length * 2 * 4)
  private readonly geometry = new THREE.BufferGeometry()
  readonly scene = new THREE.Scene()
  private readonly material = new THREE.ShaderMaterial({
    depthWrite: false,
    side: THREE.DoubleSide,
    toneMapped: false,
    uniforms: { u_frame: { value: null }, u_corner: { value: new THREE.Vector2() }, u_size: { value: new THREE.Vector2(1, 1) }, u_ends: { value: new THREE.Vector4() }, u_time: { value: 0 }, u_bend: { value: 0 } },
    vertexShader: `attribute vec4 gas; varying vec4 v_gas;
      void main(){ v_gas=gas; gl_Position=projectionMatrix*viewMatrix*vec4(position,1.0); }`,
    // gas: along the plume, m; across it, -1 to 1; its half width, m; how much it bends
    fragmentShader: `uniform sampler2D u_frame; uniform vec2 u_corner,u_size; uniform vec4 u_ends; uniform float u_time,u_bend; varying vec4 v_gas;
      float drawn(vec2 p){ vec3 q=fract(vec3(p.xyx)*0.1031); q+=dot(q,q.yzx+33.33); return fract((q.x+q.y)*q.z); }
      float eddy(vec2 p){ vec2 i=floor(p), f=fract(p); f=f*f*(3.0-2.0*f); return mix(mix(drawn(i),drawn(i+vec2(1.0,0.0)),f.x),mix(drawn(i+vec2(0.0,1.0)),drawn(i+1.0),f.x),f.y)*2.0-1.0; }
      void main(){
        vec2 p=vec2(v_gas.x-${LEAVES.toFixed(1)}*0.8*u_time,v_gas.y*v_gas.z); // the eddies go up with the gas; i18n-format-ok: a number written into GLSL
        vec2 push=vec2(eddy(p*0.9),eddy(p*0.9+37.0))+0.6*vec2(eddy(p*2.1+11.0),eddy(p*2.1+59.0));
        float soft=1.0-v_gas.y*v_gas.y; push*=soft*soft*v_gas.w*u_bend*0.7;
        gl_FragColor=vec4(texture2D(u_frame,(clamp(gl_FragCoord.xy+push,u_ends.xy,u_ends.zw)-u_corner)/u_size).rgb,1.0); }`, // i18n-format-ok: a number written into GLSL
  })
  private count = 0
  private readonly low = new THREE.Vector2()
  private readonly high = new THREE.Vector2()
  private readonly copies = new Map<number, THREE.FramebufferTexture>()
  private readonly point = new THREE.Vector3()
  readonly exhausts = new Exhausts(this.material.uniforms) // the hot gas behind the jets, over the same copy
  private readonly mesh: THREE.Mesh

  constructor() {
    this.geometry.setAttribute('position', new THREE.BufferAttribute(this.place, 3).setUsage(THREE.DynamicDrawUsage))
    this.geometry.setAttribute('gas', new THREE.BufferAttribute(this.gas, 4).setUsage(THREE.DynamicDrawUsage))
    const index: number[] = []
    for (let m = 0; m < MOST; m++)
      for (let k = 0; k + 1 < AGES.length; k++) {
        const v = 2 * (m * AGES.length + k)
        index.push(v, v + 1, v + 2, v + 2, v + 1, v + 3)
      }
    this.geometry.setIndex(index)
    this.mesh = new THREE.Mesh(this.geometry, this.material)
    this.mesh.frustumCulled = false
    this.scene.add(this.mesh, this.exhausts.root)
  }

  clear(): void {
    this.count = 0
    this.exhausts.clear()
  }

  // ahead has each thing the shimmer is drawn with drawn once, a step apart, before any is in sight: a driver may finish a
  // program only as it is first drawn with, and the jets' held a frame for 60 to 105 ms as the first came within reach
  *ahead(draw: (mesh: THREE.Mesh) => void): Generator<void> {
    const { start, count } = this.geometry.drawRange
    this.geometry.setDrawRange(0, 6)
    draw(this.mesh)
    this.geometry.setDrawRange(start, count)
    yield
    yield* this.exhausts.ahead(draw)
  }

  // add lays a mouth's plume as the eye sees it: where it is now, the air's way past it, and how hard she is driven
  add(mouth: Mouth, at: Point, past: { x: number; z: number }, driven: number, eye: THREE.Vector3): void {
    const away = Math.hypot(at[0] - eye.x, at[1] - eye.y, at[2] - eye.z)
    if (this.count >= MOST || away > NEAR) return
    const strength = (0.45 + 0.55 * driven) * Math.min(1, 2 * (1 - away / NEAR))
    const long = Math.hypot(mouth.to[0] - mouth.from[0], mouth.to[2] - mouth.from[2])
    const points = AGES.map((age) => [at[0] + past.x * carried(age), at[1] + climb(age), at[2] + past.z * carried(age)])
    let along = 97 * this.count
    points.forEach((p, k) => {
      const [a, b] = [points[Math.max(0, k - 1)], points[Math.min(points.length - 1, k + 1)]]
      const way = [b[0] - a[0], b[1] - a[1], b[2] - a[2]]
      const seen = [p[0] - eye.x, p[1] - eye.y, p[2] - eye.z]
      const side = [way[1] * seen[2] - way[2] * seen[1], way[2] * seen[0] - way[0] * seen[2], way[0] * seen[1] - way[1] * seen[0]]
      const length = Math.hypot(side[0], side[1], side[2]) || 1
      const half = 0.75 * (mouth.wide + long) + 2.4 * AGES[k] ** 0.85
      if (k) along += Math.hypot(p[0] - points[k - 1][0], p[1] - points[k - 1][1], p[2] - points[k - 1][2])
      const fades = strength * (1 - AGES[k] / AGES[AGES.length - 1])
      for (const across of [-1, 1]) {
        const v = 2 * (this.count * AGES.length + k) + (across + 1) / 2
        for (let axis = 0; axis < 3; axis++) this.place[3 * v + axis] = p[axis] + (across * half * side[axis]) / length
        this.gas.set([along, across, half, fades], 4 * v)
      }
    })
    this.count++
  }

  // draw lays them over the frame, whose pixels are read from its picture, merged for them, or copied where it is the
  // canvas: only those they cover, since on a 4K screen the whole costs the graphics card far more than bending it
  draw(renderer: THREE.WebGLRenderer, view: THREE.PerspectiveCamera, time: number, width: number, height: number, frame: Pick<Frame, 'merge' | 'picture'> | null): void {
    if (!(this.count || this.exhausts.count) || !this.bounded(view, width, height)) return
    const u = this.material.uniforms
    u.u_time.value = time % 600
    u.u_bend.value = (BENDS * height) / (2 * Math.tan((view.fov * Math.PI) / 360))
    if (frame) {
      frame.merge(this.low, this.high)
      u.u_frame.value = frame.picture.texture
      u.u_corner.value.set(0, 0)
      u.u_size.value.set(width, height)
    } else {
      const small = Math.max(this.high.x - this.low.x, this.high.y - this.low.y) <= SIZE && Math.min(width, height) >= SIZE
      const [w, h] = small ? [SIZE, SIZE] : [width, height] // the copy's own size: less of it is filled
      let copy = this.copies.get(small ? 0 : 1)
      if (!copy || copy.image.width !== w || copy.image.height !== h) {
        copy?.dispose()
        this.copies.set(small ? 0 : 1, (copy = new THREE.FramebufferTexture(w, h)))
        copy.minFilter = copy.magFilter = THREE.LinearFilter
      }
      renderer.initTexture(copy) // at its own size, before three is told the part's
      const whole = copy.image
      copy.image = { width: this.high.x - this.low.x, height: this.high.y - this.low.y }
      renderer.copyFramebufferToTexture(this.low, copy)
      copy.image = whole
      u.u_frame.value = copy
      u.u_corner.value.copy(this.low)
      u.u_size.value.set(w, h)
    }
    u.u_ends.value.set(this.low.x + 0.5, this.low.y + 0.5, this.high.x - 0.5, this.high.y - 0.5) // nothing beyond them is this frame's
    this.geometry.setDrawRange(0, 6 * (AGES.length - 1) * this.count)
    this.geometry.attributes.position.needsUpdate = this.geometry.attributes.gas.needsUpdate = true
    const clear = renderer.autoClear
    renderer.autoClear = false
    renderer.render(this.scene, view)
    renderer.autoClear = clear
  }

  // bounded finds the pixels they cover, a few more all round for what is bent in from the side; false where none is in sight
  private bounded(view: THREE.PerspectiveCamera, width: number, height: number): boolean {
    this.low.set(Infinity, Infinity)
    this.high.set(-Infinity, -Infinity)
    let ahead = false
    for (let v = 0; v < 2 * AGES.length * this.count; v++) {
      this.point.fromArray(this.place, 3 * v).applyMatrix4(view.matrixWorldInverse)
      if (this.point.z > -view.near) {
        this.low.set(0, 0) // one beside or behind the eye: it may reach anywhere
        this.high.set(width, height)
        continue
      }
      ahead = true
      this.point.applyMatrix4(view.projectionMatrix)
      const [x, y] = [(this.point.x * 0.5 + 0.5) * width, (this.point.y * 0.5 + 0.5) * height]
      this.low.set(Math.min(this.low.x, x), Math.min(this.low.y, y))
      this.high.set(Math.max(this.high.x, x), Math.max(this.high.y, y))
    }
    if (!ahead) {
      this.low.set(Infinity, Infinity)
      this.high.set(-Infinity, -Infinity)
    }
    if (!this.exhausts.bounded(view, width, height, this.low, this.high) && !ahead) return false
    this.low.set(Math.max(0, Math.floor(this.low.x) - 16), Math.max(0, Math.floor(this.low.y) - 16))
    this.high.set(Math.min(width, Math.ceil(this.high.x) + 16), Math.min(height, Math.ceil(this.high.y) + 16))
    return this.high.x > this.low.x && this.high.y > this.low.y
  }

  dispose(): void {
    this.geometry.dispose()
    this.material.dispose()
    this.exhausts.dispose()
    for (const copy of this.copies.values()) copy.dispose()
  }
}
