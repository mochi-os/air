import { describe, expect, it } from 'vitest'
import * as THREE from 'three'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { HALO, darkness, display, drawn, erf, glow, ink, lamp, legend, shared, spread, strength } from './halo'
import { legends, span, STROKE } from './legends'
import type { Legend } from './cockpit'

const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
const lift = (name: string) => {
  const start = source.indexOf(`\nfunction ${name}(`)
  expect(start, name).toBeGreaterThan(0)
  let depth = 0, i = source.indexOf('{', start)
  for (; i < source.length; i++) { if (source[i] === '{') depth++; else if (source[i] === '}' && --depth === 0) break }
  return source.slice(start, i + 1)
}

// erf by its series, for the shaders' approximation to be held to
function exact(x: number): number {
  let sum = 0, term = x
  for (let n = 0; n < 60; n++) { sum += term / (2 * n + 1); term *= (-x * x) / (n + 1) }
  return (2 / Math.sqrt(Math.PI)) * sum
}
const pose = () => ({ position: new THREE.Vector3(5.5, 1.0, -0.2), quaternion: new THREE.Quaternion().setFromEuler(new THREE.Euler(0.1, -1.2, 0)), width: 0.124, height: 0.124 })
const renderer = (target: unknown) => ({ getRenderTarget: () => target }) as unknown as THREE.WebGLRenderer
const before = (m: THREE.Material, r: THREE.WebGLRenderer) => (m as unknown as { onBeforeRender: (r: THREE.WebGLRenderer) => void }).onBeforeRender(r)

describe("the displays' and lamps' glow (halo.ts)", () => {
  it('glows strongest by night, weakest by day, and most of the way to the night at dusk', () => {
    expect(darkness(4.5)).toBe(0); expect(darkness(0.1)).toBe(1); expect(darkness(100)).toBe(0); expect(darkness(0.001)).toBe(1)
    expect(darkness(0.45)).toBeGreaterThan(0.55); expect(darkness(0.45)).toBeLessThan(0.65)
    expect(strength(4.5)).toBe(HALO.day); expect(strength(0.1)).toBe(HALO.night)
    for (let i = 4.4; i > 0.1; i *= 0.8) expect(strength(i)).toBeGreaterThan(strength(i / 0.8))
  })

  it("spreads a lamp's lit lens by Gaussians: whole inside it, a half at its edge, none far off", () => {
    for (let x = -3; x <= 3; x += 0.05) expect(Math.abs(erf(x) - exact(x))).toBeLessThan(5e-4)
    expect(spread(0, 0.01, 0.0005)).toBeCloseTo(1, 6)
    expect(spread(0.01, 0.01, 0.0005)).toBeCloseTo(0.5, 6)
    expect(spread(0.05, 0.01, 0.002)).toBeLessThan(1e-6)
    const half: [number, number] = [0.0065, 0.003]
    expect(glow(0, 0, half)).toBeLessThan(HALO.shares[0] + HALO.shares[1] + 1e-9)
    expect(glow(0.0065 + 0.01, 0, half)).toBeGreaterThan(0.002)   // a centimetre past its edge, its wider Gaussian's light
    expect(glow(0.0065 + 0.01, 0, half)).toBeGreaterThan(20 * glow(0.0065 + 0.03, 0, half))
    expect(glow(0.0065 + 0.05, 0, half)).toBeLessThan(1e-4)
  })

  it('is drawn onto the screen alone: nothing into the eye’s meter or the seat glass’s cube', () => {
    const xr = new THREE.WebGLRenderTarget(4, 4) as THREE.WebGLRenderTarget & { isXRRenderTarget: boolean }
    xr.isXRRenderTarget = true
    expect([drawn(null), drawn(xr), drawn(new THREE.WebGLRenderTarget(4, 4)), drawn(new THREE.WebGLCubeRenderTarget(4))]).toEqual([true, true, false, false])
    const frame = shared({ value: 0.1 }), m = lamp([0.013, 0.006], new THREE.Color(1, 0, 0), frame).material as THREE.ShaderMaterial
    before(m, renderer(null)); expect(frame.u_strength.value).toBe(strength(0.1))
    before(m, renderer(new THREE.WebGLRenderTarget(4, 4))); expect(frame.u_strength.value).toBe(0)
    frame.illuminance.value = 4.5; before(m, renderer(xr)); expect(frame.u_strength.value).toBe(HALO.day)
  })

  it("lays a display's glow over its glass and past its edge, under its brightness and contrast as the display shows them", () => {
    const frame = shared({ value: 4.5 }), brightness = new THREE.Color(0.7, 0.7, 0.7), contrast = { value: 0.8 }, map = new THREE.Texture()
    const mesh = display(pose(), { map, brightness, contrast, veil: new THREE.Color(0.1, 0.3, 0.2) }, frame)
    const m = mesh.material as THREE.ShaderMaterial, g = mesh.geometry as THREE.PlaneGeometry
    expect([g.parameters.width, g.parameters.height]).toEqual([0.124 + 2 * HALO.margin.display, 0.124 + 2 * HALO.margin.display])
    g.computeBoundingBox(); expect(g.boundingBox!.min.z).toBeCloseTo(HALO.lift.display, 6); expect(g.boundingBox!.max.z).toBeCloseTo(HALO.lift.display, 6)
    expect(mesh.position.toArray()).toEqual(pose().position.toArray())
    expect(m.uniforms.u_brightness.value).toBe(brightness); expect(m.uniforms.u_contrast).toBe(contrast); expect(m.uniforms.u_map.value).toBe(map)
    expect(m.uniforms.u_strength).toBe(frame.u_strength)
    expect(m.uniforms.u_size.value.toArray()).toEqual([0.124, 0.124])
    HALO.radii.forEach((r, k) => expect(m.fragmentShader).toContain(`${k ? 'softened' : 'blurred'}(uv,${r.toExponential(6)},scale)`))   // i18n-format-ok: a GLSL literal, never shown to a user
    expect(m.fragmentShader).toContain('vec3 softened(vec2 uv, float radius, float scale){ return textureLod(u_map,uv,log2(max(radius*scale,1.0))+0.5).rgb; }')   // the wider blurs, a read each
    for (const r of HALO.radii) expect(m.fragmentShader).toMatch(new RegExp(`if\\(off<${(HALO.reach * r).toExponential(6).replace('+', '\\+')}\\) light\\+=[^;]*(blurred|softened)\\(uv,${r.toExponential(6).replace('+', '\\+')},scale\\)`))   // i18n-format-ok: a GLSL literal, never shown to a user
    expect(Math.exp(-HALO.reach)).toBeLessThan(0.003)   // a blur is left out only where its light is gone
    // in metres, whatever the picture's size or shape: how far outside it, the blur's offsets on each axis, its mip by the picture's pixels a metre
    expect(m.fragmentShader).toContain('vec2 at=meet(), inside=clamp(at,-0.5*u_size,0.5*u_size), uv=inside/u_size+0.5; float off=length(at-inside), scale=float(textureSize(u_map,0).x)/u_size.x;')
    expect(m.fragmentShader).toContain('float lod=log2(max(radius*scale,1.0)); vec2 o=0.5*radius/u_size;')
    expect(HALO.radii[0]).toBeGreaterThan(0.001); expect(HALO.radii[2]).toBeLessThan(0.02)   // millimetres to a centimetre
    expect(HALO.weights[2] * Math.exp(-HALO.margin.display / HALO.radii[2])).toBeLessThan(0.005)   // the quad's edge cuts off no light worth seeing
    expect(m.fragmentShader).toContain('mix(u_veil,blurred(')
    // each blur's light taken over the source's unlit background, never below it
    HALO.radii.forEach((r, k) => expect(m.fragmentShader).toContain(`max(mix(u_veil,${k ? 'softened' : 'blurred'}(uv,${r.toExponential(6)},scale),u_contrast)-u_base,0.0)*exp(`))   // i18n-format-ok: a GLSL literal, never shown to a user
    expect(m.uniforms.u_base.value.toArray()).toEqual([0, 0, 0])   // a display's ground is black
    expect(m.fragmentShader).toContain('vec3 shown=encode(light*u_brightness*u_strength); if(max(shown.r,max(shown.g,shown.b))<UNSEEN) discard;\n\t\tgl_FragColor=vec4(shown,1.0);')
    expect(m.fragmentShader).toContain('vec2 meet(){ vec3 d=v_local-v_eye; if(d.z>-1.0e-6) discard; return v_eye.xy-d.xy*(v_eye.z/d.z); }')
    expect([m.blending, m.blendSrc, m.blendDst, m.blendSrcAlpha, m.blendDstAlpha, m.transparent, m.depthWrite, m.toneMapped]).toEqual([
      THREE.CustomBlending, THREE.OneMinusDstColorFactor, THREE.OneFactor, THREE.ZeroFactor, THREE.OneFactor, true, false, false])
    expect([mesh.castShadow, mesh.receiveShadow]).toEqual([false, false])
    const hits: THREE.Intersection[] = []; mesh.raycast(new THREE.Raycaster(), hits); expect(hits).toEqual([])
  })

  it("lays a window's glow on the window's own pose, its picture shown as it is, under its knob", () => {
    const frame = shared({ value: 0.1 }), brightness = new THREE.Color(0.5, 0.5, 0.5), map = new THREE.Texture()
    const mesh = display({ width: 0.0432, height: 0.0137 }, { map, brightness }, frame), m = mesh.material as THREE.ShaderMaterial
    expect(mesh.position.toArray()).toEqual([0, 0, 0]); expect(mesh.quaternion.toArray()).toEqual([0, 0, 0, 1])
    expect(m.uniforms.u_contrast.value).toBe(1); expect(m.uniforms.u_veil.value.toArray()).toEqual([0, 0, 0])
    expect(m.uniforms.u_brightness.value).toBe(brightness); expect(m.uniforms.u_size.value.toArray()).toEqual([0.0432, 0.0137])
    const g = mesh.geometry as THREE.PlaneGeometry
    expect([g.parameters.width, g.parameters.height]).toEqual([0.0432 + 2 * HALO.margin.display, 0.0137 + 2 * HALO.margin.display])
    const base = new THREE.Color(0x0a140a), over = display({ width: 0.0432, height: 0.0137 }, { map, brightness, base }, frame).material as THREE.ShaderMaterial
    expect(over.uniforms.u_base.value).toBe(base)   // a backlit window's glow is taken over its ground
  })

  it("finds the point of the source's plane each pixel shows along the line of sight", () => {
    // the shaders' meet(), from a point of the lifted quad and the eye in the quad's frame
    const meet = (local: THREE.Vector3, eye: THREE.Vector3) => { const d = local.clone().sub(eye); return [eye.x - d.x * (eye.z / d.z), eye.y - d.y * (eye.z / d.z)] }
    const eye = new THREE.Vector3(0.1, -0.05, 0.6), on = meet(new THREE.Vector3(0.02, 0.01, HALO.lift.display), eye)
    const ray = new THREE.Ray(eye, new THREE.Vector3(0.02, 0.01, HALO.lift.display).sub(eye).normalize()), hit = ray.intersectPlane(new THREE.Plane(new THREE.Vector3(0, 0, 1), 0), new THREE.Vector3())!
    expect(on[0]).toBeCloseTo(hit.x, 9); expect(on[1]).toBeCloseTo(hit.y, 9)
  })

  it('leaves out only the light the frame’s bytes could not show: under half a step, a blend that changes no byte', () => {
    const shaders = [(display(pose(), { map: new THREE.Texture(), brightness: new THREE.Color(1, 1, 1) }, shared({ value: 0.1 })).material as THREE.ShaderMaterial).fragmentShader,
      (lamp([0.01, 0.004], new THREE.Color(1, 0, 0), shared({ value: 0.1 })).material as THREE.ShaderMaterial).fragmentShader]
    for (const s of shaders) {
      const unseen = Number(/const float UNSEEN=([^;]+);/.exec(s)![1])
      expect(unseen).toBeCloseTo(0.5 / 255, 9)
      // the glows blend as a screen does: a byte d meets the light l as d + l(1 - d), rounded to its step
      for (const d of [0, 1, 37, 128, 254]) {
        expect(Math.round(255 * (d / 255 + unseen * 0.999 * (1 - d / 255)))).toBe(d)   // just under: unchanged
      }
      expect(Math.round(255 * (0 + unseen * 1.001))).toBe(1)   // just over, on black: a step, so it must be drawn
    }
  })

  it("lights a lamp's glow in its lens's own colour, as its knobs dim it", () => {
    const frame = shared({ value: 0.1 }), colour = new THREE.Color(1, 0.6, 0.1), mesh = lamp([0.013, 0.006], colour, frame), m = mesh.material as THREE.ShaderMaterial
    expect(m.uniforms.u_colour.value).toBe(colour)
    expect(m.uniforms.u_half.value.toArray()).toEqual([0.0065, 0.003])
    expect(m.uniforms.u_cover.value).toBe(1)   // a lens lit whole
    expect(m.fragmentShader).toContain('vec3 shown=encode(u_colour*share*u_cover*u_strength); if(max(shown.r,max(shown.g,shown.b))<UNSEEN) discard;\n\t\tgl_FragColor=vec4(shown,1.0);')
    for (const [k, s] of HALO.spreads.entries()) expect(m.fragmentShader).toContain(`share+=${HALO.shares[k].toExponential(6)}*spread(at.x,u_half.x,${s.toExponential(6)})*spread(at.y,u_half.y,${s.toExponential(6)});`)
    expect((lamp([0.01, 0.004], colour, frame, 0.3).material as THREE.ShaderMaterial).uniforms.u_cover.value).toBe(0.3)
  })

  it("measures a legend's lettering: the box its strokes fill and the share of it they cover", () => {
    const entry = (text: string, strokes?: number[][][]): Legend => ({ text, at: [0, 0, 0], right: [1, 0, 0], up: [0, 1, 0], height: 0.002, group: 'g', joint: 'j', strokes })
    const dash = ink(entry('-'))   // one stroke across: covers its box
    expect(dash.box.map((n) => +n.toFixed(6))).toEqual([-span('-') / 2, -STROKE / 2, span('-') / 2, STROKE / 2].map((n) => +n.toFixed(6)))   // i18n-format-ok: rounding for comparison, never shown to a user
    expect(dash.cover).toBeCloseTo(1, 6)
    const ring = ink(entry('', [[[-1, 0], [1, 0]]]))   // a mark's strokes, not text
    expect(ring.box).toEqual([-1 - STROKE / 2, -STROKE / 2, 1 + STROKE / 2, STROKE / 2]); expect(ring.cover).toBeCloseTo(1, 6)
    const on = ink(entry('ON'))
    expect(on.box[0]).toBeCloseTo(-span('ON') / 2, 1); expect(on.box[2]).toBeCloseTo(span('ON') / 2, 1)   // a round letter's quads short of its traced edge
    expect(on.box[1]).toBeLessThan(-0.5); expect(on.box[3]).toBeGreaterThan(0.5)   // capitals a height tall, strokes' ends past it
    expect(on.cover).toBeGreaterThan(0.2); expect(on.cover).toBeLessThan(0.7)
    expect(ink(entry('')).cover).toBe(0)
  })

  it("lays a lit legend's glow over its lettering, riding the bone the lettering rides, in its lit colour", () => {
    const root = new THREE.Group(), bone = new THREE.Bone(), frame = shared({ value: 0.1 })
    bone.name = 'button'; bone.position.set(5.5, 0.8, 0.25); bone.rotation.set(0.2, -0.9, 0.1)
    const panels = new THREE.SkinnedMesh(new THREE.BufferGeometry(), new THREE.MeshBasicMaterial())
    panels.position.set(0.1, -0.05, 0.02); panels.rotation.set(0, 0.3, 0)
    root.add(bone, panels); root.position.set(10, 2, -3); root.rotation.set(0, 1, 0.2); root.updateMatrixWorld(true)
    panels.bind(new THREE.Skeleton([bone]))
    const entry: Legend = { text: 'ENABLE', at: [0.004, -0.002, 0.001], right: [0.2, 0, -1], up: [0.1, 1, 0.02], height: 0.0019, group: 'threat_offset_enable', joint: 'button', lamp: 'threat_offset_enable', colour: 'green' }   // its axes square, as the build lays them
    const colour = new THREE.MeshBasicMaterial({ color: 0x42ff5a })
    const lit = legends(panels, [entry], () => colour).get('threat_offset_enable')!   // as cockpit.ts fit lays a push light's lit legends
    const halo = legend(lit, entry, frame), m = halo.material as THREE.ShaderMaterial
    lit.add(halo); root.updateMatrixWorld(true)
    const { box, cover } = ink(entry)
    expect(m.uniforms.u_colour.value).toBe(colour.color); expect(m.uniforms.u_cover.value).toBe(cover)
    expect(m.uniforms.u_half.value.x).toBeCloseTo(((box[2] - box[0]) * entry.height) / 2, 9); expect(m.uniforms.u_half.value.y).toBeCloseTo(((box[3] - box[1]) * entry.height) / 2, 9)
    expect(halo.frustumCulled).toBe(false)
    // the lettering where the skinning draws it, in the glow's frame: on its plane, filling its box
    const placed = () => {
      const position = lit.geometry.getAttribute('position'), inverse = halo.matrixWorld.clone().invert(), out = new THREE.Box3(), v = new THREE.Vector3()
      for (let i = 0; i < position.count; i++) out.expandByPoint(lit.applyBoneTransform(i, v.fromBufferAttribute(position, i)).applyMatrix4(lit.matrixWorld).applyMatrix4(inverse))
      return out
    }
    const check = () => {
      const b = placed()   // to five micrometres: the lettering's places are single floats some metres out
      expect(b.min.x).toBeCloseTo(-m.uniforms.u_half.value.x, 5); expect(b.max.x).toBeCloseTo(m.uniforms.u_half.value.x, 5)
      expect(b.min.y).toBeCloseTo(-m.uniforms.u_half.value.y, 5); expect(b.max.y).toBeCloseTo(m.uniforms.u_half.value.y, 5)
      expect(b.min.z).toBeCloseTo(0, 5); expect(b.max.z).toBeCloseTo(0, 5)
    }
    check()   // where it was laid, for the frame's sorting
    const draw = () => halo.onBeforeRender(undefined as unknown as THREE.WebGLRenderer, root as unknown as THREE.Scene, new THREE.Camera(), halo.geometry, halo.material as THREE.Material, null as unknown as THREE.Group)
    draw(); check()
    bone.position.x += 0.004; bone.rotation.x += 0.4; root.updateMatrixWorld(true)   // the button pressed and turned
    draw(); check()
    const moved = new THREE.Vector3().setFromMatrixPosition(halo.matrixWorld)
    root.updateMatrixWorld(true); expect(new THREE.Vector3().setFromMatrixPosition(halo.matrixWorld).distanceTo(moved)).toBeGreaterThan(0.001)   // between draws its parent's frame holds it where it was laid
    draw(); expect(new THREE.Vector3().setFromMatrixPosition(halo.matrixWorld).distanceTo(moved)).toBeLessThan(1e-9)
    expect(() => legend(lit, { ...entry, joint: 'missing' }, frame)).toThrow(/missing/)
  })
})

describe('the glow in the engine', () => {
  it("gives each display, window, lamp and lit legend its glow, riding it, and lets a refitted cockpit's last ones go", () => {
    const g = new THREE.Group(), root = new THREE.Group(), xo = new THREE.Group(); g.add(xo, root)
    const lens = new THREE.Mesh(new THREE.PlaneGeometry(0.013, 0.006), new THREE.MeshBasicMaterial({ color: 0xff0000 }))
    const screen = new THREE.Mesh(new THREE.PlaneGeometry(), new THREE.MeshBasicMaterial())
    const scratch = new THREE.Mesh(new THREE.PlaneGeometry(0.0584, 0.0178), new THREE.MeshBasicMaterial()), fuel = new THREE.Mesh(new THREE.PlaneGeometry(0.0437, 0.0485), new THREE.MeshBasicMaterial())
    const azimuth = new THREE.Mesh(new THREE.CircleGeometry(0.0343, 48), new THREE.MeshBasicMaterial())
    screen.material.userData.contrast = { value: 1 }
    const bone = new THREE.Bone(), panels = new THREE.SkinnedMesh(new THREE.BufferGeometry(), new THREE.MeshBasicMaterial())
    bone.name = 'threat_power'
    root.add(lens, screen, scratch, fuel, azimuth, bone, panels); root.updateMatrixWorld(true); panels.bind(new THREE.Skeleton([bone]))
    const entries: Legend[] = [
      { text: 'ON', at: [0, 0, 0], right: [0, 0, -1], up: [0, 1, 0], height: 0.0019, group: 'g', joint: 'threat_power', lamp: 'threat_on', colour: 'green' },
      { text: 'LIMIT', at: [0, 0.003, 0], right: [0, 0, -1], up: [0, 1, 0], height: 0.0019, group: 'g', joint: 'threat_power', lamp: 'threat_on', colour: 'green' },
      { text: 'PWR', at: [0, 0.01, 0], right: [0, 0, -1], up: [0, 1, 0], height: 0.0019, group: 'g', joint: 'threat_power' },   // ink alone: no glow
    ]
    const lit = legends(panels, entries.filter((e) => e.lamp).map((e) => ({ ...e, group: e.lamp! })), () => new THREE.MeshBasicMaterial({ color: 0x42ff5a })).get('threat_on')!
    const windows = [{ mesh: scratch, tex: new THREE.Texture(), kind: 'ufc' }, { mesh: fuel, tex: new THREE.Texture(), kind: 'ifei' }], dial = new THREE.Texture()
    g.userData.exterior = { object: xo }; g.userData.screens = [{ mesh: screen, tex: new THREE.Texture(), display: 'center' }]; g.userData.pitnew = [root]
    g.userData.rwr = { mesh: azimuth, tex: dial }
    const made: THREE.Mesh<THREE.BufferGeometry, THREE.ShaderMaterial>[] = []
    const BACKGROUND = new Function(`return ${/\nconst BACKGROUND=(\{[^\n]*\});/.exec(source)![1]}`)() as Record<string, string>   // the engine's own
    const fn = new Function('THREE', 'pit_new', 'pit_glazing', 'ocean_mat', 'atmosphere_uniforms', 'cloud_shadow_uniforms', 'PIT_NEW_POINTS', 'PIT_NEW_DISPLAYS', 'SCREEN_VEIL', 'pit_pane', 'halo_display', 'halo_lamp', 'halo_legend',
      'glazing_seat', 'glazing_material', 'TONE', 'CLOUD_SHADOW_RESOLVE', 'sun_dir', 'LAYER_OWN', 'BACKGROUND', 'glazing_dispose',
      `const pit_station=null, pit_laid=[]; ${lift('pit_glazing_attach')} return pit_glazing_attach;`)
    const canopy = new THREE.Mesh(new THREE.BoxGeometry(2, 0.4, 0.8), new THREE.MeshBasicMaterial()), slide = new THREE.Group(); canopy.material.userData.pane = true
    slide.position.set(4.3, 1.2, 0); slide.add(canopy); xo.add(slide); g.position.set(300, 4000, 20); g.rotation.set(0.3, 1.2, -0.4)   // a pane on its slide, on a jet somewhere, turned
    let gone = 0
    const u = { seats: [] as THREE.Mesh[], halos: [] as THREE.Mesh[], halo: shared({ value: 0.1 }), frame: {}, inverse: new THREE.Matrix4(), box: new THREE.Box3(), interior: {} as object | null }
    const pit = { fitted: { lamps: new Map([['master', lens]]), lit: new Map([['threat_on', lit]]) }, root, windows }
    const corners = [[0, 1, 0], [1, 1, 0], [1, 0, 0], [0, 0, 0]]
    const attach = fn(THREE, pit, u, { uniforms: { u_beam: { value: new THREE.Color() } } }, { u_exposure: { value: 1 } }, {}, { cockpit: { screens: { display_centre: corners }, legends: entries } },
      [['display_centre', 'center']], { ddi: 0x39e07a, ampcd: 0x9a9a9a, level: 0.35 }, () => pose(),
      (...a: Parameters<typeof display>) => { const m = display(...a) as THREE.Mesh<THREE.BufferGeometry, THREE.ShaderMaterial>; made.push(m); return m }, lamp, legend,
      () => new THREE.Mesh(), () => new THREE.ShaderMaterial(), '', '', new THREE.Vector3(0, 1, 0), 1, BACKGROUND, () => { gone++ }) as (g: THREE.Group) => void
    attach(g)
    expect([gone, u.interior]).toEqual([1, null])   // the last cockpit's reflections let go
    expect(u.box.min.distanceTo(new THREE.Vector3(3.3, 1, -0.4)) + u.box.max.distanceTo(new THREE.Vector3(5.3, 1.4, 0.4))).toBeLessThan(1e-6)   // what the glass fills, in the jet's own frame
    expect(u.halos.length).toBe(7)   // the display, the lamp, two windows, the azimuth indicator, two lit legends
    expect(lens.children).toHaveLength(1); expect(screen.children).toEqual([made[0]])
    expect((lens.children[0] as THREE.Mesh<THREE.BufferGeometry, THREE.ShaderMaterial>).material.uniforms.u_colour.value).toBe(lens.material.color)
    expect(made[0].material.uniforms.u_brightness.value).toBe(screen.material.color)
    expect(made[0].material.uniforms.u_contrast).toBe(screen.material.userData.contrast)
    expect(made[0].material.uniforms.u_veil.value.toArray()).toEqual(new THREE.Color(0x9a9a9a).multiplyScalar(0.35).toArray())
    // each window's glow on the window, its own picture under its own knob, its size the window's
    for (const [k, w] of windows.entries()) {
      const h = made[1 + k], p = (w.mesh.geometry as THREE.PlaneGeometry).parameters
      expect(w.mesh.children).toEqual([h]); expect(h.position.toArray()).toEqual([0, 0, 0])
      expect(h.material.uniforms.u_map.value).toBe(w.tex); expect(h.material.uniforms.u_brightness.value).toBe(w.mesh.material.color)
      expect(h.material.uniforms.u_size.value.toArray()).toEqual([p.width, p.height]); expect(h.material.uniforms.u_contrast.value).toBe(1)
      expect(h.material.uniforms.u_base.value.toArray()).toEqual(new THREE.Color(BACKGROUND[w.kind]).toArray())   // taken over the ground its characters are drawn on
    }
    expect(made[0].material.uniforms.u_base.value.toArray()).toEqual([0, 0, 0])   // a display's ground is black
    expect(made[3].material.uniforms.u_base.value.toArray()).toEqual(new THREE.Color(BACKGROUND.rwr).toArray())
    // the grounds the glows are taken over are the ones the windows and the RWR's display are drawn on, and lit
    expect(lift('ufc_window')).toContain('x.fillStyle=BACKGROUND.ufc; x.fillRect(l,t,w,h);')
    expect(lift('ifei_paint')).toContain('x.fillStyle=BACKGROUND.ifei;')
    expect(lift('rwr_draw')).toContain('x.fillStyle=BACKGROUND.rwr; x.fillRect(0,0,160,160);')
    for (const k of ['ufc', 'ifei', 'rwr']) expect(new THREE.Color(BACKGROUND[k]).getHex()).toBeGreaterThan(0)
    // the azimuth indicator's on its disc, its picture the disc's square, under its power
    expect(azimuth.children).toEqual([made[3]]); expect(made[3].material.uniforms.u_map.value).toBe(dial)
    expect(made[3].material.uniforms.u_size.value.toArray()).toEqual([0.0686, 0.0686]); expect(made[3].material.uniforms.u_brightness.value).toBe(azimuth.material.color)
    // a lit legend's under its lit mesh, shown while it is lit, in its colour; an unlit legend's ink has none
    expect(lit.children).toHaveLength(2)
    for (const [k, h] of (lit.children as THREE.Mesh<THREE.BufferGeometry, THREE.ShaderMaterial>[]).entries()) {
      expect(h.material.uniforms.u_colour.value).toBe((lit.material as THREE.MeshBasicMaterial).color); expect(h.material.uniforms.u_cover.value).toBe(ink(entries[k]).cover)
    }
    for (const h of u.halos) expect(h.layers.mask).toBe(2)
    const first = [...u.halos]
    attach(g)
    for (const h of first) expect(h.parent).toBeNull()
    expect([lens.children.length, scratch.children.length, fuel.children.length, azimuth.children.length, lit.children.length]).toEqual([1, 1, 1, 1, 2])
    delete g.userData.rwr; pit.windows = []
    attach(g); expect(u.halos.length).toBe(4)   // no windows laid, no azimuth indicator
  })

  it('leaves the dev repaint of the cockpit able to pass over a glow, which has no colour of its own', () => {
    expect(source).toContain('o.material.color?.setHex(hex); });')
  })
})
