// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What the cockpit hides of the world. The world is drawn first and the cockpit
// over it, and from the seat the cockpit covers more than half of the picture:
// the sea, the sky and the clouds behind it were drawn in full to be painted
// over. Cover lays the jet's solid parts over the view first, nearer than
// anything can be, so that the graphics card passes by whatever lies behind them.
// Each stands in for a part of the cockpit where that part is drawn this frame,
// and shares its shape, as the faces' stand-ins do (sharp_stand).

import * as THREE from 'three'

// COVER_LEAST is the smallest part worth laying, its radius as a share of its
// distance: a smaller one hides less than the call to draw it costs.
export const COVER_LEAST = 0.03

// hides answers whether a mesh hides whatever stands behind every pixel it is
// drawn on: a surface of one finish, neither seen through nor cut out, whose
// shape is its own (a material written for the game may move it).
export function hides(o: THREE.Object3D): o is THREE.Mesh {
  const mesh = o as THREE.Mesh & { isInstancedMesh?: boolean; isBatchedMesh?: boolean }
  if (!mesh.isMesh || mesh.isInstancedMesh || mesh.isBatchedMesh || Array.isArray(mesh.material)) return false
  if (mesh.morphTargetInfluences?.length) return false
  const m = mesh.material as THREE.Material & { isShaderMaterial?: boolean; transmission?: number; wireframe?: boolean }
  return m.visible && !m.isShaderMaterial && !m.transparent && !m.wireframe && m.colorWrite && !m.stencilWrite && !m.alphaHash && !m.alphaToCoverage
    && !(m.alphaTest > 0) && !((m.transmission ?? 0) > 0) && !m.clippingPlanes?.length && (m.blending === THREE.NormalBlending || m.blending === THREE.NoBlending)
}

// flat is what the stand-ins wear: one colour, for a surface seen from the side
// or sides its part's is, placed by the same steps as three's own materials, so
// that it covers the same pixels.
function flat(side: THREE.Side, colour: THREE.Vector4): THREE.ShaderMaterial {
  const m = new THREE.ShaderMaterial({
    side,
    toneMapped: false,
    uniforms: { u_colour: { value: colour } },
    vertexShader: `
	#include <common>
	#include <skinning_pars_vertex>
	void main(){
		#include <begin_vertex>
		#include <skinbase_vertex>
		#include <skinning_vertex>
		#include <project_vertex>
	}`,
    fragmentShader: 'uniform vec4 u_colour; void main(){ gl_FragColor=u_colour; }',
  })
  m.name = 'cover'
  return m
}

const _centre = new THREE.Vector3()
const _scale = new THREE.Vector3()

export class Cover {
  readonly scene = new THREE.Scene()
  // what the stand-ins are drawn in: nothing at all, for whoever needs to know
  // which pixels of the frame are the world's
  readonly colour = new THREE.Vector4(0, 0, 0, 0)
  private readonly flats = {
    [THREE.FrontSide]: flat(THREE.FrontSide, this.colour),
    [THREE.BackSide]: flat(THREE.BackSide, this.colour),
    [THREE.DoubleSide]: flat(THREE.DoubleSide, this.colour),
  } as Record<THREE.Side, THREE.ShaderMaterial>
  private stands = new Map<THREE.Mesh, THREE.Mesh>()

  constructor() {
    this.scene.matrixWorldAutoUpdate = false // each stand-in's place is copied from its part
  }

  // stand sets a stand-in on every part of root shown to the camera that hides
  // what is behind it, where the part is now, and answers how many there are.
  stand(root: THREE.Object3D, camera: THREE.Camera): number {
    const kept = new Map<THREE.Mesh, THREE.Mesh>()
    root.traverseVisible((o) => {
      if (!o.layers.test(camera.layers) || !hides(o) || !this.large(o, camera)) return
      const p = this.stands.get(o) ?? this.make(o)
      p.material = this.flats[(o.material as THREE.Material).side]
      p.matrixWorld.copy(o.matrixWorld)
      kept.set(o, p)
    })
    for (const [o, p] of this.stands) if (kept.get(o) !== p) this.scene.remove(p)
    for (const [o, p] of kept) if (this.stands.get(o) !== p) this.scene.add(p)
    this.stands = kept
    for (const p of kept.values()) p.layers.mask = camera.layers.mask
    return kept.size
  }

  // lay draws them into the target now bound, each at the nearest depth there is.
  lay(renderer: THREE.WebGLRenderer, view: THREE.Camera): void {
    const gl = renderer.getContext()
    gl.depthRange(0, 0)
    try {
      renderer.render(this.scene, view)
    } finally {
      gl.depthRange(0, 1)
    }
  }

  dispose(): void {
    for (const m of Object.values(this.flats)) m.dispose()
    this.stands.clear()
    this.scene.clear()
  }

  // a skinned part's bounds are its rest's, and it is most of the cockpit
  private large(o: THREE.Mesh, camera: THREE.Camera): boolean {
    if ((o as THREE.SkinnedMesh).isSkinnedMesh) return true
    if (!o.geometry.boundingSphere) o.geometry.computeBoundingSphere()
    const sphere = o.geometry.boundingSphere!
    _centre.copy(sphere.center).applyMatrix4(o.matrixWorld).sub(camera.position)
    _scale.setFromMatrixScale(o.matrixWorld)
    return sphere.radius * Math.max(_scale.x, _scale.y, _scale.z) > COVER_LEAST * _centre.length()
  }

  private make(o: THREE.Mesh): THREE.Mesh {
    const skin = o as THREE.SkinnedMesh
    let p: THREE.Mesh
    if (skin.isSkinnedMesh) {
      // the part's own bones and binding, which its rig keeps
      const own = new THREE.SkinnedMesh(skin.geometry)
      own.skeleton = skin.skeleton
      own.bindMode = skin.bindMode
      own.bindMatrix = skin.bindMatrix
      own.bindMatrixInverse = skin.bindMatrixInverse
      own.frustumCulled = false
      p = own
    } else p = new THREE.Mesh(o.geometry)
    p.matrixAutoUpdate = false
    return p
  }
}

// ---- the clouds behind the cockpit
// The march is the dearest thing drawn and stops at nothing the cockpit hides,
// but a cloud that comes out from behind the cockpit's edge must not begin
// there: its picture is averaged over the frames before (engine.ts acc_mat),
// and one without them shows the march's grain. So the march passes by only what
// lies a margin inside the cockpit's outline, the wider the faster the view moves.

// CELL is the side, in the frame's pixels, of the squares the view is judged in.
export const CELL = 32
// AHEAD is the frames a cloud is marched for before it is seen, and the margin's
// least and most, as shares of the view's height.
const AHEAD = 6
const MARGIN = { least: 0.04, most: 0.35 }
const EASE = 0.01 // how much of the height the margin gives back a frame
const FARTHEST = 22 // cells: the widest margin a view is judged by

const _point = new THREE.Vector4()
const _ray = new THREE.Vector3()

// stir is how far the picture has moved since the last frame, as a share of the
// view's height: the most any of nine places in it has, near or far. previous is
// the last frame's view and projection, inverse this one's undone, eye where it
// is seen from now.
export function stir(previous: THREE.Matrix4, inverse: THREE.Matrix4, eye: THREE.Vector3, aspect: number): number {
  let most = 0
  for (const x of [-0.8, 0, 0.8])
    for (const y of [-0.8, 0, 0.8]) {
      _point.set(x, y, 1, 1).applyMatrix4(inverse)
      _ray.set(_point.x, _point.y, _point.z).divideScalar(_point.w).sub(eye).normalize()
      for (const away of [1000, 100000]) {
        _point.set(eye.x + _ray.x * away, eye.y + _ray.y * away, eye.z + _ray.z * away, 1).applyMatrix4(previous)
        if (_point.w <= 0) return 1
        most = Math.max(most, Math.hypot((_point.x / _point.w - x) * aspect, _point.y / _point.w - y) / 2)
      }
    }
  return most
}

// margin is the last frame's margin taken to what a picture that moves so wants:
// at once where that is wider, and little by little where it is narrower.
export function margin(last: number, moved: number): number {
  const wanted = Math.min(MARGIN.most, Math.max(MARGIN.least, AHEAD * moved))
  return Math.max(wanted, last - EASE)
}

// cells is a margin in whole squares, for a view so many pixels high.
export const cells = (share: number, height: number): number => Math.min(FARTHEST, Math.max(1, Math.ceil((share * height) / CELL)))

// COVERED reads what Shroud found, in a shader: hidden(at, wide) is whether a
// pixel of the frame lies that far inside the cockpit's outline, or with wide
// a square further.
export const COVERED = `uniform sampler2D tCover; uniform float uCover;
	bool hidden(ivec2 at, bool wide){ if(uCover<0.5) return false; vec2 found=texelFetch(tCover,at/${CELL},0).rg; return (wide?found.g:found.r)>0.5; }`

// Shroud finds the squares of the view that the cockpit hides, with every one
// within the margin of them.
export class Shroud {
  private outline: THREE.WebGLRenderTarget | null = null
  private squares: THREE.WebGLRenderTarget[] = []
  readonly quad = new THREE.Scene() // what narrows the outline, to have its program made ahead of its first use
  private readonly camera = new THREE.Camera()
  private readonly material = new THREE.ShaderMaterial({
    depthTest: false,
    depthWrite: false,
    toneMapped: false,
    uniforms: { u_from: { value: null }, u_step: { value: 0 }, u_reach: { value: 1 } },
    vertexShader: 'void main(){ gl_Position=vec4(position.xy,0.0,1.0); }',
    // the least of each square's pixels, then of the squares along, then of those up and down
    fragmentShader: `uniform sampler2D u_from; uniform int u_step,u_reach;
	void main(){ ivec2 at=ivec2(gl_FragCoord.xy), last=textureSize(u_from,0)-1; vec2 least=vec2(1.0);
		if(u_step==0){ for(int y=0;y<${CELL / 2};y++) for(int x=0;x<${CELL / 2};x++) least=min(least,texelFetch(u_from,min(at*${CELL / 2}+ivec2(x,y),last),0).rr); }
		else for(int i=-${FARTHEST + 1};i<=${FARTHEST + 1};i++){ int off=abs(i); if(off>u_reach+1) continue;
			vec2 found=texelFetch(u_from,clamp(at+(u_step==1?ivec2(i,0):ivec2(0,i)),ivec2(0),last),0).rg;
			if(off<=u_reach) least.r=min(least.r,found.r); least.g=min(least.g,found.g); }
		gl_FragColor=vec4(least,0.0,1.0); }`,
  })

  constructor() {
    const quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), this.material)
    quad.frustumCulled = false
    this.quad.add(quad)
  }

  // find draws the stand-ins as they stand, for a frame so many pixels large, and
  // answers the picture COVERED reads. The target it leaves bound is its own.
  find(renderer: THREE.WebGLRenderer, cover: Cover, view: THREE.Camera, width: number, height: number, reach: number): THREE.Texture {
    const [w, h] = [Math.ceil(width / 2), Math.ceil(height / 2)], [across, up] = [Math.ceil(width / CELL), Math.ceil(height / CELL)]
    const target = (x: number, y: number) => new THREE.WebGLRenderTarget(x, y, { depthBuffer: false, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter })
    if (!this.outline) {
      this.outline = target(w, h)
      this.squares = [target(across, up), target(across, up)]
    } else if (this.outline.width !== w || this.outline.height !== h) {
      this.outline.setSize(w, h)
      for (const t of this.squares) t.setSize(across, up)
    }
    cover.colour.set(1, 1, 1, 1)
    renderer.setRenderTarget(this.outline)
    renderer.render(cover.scene, view)
    cover.colour.set(0, 0, 0, 0)
    const u = this.material.uniforms
    u.u_reach.value = reach
    for (const [step, from, into] of [[0, this.outline, this.squares[0]], [1, this.squares[0], this.squares[1]], [2, this.squares[1], this.squares[0]]] as const) {
      u.u_step.value = step
      u.u_from.value = from.texture
      renderer.setRenderTarget(into)
      renderer.render(this.quad, this.camera)
    }
    return this.squares[0].texture
  }

  dispose(): void {
    this.outline?.dispose()
    for (const t of this.squares) t.dispose()
    this.outline = null
    this.material.dispose()
  }
}
