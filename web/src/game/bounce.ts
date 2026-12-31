// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import * as THREE from 'three'
import { SEA } from './daylight'
import { BED } from './ocean'

// The light the ground sends up. The day's table (daylight.ts) has the open sea
// beneath every place; what the island and the lagoon give back over that is
// drawn once into a map, as the ground and the water are themselves drawn, and
// each lit thing reads it at its own place, by the wider a circle the higher it
// stands. A ship's deck gives back about what the sea does, and is left as it.

const WIDE = 512 // texels a side: 24 m each over Midway
export const HALF = 6144 // m from the map's middle to its edge, which map.json's region_half must be
const TEXEL = (2 * HALF) / WIDE
const literal = (n: number) => n.toFixed(3) // i18n-format-ok: a GLSL literal, never shown to a user
const SPREAD = 2.2 // a circle as wide as this many heights sends up half of what a level face below it is lit by
export const SHADED = 5 // m: how far out from beneath it a jet shades the ground its belly sees

// A material's reflectance, over the sea's, and its height. The water's is its
// bottom's, as ocean.ts has it from straight above; the runway's is its asphalt's,
// as land.ts lays it over what the satellite saw.
const PLAN = `varying vec2 v_plan; varying vec2 v_uv; varying float v_height;`
const VERTEX = `${PLAN} void main(){ v_plan=position.xz; v_uv=uv; v_height=position.y; gl_Position=vec4(position.xz/${literal(HALF)},0.0,1.0); }`
const FRAGMENT = `${PLAN} uniform sampler2D u_picture; uniform float u_scale, u_land; uniform vec4 u_runway, u_runway_size;
void main(){ if(u_land>0.5&&v_height<0.0) discard;
	vec3 back=texture2D(u_picture,v_uv).rgb*u_scale;
	if(u_land>0.5){ vec2 from=v_plan-u_runway.xy, run=vec2(dot(from,u_runway.zw),dot(from,vec2(-u_runway.w,u_runway.z)));
		if(u_runway_size.x>0.0&&abs(run.y)<u_runway_size.y*1.3&&run.x>-u_runway_size.z&&run.x<u_runway_size.w) back=mix(back,vec3(0.128,0.126,0.122),0.55);
		back=max(back-vec3(${SEA.map(literal).join(',')}),0.0); }
	gl_FragColor=vec4(back,u_land>0.5?v_height:0.0); }`

export interface Lie {
  geometry: THREE.BufferGeometry // laid in the chart, its uv the place on its picture
  picture: THREE.Texture
  scale: number // the reflectance a full channel stands for
}

// survey draws the map: the water over the whole of it, and the land on that.
export function survey(renderer: THREE.WebGLRenderer, water: Omit<Lie, 'scale'>, land: Lie[], airfield: Record<string, THREE.IUniform>): THREE.WebGLRenderTarget {
  const target = new THREE.WebGLRenderTarget(WIDE, WIDE, { type: THREE.HalfFloatType, depthBuffer: false, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter, magFilter: THREE.LinearFilter })
  const room = new THREE.Scene()
  const materials: THREE.Material[] = []
  const lay = (lie: Lie, solid: number) => {
    const material = new THREE.ShaderMaterial({
      uniforms: { u_picture: { value: lie.picture }, u_scale: { value: lie.scale }, u_land: { value: solid }, u_runway: airfield.u_runway, u_runway_size: airfield.u_runway_size },
      vertexShader: VERTEX,
      fragmentShader: FRAGMENT,
      side: THREE.DoubleSide,
      depthTest: false,
      depthWrite: false,
    })
    materials.push(material)
    const mesh = new THREE.Mesh(lie.geometry, material)
    mesh.frustumCulled = false
    mesh.renderOrder = solid
    room.add(mesh)
  }
  lay({ ...water, scale: BED }, 0)
  for (const lie of land) lay(lie, 1)
  const was = renderer.getRenderTarget()
  renderer.setRenderTarget(target)
  renderer.render(room, new THREE.Camera())
  renderer.setRenderTarget(was)
  for (const material of materials) material.dispose()
  return target
}

// expanse is the water's whole square, its uv the place on the lagoon's picture.
export function expanse(): THREE.BufferGeometry {
  const geometry = new THREE.BufferGeometry()
  const at = [-HALF, 0, -HALF, HALF, 0, -HALF, HALF, 0, HALF, -HALF, 0, HALF]
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(at, 3))
  geometry.setAttribute('uv', new THREE.Float32BufferAttribute([0, 0, 1, 0, 1, 1, 0, 1], 2))
  geometry.setIndex([0, 1, 2, 0, 2, 3])
  return geometry
}

// BENEATH, of a vertex: what lies beneath it gives back over the sea, and how
// high that is. Zero well off the map, which the sea is.
export const BENEATH = `
uniform sampler2D u_bounce; uniform float u_bounce_on; uniform vec4 u_home; uniform vec2 u_home_shift; varying vec4 v_bounce;
vec4 bounce_beneath(vec3 world){ if(u_bounce_on<0.5) return vec4(0.0);
	vec2 at=u_home_shift+vec2(u_home.x*world.x+u_home.z*world.z,u_home.y*world.x+u_home.w*world.z);
	float wide=max(${literal(SPREAD)}*world.y,1.0), off=max(abs(at.x),abs(at.y))-${literal(HALF)}; if(off>wide) return vec4(0.0);
	vec4 lies=textureLod(u_bounce,at/${literal(2 * HALF)}+0.5,log2(max(wide/${literal(TEXEL)},1.0)));
	return vec4(lies.rgb*(1.0-max(off,0.0)/wide)*exp(-max(world.y,0.0)/7000.0),lies.a); }
`

// SENT, of a pixel: the light on the ground, and the share of it a face takes,
// by how far down it is turned; a face looking straight down from just above
// the ground sees what its own aircraft shades.
export const SENT = `
uniform vec3 u_bounce_beam, u_bounce_dome; varying vec4 v_bounce;
float bounce_share(vec3 n, float high){ float down=max(-n.y,0.0); return (0.5-0.5*n.y)*mix(1.0,high*high/(high*high+${literal(SHADED * SHADED)}),down*down); }
`

// share is bounce_share, for the tests.
export function share(up: number, high: number): number {
  const down = Math.max(-up, 0)
  return (0.5 - 0.5 * up) * (1 + ((high * high) / (high * high + SHADED * SHADED) - 1) * down * down)
}

// ROUND adds it to the light from all round, once that has its clouds
// (engine.ts lit_compile): the sky's part is under the same clouds, and the
// beam's is what the clouds let through.
export const ROUND = `if(max(v_bounce.r,v_bounce.g)>0.0){ vec3 bounce_n=inverseTransformDirection(geometryNormal,viewMatrix); float bounce_high=max(v_shadow_world.y-v_bounce.a,0.0);
		vec3 bounce_sent=v_bounce.rgb*(mix(u_bounce_dome,vec3(dot(u_bounce_dome,vec3(0.2126,0.7152,0.0722))),0.85*shadow_below)*mix(u_shadow_ambient.x,u_shadow_ambient.y*u_shadow_hour,shadow_below)+u_bounce_beam*shadow_open);
		irradiance+=bounce_sent*bounce_share(bounce_n,bounce_high);
		#ifndef USE_ENVMAP
			if(u_light_sun>0.0) radiance+=bounce_sent/3.14159*bounce_share(inverseTransformDirection(normalize(mix(reflect(-geometryViewDir,geometryNormal),geometryNormal,material.roughness*material.roughness)),viewMatrix),bounce_high);
		#endif
	}
`
