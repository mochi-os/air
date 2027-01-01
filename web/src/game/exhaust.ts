// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The hot gas behind a jet's engines, which bends the light through it so that what stands
// behind swims: faint at dry power, strong and long in reheat. Each jet's is one body, round
// both its nozzles, drawn over the frame from the funnels' copy of it (funnel.ts Shimmer).
// Its shader follows each view ray through the gas, so it holds from every side, from dead
// astern and from within it.

import * as THREE from 'three'
import { heat, radius } from './plume'
import { density } from './vapour'

type Uniform = { value: unknown }

// AIR is the air the gas comes out into, K, and what of its heat the eye can still see bend the light
const AIR = 288
const SEEN = 39 // K over the air: an eighth of the way to bending it as much as gas of any heat can
const LONGEST = 60 // m
// how much the light is bent, dry at idle and at military power and in full reheat, against BENDS (funnel.ts).
// Guesses, by eye beside film of jets: the hotter gas's lighter weight accounts for a third of the difference,
// and its rougher flow for the rest
const POWER = { idle: 0.5, dry: 0.8, reheat: 2.6 }
const SMOOTH = 0.15 // of its bending as it leaves the nozzle, before its edges have mixed in to its middle, at the core's end
export const REACH = 500 // m from the eye: past this a jet's gas is a few pixels wide
const MOST = 32 // jets at once
const EDGE = 1.6 // the half width the gas is drawn to, in those at which it is 1/e as hot as in its middle

// Gas is what leaves an engine: how wide it is, m, how fast it widens and how far it goes before
// its heat falls away, m, how far it is seen, and how much it bends the light
export interface Gas {
  radius: number
  spread: number
  core: number
  long: number
  rise: number // K over the air
  bend: number
}

const clamp = (x: number, low: number, high: number) => Math.min(high, Math.max(low, x))

// gas is an engine's exhaust: its power dry, 0 stopped to 1, and in reheat; how wide its nozzle
// is against an F/A-18C's; the jet's speed through the air, m/s, and its height, m. A jet of gas
// widens by the difference between its speed and the air's (the shear between them), so one
// flown fast is longer and thinner
export function gas(dry: number, reheat: number, wide: number, speed: number, height: number): Gas {
  const [power, stage] = [clamp(dry, 0, 1), clamp(reheat, 0, 1)]
  const wet = stage > 0.02 ? stage : 0
  const running = Math.min(1, power / 0.05) // the core's idle spool is 0.06
  const leaves = 150 + 450 * power + 400 * wet // m/s
  const shear = clamp((leaves - speed) / (leaves + speed), 0.2, 1)
  const wideness = radius(wet) * wide
  const rise = wet ? heat(wet) - AIR : 210 + 350 * power
  const core = (10 * wideness) / shear
  return {
    radius: wideness,
    spread: 0.11 * shear,
    core,
    long: Math.min(LONGEST, (core * rise) / SEEN),
    rise,
    bend: ((running * density(height)) / density(0)) * (wet ? POWER.dry + (POWER.reheat - POWER.dry) * (0.4 + 0.6 * wet) : POWER.idle + (POWER.dry - POWER.idle) * power),
  }
}

// way is where the gas goes, in the jet's own frame of travel: out along the nozzle, and turned
// the more towards the air streaming past the slower it leaves beside it
export function way(nozzle: THREE.Vector3, past: THREE.Vector3, shear: number, out: THREE.Vector3): THREE.Vector3 {
  const speed = past.length()
  out.copy(nozzle)
  if (speed > 1) out.addScaledVector(nozzle, -0.5 * (1 - shear)).addScaledVector(past, (0.5 * (1 - shear)) / speed)
  return out.normalize()
}

const AROUND = 16
const FIELDS: [string, number][] = [
  ['port', 3], // the middle of each engine's nozzle, from the eye
  ['starboard', 3],
  ['along', 3],
  ['across', 3],
  ['shape', 4], // the gas's radius, spread, core and length
  ['engines', 3], // how much each engine's bends the light, port first, and its heat over the air's, K
]

const VERTEX = `attribute vec3 ring; attribute vec3 port,starboard,along,across; attribute vec4 shape; attribute vec3 engines;
  varying vec3 v_ray; flat varying vec3 v_port,v_starboard,v_along,v_across; flat varying vec4 v_shape; flat varying vec3 v_engines;
  void main(){
    v_port=port; v_starboard=starboard; v_along=along; v_across=across; v_shape=shape; v_engines=engines;
    float s=ring.z*shape.w, wide=${EDGE}*(shape.x+shape.y*s);
    v_ray=mix(port,starboard,ring.x>0.0?1.0:0.0)+along*s+(across*ring.x+cross(across,along)*ring.y)*wide;
    gl_Position=projectionMatrix*vec4(mat3(viewMatrix)*v_ray,1.0); }`

// the light's way through the gas in eight steps between where the ray enters and leaves it: how much there is,
// in the gas's own breadths, and its middle, where the eddies are read. They are as large as the gas is wide there
const FRAGMENT = `uniform sampler2D u_frame; uniform vec2 u_corner,u_size; uniform vec4 u_ends; uniform float u_time,u_bend;
  varying vec3 v_ray; flat varying vec3 v_port,v_starboard,v_along,v_across; flat varying vec4 v_shape; flat varying vec3 v_engines;
  float drawn(vec3 p){ p=fract(p*0.1031); p+=dot(p,p.zyx+31.32); return fract((p.x+p.y)*p.z); }
  float eddy(vec3 p){ vec3 i=floor(p), f=fract(p); f=f*f*(3.0-2.0*f); vec2 o=vec2(0.0,1.0);
    return mix(mix(mix(drawn(i),drawn(i+o.yxx),f.x),mix(drawn(i+o.xyx),drawn(i+o.yyx),f.x),f.y),
      mix(mix(drawn(i+o.xxy),drawn(i+o.yxy),f.x),mix(drawn(i+o.xyy),drawn(i+o.yyy),f.x),f.y),f.z)*2.0-1.0; }
  vec2 layer(vec3 q,float level){ vec3 p=q*exp2(level)+7.0*level; return vec2(eddy(p),eddy(p+vec3(37.0,11.0,5.0))); }
  float held(vec3 at,vec3 nozzle,float wide){ vec3 q=at-nozzle; q-=v_along*dot(q,v_along); return max(0.0,exp(-dot(q,q)/(wide*wide))-0.0773)/0.9227; }
  void main(){
    vec3 ray=normalize(v_ray), middle=(v_port+v_starboard)*0.5; float a=dot(ray,v_along), start=dot(middle,v_along), far=start+v_shape.w;
    float slope=max(1.0-a*a,1.0e-4), near=(dot(middle,ray)-a*start)/slope;                      // where the ray passes the gas's own line
    float passed=clamp(near*a-start,0.0,v_shape.w), reach=(${EDGE}*(v_shape.x+v_shape.y*(passed+0.5*v_shape.w*abs(a)))+0.5*length(v_starboard-v_port))/sqrt(slope);
    vec2 ends=vec2(near-reach,near+reach);
    if(abs(a)>1.0e-3){ vec2 slab=vec2(start,far)/a; ends=vec2(max(ends.x,min(slab.x,slab.y)),min(ends.y,max(slab.x,slab.y))); }
    ends.x=max(ends.x,0.0); float pace=(ends.y-ends.x)/8.0; if(pace<=0.0) discard;
    float stands=a<-1.0e-3?start/a:1.0e6; vec3 meets=ray*stands;                                   // how far off the nozzles stand along the ray, and how nearly it meets one:
    float jet=a<-1.0e-3?1.0-smoothstep(1.2,3.0,min(length(meets-v_port),length(meets-v_starboard))/v_shape.x):0.0;   // gas hard by what is seen through it moves it little
    float sum=0.0; vec3 at=vec3(0.0);
    for(int k=0;k<8;k++){ float t=ends.x+pace*(float(k)+0.5); vec3 p=ray*t; float s=dot(p,v_along)-start, wide=v_shape.x+v_shape.y*s;
      float rise=v_engines.z*min(1.0,v_shape.z/max(s,0.01)), light=rise/(rise+float(${AIR}))*mix(${SMOOTH},1.0,min(1.0,s/v_shape.z))*(1.0-smoothstep(0.5,1.0,s/v_shape.w));   // how much lighter than the air it is, and how rough
      float w=(held(p,v_port,wide)*v_engines.x+held(p,v_starboard,wide)*v_engines.y)*light/wide*pace*smoothstep(2.0,10.0,t); w*=1.0-jet*min(1.0,t/stands); sum+=w; at+=w*p; }
    if(sum<0.004) discard;
    at=at/sum-middle; vec3 q=vec3(dot(at,v_along),dot(at,v_across),dot(at,cross(v_across,v_along)));
    float size=log2(1.1/(v_shape.x+v_shape.y*q.x)), whole=floor(size), part=size-whole; q.x-=22.0*u_time;
    vec2 push=layer(q,whole)*(1.0-part)+layer(q,whole+1.0)*(0.5+0.5*part)+layer(q,whole+2.0)*(0.5*part);   // each size of eddy fades in and out as the gas widens
    push*=u_bend*sum/sqrt(1.0+sum*sum*0.06);
    gl_FragColor=vec4(texture2D(u_frame,(clamp(gl_FragCoord.xy+push,u_ends.xy,u_ends.zw)-u_corner)/u_size).rgb,1.0); }`

const _way = new THREE.Vector3()
const _past = new THREE.Vector3()
const _across = new THREE.Vector3()
const _over = new THREE.Vector3()
const _point = new THREE.Vector3()
const _turn = new THREE.Matrix4()
const _corners = Array.from({ length: 8 }, () => new THREE.Vector3())

export class Exhausts {
  readonly root = new THREE.Group()
  count = 0
  private readonly held: Float32Array[] = FIELDS.map(([, size]) => new Float32Array(MOST * size))
  private readonly bodies: { geometry: THREE.InstancedBufferGeometry; material: THREE.ShaderMaterial; mesh: THREE.Mesh; fields: THREE.InstancedBufferAttribute[] }[]

  // uniforms are the frame's copy, where it lies, the clock and how far the light is bent, in pixels: the shimmer's own.
  // The gas shows its near side where nothing stands before it; the eye that is in it sees its far side, whatever is behind
  constructor(uniforms: Record<string, Uniform>) {
    this.bodies = [THREE.FrontSide, THREE.BackSide].map((side) => {
      const geometry = new THREE.InstancedBufferGeometry()
      const ring: number[] = []
      const index: number[] = []
      for (const end of [0, 1]) for (let k = 0; k < AROUND; k++) ring.push(Math.cos((2 * Math.PI * (k + 0.5)) / AROUND), Math.sin((2 * Math.PI * (k + 0.5)) / AROUND), end)
      for (let k = 0; k < AROUND; k++) {
        const next = (k + 1) % AROUND
        index.push(k, AROUND + k, next, AROUND + k, AROUND + next, next)
        if (k && k + 1 < AROUND) index.push(0, k, k + 1, AROUND, AROUND + k + 1, AROUND + k)
      }
      geometry.setIndex(index)
      geometry.setAttribute('position', new THREE.Float32BufferAttribute(ring, 3)) // three counts the vertices by it
      geometry.setAttribute('ring', geometry.getAttribute('position'))
      const fields = FIELDS.map(([name, size]) => {
        const field = new THREE.InstancedBufferAttribute(new Float32Array(MOST * size), size).setUsage(THREE.DynamicDrawUsage)
        geometry.setAttribute(name, field)
        return field
      })
      geometry.instanceCount = 0
      const material = new THREE.ShaderMaterial({ depthWrite: false, depthTest: side === THREE.FrontSide, side, toneMapped: false, uniforms, vertexShader: VERTEX, fragmentShader: FRAGMENT })
      const mesh = new THREE.Mesh(geometry, material)
      mesh.frustumCulled = false
      this.root.add(mesh)
      return { geometry, material, mesh, fields }
    })
  }

  clear(): void {
    this.count = 0
  }

  // ahead hands over each body with one jet's gas in it, to be drawn unseen before any is in sight (Shimmer.ahead)
  *ahead(draw: (mesh: THREE.Mesh) => void): Generator<void> {
    for (const { geometry, mesh } of this.bodies) {
      const count = geometry.instanceCount
      geometry.instanceCount = 1
      draw(mesh)
      geometry.instanceCount = count
      yield
    }
  }

  // add lays one jet's: where its nozzles are and which way they point, its starboard, how it moves
  // through the air, what leaves each engine (port first, one twice for a jet with one), and the eye
  add(nozzles: [THREE.Vector3, THREE.Vector3], aft: THREE.Vector3, starboard: THREE.Vector3, flies: THREE.Vector3, engines: [Gas, Gas], eye: THREE.Vector3): void {
    const away = nozzles[0].distanceTo(eye)
    const [a, b] = engines
    if (this.count >= MOST || away > REACH || !(a.bend + b.bend > 0)) return
    const lead = a.bend > b.bend ? a : b
    const single = nozzles[0].distanceToSquared(nozzles[1]) < 1e-6
    const shade = Math.min(1, 2 * (1 - away / REACH))
    way(aft, _past.copy(flies).negate(), lead.spread / 0.11, _way)
    _across.copy(starboard).addScaledVector(_way, -starboard.dot(_way)).normalize()
    const set = (field: number, ...values: number[]) => this.held[field].set(values, this.count * FIELDS[field][1])
    nozzles.forEach((nozzle, side) => set(side, nozzle.x - eye.x, nozzle.y - eye.y, nozzle.z - eye.z))
    set(2, _way.x, _way.y, _way.z)
    set(3, _across.x, _across.y, _across.z)
    set(4, lead.radius, lead.spread, lead.core, lead.long)
    set(5, a.bend * shade, single ? 0 : b.bend * shade, lead.rise)
    this.count++
  }

  // bounded widens low and high to the pixels the gas in sight covers, and readies that gas alone to be drawn: false where there is none
  bounded(view: THREE.PerspectiveCamera, width: number, height: number, low: THREE.Vector2, high: THREE.Vector2): boolean {
    const counts = [0, 0]
    _turn.extractRotation(view.matrixWorldInverse) // all is measured from the eye
    for (let j = 0; j < this.count; j++) {
      const read = (field: number, out: THREE.Vector3) => out.fromArray(this.held[field], 3 * j)
      read(2, _way)
      read(3, _across)
      _over.crossVectors(_across, _way)
      const [wide, spread, , long] = this.held[4].subarray(4 * j, 4 * j + 4)
      const box = [Infinity, Infinity, -Infinity, -Infinity]
      _corners.forEach((corner, k) => {
        const [side, up, end] = [k & 1 ? 1 : -1, k & 2 ? 1 : -1, k & 4 ? 1 : 0]
        const half = EDGE * (wide + spread * long * end)
        read(side > 0 ? 1 : 0, corner).addScaledVector(_way, long * end).addScaledVector(_across, side * half).addScaledVector(_over, up * half).applyMatrix4(_turn)
      })
      for (let k = 0; k < 8; k++)
        for (const next of [0, 1, 2, 4]) {
          // each corner in front of the eye, and where each edge comes through the plane before it
          const [from, to] = [_corners[k], _corners[k ^ next]]
          if (next ? from.z <= -view.near || to.z > -view.near : from.z > -view.near) continue
          _point.copy(from)
          if (next) _point.lerp(to, (-view.near - from.z) / (to.z - from.z))
          _point.applyMatrix4(view.projectionMatrix)
          const [x, y] = [(_point.x * 0.5 + 0.5) * width, (_point.y * 0.5 + 0.5) * height]
          box[0] = Math.min(box[0], x)
          box[1] = Math.min(box[1], y)
          box[2] = Math.max(box[2], x)
          box[3] = Math.max(box[3], y)
        }
      if (box[0] >= width || box[1] >= height || box[2] <= 0 || box[3] <= 0) continue // nor does one wholly behind the eye pass
      low.set(Math.min(low.x, box[0]), Math.min(low.y, box[1]))
      high.set(Math.max(high.x, box[2]), Math.max(high.y, box[3]))
      const body = this.holds(j) ? 1 : 0
      this.bodies[body].fields.forEach((field, f) => field.set(this.held[f].subarray(j * field.itemSize, (j + 1) * field.itemSize), counts[body] * field.itemSize))
      counts[body]++
    }
    this.bodies.forEach((body, k) => {
      body.geometry.instanceCount = counts[k]
      if (counts[k]) for (const field of body.fields) field.needsUpdate = true
    })
    return counts[0] + counts[1] > 0
  }

  // holds is whether the eye, which all is measured from, is in a jet's gas, or so near that its near side is cut away
  private holds(j: number): boolean {
    const [wide, spread, , long] = this.held[4].subarray(4 * j, 4 * j + 4)
    _way.fromArray(this.held[2], 3 * j)
    _across.fromArray(this.held[3], 3 * j)
    const [port, starboard] = [0, 1].map((side) => _point.fromArray(this.held[side], 3 * j).dot(_across))
    const along = -_point.dot(_way)
    if (along < -1 || along > long + 1) return false
    const aside = Math.max(0, port, -starboard) // of the line between the nozzles, past either end
    const over = _point.dot(_over.crossVectors(_across, _way))
    return Math.hypot(aside, over) < EDGE * (wide + spread * clamp(along, 0, long)) + 1
  }

  dispose(): void {
    for (const body of this.bodies) {
      body.geometry.dispose()
      body.material.dispose()
    }
  }
}
