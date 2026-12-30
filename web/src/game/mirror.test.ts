// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { DirectionalLight, BoxGeometry, Mesh, MeshStandardMaterial, PerspectiveCamera, Scene } from 'three/src/Three.js'
import { WebGLShadowMap } from 'three/src/renderers/webgl/WebGLShadowMap.js'
import { describe, expect, it } from 'vitest'
import {
  MIRROR_HEIGHT,
  MIRROR_MARGIN,
  MIRROR_NEAR,
  MIRROR_PIECES,
  MIRROR_RATE,
  MIRROR_STALE,
  MIRROR_WIDTH,
  MirrorClock,
  mirror_aim,
  mirror_carried,
  mirror_live,
  mirror_lookup,
  mirror_material,
  mirror_near,
  mirror_normal,
  mirror_pieces,
  mirror_plane_from,
  mirror_setting,
  mirror_view,
  mirror_virtual,
} from './mirror'

const D2R = Math.PI / 180

// engine.ts cannot be imported (WebGL at module scope): its mirror wiring is
// read from its source, and lift cuts one top-level function out.
const source = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8') // AIR_ENGINE_SOURCE: a negative control's scratch copy
function lift(name: string): string {
  const start = source.indexOf(`function ${name}(`)
  expect(start, `${name} in engine.ts`).toBeGreaterThan(0)
  const rest = source.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  return end ? rest.slice(0, end.index + 1) : rest
}

// A direction `az` degrees round from `forward` toward `right` and `el` up.
function bearing(forward: THREE.Vector3, right: THREE.Vector3, up: THREE.Vector3, az: number, el: number): THREE.Vector3 {
  return forward
    .clone()
    .multiplyScalar(Math.cos(el * D2R) * Math.cos(az * D2R))
    .addScaledVector(right, Math.cos(el * D2R) * Math.sin(az * D2R))
    .addScaledVector(up, Math.sin(el * D2R))
    .normalize()
}

describe('a flat mirror shows the scene from the eye reflected across it', () => {
  // A mirror 0.4 m ahead of and above the eye, tilted to face it, as the bow's centre one.
  const eye = new THREE.Vector3(0.3, 1.2, -0.1)
  const point = new THREE.Vector3(0.3, 1.6, -0.5),
    normal = new THREE.Vector3(0, -0.4, 1).normalize()
  const virtual = mirror_virtual(eye, point, normal, new THREE.Vector3())
  it('lies as far beyond the plane as the eye lies before it', () => {
    const before = eye.clone().sub(point).dot(normal),
      beyond = virtual.clone().sub(point).dot(normal)
    expect(before).toBeGreaterThan(0.1)
    expect(beyond).toBeCloseTo(-before, 12)
    // and straight across: the line between them is the normal
    expect(virtual.clone().sub(eye).normalize().dot(normal)).toBeCloseTo(-1, 12)
  })
  it('sees through each point of the glass along the sight line reflected there, at the angle it met', () => {
    for (const p of [point, point.clone().add(new THREE.Vector3(0.08, 0, 0)), point.clone().add(new THREE.Vector3(-0.05, 0.01, 0.004))]) {
      const onto = p.clone().addScaledVector(normal, -p.clone().sub(point).dot(normal)) // on the plane
      const sight = onto.clone().sub(eye).normalize()
      const reflected = sight.clone().addScaledVector(normal, -2 * sight.dot(normal))
      const seen = onto.clone().sub(virtual).normalize()
      expect(seen.angleTo(reflected)).toBeLessThan(1e-9)
    }
  })
})

describe('the mirrors are set as a pilot sets them', () => {
  it('the centre one dead aft and 13 degrees up, over the headrest, each side one level and 20 degrees out to its own side', () => {
    const centre = mirror_setting(0.02)
    expect(centre.x).toBeCloseTo(-Math.cos(13 * D2R), 12)
    expect(centre.y).toBeCloseTo(Math.sin(13 * D2R), 12)
    expect(centre.z).toBe(0)
    const right = mirror_setting(0.37),
      left = mirror_setting(-0.37)
    expect(right.x).toBeCloseTo(-Math.cos(20 * D2R), 12)
    expect(right.y).toBe(0)
    expect(right.z).toBeCloseTo(Math.sin(20 * D2R), 12)
    expect(left.z).toBeCloseTo(-Math.sin(20 * D2R), 12)
    expect(left.y).toBe(0)
  })
  it('turns a mirror to the normal that sends the sight line to its centre along its setting', () => {
    const eye = new THREE.Vector3(0.1, 1.3, 0),
      centre = new THREE.Vector3(0.45, 1.25, 0.4)
    const toward = new THREE.Vector3(-0.9, 0.05, 0.3).normalize()
    const n = mirror_normal(eye, centre, toward, new THREE.Vector3())
    const sight = centre.clone().sub(eye).normalize()
    const sent = sight.clone().addScaledVector(n, -2 * sight.dot(n))
    expect(sent.angleTo(toward)).toBeLessThan(1e-9)
    expect(n.dot(eye.clone().sub(centre))).toBeGreaterThan(0) // it faces the eye
  })
})

describe('a face is split into its separate mirrors', () => {
  it('joins triangles that share a vertex, and lists each mirror largest first', () => {
    // a quad (0-3), a lone triangle (10-12), and a strip of three triangles (20-24)
    const pieces = mirror_pieces([0, 1, 2, 2, 1, 3, 10, 11, 12, 20, 21, 22, 22, 21, 23, 23, 22, 24])
    expect(pieces).toEqual([
      [20, 21, 22, 23, 24],
      [0, 1, 2, 3],
      [10, 11, 12],
    ])
  })
  it('keeps one mirror whole however its triangles are ordered', () => {
    expect(mirror_pieces([5, 6, 7, 1, 2, 3, 3, 4, 5])).toEqual([[1, 2, 3, 4, 5, 6, 7]])
  })
})

describe('the rear view is aimed over the rays the faces reflect', () => {
  // The cockpit model's three mirrors, seen from its eye: the left reflects 26
  // to 30 degrees left of dead aft and 13 down to 6 up, the centre 8 left to 14
  // right and 7 to 11 up, the right 16 to 20 right and 11 down to 7 up. Their
  // rays' mean lies about 3 degrees off the middle of their extent.
  const eye = new THREE.Vector3(5, 2000, -3)
  const aft = new THREE.Vector3(1, 0, 0),
    up = new THREE.Vector3(0, 1, 0),
    right = new THREE.Vector3(0, 0, 1)
  const rays: THREE.Vector3[] = []
  const face = (az0: number, az1: number, el0: number, el1: number) => {
    for (let i = 0; i <= 5; i++) for (let j = 0; j <= 5; j++) rays.push(bearing(aft, right, up, az0 + ((az1 - az0) * i) / 5, el0 + ((el1 - el0) * j) / 5))
  }
  face(-30, -26, -13, 6)
  face(-8, 14, 7, 11)
  face(16, 20, -11, 7)
  const aimed = () => {
    const camera = new THREE.PerspectiveCamera(30, MIRROR_WIDTH / MIRROR_HEIGHT, 3, 130000)
    expect(mirror_aim(camera, eye, rays, up, MIRROR_MARGIN)).toBe(true)
    return camera
  }

  it('sees every ray, clear of the target border', () => {
    const view = mirror_view(aimed(), new THREE.Matrix4())
    for (const r of rays) {
      const uv = mirror_lookup(view, r)!
      expect(uv).not.toBeNull()
      for (const c of uv) {
        expect(c).toBeGreaterThan(0.02)
        expect(c).toBeLessThan(0.98)
      }
    }
  })
  it('is no wider than the rays and the margin need', () => {
    // The outermost ray lies the margin inside the edge on the axis that binds,
    // in the camera's own tangents (an off-axis ray stands higher on the target
    // by the cosine of how far round it is).
    const camera = aimed(),
      half = (camera.fov / 2) * D2R
    const forward = new THREE.Vector3(0, 0, -1).applyQuaternion(camera.quaternion),
      across = new THREE.Vector3(1, 0, 0).applyQuaternion(camera.quaternion),
      upward = new THREE.Vector3(0, 1, 0).applyQuaternion(camera.quaternion)
    let x = 0,
      y = 0
    for (const r of rays) {
      x = Math.max(x, Math.abs(r.dot(across) / r.dot(forward)))
      y = Math.max(y, Math.abs(r.dot(upward) / r.dot(forward)))
    }
    const needed = Math.max(Math.atan(y) + MIRROR_MARGIN, Math.atan(Math.tan(Math.atan(x) + MIRROR_MARGIN) / camera.aspect))
    expect(half).toBeCloseTo(needed, 9)
    expect(half).toBeLessThan(16 * D2R)
  })
  it('holds 12 target pixels a degree at its middle', () => {
    const camera = aimed()
    const density = (MIRROR_HEIGHT / 2 / Math.tan((camera.fov / 2) * D2R)) * D2R
    expect(density).toBeGreaterThan(12)
  })
  it('stands upright to the jet and looks along the middle of the rays', () => {
    const camera = aimed()
    const forward = new THREE.Vector3(0, 0, -1).applyQuaternion(camera.quaternion)
    const middle = bearing(aft, right, up, -5, -1)
    expect(forward.angleTo(middle)).toBeLessThan(1.5 * D2R)
    expect(new THREE.Vector3(1, 0, 0).applyQuaternion(camera.quaternion).dot(up)).toBeCloseTo(0, 9)
  })
  it('widens by the margin it is given', () => {
    const tight = new THREE.PerspectiveCamera(30, MIRROR_WIDTH / MIRROR_HEIGHT, 3, 130000),
      loose = tight.clone()
    mirror_aim(tight, eye, rays, up, MIRROR_MARGIN)
    mirror_aim(loose, eye, rays, up, MIRROR_MARGIN + 10 * D2R)
    expect(loose.fov - tight.fov).toBeCloseTo(20, 0)
  })
  it('refuses rays spread past one camera', () => {
    const camera = new THREE.PerspectiveCamera(30, 2, 3, 130000)
    expect(mirror_aim(camera, eye, [aft, aft.clone().negate().add(up.clone().multiplyScalar(0.1)).normalize()], up, MIRROR_MARGIN)).toBe(false)
    expect(mirror_aim(camera, eye, [], up, MIRROR_MARGIN)).toBe(false)
    // one ray dead behind the rest: its tangents read small, but it cannot be seen
    expect(mirror_aim(camera, eye, [...rays, aft.clone().negate()], up, MIRROR_MARGIN)).toBe(false)
  })
  it('starts an airframe pass where the plane it is cut at first enters its view, so nothing wholly ahead of the glass is drawn and nothing past it is lost', () => {
    // a side mirror's: the glass 0.7 m aft of its virtual eye, turned 26 degrees out and 10 up
    for (const normal of [bearing(aft, right, up, 26, 10), bearing(aft, right, up, -26, -10), aft.clone()]) {
      const camera = new THREE.PerspectiveCamera(30, 1, MIRROR_NEAR, 60)
      const glass = new THREE.Plane().setFromNormalAndCoplanarPoint(normal, eye.clone().addScaledVector(aft, 0.7))
      mirror_aim(camera, eye, rays, up, MIRROR_MARGIN)
      expect(mirror_near(camera, glass, MIRROR_NEAR)).toBe(true)
      camera.updateMatrixWorld(true)
      const inverse = camera.projectionMatrixInverse, view = camera.matrixWorldInverse
      let least = Infinity
      for (let i = 0; i <= 40; i++) for (let j = 0; j <= 40; j++) {
        const far = new THREE.Vector3(i / 20 - 1, j / 20 - 1, 1).applyMatrix4(inverse).applyMatrix4(camera.matrixWorld)
        const met = glass.intersectLine(new THREE.Line3(eye, far), new THREE.Vector3())   // where this line of sight reaches the drawn side
        if (met) least = Math.min(least, -met.applyMatrix4(view).z)
      }
      expect(camera.near).toBeGreaterThan(MIRROR_NEAR)
      expect(least).toBeGreaterThanOrEqual(camera.near)   // all it draws lies past where it starts
      expect(least).toBeLessThan(camera.near * 1.01)   // and it starts no sooner than it must
      const frustum = new THREE.Frustum().setFromProjectionMatrix(new THREE.Matrix4().multiplyMatrices(camera.projectionMatrix, view))
      expect(frustum.intersectsSphere(new THREE.Sphere(eye.clone().addScaledVector(aft, 0.2), 0.1))).toBe(false)   // the panels, before the glass: not drawn
      expect(frustum.intersectsSphere(new THREE.Sphere(eye.clone().addScaledVector(aft, 1.5), 0.1))).toBe(true)   // the headrest, behind it
    }
    const camera = new THREE.PerspectiveCamera(30, 1, 5, 60)
    mirror_aim(camera, eye, rays, up, MIRROR_MARGIN)
    expect(mirror_near(camera, new THREE.Plane().setFromNormalAndCoplanarPoint(aft, eye.clone().addScaledVector(aft, 0.01)), MIRROR_NEAR)).toBe(true)
    expect(camera.near).toBe(MIRROR_NEAR)   // a glass at the eye: no nearer than the least
    expect(mirror_near(camera, new THREE.Plane().setFromNormalAndCoplanarPoint(aft, eye.clone().addScaledVector(aft, -1)), MIRROR_NEAR)).toBe(true)
    expect(camera.near).toBe(MIRROR_NEAR)   // an eye already past the plane
    expect(mirror_near(camera, new THREE.Plane().setFromNormalAndCoplanarPoint(aft.clone().negate(), eye.clone().addScaledVector(aft, -1)), MIRROR_NEAR)).toBe(false)   // a plane it looks away from: nothing to draw
  })
})

describe('a face finds a direction in the targets', () => {
  const camera = new THREE.PerspectiveCamera(40, 2, 3, 130000)
  camera.position.set(100, 3000, -50)
  camera.lookAt(100, 3000, 1000)
  camera.updateMatrixWorld(true)
  const view = mirror_view(camera, new THREE.Matrix4())
  const ahead = new THREE.Vector3(0, 0, 1)

  it('at the middle for the way the camera looks, and nowhere behind it', () => {
    const uv = mirror_lookup(view, ahead)!
    expect(uv[0]).toBeCloseTo(0.5, 9)
    expect(uv[1]).toBeCloseTo(0.5, 9)
    expect(mirror_lookup(view, ahead.clone().negate())).toBeNull()
  })
  it('by direction alone, wherever the eye has flown since', () => {
    const later = camera.clone()
    later.position.add(new THREE.Vector3(8, -3, 250))
    later.updateMatrixWorld(true)
    const d = new THREE.Vector3(0.2, 0.1, 1).normalize()
    expect(mirror_lookup(mirror_view(later, new THREE.Matrix4()), d)).toEqual(mirror_lookup(view, d))
  })
  it('in the jet layer, where a direction fixed to the jet was when drawn, however the jet has turned', () => {
    const then = new THREE.Quaternion().setFromEuler(new THREE.Euler(0.1, 0.4, -0.2))
    const turn = new THREE.Quaternion().setFromEuler(new THREE.Euler(0.3, -0.2, 1.1))
    const now = turn.clone().multiply(then)
    const fixed = new THREE.Vector3(0.1, -0.2, 1).normalize() // in the jet's frame
    const drawn = fixed.clone().applyQuaternion(then),
      seen = fixed.clone().applyQuaternion(now)
    const carried = mirror_carried(view, then, now, new THREE.Matrix4())
    const a = mirror_lookup(carried, seen)!,
      b = mirror_lookup(view, drawn)!
    expect(a[0]).toBeCloseTo(b[0], 9)
    expect(a[1]).toBeCloseTo(b[1], 9)
    // and the world layer would have lost it: the jet turned 1.1 radians
    expect(mirror_lookup(view, seen)?.[0] ?? 2).not.toBeCloseTo(b[0], 2)
  })
  it('in the jet layer, as the view itself while the jet has not turned', () => {
    const q = new THREE.Quaternion().setFromEuler(new THREE.Euler(0.5, 1, 0.25))
    const carried = mirror_carried(view, q, q, new THREE.Matrix4())
    for (let i = 0; i < 16; i++) expect(carried.elements[i]).toBeCloseTo(view.elements[i], 9)
  })
})

describe('the mirrors update thirty times a second on wall time', () => {
  // frames at `hz` for `seconds`, and what each did
  function run(hz: number, seconds: number, clouds: boolean, clock = new MirrorClock()) {
    const steps: (string | null)[] = []
    for (let i = 0; i < hz * seconds; i++) steps.push(clock.step(1000 + (i * 1000) / hz, clouds))
    return steps
  }

  it('at 60 frames a second, every other frame', () => {
    const steps = run(60, 2, false)
    expect(steps.filter((s) => s === 'scene').length).toBe(2 * MIRROR_RATE)
    expect(steps.slice(0, 6)).toEqual(['scene', null, 'scene', null, 'scene', null])
  })
  it('at 120 and 144 frames a second, still thirty', () => {
    expect(run(120, 2, false).filter((s) => s === 'scene').length).toBe(60)
    expect(Math.abs(run(144, 2, false).filter((s) => s === 'scene').length - 60)).toBeLessThanOrEqual(1)
  })
  it('with clouds, finishes each update on the frame after it began', () => {
    const steps = run(60, 2, true)
    expect(steps.filter((s) => s === 'scene').length).toBe(60)
    steps.forEach((s, i) => {
      if (s === 'scene') expect(steps[i + 1] ?? 'clouds').toBe('clouds')
      if (s === 'clouds') expect(steps[i - 1]).toBe('scene')
    })
  })
  it('queues no burst after a stall', () => {
    const clock = new MirrorClock()
    expect(clock.step(1000, false)).toBe('scene')
    expect(clock.step(3000, false)).toBe('scene') // two seconds without a frame
    expect(clock.step(3016, false)).toBeNull()
    expect(clock.step(3034, false)).toBe('scene')
  })
  it('begins at once when the mirrors come back into use', () => {
    const clock = new MirrorClock()
    clock.step(1000, true)
    clock.reset()
    expect(clock.step(1005, true)).toBe('scene')
  })
  // Dropped for its age, the picture gave way to the glass's clear sky and came back at every frame longer than 0.15 s.
  it('keeps the last picture through a frame of any length while the mirrors are in use, and one from before they were not for a while', () => {
    const clock = new MirrorClock()
    expect(clock.keeps(-Infinity)).toBe(false) // nothing drawn yet
    clock.step(1000, true)
    expect(clock.keeps(-Infinity)).toBe(false)
    clock.step(1300, true)
    clock.step(9300, true) // eight seconds without a frame
    expect(clock.keeps(1000)).toBe(true)
    clock.reset()
    clock.step(9300 + MIRROR_STALE * 1000, true) // off screen, and back
    expect(clock.keeps(1000)).toBe(true)
    clock.reset()
    clock.reset() // every frame they are off screen
    const back = 9301 + 2 * MIRROR_STALE * 1000
    clock.step(back, true)
    expect(clock.keeps(back - 1)).toBe(false)
    expect(clock.keeps(back)).toBe(true) // the update begun then
  })
  it('shows the glass alone only until it has a picture to keep, of the world and of the jet', () => {
    const shown: boolean[] = [], mirror = { clock: new MirrorClock(), pieces: [null], faces: [], jets: [{}, {}, {}], carried: { at: -Infinity, views: [], turn: null }, shown: { texture: null as object | null, view: null, at: -Infinity }, material: { uniforms: Object.fromEntries(['tWorld', 'uWorld', 'tJet0', 'tJet1', 'tJet2', 'uPlane0', 'uPlane1', 'uPlane2'].map((k) => [k, { value: { copy() {}, set() {} } }])) } }
    const state = { now: 0, seen: true }
    const frame = new Function('k', `const { mirror, state, MIRROR_PIECES }=k, MIRRORS_OFF=false, cfg={ view:"cockpit" }, performance={ now:()=>state.now }, renderer={ getRenderTarget:()=>null, setRenderTarget(){} }, ownship={ group:{ getWorldQuaternion(){} } }, _mirror_turn=null;
      const mirror_live=()=>true, mirror_seen=()=>state.seen, mirror_targets=()=>{}, cloud_active=()=>true, mirror_face_material=live=>k.shown.push(live);
      const mirror_scene=now=>{ mirror.carried.at=now; }, mirror_clouds=now=>{ mirror.shown.texture={}; mirror.shown.at=now; };
      ${lift('mirror_frame')}
      return (now,seen=true)=>{ state.now=now; state.seen=seen; mirror_frame(); return k.shown.at(-1); };`)({ mirror, state, shown, MIRROR_PIECES }) as (now: number, seen?: boolean) => boolean
    expect([1000, 1016, 1033].map((now) => frame(now))).toEqual([false, true, true]) // the scene, its clouds, and on
    expect([1400, 1800, 2900].map((now) => frame(now))).toEqual([true, true, true]) // frames of 0.4 s and more, the update half done or not
    expect([frame(3000, false), frame(4000)]).toEqual([false, true]) // the eye turned away, and back within MIRROR_STALE
    expect([frame(4100, false), frame(9000), frame(9016)]).toEqual([false, false, true])
    expect(source).toContain('if(cfg.view==="ddi"||cfg.view==="map"){ mirror.clock.reset(); return; }') // nor are they in use under a page that covers the screen
  })
})

describe('the mirrors are live only where they are seen and the setting allows', () => {
  it('in the cockpit view, above the lowest effects', () => {
    expect(mirror_live('cockpit', 1)).toBe(true)
    expect(mirror_live('cockpit', 3)).toBe(true)
    expect(mirror_live('cockpit', 0)).toBe(false)
    expect(mirror_live('map', 2)).toBe(false)
    expect(mirror_live('hud', 2)).toBe(false)
    expect(mirror_live('chase', 2)).toBe(false)
  })
})

describe('the live face', () => {
  const material = mirror_material(THREE.FrontSide)
  it('reflects the sight line off the side toward the eye', () => {
    expect(material.fragmentShader).toContain('if(dot(n,v)>0.0) n=-n;')
    expect(material.fragmentShader).toContain('vec3 r=world(reflect(v,n)), p=world(vView);')
  })
  it('works from the eye, never in the world co-ordinates kilometres up', () => {
    // the face placed and its normal turned by the model-view matrix three makes in double precision
    expect(material.vertexShader).toContain('vec4 at=modelViewMatrix*vec4(position,1.0); vView=at.xyz; vNormal=normalMatrix*normal; gl_Position=projectionMatrix*at;')
    for (const text of [material.vertexShader, material.fragmentShader]) {
      expect(text).not.toMatch(/\bmodelMatrix\b/)
      expect(text).not.toMatch(/\bcameraPosition\b/)
    }
    expect(material.fragmentShader).toContain('vec3 world(vec3 d){ return (vec4(d,0.0)*viewMatrix).xyz; }')
  })
  it("turns a direction in the eye's frame to the world's axes by the view's rotation transposed, as the face does", () => {
    const eye = new THREE.PerspectiveCamera()
    eye.position.set(120, 13000, -40)
    eye.rotation.set(0.3, -1.1, 0.2)
    eye.updateMatrixWorld(true)
    const e = eye.matrixWorldInverse.elements,
      d = new THREE.Vector3(0.2, -0.5, -0.84).normalize()
    // GLSL's vec4(d,0.0)*viewMatrix: the row vector times the column-major matrix, each result its dot with a column
    const w = [0, 1, 2].map((c) => d.x * e[c * 4] + d.y * e[c * 4 + 1] + d.z * e[c * 4 + 2])
    expect(new THREE.Vector3(...w).distanceTo(d.clone().applyQuaternion(eye.quaternion))).toBeLessThan(1e-12)
  })
  it('aims each reflected ray to a few microradians at 13 km, where working in the world turned it by milliradians from frame to frame', () => {
    // the face's sight line as the graphics card makes it, each product and sum rounded to single precision
    const f = Math.fround
    const times = (e: ArrayLike<number>, v: number[]) => [0, 1, 2].map((r) => [0, 1, 2, 3].reduce((sum, c) => f(sum + f(f(e[c * 4 + r]) * v[c])), 0))
    const angle = (a: number[], b: THREE.Vector3) => new THREE.Vector3(...a).normalize().angleTo(b.clone().normalize())
    let world = 0,
      eyed = 0
    for (const climb of [0, 0.00031, 0.00057, 0.00083]) { // the jet climbing a fraction of a millimetre a frame
      const jet = new THREE.Group()
      jet.position.set(120.37, 13004.2 + climb, -40.9)
      jet.rotation.set(0.04, 2.1, -0.07)
      const face = new THREE.Mesh(new THREE.PlaneGeometry(0.17, 0.04))
      face.position.set(0.53, 0.2, 0.01)
      face.rotation.set(0.2, -1.4, 0)
      const eye = new THREE.PerspectiveCamera()
      eye.position.set(0, 0.05, 0)
      jet.add(face, eye)
      jet.updateMatrixWorld(true)
      eye.lookAt(face.getWorldPosition(new THREE.Vector3()))
      jet.updateMatrixWorld(true)
      const camera = eye.getWorldPosition(new THREE.Vector3()).toArray().map(f)
      for (const [x, y] of [[-0.08, 0.02], [0.08, -0.02], [0.01, 0.003]]) {
        const p = [f(x), f(y), 0, 1], truly = new THREE.Vector3(x, y, 0).applyMatrix4(face.matrixWorld)
        const placed = times(face.matrixWorld.elements, p) // the old face: the world position, kilometres up, less the camera's
        world = Math.max(world, angle([0, 1, 2].map((i) => f(placed[i] - camera[i])), truly.clone().sub(eye.getWorldPosition(new THREE.Vector3()))))
        const view = new THREE.Matrix4().multiplyMatrices(eye.matrixWorldInverse, face.matrixWorld) // the new: from the model-view matrix, made in double precision
        eyed = Math.max(eyed, angle(times(view.elements, p), truly.clone().applyMatrix4(eye.matrixWorldInverse)))
      }
    }
    expect(world).toBeGreaterThan(2e-4) // the flicker
    expect(eyed).toBeLessThan(1e-5)
  })
  it('reads each plane from the eye, its numbers the cockpit size however high the jet flies', () => {
    const eye = new THREE.Vector3(120.37, 13004.2, -40.9)
    const plane = new THREE.Plane().setFromNormalAndCoplanarPoint(new THREE.Vector3(0.1, -0.6, 0.79).normalize(), new THREE.Vector3(120.6, 13004.6, -41.3))
    const from = mirror_plane_from(plane, eye, new THREE.Vector4())
    for (const point of [new THREE.Vector3(120.55, 13004.5, -41.2), new THREE.Vector3(120.6, 13004.6, -41.3), eye]) {
      const p = point.clone().sub(eye)
      expect(from.x * p.x + from.y * p.y + from.z * p.z + from.w).toBeCloseTo(plane.distanceToPoint(point), 9)
    }
    expect(Math.abs(from.w)).toBeLessThan(1) // the eye's distance from the plane, where the world's offset is kilometres
    expect(Math.abs(plane.constant)).toBeGreaterThan(1000)
    expect(lift('mirror_frame')).toContain('mirror_plane_from(_mirror_plane,camera.position,u["uPlane"+k].value);')
  })
  it('takes the airframe drawn for the mirror whose plane the fragment lies on', () => {
    expect(material.fragmentShader).toContain('float off(vec4 plane, vec3 p){ return abs(dot(plane.xyz,p)+plane.w); }')
    expect(material.fragmentShader).toContain('float d0=off(uPlane0,p), d1=off(uPlane1,p), d2=off(uPlane2,p);')
    expect(material.fragmentShader).toContain(
      'vec4 jet=d0<=d1&&d0<=d2?texture2D(tJet0,at(uJet0,r)):d1<=d2?texture2D(tJet1,at(uJet1,r)):texture2D(tJet2,at(uJet2,r));',
    )
    for (let k = 0; k < MIRROR_PIECES; k++) expect(material.uniforms[`uPlane${k}`].value.w).toBe(1e9) // unset, no face is near it
  })
  it('lays the airframe over the world, premultiplied, at the glass share, unconverted', () => {
    expect(material.fragmentShader).toContain('gl_FragColor=vec4((jet.rgb+texture2D(tWorld,at(uWorld,r)).rgb*(1.0-jet.a))*uGain,1.0);')
    expect(material.fragmentShader).not.toContain('#include')
    expect(material.uniforms.uGain.value).toBeCloseTo(Math.pow(0.88, 1 / 2.2), 12)
  })
})

describe('the engine draws the mirrors', () => {
  it("lays each live glass on its glass's outline from the points file, a hair off it, or a rectangle of its size where none is given", () => {
    const node = new THREE.Group(), root = new THREE.Group()
    root.add(node)
    const right = new THREE.Vector3(0, 0.6, 0.8), up = new THREE.Vector3(0, 0.8, -0.6), normal = new THREE.Vector3().crossVectors(right, up)
    const r = 0.00635, outline = [...Array(12).keys()].map((k) => { const a = (k / 12) * 2 * Math.PI, y = Math.sin(a) >= 0 ? 0.08 : -0.08; return [r * Math.cos(a), y + r * Math.sin(a)] }) // a stadium, its ends half round
    const at = [0.4, 0.3, -0.2]
    const points = { cockpit: { mirrors: [
      { at, normal: normal.toArray(), right: right.toArray(), up: up.toArray(), size: [2 * r, 0.16 + 2 * r], outline, joint: 'canopy_gone' },
      { at, normal: normal.toArray(), right: right.toArray(), up: up.toArray(), size: [0.18, 0.03], joint: 'canopy_gone' },
    ] } }
    new Function('THREE', 'PIT_NEW_POINTS', 'pit_new', 'mirror_mats', 'LAYER_OWN', 'mirror_faces_find', 'mirror_set', 'ownship', `const mirror_env=null; ${lift('pit_mirrors').replace(/ as any/g, '')}\npit_mirrors();`)(
      THREE, points, { fitted: { nodes: new Map([['canopy_gone', node]]), root } }, [], 1, () => {}, () => {}, { group: null })
    const [glass, plain] = node.children as THREE.Mesh[]
    root.updateMatrixWorld(true)
    const placed = (mesh: THREE.Mesh) => Array.from({ length: mesh.geometry.attributes.position.count }, (_, i) => new THREE.Vector3().fromBufferAttribute(mesh.geometry.attributes.position as THREE.BufferAttribute, i).applyMatrix4(mesh.matrixWorld))
    const corner = (x: number, y: number) => new THREE.Vector3(...at).addScaledVector(right, x).addScaledVector(up, y).addScaledVector(normal, 0.0002)
    const laid = placed(glass)
    expect(laid.length).toBe(outline.length)
    for (const [x, y] of outline) expect(Math.min(...laid.map((p) => p.distanceTo(corner(x, y))))).toBeLessThan(1e-6) // three may take them in either winding, in single precision
    for (const [x, y] of [[0.09, 0.015], [-0.09, 0.015], [0.09, -0.015], [-0.09, -0.015]]) expect(Math.min(...placed(plain).map((p) => p.distanceTo(corner(x, y))))).toBeLessThan(1e-6)
  })

  it("draws the player's own opaque meshes in the mirrors as well as the cockpit pass, but nothing see-through, nor the mirrors' faces, nor another jet's", () => {
    const layer_own_group = new Function('LAYER_OWN', 'LAYER_MIRROR', `${lift('layer_own_group')}\n${lift('mirror_drawn')}\nreturn layer_own_group;`)(1, 2) as (g: THREE.Object3D) => void
    const opaque = new THREE.MeshStandardMaterial(),
      glass = new THREE.MeshStandardMaterial({ transparent: true })
    const jet = () => {
      const g = new THREE.Group(),
        holder = new THREE.Group()
      const paint = new THREE.Mesh(new THREE.BoxGeometry(), opaque),
        canopy = new THREE.Mesh(new THREE.BoxGeometry(), [opaque, glass]), // a frame and its panes in one mesh
        vapour = new THREE.Mesh(new THREE.BoxGeometry(), glass),
        face = new THREE.Mesh(new THREE.PlaneGeometry(), opaque),
        lights = new THREE.Points()
      face.name = 'mirror_0'
      holder.add(paint, canopy, vapour, face, lights)
      g.add(holder)
      return { g, holder, paint, canopy, vapour, face, lights }
    }
    const own = jet()
    own.g.userData.player = true
    layer_own_group(own.g)
    expect(own.paint.layers.mask).toBe((1 << 1) | (1 << 2))
    for (const o of [own.g, own.holder, own.canopy, own.vapour, own.face, own.lights]) expect(o.layers.mask).toBe(1 << 1)
    layer_own_group(own.g) // run again as children join: the same
    expect(own.paint.layers.mask).toBe((1 << 1) | (1 << 2))
    expect(own.face.layers.mask).toBe(1 << 1)
    const other = jet()
    layer_own_group(other.g)
    expect(other.paint.layers.mask).toBe(1 << 1)
  })

  type Piece = { mesh: THREE.Mesh; points: THREE.Vector3[]; centre: THREE.Vector3; normal: THREE.Vector3 }
  const finder = (mirror: { faces: unknown[]; pieces: Piece[]; material: unknown }, glass: THREE.Material) =>
    new Function('THREE', 'mirror', 'mirror_mats', 'mirror_material', 'mirror_pieces', 'MIRROR_PIECES', `${lift('mirror_faces_find')} return mirror_faces_find;`)(
      THREE,
      mirror,
      [glass],
      mirror_material,
      mirror_pieces,
      MIRROR_PIECES,
    ) as (m: THREE.Object3D) => void

  it('reads the mirrors from the silvered glass alone, on a mesh that carries other materials too', () => {
    const glass = new THREE.MeshStandardMaterial(),
      paint = new THREE.MeshStandardMaterial()
    const geometry = new THREE.BufferGeometry()
    // a painted triangle, then two separate glass triangles facing +x
    geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array([0, 0, 0, 1, 0, 0, 0, 1, 0, 5, 5, 5, 5, 6, 5, 5, 5, 6, 5, 9, 9, 5, 10, 9, 5, 9, 10]), 3))
    geometry.setAttribute('normal', new THREE.BufferAttribute(new Float32Array([0, 0, 1, 0, 0, 1, 0, 0, 1, 1, 0, 0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 1, 0, 0]), 3))
    geometry.setIndex([0, 1, 2, 3, 4, 5, 6, 7, 8])
    geometry.addGroup(0, 3, 0)
    geometry.addGroup(3, 6, 1)
    const shared = [paint, glass],
      mesh = new THREE.Mesh(geometry, shared)
    const mirror = { faces: [] as { mesh: THREE.Mesh; index: number }[], pieces: [] as Piece[], material: null }
    const model = new THREE.Group()
    model.add(mesh)
    finder(mirror, glass)(model)
    expect(mirror.faces.length).toBe(1)
    expect(mirror.faces[0].index).toBe(1)
    expect(mirror.pieces.length).toBe(2)
    expect(mirror.pieces[0].points.map((p) => p.toArray())).toEqual([
      [5, 5, 5],
      [5, 6, 5],
      [5, 5, 6],
    ])
    mirror.pieces[0].centre.toArray().forEach((c, i) => expect(c).toBeCloseTo([5, 16 / 3, 16 / 3][i], 6))
    expect(mirror.pieces[1].normal.toArray()).toEqual([1, 0, 0])
    expect(mesh.material).not.toBe(shared) // its own list: switching it to the live face leaves other jets' glass alone
    expect(mirror.material).not.toBeNull()
  })

  it('keeps the largest mirrors when a face holds more than it draws for', () => {
    const glass = new THREE.MeshStandardMaterial(),
      at: number[] = [],
      triangles: number[] = []
    // four separate mirrors of 3, 4, 5 and 6 vertices (fans)
    for (const [k, size] of [3, 4, 5, 6].entries()) {
      const base = at.length / 3
      for (let i = 0; i < size; i++) at.push(10 * k + i, i % 2, 0)
      for (let i = 1; i + 1 < size; i++) triangles.push(base, base + i, base + i + 1)
    }
    const geometry = new THREE.BufferGeometry()
    geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(at), 3))
    geometry.setAttribute('normal', new THREE.BufferAttribute(new Float32Array(at.map((_, i) => (i % 3 === 2 ? 1 : 0))), 3))
    geometry.setIndex(triangles)
    const mirror = { faces: [] as unknown[], pieces: [] as Piece[], material: null }
    const model = new THREE.Group()
    model.add(new THREE.Mesh(geometry, glass))
    finder(mirror, glass)(model)
    expect(mirror.pieces.map((p) => p.points.length)).toEqual([6, 5, 4])
  })

  it('sets each mirror from the eye, out of the model quantisation, sending the sight line to it along its setting, and setting it again turns nothing', () => {
    // Two mirrors in one quantised mesh, 0.4 m ahead of the eye, one in the middle and one 0.37 m right, both
    // facing straight back at first; the jet flies a turned frame.
    const quad = (x: number, y: number, z: number) => [x - 0.08, y - 0.02, z, x + 0.08, y - 0.02, z, x + 0.08, y + 0.02, z, x - 0.08, y + 0.02, z]
    const at = [...quad(0, 1.45, 0.4), ...quad(0.37, 1.15, 0.4)]
    const scale = 0.5 // the quantised range spans +-2 m
    const geometry = new THREE.BufferGeometry()
    geometry.setAttribute('position', new THREE.BufferAttribute(new Int16Array(at.map((c) => Math.round((c * scale) * 32767))), 3, true))
    geometry.setAttribute('normal', new THREE.BufferAttribute(new Int8Array(at.map((_, i) => (i % 3 === 2 ? -127 : 0))), 3, true))
    geometry.setIndex([0, 1, 2, 0, 2, 3, 4, 5, 6, 4, 6, 7])
    const glass = new THREE.MeshStandardMaterial(),
      mesh = new THREE.Mesh(geometry, glass)
    mesh.scale.setScalar(1 / scale)
    // the jet's frame: forward x, up y, right z; the mesh is laid in it with the mirrors' backs toward +z... turned so they face the eye at x=0
    const g = new THREE.Group()
    g.position.set(200, 3000, -40)
    g.rotation.set(0.3, -1.2, 0.1)
    const holder = new THREE.Group()
    holder.rotation.y = -Math.PI / 2 // model z (toward the mirrors) becomes the jet's forward x; model x becomes the jet's right z
    holder.add(mesh)
    g.add(holder)
    g.updateMatrixWorld(true)
    g.userData.eye = { x: 0, y: 1.3 }
    type Piece = { mesh: THREE.Mesh; vertices: number[]; points: THREE.Vector3[]; normals: THREE.Vector3[]; centre: THREE.Vector3; normal: THREE.Vector3 }
    const mirror = { faces: [] as unknown[], pieces: [] as Piece[], material: null }
    new Function('THREE', 'mirror', 'mirror_mats', 'mirror_material', 'mirror_pieces', 'MIRROR_PIECES', `${lift('mirror_faces_find')} return mirror_faces_find;`)(
      THREE,
      mirror,
      [glass],
      mirror_material,
      mirror_pieces,
      MIRROR_PIECES,
    )(holder)
    expect(mirror.pieces.length).toBe(2)
    const temporaries = [new THREE.Matrix3(), new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3()]
    const plane_of = new Function('THREE', 'mirror_virtual', '_mirror_normals', '_mirror_point', '_mirror_normal', '_mirror_mean', `${lift('mirror_plane')} return mirror_plane;`)(
      THREE,
      mirror_virtual,
      ...temporaries,
    )
    const set = new Function('THREE', 'mirror', 'mirror_plane', 'mirror_setting', 'mirror_normal', 'D2R', `${lift('mirror_set')} return mirror_set;`)(
      THREE,
      mirror,
      plane_of,
      mirror_setting,
      mirror_normal,
      Math.PI / 180,
    ) as (g: THREE.Object3D) => void
    set(g)
    expect(geometry.attributes.position.array).toBeInstanceOf(Float32Array) // out of the quantisation
    const eye = g.localToWorld(new THREE.Vector3(0, 1.3, 0)),
      turn = g.getWorldQuaternion(new THREE.Quaternion())
    const sends = () =>
      mirror.pieces.map((piece) => {
        const centre = piece.centre.clone().applyMatrix4(mesh.matrixWorld)
        const plane = new THREE.Plane()
        plane_of(piece, eye, plane, new THREE.Vector3())
        const sight = centre.clone().sub(eye).normalize()
        return { sent: sight.addScaledVector(plane.normal, -2 * sight.dot(plane.normal)), across: g.worldToLocal(centre.clone()).z }
      })
    for (const { sent, across } of sends()) expect(sent.angleTo(mirror_setting(across).applyQuaternion(turn))).toBeLessThan(1e-4)
    // the vertices moved with it: every one of a mirror still lies on its plane, and a second setting turns nothing
    const before = Array.from(geometry.attributes.position.array)
    set(g)
    expect(Array.from(geometry.attributes.position.array)).toEqual(before)
    for (const piece of mirror.pieces) {
      const p = new THREE.Plane().setFromNormalAndCoplanarPoint(piece.normal, piece.centre)
      for (const v of piece.vertices) expect(p.distanceToPoint(new THREE.Vector3().fromBufferAttribute(geometry.attributes.position as THREE.BufferAttribute, v))).toBeCloseTo(0, 6)
    }
  })

  it('finds a mirror plane with its normal toward the eye, and the eye mirrored across it', () => {
    const mesh = new THREE.Mesh(new THREE.BufferGeometry())
    mesh.position.set(100, 2000, -50)
    mesh.rotation.set(0.2, 1.1, -0.3)
    const piece = { mesh, centre: new THREE.Vector3(0.1, 0.2, 0.3), normal: new THREE.Vector3(0, 0, 1) }
    const plane_of = new Function(
      'THREE',
      'mirror_virtual',
      '_mirror_normals',
      '_mirror_point',
      '_mirror_normal',
      '_mirror_mean',
      `${lift('mirror_plane')} return mirror_plane;`,
    )(THREE, mirror_virtual, new THREE.Matrix3(), new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3()) as (
      piece: unknown,
      eye: THREE.Vector3,
      plane: THREE.Plane,
      out: THREE.Vector3,
    ) => THREE.Vector3
    mesh.updateMatrixWorld(true)
    const centre = piece.centre.clone().applyMatrix4(mesh.matrixWorld),
      facing = new THREE.Vector3(0, 0, 1).transformDirection(mesh.matrixWorld)
    for (const side of [1, -1]) {
      const eye = centre.clone().addScaledVector(facing, side * 0.45).add(new THREE.Vector3(0.05, -0.1, 0.02))
      const plane = new THREE.Plane(),
        virtual = plane_of(piece, eye, plane, new THREE.Vector3())
      expect(plane.distanceToPoint(centre)).toBeCloseTo(0, 9)
      expect(plane.distanceToPoint(eye)).toBeGreaterThan(0) // the eye's side is the side the jet pass keeps
      expect(plane.distanceToPoint(virtual)).toBeCloseTo(-plane.distanceToPoint(eye), 9)
    }
  })

  it('draws the world from the virtual eyes mean, and each mirror airframe from its own virtual eye, cut at its glass', () => {
    const scene = lift('mirror_scene')
    expect(scene).toContain('if(!mirror_aim(cam,centre,rays,up,mirror.margin)) return;')
    expect(scene).toContain('renderer.clippingPlanes=[planes[k]]; renderer.render(scene,piece_cam); renderer.clippingPlanes=[];')
    expect(scene).toContain('planes.push(plane.clone().translate(plane.normal.clone().multiplyScalar(MIRROR_CLEAR)));') // cut short of the glass, toward the eye
    expect(scene).toContain('mirror_aim(piece_cam,at,')
    expect(scene).toContain('||!mirror_near(piece_cam,planes[k],MIRROR_NEAR)){ renderer.clear(true,false,false); continue; }') // and its view starts there
    // the jet's own airframe and cockpit (layer_own_group puts them on LAYER_MIRROR), once the exterior is there
    expect(scene).toContain('const jet=!!g.userData.exterior,')
    expect(scene).toContain('piece_cam.layers.set(LAYER_MIRROR);')
    // without walking the scene to place its objects again, which the frame's world pass has done
    expect(scene).toMatch(/scene\.matrixWorldAutoUpdate=false;[\s\S]*renderer\.render\(scene,cam\);[\s\S]*renderer\.render\(scene,piece_cam\);[\s\S]*scene\.matrixWorldAutoUpdate=placed;/)
  })

  it('draws them after the world and before the cockpit pass that shows their faces', () => {
    const frame = lift('render_frame')
    const world = frame.lastIndexOf('renderer.render(scene,camera);')
    expect(frame.indexOf('mirror_frame();')).toBeGreaterThan(world)
    expect(frame.indexOf('mirror_frame();')).toBeLessThan(frame.indexOf('renderer.render(scene,cockpit_cam);'))
  })
})

describe("the sun's shadow map is drawn once a frame", () => {
  it('the engine draws it at the frame first pass over the scene, and leaves three to redraw it nowhere', () => {
    expect(source).toContain('\nrenderer.shadowMap.autoUpdate=false;\n')
    const frame = lift('render_frame')
    const asked = frame.indexOf('renderer.shadowMap.needsUpdate=true;')
    expect(asked).toBeGreaterThan(0)
    expect(asked).toBeLessThan(frame.indexOf('renderer.render('))
    // and the detailed cockpit's own sun (#302) draws its map once more, in the cockpit's pass, nowhere else
    const cockpit = lift('pit_new_light')
    expect(cockpit).toMatch(/pit_sun\.visible=true; renderer\.shadowMap\.needsUpdate=true;/)
    // the carrier's own map (ship_shade, which ship_draw draws when its picture changes) is drawn through a camera on
    // her layer alone, which gathers her own light and never the sun
    const ship = lift('ship_draw')
    expect(ship).toMatch(/renderer\.shadowMap\.needsUpdate=true; renderer\.setRenderTarget\(ship_scratch\); renderer\.render\(scene,ship_camera\);/)
    expect(source).toMatch(/ship_camera\.layers\.set\(LAYER_SHIP\);/)
    // the mirrors' world pass draws it first where the eye's view left her out: she casts into no other map
    const mirrored = lift('mirror_scene')
    const drawn = mirrored.indexOf('ships_each(()=>{ if(!ship_uniforms.ship_on.value) ship_shade(cam); });')
    expect(drawn).toBeGreaterThan(0)
    expect(drawn).toBeLessThan(mirrored.indexOf('renderer.render(scene,cam);'))
    // and the developer's stage measure redraws it for each picture it takes, from where it puts the eye
    const measure = /\n\t*const draw=\(i,buffer\)=>\{ pair\.show\(i\); ships_shade\(camera\); renderer\.shadowMap\.needsUpdate=true;[^\n]*/.exec(source)![0]
    // and the head-down view, which draws no world, for the targeting pod's picture there
    const apart = lift('pod_apart')
    expect(apart).toMatch(/ships_shade\(camera\); renderer\.shadowMap\.needsUpdate=true;/)
    expect(source.replace(cockpit, '').replace(ship, '').replace(measure, '').replace(apart, '').match(/shadowMap\.needsUpdate=true/g)!.length).toBe(1)
  })

  // three's own shadow map, driven as the renderer drives it: each render of
  // the scene hands it the shadow-casting lights.
  function passes(automatic: boolean): number[] {
    const drawn: number[] = []
    let clears = 0
    const renderer = {
      state: { setBlending() {}, buffers: { color: { setClear() {} }, depth: { setTest() {} } }, setScissorTest() {}, viewport() {} },
      properties: { get: () => ({}) },
      localClippingEnabled: false,
      getRenderTarget: () => null,
      getActiveCubeFace: () => 0,
      getActiveMipmapLevel: () => 0,
      setRenderTarget() {},
      clear: () => clears++,
      renderBufferDirect() {},
    }
    type Parts = ConstructorParameters<typeof WebGLShadowMap>
    const map = new WebGLShadowMap(
      renderer as unknown as Parts[0],
      { update: (o: { geometry: unknown }) => o.geometry } as unknown as Parts[1],
      { maxTextureSize: 4096 } as unknown as Parts[2],
    )
    map.enabled = true
    map.autoUpdate = automatic
    const scene = new Scene(),
      sun = new DirectionalLight()
    sun.castShadow = true
    const box = new Mesh(new BoxGeometry(), new MeshStandardMaterial())
    box.castShadow = true
    scene.add(sun, sun.target, box)
    scene.updateMatrixWorld(true)
    const camera = new PerspectiveCamera()
    for (let frame = 0; frame < 2; frame++) {
      if (!automatic) map.needsUpdate = true
      for (let pass = 0; pass < 3; pass++) {
        const before = clears
        map.render([sun], scene, camera)
        drawn.push(clears - before)
      }
    }
    return drawn
  }
  it('with its automatic redraw off and a frame asking once, only the first of three passes draws it', () => {
    expect(passes(false)).toEqual([1, 0, 0, 1, 0, 0])
  })
  it('where left on, as three ships it, every pass redraws it', () => {
    expect(passes(true)).toEqual([1, 1, 1, 1, 1, 1])
  })
})
