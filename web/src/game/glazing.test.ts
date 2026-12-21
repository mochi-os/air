import { describe, expect, it } from 'vitest'
import * as THREE from 'three'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { FACES, GLAZING, blend, capture, cone, dispose, due, follow, interior, material, meet, phase, reflectance, scattered, seat, shared, type Interior } from './glazing'
import { pane } from './model'

const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
const lift = (name: string) => {
  const start = source.indexOf(`\nfunction ${name}(`)
  expect(start, name).toBeGreaterThan(0)
  let depth = 0, i = source.indexOf('{', start)
  for (; i < source.length; i++) { if (source[i] === '{') depth++; else if (source[i] === '}' && --depth === 0) break }
  return source.slice(start, i + 1)
}

const v = (x: number, y: number, z: number) => new THREE.Vector3(x, y, z)
const world = () => ({ u_beam: { value: new THREE.Color(2.4, 2.4, 2.4) }, u_exposure: { value: 1.05 } })

describe('the seat glass (glazing.ts)', () => {
  it("returns a pane's two faces' share of the light, Fresnel's, more the more slantwise it is seen", () => {
    expect(reflectance(1, 1.4905)).toBeCloseTo(0.0747, 3)   // acrylic face on: ((n-1)/(n+1))^2 a face, both faces and the light between them
    expect(reflectance(Math.cos((72 * Math.PI) / 180), 1.4905)).toBeGreaterThan(0.25)
    for (let c = 0.95; c > 0.05; c -= 0.05) expect(reflectance(c, 1.4905)).toBeGreaterThan(reflectance(c + 0.05, 1.4905))
  })

  it('reads the cube where the reflected sight meets the cockpit, found on the cube of its distances, and nothing where it leaves', () => {
    const centre = v(5.2, 1.26, 0)
    const sphere = () => 0.8   // the cockpit all round, 0.8 m off
    const p = v(5.6, 1.5, 0.2), d = v(-0.6, -0.7, 0.3).normalize()
    expect(meet(p, d, centre, sphere)!.length()).toBeCloseTo(0.8, 2)
    const wall = (u: THREE.Vector3) => (u.x > 0 ? (0.5 * u.length()) / u.x : 6)   // a panel across the jet half a metre ahead of the eye, nothing else
    const q = v(5.5, 1.4, 0.1), e = v(1, -0.4, 0.2).normalize(), hit = q.clone().addScaledVector(e, (5.7 - q.x) / e.x).sub(centre)
    const found = meet(q, e, centre, wall)!
    expect(found.distanceTo(hit)).toBeLessThan(0.005)   // within half a centimetre of where it meets the panel
    expect(e.angleTo(hit)).toBeGreaterThan(0.2)   // which a lookup along the reflected sight alone misses, the parallax of the eye's offset
    expect(meet(q, e.clone().negate(), centre, wall)).toBeNull()   // aft, out of the cockpit: no reflection
    expect(meet(q, e, centre, wall, GLAZING.steps, 12)!.distanceTo(hit)).toBeLessThan(1e-4)
    const near = (u: THREE.Vector3) => (u.x > 0 && u.y < 0 ? Math.min((-0.1 * u.length()) / u.y, wall(u)) : wall(u))   // a ledge a hand below the eye, seen in front of the panel
    const ledge = meet(q, v(1, -1.5, 0).normalize(), centre, near)!
    expect([ledge.x, ledge.y]).toEqual([expect.closeTo(0.46, 2), expect.closeTo(-0.1, 2)])   // the near one met first
    // a bar across the eye's view, 0.3 m off and 4 cm tall, in front of the panel
    const bar = (u: THREE.Vector3) => (u.x > 0 && Math.abs(u.y / u.x) < 0.02 / 0.3 ? (0.3 * u.length()) / u.x : wall(u))
    expect(meet(v(5.3, 1.15, 0), v(1, 0.4, 0).normalize(), centre, bar)).toBeNull()   // passing under it and on behind it: nothing the cube holds
    expect(meet(v(5.3, 1.26, 0), v(1, 0, 0), centre, bar)!.x).toBeCloseTo(0.3, 2)   // straight into it: met on it
    expect(meet(v(5.3, 1.26, 0), v(1, -0.05, 0).normalize(), centre, bar)!.x).toBeCloseTo(0.3, 2)
    const f = material(shared(), world(), 'vec3 shown(vec3 c,float e){ return c; }', '', 1.5, [1, 1, 1]).fragmentShader
    expect(f).toContain('float seen(vec3 q){ return FAR*textureCube(u_distance,q).r; }')
    expect(f).toContain('bool beyond(vec3 q){ return length(q)>=seen(q); }')
    expect(f).toContain('if(!beyond(o+d*s)){ last=s; continue; }')
    expect(f).toContain('for(int h=0;h<HALVINGS;h++){ float middle=0.5*(last+s); if(beyond(o+d*middle)) s=middle; else last=middle; }')
    expect(f).toContain('if(seen(o+d*last)-seen(o+d*s)<=JUMP*(s-last)+SLACK) t=s;')
    expect(f).toContain('if(t>0.0) light+=(1.0-through(c,u_index))*u_tint*textureCube(u_interior,o+d*t).rgb;')
    expect(f).toContain(`const float FAR=${GLAZING.far.toExponential(6)}, REACH=${GLAZING.reach.toExponential(6)}; const int STEPS=${GLAZING.steps}, HALVINGS=${GLAZING.halvings};`)   // i18n-format-ok: a GLSL literal, never shown to a user
    expect(f).toContain(`const float JUMP=${GLAZING.jump.toExponential(6)}, SLACK=${GLAZING.slack.toExponential(6)};`)   // i18n-format-ok: a GLSL literal, never shown to a user
  })

  it('scatters the sun forward through its dust, a phase function whose light sums to one', () => {
    let sum = 0
    const n = 20000
    for (let k = 0; k < n; k++) { const mu = -1 + (2 * (k + 0.5)) / n; sum += phase(mu) * 2 * Math.PI * (2 / n) }
    expect(sum).toBeCloseTo(1, 3)
    expect(phase(1)).toBeGreaterThan(100 * phase(0))   // looking toward the sun, not across it
    expect(phase(Math.cos(Math.PI / 6))).toBeGreaterThan(5 * phase(0))
    expect(scattered(2.4, 0, 1, 1)).toBe(0)
    expect(scattered(2.4, 0.005, 1, 0.5)).toBeCloseTo(2 * scattered(2.4, 0.005, 1, 1), 9)   // a slanting path through the film twice as long
    expect(scattered(2.4, 0.005, 1, 0.01)).toBe(scattered(2.4, 0.005, 1, GLAZING.graze))
    const f = material(shared(), world(), '', '', 1.5, [1, 1, 1]).fragmentShader   // the shader's, the same
    expect(f).toContain('float lobe(float mu, float g){ return (1.0-g*g)/(12.566371*pow(1.0+g*g-2.0*g*mu,1.5)); }')
    expect(f).toContain('float phase(float mu){ return SHARE*lobe(mu,FORWARD)+(1.0-SHARE)*lobe(mu,BROAD); }')
    expect(f).toContain('light+=beam*(depth*phase(mu)/max(c,GRAZE)+')
  })

  it('lights a scratch where it lies across the line from the sight to the sun, and every one looking at the sun', () => {
    const sight = v(0, 0, -1), sun = v(0, Math.sin(0.5), -Math.cos(0.5))
    const across = v(1, 0, 0), along = sun.clone().sub(sight).normalize()
    expect(cone(across, sight, sun)).toBeCloseTo(1, 9)
    expect(cone(along, sight, sun)).toBeLessThan(1e-6)
    expect(cone(along, sun, sun)).toBe(1)
    const f = material(shared(), world(), '', '', 1.5, [1, 1, 1]).fragmentShader
    expect(f).toContain('vec3 toward=u_sun-v;')
    expect(f).toContain('float across=dot(t,toward)/CONE;')
  })

  it('lights its dust only while the sun stands beyond the glass and out of the clouds’ shadow', () => {
    const f = material(shared(), world(), '', '', 1.5, [1, 1, 1]).fragmentShader
    expect(f).toContain('vec3 beam=u_beam*u_film*smoothstep(0.0,0.05,-dot(n,u_sun))*(1.0-cloud_shadow_below(cameraPosition))*cloud_shadow_open(cameraPosition);')
    expect(f).toContain('if(dot(n,v)>0.0) n=-n;')   // n faces the eye, so the sun beyond the glass is against it
    expect(f).toContain('bool specks=u_detail>=1, grooves=u_detail>=2;')
  })

  it('adds its light as the screen blend does: whole over black, little over a bright sky', () => {
    expect(blend(0, 0.2)).toBeCloseTo(0.2, 9)
    expect(blend(0.95, 0.2) - 0.95).toBeCloseTo(0.01, 9)
    const m = material(shared(), world(), '', '', 1.5, [1, 1, 1])
    expect([m.blending, m.blendEquation, m.blendSrc, m.blendDst, m.blendSrcAlpha, m.blendDstAlpha]).toEqual([
      THREE.CustomBlending, THREE.AddEquation, THREE.OneMinusDstColorFactor, THREE.OneFactor, THREE.ZeroFactor, THREE.OneFactor])
    expect([m.transparent, m.depthWrite, m.toneMapped, m.side]).toEqual([true, false, false, THREE.DoubleSide])
    expect(m.fragmentShader).toContain('gl_FragColor=vec4(shown(light,u_exposure),1.0);')
  })

  it("shares the frame's values and the engine's, and holds its own pane's index, colour and place", () => {
    const frame = shared(), w = world(), a = material(frame, w, '', '', 1.4905, [1, 0.79, 0.38]), b = material(frame, w, '', '', 1.5, [1, 1, 1])
    for (const k of ['u_eye', 'u_sun', 'u_interior', 'u_distance', 'u_reflect', 'u_centre', 'u_detail'] as const) expect(a.uniforms[k]).toBe(frame[k])
    expect(a.uniforms.u_beam).toBe(w.u_beam)
    expect(a.uniforms.u_jet).not.toBe(b.uniforms.u_jet)
    expect(a.uniforms.u_index.value).toBe(1.4905)
    expect(a.uniforms.u_tint.value.toArray()).toEqual([1, 0.79, 0.38])
  })

  it("covers only a pane's glass, is no target for a ray, casts no shadow and is drawn where its pane is", () => {
    const glass = pane(new THREE.MeshPhysicalMaterial({ name: 'glass', ior: 1.4905 })), paint = new THREE.MeshStandardMaterial({ name: 'paint' })
    const geometry = new THREE.BoxGeometry(1, 1, 1); geometry.addGroup(0, 18, 0); geometry.addGroup(18, 18, 1)
    const canopy = new THREE.Mesh(geometry, [glass, paint])
    const slide = new THREE.Group(); slide.position.set(3.3, 1.2, 0); slide.add(canopy); canopy.position.set(0.5, 0.1, 0)
    const jet = new THREE.Group(); jet.position.set(100, 2000, -50); jet.rotation.set(0.3, 1.1, -0.2); jet.add(slide)
    const frame = shared(), made: number[] = []
    const sun = v(0, 0.866, 0.5)
    const s = seat(canopy, (finish, place) => { made.push(place); return material(frame, world(), '', '', finish.userData.index, [1, 1, 1]) }, jet, sun, frame)
    expect(made).toEqual([0])
    const list = s.material as THREE.Material[]
    expect(list[0]).toBeInstanceOf(THREE.ShaderMaterial); expect(list[1].visible).toBe(false)
    expect([s.castShadow, s.receiveShadow, s.frustumCulled]).toEqual([false, false, false])
    const hits: THREE.Intersection[] = []; s.raycast(new THREE.Raycaster(), hits); expect(hits).toEqual([])
    jet.add(s); jet.updateMatrixWorld(true)
    const camera = new THREE.PerspectiveCamera(); camera.position.set(5.2, 1.26, 0).applyMatrix4(jet.matrixWorld); camera.updateMatrixWorld()
    follow(s, list[0] as THREE.ShaderMaterial, jet, camera, sun, frame)
    expect(s.matrixWorld.equals(canopy.matrixWorld)).toBe(true)
    const eye = frame.u_eye.value; expect(eye.x).toBeCloseTo(5.2, 6); expect(eye.y).toBeCloseTo(1.26, 6); expect(eye.z).toBeCloseTo(0, 6)
    const back = frame.u_sun.value.clone().transformDirection(jet.matrixWorld); expect(back.distanceTo(sun.clone().normalize())).toBeLessThan(1e-6)
    const local = v(0.3, 0.2, -0.1), jetted = local.clone().applyMatrix4((list[0] as THREE.ShaderMaterial).uniforms.u_jet.value)
    expect(jetted.distanceTo(local.clone().applyMatrix4(canopy.matrixWorld).applyMatrix4(jet.matrixWorld.clone().invert()))).toBeLessThan(1e-6)
    // three calls it as it draws the mesh
    camera.position.set(5.0, 1.3, 0.1).applyMatrix4(jet.matrixWorld); camera.updateMatrixWorld()
    s.onBeforeRender(null as unknown as THREE.WebGLRenderer, new THREE.Scene(), camera, geometry, list[0], null as unknown as THREE.Group)
    expect(frame.u_eye.value.x).toBeCloseTo(5.0, 6)
  })

  it('draws a face of its cube when one is due: every face again once what the cockpit shows changes, and its distances once the eye moves', () => {
    const it0 = { pending: 0, measuring: 0, frames: 0, next: 0, key: '', shape: 's', drawn: false } as unknown as Parameters<typeof due>[0]
    const runs = (key: string, every: number, n: number, shape = 's') => Array.from({ length: n }, () => due(it0, key, shape, every))
    expect(runs('a', 1, 7)).toEqual([true, true, true, true, true, false, false])
    expect(it0.measuring).toBe(0)   // the eye where it was: no distances
    expect(runs('a', 1, 2)).toEqual([false, false])   // nothing changed: nothing drawn
    expect(runs('b', 3, 16).filter(Boolean).length).toBe(5)
    expect(runs('c', 3, 3)).toEqual([false, false, true])
    expect(runs('d', 0, 3)).toEqual([false, false, false])
    expect(runs('e', 1, 6).filter(Boolean).length).toBe(5)
    expect(runs('e', 1, 1, 't')).toEqual([true])   // the eye moved, the cockpit showing the same: the whole cube again, its distances with it
    expect([it0.pending, it0.measuring]).toEqual([FACES.length - 1, FACES.length])
  })

  it("draws its faces in turn from the eye, turned as the jet is, never the one looking up at the canopy, and their distances while due", () => {
    const it0 = interior(16, 1, THREE.UnsignedByteType)
    expect(it0.cube.layers.mask).toBe(2)
    const head = new THREE.Mesh(), body = new THREE.Mesh(); head.layers.set(2); body.layers.set(1); body.layers.enable(2)   // the pilot's head on the mirrors' layer alone, his body on the cockpit's too
    for (const c of it0.cube.children) { expect(c.layers.test(head.layers)).toBe(false); expect(c.layers.test(body.layers)).toBe(true) }   // no face looks out from inside the helmet; the knees and hands are reflected
    expect([it0.distance.width, it0.distance.texture.type, it0.distance.texture.format, it0.measuring]).toEqual([16 * GLAZING.fine, THREE.UnsignedByteType, THREE.RedFormat, FACES.length])
    expect([it0.target.width, it0.target.texture.format]).toEqual([16, THREE.RGBAFormat])
    expect(GLAZING.fine).toBeGreaterThan(1)   // the distances finer than the colours
    expect(FACES).not.toContain(2)
    const scene = new THREE.Scene()
    const calls: { target: unknown; face: number; look?: THREE.Vector3; override?: THREE.Material | null; clear: number[]; cleared?: boolean }[] = []
    let clear = [0, 0, 0]
    const renderer = {
      setClearColor: (c: THREE.Color) => { clear = c.toArray() },
      setRenderTarget: (target: unknown, face: number) => calls.push({ target, face, clear }),
      render: (_s: unknown, camera: THREE.Camera) => Object.assign(calls[calls.length - 1], { look: camera.getWorldDirection(v(0, 0, 0)), override: scene.overrideMaterial, clear }),
      clear: () => Object.assign(calls[calls.length - 1], { cleared: true, clear }),
    } as unknown as THREE.WebGLRenderer
    const turn = new THREE.Quaternion().setFromEuler(new THREE.Euler(0.2, 0.9, -0.4)), at = v(10, 2000, 3)
    const done = FACES.map(() => capture(renderer, scene, it0, at, turn))
    expect(done).toEqual([false, false, false, false, true])
    const axes = [v(1, 0, 0), v(-1, 0, 0), v(0, 1, 0), v(0, -1, 0), v(0, 0, 1), v(0, 0, -1)]
    const colours = calls.filter((c) => c.target === it0.target), distances = calls.filter((c) => c.target === it0.distance && c.look)
    expect(colours.map((c) => c.face)).toEqual(FACES)
    expect(distances.map((c) => c.face)).toEqual(FACES)
    for (const c of [...colours, ...distances]) expect(c.look!.distanceTo(axes[c.face].clone().applyQuaternion(turn))).toBeLessThan(1e-6)
    for (const c of colours) expect([c.override, c.clear]).toEqual([null, [0, 0, 0]])
    for (const c of distances) { expect((c.override as THREE.ShaderMaterial).fragmentShader).toContain('gl_FragColor=vec4(length(v_world-cameraPosition)/'); expect(c.clear).toEqual([1, 1, 1]) }
    expect(calls.filter((c) => c.cleared).map((c) => [c.target === it0.distance, c.face, c.clear])).toEqual([[true, 2, [1, 1, 1]]])   // the face looking up holds nothing, once
    expect(scene.overrideMaterial).toBeNull()
    expect(it0.cube.position.toArray()).toEqual(at.toArray())
    calls.length = 0
    capture(renderer, scene, it0, at, turn)
    expect(calls.map((c) => c.target === it0.target)).toEqual([true])   // the distances drawn: the colours alone
    const gone: unknown[] = []; it0.target.addEventListener('dispose', () => gone.push('colours')); it0.distance.addEventListener('dispose', () => gone.push('distances'))
    dispose(it0); expect(gone).toEqual(['colours', 'distances'])
  })
})

describe('the seat glass in the engine', () => {
  type Mesh = THREE.Mesh & { userData: Record<string, unknown> }
  const setup = (q: number) => {
    const g = new THREE.Group(), xo = new THREE.Group(), canopy = new THREE.Mesh(), windscreen = new THREE.Mesh()
    xo.add(canopy, windscreen); g.add(xo); g.position.set(0, 1000, 0); g.updateMatrixWorld(true)
    const seats = [canopy, windscreen].map((pane) => { const s = new THREE.Mesh() as Mesh; s.userData.glazing = pane; return s })
    const lamp = new THREE.Mesh(); lamp.visible = false
    const screen = new THREE.Mesh(new THREE.PlaneGeometry(), new THREE.MeshBasicMaterial({ color: 0 }))
    const state = { renders: [] as unknown[], target: 'canvas' as unknown, clear: new THREE.Color(0.1, 0.2, 0.3), alpha: 0.5, autoClear: false }
    const renderer = {
      getRenderTarget: () => state.target, setRenderTarget: (t: unknown) => { state.target = t }, getClearAlpha: () => state.alpha,
      getClearColor: (c: THREE.Color) => c.copy(state.clear), setClearColor: (c: THREE.Color | number, a: number) => { state.clear = new THREE.Color(c); state.alpha = a },
      get autoClear() { return state.autoClear }, set autoClear(b: boolean) { state.autoClear = b },
      render: (_s: unknown, camera: THREE.Camera) => state.renders.push({ camera, airframe: xo.visible, adaptation: adaptation.value.toArray(), distance: !!scene.overrideMaterial, glow: halo.visible }),
      clear: () => {},
      extensions: { has: () => true },
    }
    const adaptation = { value: v(2, 2, 2) }
    const halo = new THREE.Mesh()
    const u = { seats, halos: [halo], frame: shared(), interior: null as Interior | null, faces: 0, off: { glass: false, capture: false, halo: false },
      eye: v(0, 0, 0), sun: v(0, 0, 0), turn: new THREE.Quaternion(), inverse: new THREE.Matrix4(), held: v(0, 0, 0), clear: new THREE.Color() }
    const cfg = { effects_quality: q, tod: 'day' }
    const scene = { matrixWorldAutoUpdate: true, overrideMaterial: null as THREE.Material | null }
    const pit = { fitted: { lamps: new Map([['master', lamp]]), lit: new Map() }, windows: [] }
    const ownship = { group: g, canopy: 0 }
    g.userData.exterior = { object: xo, canopy }
    g.userData.screens = [{ mesh: screen }]
    const camera = new THREE.PerspectiveCamera(); camera.position.set(5.2, 1001.26, 0)
    const fn = new Function('THREE', 'GLAZING', 'glazing_interior', 'glazing_due', 'glazing_face', 'glazing_dispose', 'renderer', 'scene', 'cfg', 'ownship', 'pit_new', 'pit_glazing', 'PIT_ADAPTATION', 'cockpit_cam', 'sun_dir', 'lighting', 'LAYER_OWN',
      `let canopy_gone=false, unpowered=false;
      ${lift('pit_glazing_key')}
      ${lift('pit_glazing_shape')}
      ${lift('pit_glazing_frame')}
      return { frame: pit_glazing_frame, key: () => pit_glazing_key(ownship.group), shape: () => pit_glazing_shape(ownship.group), jettison: () => { canopy_gone=true; } };`)
    const made = fn(THREE, GLAZING, interior, due, capture, dispose, renderer, scene, cfg, ownship, pit, u, adaptation, camera, v(0, 0.866, 0.5), { mode: 'day', warn: 1 }, 1) as
      { frame: () => void; key: () => string; shape: () => string; jettison: () => void }
    return { ...made, u, state, renderer, cfg, scene, adaptation, lamp, screen, seats, canopy, xo, camera, halo, ownship }
  }

  it("draws a face of the cockpit's cube a frame, without the airframe or the glows and before the eye's gain, and leaves the renderer as it found it", () => {
    const s = setup(2)
    s.frame()
    expect(s.u.interior).not.toBeNull()
    expect(s.state.renders.length).toBe(2)   // the face, and its distances
    expect(s.state.renders[0]).toMatchObject({ airframe: false, adaptation: [1, 1, 1], distance: false, glow: false })
    expect(s.state.renders[1]).toMatchObject({ airframe: false, distance: true, glow: false })
    expect([s.state.target, s.state.alpha, s.state.autoClear, s.state.clear.toArray()]).toEqual(['canvas', 0.5, false, [0.1, 0.2, 0.3]])
    expect([s.xo.visible, s.scene.matrixWorldAutoUpdate, s.adaptation.value.toArray(), s.scene.overrideMaterial, s.halo.visible]).toEqual([true, true, [2, 2, 2], null, true])
    expect(s.u.frame.u_reflect.value).toBe(1)
    expect([s.u.frame.u_interior.value, s.u.frame.u_distance.value]).toEqual([s.u.interior!.target.texture, s.u.interior!.distance.texture])
    expect(s.u.frame.u_centre.value.y).toBeCloseTo(1.26, 6)   // the eye, in the jet's frame
    const head = new THREE.Mesh(); head.layers.set(2)   // the pilot's head, on the mirrors' layer alone (LAYER_MIRROR)
    for (const r of s.state.renders as { camera: THREE.Camera }[]) { expect(r.camera.layers.mask).toBe(2); expect(r.camera.layers.test(head.layers)).toBe(false) }   // the cockpit's layer (LAYER_OWN)
    for (let k = 0; k < 6; k++) s.frame()
    expect(s.state.renders.length).toBe(2 * FACES.length)   // the whole cube, then nothing while the cockpit shows the same
    s.lamp.visible = true; s.frame()
    expect(s.state.renders.length).toBe(2 * FACES.length + 1)   // a lamp lit: its face drawn again, the distances standing
    for (let k = 0; k < 6; k++) s.frame()
    s.camera.position.x += 0.05; s.frame()
    expect(s.state.renders.length).toBe(3 * FACES.length + 2)   // the eye moved: the face and its distances again
    s.u.off.halo = true; s.camera.position.x += 0.05; s.frame(); expect(s.halo.visible).toBe(false)   // dev_glazing's switch outlasts the capture
  })

  it('sizes the cube by the effects quality, draws none at the lowest, and keys it on what the cockpit shows and its distances on the eye', () => {
    const s = setup(3)
    s.frame(); expect(s.u.interior!.target.width).toBe(GLAZING.size[3])
    s.cfg.effects_quality = 0; s.frame()
    expect(s.u.interior).toBeNull(); expect(s.u.frame.u_reflect.value).toBe(0); expect(s.u.frame.u_detail.value).toBe(0)
    expect(s.u.frame.u_distance.value).toBeNull()
    const a = s.key(); expect(s.key()).toBe(a)
    s.lamp.visible = true; const b = s.key(); expect(b).not.toBe(a)
    s.screen.material.color.setScalar(0.8); const c0 = s.key(); expect(c0).not.toBe(b)
    const rwr = new THREE.Mesh(new THREE.CircleGeometry(), new THREE.MeshBasicMaterial({ color: 0 })); s.ownship.group.userData.rwr = { mesh: rwr }
    const c1 = s.key(); rwr.material.color.setScalar(1); const c = s.key(); expect(c).not.toBe(c1)   // the RWR's azimuth indicator powered
    s.cfg.tod = 'night'; const d = s.key(); expect(d).not.toBe(c)
    const e = s.shape(); s.camera.position.z += 0.05; expect(s.shape()).not.toBe(e); expect(s.key()).toBe(d)
    const f = s.shape(); s.ownship.canopy = 1; expect(s.shape()).not.toBe(f)
  })

  it("leaves a jettisoned canopy's glass out, and keeps the windscreen's", () => {
    const s = setup(2)
    s.frame(); expect(s.seats.map((m) => m.visible)).toEqual([true, true])
    s.jettison(); s.frame(); expect(s.seats.map((m) => m.visible)).toEqual([false, true])
    s.u.off.glass = true; s.frame(); expect(s.seats.map((m) => m.visible)).toEqual([false, false])   // dev_glazing's switch
  })

  it('runs after the cockpit pass, its lights still set, and fits each freshly attached cockpit', () => {
    const frame = lift('render_frame')
    const pass = frame.indexOf('renderer.render(scene,cockpit_cam);'), glazing = frame.indexOf('pit_glazing_frame();'), lights = frame.indexOf('if(shaded){ sun.visible=true; pit_sun.visible=false; }')
    expect(pass).toBeGreaterThan(0); expect(glazing).toBeGreaterThan(pass); expect(lights).toBeGreaterThan(glazing)
    expect(lift('pit_new_attach')).toContain('pit_faces(); pit_glazing_attach(g); pit_new.warm=true; }')
  })
})
