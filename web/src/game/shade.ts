// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The shadows a map's own things throw, its buildings and its trees, over the
// island they stand on. Neither they nor the sun move in the chart, so the
// picture of them from the sun is drawn once, and again only when the hour is
// set anew.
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

export class Shade {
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
  private readonly uniforms = {
    shade_map: { value: this.blank },
    shade_matrix: { value: new THREE.Matrix4() },
    shade_on: { value: 0 },
    shade_texel: { value: 1 },
  }

  constructor() {
    this.blank.needsUpdate = true
    for (const scene of [this.solid, this.cut]) scene.matrixWorldAutoUpdate = false
    this.solid.overrideMaterial = new THREE.MeshBasicMaterial({ colorWrite: false, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1.5, polygonOffsetUnits: 2 })
  }

  // stand adds geometry laid in the chart, and tops, the points it reaches
  stand(geometry: THREE.BufferGeometry, tops: number[][]) {
    const mesh = new THREE.Mesh(geometry)
    mesh.frustumCulled = false
    this.solid.add(mesh)
    this.reach(tops)
  }

  // grow adds what is cut out by its own material
  grow(mesh: THREE.Object3D, tops: number[][]) {
    this.cut.add(mesh)
    this.reach(tops)
  }

  private reach(tops: number[][]) {
    for (const p of tops) this.points.push(p[0], p[1], p[2])
    this.from.set(0, 0, 0)
  }

  // follow draws the picture if the sun has moved, and sets it over the frame
  // the chart now hangs in: sun and home are the engine's.
  follow(renderer: THREE.WebGLRenderer, sun: THREE.Vector3, home: THREE.Matrix4, on: boolean) {
    const u = this.uniforms
    u.shade_on.value = 0
    if (!on || !this.points.length) return
    const inverse = new THREE.Matrix4().copy(home).invert()
    const way = sun.clone().transformDirection(inverse)
    if (way.y < 0.02) return
    if (way.distanceToSquared(this.from) > 1e-6) this.draw(renderer, way)
    u.shade_matrix.value.multiplyMatrices(this.drawn, inverse)
    u.shade_on.value = 1
  }

  private draw(renderer: THREE.WebGLRenderer, way: THREE.Vector3) {
    if (!this.target) {
      const depth = compared(SIZE)
      this.target = new THREE.WebGLRenderTarget(SIZE, SIZE, { minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, depthTexture: depth })
      this.uniforms.shade_map.value = depth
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
    this.uniforms.shade_texel.value = Math.max(c.right - c.left, c.top - c.bottom) / SIZE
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

  // compile has a material, its beam already shaded by the clouds, take the
  // shadows. lift: m off its face it is judged, so that a tree is not lost in
  // its own.
  compile(shader: Lit, lift = 0) {
    Object.assign(shader.uniforms, this.uniforms)
    const beam = 'directLight.color*=shadow_beam;'
    const main = 'void main() {'
    for (const part of [beam, main]) if (!shader.fragmentShader.includes(part)) throw new Error(`shade: ${part} is not where it was`)
    // after what declares the clouds' own, the sun's way among them
    shader.fragmentShader = shader.fragmentShader.replace(beam, 'directLight.color*=shadow_beam*shade_lit(v_shadow_world,inverseTransformDirection(normal,viewMatrix));').replace(main, `
	uniform highp sampler2DShadow shade_map; uniform mat4 shade_matrix; uniform float shade_on, shade_texel;
	float shade_lit(vec3 world, vec3 n){
		if(shade_on<0.5) return 1.0;
		vec3 c=(shade_matrix*vec4(world+n*(shade_texel*1.3)+u_shadow_sun*${lift.toExponential()},1.0)).xyz;
		if(any(lessThan(c,vec3(0.001)))||any(greaterThan(c,vec3(0.999)))) return 1.0;
		float r=${(0.9 / SIZE).toExponential()};
		${lift > 1 ? '' : 'if(dot(vViewPosition,vViewPosition)>360000.0) '}return texture(shade_map,c);${lift > 1 ? '' : ` // finer than a pixel far off
		return (texture(shade_map,c)*2.0+texture(shade_map,c+vec3(r,0.4*r,0.0))+texture(shade_map,c+vec3(-0.4*r,r,0.0))+texture(shade_map,c+vec3(-r,-0.4*r,0.0))+texture(shade_map,c+vec3(0.4*r,-r,0.0)))/6.0;`} }
${main}`)
  }

  dispose() {
    this.blank.dispose()
    this.target?.depthTexture?.dispose()
    this.target?.dispose()
  }
}
