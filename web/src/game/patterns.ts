// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The patterns the graphics card draws once for a flight and reads throughout it:
// the clouds' noise and the sea's foam. A browser keeps the programs it has
// compiled, so the menu has them compiled ahead (rehearse), which the first
// flight on a card would otherwise wait most of a second for.
import * as THREE from 'three'
import { PATTERN_FRAGMENT, PATTERN_VERTEX } from './foam'

const camera = new THREE.Camera()
// room is a scene that is one material over the whole picture.
function room(material: THREE.Material): THREE.Scene {
  const scene = new THREE.Scene()
  scene.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), material))
  return scene
}

const noise = () =>
  new THREE.ShaderMaterial({
    depthTest: false,
    depthWrite: false,
    glslVersion: THREE.GLSL3,
    uniforms: { uZ: { value: 0 }, uMode: { value: 0 } },
    vertexShader: `out vec2 vUv; void main(){ vUv=uv; gl_Position=vec4(position.xy,0.0,1.0); }`,
    fragmentShader: `in vec2 vUv; layout(location=0) out vec4 frag; uniform float uZ,uMode;
			// PCG3D integer hash, shared verbatim with the flight core's convection.go -
			// bit-exact on every GPU and in Go, so the physics feels the cells the
			// player sees. Change one, change both.
			uvec3 pcg3d(uvec3 v){ v=v*1664525u+1013904223u; v.x+=v.y*v.z; v.y+=v.z*v.x; v.z+=v.x*v.y; v=v^(v>>16u); v.x+=v.y*v.z; v.y+=v.z*v.x; v.z+=v.x*v.y; return v; }
			vec3 h3(vec3 p){ uvec3 r=pcg3d(uvec3(ivec3(p+0.5)+64)); return vec3(r)*(1.0/4294967296.0); }
			float worley(vec3 p,float freq){ p*=freq; vec3 id=floor(p), f=fract(p); float m=8.0;
				for(int x=-1;x<=1;x++)for(int y=-1;y<=1;y++)for(int z=-1;z<=1;z++){ vec3 o=vec3(float(x),float(y),float(z));
					vec3 c=h3(mod(id+o,freq))*0.85+0.075+o; vec3 d=c-f; m=min(m,dot(d,d)); }
				return clamp(1.0-sqrt(m),0.0,1.0); }
			float pnoise(vec3 p,float freq){ p*=freq; vec3 id=floor(p), f=fract(p); vec3 u=f*f*(3.0-2.0*f); float v=0.0;
				for(int x=0;x<=1;x++)for(int y=0;y<=1;y++)for(int z=0;z<=1;z++){ vec3 c=vec3(float(x),float(y),float(z));
					vec3 g=h3(mod(id+c,freq))*2.0-1.0;
					float w=mix(1.0-u.x,u.x,c.x)*mix(1.0-u.y,u.y,c.y)*mix(1.0-u.z,u.z,c.z);
					v+=w*dot(normalize(g+1.0e-4),f-c); }
				return clamp(v*0.75+0.5,0.0,1.0); }
			vec3 wander(vec3 p,float freq){ p*=freq; vec3 id=floor(p), f=fract(p), u=f*f*(3.0-2.0*f), v=vec3(0.0);
				for(int x=0;x<=1;x++)for(int y=0;y<=1;y++)for(int z=0;z<=1;z++){ vec3 c=vec3(float(x),float(y),float(z)), w=mix(1.0-u,u,c); v+=w.x*w.y*w.z*h3(mod(id+c,freq)+freq*5.0); }
				return v; }
			float remap(float v,float a,float b,float c,float d){ return c+clamp((v-a)/(b-a),0.0,1.0)*(d-c); }
			void main(){ vec3 p=vec3(vUv,uZ);
				if(uMode<0.5){
					float pf=pnoise(p,4.0)*0.55+pnoise(p,8.0)*0.3+pnoise(p,16.0)*0.15;
					float w1=worley(p,6.0), w2=worley(p,12.0), w3=worley(p,24.0);
					float wf=w1*0.625+w2*0.25+w3*0.125;
					frag=vec4(remap(pf,wf-1.0,1.0,0.0,1.0), w1,w2,w3);   // R: perlin-worley; GBA: worley fbm octaves
				} else if(uMode>1.5){
					frag=vec4((wander(p,4.0)*0.5+wander(p,8.0)*0.3+wander(p,16.0)*0.2-0.5)*1.33+0.5,1.0);   // what tears the smoke of a fire (billow.ts)
				} else {
					frag=vec4(worley(p,4.0),worley(p,8.0),worley(p,16.0),1.0);   // erosion detail octaves
				} }`,
  })
const foam = () => new THREE.ShaderMaterial({ vertexShader: PATTERN_VERTEX, fragmentShader: PATTERN_FRAGMENT, depthTest: false, depthWrite: false })

function volume(size: number): THREE.WebGL3DRenderTarget {
  const target = new THREE.WebGL3DRenderTarget(size, size, size)
  const { texture } = target
  texture.wrapS = texture.wrapT = texture.wrapR = THREE.RepeatWrapping
  texture.minFilter = texture.magFilter = THREE.LinearFilter
  return target
}

// cloud_patterns draws the tiling 3D cloud noise slice by slice: the clouds' own
// (Perlin-Worley base and Worley octaves), the detail that erodes it, and what
// tears the smoke of a fire (billow.ts).
export function cloud_patterns(renderer: THREE.WebGLRenderer): THREE.Texture[] {
  const material = noise()
  const scene = room(material)
  const textures = [128, 64, 64].map((size, mode) => {
    const target = volume(size)
    material.uniforms.uMode.value = mode
    for (let z = 0; z < size; z++) {
      material.uniforms.uZ.value = (z + 0.5) / size
      renderer.setRenderTarget(target, z)
      renderer.render(scene, camera)
    }
    renderer.setRenderTarget(null)
    return target.texture
  })
  material.dispose()
  return textures
}

function sheet(renderer: THREE.WebGLRenderer, size: number): THREE.WebGLRenderTarget {
  return new THREE.WebGLRenderTarget(size, size, {
    depthBuffer: false,
    generateMipmaps: true,
    minFilter: THREE.LinearMipmapLinearFilter,
    magFilter: THREE.LinearFilter,
    wrapS: THREE.RepeatWrapping,
    wrapT: THREE.RepeatWrapping,
    anisotropy: Math.min(2, renderer.capabilities.getMaxAnisotropy()), // as the sea's detail texture: the sea's reads are what its frame time is made of
  })
}

// foam_pattern draws the foam's (foam.ts), a tiling texture.
export function foam_pattern(renderer: THREE.WebGLRenderer): THREE.Texture {
  const target = sheet(renderer, 1024)
  const material = foam()
  const was = renderer.getRenderTarget()
  renderer.setRenderTarget(target)
  renderer.render(room(material), camera)
  renderer.setRenderTarget(was)
  material.dispose()
  return target.texture
}

// drained resolves once the graphics card has done all it was asked, which
// asking it outright would hold the page for.
async function drained(gl: WebGL2RenderingContext): Promise<void> {
  const mark = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0)
  gl.flush()
  for (let k = 0; mark && k < 200 && !gl.isContextLost() && gl.getSyncParameter(mark, gl.SYNC_STATUS) !== gl.SIGNALED; k++) await new Promise((done) => setTimeout(done, 50))
}

let rehearsed = false
// rehearse draws a corner of each pattern on a canvas of its own, once a visit.
// The targets are of the kinds the patterns are drawn to, since the program three
// makes of a material depends on that.
export async function rehearse(hidden: () => THREE.WebGLRenderer | null): Promise<void> {
  if (rehearsed) return
  rehearsed = true
  const renderer = hidden()
  if (!renderer) return
  const gl = renderer.getContext() as WebGL2RenderingContext
  for (const [target, material] of [
    [volume(1), noise()],
    [sheet(renderer, 4), foam()],
  ] as [THREE.WebGLRenderTarget, THREE.Material][]) {
    const scene = room(material)
    renderer.setRenderTarget(target)
    renderer.compile(scene, camera)
    await drained(gl)
    renderer.render(scene, camera)
    await drained(gl)
  }
  renderer.forceContextLoss()
  renderer.dispose()
}
