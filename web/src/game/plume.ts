// The afterburner's flame behind each nozzle. Each engine draws one mesh over the
// plume's envelope, additively and without writing depth; its shader marches every view ray
// through an axisymmetric field of the exhaust's temperature and sums the light the hot gas
// gives off at three wavelengths (Planck's law), so the colour cools from yellow-white to
// orange to red as the gas mixes out, and the shock diamonds of an overexpanded jet show as
// hotter discs on its axis. One radiance serves day and night: every material tone-maps
// before it blends, so the flame adds shown(B + F) - shown(B), with B the light the scene
// behind it holds. By day the sky's light leaves only the hottest gas showing past the
// nozzle; at night the whole flame shows. A jet too far for its flame to cover a few pixels
// draws it as a point holding the same light, and the ownship lights what is round its tail.
//
// The field is laid out in exit diameters (De): s along the axis from the exit plane, q out
// from it. Its shape does not change with power, so it is sampled once into a texture; the
// stage sets the exit's size and the gas's peak temperature, the flight Mach the diamonds.
import * as THREE from 'three'
import { LIFTED } from './bending'
import { VEIL, air } from './trail'
import { FOG } from './atmosphere'

export const PLUME = {
  // R9, the exhaust's exit radius in metres at military power and at maximum reheat: tm100159
  // figures 13-15 (23.0-24.2 cm and 32.7-34.4 cm), their middles. The drawn petals open in
  // step with the reheat stage (engine.ts exterior_pose), and so does this.
  radius: [0.236, 0.3355] as [number, number],
  // The hottest gas at the exit, K, by reheat stage: 3750 R at maximum and 3400 R at partial
  // reheat (PLA 120, three quarters of the way from minimum to maximum), tm88273. The
  // minimum zone's is guessed on the same line.
  temperature: [[0, 1560], [0.75, 1889], [1, 2083]] as [number, number][],
  air: 288,
  // The exit's gas is hottest in a ring 1.25-2 in inside the nozzle's edge (q 0.44 of a 26.4 in
  // exit) and coolest at the centre, 2745 R against 3750 R at maximum (tm88273): the centre's
  // rise over the air is 0.69 of the ring's. They mix out over the first diameters.
  ring: 0.44,
  centre: 0.69,
  mixed: 2,
  // The hot core closes over `core` diameters, its radius shrinking as 1 - (s/core)^close and
  // its axis cooling by `cool` of its rise on the way; the layer mixing it with the air
  // thickens by `spread` a diameter from `width` at the exit; past the core the axis cools as
  // (core/s)^decay, steeply enough that nothing shows past 8 De. Fitted to US Navy photos of F/A-18s at maximum reheat on the catapult: at dusk
  // (130510-N-XQ474-163) the flame shows to 6.6 De, about 1 De wide to 3.5 De and 0.4 De at
  // 5.9, and its light falls ninefold over its last De; at night (011218-N-8391L-025) the
  // camera saturates it to 6.3 De, and even so it has faded by 8.
  core: 6.6,
  close: 3,
  cool: 0.1,
  width: 0.03,
  spread: 0.085,
  decay: 2.5,
  // Shock diamonds: a disc every `spacing` diameters from `first`, `sigma` thick along the axis,
  // each raising the gas's temperature by up to `amplitude`, held while the core's radius is
  // over 1/hold, so the last still stands over its troughs. The dusk photo shows five, at 0.87, 2.13, 3.47, 4.67 and 5.87 De (±0.15, its
  // view's foreshortening read off the exits' ellipses), each 1.5-2.3 times its troughs' light.
  // The nozzle runs overexpanded in reheat at M 0.3, which gives strong diamonds, and properly
  // expanded at M 0.87, which gives almost none (tm88273 figure 6).
  first: 0.9,
  spacing: 1.25,
  sigma: 0.15,
  amplitude: 0.12,
  hold: 10,
  mach: [0.3, 0.87] as [number, number],
  floor: 0.1,
  // The flame's light in the scene's units for each metre of gas at the reference temperature
  // (the red of 2083 K): seen side on at the exit it adds 0.84 times the day sky's horizon red,
  // and at dusk, against a sky about a tenth as bright, 3 times its red at the 3.5 De diamond
  // and 0.4 times at 6.5 De, as US Navy photos show: an overcast-day launch (VFA-151 from USS
  // Abraham Lincoln, 18 July 2008), its flame 0.8 times the sky's red just past the nozzles
  // seen 30° off the axis, through about twice the side-on gas, and the dusk photo, 3.5 and
  // 0.3 times. The violet of the burning layer where fuel and air still mix fades over `burn`
  // diameters and ends as the core closes: it gives the dusk photo's mid-flame blue, 0.22 of
  // its red where the gas's own glow gives 0.07, and the night photo's pink-lavender end.
  gain: 2.5,
  violet: 0.12,
  burn: 2.5,
  // Below this the gas gives off under 1e-4 of the reference red: the envelope stops there.
  visible: 1150,
  // The light the scene holds behind a flame, as a share of the sky's horizon in the view's
  // direction (the lit materials' fog colour).
  back: 0.6,
  // The point a distant flame is drawn as, in pixels at 1080 lines, and the flame's length on
  // screen over which the mesh takes over from it.
  point: 2.5,
  handover: [4, 10] as [number, number],
}

const SAMPLES = { along: 160, across: 48 }
const WAVES: [number, number, number] = [0.61, 0.55, 0.465]   // µm: red, green and blue
const SECOND = 14388   // µm K, Planck's second radiation constant
const REFERENCE = 2083

const clamp = (x: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, x))
const smooth = (a: number, b: number, x: number) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t) }

// radius is the exhaust's exit radius in metres at reheat stage `stage` (0..1).
export function radius(stage: number): number {
  const [low, high] = PLUME.radius
  return low + (high - low) * clamp(stage, 0, 1)
}

// heat is the hottest gas at the exit, K, at reheat stage `stage`.
export function heat(stage: number): number {
  const keys = PLUME.temperature, s = clamp(stage, 0, 1)
  for (let i = 1; i < keys.length; i++) {
    if (s <= keys[i][0]) { const [a, ta] = keys[i - 1], [b, tb] = keys[i]; return ta + (tb - ta) * (s - a) / (b - a) }
  }
  return keys[keys.length - 1][1]
}

// diamonds is the share of PLUME.amplitude the shock diamonds reach at flight Mach `mach`.
export function diamonds(mach: number): number {
  const [strong, none] = PLUME.mach
  return PLUME.amplitude * Math.max(PLUME.floor, clamp((none - mach) / (none - strong), 0, 1))
}

// field is the plume's shape at s diameters aft of the exit and q out from its axis: the gas's
// rise over the air as a share of the exit's hottest (theta), the weight of a shock diamond
// there, and the burning layer's violet.
export function field(s: number, q: number): [number, number, number] {
  const p = PLUME
  if (s < 0) return [0, 0, 0]
  const rc = 0.5 * Math.max(0, 1 - Math.pow(s / p.core, p.close))
  const w = p.width + p.spread * s
  const axis = s <= p.core ? 1 - p.cool * s / p.core : (1 - p.cool) * Math.pow(p.core / s, p.decay)
  const profile = p.centre + (1 - p.centre) * smooth(0, p.ring, Math.min(q, rc))
  const mean = (p.centre + 1) / 2
  const mix = Math.min(1, s / p.mixed)
  const edge = q <= rc ? 1 : Math.exp(-(((q - rc) / w) ** 2))
  const theta = axis * (profile + (mean - profile) * mix) * edge
  const u = (s - p.first) / p.spacing
  const f = (u - Math.max(0, Math.round(u))) * p.spacing
  const diamond = Math.exp(-((f / p.sigma) ** 2)) * Math.exp(-((q / Math.max(0.6 * rc, 0.08)) ** 2)) * Math.min(1, p.hold * rc)
  const violet = axis * Math.exp(-(((q - rc - 0.5 * w) / (0.5 * w)) ** 2)) * Math.exp(-s / p.burn) * Math.min(1, p.hold * rc)
  return [theta, diamond, violet]
}

// temperature is the gas's temperature, K, at (s, q) at reheat stage `stage` and flight Mach
// `mach`, before the flicker.
export function temperature(s: number, q: number, stage: number, mach: number): number {
  const [theta, diamond] = field(s, q)
  return PLUME.air + theta * (heat(stage) - PLUME.air) * (1 + diamonds(mach) * diamond)
}

// glow is the light gas at temperature `t` gives off at the three wavelengths, as a share of the
// reference temperature's red.
const NORMAL = Math.pow(WAVES[0], 5) * (Math.exp(SECOND / (WAVES[0] * REFERENCE)) - 1)
export function glow(t: number): [number, number, number] {
  return WAVES.map(l => NORMAL / (Math.pow(l, 5) * (Math.exp(SECOND / (l * t)) - 1))) as [number, number, number]
}

// emission is the light each metre of gas at (s, q) gives off, in the scene's units.
const VIOLET: [number, number, number] = [0.6, 0.25, 1]
// violet is the burning layer's violet at reheat stage `stage`, which fades with the burner's heat.
export function violet(stage: number): number { return PLUME.violet * smooth(0, 1, (heat(stage) - 1300) / 800) }
export function emission(s: number, q: number, stage: number, mach: number): [number, number, number] {
  const g = glow(temperature(s, q, stage, mach)), v = field(s, q)[2] * violet(stage)
  return [0, 1, 2].map(i => PLUME.gain * (g[i] + v * VIOLET[i])) as [number, number, number]
}

// envelope is the plume's outline: for each station from the exit (s, in De) the radius out to
// which the gas can still be seen at the hottest stage with the strongest diamonds, its
// stations' radii made concave so the solid it turns is convex, and the length past which
// nothing shows.
export function envelope(steps = 48): { length: number; radii: [number, number][] } {
  const limit = (PLUME.visible - PLUME.air) / ((REFERENCE - PLUME.air) * (1 + PLUME.amplitude))
  const reach = (s: number) => { let r = 0; for (let q = 0; q <= 2; q += 0.01) if (field(s, q)[0] >= limit) r = q; return r }
  let length = 0
  for (let s = 0; s <= 30; s += 0.1) if (reach(s) > 0) length = s
  length += 0.1
  const raw: [number, number][] = []
  for (let i = 0; i <= steps; i++) { const s = (length * i) / steps; raw.push([s, i === steps ? 0 : reach(s) + 0.04]) }
  // the upper concave hull of the stations, its ends kept
  const hull: [number, number][] = []
  for (const p of raw) {
    while (hull.length >= 2) {
      const [a, b] = [hull[hull.length - 2], hull[hull.length - 1]]
      if ((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) >= 0) hull.pop(); else break
    }
    hull.push(p)
  }
  return { length, radii: hull }
}

// intensity is the flame's whole light (the scene's units times square metres: its radiance
// summed over the area it covers) for an exit of `diameter` metres at reheat stage `stage` and
// flight Mach `mach`, with the distance aft of the exit its light centres on (m).
let GRID: { s: number; volume: number; field: [number, number, number] }[] | null = null
export function intensity(stage: number, mach: number, diameter: number): { light: [number, number, number]; centre: number } {
  if (!GRID) {
    const { length, radii } = SHAPE, reach = Math.max(...radii.map(r => r[1])), ds = length / 80, dq = reach / 24
    GRID = []
    for (let s = ds / 2; s < length; s += ds) for (let q = dq / 2; q < reach; q += dq) GRID.push({ s, volume: 2 * Math.PI * q * dq * ds, field: field(s, q) })
  }
  const light: [number, number, number] = [0, 0, 0], rise = heat(stage) - PLUME.air, amp = diamonds(mach), v = violet(stage)
  let moment = 0, total = 0
  for (const c of GRID) {
    const g = glow(PLUME.air + c.field[0] * rise * (1 + amp * c.field[1]))
    for (let i = 0; i < 3; i++) light[i] += PLUME.gain * (g[i] + c.field[2] * v * VIOLET[i]) * c.volume
    const red = PLUME.gain * (g[0] + c.field[2] * v * VIOLET[0]) * c.volume
    moment += red * c.s; total += red
  }
  const scale = diameter ** 3
  return { light: light.map(x => x * scale) as [number, number, number], centre: total > 0 ? (moment / total) * diameter : 0 }
}

// shown is the screen's colour for scene light `c` at `exposure`: three's ACES filmic and the
// sRGB encoding, as the shaders' shown() has them (engine.ts TONE).
function shown(c: [number, number, number], exposure: number): [number, number, number] {
  const k = exposure / 0.6, x = c.map(v => v * k)
  const i = [0.59719 * x[0] + 0.35458 * x[1] + 0.04823 * x[2], 0.076 * x[0] + 0.90834 * x[1] + 0.01566 * x[2], 0.0284 * x[0] + 0.13383 * x[1] + 0.83777 * x[2]]
  const t = i.map(v => (v * (v + 0.0245786) - 0.000090537) / (v * (0.983729 * v + 0.432951) + 0.238081))
  const o = [1.60475 * t[0] - 0.53108 * t[1] - 0.07367 * t[2], -0.10208 * t[0] + 1.10813 * t[1] - 0.00605 * t[2], -0.00327 * t[0] - 0.07276 * t[1] + 1.07602 * t[2]]
  return o.map(v => { const l = clamp(v, 0, 1); return l < 0.0031308 ? l * 12.92 : 1.055 * Math.pow(l, 1 / 2.4) - 0.055 }) as [number, number, number]
}

// increment is what a flame of light `light` adds on the screen over a scene holding `back`.
export function increment(back: [number, number, number], light: [number, number, number], exposure: number): [number, number, number] {
  const a = shown([back[0] + light[0], back[1] + light[1], back[2] + light[2]], exposure), b = shown(back, exposure)
  return [0, 1, 2].map(i => Math.max(0, a[i] - b[i])) as [number, number, number]
}

// mach is the flight Mach of `speed` m/s at `altitude` m in the standard atmosphere.
export function mach(speed: number, altitude: number): number {
  const t = Math.max(216.65, 288.15 - 0.0065 * Math.max(0, altitude))
  return speed / (20.0468 * Math.sqrt(t))
}

export const SHAPE = envelope()

// texture samples the field over the envelope: red theta, green the diamonds, blue the violet.
function texture(): THREE.DataTexture {
  const { along, across } = SAMPLES, reach = Math.max(...SHAPE.radii.map(r => r[1]))
  const data = new Uint16Array(along * across * 4)
  for (let j = 0; j < across; j++) {
    for (let i = 0; i < along; i++) {
      const f = field((SHAPE.length * i) / (along - 1), (reach * j) / (across - 1)), o = (j * along + i) * 4
      data[o] = THREE.DataUtils.toHalfFloat(f[0]); data[o + 1] = THREE.DataUtils.toHalfFloat(f[1])
      data[o + 2] = THREE.DataUtils.toHalfFloat(f[2]); data[o + 3] = THREE.DataUtils.toHalfFloat(1)
    }
  }
  const t = new THREE.DataTexture(data, along, across, THREE.RGBAFormat, THREE.HalfFloatType)
  t.magFilter = t.minFilter = THREE.LinearFilter; t.wrapS = t.wrapT = THREE.ClampToEdgeWrapping; t.needsUpdate = true
  return t
}

// geometry is the envelope turned about the plume's axis, which runs along +x from the exit
// plane, in exit diameters.
export function geometry(): THREE.BufferGeometry {
  const points = SHAPE.radii.map(([s, r]) => new THREE.Vector2(Math.max(r, 0), s))
  points.unshift(new THREE.Vector2(0, 0))
  const g = new THREE.LatheGeometry(points, 20)
  g.rotateZ(-Math.PI / 2)   // the lathe's axis (+y) onto +x
  g.computeBoundingSphere()
  return g
}

const GLOW = `
	const vec3 waves=vec3(${WAVES.join(',')});
	vec3 glow(float t){ return ${NORMAL.toExponential(8)}/(waves*waves*waves*waves*waves*(exp(${SECOND.toFixed(1)}/(waves*t))-1.0)); }`   // i18n-format-ok: a GLSL literal, never shown to a user

// The frame's values every flame shares: the light behind it, the exposure, the air's aerosol (at_fog's),
// the clock, the march's steps and the screen's pixels for a metre at a metre.
export function shared() {
  return {
    u_back: { value: new THREE.Vector3() }, u_exposure: { value: 1 }, u_fog: { value: 0 }, u_time: { value: 0 },
    u_steps: { value: 16 }, u_scale: { value: 1000 }, u_point: { value: PLUME.point },
  }
}
export type Shared = ReturnType<typeof shared>

const VERTEX = `
	varying vec3 v_local; varying vec3 v_eye; varying float v_height;
	void main(){ v_local=position; v_eye=(inverse(modelMatrix)*vec4(cameraPosition,1.0)).xyz; v_height=(modelMatrix*vec4(position,1.0)).y;
		vec4 view=modelViewMatrix*vec4(position,1.0); gl_Position=projectionMatrix*view; ${LIFTED('view')} }`

function fragment(tone: string): string {
  const reach = Math.max(...SHAPE.radii.map(r => r[1]))
  return `
	uniform sampler2D u_field; uniform vec3 u_back; uniform float u_exposure,u_fog,u_time,u_peak,u_amp,u_metres,u_seed,u_violet,u_weight; uniform int u_steps;
	varying vec3 v_local; varying vec3 v_eye; varying float v_height;
	${tone}
	${FOG}
	${VEIL}
	${GLOW}
	const float LENGTH=${SHAPE.length.toFixed(4)}, REACH=${reach.toFixed(4)};   // i18n-format-ok: a GLSL literal, never shown to a user
	float hash(vec2 p){ return fract(sin(dot(p,vec2(12.9898,78.233)))*43758.5453); }
	void main(){
		vec3 o=v_eye, d=v_local-v_eye; float hit=length(d); d/=hit;
		bool inside=o.x>=0.0&&o.x<=LENGTH&&dot(o.yz,o.yz)<=REACH*REACH;
		if(gl_FrontFacing==inside) discard;   // from outside the flame its near side starts the march; from inside, the eye does
		float a=dot(d.yz,d.yz), b=dot(o.yz,d.yz), c=dot(o.yz,o.yz)-REACH*REACH, far=1e6;
		if(a>1e-6){ float k=b*b-a*c; if(k>0.0) far=(-b+sqrt(k))/a; }
		if(d.x>1e-6) far=min(far,(LENGTH-o.x)/d.x); else if(d.x<-1e-6) far=min(far,-o.x/d.x);
		float near=inside?0.0:hit, end=inside?hit:far; if(end<=near) discard;
		float stride=(end-near)/float(u_steps), t=near+stride*hash(gl_FragCoord.xy+u_seed);
		vec3 light=vec3(0.0); float rise=u_peak-${PLUME.air.toFixed(1)};   // i18n-format-ok: a GLSL literal, never shown to a user
		for(int i=0;i<32;i++){ if(i>=u_steps) break;
			vec3 p=o+d*t; t+=stride; float q=length(p.yz);
			vec4 f=texture2D(u_field,vec2(p.x/LENGTH,q/REACH)); if(f.r<=0.0) continue;
			float flicker=1.0+0.025*(sin(u_time*31.0+u_seed+p.x*2.3)+0.7*sin(u_time*47.0-p.x*3.7+u_seed*1.7));
			float heat=${PLUME.air.toFixed(1)}+f.r*rise*(1.0+u_amp*f.g)*flicker;   // i18n-format-ok: a GLSL literal, never shown to a user
			light+=(glow(heat)+f.b*u_violet*vec3(${VIOLET.join(',')}))*stride; }
		light*=${PLUME.gain.toFixed(3)}*u_metres*u_weight*exp(-at_fog(cameraPosition.y/1000.0,v_height/1000.0,u_fog)*hit*u_metres/1000.0)*veil(hit*u_metres);   // through the air between, as the lit materials' haze takes it, and the clouds (i18n-format-ok: a GLSL literal, never shown to a user)
		gl_FragColor=vec4(max(shown(u_back+light,u_exposure)-shown(u_back,u_exposure),0.0),1.0); }`
}

const POINT_VERTEX = `
	attribute vec3 light; attribute float span; uniform float u_scale,u_point; uniform vec2 u_handover;
	varying vec3 v_light; varying float v_far; varying float v_height;
	void main(){ vec4 view=modelViewMatrix*vec4(position,1.0); v_height=(modelMatrix*vec4(position,1.0)).y; float far=max(-view.z,0.1), metre=u_scale/far;
		float across=u_point/metre;   // the point's width in metres at its distance
		float weight=1.0-smoothstep(u_handover.x,u_handover.y,span*metre);   // fading as the mesh's flame grows to be seen
		v_light=light*weight/(0.7854*across*across);   // the flame's whole light spread over the point's disc
		v_far=far; gl_PointSize=u_point; gl_Position=projectionMatrix*view; ${LIFTED('view')} }`

function point_fragment(tone: string): string {
  return `
	uniform vec3 u_back; uniform float u_exposure,u_fog; varying vec3 v_light; varying float v_far; varying float v_height;
	${tone}
	${FOG}
	${VEIL}
	void main(){ vec2 c=gl_PointCoord*2.0-1.0; float r=dot(c,c); if(r>1.0) discard;
		vec3 light=v_light*exp(-4.0*r)/0.2454*exp(-at_fog(cameraPosition.y/1000.0,v_height/1000.0,u_fog)*v_far/1000.0)*veil(v_far);   // a soft disc holding the light it was given, through the air and the clouds between
		gl_FragColor=vec4(max(shown(u_back+light,u_exposure)-shown(u_back,u_exposure),0.0),1.0); }`
}

let FIELD: THREE.DataTexture | null = null
let GEOMETRY: THREE.BufferGeometry | null = null

// material is one flame's material, on the frame's shared values; every flame's has the same
// source, so they share one program.
export function material(frame: Shared, tone: string, seed = 0): THREE.ShaderMaterial {
  FIELD ??= texture()
  return new THREE.ShaderMaterial({
    uniforms: { ...air,
      u_back: frame.u_back, u_exposure: frame.u_exposure, u_fog: frame.u_fog, u_time: frame.u_time, u_steps: frame.u_steps,
      u_field: { value: FIELD }, u_peak: { value: REFERENCE }, u_amp: { value: 0 }, u_metres: { value: 0.6 }, u_seed: { value: seed },
      u_violet: { value: PLUME.violet }, u_weight: { value: 1 },
    },
    vertexShader: VERTEX, fragmentShader: fragment(tone),
    transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, depthTest: true, side: THREE.DoubleSide, fog: false, toneMapped: false,
  })
}

export function point_material(frame: Shared, tone: string): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    uniforms: { ...air, u_back: frame.u_back, u_exposure: frame.u_exposure, u_fog: frame.u_fog, u_scale: frame.u_scale, u_point: frame.u_point, u_handover: { value: new THREE.Vector2(...PLUME.handover) } },
    vertexShader: POINT_VERTEX, fragmentShader: point_fragment(tone),
    transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, depthTest: true, fog: false, toneMapped: false,
  })
}

export type Rig = {
  root: THREE.Group
  flames: THREE.Mesh[]
  point: THREE.Points
  exits: THREE.Vector3[]
  wide: number
  light: [number, number, number]
  centre: THREE.Vector3
}

// rig builds a jet's flames, one an engine, and their distant point under one group, the flames
// starting at `exits` (the nozzles' exit centres in the jet's frame, from its points file) and
// running aft along -x, on `layer`, each `wide` times the F/A-18C's exhaust.
export function rig(frame: Shared, tone: string, exits: THREE.Vector3[], layer: number, wide = 1): Rig {
  GEOMETRY ??= geometry()
  const root = new THREE.Group(); root.name = 'plume'
  const flames = exits.map((e, i) => {
    const m = new THREE.Mesh(GEOMETRY!, material(frame, tone, i * 17.3))
    m.position.copy(e); m.rotation.y = Math.PI   // +x along the plume onto the jet's aft
    m.frustumCulled = true; m.visible = false; m.renderOrder = 4; m.layers.set(layer); root.add(m); return m
  })
  const g = new THREE.BufferGeometry()
  g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(exits.length * 3), 3))
  g.setAttribute('light', new THREE.BufferAttribute(new Float32Array(exits.length * 3), 3))
  g.setAttribute('span', new THREE.BufferAttribute(new Float32Array(exits.length), 1))
  const point = new THREE.Points(g, point_material(frame, tone))
  point.frustumCulled = false; point.visible = false; point.renderOrder = 4; point.layers.set(layer); root.add(point)
  root.userData.plume = true
  return { root, flames, point, exits: exits.map(e => e.clone()), wide, light: [0, 0, 0], centre: new THREE.Vector3() }
}

// drive sets a rig's flames from each engine's achieved reheat stage (0 for out), the jet's
// flight Mach, whether flames are drawn as meshes at all (the effects setting), and the screen's
// pixels for a metre at the jet's distance. The mesh hands its light over to the point as the
// flame shrinks on screen (PLUME.handover, the point's shader taking the rest). It leaves in
// rig.light the flames' whole light and in rig.centre where it centres, in the jet's frame,
// for a light thrown on what is round them.
export function handover(pixels: number): number { return smooth(PLUME.handover[0], PLUME.handover[1], pixels) }
export function drive(r: Rig, stages: number[], flight: number, meshes: boolean, pixels: number): void {
  const position = r.point.geometry.getAttribute('position') as THREE.BufferAttribute
  const light = r.point.geometry.getAttribute('light') as THREE.BufferAttribute
  const span = r.point.geometry.getAttribute('span') as THREE.BufferAttribute
  let lit = false, weight = 0; r.light = [0, 0, 0]; r.centre.set(0, 0, 0)
  r.flames.forEach((m, i) => {
    const stage = stages[i] ?? 0, on = stage > 0.02, e = r.exits[i]
    const diameter = 2 * radius(stage) * r.wide, share = handover(SHAPE.length * diameter * pixels)
    m.visible = on && meshes && share > 0
    if (on) {
      const u = m.material as THREE.ShaderMaterial
      u.uniforms.u_peak.value = heat(stage); u.uniforms.u_amp.value = diamonds(flight); u.uniforms.u_metres.value = diameter
      u.uniforms.u_violet.value = violet(stage); u.uniforms.u_weight.value = share
      m.scale.setScalar(diameter)
      const whole = intensity_cached(stage, flight, diameter)
      position.setXYZ(i, e.x - whole.centre, e.y, e.z); light.setXYZ(i, ...whole.light); span.setX(i, SHAPE.length * diameter)
      for (let k = 0; k < 3; k++) r.light[k] += whole.light[k]
      r.centre.x += (e.x - whole.centre) * whole.light[0]; r.centre.y += e.y * whole.light[0]; r.centre.z += e.z * whole.light[0]; weight += whole.light[0]
      lit = true
    } else { position.setXYZ(i, e.x, e.y, e.z); light.setXYZ(i, 0, 0, 0); span.setX(i, 0) }
  })
  if (weight > 0) r.centre.multiplyScalar(1 / weight)
  position.needsUpdate = true; light.needsUpdate = true; span.needsUpdate = true
  r.point.visible = lit
}

// The whole light changes little with Mach and smoothly with stage: it is kept by stage in
// steps of 0.02 and Mach in steps of 0.05, at a 1 m exit, and scaled.
const WHOLE = new Map<number, { light: [number, number, number]; centre: number }>()
function intensity_cached(stage: number, flight: number, diameter: number) {
  const s = Math.round(clamp(stage, 0, 1) * 50), m = Math.round(clamp(flight, 0, 2) * 20), key = s * 100 + m
  let w = WHOLE.get(key)
  if (!w) { w = intensity(s / 50, m / 20, 1); WHOLE.set(key, w) }
  const k = diameter ** 3
  return { light: w.light.map(x => x * k) as [number, number, number], centre: w.centre * diameter }
}
