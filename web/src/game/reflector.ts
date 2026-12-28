// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The floating decoy a ship drops beside her (the IDS300): a white inflatable ball of twenty
// flat sides, whose twelve corners are those of the three panels that cross inside it and send
// a radar's beam back. It falls from its tube folded up, inflates on the sea, and lies there
// until its time is over. Its form is from Navy Lookout's photo of one afloat, 2022-04-04;
// nothing gives its size.
import * as THREE from 'three'
import { CASCADES } from './spectrum'

export const WIDE = 5 // m across, corner to corner: a guess
export const INFLATES = 8 // s from the sea to its full size, as the server's Bloom: a guess
const FALLS = 1.3 // s it falls for, as the server's Flight
export const SUNK = 0.03 // of its width that its underside lies under the water, by the photo: 0.01 either way
const FOLDED = 0.16 // of its width while it falls: a guess, as wide as its tube
const TUBE = 0.06 // of its width: how thick the inflated ribs along its edges are, by the photo
const CORNER = 0.5 - TUBE / 2 // of its width, from its middle to where its ribs meet
const FLAT = Math.atan((3 - Math.sqrt(5)) / 2) // how far three.js's icosahedron, an edge up, turns to lie on a side, as it floats in the photo
const UNDER = CORNER * 0.7946545 + TUBE / 2 // of its width, from its middle down to the ribs round the side it lies on: an icosahedron's inner radius beside its outer

// ball is its shape, 1 m across: twenty panels drawn in between thirty ribs, and the twelve joints of those
export function ball(): THREE.BufferGeometry {
  const body = new THREE.IcosahedronGeometry(CORNER)
  const places = body.getAttribute('position')
  const corner = (i: number) => new THREE.Vector3().fromBufferAttribute(places, i)
  const position: number[] = []
  const normal: number[] = []
  const color: number[] = []
  const add = (shape: THREE.BufferGeometry, shade: number, at = new THREE.Matrix4()) => {
    const flat = shape.index ? shape.toNonIndexed() : shape.clone()
    flat.applyMatrix4(at)
    const count = flat.getAttribute('position').count
    position.push(...flat.getAttribute('position').array)
    normal.push(...flat.getAttribute('normal').array)
    for (let i = 0; i < count; i++) color.push(shade, shade, shade)
  }
  add(body, 0.72) // the panels let some light through, and stand darker than the ribs
  const drawn = new Set<string>()
  const joints = new Map<string, THREE.Vector3>()
  const up = new THREE.Vector3(0, 1, 0)
  for (let i = 0; i < places.count; i++) {
    const [a, b] = [corner(i), corner(i % 3 === 2 ? i - 2 : i + 1)]
    const ends = [a, b].map((v) => v.toArray().map((n) => Math.round(n * 1e4)).join())
    joints.set(ends[0], a)
    const name = ends.sort().join(' ')
    if (drawn.has(name)) continue
    drawn.add(name)
    const way = b.clone().sub(a)
    const rib = new THREE.CylinderGeometry(TUBE / 2, TUBE / 2, way.length(), 8, 1, true)
    add(rib, 0.9, new THREE.Matrix4().compose(a.clone().add(b).multiplyScalar(0.5), new THREE.Quaternion().setFromUnitVectors(up, way.normalize()), new THREE.Vector3(1, 1, 1)))
  }
  for (const at of joints.values()) add(new THREE.SphereGeometry(TUBE / 2, 8, 6), 0.9, new THREE.Matrix4().setPosition(at))
  const out = new THREE.BufferGeometry()
  out.setAttribute('position', new THREE.Float32BufferAttribute(position, 3))
  out.setAttribute('normal', new THREE.Float32BufferAttribute(normal, 3))
  out.setAttribute('color', new THREE.Float32BufferAttribute(color, 3))
  return out
}

// width is how wide it is so many seconds after it reached the sea, m, folded until then
export function width(since: number): number {
  const f = Math.min(1, Math.max(0, since / INFLATES))
  return WIDE * (FOLDED + (1 - FOLDED) * f * f * (3 - 2 * f))
}

// Sea is what the sea is drawn with (engine.ts ocean_mat). middle is where its disc's middle stands, the
// waves laid about it first: the sea is drawn after what floats on it, and lays them only then
export interface Sea {
  uniforms: Record<string, THREE.IUniform>
  middle: () => { x: number; z: number }
}

const WAVES = ['u_displacement0', 'u_displacement1', 'u_displacement2']
const SHARED = [...WAVES, 'u_laid', 'u_size', 'u_mesh']

// SWELL is how far the waves have moved the water that rests at a place, measured from the disc's
// middle: what moves the sea's own mesh there (ocean.ts VERTEX), so that what floats stays on it
export const SWELL = `uniform float u_afloat,u_size; uniform vec2 u_mesh,u_middle,u_laid[${CASCADES.length}]; uniform sampler2D ${WAVES.join(',')};
const float LENGTHS[${CASCADES.length}]=float[${CASCADES.length}](${CASCADES.map((length) => length.toFixed(3)).join(',')}); // i18n-format-ok: numbers in a shader
vec3 cascade(sampler2D map,int c,vec2 at,float gap){ return textureLod(map,(at+u_laid[c])/LENGTHS[c],log2(max(2.0*u_size*gap/LENGTHS[c],1.0))).xyz; }
vec3 swell(vec2 at){ float ring=length(at),gap=max(u_mesh.x*ring,u_mesh.y*ring);
  return ${WAVES.map((name, c) => `cascade(${name},${c},at,gap)`).join('+')}; }`

// RIDES moves a shape with the water under its middle, and leans it with the waves across it
const RIDES = `#include <begin_vertex>
{ mat3 stands=mat3(modelMatrix); vec2 at=modelMatrix[3].xz-u_middle; const float R=${(WIDE / 2).toFixed(3)}; // i18n-format-ok: a number in a shader
  vec2 lean=vec2(swell(at+vec2(R,0.0)).y-swell(at-vec2(R,0.0)).y,swell(at+vec2(0.0,R)).y-swell(at-vec2(0.0,R)).y)/(2.0*R);
  transformed+=inverse(stands)*((swell(at)+vec3(0.0,dot(lean,(stands*transformed).xz),0.0))*u_afloat); }`

// Reflectors draws those there are in a picture: open, each in its place, and close
export class Reflectors {
  private readonly shape = ball()
  private readonly drawn: THREE.Mesh[] = []
  private count = 0

  constructor(
    private readonly scene: THREE.Object3D,
    private readonly sea: Sea
  ) {}

  // make is one of them, with a material of its own to hold how far it rides the sea
  private make(): THREE.Mesh {
    const own = { u_afloat: { value: 0 }, u_middle: { value: new THREE.Vector2() } }
    const cloth = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.6, metalness: 0 })
    const lit = cloth.onBeforeCompile // the scene's own light, which every standard material is given (engine.ts lit_compile)
    cloth.onBeforeCompile = (shader, renderer) => {
      lit.call(cloth, shader, renderer)
      for (const name of SHARED) shader.uniforms[name] = this.sea.uniforms[name]
      Object.assign(shader.uniforms, own)
      shader.vertexShader = shader.vertexShader.replace('#include <common>', `#include <common>\n${SWELL}`).replace('#include <begin_vertex>', RIDES)
    }
    const mesh = new THREE.Mesh(this.shape, cloth)
    mesh.name = 'reflector'
    mesh.receiveShadow = true // it casts none: the shadows' own pass does not move with the waves
    mesh.frustumCulled = false // nor does what tells whether it is in view
    mesh.userData.framed = true // laid afresh each picture
    mesh.userData.own = own
    mesh.onBeforeRender = () => {
      const { x, z } = this.sea.middle()
      own.u_middle.value.set(x, z)
    }
    return mesh
  }

  // samples is one of what it draws with, for its program to be made before the first picture
  samples(): THREE.Object3D {
    return this.make()
  }

  open(): void {
    this.count = 0
  }

  // place draws one: at is on the sea, or on its way down to it; since, the seconds since it got
  // there; key, any number of its own, which turns it a way of its own
  place(at: { x: number; y: number; z: number }, since: number, key: number): void {
    let mesh = this.drawn[this.count]
    if (!mesh) {
      mesh = this.make()
      this.drawn.push(mesh)
      this.scene.add(mesh)
    }
    this.count++
    const size = width(since)
    const roll = since > 0 ? Math.min(1, since / INFLATES) * 0.06 : 0
    const beat = since + key * 1.7
    mesh.visible = true
    mesh.scale.setScalar(size)
    mesh.userData.own.u_afloat.value = Math.min(1, Math.max(0, 1 + since / FALLS))
    mesh.position.set(at.x, at.y + (since > 0 ? size * (UNDER - SUNK) : 0), at.z)
    // it rolls a little of itself, besides leaning with the waves: a guess
    mesh.rotation.set(FLAT + roll * Math.sin(beat * 0.7), key * 2.4, roll * Math.cos(beat * 0.8), 'YXZ')
  }

  close(): void {
    for (const mesh of this.drawn.slice(this.count)) mesh.visible = false
  }
}
