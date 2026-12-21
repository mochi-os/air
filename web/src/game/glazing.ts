// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The canopy's and windscreen's glass as the pilot sees it from the seat. The
// engine draws no pane there (engine.ts airframe_seen: the pilot looks out as
// though through no glass), so the seat's glass is drawn over the same faces
// with only the light the glass itself sends to the eye:
//  - the cockpit reflected in it, by Fresnel's law at its two faces (model.ts
//    through), the windscreen's in its gold film's colour: a cube of the
//    cockpit drawn from the eye (interior, capture), and beside it a cube of
//    how far the cockpit lies from the eye in each direction, on which the
//    reflected line of sight is followed to where it meets the cockpit (meet)
//    and the first cube read there;
//  - the sun scattered forward by the film of dust on the glass, its specks
//    and its fine scratches, lit only while the sun stands beyond the glass
//    and near the line of sight. A scratch scatters a beam into the cone about
//    its own line that holds the beam, so it shines where that cone holds the
//    eye: a scratch lies across the line from the sight to the sun, and the
//    scratches round the sun light in arcs about it.
// Light added this way is shown as every lit material shows it (the engine's
// TONE: three's ACES and the sRGB encode) and blended as the screen's blend
// does, the drawn colour plus the light's times what the drawn colour leaves
// of white. That adds it nearly whole over a dark outside, the night's or the
// sea's, and little over a bright sky, as adding it to the light behind before
// the tone curve would (blend, increment).
import * as THREE from 'three'
import { THROUGH, through } from './model'

export const GLAZING = {
  // The cubes of the cockpit: their colours' pixels a face by effects quality
  // (none at the lowest), and the frames from one face drawn to the next. The
  // distances' cube is `fine` times finer, a single channel: the reflection
  // magnifies the steps of its edges where the cockpit meets the glass.
  size: [0, 256, 256, 512],
  every: [0, 3, 1, 1],
  fine: 2,
  // The cubes' cameras: the cockpit lies within a few metres of the eye. The
  // distances are held from near to far.
  near: 0.02,
  far: 6,
  // A reflected line of sight is followed this far (metres) in steps closer
  // together near the glass, and where it meets the cockpit found by halving
  // the last step. Where the cockpit seen from the eye comes nearer across
  // that last span by more than `jump` times its length and `slack` (metres),
  // the line passed behind an edge (a surface the eye sees at a slant comes
  // nearer by at most about one over the sine of the slant, 12 at 5 degrees:
  // one seen flatter than that is a sliver of the cube's texels, too thin to
  // read a reflection from).
  reach: 3,
  steps: 12,
  halvings: 5,
  jump: 12,
  slack: 0.005,
  // Seconds between readings of the displays' pictures for the cube: a page
  // redrawn every frame (the radar's sweep) need not redraw its reflection,
  // faint and turned about as it is, and each reading costs a cube.
  displays: 2,
  // The dust: the film's optical depth, the share of a beam it scatters
  // (acrylic canopies are held under a few per cent of haze), its phase as
  // two Henyey-Greenstein lobes (fine dust scatters mostly forward), the
  // specks' grid (metres) and the share of cells holding one, a speck's
  // radius as a share of its cell and its optical depth over its own area,
  // the scratches' grid, the share of cells with one, their width (metres),
  // how far across the line to the sun one may lie and still light (the
  // cone's half width, as the dot of the scratch's line with the
  // sight-to-sun difference), and the light one scatters for each unit of
  // the beam on it.
  film: 0.006,
  forward: 0.85,
  broad: 0.3,
  share: 0.9,
  speck: 0.004,
  specks: 0.05,
  radius: [0.015, 0.05] as [number, number],
  grain: 0.25,
  scratch: 0.04,
  scratches: 0.55,
  width: 0.00003,
  cone: 0.025,
  shine: 1.2,
  // The steepest a line of sight's path through the film is counted at, as
  // the cosine to the glass's normal.
  graze: 0.2,
}

// reflectance is the share of light a clear pane's two faces return at the
// angle a line of sight meets it (its cosine to the normal), all the light it
// does not let through: 0.075 face on for acrylic, 0.31 at 72 degrees.
export function reflectance(cosine: number, index: number): number {
  return 1 - through(cosine, index)
}

// meet is where a line of sight reflected at p along d (a unit vector) meets
// the cockpit, as seen from the cubes' centre, the cockpit lying `distance(v)`
// from the centre in the direction v: the first point along the line no
// nearer the centre than the cockpit in its direction, the step that reached
// it halved to the surface. The direction to read the cube in, or null where
// the line leaves the cockpit (the outside, which the cube holds black) or
// where that span crosses an edge: the line has only passed behind something
// the centre sees in front of it, and what it meets there the cube does not
// hold (an edge's cube texels, stretched over the glass, would show as steps).
export function meet(p: THREE.Vector3, d: THREE.Vector3, centre: THREE.Vector3, distance: (v: THREE.Vector3) => number, steps = GLAZING.steps, halvings = GLAZING.halvings): THREE.Vector3 | null {
  const o = p.clone().sub(centre), at = new THREE.Vector3()
  const seen = (t: number) => distance(at.copy(o).addScaledVector(d, t))
  const beyond = (t: number) => at.copy(o).addScaledVector(d, t).length() >= distance(at)
  let last = 0
  for (let k = 1; k <= steps; k++) {
    let t = (GLAZING.reach * k * k) / (steps * steps)
    if (!beyond(t)) {
      last = t
      continue
    }
    for (let h = 0; h < halvings; h++) {
      const middle = 0.5 * (last + t)
      if (beyond(middle)) t = middle
      else last = middle
    }
    if (seen(last) - seen(t) > GLAZING.jump * (t - last) + GLAZING.slack) return null
    return at.copy(o).addScaledVector(d, t)
  }
  return null
}

// phase is the dust's phase function for the cosine mu between the line of
// sight and the direction to the sun (1 looking straight at it), per
// steradian: GLAZING.share of a strongly forward lobe and the rest a broad one.
function lobe(mu: number, g: number): number {
  return (1 - g * g) / (4 * Math.PI * Math.pow(1 + g * g - 2 * g * mu, 1.5))
}
export function phase(mu: number): number {
  return GLAZING.share * lobe(mu, GLAZING.forward) + (1 - GLAZING.share) * lobe(mu, GLAZING.broad)
}

// scattered is the light a film of optical depth `depth` sends to the eye from
// a beam of `beam` at the cosine mu from the sun, seen at the cosine c to the
// glass's normal: single scattering, the path through the film longer the
// more slantwise it is seen.
export function scattered(beam: number, depth: number, mu: number, c: number): number {
  return (beam * depth * phase(mu)) / Math.max(Math.abs(c), GLAZING.graze)
}

// cone is how nearly a scratch along `line` lies on the cone it scatters the
// sun's beam into toward an eye looking along `sight` (from the eye), the sun
// along `sun` (toward it): 1 where it lies across the difference between
// them, and every scratch looking straight at the sun.
export function cone(line: THREE.Vector3, sight: THREE.Vector3, sun: THREE.Vector3): number {
  const d = line.dot(sun.clone().sub(sight)) / GLAZING.cone
  return Math.exp(-d * d)
}

// blend is what the screen holds after light `light` (as the screen shows it
// alone) is drawn over `drawn` (as it shows): the screen's blend.
export function blend(drawn: number, light: number): number {
  return drawn + light * (1 - drawn)
}

// The GLSL: a hash and value noise; the film's optical depth over a plane's
// coordinates q (metres), its pixel px metres across, its specks drawn where
// `specks`; and the scratches there, each weighted by how nearly it lies on
// its cone (across `toward`, the sun's direction less the sight's), with the
// plane's two axes in the jet's frame (a, b) and the glass's normal (n).
const PATTERN = `
	float hash(vec2 p){ vec3 q=fract(p.xyx*0.1031); q+=dot(q,q.yzx+33.33); return fract((q.x+q.y)*q.z); }
	vec2 hash2(vec2 p){ vec3 q=fract(p.xyx*vec3(0.1031,0.1030,0.0973)); q+=dot(q,q.yzx+33.33); return fract((q.xx+q.yz)*q.zy); }
	float noise(vec2 p){ vec2 i=floor(p), f=fract(p); f=f*f*(3.0-2.0*f);
		return mix(mix(hash(i),hash(i+vec2(1.0,0.0)),f.x),mix(hash(i+vec2(0.0,1.0)),hash(i+vec2(1.0,1.0)),f.x),f.y); }
	float film(vec2 q, float px, bool specks){
		float smear=0.6*noise(q*vec2(9.0,23.0))+0.4*noise(q*vec2(31.0,73.0));   // a wipe's streaks, longer than wide
		float gathered=0.5+noise(q*4.0+17.0);   // dust lies thicker in places
		float depth=FILM*(0.3+1.4*smear*smear)*gathered;
		if(specks){ vec2 cell=floor(q/SPECK), h=hash2(cell);
			if(h.x<SPECKS*gathered){ vec2 centre=(cell+0.2+0.6*hash2(cell+7.1))*SPECK;
				float radius=SPECK*mix(RADIUS.x,RADIUS.y,h.y), reach=max(radius,px);
				depth+=GRAIN*(radius*radius)/(reach*reach)*(1.0-smoothstep(0.5*reach,reach,length(q-centre))); } }   // a speck under a pixel shares it
		return depth; }
	float scratches(vec2 q, float px, vec3 a, vec3 b, vec3 n, vec3 toward){
		float sum=0.0;
		for(int k=0;k<2;k++){ vec2 shift=vec2(0.5*float(k)), cell=floor(q/SCRATCH+shift), middle=(cell+0.5-shift)*SCRATCH;   // two grids, the second half a cell over
			vec2 h=hash2(cell+13.7*float(k)), g=hash2(cell+29.3*float(k)+3.1);
			if(h.x>SCRATCHES) continue;
			vec2 centre=middle+(g-0.5)*4.0*SCRATCH, off=q-centre;   // an arc about a point up to two cells off
			float radius=length(middle-centre)+(h.y-0.5)*0.5*SCRATCH, reach=max(WIDTH,px);
			float line=(WIDTH/reach)*(1.0-smoothstep(0.0,reach,abs(length(off)-radius)));   // a groove under a pixel shares it
			float ends=1.0-smoothstep(0.2,0.45,length(q-middle)/SCRATCH);   // fading out short of its cell's edge
			vec2 t2=normalize(vec2(-off.y,off.x)); vec3 t=t2.x*a+t2.y*b; t=normalize(t-n*dot(n,t));
			float across=dot(t,toward)/CONE;
			sum+=line*ends*exp(-across*across); }
		return sum; }
	float lobe(float mu, float g){ return (1.0-g*g)/(12.566371*pow(1.0+g*g-2.0*g*mu,1.5)); }
	float phase(float mu){ return SHARE*lobe(mu,FORWARD)+(1.0-SHARE)*lobe(mu,BROAD); }`

const VERTEX = `
	varying vec3 v_local; varying vec3 v_normal;
	void main(){ v_local=position; v_normal=normal; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }`

const literal = (n: number) => n.toExponential(6)   // i18n-format-ok: a GLSL literal, never shown to a user

function fragment(tone: string, shadows: string): string {
  const g = GLAZING
  return `
	uniform samplerCube u_interior,u_distance; uniform mat4 u_jet; uniform vec3 u_eye,u_sun,u_centre,u_tint,u_beam;
	uniform float u_reflect,u_index,u_exposure,u_film; uniform int u_detail;
	varying vec3 v_local; varying vec3 v_normal;
	const float FAR=${literal(g.far)}, REACH=${literal(g.reach)}; const int STEPS=${g.steps}, HALVINGS=${g.halvings};
	const float JUMP=${literal(g.jump)}, SLACK=${literal(g.slack)};
	float seen(vec3 q){ return FAR*textureCube(u_distance,q).r; }
	bool beyond(vec3 q){ return length(q)>=seen(q); }
	const float FILM=${literal(g.film)}, SPECK=${literal(g.speck)}, SPECKS=${literal(g.specks)}, SCRATCH=${literal(g.scratch)}, SCRATCHES=${literal(g.scratches)};
	const float WIDTH=${literal(g.width)}, CONE=${literal(g.cone)}, SHINE=${literal(g.shine)}, GRAZE=${literal(g.graze)};
	const float FORWARD=${literal(g.forward)}, BROAD=${literal(g.broad)}, SHARE=${literal(g.share)}, GRAIN=${literal(g.grain)};
	const vec2 RADIUS=vec2(${literal(g.radius[0])},${literal(g.radius[1])});
	${tone}
	${shadows}
	${THROUGH}
	${PATTERN}
	void main(){
		float px=length(fwidth(v_local));   // the glass a pixel spans, metres: taken before any branch
		mat3 turn=mat3(u_jet);
		vec3 p=(u_jet*vec4(v_local,1.0)).xyz, n=normalize(turn*v_normal), v=normalize(p-u_eye);   // in the jet's frame
		if(dot(n,v)>0.0) n=-n;   // the face toward the eye
		float c=-dot(n,v);
		vec3 light=vec3(0.0);
		if(u_reflect>0.5){ vec3 d=reflect(v,n), o=p-u_centre; float last=0.0, t=-1.0;
			for(int k=1;k<=STEPS;k++){ float s=REACH*float(k*k)/float(STEPS*STEPS);   // meet: the first step past the cockpit
				if(!beyond(o+d*s)){ last=s; continue; }
				for(int h=0;h<HALVINGS;h++){ float middle=0.5*(last+s); if(beyond(o+d*middle)) s=middle; else last=middle; }
				if(seen(o+d*last)-seen(o+d*s)<=JUMP*(s-last)+SLACK) t=s;   // on a surface, not behind an edge
				break; }
			if(t>0.0) light+=(1.0-through(c,u_index))*u_tint*textureCube(u_interior,o+d*t).rgb; }   // the cockpit where the reflected sight meets it
		vec3 beam=u_beam*u_film*smoothstep(0.0,0.05,-dot(n,u_sun))*(1.0-cloud_shadow_below(cameraPosition))*cloud_shadow_open(cameraPosition);   // the sun beyond the glass, not behind cloud
		if(dot(beam,vec3(1.0))>0.0){
			vec3 w=pow(abs(normalize(v_normal)),vec3(8.0)); w/=w.x+w.y+w.z;   // the glass's patterns laid on the planes it faces most
			vec3 toward=u_sun-v; float depth=0.0, lines=0.0; bool specks=u_detail>=1, grooves=u_detail>=2;
			if(w.x>0.02){ depth+=w.x*film(v_local.zy,px,specks); if(grooves) lines+=w.x*scratches(v_local.zy,px,turn*vec3(0.0,0.0,1.0),turn*vec3(0.0,1.0,0.0),n,toward); }
			if(w.y>0.02){ vec2 q=v_local.xz+vec2(17.3,5.1); depth+=w.y*film(q,px,specks); if(grooves) lines+=w.y*scratches(q,px,turn*vec3(1.0,0.0,0.0),turn*vec3(0.0,0.0,1.0),n,toward); }
			if(w.z>0.02){ vec2 q=v_local.xy+vec2(-9.7,23.9); depth+=w.z*film(q,px,specks); if(grooves) lines+=w.z*scratches(q,px,turn*vec3(1.0,0.0,0.0),turn*vec3(0.0,1.0,0.0),n,toward); }
			float mu=dot(v,u_sun);
			light+=beam*(depth*phase(mu)/max(c,GRAZE)+SHINE*lines*lobe(mu,0.6)/lobe(1.0,0.6)); }
		gl_FragColor=vec4(shown(light,u_exposure),1.0); }`
}

// shared is the values every pane's glass shares, set each frame the cockpit
// is drawn: the cockpit's cubes and whether to read them, the eye and the
// direction to the sun in the jet's frame, the cubes' centre, the dust's scale
// (0 for none) and the effects quality.
export function shared() {
  return {
    u_interior: { value: null as THREE.Texture | null },
    u_distance: { value: null as THREE.Texture | null },
    u_reflect: { value: 0 },
    u_eye: { value: new THREE.Vector3() },
    u_sun: { value: new THREE.Vector3(0, 1, 0) },
    u_centre: { value: new THREE.Vector3() },
    u_film: { value: 1 },
    u_detail: { value: 2 },
  }
}
export type Shared = ReturnType<typeof shared>

// World is the engine's own values the glass reads: the sun's beam (its colour
// times its intensity), the frame's exposure and the clouds' shadow.
export type World = Record<string, { value: unknown }>

// material is the seat's glass over a pane of index `index` returning light in
// colour `tint` (the windscreen's gold film's), on the frame's shared values
// and the engine's (world: u_beam, u_exposure and the clouds' shadow, which
// `shadows` resolves), `tone` holding shown(). Its own u_jet takes its mesh's
// points into the jet's frame.
export function material(frame: Shared, world: World, tone: string, shadows: string, index: number, tint: number[]): THREE.ShaderMaterial {
  const m = new THREE.ShaderMaterial({
    uniforms: { ...frame, ...world, u_jet: { value: new THREE.Matrix4() }, u_index: { value: index }, u_tint: { value: new THREE.Vector3().fromArray(tint) } },
    vertexShader: VERTEX,
    fragmentShader: fragment(tone, shadows),
    transparent: true, depthWrite: false, side: THREE.DoubleSide, fog: false, toneMapped: false,
    blending: THREE.CustomBlending, blendEquation: THREE.AddEquation, blendSrc: THREE.OneMinusDstColorFactor, blendDst: THREE.OneFactor,
    blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.OneFactor,   // the drawing buffer's alpha stays as it was
  })
  m.name = 'glazing'
  m.userData.glazing = true
  return m
}

// A seat's glass is no target for a ray, and is never drawn where its pane's
// other finishes (the canopy's painted frame) lie.
class Seat extends THREE.Mesh {
  raycast() {}
}
const NONE = new THREE.MeshBasicMaterial({ visible: false })

// seat makes the seat's glass for `pane`, a mesh wearing a pane (model.ts
// pane), over its faces: each of the pane's finishes by `made` (the finish and
// its place in the mesh's list) and the rest drawn as nothing. However it is
// held, it is drawn where the pane is (follow); it casts no shadow.
export function seat(pane: THREE.Mesh, made: (finish: THREE.Material, place: number) => THREE.ShaderMaterial, jet: THREE.Object3D, sun: THREE.Vector3, frame: Shared): THREE.Mesh {
  const list = [pane.material].flat().map((m, k) => (m.userData.pane ? made(m, k) : NONE))
  const mesh = new Seat(pane.geometry, Array.isArray(pane.material) ? list : list[0])
  mesh.name = 'glazing'
  mesh.userData.glazing = pane
  mesh.castShadow = false
  mesh.receiveShadow = false
  mesh.frustumCulled = false // its own place is its holder's, not the pane's
  mesh.onBeforeRender = (_renderer, _scene, camera, _geometry, material) => follow(mesh, material as THREE.ShaderMaterial, jet, camera, sun, frame)
  return mesh
}

// follow, as a seat's glass is drawn with `material`: it stands where its pane
// stands, and its eye, the sun and its points are taken into the jet's frame
// (`jet`, the jet's group; `sun` the world's direction to the sun).
const _inverse = new THREE.Matrix4()
export function follow(mesh: THREE.Mesh, material: THREE.ShaderMaterial, jet: THREE.Object3D, camera: THREE.Camera, sun: THREE.Vector3, frame: Shared): void {
  const pane = mesh.userData.glazing as THREE.Object3D
  mesh.matrixWorld.copy(pane.matrixWorld)
  _inverse.copy(jet.matrixWorld).invert()
  frame.u_eye.value.setFromMatrixPosition(camera.matrixWorld).applyMatrix4(_inverse)
  frame.u_sun.value.copy(sun).transformDirection(_inverse)
  if (material.uniforms?.u_jet) material.uniforms.u_jet.value.multiplyMatrices(_inverse, pane.matrixWorld)
}

// Interior is the cubes of the cockpit: its colours' target and its
// distances', their cameras, the faces still to draw since what the cockpit
// shows last changed (key) and since where it lies from the eye last changed
// (shape), the frames since the last face, the face drawn next, whether every
// face has been drawn, and whether the distances' unused face is cleared.
export type Interior = {
  target: THREE.WebGLCubeRenderTarget
  distance: THREE.WebGLCubeRenderTarget
  cube: THREE.CubeCamera
  pending: number
  measuring: number
  frames: number
  next: number
  key: string
  shape: string
  drawn: boolean
  cleared: boolean
}

// FACES are the cube's faces in the order they are drawn, three's +x, -x, -y,
// +z and -z: in the jet's frame forward, aft, down, right and left. Its +y
// face, looking up, sees only the canopy, which the cube leaves out: it stays
// black, as the outside is in every face.
export const FACES = [0, 1, 3, 4, 5]

// interior makes the cubes, the colours' `size` pixels a face, drawn on
// `layer`, in `type` (half floats where the renderer draws into them, keeping
// the displays' light past white, and the distances to a millimetre).
export function interior(size: number, layer: number, type: THREE.TextureDataType): Interior {
  const made = (pixels: number, format: THREE.PixelFormat) => new THREE.WebGLCubeRenderTarget(pixels, { type, format, generateMipmaps: false, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter })
  const target = made(size, THREE.RGBAFormat)
  const cube = new THREE.CubeCamera(GLAZING.near, GLAZING.far, target)
  cube.layers.set(layer)
  cube.coordinateSystem = THREE.WebGLCoordinateSystem
  cube.updateCoordinateSystem()
  return { target, distance: made(size * GLAZING.fine, THREE.RedFormat), cube, pending: FACES.length, measuring: FACES.length, frames: 0, next: 0, key: '', shape: '', drawn: false, cleared: false }
}

// due says whether a face is to be drawn this frame, and counts it drawn:
// every face again once `key` (what the cockpit shows) changes, and their
// distances too once `shape` (where the cockpit lies from the eye) does, a
// face each `every` frames.
export function due(it: Interior, key: string, shape: string, every: number): boolean {
  if (shape !== it.shape) {
    it.shape = shape
    it.measuring = FACES.length
    it.key = ''
  }
  if (key !== it.key) {
    it.key = key
    it.pending = FACES.length
  }
  if (it.pending <= 0 || every <= 0) return false
  if (++it.frames < every) return false
  it.frames = 0
  it.pending--
  return true
}

// DISTANCE draws how far each point lies from the camera, as a share of the
// cubes' reach (the cleared colour, white, is beyond it).
const DISTANCE = new THREE.ShaderMaterial({
  vertexShader: `
	varying vec3 v_world;
	void main(){ vec4 w=modelMatrix*vec4(position,1.0); v_world=w.xyz; gl_Position=projectionMatrix*viewMatrix*w; }`,
  fragmentShader: `
	varying vec3 v_world;
	void main(){ gl_FragColor=vec4(length(v_world-cameraPosition)/${literal(GLAZING.far)},0.0,0.0,1.0); }`,
})
DISTANCE.name = 'glazing.distance'

// capture draws the cubes' next face of `scene` from `at` (world) turned as
// `turn` (the jet's), into the colours' target cleared to black, and into the
// distances' cleared to white while they are due; the caller keeps the
// renderer's target, clearing and colour, and hides what the cube leaves out.
// Whether every face has now been drawn since the cube was made.
const _black = new THREE.Color(0, 0, 0)
const _white = new THREE.Color(1, 1, 1)
export function capture(renderer: THREE.WebGLRenderer, scene: THREE.Scene, it: Interior, at: THREE.Vector3, turn: THREE.Quaternion): boolean {
  const face = FACES[it.next], camera = it.cube.children[face] as THREE.Camera
  it.cube.position.copy(at)
  it.cube.quaternion.copy(turn)
  it.cube.updateMatrixWorld(true)
  renderer.setClearColor(_black, 1)
  renderer.setRenderTarget(it.target, face)
  renderer.render(scene, camera)
  if (it.measuring > 0) {
    const was = scene.overrideMaterial
    renderer.setClearColor(_white, 1)
    if (!it.cleared) {
      renderer.setRenderTarget(it.distance, 2) // the face looking up, never drawn: nothing there
      renderer.clear()
      it.cleared = true
    }
    scene.overrideMaterial = DISTANCE
    try {
      renderer.setRenderTarget(it.distance, face)
      renderer.render(scene, camera)
    } finally {
      scene.overrideMaterial = was
    }
    it.measuring--
  }
  it.next = (it.next + 1) % FACES.length
  if (it.next === 0) it.drawn = true
  return it.drawn
}

// dispose lets the cubes go.
export function dispose(it: Interior): void {
  it.target.dispose()
  it.distance.dispose()
}
