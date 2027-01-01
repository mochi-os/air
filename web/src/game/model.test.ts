// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { SOFTEN, soften } from './adaptation'
import { OPENNESS, ADAPTATION, KNEE, casting, cover, COVER, covered, finish, glass, glaze, glazed, GLASS, hold, lean, lined, once, pane, repack, returned, RETURNED, shared as lend, SHEEN, sky, split, surfaced, textures, through, tinted, transcoder, type Source } from './model'

function material(name: string): THREE.MeshStandardMaterial {
  const m = new THREE.MeshStandardMaterial({ metalness: 0.5, roughness: 0.4 })
  m.name = name
  return m
}

describe('finish', () => {
  it('lays paint matte', () => {
    const m = material('paint')
    finish(m)
    expect([m.metalness, m.roughness]).toEqual([0, 0.88])
  })

  it("keeps the sheen the missiles' bare metal is built with", () => {
    for (const name of SHEEN) {
      const m = material(name)
      finish(m)
      expect([m.metalness, m.roughness], name).toEqual([0.5, 0.4])
    }
  })

  it('leaves glass as it is', () => {
    const m = material('glass')
    finish(m)
    expect([m.metalness, m.roughness]).toEqual([0.5, 0.4])
  })

  it('takes roughness and metalness from a surface map alone where one is worn', () => {
    // the detailed cockpit's panels: each finish's roughness and metalness
    // in the map, which three multiplies by the material's own
    const m = material('cockpit')
    m.roughnessMap = m.metalnessMap = new THREE.Texture()
    finish(m)
    expect([m.metalness, m.roughness]).toEqual([1, 1])
  })
})

describe('lined', () => {
  function paint(lining: unknown, side: THREE.Side = THREE.DoubleSide): THREE.MeshStandardMaterial {
    const m = material('paint')
    m.side = side
    if (lining !== undefined) m.userData.lining = lining
    return m
  }

  function compile(m: THREE.MeshStandardMaterial): THREE.WebGLProgramParametersWithUniforms {
    // the standard material's own source and uniforms, as the renderer hands
    // them to onBeforeCompile
    const shader = {
      uniforms: THREE.UniformsUtils.clone(THREE.ShaderLib.standard.uniforms),
      vertexShader: THREE.ShaderLib.standard.vertexShader,
      fragmentShader: THREE.ShaderLib.standard.fragmentShader,
    } as THREE.WebGLProgramParametersWithUniforms
    m.onBeforeCompile(shader, undefined as unknown as THREE.WebGLRenderer)
    return shader
  }

  it("draws the back faces in the lining's colour with their plain normal", () => {
    const m = paint([0.03, 0.033, 0.036])
    expect(lined(m)).toBe(true)
    const shader = compile(m)
    expect((shader.uniforms.lining.value as THREE.Vector3).toArray()).toEqual([0.03, 0.033, 0.036])
    const source = shader.fragmentShader
    const at = (text: string) => {
      expect(source.split(text), text).toHaveLength(2)
      return source.indexOf(text)
    }
    // declared once the common chunk is in; the colour set after the map and
    // vertex colour have made diffuseColor; the normal after the maps have
    // bent it, and from the unbent normal the begin chunk turns to the eye
    expect(at('uniform vec3 lining;')).toBeGreaterThan(at('#include <common>'))
    expect(at('if ( ! gl_FrontFacing ) diffuseColor.rgb = lining;')).toBeGreaterThan(at('#include <color_fragment>'))
    expect(at('#include <color_fragment>')).toBeGreaterThan(at('#include <map_fragment>'))
    expect(at('if ( ! gl_FrontFacing ) normal = nonPerturbedNormal;')).toBeGreaterThan(
      at('#include <normal_fragment_maps>')
    )
    expect(at('#include <normal_fragment_maps>')).toBeGreaterThan(at('#include <normal_fragment_begin>'))
    expect(at('#include <lights_fragment_begin>')).toBeGreaterThan(at('#include <normal_fragment_maps>'))
    expect(THREE.ShaderChunk.normal_fragment_begin).toMatch(/nonPerturbedNormal = normal;/)
    expect(THREE.ShaderChunk.normal_fragment_begin.indexOf('normal *= faceDirection')).toBeLessThan(
      THREE.ShaderChunk.normal_fragment_begin.indexOf('nonPerturbedNormal = normal;')
    )
  })

  it('takes each material its own lining', () => {
    const a = paint([0.1, 0.2, 0.3])
    const b = paint([0.4, 0.5, 0.6])
    lined(a)
    lined(b)
    expect((compile(a).uniforms.lining.value as THREE.Vector3).toArray()).toEqual([0.1, 0.2, 0.3])
    expect((compile(b).uniforms.lining.value as THREE.Vector3).toArray()).toEqual([0.4, 0.5, 0.6])
  })

  it('leaves alone a material drawn one side only or without a sound lining', () => {
    const cases: [string, THREE.MeshStandardMaterial][] = [
      ['front side', paint([0.03, 0.033, 0.036], THREE.FrontSide)],
      ['no lining', paint(undefined)],
      ['two channels', paint([0.03, 0.033])],
      ['four channels', paint([0.03, 0.033, 0.036, 1])],
      ['a string', paint(['0.03', 0.033, 0.036])],
      ['not finite', paint([0.03, Number.NaN, 0.036])],
      ['not a list', paint({ r: 0.03, g: 0.033, b: 0.036 })],
    ]
    for (const [name, m] of cases) {
      const before = m.onBeforeCompile
      expect(lined(m), name).toBe(false)
      expect(m.onBeforeCompile, name).toBe(before)
    }
  })
})

describe('through', () => {
  it("lets through what a clear pane's two faces do not reflect, by the angle", () => {
    // acrylic, n 1.4905: face on 2n/(n^2+1), then less toward grazing, none at it
    const n = 1.4905
    expect(through(1, n)).toBeCloseTo((2 * n) / (n * n + 1), 6)
    const at = (deg: number) => through(Math.cos((deg * Math.PI) / 180), n)
    expect(at(0)).toBeCloseTo(0.925, 3)
    expect(at(30)).toBeCloseTo(0.923, 3)
    expect(at(60)).toBeCloseTo(0.85, 3)
    expect(at(72)).toBeCloseTo(0.692, 3)
    expect(at(80)).toBeCloseTo(0.46, 2)
    expect(at(90)).toBeCloseTo(0, 6)
    expect(through(-0.5, n)).toBe(through(0.5, n)) // either face
  })
})

describe('returned', () => {
  const n = 1.4905
  const at = (deg: number, coat: number) => returned(Math.cos((deg * Math.PI) / 180), n, coat)
  it('returns all a plain pane does not let through', () => {
    for (let deg = 0; deg <= 90; deg += 5) expect(at(deg, 1), `${deg} degrees`).toBeCloseTo(1 - through(Math.cos((deg * Math.PI) / 180), n), 9)
    expect(returned(-0.5, n, 2)).toBe(returned(0.5, n, 2)) // either face
  })
  it("keeps the colour of a coat that takes light away at every angle: the windscreen's gold, strongest where it is seen edge on", () => {
    for (const coat of [0.38, 0.79]) for (let deg = 0; deg <= 90; deg += 5) expect(at(deg, coat) / at(deg, 1), `${coat} at ${deg}`).toBeCloseTo(coat, 6)
    expect(RETURNED).toContain('return min( coat, 1.0 ) * 2.0 * f / ( 1.0 + f );') // and the shader's own copy
    expect(RETURNED).toContain('vec3 face = bare * max( coat, 1.0 );')
  })
  it("gives a coat that returns more its colour face on, fading to the plain pane's toward grazing, and never returns more than all the light", () => {
    for (const coat of [1.1, 2, 3.4]) {
      expect(at(0, coat) / at(0, 1), `${coat} face on`).toBeCloseTo((coat * (1 + 0.0388)) / (1 + 0.0388 * coat), 2) // the two faces' own share taken in
      for (let deg = 5; deg <= 90; deg += 5) {
        expect(at(deg, coat), `${coat} at ${deg}`).toBeLessThanOrEqual(1)
        const far = (d: number) => Math.abs(Math.log(at(d, coat) / at(d, 1)))
        expect(far(deg), `${coat} at ${deg}`).toBeLessThanOrEqual(far(deg - 5) + 0.002) // the plain pane's own share dips by a hair past face on
      }
      expect(at(90, coat)).toBeCloseTo(1, 6)
    }
  })
})

describe('pane', () => {
  // the windscreen as the build writes it: its colour at the face-on share as the base colour, its plastic's index as its ior
  function windscreen(): THREE.MeshPhysicalMaterial {
    const m = new THREE.MeshPhysicalMaterial({ name: 'windscreen', ior: 1.4905 })
    const face = through(1, 1.4905)
    m.color.setRGB(face, 0.975 * face, 0.87 * face, THREE.LinearSRGBColorSpace)
    return m
  }

  it('multiplies what is drawn by what the pane lets through, colour by colour', () => {
    const g = pane(windscreen())
    expect(g.blending).toBe(THREE.CustomBlending)
    expect([g.blendSrc, g.blendDst, g.blendEquation]).toEqual([THREE.ZeroFactor, THREE.SrcColorFactor, THREE.AddEquation])
    expect([g.blendSrcAlpha, g.blendDstAlpha]).toEqual([THREE.ZeroFactor, THREE.OneFactor]) // the drawing buffer's alpha untouched
    expect([g.transparent, g.depthWrite, g.side, g.toneMapped]).toEqual([true, false, THREE.DoubleSide, false])
    expect([g.userData.glass, g.userData.pane, g.name]).toEqual([true, true, 'windscreen'])
  })

  it("lets through its own colour at the physics' level, by each line of sight's angle", () => {
    const g = pane(windscreen())
    const shader = { fragmentShader: 'a\n#include <opaque_fragment>\nb', uniforms: {} as Record<string, { value: THREE.Vector3 | number }> }
    g.onBeforeCompile.call(g, shader as never, null as never)
    expect((shader.uniforms.tint.value as THREE.Vector3).toArray().map((v) => +v.toFixed(4))).toEqual([1, 0.975, 0.87])
    expect(shader.uniforms.index.value).toBeCloseTo(1.4905, 6)
    expect(shader.fragmentShader).toContain('float through( float ci, float index )')
    expect(shader.fragmentShader).toContain('gl_FragColor = vec4( tint * through( dot( normal, normalize( vViewPosition ) ), index ), 1.0 );')
    expect(shader.fragmentShader).not.toContain('#include <opaque_fragment>')
  })

  it('takes a plain material for glass of index 1.5', () => {
    const g = pane(material('glass'))
    expect(g.userData.index).toBe(1.5)
  })

  it('fades toward letting everything through in the fog', () => {
    const shader = { fragmentShader: '#include <opaque_fragment>\n#include <fog_fragment>', uniforms: {} }
    const g = pane(windscreen())
    g.onBeforeCompile.call(g, shader as never, null as never)
    expect(shader.fragmentShader).toContain('mix( gl_FragColor.rgb, vec3( 1.0 ), fogFactor )')
    expect(shader.fragmentShader).not.toContain('fogColor, fogFactor')
  })
})

describe('glaze', () => {
  // the windscreen as the build writes it, its reflection coloured
  function windscreen(): THREE.MeshPhysicalMaterial {
    const m = new THREE.MeshPhysicalMaterial({ name: 'windscreen', ior: 1.4905 })
    m.specularColor.setRGB(1, 0.79, 0.38, THREE.LinearSRGBColorSpace)
    return m
  }

  it('adds what the pane reflects to what is drawn', () => {
    const g = glaze(windscreen())
    expect(g.blending).toBe(THREE.CustomBlending)
    expect([g.blendSrc, g.blendDst, g.blendEquation]).toEqual([THREE.OneFactor, THREE.OneFactor, THREE.AddEquation])
    expect([g.color.getHex(), g.metalness, g.envMapIntensity]).toEqual([0xffffff, 1, 1]) // a perfect mirror: the glass's share of it is returned's alone
    expect([g.transparent, g.depthWrite]).toEqual([true, false])
    expect([g.blendSrcAlpha, g.blendDstAlpha]).toEqual([THREE.ZeroFactor, THREE.OneFactor])
    expect([g.name, g.userData.glass, g.userData.pane]).toEqual(['windscreen', true, undefined])
  })

  it('is drawn on its outer face only, as is each copy, where its pane is drawn on both', () => {
    const root = new THREE.Group()
    root.add(new THREE.Mesh(new THREE.BufferGeometry(), windscreen()))
    glass(root)
    const [copy] = glazed(root, null)
    expect([glaze(windscreen()).side, copy.side]).toEqual([THREE.FrontSide, THREE.FrontSide])
    expect(copy.userData.pane).toBeUndefined()
    expect(pane(windscreen()).side).toBe(THREE.DoubleSide)
  })

  it('reflects by the angle and in its own colour, a plain pane white', () => {
    const read = (m: THREE.Material) => {
      const shader = { fragmentShader: 'a\n#include <opaque_fragment>\nb', uniforms: {} as Record<string, { value: THREE.Vector3 | number }> }
      m.onBeforeCompile.call(m, shader as never, null as never)
      return { text: shader.fragmentShader, colour: (shader.uniforms.reflection.value as THREE.Vector3).toArray().map((v) => +v.toFixed(3)), index: shader.uniforms.index.value }
    }
    const coated = read(glaze(windscreen()))
    expect(coated.text).toBe('uniform vec3 reflection;\nuniform float index;\n' + RETURNED + 'a\noutgoingLight *= returned( dot( normal, normalize( vViewPosition ) ), index, reflection );\n#include <opaque_fragment>\nb')
    expect([coated.colour, coated.index]).toEqual([[1, 0.79, 0.38], 1.4905])
    expect(read(glaze(material('glass'))).index).toBe(1.5) // a plain material's
    expect(read(glaze(material('glass'))).colour).toEqual([1, 1, 1])
    const g = glaze(windscreen())
    const copy = g.clone()
    copy.onBeforeCompile = g.onBeforeCompile
    copy.userData.reflection = [1, 0.5, 0.25]
    expect(read(copy).colour).toEqual([1, 0.5, 0.25]) // a renderer's copy reaches its own colour
  })

  it('fades to nothing in the fog, adding no fog colour', () => {
    const shader = { fragmentShader: '#include <opaque_fragment>\n#include <fog_fragment>', uniforms: {} }
    const g = glaze(windscreen())
    g.onBeforeCompile.call(g, shader as never, null as never)
    expect(shader.fragmentShader).toContain('gl_FragColor.rgb * ( 1.0 - fogFactor )')
    expect(shader.fragmentShader).not.toContain('fogColor, fogFactor')
  })

  it("knows the canopy, the windscreen and a targeting pod's infrared window, nothing else", () => {
    expect([...GLASS].sort()).toEqual(['glass', 'infrared', 'windscreen'])
  })
})

describe('glass', () => {
  it("finishes a targeting pod's two windows as glass, each its own pane and reflection", () => {
    const root = new THREE.Group()
    const windows = ['glass', 'infrared'].map((name) => new THREE.Mesh(new THREE.BufferGeometry(), material(name)))
    root.add(...windows)
    glass(root)
    const panes = windows.map((w) => w.material as THREE.Material)
    expect(panes.map((p) => p.userData.pane)).toEqual([true, true])
    expect(panes[0]).not.toBe(panes[1])
    expect(windows.map((w) => w.children.length)).toEqual([1, 1])
  })
  it('gives a glass mesh its pane and a child reflecting over the same faces, drawn next', () => {
    const root = new THREE.Group()
    const shared = material('glass')
    const paint = material('paint')
    const canopy = new THREE.Mesh(new THREE.BufferGeometry(), [paint, shared])
    const windscreen = new THREE.Mesh(new THREE.BufferGeometry(), shared)
    const wing = new THREE.Mesh(new THREE.BufferGeometry(), paint)
    root.add(canopy, windscreen, wing)
    glass(root)
    const [cp, cg] = canopy.material as THREE.Material[]
    expect(cp).toBe(paint) // the frame's paint stays
    expect(cg.userData.pane).toBe(true)
    expect(windscreen.material).toBe(cg) // one pane for a finish, however many meshes share it
    for (const mesh of [canopy, windscreen]) {
      const reflection = mesh.children.find((c) => c.userData.reflection) as THREE.Mesh
      expect(reflection.geometry).toBe(mesh.geometry)
      expect(reflection.position.toArray()).toEqual([0, 0, 0]) // the same depth as its pane: drawn after it, being made after it
      expect(reflection.id).toBeGreaterThan(mesh.id)
      expect(reflection.castShadow).toBe(false)
      const ray = new THREE.Raycaster()
      const hits: THREE.Intersection[] = []
      reflection.raycast(ray, hits)
      expect(hits).toHaveLength(0) // no target for a pointer
    }
    const [hidden, shine] = (canopy.children[0] as THREE.Mesh).material as THREE.Material[]
    expect(hidden.visible).toBe(false) // the frame is not drawn twice
    expect(shine.userData.glass && !shine.userData.pane).toBe(true)
    expect(wing.children).toHaveLength(0)
    const cloned = root.clone(true)
    const copy = cloned.children[0]
    expect(copy.children[0].id).toBeGreaterThan(copy.id) // a clone keeps the order
    const ray = new THREE.Raycaster()
    const hits: THREE.Intersection[] = []
    copy.children[0].raycast(ray, hits)
    expect(hits).toHaveLength(0) // and its reflection is no target either
  })
})

describe('glazed', () => {
  it("gives a renderer's clone its own glass, carrying its map, and leaves the shared material alone", () => {
    const shared = glaze(material('glass'))
    const paint = material('paint')
    const root = new THREE.Group()
    const canopy = new THREE.Mesh(new THREE.BufferGeometry(), [paint, shared])
    const windscreen = new THREE.Mesh(new THREE.BufferGeometry(), shared)
    root.add(canopy, windscreen)
    const sky = new THREE.Texture()
    const copies = glazed(root, sky)
    expect(copies).toHaveLength(1) // one copy, however many meshes share the material
    const [copy] = copies
    expect(copy).not.toBe(shared)
    expect((canopy.material as THREE.Material[])[0]).toBe(paint)
    expect((canopy.material as THREE.Material[])[1]).toBe(copy)
    expect(windscreen.material).toBe(copy)
    expect(copy.envMap).toBe(sky)
    expect(shared.envMap).toBeNull()
    expect(copy.blendColor.equals(shared.blendColor)).toBe(true)
    expect(copy.onBeforeCompile).toBe(shared.onBeforeCompile) // a copy keeps its outer-face-only reflection
  })

  it('leaves the pane alone: it reflects nothing', () => {
    const p = pane(material('glass'))
    const root = new THREE.Mesh(new THREE.BufferGeometry(), p)
    expect(glazed(root, new THREE.Texture())).toHaveLength(0)
    expect(root.material).toBe(p)
  })
})

describe('tinted', () => {
  it("gives a canvas the page shows through its own panes, each holding back in alpha the light it keeps, and leaves the shared ones and the rest alone", () => {
    const shared = pane(material('glass')), paint = material('paint'), shine = glaze(material('glass'))
    const canopy = new THREE.Mesh(new THREE.BufferGeometry(), [paint, shared]), windscreen = new THREE.Mesh(new THREE.BufferGeometry(), shared), reflection = new THREE.Mesh(new THREE.BufferGeometry(), shine)
    tinted(new THREE.Group().add(canopy, windscreen, reflection))
    const own = windscreen.material as THREE.Material
    expect(own).not.toBe(shared)
    expect(canopy.material).toEqual([paint, own]) // one for a finish, however many meshes share it
    expect(reflection.material).toBe(shine)
    expect([own.blendSrc, own.blendDst, own.blendSrcAlpha, own.blendDstAlpha]).toEqual([THREE.ZeroFactor, THREE.SrcColorFactor, THREE.OneFactor, THREE.OneMinusSrcAlphaFactor])
    expect([shared.blendSrcAlpha, shared.blendDstAlpha]).toEqual([THREE.ZeroFactor, THREE.OneFactor])
    const shader = { fragmentShader: THREE.ShaderLib.lambert.fragmentShader, uniforms: {} as Record<string, unknown> }
    own.onBeforeCompile.call(own, shader as never, null as never)
    expect(Object.keys(shader.uniforms).sort()).toEqual(['index', 'tint']) // the pane it was made from
    expect(shader.fragmentShader).toContain('#include <colorspace_fragment>\ngl_FragColor.a = 1.0 - dot(')
  })
})

// A model whose materials share one image, as the missiles' atlas is shared
// by every one of their materials, and one with its own.
function shared() {
  return {
    json: {
      images: [
        { bufferView: 0, mimeType: 'image/png' },
        { bufferView: 1, mimeType: 'image/png' },
      ],
      textures: [{ source: 0 }, { source: 0 }, { source: 1 }],
      bufferViews: [
        { byteOffset: 0, byteLength: 4 },
        { byteOffset: 4, byteLength: 4 },
      ],
      materials: [
        {
          name: 'paint',
          pbrMetallicRoughness: { baseColorTexture: { index: 0 } },
        },
        {
          name: 'metal',
          pbrMetallicRoughness: { baseColorTexture: { index: 1 } },
        },
        {
          name: 'glass',
          pbrMetallicRoughness: { baseColorTexture: { index: 2 } },
        },
      ],
    },
    bin: new Uint8Array([1, 2, 3, 4, 5, 6, 7, 8]),
  }
}

describe('casting', () => {
  it('casts the shadow of both sides of a paint drawn on its front alone, and leaves the others', () => {
    const front = new THREE.MeshStandardMaterial(), both = new THREE.MeshStandardMaterial({ side: THREE.DoubleSide })
    const root = new THREE.Group().add(new THREE.Mesh(undefined, front), new THREE.Mesh(undefined, [both, front]), new THREE.Group())
    casting(root)
    expect([front.shadowSide, front.side, both.shadowSide]).toEqual([THREE.DoubleSide, THREE.FrontSide, null])
    const source = readFileSync(new URL('./engine.ts', import.meta.url), 'utf8')
    expect(/async function exterior_load\([^]*?\n\treturn/.exec(source)![0]).toContain('model_casting(proto);')
    expect(/function pit_new_attach\([^]*?pit_new\.warm=true; \}/.exec(source)![0]).toContain('model_casting(root);')
  })
})

describe('textures', () => {
  it('gives materials sharing an image the one source', () => {
    const captured = textures(shared())
    expect(captured.paint.base).toBe(captured.metal.base)
    expect(captured.glass.base).not.toBe(captured.paint.base)
    expect(Array.from(captured.glass.base!.bytes)).toEqual([5, 6, 7, 8])
  })

  it("captures a material's normal map beside its colour, and none where it names none", () => {
    // the cockpit's panels carry a bevel normal map (#347): stripped before
    // the parse like every other texture, it must come back with the colour
    const parts = shared()
    ;(parts.json.materials[0] as Record<string, unknown>).normalTexture = { index: 2 }
    const captured = textures(parts)
    expect(Array.from(captured.paint.normal!.bytes)).toEqual([5, 6, 7, 8])
    expect(captured.paint.base).not.toBe(captured.paint.normal)
    expect(captured.metal.normal).toBeNull()
  })

  it("captures a material's surface map (metallicRoughness), and none where it names none", () => {
    const parts = shared()
    ;(parts.json.materials[0] as { pbrMetallicRoughness: Record<string, unknown> }).pbrMetallicRoughness.metallicRoughnessTexture = { index: 2 }
    const captured = textures(parts)
    expect(Array.from(captured.paint.surface!.bytes)).toEqual([5, 6, 7, 8])
    expect(captured.metal.surface).toBeNull()
  })

  it("takes the surface map's red as the occlusion only where the occlusion names the same image", () => {
    const parts = shared()
    const pbr = (k: number) => (parts.json.materials[k] as { pbrMetallicRoughness: Record<string, unknown> }).pbrMetallicRoughness
    const own = (k: number) => parts.json.materials[k] as Record<string, unknown>
    pbr(0).metallicRoughnessTexture = { index: 2 }
    own(0).occlusionTexture = { index: 2 } // one image: occlusion in red, roughness in green, metalness in blue
    pbr(1).metallicRoughnessTexture = { index: 2 }
    own(1).occlusionTexture = { index: 0 } // an occlusion image of its own
    own(2).occlusionTexture = { index: 2 } // an occlusion without a surface map
    const captured = textures(parts)
    expect([captured.paint.occluded, captured.metal.occluded, captured.glass.occluded]).toEqual([true, false, false])
  })
})

// A model with an occlusion map is lit by the scene's own sky light under that map. Only the detailed cockpit takes
// sky(), with the map of the sky it needs: given to every such model, it drew the jets' shaded sides black.
// A model is mostly pictures, which the loader has no use for once they are taken.
describe('a model without its pictures', () => {
  const file = () => {
    const bin = new Uint8Array(40).map((_, i) => i)
    const json = {
      images: [{ bufferView: 1 }, { bufferView: 3 }],
      buffers: [{ byteLength: 40 }, { byteLength: 64, extensions: { EXT_meshopt_compression: { fallback: true } } }],
      bufferViews: [
        { buffer: 0, byteOffset: 4, byteLength: 6 },
        { buffer: 0, byteOffset: 12, byteLength: 8 },
        { buffer: 1, byteOffset: 16, byteLength: 48, extensions: { EXT_meshopt_compression: { buffer: 0, byteOffset: 20, byteLength: 10, count: 4 } } },
        { buffer: 0, byteOffset: 32, byteLength: 8 },
        { buffer: 0, byteLength: 4 },
      ],
    }
    return { json, bin }
  }
  const held = ({ json, bin }: ReturnType<typeof file>, at: number) => {
    const view = json.bufferViews[at] as { byteOffset?: number; byteLength: number; extensions?: { EXT_meshopt_compression: { byteOffset: number; byteLength: number } } }
    const place = view.extensions?.EXT_meshopt_compression ?? view
    return [...bin.subarray(place.byteOffset ?? 0, (place.byteOffset ?? 0) + place.byteLength)]
  }

  it('keeps every other view by its number, plain and packed, and lets the pictures\' bytes go', () => {
    const whole = file(), before = [0, 2, 4].map((i) => held(whole, i))
    const light = lean(whole) as ReturnType<typeof file>
    expect([0, 2, 4].map((i) => held(light, i))).toEqual(before)
    expect([held(light, 1), held(light, 3)]).toEqual([[], []])
    expect(light.bin).toHaveLength(8 + 12 + 4) // each on a whole word
    expect([light.json.buffers[0].byteLength, light.json.buffers[1].byteLength]).toEqual([24, 64])
    expect([light.json.bufferViews[2].byteOffset, light.json.bufferViews[2].byteLength]).toEqual([16, 48]) // where a packed view is unpacked to is as it was
    expect(whole.bin).toHaveLength(40) // the file's own bytes stand: another flight may parse them
    const again = split(repack(light.json, light.bin))
    expect([...again.bin!]).toEqual([...light.bin])
  })

  it('is the file itself where it has no pictures', () => {
    const { json, bin } = file()
    json.images = []
    expect(lean({ json, bin }).bin).toBe(bin)
  })
})

describe('a surface map', () => {
  it("shadows the light round a model by the file's occlusion, and leaves its shader three's own", () => {
    const plain = new THREE.MeshStandardMaterial(), image = new THREE.Texture()
    for (const occluded of [true, false]) {
      const m = new THREE.MeshStandardMaterial()
      surfaced(m, image, occluded)
      expect([m.roughnessMap, m.metalnessMap, m.aoMap]).toEqual([image, image, occluded ? image : null])
      expect(m.onBeforeCompile).toBe(plain.onBeforeCompile)
      expect(m.customProgramCacheKey()).toBe(plain.customProgramCacheKey())
    }
    const loading = /\nexport async function load\([^]*?\n\}\n/.exec(readFileSync(new URL('./model.ts', import.meta.url), 'utf8'))![0]
    expect(loading).toContain('surfaced(m, d.surface, d.occluded)')
    expect(loading).not.toMatch(/\bsky\(/)
  })
  it("gives the detailed cockpit's materials the sky's light and its map together, once each", () => {
    const engine = readFileSync(new URL('./engine.ts', import.meta.url), 'utf8')
    const line = /\n\t(root\.traverse\([^\n]*m\.aoMap[^\n]*)/.exec(/\nfunction pit_new_attach\([^]*?\n(?=\S)/.exec(engine)![0])![1]
    const root = new THREE.Group(), map = new THREE.Texture(), box = new THREE.BoxGeometry()
    const panel = new THREE.MeshStandardMaterial(), bare = new THREE.MeshStandardMaterial()
    surfaced(panel, new THREE.Texture(), true)
    root.add(new THREE.Mesh(box, panel), new THREE.Mesh(box, [bare, panel]))
    const mirrors: THREE.Material[] = []
    const attach = new Function('root', 'mirror_mats', 'mirror_env', 'model_sky', line) as (r: THREE.Object3D, list: THREE.Material[], env: { texture: THREE.Texture }, light: typeof sky) => void
    attach(root, mirrors, { texture: map }, sky)
    attach(root, mirrors, { texture: map }, sky)   // the jet's model applied again: the cockpit's materials are the same ones
    expect(mirrors).toEqual([panel])
    expect([panel.envMap, panel.customProgramCacheKey()]).toEqual([map, 'sky'])
    expect([bare.envMap, bare.customProgramCacheKey() === 'sky']).toEqual([null, false])
  })
})

describe('sky', () => {
  it("lights by the sky's own map in place of the hemisphere light, its diffuse and reflected light both under the occlusion", () => {
    const m = new THREE.MeshStandardMaterial()
    sky(m)
    const shader = { fragmentShader: '#include <common>\na\n#include <lights_fragment_begin>\nb\n#include <lights_fragment_maps>\nc\n#include <aomap_fragment>\nd\n#include <opaque_fragment>', vertexShader: '', uniforms: {} as Record<string, unknown> }
    m.onBeforeCompile(shader as unknown as THREE.WebGLProgramParametersWithUniforms, undefined as unknown as THREE.WebGLRenderer)
    const f = shader.fragmentShader
    // the eye's gain on all the light it sends, the one uniform every such material shares
    expect(f).toContain('uniform vec3 adaptation;')
    expect(f.indexOf('outgoingLight *= adaptation;')).toBeLessThan(f.indexOf('#include <opaque_fragment>'))
    expect(f.indexOf('outgoingLight *= adaptation;')).toBeGreaterThan(f.indexOf('reflectedLight.indirectDiffuse *= pow( ambientOcclusion, openness );'))
    expect(shader.uniforms.adaptation).toBe(ADAPTATION)
    expect(shader.uniforms.openness).toBe(OPENNESS)
    expect(OPENNESS.value).toBe(1) // the occlusion as it is baked, until the engine has the eye open it
    expect(shader.uniforms.knee).toBe(KNEE)
    expect(f).toContain('uniform float knee;')
    expect(f).toContain(SOFTEN)
    expect(soften(64, KNEE.value)).toBe(1) // nothing softened until then
    expect(f).not.toContain('#include <lights_fragment_begin>')
    expect(f).not.toContain('getHemisphereLightIrradiance( hemisphereLights')
    expect(f).toContain('getAmbientLightIrradiance(')
    expect(f).toContain('#include <lights_fragment_maps>')
    // three's own occlusion but for the power the diffuse light takes it to: the reflections' is left whole
    expect(f).toContain('uniform float openness;')
    expect(f).toContain(THREE.ShaderChunk.aomap_fragment.replace('reflectedLight.indirectDiffuse *= ambientOcclusion;', 'reflectedLight.indirectDiffuse *= pow( ambientOcclusion, openness );'))
    expect(f).not.toContain('reflectedLight.indirectDiffuse *= ambientOcclusion;')
    expect(THREE.ShaderChunk.lights_fragment_maps).toContain('iblIrradiance += getIBLIrradiance( geometryNormal );')
    expect(THREE.ShaderChunk.aomap_fragment).toContain('reflectedLight.indirectDiffuse *= ambientOcclusion;')
    expect(m.customProgramCacheKey()).toBe('sky')
  })

  it("softens what a face throws back at the eye's gain, and leaves what it sends out of itself", () => {
    const m = new THREE.MeshStandardMaterial()
    sky(m)
    const shader = { fragmentShader: '#include <common>#include <lights_fragment_begin>#include <aomap_fragment>#include <opaque_fragment>', vertexShader: '', uniforms: {} }
    m.onBeforeCompile(shader as unknown as THREE.WebGLProgramParametersWithUniforms, undefined as unknown as THREE.WebGLRenderer)
    const lines = /outgoingLight \*= adaptation;[^]*?(?=#include <opaque_fragment>)/.exec(shader.fragmentShader)![0].replace(/vec3 /g, 'let ')
    // a grey's three channels are one, its luminance itself
    const sent = new Function('outgoingLight', 'totalEmissiveRadiance', 'adaptation', 'knee', 'soften', 'luminance', 'max', `${lines}; return outgoingLight;`)
    const send = (thrown: number, own: number) => sent(thrown + own, own, 30, 0.36, soften, (x: number) => x, Math.max) as number
    expect(send(0.1, 0)).toBeCloseTo(3 * soften(3, 0.36), 9)
    expect(send(0.002, 0)).toBeCloseTo(0.06, 4)
    expect(send(0, 0.1)).toBeCloseTo(3, 9)
    expect(send(0.1, 0.1)).toBeCloseTo(3 + 3 * soften(3, 0.36), 9)
  })

  // The cockpit's lusterless paints reflect nothing specular: the photos read the black at a twelfth or less of the
  // caps, its sheen included, where three's sheen alone at their roughness is twice its colour.
  it('takes the specular off the lusterless finishes alone, after the occlusion and before the light is summed', async () => {
    const m = new THREE.MeshStandardMaterial()
    sky(m)
    const shader = { fragmentShader: '#include <common>\n#include <lights_fragment_begin>\n#include <aomap_fragment>\nd\n#include <opaque_fragment>', vertexShader: '', uniforms: {} as Record<string, unknown> }
    m.onBeforeCompile(shader as unknown as THREE.WebGLProgramParametersWithUniforms, undefined as unknown as THREE.WebGLRenderer)
    const f = shader.fragmentShader, occlusion = f.indexOf('reflectedLight.indirectDiffuse *= pow(')
    expect(occlusion).toBeGreaterThan(0)
    for (const line of ['reflectedLight.directSpecular *= lustre;', 'reflectedLight.indirectSpecular *= lustre;']) {
      expect(f.indexOf(line)).toBeGreaterThan(occlusion)
      expect(f.indexOf(line)).toBeLessThan(f.indexOf('\nd\n'))
    }
    const rule = /float lustre = 1\.0 - smoothstep\( ([\d.]+), ([\d.]+), roughnessFactor \) \* \( 1\.0 - metalnessFactor \);/.exec(f)
    expect(rule, 'the lustre rule').toBeTruthy()
    const [low, high] = [Number(rule![1]), Number(rule![2])]
    const lustre = (rough: number, metal: number) => { const t = Math.min(1, Math.max(0, (rough - low) / (high - low))); return 1 - t * t * (3 - 2 * t) * (1 - metal) }
    const fs = await import('node:fs')
    const surface = JSON.parse(fs.readFileSync(new URL('../../../tools/fa18c/facts.json', import.meta.url), 'utf8')).layout.panel.paint.surface
    const of = (finish: string) => lustre(surface.roughness[finish], surface.metalness[finish] ?? 0)
    for (const finish of ['black', 'grey', 'cap', 'yellow', 'green', 'brush', 'cushion']) expect(of(finish), finish).toBe(0) // MIL-C-8779E's lusterless paints, and the fabrics
    for (const finish of ['knob', 'red', 'screw', 'metal', 'screen']) expect(of(finish), finish).toBe(1) // satin, polished and glass: their reflection whole
    expect(lustre(surface.worn, 0)).toBe(1) // a rubbed edge as smooth as wear makes it
    expect(lustre(surface.dust, 0)).toBe(0)
  })

  it("refuses three's chunks once they no longer hold the lines it reads", () => {
    for (const [chunk, line] of [
      ['lights_fragment_begin', 'irradiance += getHemisphereLightIrradiance( hemisphereLights[ i ], geometryNormal );'],
      ['lights_fragment_maps', 'iblIrradiance += getIBLIrradiance( geometryNormal );'],
      ['aomap_fragment', 'reflectedLight.indirectDiffuse *= ambientOcclusion;'],
    ]) {
      const kept = (THREE.ShaderChunk as Record<string, string>)[chunk]
      try {
        ;(THREE.ShaderChunk as Record<string, string>)[chunk] = kept.replace(line, '')
        expect(() => sky(new THREE.MeshStandardMaterial())).toThrow(/no longer reads/)
      } finally {
        ;(THREE.ShaderChunk as Record<string, string>)[chunk] = kept
      }
    }
    const physical = THREE.ShaderLib.physical.fragmentShader
    for (const broken of [
      physical.replace('#include <roughnessmap_fragment>', ''),
      physical.replace('#include <metalnessmap_fragment>', ''),
      physical.replace('#include <aomap_fragment>', ''),
      physical.replace('#include <roughnessmap_fragment>', '').replace('#include <aomap_fragment>', '#include <aomap_fragment>\n#include <roughnessmap_fragment>'), // read after the occlusion
    ]) {
      try {
        THREE.ShaderLib.physical.fragmentShader = broken
        expect(() => sky(new THREE.MeshStandardMaterial())).toThrow(/no longer reads/)
      } finally {
        THREE.ShaderLib.physical.fragmentShader = physical
      }
    }
  })
})

describe('once', () => {
  it('decodes each image once, however many materials name it', async () => {
    const captured = textures(shared())
    const seen: Source[] = []
    const decoding = once(async (source: Source) => {
      seen.push(source)
      return seen.length
    })
    const paint = await decoding(captured.paint.base!)
    const metal = await decoding(captured.metal.base!)
    const glass = await decoding(captured.glass.base!)
    expect(seen).toHaveLength(2)
    expect(metal).toBe(paint)
    expect(glass).not.toBe(paint)
  })
})

describe('cover', () => {
  it('is black glass added over the face: its reflection of the sky alone', () => {
    const env = new THREE.Texture()
    const m = cover(env)
    expect(m.color.getHex()).toBe(0x000000)
    expect(m.metalness).toBe(0)
    expect(m.roughness).toBe(COVER)
    expect(m.envMap).toBe(env)
    expect(m.blending).toBe(THREE.AdditiveBlending)
    expect(m.transparent).toBe(true)
    expect(m.depthWrite).toBe(false)
    expect(m.polygonOffset && m.polygonOffsetFactor < 0 && m.polygonOffsetUnits < 0).toBe(true)
    expect(m.userData.glass).toBe(true)   // which casts no shadow (engine.ts pit_clear)
  })
  it('rides its face, on its layers, its shape, and meets no pick ray', () => {
    const face = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial())
    face.name = 'screen_left'
    face.layers.set(1)
    face.layers.enable(3)
    const glass = covered(face, cover(null))
    expect(glass.parent).toBe(face)
    expect(glass.geometry).toBe(face.geometry)
    expect(glass.layers.mask).toBe(face.layers.mask)
    expect(glass.name).toBe('screen_left_cover')
    const ray = new THREE.Raycaster(new THREE.Vector3(0.2, 0.1, 1), new THREE.Vector3(0, 0, -1))   // off the diagonal its two triangles share
    ray.layers.enableAll()
    const hits = ray.intersectObject(face, true)
    expect(hits.map((h) => h.object.name)).toEqual([face.name])
  })
})

describe('transcoder', () => {
  // a renderer offering these compressed texture extensions
  const renderer = (offered: string[]) =>
    ({ extensions: { has: (name: string) => offered.includes(name) }, capabilities: { isWebGL2: true } }) as unknown as THREE.WebGLRenderer
  const config = (offered: string[]) => {
    const made = transcoder(renderer(offered)), held = (made as unknown as { workerConfig: Record<string, boolean> }).workerConfig
    made.dispose()
    return held
  }
  const ALL = ['WEBGL_compressed_texture_astc', 'WEBGL_compressed_texture_etc', 'WEBGL_compressed_texture_etc1', 'EXT_texture_compression_bptc', 'WEBGL_compressed_texture_s3tc']

  it('transcodes to BC7 where the GPU takes it, never to ASTC or ETC there', () => {
    const c = config(ALL)
    expect([c.bptcSupported, c.astcSupported, c.etc2Supported, c.etc1Supported, c.dxtSupported]).toEqual([true, false, false, false, true])
  })

  it('leaves ASTC and ETC to a GPU without BC7', () => {
    const c = config(ALL.filter((name) => name !== 'EXT_texture_compression_bptc'))
    expect([c.bptcSupported, c.astcSupported, c.etc2Supported]).toEqual([false, true, true])
  })

  it('serves the loads under way on one renderer with one, let go as the last of them ends', async () => {
    const here = renderer(ALL), there = renderer(ALL), made: { on: THREE.WebGLRenderer; gone: number }[] = []
    const make = (on: THREE.WebGLRenderer) => {
      const one = { on, gone: 0, dispose: () => { one.gone++ } }
      made.push(one)
      return one as unknown as ReturnType<typeof transcoder>
    }
    const end: (() => void)[] = [], used: unknown[] = []
    const begin = (on: THREE.WebGLRenderer) => lend(on, (loader) => { used.push(loader); return new Promise<void>((resolve) => { end.push(resolve) }) }, make)
    const first = begin(here), second = begin(here), other = begin(there)
    expect(made.map((m) => m.on)).toEqual([here, there]) // another renderer's own, which may take other formats
    expect(used[1]).toBe(used[0])
    end[0]()
    await first
    expect(made.map((m) => m.gone)).toEqual([0, 0]) // the second load still decoding with it
    end[1]()
    await second
    expect(made.map((m) => m.gone)).toEqual([1, 0])
    end[2]()
    await other
    await expect(lend(here, () => Promise.reject(new Error('lost')), make)).rejects.toThrow('lost') // a failed load lets its own go
    expect(made.map((m) => m.gone)).toEqual([1, 1, 1])
    const kept = hold(here, make), again = hold(here, make)
    kept.release()
    kept.release() // a second release is not another's
    expect(made.map((m) => m.gone)).toEqual([1, 1, 1, 0])
    again.release()
    expect(made.map((m) => m.gone)).toEqual([1, 1, 1, 1])
  })
})
