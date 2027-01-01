// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// Sandbox-safe GLB loading, shared by the engine and the setup's loadout
// preview. The shell's sandboxed iframe rejects blob: URLs, so the loader's own
// texture path cannot run: strip the texture references, parse, then decode the
// images in-process.
import * as THREE from 'three'
import { lay } from './lay'
import { unpacking } from './unpack'
import { GLTFLoader, type GLTF } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { KTX2Loader } from 'three/examples/jsm/loaders/KTX2Loader.js'
import { SOFTEN } from './adaptation'

export interface Parts {
  json: any
  bin: Uint8Array | null
}

export interface Source {
  bytes: Uint8Array
  mime: string
}

// split opens a GLB container into its JSON and binary chunks.
export function split(ab: ArrayBuffer): Parts {
  const dv = new DataView(ab)
  if (dv.getUint32(0, true) !== 0x46546c67) throw new Error('not a GLB')
  let o = 12
  const jsonLen = dv.getUint32(o, true)
  o += 8
  const json = JSON.parse(
    new TextDecoder().decode(new Uint8Array(ab, o, jsonLen))
  )
  o += jsonLen
  let bin: Uint8Array | null = null
  if (o < ab.byteLength) {
    const binLen = dv.getUint32(o, true)
    o += 8
    bin = new Uint8Array(ab, o, binLen)
  }
  return { json, bin }
}

// repack writes a GLB container back from its chunks.
export function repack(json: any, bin: Uint8Array | null): ArrayBuffer {
  const js = new TextEncoder().encode(JSON.stringify(json))
  const jsPad = (4 - (js.length % 4)) % 4
  const jsonLen = js.length + jsPad
  const binLen = bin ? bin.length : 0
  const total = 12 + 8 + jsonLen + (bin ? 8 + binLen : 0)
  const out = new Uint8Array(total)
  const dv = new DataView(out.buffer)
  dv.setUint32(0, 0x46546c67, true)
  dv.setUint32(4, 2, true)
  dv.setUint32(8, total, true)
  dv.setUint32(12, jsonLen, true)
  dv.setUint32(16, 0x4e4f534a, true)
  out.set(js, 20)
  for (let i = 20 + js.length; i < 20 + jsonLen; i++) out[i] = 0x20
  if (bin) {
    const bo = 20 + jsonLen
    dv.setUint32(bo, binLen, true)
    dv.setUint32(bo + 4, 0x004e4942, true)
    out.set(bin, bo + 8)
  }
  return out.buffer
}

// Captured is one material's images: its base colour, emissive and normal
// map, its surface map (glTF's metallicRoughness: roughness in green,
// metalness in blue), whether the surface map's red is its occlusion (glTF's
// occlusionTexture naming the same image), and whether it named an emissive
// image at all.
export type Captured = {
  base: Source | null
  emissive: Source | null
  normal: Source | null
  surface: Source | null
  occluded: boolean
  hadEmissive: boolean
}

// textures maps each material's baseColor/emissive/normal/metallicRoughness
// image bytes by material name, following KTX2 sources into the basisu
// extension: the file's own bytes, which decode copies as it takes each up.
export function textures(parts: Parts): Record<string, Captured> {
  const out: Record<string, Captured> = {}
  const images = parts.json.images || []
  const texturelist = parts.json.textures || []
  const views = parts.json.bufferViews || []
  const sources = new Map<number, Source>() // one per image, however many materials share it
  const image = (ref: any): Source | null => {
    if (!ref || !texturelist[ref.index]) return null
    const t = texturelist[ref.index]
    const si =
      t.source != null
        ? t.source
        : t.extensions && t.extensions.KHR_texture_basisu
          ? t.extensions.KHR_texture_basisu.source
          : null
    const im = si != null ? images[si] : null
    if (!im || im.bufferView == null || !parts.bin) return null
    if (sources.has(si)) return sources.get(si)!
    const bv = views[im.bufferView]
    const source = {
      bytes: parts.bin.subarray(
        bv.byteOffset || 0,
        (bv.byteOffset || 0) + bv.byteLength
      ),
      mime: im.mimeType || 'image/jpeg',
    }
    sources.set(si, source)
    return source
  }
  for (const m of parts.json.materials || []) {
    if (!m.name) continue
    const base = image(
      m.pbrMetallicRoughness && m.pbrMetallicRoughness.baseColorTexture
    )
    const emissive = image(m.emissiveTexture)
    const normal = image(m.normalTexture)
    const surface = image(
      m.pbrMetallicRoughness && m.pbrMetallicRoughness.metallicRoughnessTexture
    )
    if (base || emissive || normal || surface)
      out[m.name] = {
        base,
        emissive,
        normal,
        surface,
        occluded: !!surface && image(m.occlusionTexture) === surface,
        hadEmissive: !!m.emissiveTexture,
      }
  }
  return out
}

// strip removes every texture reference so parse() never builds a blob URL.
export function strip(json: any): void {
  for (const m of json.materials || []) {
    if (m.pbrMetallicRoughness) {
      delete m.pbrMetallicRoughness.baseColorTexture
      delete m.pbrMetallicRoughness.metallicRoughnessTexture
    }
    delete m.normalTexture
    delete m.occlusionTexture
    delete m.emissiveTexture
    for (const ext of Object.values(m.extensions || {})) {
      for (const key of Object.keys(ext as object)) {
        if (key.endsWith('Texture'))
          delete (ext as Record<string, unknown>)[key]
      }
    }
  }
  delete json.textures
  delete json.images
  delete json.samplers
}

// lean is a model's chunks without its pictures' bytes, once those are captured
// (textures): a model is mostly pictures, and the loader copies all it is handed
// twice over. The pictures' views stay in their places, empty, so that every
// other keeps its number.
export function lean({ json, bin }: Parts): Parts {
  const pictures = new Set((json.images || []).map((image: any) => image.bufferView))
  if (!bin || !pictures.size) return { json, bin }
  const spans = (json.bufferViews || []).map((view: any, i: number) => {
    const packed = view.extensions?.EXT_meshopt_compression
    const at = (packed ?? view) as { buffer: number; byteOffset?: number; byteLength: number }
    if (at.buffer !== 0) return null // the buffer a packed view is unpacked into, which the file does not hold
    return { at, from: at.byteOffset ?? 0, length: pictures.has(i) ? 0 : at.byteLength }
  })
  const kept = new Uint8Array(spans.reduce((sum: number, span: any) => sum + (span ? Math.ceil(span.length / 4) * 4 : 0), 0))
  let end = 0
  for (const span of spans) {
    if (!span) continue
    kept.set(bin.subarray(span.from, span.from + span.length), end)
    span.at.byteOffset = end
    span.at.byteLength = span.length
    end += Math.ceil(span.length / 4) * 4
  }
  json.buffers[0].byteLength = kept.length
  return { json, bin: kept }
}

// parse runs the GLTFLoader (meshopt-aware) over already-clean GLB bytes.
function parse(clean: ArrayBuffer): Promise<GLTF> {
  return new Promise((resolve, reject) => {
    const loader = new GLTFLoader()
    loader.setMeshoptDecoder(unpacking as unknown as Parameters<typeof loader.setMeshoptDecoder>[0])
    loader.parse(clean, '', resolve, (error) =>
      reject(new Error((error && (error as ErrorEvent).message) || 'bad glTF'))
    )
  })
}

// decode turns captured image bytes into a texture: KTX2 through the transcoder
// (self-hosted under basis/), everything else through createImageBitmap. glTF
// UVs are NOT flipped - a flipped decode scrambles the livery atlas.
// once wraps a decoder so each image is decoded once, however many materials
// name it: the missiles' every material shares one atlas, and the jet's paint
// and team share theirs. Every material showing it gets the one texture.
export function once<T>(
  decoder: (source: Source) => Promise<T>
): (source: Source) => Promise<T> {
  const done = new Map<Source, Promise<T>>()
  return (source) => {
    if (!done.has(source)) done.set(source, decoder(source))
    return done.get(source)!
  }
}

// transcoder makes the KTX2 transcoder for a renderer, transcoding to BC7
// wherever the GPU takes it. A GPU that offers BC7 decodes it itself, while
// ETC2 (in every OpenGL ES 3 context) and ASTC are often decompressed on the
// CPU as they upload, and held uncompressed: on an Intel Lunar Lake under Mesa
// a 4096 texel square texture took 230-515 ms to upload in ASTC, 13-49 ms in
// BC7. three ranks ASTC above BC7 for UASTC, and ETC2 above it for ETC1S.
export function transcoder(renderer: THREE.WebGLRenderer): KTX2Loader {
  const loader = new KTX2Loader()
    .setTranscoderPath('basis/')
    .detectSupport(renderer)
  const config = (
    loader as unknown as { workerConfig: Record<string, boolean> }
  ).workerConfig
  if (config.bptcSupported) {
    config.astcSupported = false
    config.etc2Supported = false
    config.etc1Supported = false
  }
  return loader
}

// hold lends everything loading on one renderer one transcoder between them, let
// go as the last of them releases it: each transcoder starts workers of its own,
// and each worker compiles the decoder again.
const lent = new WeakMap<
  THREE.WebGLRenderer,
  { loader: KTX2Loader; loads: number }
>()
export function hold(
  renderer: THREE.WebGLRenderer,
  make: (renderer: THREE.WebGLRenderer) => KTX2Loader = transcoder
): { loader: KTX2Loader; release: () => void } {
  const held = lent.get(renderer) ?? { loader: make(renderer), loads: 0 }
  lent.set(renderer, held)
  held.loads++
  let released = false
  return {
    loader: held.loader,
    release: () => {
      if (released) return
      released = true
      if (--held.loads === 0) {
        lent.delete(renderer)
        held.loader.dispose()
      }
    },
  }
}

// shared holds the renderer's transcoder for one load's length.
export async function shared<T>(
  renderer: THREE.WebGLRenderer,
  work: (loader: KTX2Loader) => Promise<T>,
  make: (renderer: THREE.WebGLRenderer) => KTX2Loader = transcoder
): Promise<T> {
  const { loader, release } = hold(renderer, make)
  try {
    return await work(loader)
  } finally {
    release()
  }
}

export async function decode(
  ktx2: KTX2Loader,
  src: Source,
  srgb: boolean,
  anisotropy: number
): Promise<THREE.Texture> {
  if (src.mime === 'image/ktx2') {
    const loaderInternal = ktx2 as unknown as {
      _createTexture(buffer: ArrayBuffer): Promise<THREE.Texture>
    }
    const bytes = src.bytes
    const buffer =
      bytes.byteOffset === 0 && bytes.byteLength === bytes.buffer.byteLength
        ? bytes.buffer
        : (await lay([bytes])).buffer // one of its own, which the transcoder's worker keeps
    const texture = await loaderInternal._createTexture(buffer as ArrayBuffer)
    texture.colorSpace = srgb
      ? THREE.SRGBColorSpace
      : THREE.LinearSRGBColorSpace
    texture.wrapS = texture.wrapT = THREE.RepeatWrapping
    texture.anisotropy = anisotropy
    texture.needsUpdate = true
    return texture
  }
  const bitmap = await createImageBitmap(
    new Blob([src.bytes as unknown as BlobPart], { type: src.mime })
  )
  const texture = new THREE.Texture(bitmap as unknown as HTMLImageElement)
  texture.flipY = false
  texture.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.LinearSRGBColorSpace
  texture.wrapS = texture.wrapT = THREE.RepeatWrapping
  texture.magFilter = THREE.LinearFilter
  texture.minFilter = THREE.LinearMipmapLinearFilter
  texture.generateMipmaps = true
  texture.anisotropy = anisotropy // the flight's own helper always gave textures the GPU's maximum: thin livery lines at grazing angles alias without it
  texture.needsUpdate = true
  return texture
}

// The finishes whose build gives them a sheen: the missiles' bare metal (their
// hooks, the AIM-9M's rolleron flaps, bearing brackets, wheels and hanger). They
// keep the metalness and roughness their model authors, partly metallic and
// smoother, so they catch the sun; there is no environment map in the viewer or
// the setup preview, so none is fully metallic.
export const SHEEN = new Set(['metal', 'bare', 'bracket', 'wheel'])

// finish lays a loaded material matte, as every model's paint is, unless it is
// glass, a screen, an oleo, gear, or one of the SHEEN finishes. A material
// wearing a surface map (the detailed cockpit's panels) takes its roughness
// and metalness from the map alone, texel by texel: each finish its own.
export function finish(m: THREE.MeshStandardMaterial): void {
  if (m.roughnessMap || m.metalnessMap) {
    m.metalness = 1.0
    m.roughness = 1.0
    return
  }
  if (
    m.metalness === undefined ||
    SHEEN.has(m.name) ||
    /glass|screen|oleo|gear/i.test(m.name || '')
  )
    return
  m.metalness = 0.0
  m.roughness = 0.88
}

// surfaced gives a material its surface map, one image read by three as glTF
// packs it: roughness from its green, metalness from its blue, and, where the
// file says so, the occlusion that shadows the light round it from its red.
export function surfaced(m: THREE.MeshStandardMaterial, surface: THREE.Texture, occluded: boolean): void {
  m.roughnessMap = surface
  m.metalnessMap = surface
  if (occluded) m.aoMap = surface
}

// sky lights a material by the sky itself, the environment map the engine
// gives it (the sky dome baked, mirror_bake), in place of the scene's
// hemisphere light, its rough stand-in: a white face open to the whole sky
// then shows as bright as the sky does, as a white card does under it, where
// the hemisphere light left it a third as bright. The diffuse light from the
// sky and the ambient light are shadowed by the occlusion the surface map
// carries (its red), as three does with any occlusion map, but to the power of
// OPENNESS, and the sun's is left to its shadows; the paint carries no
// occlusion. The light it sends to the screen takes the eye's adaptation to the
// cockpit, a gain for each channel (ADAPTATION), and past KNEE what it throws
// back, though not what it sends out of itself, is softened, so that a pale face
// keeps its shape (the engine sets all three: adaptation.ts). The cockpit's paints are
// lusterless (MIL-C-8779E), and a texel as rough as the build makes them
// (layout.panel paint surface: 0.88 and over) and not metal reflects nothing
// specular, easing back to the full reflection by 0.6: the rubbed edges, the
// knobs, the screws and the metal keep theirs. The photos read the black at a
// twelfth to a twenty-third of the caps beside it, its sheen included, which
// leaves it none, where three's split sum gives a dielectric at that roughness
// 0.063 of the light round it, twice the black's own colour, and drew the
// black faces lit grey-blue with the sky (2026-12-19). For the detailed
// cockpit's panels and their legends alone, called where the engine gives them
// the map (pit_new_attach): without one, what the sun does not reach is black.
// Every other model keeps the hemisphere light, under its own occlusion. It
// throws if three's chunks no longer read as they did, so an upgrade cannot
// quietly undo it.
export const ADAPTATION = { value: new THREE.Vector3(1, 1, 1) }
export const OPENNESS = { value: 1 }
export const KNEE = { value: 1e6 } // softens nothing until the engine sets it
const HEMISPHERE = 'irradiance += getHemisphereLightIrradiance( hemisphereLights[ i ], geometryNormal );'
const ENVIRONMENT_DIFFUSE = 'iblIrradiance += getIBLIrradiance( geometryNormal );'
const OCCLUDE_DIFFUSE = 'reflectedLight.indirectDiffuse *= ambientOcclusion;'
const EASED_DIFFUSE = 'reflectedLight.indirectDiffuse *= pow( ambientOcclusion, openness );'
const OCCLUSION = '#include <aomap_fragment>'
const LUSTERLESS = '\n\tfloat lustre = 1.0 - smoothstep( 0.6, 0.85, roughnessFactor ) * ( 1.0 - metalnessFactor );\n\treflectedLight.directSpecular *= lustre;\n\treflectedLight.indirectSpecular *= lustre;'
const OUTPUT = '#include <opaque_fragment>'
const ADAPTED = 'outgoingLight *= adaptation;\n\tvec3 shone = totalEmissiveRadiance * adaptation;\n\toutgoingLight = shone + ( outgoingLight - shone ) * soften( max( luminance( outgoingLight - shone ), 0.0 ), knee );\n\t'
export function sky(m: THREE.MeshStandardMaterial): void {
  const lights = THREE.ShaderChunk.lights_fragment_begin
  const occlusion = THREE.ShaderChunk.aomap_fragment
  if (
    !lights.includes(HEMISPHERE) ||
    !THREE.ShaderChunk.lights_fragment_maps.includes(ENVIRONMENT_DIFFUSE) ||
    !occlusion.includes(OCCLUDE_DIFFUSE) ||
    !THREE.ShaderLib.physical.fragmentShader.includes(OUTPUT) ||
    !['#include <roughnessmap_fragment>', '#include <metalnessmap_fragment>'].every((read) => {
      const at = THREE.ShaderLib.physical.fragmentShader.indexOf(read)
      return at >= 0 && at < THREE.ShaderLib.physical.fragmentShader.indexOf(OCCLUSION)   // the texel's roughness and metalness read before the occlusion, where lustre takes them
    })
  )
    throw new Error('three\'s lights_fragment_begin, lights_fragment_maps, aomap_fragment or physical shader no longer reads as sky expects')
  m.onBeforeCompile = (shader) => {
    shader.uniforms.adaptation = ADAPTATION
    shader.uniforms.openness = OPENNESS
    shader.uniforms.knee = KNEE
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', '#include <common>\nuniform vec3 adaptation;\nuniform float openness;\nuniform float knee;\n' + SOFTEN)
      .replace('#include <lights_fragment_begin>', lights.replace(HEMISPHERE, ''))
      .replace(OCCLUSION, occlusion.replace(OCCLUDE_DIFFUSE, EASED_DIFFUSE) + LUSTERLESS)
      .replace(OUTPUT, ADAPTED + OUTPUT)
  }
  m.customProgramCacheKey = () => 'sky'
}

// lined draws a double-sided material's back faces in the colour its build
// wrote into the material's extras as `lining` (linear RGB): the inside of a
// skin, seen from the seat round the canopy's rim, its bow and the sills, is
// the cockpit's black, not the outside's paint lit from behind. A back face
// takes the plain normal, since the normal map is the outside's. Answers
// whether the material is lined.
export function lined(m: THREE.MeshStandardMaterial): boolean {
  const lining = m.userData.lining
  if (
    m.side !== THREE.DoubleSide ||
    !Array.isArray(lining) ||
    lining.length !== 3 ||
    !lining.every((c) => typeof c === 'number' && Number.isFinite(c))
  )
    return false
  // the light the engine gives every such paint by the class (lit_compile), which this would otherwise stand in place of
  m.onBeforeCompile = function (this: THREE.Material, shader, renderer) {
    Object.getPrototypeOf(this).onBeforeCompile.call(this, shader, renderer)
    shader.uniforms.lining = {
      value: new THREE.Vector3().fromArray(this.userData.lining),
    }
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', '#include <common>\nuniform vec3 lining;')
      .replace(
        '#include <color_fragment>',
        '#include <color_fragment>\n\tif ( ! gl_FrontFacing ) diffuseColor.rgb = lining;'
      )
      .replace(
        '#include <normal_fragment_maps>',
        '#include <normal_fragment_maps>\n\tif ( ! gl_FrontFacing ) normal = nonPerturbedNormal;'
      )
  }
  return true
}

// centroid has a material read its pictures inside the part of a pixel each face
// covers. An antialiased frame shades a face that misses the pixel's middle
// there all the same, and so takes its paint from beside it on the sheet: on a
// model a few pixels long, whose faces are all smaller than a pixel, from
// another island, a red cowl's or a dark wheel well's on a white belly. It
// throws if three's chunks no longer read as they did.
const PLACES = ['uv_pars_vertex', 'uv_pars_fragment'] as const
export function centroid(m: THREE.Material): void {
  const [vertex, fragment] = PLACES.map((chunk) => {
    const own = THREE.ShaderChunk[chunk].replace(/varying vec2 v/g, 'centroid varying vec2 v')
    if (!own.includes('centroid varying vec2 vMapUv;')) throw new Error(`three's ${chunk} no longer reads as centroid expects`)
    return own
  })
  const before = m.onBeforeCompile
  m.onBeforeCompile = function (shader, renderer) {
    before.call(m, shader, renderer)
    shader.vertexShader = shader.vertexShader.replace('#include <uv_pars_vertex>', vertex)
    shader.fragmentShader = shader.fragmentShader.replace('#include <uv_pars_fragment>', fragment)
  }
}

// The glass finishes (claude/plans/air-fa18c.md, decision 8 Glass): the
// canopy's clear acrylic (glass) and the windscreen's gold (windscreen); and a
// targeting pod's windows, the laser's (glass) and the infrared camera's
// (infrared), each with a tint and a coat of its own.
export const GLASS = new Set(['glass', 'windscreen', 'infrared'])

// The glass over the cockpit's displays and instruments. The engine draws each
// display's picture and each dial unlit on a face of its own; cover lays the
// glass in front of it: black and added over the picture, so all it shows is
// what the glass reflects of the sky (envMap), the more the more slantwise it
// is seen, as three's lighting gives a smooth dielectric. COVER is its
// roughness: the photos' display glass is glossy, coated, its reflections of
// the canopy soft and dim (the right DDI's 4.6 times its dark glass, survey
// 2026-12-17), so a little rough.
export const COVER = 0.15
export function cover(envMap: THREE.Texture | null): THREE.MeshStandardMaterial {
  const m = new THREE.MeshStandardMaterial({
    color: 0x000000,
    roughness: COVER,
    metalness: 0,
    envMap,
    transparent: true,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    polygonOffset: true,
    polygonOffsetFactor: -1,
    polygonOffsetUnits: -1,
  })
  m.userData.glass = true
  return m
}

// covered lays `material`'s glass over a display or dial face: a mesh of the
// face's own shape riding it, drawn on its layers, which no pick ray meets, so
// a click lands on what is under the glass.
export function covered(face: THREE.Mesh, material: THREE.Material): THREE.Mesh {
  const glass = new THREE.Mesh(face.geometry, material)
  glass.name = face.name + '_cover'
  glass.layers.mask = face.layers.mask
  glass.raycast = () => {}
  face.add(glass)
  return glass
}

// through is the share of light a clear pane lets through at the angle a line
// of sight meets it (its cosine to the pane's normal), for the pane's
// refractive index: Fresnel's equations for unpolarised light at its two
// faces, the light bouncing between them included. 0.925 face on for acrylic
// (1.49), 0.69 at 72 degrees, none at grazing.
export function through(cosine: number, index: number): number {
  const ci = Math.min(1, Math.abs(cosine))
  const st = Math.sqrt(1 - ci * ci) / index
  const ct = Math.sqrt(Math.max(0, 1 - st * st))
  const rs = ((ci - index * ct) / (ci + index * ct)) ** 2
  const rp = ((index * ci - ct) / (index * ci + ct)) ** 2
  return ((1 - rs) / (1 + rs) + (1 - rp) / (1 + rp)) / 2
}
export const THROUGH = `float through( float ci, float index ) {
  ci = min( 1.0, abs( ci ) );
  float st = sqrt( 1.0 - ci * ci ) / index;
  float ct = sqrt( max( 0.0, 1.0 - st * st ) );
  float rs = ( ci - index * ct ) / ( ci + index * ct ); rs *= rs;
  float rp = ( index * ci - ct ) / ( index * ci + ct ); rp *= rp;
  return 0.5 * ( ( 1.0 - rs ) / ( 1.0 + rs ) + ( 1.0 - rp ) / ( 1.0 + rp ) );
}
`

// returned is the share of light a coated pane returns at that angle, for a
// channel its coat returns `coat` times a plain pane's share of face on. A
// channel the coat takes light from (under 1, the windscreen's gold) stays
// that part of a plain pane's at every angle. Of one it returns more of, a
// face's share rises from there to all the light at grazing, as a plain
// face's does, and the pane's two return 2f/(1+f) between them: never more
// than all of it, whatever the coat. A plain pane's (coat 1) is 1 - through.
export function returned(cosine: number, index: number, coat: number): number {
  const plain = 1 - through(cosine, index)
  const one = plain / (2 - plain)
  const bare = ((index - 1) / (index + 1)) ** 2
  const face = bare * Math.max(coat, 1)
  const f = face + (1 - face) * Math.max(0, (one - bare) / (1 - bare))
  return (Math.min(coat, 1) * (2 * f)) / (1 + f)
}
export const RETURNED =
  THROUGH +
  `vec3 returned( float ci, float index, vec3 coat ) {
  float plain = 1.0 - through( ci, index );
  float one = plain / ( 2.0 - plain );
  float bare = ( index - 1.0 ) / ( index + 1.0 ); bare *= bare;
  vec3 face = bare * max( coat, 1.0 );
  vec3 f = face + ( 1.0 - face ) * max( 0.0, ( one - bare ) / ( 1.0 - bare ) );
  return min( coat, 1.0 ) * 2.0 * f / ( 1.0 + f );
}
`

// A glass finish is drawn as the photos show glass, in two passes over the same
// faces: pane() multiplies what is already drawn by the light the pane lets
// through, colour by colour and by the angle each line of sight meets it, and
// glaze() then adds the light it reflects. The pane is drawn on both its faces,
// so a view through both sides of the canopy passes two panes, as through the
// real one; the reflection on its outer faces alone.
// The fog fades both with distance: the pane toward letting all through, the
// reflection toward nothing (fog is already in what lies behind it).
function faded(shader: { fragmentShader: string }, toward: string) {
  const fog = THREE.ShaderChunk.fog_fragment // as the engine's atmosphere has patched it
  const mix = 'mix( gl_FragColor.rgb, fogColor, fogFactor )'
  if (!fog.includes(mix)) throw new Error('glass: the fog chunk no longer mixes toward its colour')
  shader.fragmentShader = shader.fragmentShader.replace('#include <fog_fragment>', fog.replace(mix, toward))
}

// pane: the build writes each pane's face-on transmission, its measured colour
// at the physics' level, as the material's base colour and the plastic's
// refractive index as its ior (KHR_materials_ior, which the loader reads into a
// physical material); the colour over the face-on share is the pane's own.
// Its output is a factor on the drawing buffer, which holds encoded colour, so
// it is encoded as colour is and not tone mapped.
export function pane(
  m: THREE.MeshStandardMaterial | THREE.MeshPhysicalMaterial
): THREE.MeshLambertMaterial {
  const index = (m as THREE.MeshPhysicalMaterial).isMeshPhysicalMaterial
    ? (m as THREE.MeshPhysicalMaterial).ior
    : 1.5
  const g = new THREE.MeshLambertMaterial({ name: m.name })
  g.transparent = true
  g.depthWrite = false
  g.side = THREE.DoubleSide
  g.toneMapped = false
  g.blending = THREE.CustomBlending
  g.blendEquation = THREE.AddEquation
  g.blendSrc = THREE.ZeroFactor
  g.blendDst = THREE.SrcColorFactor // what is drawn, times what the pane lets through
  g.blendSrcAlpha = THREE.ZeroFactor // the drawing buffer's alpha stays as it was
  g.blendDstAlpha = THREE.OneFactor
  g.userData.glass = true
  g.userData.pane = true
  g.userData.index = index
  g.userData.tint = m.color.toArray().map((c) => c / through(1, index))
  // `this`, not g: a copy shares this function and must reach its own uniforms
  g.onBeforeCompile = function (this: THREE.Material, shader) {
    shader.uniforms.tint = { value: new THREE.Vector3().fromArray(this.userData.tint) }
    shader.uniforms.index = { value: this.userData.index }
    shader.fragmentShader =
      'uniform vec3 tint;\nuniform float index;\n' +
      THROUGH +
      shader.fragmentShader.replace(
        '#include <opaque_fragment>',
        'gl_FragColor = vec4( tint * through( dot( normal, normalize( vViewPosition ) ), index ), 1.0 );'
      )
    faded(shader, 'mix( gl_FragColor.rgb, vec3( 1.0 ), fogFactor )')
  }
  return g
}

// glaze: what a pane returns is what a smooth mirror does, its sky (an
// environment map, when its renderer gives one, glazed() below) and the sun's
// glint, times the share of it glass returns at each line of sight's angle
// (returned), added to what is drawn. Only the outer face is drawn: from
// inside, the pane would return the dark cockpit, not the sky the map holds. So
// a model's glass faces outward, and a single sheet toward whoever looks at it. A
// coated pane returns its light coloured (the windscreen's gold): the build
// writes that colour, against a plain pane's share face on, as the material's
// specular colour (KHR_materials_specular, read into a physical material); a
// plain pane's is white.
export function glaze(
  m: THREE.MeshStandardMaterial | THREE.MeshPhysicalMaterial
): THREE.MeshStandardMaterial {
  const g = new THREE.MeshStandardMaterial({
    name: m.name,
    color: 0xffffff, // a perfect mirror, which leaves the glass's share to returned
    metalness: 1,
    roughness: 0.04,
  })
  g.transparent = true
  g.depthWrite = false
  g.side = THREE.FrontSide // gl_FrontFacing cannot tell the inner face: three draws a transparent double-sided material a side at a time, and turns the winding round for the back
  g.blending = THREE.CustomBlending
  g.blendEquation = THREE.AddEquation
  g.blendSrc = THREE.OneFactor
  g.blendDst = THREE.OneFactor
  g.blendSrcAlpha = THREE.ZeroFactor // the drawing buffer's alpha stays as it was
  g.blendDstAlpha = THREE.OneFactor
  g.userData.glass = true
  g.userData.reflection = (m as THREE.MeshPhysicalMaterial).isMeshPhysicalMaterial
    ? (m as THREE.MeshPhysicalMaterial).specularColor.toArray()
    : [1, 1, 1]
  g.userData.index = (m as THREE.MeshPhysicalMaterial).isMeshPhysicalMaterial
    ? (m as THREE.MeshPhysicalMaterial).ior
    : 1.5
  g.onBeforeCompile = function (this: THREE.Material, shader) {
    shader.uniforms.reflection = {
      value: new THREE.Vector3().fromArray(this.userData.reflection),
    }
    shader.uniforms.index = { value: this.userData.index }
    shader.fragmentShader =
      'uniform vec3 reflection;\nuniform float index;\n' +
      RETURNED +
      shader.fragmentShader.replace(
        '#include <opaque_fragment>',
        'outgoingLight *= returned( dot( normal, normalize( vViewPosition ) ), index, reflection );\n#include <opaque_fragment>'
      )
    faded(shader, 'gl_FragColor.rgb * ( 1.0 - fogFactor )')
  }
  return g
}

// glass gives every mesh under root that wears a glass finish its two passes:
// the mesh's glass becomes its pane, and a child over the same faces, drawn
// next (the same place, so the same depth, and made after it), carries the
// reflection, its other finishes hidden. The child is no target for a pointer
// and casts no shadow. Each finish's passes are made once, however many meshes
// share it.
const HIDDEN = new THREE.MeshBasicMaterial({ visible: false })
// A reflection is no target for a ray: a class of its own, since a clone is
// made by its constructor and would drop a raycast set on the object itself
class Reflection extends THREE.Mesh {
  raycast() {}
}
export function glass(root: THREE.Object3D) {
  const made = new Map<THREE.Material, { pane: THREE.Material; glaze: THREE.Material }>()
  const meshes: THREE.Mesh[] = []
  root.traverse((o) => {
    const mesh = o as THREE.Mesh
    if (mesh.isMesh && [mesh.material].flat().some((m) => m && GLASS.has(m.name))) meshes.push(mesh)
  })
  for (const mesh of meshes) {
    const list = [mesh.material].flat()
    const passes = list.map((m) => {
      if (!GLASS.has(m.name)) return null
      if (!made.has(m)) made.set(m, { pane: pane(m as THREE.MeshStandardMaterial), glaze: glaze(m as THREE.MeshStandardMaterial) })
      return made.get(m)!
    })
    const panes = list.map((m, i) => passes[i]?.pane ?? m)
    const glazes = passes.map((p) => p?.glaze ?? HIDDEN)
    mesh.material = Array.isArray(mesh.material) ? panes : panes[0]
    const reflection = new Reflection(mesh.geometry, Array.isArray(mesh.material) ? glazes : glazes[0])
    reflection.name = 'reflection'
    reflection.userData.reflection = true
    reflection.castShadow = false
    reflection.receiveShadow = false
    mesh.add(reflection)
  }
}

// dome makes an environment map for a renderer with no sky of its own (the
// model viewer), for the glass to reflect: a clear sky, its zenith's colour
// overhead paling to its horizon's, and its ground's below the horizon.
export function dome(
  renderer: THREE.WebGLRenderer,
  zenith: number,
  horizon: number,
  ground: number
): THREE.Texture {
  const geometry = new THREE.SphereGeometry(10, 32, 16)
  const material = new THREE.ShaderMaterial({
    side: THREE.BackSide,
    depthWrite: false,
    uniforms: {
      zenith: { value: new THREE.Color(zenith) },
      horizon: { value: new THREE.Color(horizon) },
      ground: { value: new THREE.Color(ground) },
    },
    vertexShader:
      'varying vec3 v;\nvoid main() { v = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader:
      'uniform vec3 zenith;\nuniform vec3 horizon;\nuniform vec3 ground;\nvarying vec3 v;\nvoid main() { float y = normalize(v).y; vec3 sky = mix(horizon, zenith, smoothstep(0.0, 0.6, y)); gl_FragColor = vec4(mix(ground, sky, smoothstep(-0.05, 0.02, y)), 1.0); }',
  })
  const room = new THREE.Scene()
  room.add(new THREE.Mesh(geometry, material))
  const generator = new THREE.PMREMGenerator(renderer)
  const target = generator.fromScene(room, 0, 0.1, 100)
  generator.dispose()
  material.dispose()
  geometry.dispose()
  return target.texture
}

// glazed gives every glass material under root its own copy carrying env, the
// environment map of the renderer that draws it: a map belongs to one
// renderer, and the model library's materials are shared by every canvas that
// draws a clone. Returns the copies, for a caller that swaps the map later.
export function glazed(
  root: THREE.Object3D,
  env: THREE.Texture | null
): THREE.MeshStandardMaterial[] {
  const copies = new Map<THREE.Material, THREE.MeshStandardMaterial>()
  root.traverse((o) => {
    const mesh = o as THREE.Mesh
    if (!mesh.isMesh || !mesh.material) return
    const list = Array.isArray(mesh.material) ? mesh.material : [mesh.material]
    const swapped = list.map((m) => {
      if (!m.userData.glass || m.userData.pane) return m // the pane reflects nothing
      if (!copies.has(m)) {
        const c = (m as THREE.MeshStandardMaterial).clone()
        c.onBeforeCompile = m.onBeforeCompile
        c.envMap = env
        copies.set(m, c)
      }
      return copies.get(m)!
    })
    mesh.material = Array.isArray(mesh.material) ? swapped : swapped[0]
  })
  return [...copies.values()]
}

// tinted gives every pane under root its own copy for a canvas the page shows
// through: it tints the page behind it as it does the jet, by holding back in
// the canvas's alpha the share of light it keeps. The shared pane leaves alpha
// alone, so its tint would show only where the jet is drawn behind it.
export function tinted(root: THREE.Object3D): void {
  const copies = new Map<THREE.Material, THREE.Material>()
  const swap = (m: THREE.Material) => {
    if (!m.userData.pane) return m
    if (!copies.has(m)) {
      const c = m.clone(), before = m.onBeforeCompile
      c.blendSrcAlpha = THREE.OneFactor
      c.blendDstAlpha = THREE.OneMinusSrcAlphaFactor
      c.onBeforeCompile = function (this: THREE.Material, shader, renderer) {
        before.call(this, shader, renderer)
        shader.fragmentShader = shader.fragmentShader.replace(
          '#include <colorspace_fragment>',
          '#include <colorspace_fragment>\ngl_FragColor.a = 1.0 - dot( gl_FragColor.rgb, vec3( 1.0 / 3.0 ) );' // as the page blends: in the screen's own encoding
        )
      }
      copies.set(m, c)
    }
    return copies.get(m)!
  }
  root.traverse((o) => {
    const mesh = o as THREE.Mesh
    if (mesh.isMesh && mesh.material) mesh.material = Array.isArray(mesh.material) ? mesh.material.map(swap) : swap(mesh.material)
  })
}

// casting has every paint under root drawn on its front alone cast its shadow
// from both its sides, as one drawn on both does: three casts such a paint's
// from its back alone, so a fairing whose back rests on the skin, or a plate
// with none, would lose its shadow or move it a wall's thickness.
export function casting(root: THREE.Object3D): void {
  root.traverse((o) => {
    for (const m of [(o as THREE.Mesh).material ?? []].flat())
      if (m.side === THREE.FrontSide) m.shadowSide = THREE.DoubleSide
  })
}

// Vessel is a ship's full model as her file has it: her scene, stripped of its
// images, and each textured material's maps by its name, which the engine
// dresses a copy of her with (engine.ts ship_dress).
export interface Vessel {
  scene: THREE.Group
  maps: Record<string, { base: THREE.Texture | null; normal: THREE.Texture | null; surface: THREE.Texture | null; occluded: boolean }>
}

// picture is one of the pictures that come by themselves, the map's and the fire's,
// decoded: a KTX2 file for the card, any other as its own numbers. The bytes stay
// the caller's: the transcoder's workers keep what they are handed.
export async function picture(bytes: ArrayBuffer, renderer: THREE.WebGLRenderer): Promise<THREE.Texture> {
  if (new Uint8Array(bytes)[0] === 0xab) return shared(renderer, (ktx2) => (ktx2 as unknown as { _createTexture(buffer: ArrayBuffer): Promise<THREE.Texture> })._createTexture(bytes.slice(0)))
  return new THREE.Texture(await createImageBitmap(new Blob([bytes]), { premultiplyAlpha: 'none', colorSpaceConversion: 'none' }))
}

// vessel reads one, all her images decoded together. One that will not decode is
// left out, and her paint goes without it.
export async function vessel(ab: ArrayBuffer, renderer: THREE.WebGLRenderer): Promise<Vessel> {
  const parts = split(ab)
  const captured = Object.entries(textures(parts)).filter(([, { base, normal }]) => base || normal)
  const shape = lean(parts)
  strip(shape.json)
  const anisotropy = renderer.capabilities.getMaxAnisotropy()
  const maps: Vessel['maps'] = {}
  const [{ scene }] = await Promise.all([
    parse(repack(shape.json, shape.bin)),
    shared(renderer, async (ktx2) => {
      const colour = once((source: Source) => decode(ktx2, source, true, anisotropy).catch(() => null))
      const data = once((source: Source) => decode(ktx2, source, false, anisotropy).catch(() => null))
      await Promise.all(
        captured.map(async ([name, { base, normal, surface, occluded }]) => {
          const [first, second, third] = await Promise.all([base && colour(base), normal && data(normal), surface && data(surface)])
          maps[name] = { base: first, normal: second, surface: third, occluded }
        })
      )
    }),
  ])
  return { scene, maps }
}

// load runs the whole pipeline: bytes to a textured scene. The model library
// (library.ts) runs it once per model for the loadout preview and the flight
// alike; the flight adds its per-jet extras on a clone.
export async function load(
  ab: ArrayBuffer,
  renderer: THREE.WebGLRenderer
): Promise<GLTF> {
  const parts = split(ab)
  const captured = textures(parts)
  const shape = lean(parts)
  strip(shape.json)
  const gltf = await parse(repack(shape.json, shape.bin))
  const anisotropy = renderer.capabilities.getMaxAnisotropy()
  const decoded: Record<
    string,
    {
      base: THREE.Texture | null
      emissive: THREE.Texture | null
      normal: THREE.Texture | null
      surface: THREE.Texture | null
      occluded: boolean
      hadEmissive: boolean
    }
  > = {}
  await shared(renderer, async (ktx2) => {
    const decoding = once((source: Source) =>
      decode(ktx2, source, true, anisotropy)
    )
    // a normal map and a surface map are data, not colour: decoded apart, linear
    const data = once((source: Source) =>
      decode(ktx2, source, false, anisotropy)
    )
    await Promise.all(
      Object.keys(captured).map(async (name) => {
        try {
          decoded[name] = {
            base: captured[name].base
              ? await decoding(captured[name].base!)
              : null,
            emissive: captured[name].emissive
              ? await decoding(captured[name].emissive!)
              : null,
            normal: captured[name].normal
              ? await data(captured[name].normal!)
              : null,
            surface: captured[name].surface
              ? await data(captured[name].surface!)
              : null,
            occluded: captured[name].occluded,
            hadEmissive: captured[name].hadEmissive,
          }
        } catch (error) {
          decoded[name] = {
            base: null,
            emissive: null,
            normal: null,
            surface: null,
            occluded: false,
            hadEmissive: captured[name].hadEmissive,
          }
          console.warn(
            '[model] texture decode failed for ' + name,
            (error as Error)?.message || error
          )
        }
      })
    )
  })
  glass(gltf.scene)
  gltf.scene.traverse((o) => {
    const mesh = o as THREE.Mesh
    if (!mesh.isMesh || !mesh.material) return
    for (const mm of Array.isArray(mesh.material)
      ? mesh.material
      : [mesh.material]) {
      if (mm.userData.glass || mm === HIDDEN) continue
      const m = mm as THREE.MeshStandardMaterial
      const d = decoded[m.name]
      if (d && d.base) m.map = d.base
      if (d && d.normal && mesh.geometry.attributes.uv) {
        m.normalMap = d.normal
        // without the file's tangents three takes them from the screen's
        // derivatives, whose green runs the other way (GLTFLoader's own flip)
        if (!mesh.geometry.attributes.tangent)
          m.normalScale.y = -Math.abs(m.normalScale.y)
      }
      if (d && d.surface && mesh.geometry.attributes.uv)
        surfaced(m, d.surface, d.occluded)
      if (d && d.emissive) {
        m.emissiveMap = d.emissive
        m.emissiveIntensity = Math.min(m.emissiveIntensity || 1, 1.1) // cap: a hot emissive blows to white under tone mapping
      } else if (d && d.hadEmissive && m.emissive) {
        m.emissive.setRGB(0, 0, 0) // emissive texture stripped and unrestorable: black it out rather than glow flat white — the untextured-white-fuselage failure
      }
      finish(m)
      lined(m)
      m.needsUpdate = true
    }
  })
  return gltf
}

