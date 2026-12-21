// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The soft glow round the cockpit's lit displays and lamps: the light the
// display's glass and the eye itself scatter about a bright source, over its
// bezel and the panel round it. Each display (the DDIs and the AMPCD), each
// window the engine draws in (the UFC's and the IFEI's, the RWR's azimuth
// indicator), each warning, caution and advisory lamp and each lit legend
// carries a quad of its own, standing HALO.lift toward the pilot so the
// bezel's lip does not hide it, and reaching HALO.margin past the source's
// edge. Its shader follows the line of sight to the source's own plane, so
// the glow sits on what lights it from any angle:
//  - a display's or a window's: its picture blurred at three radii, the same
//    in metres whatever its size (the picture's mips, read four times about
//    the point at the narrowest and once at the wider, whose mips are coarse
//    enough to be smooth), under its brightness and contrast as it shows them,
//    less its unlit background (Source base): a window's dim backlit ground
//    raises no glow, only its characters' light over it;
//  - a lamp's: its lit lens spread by two Gaussians, in its colour as its
//    knobs dim it; a lit legend's the same over its lettering's box, its light
//    the share of the box its strokes cover.
// The displays and lamps are drawn unlit and unmapped by the tone curve, so
// the glow is light in their units, encoded as sRGB and added with the
// screen's blend (glazing.ts blend): plain over a dark panel, little over a
// bright one. It is strongest at night (strength): the eye then sees the
// displays far above the light it is adapted to.
import * as THREE from 'three'
import type { Legend } from './cockpit'
import { LIFT, STROKE, segments, strokes } from './legends'

export const HALO = {
  // How far each glow's quad stands toward the pilot (a display's past its
  // bezel's buttons), and how far it reaches past its source's edge, metres.
  lift: { display: 0.03, lamp: 0.006 },
  margin: { display: 0.04, lamp: 0.02 },
  // The display's blur radii, metres (the scatter's, the eye's and the
  // glass's, whatever the display's size), the share of its light each
  // spreads, and how many of its radii past the picture's edge each is still
  // read (its light fallen to a quarter of a per cent).
  radii: [0.0015, 0.0045, 0.011],
  weights: [0.3, 0.18, 0.1],
  reach: 6,
  // The lamp's spreads (standard deviations, metres) and their shares.
  spreads: [0.0025, 0.009],
  shares: [0.35, 0.12],
  // The glow's strength by day and by night, and the sky's light at each
  // (the engine's time-of-day presets), between which it is read on a log.
  day: 0.3,
  night: 1,
  illuminance: [4.5, 0.1] as [number, number],
}

// darkness is how far toward the night's the sky's light `illuminance` is,
// on its logarithm: 0 by day, 1 by night, about 0.6 at dusk.
export function darkness(illuminance: number): number {
  const [day, night] = HALO.illuminance
  return Math.min(1, Math.max(0, Math.log(day / Math.max(illuminance, 1e-6)) / Math.log(day / night)))
}

// strength is the glow's strength under the sky's light `illuminance`.
export function strength(illuminance: number): number {
  return HALO.day + (HALO.night - HALO.day) * darkness(illuminance)
}

// erf as the shaders take it: tanh(x (2/sqrt(pi) + 0.1009 x^2)), within 5e-4.
export function erf(x: number): number {
  return Math.tanh(x * (1.1283791 + 0.1009 * x * x))
}

// spread is a lit span of half width `half` blurred by a Gaussian of
// standard deviation `sigma`, at `x` from its middle: 1 deep inside it, a
// half at its edge.
export function spread(x: number, half: number, sigma: number): number {
  const s = sigma * Math.SQRT2
  return 0.5 * (erf((x + half) / s) - erf((x - half) / s))
}

// glow is a lamp's glow as a share of its own light, at (x, y) from its middle
// on its plane, its lens `half` across and up.
export function glow(x: number, y: number, half: [number, number]): number {
  return HALO.spreads.reduce((sum, sigma, k) => sum + HALO.shares[k] * spread(x, half[0], sigma) * spread(y, half[1], sigma), 0)
}

// shared is the strength every glow takes, set as each is drawn from the sky's
// light `illuminance` (the engine's uniform).
export function shared(illuminance: { value: number }) {
  return { u_strength: { value: 1 }, illuminance }
}
export type Shared = ReturnType<typeof shared>

// drawn says whether a pass into `target` is one the glow is drawn in: the
// screen's (none, or the frame three draws as the screen, isXRRenderTarget).
// Into any other (the eye's meter, the seat glass's cube of the cockpit) it
// adds nothing, its light the eye's and the display glass's alone.
export function drawn(target: THREE.WebGLRenderTarget | null): boolean {
  return !target || !!(target as THREE.WebGLRenderTarget & { isXRRenderTarget?: boolean }).isXRRenderTarget
}

// three calls a material's onBeforeRender as it draws with it (r160), which
// its types leave out.
type Hooked = { onBeforeRender: (renderer: THREE.WebGLRenderer) => void }

const literal = (n: number) => n.toExponential(6)   // i18n-format-ok: a GLSL literal, never shown to a user

// A glow's light is encoded as the frame's bytes hold it. Below half a step
// of those bytes (UNSEEN) its blend would leave every byte as it was, so the
// fragment is left out and its write into the multisampled frame saved.
const ENCODE = `vec3 encode(vec3 c){ c=clamp(c,0.0,1.0); return mix(c*12.92,1.055*pow(c,vec3(1.0/2.4))-0.055,step(vec3(0.0031308),c)); }
	const float UNSEEN=${literal(0.5 / 255)};`

// Each glow's quad: its points, and the eye, in its own frame, whose plane
// z = 0 is its source's.
const VERTEX = `
	varying vec3 v_local; varying vec3 v_eye;
	void main(){ v_local=position; v_eye=(inverse(modelMatrix)*vec4(cameraPosition,1.0)).xyz; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }`

// where the line of sight through this point meets the source's plane
const MEET = `vec2 meet(){ vec3 d=v_local-v_eye; if(d.z>-1.0e-6) discard; return v_eye.xy-d.xy*(v_eye.z/d.z); }`

const DISPLAY = `
	uniform sampler2D u_map; uniform vec3 u_brightness,u_veil,u_base; uniform float u_contrast,u_strength; uniform vec2 u_size;
	varying vec3 v_local; varying vec3 v_eye;
	${ENCODE}
	${MEET}
	vec3 blurred(vec2 uv, float radius, float scale){ float lod=log2(max(radius*scale,1.0)); vec2 o=0.5*radius/u_size;
		return 0.25*(textureLod(u_map,uv+o,lod).rgb+textureLod(u_map,uv-o,lod).rgb+textureLod(u_map,uv+vec2(o.x,-o.y),lod).rgb+textureLod(u_map,uv+vec2(-o.x,o.y),lod).rgb); }
	vec3 softened(vec2 uv, float radius, float scale){ return textureLod(u_map,uv,log2(max(radius*scale,1.0))+0.5).rgb; }
	void main(){
		vec2 at=meet(), inside=clamp(at,-0.5*u_size,0.5*u_size), uv=inside/u_size+0.5; float off=length(at-inside), scale=float(textureSize(u_map,0).x)/u_size.x;   // the nearest point of its picture, how far outside it (metres), and the picture's pixels a metre
		vec3 light=vec3(0.0);
		${HALO.radii.map((r, k) => `if(off<${literal(HALO.reach * r)}) light+=${literal(HALO.weights[k])}*max(mix(u_veil,${k ? 'softened' : 'blurred'}(uv,${literal(r)},scale),u_contrast)-u_base,0.0)*exp(-off/${literal(r)});`).join('\n\t\t')}
		vec3 shown=encode(light*u_brightness*u_strength); if(max(shown.r,max(shown.g,shown.b))<UNSEEN) discard;
		gl_FragColor=vec4(shown,1.0); }`

const LAMP = `
	uniform vec3 u_colour; uniform vec2 u_half; uniform float u_cover,u_strength;
	varying vec3 v_local; varying vec3 v_eye;
	${ENCODE}
	${MEET}
	float erf(float x){ return tanh(x*(1.1283791+0.1009*x*x)); }
	float spread(float x, float edge, float sigma){ float s=sigma*1.4142136; return 0.5*(erf((x+edge)/s)-erf((x-edge)/s)); }   // GLSL keeps "half" for itself
	void main(){ vec2 at=meet(); float share=0.0;
		${HALO.spreads.map((s, k) => `share+=${literal(HALO.shares[k])}*spread(at.x,u_half.x,${literal(s)})*spread(at.y,u_half.y,${literal(s)});`).join('\n\t\t')}
		vec3 shown=encode(u_colour*share*u_cover*u_strength); if(max(shown.r,max(shown.g,shown.b))<UNSEEN) discard;
		gl_FragColor=vec4(shown,1.0); }`

// A glow is no target for a ray: a click lands on what lies under it.
class Glow extends THREE.Mesh {
  raycast() {}
}

function quad(width: number, height: number, lift: number, fragment: string, uniforms: Record<string, { value: unknown }>, frame: Shared): THREE.Mesh {
  const geometry = new THREE.PlaneGeometry(width, height)
  geometry.translate(0, 0, lift)
  const material = new THREE.ShaderMaterial({
    uniforms, vertexShader: VERTEX, fragmentShader: fragment,
    transparent: true, depthWrite: false, fog: false, toneMapped: false,
    blending: THREE.CustomBlending, blendEquation: THREE.AddEquation, blendSrc: THREE.OneMinusDstColorFactor, blendDst: THREE.OneFactor,
    blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.OneFactor,   // the drawing buffer's alpha stays as it was
  })
  material.name = 'halo'
  const hooked: Hooked = {
    onBeforeRender: (renderer) => {
      frame.u_strength.value = drawn(renderer.getRenderTarget()) ? strength(frame.illuminance.value) : 0
    },
  }
  Object.assign(material, hooked)
  const mesh = new Glow(geometry, material)
  mesh.name = 'halo'
  mesh.castShadow = false
  mesh.receiveShadow = false
  mesh.userData.halo = true
  return mesh
}

// Source is what a display shows its picture by: the picture (with its mips),
// the brightness its material's colour carries, and its contrast and veil
// (engine.ts screen_contrast): a window with neither shows its picture as it
// is.
// A source's picture (map), its brightness, contrast and veil as the display
// shows them, and the colour of its unlit background (base, black where
// omitted), which the glow is taken over.
export type Source = { map: THREE.Texture; brightness: THREE.Color; contrast?: { value: number }; veil?: THREE.Color; base?: THREE.Color }

// display is a display's glow, laid by `pose` (a plane on the display's glass:
// across x, up y, facing the pilot along +z, as cockpit.ts pane lays it, in
// the frame of what it is added to; where it is that frame's own, as on a
// window laid on its own pose, no place or turn) `width` by `height`.
export function display(pose: { position?: THREE.Vector3; quaternion?: THREE.Quaternion; width: number; height: number }, source: Source, frame: Shared): THREE.Mesh {
  const m = HALO.margin.display
  const mesh = quad(pose.width + 2 * m, pose.height + 2 * m, HALO.lift.display, DISPLAY, {
    u_map: { value: source.map }, u_brightness: { value: source.brightness }, u_contrast: source.contrast ?? { value: 1 }, u_veil: { value: source.veil ?? new THREE.Color(0) },
    u_base: { value: source.base ?? new THREE.Color(0) }, u_size: { value: new THREE.Vector2(pose.width, pose.height) }, u_strength: frame.u_strength,
  }, frame)
  if (pose.position) mesh.position.copy(pose.position)
  if (pose.quaternion) mesh.quaternion.copy(pose.quaternion)
  return mesh
}

// lamp is a lamp's glow, on its lens (a quad `size` across and up, facing the
// pilot along +z, as cockpit.ts lens lays it), lit in `colour` (its lit
// material's, which its knobs dim) over `cover` of it.
export function lamp(size: [number, number], colour: THREE.Color, frame: Shared, cover = 1): THREE.Mesh {
  const m = HALO.margin.lamp
  return quad(size[0] + 2 * m, size[1] + 2 * m, HALO.lift.lamp, LAMP, {
    u_colour: { value: colour }, u_half: { value: new THREE.Vector2(size[0] / 2, size[1] / 2) }, u_cover: { value: cover }, u_strength: frame.u_strength,
  }, frame)
}

// ink is a legend's lettering as legends.ts lays it, in its capitals' heights
// about its middle: the box its strokes' quads fill, [left, bottom, right,
// top], and the share of the box they cover (each line STROKE wide, carried
// half a width past its ends, where a segment going on from the last adds
// only its length).
export function ink(entry: Legend): { box: [number, number, number, number]; cover: number } {
  const list = entry.strokes ? segments(entry.strokes) : strokes(entry.text), half = STROKE / 2
  const box: [number, number, number, number] = [Infinity, Infinity, -Infinity, -Infinity]
  let area = 0, last: number[] | null = null
  for (const [x0, y0, x1, y1] of list) {
    const joined = !!last && Math.abs(last[0] - x0) < 1e-9 && Math.abs(last[1] - y0) < 1e-9
    last = [x1, y1]
    const length = Math.hypot(x1 - x0, y1 - y0)
    if (!length) continue   // laid as a quad of no size
    const ax = ((x1 - x0) / length) * half, ay = ((y1 - y0) / length) * half
    for (const [x, y, s] of [[x0, y0, -1], [x1, y1, 1]])
      for (const t of [-1, 1]) {
        const cx = x + s * ax - t * ay, cy = y + s * ay + t * ax   // a quad's corner: along the stroke and to its side
        box[0] = Math.min(box[0], cx); box[1] = Math.min(box[1], cy); box[2] = Math.max(box[2], cx); box[3] = Math.max(box[3], cy)
      }
    area += (length + (joined ? 0 : STROKE)) * STROKE
  }
  if (!list.length) return { box: [0, 0, 0, 0], cover: 0 }
  return { box, cover: Math.min(1, area / ((box[2] - box[0]) * (box[3] - box[1]))) }
}

// legend is a lit legend's glow: a lamp's glow over its lettering's box (ink),
// its light the share of the box the strokes cover, in the colour of `source`
// (the skinned mesh of its push light's lit legends, cockpit.ts fit, shown
// while the light is lit, which the glow is added to so as to show with it).
// It rides the bone its lettering rides: placed as it is drawn, where the
// skinning puts the lettering (each vertex by its bone's world matrix, its
// inverse rest and the bind matrix, three's attached binding), and before
// that, for the frame's sorting, where its bone stood as it was laid.
export function legend(source: THREE.SkinnedMesh, entry: Legend, frame: Shared): THREE.Mesh {
  const skeleton = source.skeleton, index = skeleton.bones.findIndex((b) => b.name === entry.joint)
  if (index < 0) throw new Error(`legend on ${entry.joint}, which the cockpit has no bone for`)
  const bone = skeleton.bones[index], rest = skeleton.boneInverses[index], h = entry.height, { box, cover } = ink(entry)
  const right = new THREE.Vector3().fromArray(entry.right).normalize(), up = new THREE.Vector3().fromArray(entry.up).normalize()
  const normal = new THREE.Vector3().crossVectors(right, up).normalize()
  const middle = new THREE.Vector3().setFromMatrixPosition(new THREE.Matrix4().copy(rest).invert()).add(new THREE.Vector3().fromArray(entry.at))   // as legends.ts lay sets it, in the bound mesh's frame
    .addScaledVector(normal, LIFT).addScaledVector(right, ((box[0] + box[2]) / 2) * h).addScaledVector(up, ((box[1] + box[3]) / 2) * h)
  const local = new THREE.Matrix4().multiplyMatrices(rest, source.bindMatrix).multiply(new THREE.Matrix4().makeBasis(right, up, normal).setPosition(middle))
  const mesh = lamp([(box[2] - box[0]) * h, (box[3] - box[1]) * h], (source.material as THREE.MeshBasicMaterial).color, frame, cover)
  mesh.matrixAutoUpdate = false
  mesh.matrix.copy(source.matrixWorld).invert().multiply(bone.matrixWorld).multiply(local)
  mesh.frustumCulled = false   // its world matrix is its bone's, not its parent's
  mesh.onBeforeRender = () => {
    mesh.matrixWorld.multiplyMatrices(bone.matrixWorld, local)
  }
  return mesh
}
