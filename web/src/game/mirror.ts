// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The canopy bow's rear-view mirrors. A flat mirror shows the scene as seen
// from the eye reflected across its plane (its virtual eye), so the engine
// draws the scene from there into small targets, and each mirror's face looks
// up the eye's sight line reflected off it. Two layers make up the view:
// - the world, drawn once from the mirrors' virtual eyes' mean (they lie about
//   0.2 m from it, nothing to the world's distances) and looked up by world
//   direction, so the sky, the sea and every other jet stand still in the
//   mirror however far the jet turns between updates;
// - the jet's own airframe and cockpit, the models the pilot sees round him
//   less their glass, drawn for each mirror from its own virtual eye, which is
//   exact at the seat's half metre as at the fins' eight, and looked up in the
//   jet's frame, so the fins stay put in the glass.
// Both refresh MIRROR_RATE times a second. With clouds the march follows on the
// next frame, so no one frame carries a whole update.

import * as THREE from 'three'

export const MIRROR_RATE = 30
// The three mirrors reflect the cockpit model's eye over about 50 by 24 degrees,
// 54 by 30 in the rear view with the margin. A target this shape holds that at
// 12 pixels a degree, the main view's 60-degree field on a screen 810 pixels
// tall.
export const MIRROR_WIDTH = 768
export const MIRROR_HEIGHT = 384
// Silvered glass returns about 88% of the light. The targets hold display
// values, as the canvas does, so the share is taken in display terms.
const MIRROR_GAIN = Math.pow(0.88, 1 / 2.2)
// How the mirrors are set, as a pilot sets his: the centre one looks dead aft
// just over the headrest; each side one looks level and MIRROR_OUT out to its
// own side, past the fuselage. From the centre mirror's virtual eye the
// headrest fills the view to 7.5 degrees over the horizon 6 degrees either
// side of dead aft, and its peak to 10.5 on the centreline, so no setting
// shows both it and the horizon behind; the mirror's 4.5 degrees of glass,
// centred at MIRROR_ABOVE, holds the peak at its lower edge.
const MIRROR_ABOVE = (13 * Math.PI) / 180
const MIRROR_OUT = (20 * Math.PI) / 180
// A mirror whose centre lies within this of the eye's plane of symmetry,
// metres, is the centre one.
const MIRROR_MIDDLE = 0.15

// mirror_setting: the direction a mirror is set to look along, in the jet's
// frame (forward, up, right), for the mirror `across` metres right of the eye.
export function mirror_setting(across: number): THREE.Vector3 {
  if (Math.abs(across) < MIRROR_MIDDLE) return new THREE.Vector3(-Math.cos(MIRROR_ABOVE), Math.sin(MIRROR_ABOVE), 0)
  return new THREE.Vector3(-Math.cos(MIRROR_OUT), 0, Math.sign(across) * Math.sin(MIRROR_OUT))
}

// mirror_normal: the normal a mirror centred at `centre` needs to send the
// eye's sight line to it on along `toward` (unit), written to `out`: the
// bisector of the sight line reversed and the direction sent, which faces the
// eye.
export function mirror_normal(eye: THREE.Vector3, centre: THREE.Vector3, toward: THREE.Vector3, out: THREE.Vector3): THREE.Vector3 {
  return out.subVectors(centre, eye).normalize().negate().add(toward).normalize()
}

// The mirrors a face may hold (the cockpit model's bow carries three), and the
// square each one's airframe is drawn into: a mirror spans about 22 degrees
// along its length, held at 17 pixels a degree.
export const MIRROR_PIECES = 3
export const MIRROR_PIECE = 384
// How far toward the eye each mirror's airframe pass is cut, metres: the bow
// the mirror hangs from, its frame and its stalk lie within a few centimetres
// of the glass and would fill the view point-blank. Nothing a mirror shows
// lies this close to it.
export const MIRROR_CLEAR = 0.2
// The nearest an airframe pass's view starts to its virtual eye, metres; it
// starts at its cut where that lies further (mirror_near).
export const MIRROR_NEAR = 0.05
// How long the mirrors may be off screen, seconds, for what they showed then to
// be shown again until a fresh update is drawn: after longer the faces show the
// sky alone. Mirrors in use keep their last update however long a frame takes:
// dropped for its age, it gave way to a clear sky and back at every long frame.
export const MIRROR_STALE = 2
// The field kept round the reflected rays, radians, so a face's edge never
// samples the target's clamped border.
export const MIRROR_MARGIN = (2 * Math.PI) / 180

// mirror_live: whether the mirrors show the live view: in the cockpit view, at
// any effects setting above the lowest, which keeps the sky alone.
export function mirror_live(view: string, effects: number): boolean {
  return view === 'cockpit' && effects >= 1
}

// mirror_virtual: the eye reflected across the plane through `point` with
// normal `normal`, written to `out`: where a flat mirror shows the scene from.
// The line from it through any point of the glass is the eye's sight line to
// that point, reflected.
const _offset = new THREE.Vector3()
export function mirror_virtual(eye: THREE.Vector3, point: THREE.Vector3, normal: THREE.Vector3, out: THREE.Vector3): THREE.Vector3 {
  const off = _offset.subVectors(eye, point).dot(normal)
  return out.copy(eye).addScaledVector(normal, -2 * off)
}

// mirror_pieces: the separate mirrors one face's triangles make, as lists of
// their vertices (connected through shared vertices), largest first.
// `triangles` holds three vertex indices a triangle.
export function mirror_pieces(triangles: ArrayLike<number>): number[][] {
  const parent = new Map<number, number>()
  const root = (v: number): number => {
    let r = v
    while (parent.get(r) !== r) r = parent.get(r)!
    for (let x = v; x !== r; ) {
      const next = parent.get(x)!
      parent.set(x, r)
      x = next
    }
    return r
  }
  for (let i = 0; i < triangles.length; i++) if (!parent.has(triangles[i])) parent.set(triangles[i], triangles[i])
  for (let i = 0; i + 2 < triangles.length; i += 3) {
    const a = root(triangles[i])
    parent.set(root(triangles[i + 1]), a)
    parent.set(root(triangles[i + 2]), a)
  }
  const groups = new Map<number, number[]>()
  for (const v of [...parent.keys()].sort((a, b) => a - b)) {
    const r = root(v)
    if (!groups.has(r)) groups.set(r, [])
    groups.get(r)!.push(v)
  }
  return [...groups.values()].sort((a, b) => b.length - a.length || a[0] - b[0])
}

const _forward = new THREE.Vector3(),
  _right = new THREE.Vector3(),
  _up = new THREE.Vector3(),
  _target = new THREE.Vector3()

// extent: the camera's right and up axes, and each ray's furthest tangent off
// its forward axis (positive and negative, across and up); null when a ray is
// not well ahead of it.
function extent(camera: THREE.PerspectiveCamera, rays: THREE.Vector3[]) {
  camera.updateMatrixWorld(true)
  _right.setFromMatrixColumn(camera.matrixWorld, 0).normalize()
  _up.setFromMatrixColumn(camera.matrixWorld, 1).normalize()
  _forward.setFromMatrixColumn(camera.matrixWorld, 2).normalize().negate()
  let left = 0,
    right = 0,
    low = 0,
    high = 0
  for (const r of rays) {
    const ahead = r.dot(_forward)
    if (ahead < 0.2) return null
    const x = r.dot(_right) / ahead,
      y = r.dot(_up) / ahead
    left = Math.min(left, x)
    right = Math.max(right, x)
    low = Math.min(low, y)
    high = Math.max(high, y)
  }
  return { left, right, low, high }
}

// mirror_aim: place the rear-view camera at the eye, aimed at the middle of the
// reflected rays and upright to `up`, with a field just wide enough for every
// ray and `margin` radians more each side, at the camera's own aspect. False
// when the rays spread too far for one camera.
export function mirror_aim(camera: THREE.PerspectiveCamera, eye: THREE.Vector3, rays: THREE.Vector3[], up: THREE.Vector3, margin: number): boolean {
  if (!rays.length) return false
  const mean = new THREE.Vector3()
  for (const r of rays) mean.add(r)
  if (mean.lengthSq() < 1e-12) return false
  camera.position.copy(eye)
  camera.up.copy(up)
  camera.lookAt(_target.copy(eye).add(mean.normalize()))
  // Then centre it on the rays' extent, which the mean leans off when one
  // mirror reflects further out than the others.
  let e = extent(camera, rays)
  if (!e) return false
  _target
    .copy(_forward)
    .addScaledVector(_right, (e.left + e.right) / 2)
    .addScaledVector(_up, (e.low + e.high) / 2)
    .normalize()
    .add(eye)
  camera.lookAt(_target)
  e = extent(camera, rays)
  if (!e) return false
  const across = Math.atan(Math.max(-e.left, e.right)) + margin,
    up_angle = Math.atan(Math.max(-e.low, e.high)) + margin
  if (across >= Math.PI / 2 - 0.05 || up_angle >= Math.PI / 2 - 0.05) return false
  const half = Math.atan(Math.max(Math.tan(up_angle), Math.tan(across) / camera.aspect))
  camera.fov = (2 * half * 180) / Math.PI
  camera.updateProjectionMatrix()
  camera.updateMatrixWorld(true)
  return true
}

// mirror_near: start an aimed camera's view, no nearer than `least`, where the
// plane its airframe is cut at first enters it, so three draws no mesh lying
// wholly before that plane (the panels, the glareshield and the nose, between
// the virtual eye and the glass): the cut would leave nothing of it. False
// when no part of the view reaches the plane. The view's depth on the plane is
// least on the line of sight that meets it soonest, which is at a corner.
const _corner = new THREE.Vector3()
export function mirror_near(camera: THREE.PerspectiveCamera, plane: THREE.Plane, least: number): boolean {
  const high = Math.tan((camera.fov * Math.PI) / 360),
    short = -plane.distanceToPoint(camera.position)
  let closing = 0
  for (const x of [-1, 1]) for (const y of [-1, 1]) closing = Math.max(closing, _corner.set(x * high * camera.aspect, y * high, -1).applyQuaternion(camera.quaternion).dot(plane.normal))
  if (short > 0 && closing <= 0) return false
  camera.near = Math.min(Math.max(least, short > 0 ? (0.999 * short) / closing : 0), 0.5 * camera.far)
  camera.updateProjectionMatrix()
  return true
}

// mirror_view: the matrix a face projects a world direction through to find it
// in a target `camera` drew: projection by view. A direction's w of 0 drops the
// translation, so how far the eye has flown since the draw does not matter.
export function mirror_view(camera: THREE.Camera, out: THREE.Matrix4): THREE.Matrix4 {
  return out.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse)
}

const _then = new THREE.Matrix4(),
  _now = new THREE.Matrix4()

// mirror_carried: the same for a target that rides with the jet. A direction
// now is taken into the jet's frame (the inverse of its turn `now`), back out
// into the world as the jet lay at the draw (`then`), and through the view
// drawn then.
export function mirror_carried(view: THREE.Matrix4, then: THREE.Quaternion, now: THREE.Quaternion, out: THREE.Matrix4): THREE.Matrix4 {
  _then.makeRotationFromQuaternion(then)
  _now.makeRotationFromQuaternion(now).transpose()
  return out.copy(view).multiply(_then).multiply(_now)
}

// mirror_lookup: where a world direction falls in a target, as texture
// co-ordinates from 0 to 1, by the face shader's own arithmetic; null behind
// the camera. Read by the tests alone: the shader's arithmetic, checked here.
export function mirror_lookup(view: THREE.Matrix4, direction: THREE.Vector3): [number, number] | null {
  const e = view.elements,
    x = direction.x,
    y = direction.y,
    z = direction.z
  const cx = e[0] * x + e[4] * y + e[8] * z,
    cy = e[1] * x + e[5] * y + e[9] * z,
    cw = e[3] * x + e[7] * y + e[11] * z
  if (cw <= 0) return null
  return [(cx / cw) * 0.5 + 0.5, (cy / cw) * 0.5 + 0.5]
}

// MirrorClock paces the updates on wall time, whatever the frame rate. A frame
// begins an update ("scene": the world and the jet are drawn), finishes one
// begun the frame before ("clouds": the march and its composite), or does
// neither. A stall does not queue a burst of updates.
export class MirrorClock {
  next = 0
  pending = false
  period: number
  private idle = true
  private used = -Infinity // the last frame they were in use
  private since = Infinity // when what they still show may have been drawn from
  constructor(rate = MIRROR_RATE) {
    this.period = 1000 / rate
  }
  step(now: number, clouds: boolean): 'scene' | 'clouds' | null {
    if (this.idle && now - this.used > MIRROR_STALE * 1000) this.since = now
    this.idle = false
    this.used = now
    if (this.pending) {
      this.pending = false
      return 'clouds'
    }
    if (now < this.next) return null
    this.next = now - this.next >= this.period ? now + this.period : this.next + this.period
    this.pending = clouds
    return 'scene'
  }
  // reset: the mirrors went out of use; the next frame they are wanted begins
  // an update at once.
  reset(): void {
    this.next = 0
    this.pending = false
    this.idle = true
  }
  // keeps answers whether what was drawn at `at` is still to be shown.
  keeps(at: number): boolean {
    return at >= this.since
  }
}

// mirror_plane_from: a plane in the world (n.x + w = 0) as the face reads it,
// from the eye at `eye`: the same normal, its offset moved so that n.p + w is
// the distance from it of the point p from the eye, written to `out`. Taken
// here in double precision, so the face never sees the world's kilometres.
export function mirror_plane_from(plane: THREE.Plane, eye: THREE.Vector3, out: THREE.Vector4): THREE.Vector4 {
  return out.set(plane.normal.x, plane.normal.y, plane.normal.z, plane.constant + plane.normal.dot(eye))
}

// mirror_material: the live face. It looks the eye's sight line, reflected off
// the face toward the eye, up in the world and in the airframe drawn for the
// mirror the fragment lies on (the plane it is nearest, a plane each: normal
// and offset from the eye, so that n.x + w is the distance from it of the
// point x from the eye, mirror_plane_from), and lays the airframe
// (premultiplied: cleared transparent, its edges resolved to their coverage)
// over the world. The targets hold display values, so the face writes them
// out unconverted at the glass's share.
// It works from the eye, never in the world's own co-ordinates: the jet flies
// kilometres up, where single precision steps a millimetre, five times the
// face's lift off the model's glass, and the face tore through the glass and
// its reflection shimmered (#1). The model-view matrix, made in double
// precision, takes the face to the eye's frame; the sight line reflects there
// and turns back to the world's axes by the view's rotation alone.
export function mirror_material(side: THREE.Side): THREE.ShaderMaterial {
  const uniforms: Record<string, THREE.IUniform> = { tWorld: { value: null }, uWorld: { value: new THREE.Matrix4() }, uGain: { value: MIRROR_GAIN } }
  for (let k = 0; k < MIRROR_PIECES; k++) {
    uniforms[`tJet${k}`] = { value: null }
    uniforms[`uJet${k}`] = { value: new THREE.Matrix4() }
    uniforms[`uPlane${k}`] = { value: new THREE.Vector4(0, 1, 0, 1e9) }   // no mirror: a plane no face is near
  }
  return new THREE.ShaderMaterial({
    side,
    uniforms,
    vertexShader: `varying vec3 vView, vNormal;
      void main(){ vec4 at=modelViewMatrix*vec4(position,1.0); vView=at.xyz; vNormal=normalMatrix*normal; gl_Position=projectionMatrix*at; }`,
    fragmentShader: `uniform sampler2D tWorld, tJet0, tJet1, tJet2; uniform mat4 uWorld, uJet0, uJet1, uJet2; uniform vec4 uPlane0, uPlane1, uPlane2; uniform float uGain;
      varying vec3 vView, vNormal;
      vec2 at(mat4 view, vec3 r){ vec4 c=view*vec4(r,0.0); return c.w>0.0?clamp(c.xy/c.w*0.5+0.5,0.0,1.0):vec2(0.5); }
      vec3 world(vec3 d){ return (vec4(d,0.0)*viewMatrix).xyz; }   // a direction in the eye's frame, in the world's axes: the view's rotation transposed
      float off(vec4 plane, vec3 p){ return abs(dot(plane.xyz,p)+plane.w); }
      void main(){
        vec3 v=normalize(vView), n=normalize(vNormal);
        if(dot(n,v)>0.0) n=-n;   // the side toward the eye, whichever way the model wound the face
        vec3 r=world(reflect(v,n)), p=world(vView);
        float d0=off(uPlane0,p), d1=off(uPlane1,p), d2=off(uPlane2,p);
        vec4 jet=d0<=d1&&d0<=d2?texture2D(tJet0,at(uJet0,r)):d1<=d2?texture2D(tJet1,at(uJet1,r)):texture2D(tJet2,at(uJet2,r));
        gl_FragColor=vec4((jet.rgb+texture2D(tWorld,at(uWorld,r)).rgb*(1.0-jet.a))*uGain,1.0); }`,
  })
}
