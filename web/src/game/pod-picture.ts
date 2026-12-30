// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What a targeting pod's camera makes of the world (claude/plans/air-ground.md, The targeting pod's picture): how the
// scene's own shaders show heat in place of light, how the picture is levelled, and where its camera stands. The
// engine draws it (engine.ts, the targeting pod); where it looks is pod.ts's.
import * as THREE from 'three'
import { lift } from './bending'
import type { Vector } from './pod'

export const SIDE = 512 // pixels, the picture's
export const RATE = 20 // pictures a second
const REFERENCE = 1080 // the pixels the distant models' limits are given in (engine.ts screen_size)

// How warm things show, 0 to 1 before the picture is levelled: guesses, from what thermal pictures look like. By day
// the sun warms dark ground and paint most, leaves less than either, and bare metal shows the cold sky; by night a
// little of the day's warmth is left. The sky is cold, more so overhead, the clouds and the sea between.
export const HEAT = {
  base: 0.32,
  dark: 0.12, // more for a black thing than a white one, in the shade
  sun: 0.4, // and as much more again in the sun
  leaf: 0.6, // the share of that leaves do without
  metal: 0.18, // less, for bare metal
  haze: 0.3, // what the air itself shows
  through: 0.5, // of the haze light meets, what heat does
  zenith: 0.03,
  horizon: 0.2,
  cloud: 0.14,
  sea: 0.22,
  glint: 0.1, // more, where the sea's picture is white
}
const n = (value: number): string => value.toFixed(3) // i18n-format-ok: a number written into GLSL, never shown to a user

// heat is the uniform every shader of the world shares: above 0, it draws heat.
export const heat = { value: 0 }

const LIGHTNESS = 'vec3(0.2126,0.7152,0.0722)'

// lit adds heat to a lit material's fragment shader, after its haze: colour is its own, unlit. Where the engine's own
// light is not in it, or no metal, the shader is one it does not know, and is left as it is.
export function lit(fragment: string): string {
  const at = 'gl_FragColor.rgb = mix( gl_FragColor.rgb, fogColor'
  const metal = fragment.includes('#include <metalnessmap_fragment>') ? 'metalnessFactor' : '0.0'
  const after = fragment.indexOf('#endif', fragment.indexOf(at))
  if (!fragment.includes(at) || after < 0 || !fragment.includes('shadow_beam')) return fragment
  const end = after + '#endif'.length
  return `uniform float u_heat;\n${fragment.slice(0, end)}
	if(u_heat>0.0){ vec3 heat_way=inverseTransformDirection(normal,viewMatrix);
		float heat_dark=1.0-sqrt(clamp(dot(diffuseColor.rgb,${LIGHTNESS}),0.0,1.0)), heat_leaf=clamp((diffuseColor.g-max(diffuseColor.r,diffuseColor.b))*8.0,0.0,1.0);
		float heat_sun=u_light_sun>0.0?max(dot(heat_way,normalize(u_shadow_sun)),0.0)*shadow_beam:0.0;
		float heat_shown=clamp(${n(HEAT.base)}+heat_dark*(${n(HEAT.dark)}+${n(HEAT.sun)}*heat_sun)*(1.0-${n(HEAT.leaf)}*heat_leaf)-${n(HEAT.metal)}*${metal}+0.5*dot(totalEmissiveRadiance,${LIGHTNESS}),0.0,1.0);
		#ifdef USE_FOG
			heat_shown=mix(heat_shown,${n(HEAT.haze)},fogFactor*${n(HEAT.through)});
		#endif
		gl_FragColor.rgb=vec3(heat_shown); }
${fragment.slice(end)}`
}

// Shown is what a shader that lights itself shows of heat, as its last line: way is the direction it looks, up y.
const SHOWN = {
  sky: `gl_FragColor.rgb=vec3(mix(${n(HEAT.horizon)},${n(HEAT.zenith)},smoothstep(0.0,0.35,normalize(v_dir).y)));`,
  sea: `gl_FragColor.rgb=vec3(${n(HEAT.sea)}+${n(HEAT.glint)}*dot(clamp(gl_FragColor.rgb,0.0,1.0),${LIGHTNESS}));`,
  cloud: `gl_FragColor.rgb=vec3(${n(HEAT.cloud)}*gl_FragColor.a);`, // its colour is its light alone, laid over what is behind
  none: 'gl_FragColor.rgb=vec3(0.0);', // light with no heat in it: the stars
}
export function shown(fragment: string, kind: keyof typeof SHOWN): string {
  const end = fragment.lastIndexOf('}')
  return `uniform float u_heat;\n${fragment.slice(0, end)} if(u_heat>0.0){ ${SHOWN[kind]} } }`
}

// levels is the picture's finish: grey, each point softened with its neighbours as the sensor's own optics soften it
// (which takes the steps off hard edges too), stretched about its middle, hot black where asked, and its rows from the
// top down, as a canvas has them.
export function levels(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    depthTest: false,
    depthWrite: false,
    uniforms: { u_picture: { value: null }, u_middle: { value: 0.4 }, u_gain: { value: 1 }, u_black: { value: 0 } },
    vertexShader: 'varying vec2 v_uv; void main(){ v_uv=vec2(uv.x,1.0-uv.y); gl_Position=vec4(position.xy,0.0,1.0); }',
    fragmentShader: `varying vec2 v_uv; uniform sampler2D u_picture; uniform float u_middle,u_gain,u_black;
      void main(){ vec2 h=0.5/vec2(textureSize(u_picture,0)), k=vec2(h.x,-h.y);
        vec3 seen=0.25*(texture2D(u_picture,v_uv+h)+texture2D(u_picture,v_uv-h)+texture2D(u_picture,v_uv+k)+texture2D(u_picture,v_uv-k)).rgb;
        float grey=clamp((dot(seen,${LIGHTNESS})-u_middle)*u_gain+0.45,0.0,1.0); gl_FragColor=vec4(vec3(mix(grey,1.0-grey,u_black)),1.0); }`,
  })
}

export interface Level {
  middle: number // the grey that shows as the picture's own middle
  gain: number
}
const MOST = 3 // the gain an automatic picture is stretched by at most: more makes hills of a flat deck's shading
const EASE = 0.35 // of the way to what a picture asks for, each picture

// automatic is the level the last picture asks for: its middle in the middle, and all but the hottest and coldest 2% of
// what it holds within black and white, so that a ship on a cool sea keeps her detail. pixels are the picture's as it was
// shown, by `was`; what was cut off at either end may have reached any distance past it, so it is taken as further out.
export function automatic(pixels: Uint8Array | Uint8ClampedArray, black: boolean, was: Level): Level {
  let sum = 0, square = 0, count = 0
  const shades = new Uint32Array(256)
  for (let i = 0; i < pixels.length; i += 4 * 61) {
    const grey = black ? 255 - pixels[i] : pixels[i]
    sum += grey
    square += grey * grey
    count++
    shades[grey]++
  }
  const mean = sum / count, spread = Math.sqrt(Math.max(square / count - mean * mean, 0))
  const middle = was.middle + (mean / 255 - 0.45) / was.gain
  const end = (from: number, step: number) => { let k = from, n = shades[k]; while (n < count * 0.02 && shades[k + step] !== undefined) n += shades[(k += step)]; return k }
  const cold = end(0, 1), hot = end(255, -1), past = 1.4
  const up = (hot - mean) * (hot === 255 ? past : 1), down = (mean - cold) * (cold === 0 ? past : 1)
  const room = Math.min((0.19 * 255) / Math.max(spread, 1), (0.53 * 255) / Math.max(up, 1), (0.43 * 255) / Math.max(down, 1))
  const gain = Math.min(MOST, Math.max(1, was.gain * room))
  return { middle: was.middle + (middle - was.middle) * EASE, gain: was.gain + (gain - was.gain) * EASE }
}

// manual is the level the page's own controls ask for, each 0 to 1 and 0.5 neither way.
export function manual(gain: number, level: number): Level {
  return { middle: 0.4 + (0.5 - level) * 0.6, gain: 4 ** (gain * 2 - 1) * 1.5 }
}

// stand puts the picture's camera at the pod's eye, looking along look with crown at the top of the picture; far is how
// far off what it looks at lies, whose light the air bends (bending.ts), as it bends everything the scene draws.
export function stand(camera: THREE.PerspectiveCamera, eye: Vector, look: Vector, crown: Vector, field: number, far: number | null): void {
  const back = new THREE.Vector3(-look.x, -look.y, -look.z)
  if (far !== null) {
    back.multiplyScalar(far)
    back.y -= lift(eye.y, look.y * far, far)
    back.normalize()
  }
  const up = new THREE.Vector3(crown.x, crown.y, crown.z)
  const side = new THREE.Vector3().crossVectors(up, back).normalize()
  up.crossVectors(back, side)
  camera.position.set(eye.x, eye.y, eye.z)
  camera.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(side, up, back))
  camera.fov = (field * 180) / Math.PI
  camera.aspect = 1
  camera.near = Math.min(100, Math.max(5, (far ?? 1000) / 100)) // no nearer than the depth buffer needs, far off
  camera.updateProjectionMatrix()
  camera.updateMatrixWorld()
}

// nearer is how far off a thing would have to be, before a camera with the field `seen` (degrees), to look as large as
// the pod shows it: what the distant models are chosen by. Infinity where the pod does not look at it.
export function nearer(camera: THREE.PerspectiveCamera, place: Vector, size: number, seen: number): number {
  const to = new THREE.Vector3(place.x - camera.position.x, place.y - camera.position.y, place.z - camera.position.z)
  const far = to.length()
  const off = to.angleTo(new THREE.Vector3(0, 0, -1).applyQuaternion(camera.quaternion))
  if (off > (camera.fov * Math.PI) / 180 + Math.atan2(size, far)) return Infinity
  return (far * Math.tan((camera.fov * Math.PI) / 360) * REFERENCE) / (Math.tan((seen * Math.PI) / 360) * SIDE)
}
