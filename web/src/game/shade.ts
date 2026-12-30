// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The shadows a map's own things throw, its buildings, its trees and the
// aircraft parked on its apron, over the island they stand on. Neither they nor
// the sun move in the chart, so a picture of them from the sun is drawn once,
// and again only when the hour is set anew or one of the aircraft burns out.
import * as THREE from 'three'

const SIZE = 4096 // texels a side

export interface Lit {
  uniforms: Record<string, THREE.IUniform>
  fragmentShader: string
}

// compared is a depth picture the chip compares and filters itself
function compared(size: number) {
  const depth = new THREE.DepthTexture(size, size, THREE.UnsignedIntType)
  depth.compareFunction = THREE.LessEqualCompare
  depth.minFilter = depth.magFilter = THREE.LinearFilter
  return depth
}

// Picture is one of them: what stands in it, drawn from the sun over the chart.
class Picture {
  // Read until there is a picture, as with the shadows off: handed a picture
  // of another kind, or none, the chip draws nothing that would read it.
  private readonly blank = compared(1)
  private target?: THREE.WebGLRenderTarget
  private readonly camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 2)
  private readonly drawn = new THREE.Matrix4() // the chart to the picture
  private readonly from = new THREE.Vector3() // the sun it was drawn by, in the chart
  private readonly solid = new THREE.Scene()
  private readonly cut = new THREE.Scene()
  private readonly points: number[] = []
  readonly map: THREE.IUniform = { value: this.blank }
  readonly matrix: THREE.IUniform<THREE.Matrix4> = { value: new THREE.Matrix4() }
  readonly on: THREE.IUniform<number> = { value: 0 }
  readonly texel: THREE.IUniform<number> = { value: 1 } // m

  constructor() {
    this.blank.needsUpdate = true
    for (const scene of [this.solid, this.cut]) scene.matrixWorldAutoUpdate = false
    this.solid.overrideMaterial = new THREE.MeshBasicMaterial({ colorWrite: false, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1.5, polygonOffsetUnits: 2 })
  }

  // sample is one of what stands in it laid many as one, as the parked aircraft are
  sample(): THREE.Object3D {
    return new THREE.InstancedMesh(new THREE.BufferGeometry(), this.solid.overrideMaterial!, 1)
  }

  add(object: THREE.Object3D, cut = false) {
    ;(cut ? this.cut : this.solid).add(object)
  }

  reach(tops: number[][]) {
    for (const p of tops) this.points.push(p[0], p[1], p[2])
    this.again()
  }

  // again has it drawn afresh: something in it has changed
  again() {
    this.from.set(0, 0, 0)
  }

  follow(renderer: THREE.WebGLRenderer, sun: THREE.Vector3, home: THREE.Matrix4, on: boolean) {
    this.on.value = 0
    if (!on || !this.points.length) return
    const inverse = new THREE.Matrix4().copy(home).invert()
    const way = sun.clone().transformDirection(inverse)
    if (way.y < 0.02) return
    if (way.distanceToSquared(this.from) > 1e-6) this.draw(renderer, way)
    this.matrix.value.multiplyMatrices(this.drawn, inverse)
    this.on.value = 1
  }

  private draw(renderer: THREE.WebGLRenderer, way: THREE.Vector3) {
    if (!this.target) {
      const depth = compared(SIZE)
      this.target = new THREE.WebGLRenderTarget(SIZE, SIZE, { format: THREE.RedFormat, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, depthTexture: depth }) // its colour is never looked at: a byte a texel, the least there is
      this.map.value = depth
    }
    this.from.copy(way)
    const c = this.camera
    c.position.copy(way)
    c.up.set(0, way.y > 0.99 ? 0 : 1, way.y > 0.99 ? 1 : 0)
    c.lookAt(0, 0, 0)
    c.updateMatrixWorld()
    const box = new THREE.Box3()
    const p = new THREE.Vector3()
    for (let k = 0; k < this.points.length; k += 3) box.expandByPoint(p.fromArray(this.points, k).applyMatrix4(c.matrixWorldInverse))
    const room = 20 // m about what is drawn
    c.left = box.min.x - room
    c.right = box.max.x + room
    c.bottom = box.min.y - room
    c.top = box.max.y + room
    c.near = -box.max.z - room
    c.far = -box.min.z + room * 4
    c.updateProjectionMatrix()
    this.texel.value = Math.max(c.right - c.left, c.top - c.bottom) / SIZE
    this.drawn.set(0.5, 0, 0, 0.5, 0, 0.5, 0, 0.5, 0, 0, 0.5, 0.5, 0, 0, 0, 1).multiply(c.projectionMatrix).multiply(c.matrixWorldInverse)
    const was = renderer.getRenderTarget()
    const clears = renderer.autoClear
    renderer.autoClear = false
    renderer.setRenderTarget(this.target)
    renderer.clear(false, true, false)
    renderer.render(this.solid, c)
    renderer.render(this.cut, c)
    renderer.setRenderTarget(was)
    renderer.autoClear = clears
  }

  dispose() {
    this.blank.dispose()
    this.target?.depthTexture?.dispose()
    this.target?.dispose()
  }
}

// Shade is the two pictures: the island's, a metre or so a texel, and one fine
// enough for the aircraft parked on its apron, which lie within a few hundred
// metres of each other.
export class Shade {
  private readonly island = new Picture()
  private readonly apron = new Picture()

  // stand adds geometry laid in the chart, and tops, the points it reaches
  stand(geometry: THREE.BufferGeometry, tops: number[][]) {
    const mesh = new THREE.Mesh(geometry)
    mesh.frustumCulled = false
    this.island.add(mesh)
    this.island.reach(tops)
  }

  // grow adds what is cut out by its own material
  grow(mesh: THREE.Object3D, tops: number[][]) {
    this.island.add(mesh, true)
    this.island.reach(tops)
  }

  // park adds what stands on the apron, laid in the chart, and parked has the
  // apron drawn again once some of it has changed
  park(objects: THREE.Object3D[], tops: number[][]) {
    for (const object of objects) this.apron.add(object)
    this.apron.reach(tops)
  }

  parked() {
    this.apron.again()
  }

  // samples is what a flight's first frame may not draw with, and a model that
  // parks later then waits on: for its program to be made with the rest
  samples(): THREE.Object3D {
    return this.apron.sample()
  }

  // follow draws a picture if the sun has moved, and sets it over the frame
  // the chart now hangs in: sun and home are the engine's.
  follow(renderer: THREE.WebGLRenderer, sun: THREE.Vector3, home: THREE.Matrix4, on: boolean) {
    this.island.follow(renderer, sun, home, on)
    this.apron.follow(renderer, sun, home, on)
  }

  // compile has a material, its beam already shaded by the clouds, take the
  // shadows. lift: m off its face it is judged, so that a tree is not lost in
  // its own.
  compile(shader: Lit, lift = 0) {
    const { island, apron } = this
    Object.assign(shader.uniforms, { shade_map: island.map, shade_matrix: island.matrix, shade_on: island.on, shade_texel: island.texel })
    if (lift <= 1) Object.assign(shader.uniforms, { apron_map: apron.map, apron_matrix: apron.matrix, apron_on: apron.on, apron_texel: apron.texel }) // no tree stands among the aircraft
    const beam = 'directLight.color*=shadow_beam;'
    const main = 'void main() {'
    for (const part of [beam, main]) if (!shader.fragmentShader.includes(part)) throw new Error(`shade: ${part} is not where it was`)
    // after what declares the clouds' own, the sun's way among them
    // the island's is finer than a pixel from some way off
    shader.fragmentShader = shader.fragmentShader.replace(beam, 'directLight.color*=shadow_beam*shade_lit(v_shadow_world,inverseTransformDirection(normal,viewMatrix));').replace(main, `
	uniform highp sampler2DShadow shade_map; uniform mat4 shade_matrix; uniform float shade_on, shade_texel;
	float shade_soft(highp sampler2DShadow depths, vec3 c){ float r=${(0.9 / SIZE).toExponential()};
		return (texture(depths,c)*2.0+texture(depths,c+vec3(r,0.4*r,0.0))+texture(depths,c+vec3(-0.4*r,r,0.0))+texture(depths,c+vec3(-r,-0.4*r,0.0))+texture(depths,c+vec3(0.4*r,-r,0.0)))/6.0; }
	${lift > 1 ? '' : `uniform highp sampler2DShadow apron_map; uniform mat4 apron_matrix; uniform float apron_on, apron_texel;
	float apron_lit(vec3 world, vec3 n){
		if(apron_on<0.5) return 1.0;
		vec3 c=(apron_matrix*vec4(world+n*(apron_texel*1.3),1.0)).xyz;
		if(any(lessThan(c,vec3(0.001)))||any(greaterThan(c,vec3(0.999)))) return 1.0;
		return shade_soft(apron_map,c); }`}
	float shade_lit(vec3 world, vec3 n){
		float lit=${lift > 1 ? '1.0' : 'apron_lit(world,n)'};
		if(shade_on<0.5) return lit;
		vec3 c=(shade_matrix*vec4(world+n*(shade_texel*1.3)+u_shadow_sun*${lift.toExponential()},1.0)).xyz;
		if(any(lessThan(c,vec3(0.001)))||any(greaterThan(c,vec3(0.999)))) return lit;
		${lift > 1 ? 'return texture(shade_map,c);' : 'return min(lit,dot(vViewPosition,vViewPosition)>360000.0?texture(shade_map,c):shade_soft(shade_map,c));'} }
${main}`)
  }

  dispose() {
    this.island.dispose()
    this.apron.dispose()
  }
}
