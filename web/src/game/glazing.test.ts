import { describe, expect, it } from 'vitest'
import * as THREE from 'three'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { FACES, GLAZING, blend, capture, cone, dispose, due, fall, follow, interior, material, meet, phase, reflectance, repaint, scattered, seat, shared, spread, stale, type Interior } from './glazing'
import { pane } from './model'
import { place } from './place'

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
    const past = meet(v(5.3, 1.15, 0), v(1, 0.4, 0).normalize(), centre, bar)!   // passing under it and on behind it, to the panel where it comes out
    expect([past.x, past.y]).toEqual([expect.closeTo(0.5, 2), expect.closeTo(0.05, 2)])
    expect(meet(v(5.3, 1.26, 0), v(1, 0, 0), centre, bar)!.x).toBeCloseTo(0.3, 2)   // straight into it: met on it
    expect(meet(v(5.3, 1.26, 0), v(1, -0.05, 0).normalize(), centre, bar)!.x).toBeCloseTo(0.3, 2)
    const f = material(shared(), world(), 'vec3 shown(vec3 c,float e){ return c; }', '', 1.5, [1, 1, 1]).fragmentShader
    expect(f).toContain('float seen(vec3 q){ return FAR*textureCube(u_distance,q).r; }')
    expect(f).toContain('bool beyond(vec3 q){ return length(q)>=seen(q); }')
    expect(f).toContain('if(!beyond(o+d*s)){ last=s; behind=false; continue; }')
    expect(f).toContain('if(behind) continue;')
    expect(f).toContain('for(int h=0;h<HALVINGS;h++){ float middle=0.5*(last+s); if(beyond(o+d*middle)) s=middle; else last=middle; }')
    expect(f).toContain('float r=length(q), across=length(cross(q,d))/r, span=min(TEXELS*texel*r/max(across,0.001),SPAN);')
    expect(f).toContain('if(abs(seen(q+d*span)-seen(o+d*max(last-span,0.0)))<=STEEP*(2.0*span+s-last)*across+SLACK){ t=s; break; }')
    expect(f).toContain('behind=edge=true;')
    expect(f).toContain('if(t>0.0) cockpit=textureCube(u_interior,o+d*t).rgb;')
    expect(f).toContain('light+=returned(c,u_index,u_tint)*cockpit;')
    expect(f).toContain(`const float FAR=${GLAZING.far.toExponential(6)}, REACH=${GLAZING.reach.toExponential(6)}; const int STEPS=${GLAZING.steps}, HALVINGS=${GLAZING.halvings};`)   // i18n-format-ok: a GLSL literal, never shown to a user
    expect(f).toContain(`const float TEXELS=${GLAZING.texels.toExponential(6)}, SPAN=${GLAZING.span.toExponential(6)}, STEEP=${GLAZING.steep.toExponential(6)}, SLACK=${GLAZING.slack.toExponential(6)}, DROP=${GLAZING.drop.toExponential(6)}, LIP=${GLAZING.lip.toExponential(6)};`)   // i18n-format-ok: a GLSL literal, never shown to a user
  })

  it("never lands on the slope a map draws between an edge's two sides, however closely it looks", () => {
    // a ledge 0.4 m off below the eye's level and a panel 0.9 m off above it, on a map that runs straight from one to the other across a texel
    const centre = v(0, 0, 0), texel = 2 / 512, ledge = 0.4, panel = 0.9
    const mapped = (u: THREE.Vector3) => { const a = Math.atan2(u.y, u.x) / texel; return a <= -0.5 ? ledge : a >= 0.5 ? panel : ledge + (a + 0.5) * (panel - ledge) }
    for (let k = 0; k < 40; k++) {
      const p = v(0.5 + 0.01 * k, 0.12, 0), d = v(-0.1, -1, 0).normalize()   // down past the ledge's edge, behind it
      for (const halvings of [3, 5, 8, 14]) for (const steps of [GLAZING.steps, 48]) {
        const met = meet(p, d, centre, mapped, steps, halvings, texel)
        expect(met, `${k} ${halvings} ${steps}`).toBeNull()
      }
    }
    const height = (x: number) => (x <= -0.002 ? 0 : x >= 0.002 ? 1 : (x + 0.002) / 0.004)   // the plan's: a floor and a block a metre tall
    for (let k = 1; k < 40; k++) for (const halvings of [3, 5, 8, 14]) {
      const found = fall(v(-0.3, 0.02 * k + 0.1, 0), v(1, -0.05, 0).normalize(), height, GLAZING.drop, GLAZING.steps, halvings)!
      expect(found.wall, `${k} ${halvings}`).toBe(true)   // into the block's side
      expect(height(found.at.x)).toBe(1)   // whose top's colour it takes, clear of the slope
    }
  })

  it('reads what the eye does not see from the plan drawn from above: the glareshield the windscreen reflects', () => {
    // a glareshield, level at 1.1 m from x 5.6 to 6.6, over a floor at 0.3, a rail along the side 2 cm wide and 12 tall on it
    const shield = (x: number, z: number) => (x < 5.6 ? 0.3 : Math.abs(z - 0.3) < 0.01 ? 1.22 : 1.1)
    const pane = v(6.2, 1.25, 0.05), sight = pane.clone().sub(v(5.2, 1.257, 0)).normalize(), normal = v(-0.55, -0.83, 0).normalize()
    const d = sight.clone().addScaledVector(normal, -2 * sight.dot(normal))   // the windscreen, raked, sends the sight down
    expect(d.y).toBeLessThan(-0.5)
    const { at, wall } = fall(pane, d, shield)!
    expect(wall).toBe(false)
    expect(at.y).toBeCloseTo(1.1, 2)
    expect(at.distanceTo(pane.clone().addScaledVector(d, (1.1 - pane.y) / d.y))).toBeLessThan(0.005)
    expect(fall(v(6.2, 1.21, 0.25), v(0, -0.1, 1).normalize(), shield)!.at.z).toBeCloseTo(0.29, 2)   // into the rail's side a centimetre below its top: the rail
    const foot = fall(v(6.2, 1.105, 0.25), v(0, -0.01, 1).normalize(), shield, 0.3)!   // into its foot, which the plan does not see: a wall, of its top's colour
    expect([foot.wall, shield(foot.at.x, foot.at.z)]).toEqual([true, 1.22])
    expect(fall(v(5.4, 0.9, 0), v(1, -0.2, 0).normalize(), shield)!.wall).toBe(true)   // in under the glareshield
    expect(fall(v(6.2, 1.25, 0), v(0, 1, 0), shield)).toBeNull()   // up and away
    // the canopy's frame, beside the glass, standing 25 cm over the glareshield
    const framed = (x: number, z: number) => (Math.abs(x - 6.0) < 0.03 ? 1.35 : shield(x, z)), low = v(5.95, 1.25, 0), way = v(0.6, -0.5, 0).normalize()
    const beyond = fall(low, way, framed)!.at
    expect([beyond.x, beyond.y]).toEqual([expect.closeTo(6.13, 2), expect.closeTo(1.1, 2)])   // passed in under, and followed on from where it comes out
    const length = beyond.distanceTo(low)
    expect(fall(low, way, framed, length + 0.01)!.at.distanceTo(beyond)).toBeLessThan(1e-9)
    expect(fall(low, way, framed, length - 0.01)!.wall).toBe(true)   // it had met what the cube holds
    const f = material(shared(), world(), '', '', 1.5, [1, 1, 1]).fragmentShader   // the shader's, the same, up to where it meets what the eye's cube holds, or all the way where the cube has it behind an edge
    expect(f).toContain('if(t>0.0||edge){ float before=t>0.0?t-SLACK:DROP; bool inside=false, wall=false; last=0.0;')
    expect(f).toContain('span=min(TEXELS/max(length(d.zx*u_plan.zw*vec2(textureSize(u_below,0))),0.001),SPAN);')
    expect(f).toContain('if(DROP*float((k-1)*(k-1))/float(STEPS*STEPS)>=before) break;')
    expect(f).toContain('if(inside) continue;')
    expect(f).toContain('inside=true; } }')
    expect(f).toContain('vec2 placed(vec3 q){ return (q.zx-u_plan.xy)*u_plan.zw; }')
    expect(f).toContain('float height(vec3 q){ return u_top-FAR*texture2D(u_below,placed(q)).r; }')
    expect(f).toContain('float s=DROP*float(k*k)/float(STEPS*STEPS);')
    expect(f).toContain('if(!under(p+d*s)){ last=s; inside=false; continue; }')
    expect(f).toContain('if(abs(there-height(p+d*(last-span)))<=STEEP*(2.0*span+s-last)*level+SLACK||max(height(at),there)-at.y<=LIP){ if(s<before) cockpit=texture2D(u_above,placed(at)).rgb; break; }')
    expect(f).toContain('if(t<0.0&&!wall){ cockpit=texture2D(u_above,placed(past)).rgb; wall=true; }')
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
    for (const k of ['u_eye', 'u_sun', 'u_interior', 'u_distance', 'u_above', 'u_below', 'u_plan', 'u_top', 'u_reflect', 'u_centre', 'u_detail'] as const) expect(a.uniforms[k]).toBe(frame[k])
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
    // its pane is hidden from the seat, and nothing but this asks where it stands as the canopy slides (place.ts)
    canopy.visible = false; slide.position.x += 0.4; place(jet)
    follow(s, list[0] as THREE.ShaderMaterial, jet, camera, sun, frame)
    expect(v(0, 0, 0).applyMatrix4(s.matrixWorld).applyMatrix4(jet.matrixWorld.clone().invert()).toArray()).toEqual([4.2, 1.3, 0].map((n) => expect.closeTo(n, 6)))
    // three calls it as it draws the mesh
    camera.position.set(5.0, 1.3, 0.1).applyMatrix4(jet.matrixWorld); camera.updateMatrixWorld()
    s.onBeforeRender(null as unknown as THREE.WebGLRenderer, new THREE.Scene(), camera, geometry, list[0], null as unknown as THREE.Group)
    expect(frame.u_eye.value.x).toBeCloseTo(5.0, 6)
  })

  it('draws a face of its cube when one is due: every face again once what the cockpit shows changes, and its distances once the eye moves', () => {
    const it0 = interior(16, 1, THREE.UnsignedByteType, new THREE.Box3(v(3.3, 0.8, -0.4), v(6.7, 1.46, 0.4)))
    const eye = v(5.2, 1.26, 0), top = it0.plan.at.clone()
    const name = (view: ReturnType<typeof due>) => (view === it0.eye ? 'eye' : view === it0.plan ? 'plan' : view)
    const runs = (key: string, every: number, n: number, shape = 's', canopy = '0') => Array.from({ length: n }, () => name(due(it0, key, shape, eye, canopy, every)))
    expect(runs('a', 1, 8)).toEqual(['plan', 'eye', 'eye', 'eye', 'eye', 'eye', null, null])   // the plan's one face, then the cube's
    expect([it0.eye.at.toArray(), it0.plan.at.toArray()]).toEqual([eye.toArray(), top.toArray()])   // the cube from the eye, the plan from the glass's top
    it0.eye.measuring = it0.plan.measuring = 0   // their distances drawn, as capture counts them
    expect(runs('a', 1, 2)).toEqual([null, null])   // nothing changed: nothing drawn
    expect(runs('b', 3, 19).filter(Boolean).length).toBe(6)
    expect(runs('c', 3, 3)).toEqual([null, null, 'plan'])
    expect([it0.eye.measuring, it0.plan.measuring]).toEqual([0, 0])   // the eye where it was: no distances
    expect(runs('d', 0, 3)).toEqual([null, null, null])
    expect(runs('e', 1, 7).filter(Boolean).length).toBe(6)
    eye.x += 0.05
    expect(runs('e', 1, 1, 't')).toEqual(['eye'])   // the eye moved, the cockpit showing the same: the whole cube again, its distances with it, and the plan as it stands
    expect([it0.eye.pending, it0.eye.measuring, it0.plan.measuring]).toEqual([FACES.length - 1, FACES.length, 0])
    expect(it0.eye.at.x).toBeCloseTo(5.25, 9)
    eye.x += 0.001; runs('e', 1, 1, 't'); expect(it0.eye.at.x).toBeCloseTo(5.25, 9)   // each of its faces drawn from the one place, however the eye stirs
    expect(runs('e', 1, 1, 't', '1')).toEqual(['plan'])   // the canopy moved: both
    expect([it0.eye.measuring, it0.plan.measuring]).toEqual([FACES.length, 1])
  })

  it("draws the displays' pictures again once they change and every face stands", () => {
    const it0 = interior(16, 1, THREE.UnsignedByteType, new THREE.Box3(v(3.3, 0.8, -0.4), v(6.7, 1.46, 0.4)))
    const eye = v(5.2, 1.26, 0)
    expect(stale(it0, 'p')).toBe(false)   // faces still to draw, which will show them
    while (due(it0, 'a', 's', eye, '0', 1));
    expect([stale(it0, 'p'), stale(it0, 'p'), stale(it0, 'q')]).toEqual([true, false, true])
    due(it0, 'b', 's', eye, '0', 1); expect(stale(it0, 'r')).toBe(false)
    while (due(it0, 'b', 's', eye, '0', 1));
    expect(stale(it0, 'r')).toBe(true)
  })

  it("draws its faces in turn from the eye, turned as the jet is, never the one looking up at the canopy, and their distances while due", () => {
    const box = new THREE.Box3(v(3.3, 0.8, -0.4), v(6.7, 1.46, 0.4)), it0 = interior(16, 1, THREE.UnsignedByteType, box), eye = it0.eye
    const head = new THREE.Mesh(), body = new THREE.Mesh(); head.layers.set(2); body.layers.set(1); body.layers.enable(2)   // the pilot's head on the mirrors' layer alone, his body on the cockpit's too
    for (const c of [...eye.cameras, ...it0.plan.cameras]) { expect(c.layers.mask).toBe(2); expect(c.layers.test(head.layers)).toBe(false); expect(c.layers.test(body.layers)).toBe(true) }   // no face looks out from inside the helmet; the knees and hands are reflected
    expect([eye.distance.width, eye.distance.texture.type, eye.distance.texture.format, eye.measuring]).toEqual([16 * GLAZING.fine, THREE.UnsignedByteType, THREE.RedFormat, FACES.length])
    expect([eye.target.width, eye.target.texture.format]).toEqual([16, THREE.RGBAFormat])
    expect(GLAZING.fine).toBeGreaterThan(1)   // the distances finer than the colours
    expect(FACES).not.toContain(2)
    const scene = new THREE.Scene()
    const calls: { target: unknown; face: number; look?: THREE.Vector3; clear: number[]; cleared?: boolean }[] = []
    let clear = [0, 0, 0]
    const renderer = {
      setClearColor: (c: THREE.Color) => { clear = c.toArray() },
      setRenderTarget: (target: unknown, face: number) => calls.push({ target, face, clear }),
      render: (_s: unknown, camera: THREE.Camera) => Object.assign(calls[calls.length - 1], { look: camera.getWorldDirection(v(0, 0, 0)), clear }),
      clear: () => Object.assign(calls[calls.length - 1], { cleared: true, clear }),
    } as unknown as THREE.WebGLRenderer
    const jet = new THREE.Group(); jet.position.set(10, 2000, 3); jet.rotation.set(0.2, 0.9, -0.4); jet.updateMatrixWorld(true)
    const turn = jet.quaternion
    eye.at.set(5.2, 1.26, 0)
    for (const _ of FACES) capture(renderer, scene, eye, jet)
    const axes = [v(1, 0, 0), v(-1, 0, 0), v(0, 1, 0), v(0, -1, 0), v(0, 0, 1), v(0, 0, -1)]
    const colours = calls.filter((c) => c.target === eye.target), distances = calls.filter((c) => c.target === eye.distance && c.look)
    expect(colours.map((c) => c.face)).toEqual(FACES)
    expect(distances.map((c) => c.face)).toEqual(FACES)
    for (const c of [...colours, ...distances]) expect(c.look!.distanceTo(axes[c.face].clone().applyQuaternion(turn))).toBeLessThan(1e-6)
    for (const c of colours) expect(c.clear).toEqual([0, 0, 0])
    for (const c of distances) expect(c.clear).toEqual([1, 1, 1])
    expect(calls.filter((c) => c.cleared).map((c) => [c.target === eye.distance, c.face, c.clear])).toEqual([[true, 2, [1, 1, 1]]])   // the face looking up holds nothing, once
    expect(eye.rig.position.distanceTo(v(5.2, 1.26, 0).applyMatrix4(jet.matrixWorld))).toBeLessThan(1e-9)
    calls.length = 0
    capture(renderer, scene, eye, jet)
    expect(calls.map((c) => c.target === eye.target)).toEqual([true])   // the distances drawn: the colours alone
    calls.length = 0
    capture(renderer, scene, it0.plan, jet)   // the plan, from the glass's top straight down
    expect(calls.map((c) => [c.target === it0.plan.target, c.target === it0.plan.distance])).toEqual([[true, false], [false, true]])
    for (const c of calls) expect(c.look!.distanceTo(v(0, -1, 0).applyQuaternion(turn))).toBeLessThan(1e-6)
    expect([it0.plan.target.width, it0.plan.target.height, it0.plan.distance.height]).toEqual([8, 32, 32 * GLAZING.fine])
    const placed = spread(box, new THREE.Vector4()), camera = it0.plan.cameras[0], p = v(6.1, 1.1, 0.2)   // where the shader looks a point up is where the camera drew it, and as deep
    const seen = p.clone().applyMatrix4(jet.matrixWorld).project(camera), depth = -p.clone().applyMatrix4(jet.matrixWorld).applyMatrix4(camera.matrixWorldInverse).z
    expect((p.z - placed.x) * placed.z).toBeCloseTo((seen.x + 1) / 2, 9)
    expect((p.x - placed.y) * placed.w).toBeCloseTo((seen.y + 1) / 2, 9)
    expect(it0.plan.at.y - depth).toBeCloseTo(1.1, 9)
    const gone: unknown[] = [], heard = (what: string, t: THREE.WebGLRenderTarget) => t.addEventListener('dispose', () => gone.push(what))
    heard('colours', eye.target); heard('distances', eye.distance); heard('plan', it0.plan.target); heard('depths', it0.plan.distance)
    dispose(it0); expect(gone).toEqual(['colours', 'distances', 'plan', 'depths'])
  })

  it('measures each mesh as it is posed and on the sides it is drawn on, and nothing seen through', () => {
    const it0 = interior(16, 1, THREE.UnsignedByteType, new THREE.Box3(v(3.3, 0.8, -0.4), v(6.7, 1.46, 0.4))), scene = new THREE.Scene(), jet = new THREE.Group()
    const mesh = (name: string, m: THREE.Material | THREE.Material[]) => { const o = new THREE.Mesh(new THREE.BufferGeometry(), m); o.name = name; o.layers.set(1); scene.add(o); return o }
    const front = new THREE.MeshStandardMaterial(), both = new THREE.MeshStandardMaterial({ side: THREE.DoubleSide }), glass = new THREE.MeshStandardMaterial({ transparent: true })
    const panel = mesh('panel', front), sheet = mesh('sheet', both), combiner = mesh('combiner', glass), mixed = mesh('mixed', [both, glass])
    const elsewhere = mesh('elsewhere', front); elsewhere.layers.set(0)
    const line = new THREE.LineSegments(new THREE.BufferGeometry(), new THREE.LineBasicMaterial()); line.layers.set(1); scene.add(line)
    const hidden = new THREE.Group(), under = new THREE.Mesh(new THREE.BufferGeometry(), front); under.layers.set(1); hidden.visible = false; hidden.add(under); scene.add(hidden)
    const worn: Record<string, unknown>[] = []
    const renderer = { setClearColor: () => {}, setRenderTarget: () => {}, clear: () => {},
      render: () => worn.push({ panel: panel.material, sheet: sheet.material, combiner: combiner.material, mixed: mixed.material, elsewhere: elsewhere.material, line: line.material, under: under.material }) } as unknown as THREE.WebGLRenderer
    capture(renderer, scene, it0.eye, jet)
    expect(worn[0]).toEqual({ panel: front, sheet: both, combiner: glass, mixed: [both, glass], elsewhere: front, line: line.material, under: front })
    const measured = worn[1] as Record<string, THREE.ShaderMaterial>, parts = worn[1].mixed as THREE.Material[]
    expect([measured.panel.name, measured.panel.side, measured.sheet.name, measured.sheet.side]).toEqual(['glazing.distance', THREE.FrontSide, 'glazing.distance', THREE.DoubleSide])
    expect(parts.map((m) => [m.name, m.visible])).toEqual([['glazing.distance', true], ['', false]])
    expect([measured.combiner.visible, measured.line.visible]).toEqual([false, false])   // the HUD's glass is no surface a sight stops at
    expect([measured.elsewhere, measured.under]).toEqual([front, front])   // what the view does not draw is left alone
    expect([panel.material, sheet.material, combiner.material, mixed.material]).toEqual([front, both, glass, [both, glass]])   // each back in its own
    const { vertexShader, fragmentShader } = measured.panel   // three poses it by its bones, its shape keys and its instances
    for (const chunk of ['morphtarget_pars_vertex', 'skinning_pars_vertex', 'begin_vertex', 'morphtarget_vertex', 'skinbase_vertex', 'skinning_vertex', 'project_vertex']) expect(vertexShader).toContain(`#include <${chunk}>`)
    expect(vertexShader.indexOf('<skinning_vertex>')).toBeLessThan(vertexShader.indexOf('<project_vertex>'))
    expect(fragmentShader).toContain(`gl_FragColor=vec4((isOrthographic?-v_seen.z:length(v_seen))/${GLAZING.far.toExponential(6)},0.0,0.0,1.0);`)   // i18n-format-ok: a GLSL literal, never shown to a user
    expect(() => { it0.eye.measuring = 1; capture({ ...renderer, render: () => { if (panel.material !== front) throw new Error('lost') } } as unknown as THREE.WebGLRenderer, scene, it0.eye, jet) }).toThrow('lost')
    expect(panel.material).toBe(front)   // even where the drawing fails
  })

  it("draws the displays' faces alone over the faces that show them, tested against the depths they were drawn at", () => {
    const it0 = interior(16, 1, THREE.UnsignedByteType, new THREE.Box3(v(3.3, 0.8, -0.4), v(6.7, 1.46, 0.4))), scene = new THREE.Scene(), jet = new THREE.Group()
    it0.eye.at.set(5.2, 1.26, 0)
    const display = new THREE.Mesh(new THREE.PlaneGeometry(0.1, 0.1), new THREE.MeshBasicMaterial({ polygonOffsetUnits: 3 })), cover = new THREE.Mesh(display.geometry, new THREE.MeshStandardMaterial({ transparent: true }))
    display.position.set(5.8, 1.1, 0.1); display.rotation.y = -Math.PI / 2; display.add(cover)
    const panel = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshStandardMaterial()), sun = new THREE.DirectionalLight()
    for (const o of [display, cover, panel, sun]) o.layers.set(1)
    panel.layers.enable(2)
    jet.add(display, panel, sun); scene.add(jet); jet.position.set(100, 3000, -40); jet.rotation.set(0.1, 2, 0.3); scene.updateMatrixWorld(true)
    const draws: unknown[] = []; let target: unknown = null
    const renderer = { autoClear: true, setRenderTarget: (t: unknown, face: number) => { target = [t === it0.eye.target ? 'eye' : t === it0.plan.target ? 'plan' : '?', face] },
      render: (_s: unknown, camera: THREE.Camera) => draws.push([target, [display, cover, panel, sun].map((o) => o.layers.test(camera.layers)), renderer.autoClear, display.material.polygonOffset, display.material.polygonOffsetUnits, display.material.depthWrite]) }
    expect(repaint(renderer as unknown as THREE.WebGLRenderer, scene, it0.eye, jet, [display])).toBe(1)
    const as = [[true, true, false, true], false, true, -1, false]   // the display and its glass under the cockpit's lights, uncleared, nearer by a hair, and leaving the depths
    expect(draws).toEqual([[['eye', 0], ...as]])   // the face ahead, not the four that do not see it
    expect([renderer.autoClear, panel.layers.mask, display.material.polygonOffset, display.material.polygonOffsetUnits, display.material.depthWrite]).toEqual([true, 6, false, 3, true])
    display.visible = false; draws.length = 0
    expect(repaint(renderer as unknown as THREE.WebGLRenderer, scene, it0.eye, jet, [display])).toBe(0)
  })
})

describe('the seat glass in the engine', () => {
  type Mesh = THREE.Mesh & { userData: Record<string, unknown> }
  const setup = (q: number) => {
    const g = new THREE.Group(), xo = new THREE.Group(), canopy = new THREE.Mesh(), windscreen = new THREE.Mesh()
    xo.add(canopy, windscreen); g.add(xo); g.position.set(0, 1000, 0); g.updateMatrixWorld(true)
    const seats = [canopy, windscreen].map((pane) => { const s = new THREE.Mesh() as Mesh; s.userData.glazing = pane; return s })
    const lamp = new THREE.Mesh(), legend = new THREE.Mesh(); lamp.visible = legend.visible = false
    const screen = new THREE.Mesh(new THREE.PlaneGeometry(0.1, 0.1), new THREE.MeshBasicMaterial({ color: 0 })); screen.position.set(5.8, 1.1, 0.1); screen.rotation.y = -Math.PI / 2; screen.layers.set(1)
    const panel = new THREE.Mesh(new THREE.PlaneGeometry(), new THREE.MeshStandardMaterial()); panel.layers.set(1)
    const silvered = new THREE.MeshStandardMaterial(), live = new THREE.MeshStandardMaterial(), dark = new THREE.MeshStandardMaterial(), bezel = new THREE.MeshStandardMaterial()
    const mirrors = [new THREE.Mesh(new THREE.PlaneGeometry(), live), new THREE.Mesh(new THREE.PlaneGeometry(), [bezel, silvered])]   // one showing the live view, one its own glass on a mesh of two finishes
    for (const m of mirrors) m.layers.set(1)
    g.add(screen, panel, ...mirrors); g.updateMatrixWorld(true)
    const state = { now: 0, renders: [] as unknown[], target: 'canvas' as unknown, clear: new THREE.Color(0.1, 0.2, 0.3), alpha: 0.5, autoClear: false }
    const renderer = {
      getRenderTarget: () => state.target, setRenderTarget: (t: unknown) => { state.target = t }, getClearAlpha: () => state.alpha,
      getClearColor: (c: THREE.Color) => c.copy(state.clear), setClearColor: (c: THREE.Color | number, a: number) => { state.clear = new THREE.Color(c); state.alpha = a },
      get autoClear() { return state.autoClear }, set autoClear(b: boolean) { state.autoClear = b },
      render: (_s: unknown, camera: THREE.Camera) => state.renders.push({ camera, airframe: xo.visible, adaptation: adaptation.value.toArray(), distance: panel.material.name === 'glazing.distance', glow: halo.visible, outside: position.visible || strobe.visible, shines: [screen, lamp, legend].map((o) => o.visible), panel: panel.layers.test(camera.layers), screen: screen.layers.test(camera.layers),
        mirrors: mirrors.map((m) => [m.material].flat().map((one) => [live, silvered, dark, bezel].indexOf(one))) }),
      clear: () => {},
      extensions: { has: () => true },
    }
    const adaptation = { value: v(2, 2, 2) }
    const halo = new THREE.Mesh(), position = new THREE.Points(), strobe = new THREE.Points(), landing = new THREE.Points(); landing.visible = false
    const u = { seats, halos: [halo], frame: shared(), interior: null as Interior | null, box: new THREE.Box3(v(3.3, 0.8, -0.4), v(6.7, 1.46, 0.4)), faces: 0, repaints: 0, off: { glass: false, capture: false, halo: false },
      eye: v(0, 0, 0), sun: v(0, 0, 0), turn: new THREE.Quaternion(), inverse: new THREE.Matrix4(), held: v(0, 0, 0), clear: new THREE.Color() }
    const cfg = { effects_quality: q, tod: 'day' }
    const scene = new THREE.Scene(); scene.add(g)
    const pit = { fitted: { lamps: new Map([['master', lamp]]), lit: new Map([['caution', legend]]) }, windows: [], dark }
    const mirror = { faces: [{ mesh: mirrors[0], index: 0 }, { mesh: mirrors[1], index: 1 }] }, clock = { now: () => state.now }
    const ownship = { group: g, canopy: 0 }
    g.userData.exterior = { object: xo, canopy }
    g.userData.screens = [{ mesh: screen }]
    const camera = new THREE.PerspectiveCamera(); camera.position.set(5.2, 1001.26, 0)
    const fn = new Function('THREE', 'GLAZING', 'glazing_interior', 'glazing_spread', 'glazing_due', 'glazing_stale', 'glazing_face', 'glazing_repaint', 'glazing_dispose', 'renderer', 'scene', 'cfg', 'ownship', 'pit_new', 'pit_glazing', 'PIT_ADAPTATION', 'cockpit_cam', 'sun_dir', 'lighting', 'LAYER_OWN', 'mirror', 'performance', 'aircraft_lights',
      `let canopy_gone=false, unpowered=false; const pit_laid=[];
      ${lift('mirror_worn')}
      ${lift('mirror_wear')}
      ${lift('pit_glazing_key')}
      ${lift('pit_glazing_faces')}
      ${lift('pit_glazing_pictures')}
      ${lift('pit_glazing_shape')}
      ${lift('pit_glazing_frame')}
      return { frame: pit_glazing_frame, key: () => pit_glazing_key(ownship.group), pictures: () => pit_glazing_pictures(ownship.group), shape: () => pit_glazing_shape(ownship.group), jettison: () => { canopy_gone=true; } };`)
    const made = fn(THREE, GLAZING, interior, spread, due, stale, capture, repaint, dispose, renderer, scene, cfg, ownship, pit, u, adaptation, camera, v(0, 0.866, 0.5), { mode: 'day', warn: 1 }, 1, mirror, clock, { pos: [position], strobe: [strobe], landing: [landing] }) as
      { frame: () => void; key: () => string; pictures: () => string; shape: () => string; jettison: () => void }
    return { ...made, u, state, renderer, cfg, scene, adaptation, lamp, legend, screen, panel, mirrors, live, silvered, bezel, seats, canopy, xo, camera, halo, ownship, outside: [position, strobe, landing] }
  }

  it("draws a face of the cockpit's cube a frame, without the airframe or the glows and before the eye's gain, and leaves the renderer as it found it", () => {
    const s = setup(2)
    s.frame()
    expect(s.u.interior).not.toBeNull()
    expect(s.state.renders.length).toBe(2)   // the face, and its distances
    expect(s.state.renders[0]).toMatchObject({ airframe: false, adaptation: [1, 1, 1], distance: false, glow: false })
    expect(s.state.renders[1]).toMatchObject({ airframe: false, distance: true, glow: false })
    expect([s.state.target, s.state.alpha, s.state.autoClear, s.state.clear.toArray()]).toEqual(['canvas', 0.5, false, [0.1, 0.2, 0.3]])
    expect([s.xo.visible, s.scene.matrixWorldAutoUpdate, s.adaptation.value.toArray(), s.panel.material.name, s.halo.visible]).toEqual([true, true, [2, 2, 2], '', true])
    expect(s.u.frame.u_reflect.value).toBe(1)
    const { eye, plan } = s.u.interior!
    expect([s.u.frame.u_interior.value, s.u.frame.u_distance.value, s.u.frame.u_above.value, s.u.frame.u_below.value]).toEqual([eye.target.texture, eye.distance.texture, plan.target.texture, plan.distance.texture])
    expect([s.u.frame.u_top.value, ...s.u.frame.u_plan.value.toArray()]).toEqual([1.46, -0.4, 3.3, 1 / 0.8, 1 / (6.7 - 3.3)])   // over the glass's box
    expect(s.u.frame.u_centre.value.y).toBeCloseTo(1.26, 6)   // the eye, in the jet's frame
    const head = new THREE.Mesh(); head.layers.set(2)   // the pilot's head, on the mirrors' layer alone (LAYER_MIRROR)
    for (const r of s.state.renders as { camera: THREE.Camera }[]) { expect(r.camera.layers.mask).toBe(2); expect(r.camera.layers.test(head.layers)).toBe(false) }   // the cockpit's layer (LAYER_OWN)
    for (let k = 0; k < 5; k++) s.frame()
    const all = FACES.length + 1, run = (n: number) => { const from = s.state.renders.length; for (let k = 0; k < n; k++) s.frame(); return s.state.renders.length - from }
    expect(s.state.renders.length).toBe(2 * all)   // the plan and the whole cube
    run(1); expect(run(6)).toBe(0)   // the pictures laid over once, then nothing while the cockpit shows the same
    s.lamp.visible = true; expect(run(1)).toBe(1)   // a lamp lit: a face drawn again, the distances standing
    expect(run(8)).toBe(all - 1)
    s.camera.position.x += 0.05; expect(run(1)).toBe(2)   // the eye moved: a face and its distances again
    expect(run(8)).toBe(2 * FACES.length - 2)   // the cube's, not the plan's
    s.u.off.halo = true; s.camera.position.x += 0.05; s.frame(); expect(s.halo.visible).toBe(false)   // dev_glazing's switch outlasts the capture
  })

  it("lays the displays' pictures over their faces as they age or dim, drawing nothing else of the cockpit", () => {
    const s = setup(2)
    s.screen.material.color.setScalar(0.8)
    for (let k = 0; k < 8; k++) s.frame()
    const from = s.state.renders.length, faces = s.u.faces
    for (let k = 0; k < 4; k++) s.frame()
    expect(s.state.renders.length).toBe(from)
    s.state.now += 1000 * GLAZING.displays; s.frame(); s.frame()
    const drawn = s.state.renders.slice(from) as { panel: boolean; screen: boolean; airframe: boolean; glow: boolean; distance: boolean; adaptation: number[] }[]
    expect(drawn.length).toBe(1)   // the cube's face ahead, once
    expect(s.u.interior!.eye.cameras).toContain((drawn[0] as unknown as { camera: THREE.Camera }).camera)
    for (const d of drawn) expect(d).toMatchObject({ panel: false, screen: true, airframe: false, glow: false, distance: false, adaptation: [1, 1, 1] })
    expect([s.u.faces, s.panel.layers.mask, s.state.autoClear]).toEqual([faces, 2, false])
    s.screen.material.color.setScalar(0.3); s.frame(); expect([s.u.faces, s.state.renders.length]).toEqual([faces, from + 2])   // the knob turned: at once
    s.screen.material.color.setScalar(0); s.frame(); expect(s.state.renders.length).toBe(from + 3)   // switched off: once more, dark
    s.state.now += 9000 * GLAZING.displays; s.frame(); expect(s.state.renders.length).toBe(from + 3)   // and no more while none is lit
  })

  it('draws the plan without what shines, which the plan sees edge on, and the cube with it', () => {
    const s = setup(2)
    s.lamp.visible = true
    for (let k = 0; k < 6; k++) s.frame()
    const plan = s.u.interior!.plan.cameras[0], renders = s.state.renders as { camera: THREE.Camera; shines: boolean[] }[]
    expect(renders.filter((r) => r.camera === plan).map((r) => r.shines)).toEqual([[false, false, false], [false, false, false]])
    for (const r of renders) if (r.camera !== plan) expect(r.shines).toEqual([true, true, false])
    expect([s.screen.visible, s.lamp.visible, s.legend.visible]).toEqual([true, true, false])   // each shown again as it was
  })

  it("draws both without the jet's lights outside, which the airframe, left out, would hide", () => {
    const s = setup(2)
    for (let k = 0; k < 6; k++) s.frame()
    const renders = s.state.renders as { outside: boolean }[]
    expect(renders.length).toBe(12); expect(renders.filter((r) => r.outside)).toEqual([])
    expect(s.outside.map((o) => o.visible)).toEqual([true, true, false])   // each shown again as it was
  })

  it("draws the rear-view mirrors in the panels' paint, which is what the canopy sees in them, and gives each its own back", () => {
    const s = setup(2)
    for (let k = 0; k < 7; k++) s.frame()
    for (const r of s.state.renders as { mirrors: number[][]; distance: boolean }[]) if (!r.distance) expect(r.mirrors).toEqual([[2], [3, 2]])   // dark, on the finish that is a mirror alone
    expect(s.mirrors[0].material).toBe(s.live)
    expect(s.mirrors[1].material).toEqual([s.bezel, s.silvered]); expect((s.mirrors[1].material as THREE.Material[])[1]).toBe(s.silvered)
    expect(lift('pit_new_attach')).toMatch(/if\(!pit_new\.dark\)\{ const m=pit_new\.dark=new THREE\.MeshStandardMaterial\([^\n]*model_sky\(m\); mirror_mats\.push\(m\); \}/)   // lit by the sky as the panels are
  })

  it('sizes the cube by the effects quality, draws none at the lowest, and keys it on what the cockpit shows and its distances on the eye', () => {
    const s = setup(3)
    s.frame(); expect(s.u.interior!.eye.target.width).toBe(GLAZING.size[3])
    for (let k = 0; k < 7; k++) s.frame()
    s.ownship.canopy = 1; s.frame(); expect([s.u.interior!.plan.pending, s.u.interior!.eye.measuring]).toEqual([0, FACES.length])   // the canopy moved: both views and their distances again
    s.cfg.effects_quality = 0; s.frame()
    expect(s.u.interior).toBeNull(); expect(s.u.frame.u_reflect.value).toBe(0); expect(s.u.frame.u_detail.value).toBe(0)
    expect([s.u.frame.u_distance.value, s.u.frame.u_above.value, s.u.frame.u_below.value]).toEqual([null, null, null])
    const a = s.key(); expect(s.key()).toBe(a)
    s.lamp.visible = true; const b = s.key(); expect(b).not.toBe(a)
    const p = s.pictures(); s.screen.material.color.setScalar(0.8); const p0 = s.pictures(); expect(p0).not.toBe(p)
    const rwr = new THREE.Mesh(new THREE.CircleGeometry(), new THREE.MeshBasicMaterial({ color: 0 })); s.ownship.group.userData.rwr = { mesh: rwr }
    const p1 = s.pictures(); rwr.material.color.setScalar(1); expect(s.pictures()).not.toBe(p1)   // the RWR's azimuth indicator powered
    s.state.now += 1000 * GLAZING.displays
    expect(s.key()).toBe(b)   // none of which is the rest of the cockpit's, drawn no oftener for them
    s.cfg.tod = 'night'; const d = s.key(); expect(d).not.toBe(b)
    const e = s.shape(); s.camera.position.z += 0.05; expect(s.shape()).not.toBe(e); expect(s.key()).toBe(d)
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
