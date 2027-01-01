// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import type { GLTF } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { beforeEach, describe, expect, it } from 'vitest'
import { keep, model, picture, release, reset, ship, warm, type Item, type Tools } from './library'
import type { Vessel } from './model'

// The parsed-model library: one parse per model for the session, shared by
// the loadout preview and the flight, warmed by the menu on a hidden renderer
// that is released when the last model is in. Everything here runs on
// stand-ins: no download, no GLTF, no GPU.
interface Renderer {
  lost: number
  disposed: number
}
function renderer(): Renderer & THREE.WebGLRenderer {
  const r = {
    lost: 0,
    disposed: 0,
    forceContextLoss() {
      r.lost++
    },
    dispose() {
      r.disposed++
    },
  }
  return r as unknown as Renderer & THREE.WebGLRenderer
}
// A controllable parse: each call's promise resolves or rejects on demand.
interface Call {
  url: string
  renderer: THREE.WebGLRenderer
  resolve: (g: GLTF) => void
  reject: (e: Error) => void
}
function tools(hidden: () => THREE.WebGLRenderer | null = renderer) {
  const calls: Call[] = []
  const idle: (() => void)[] = []
  const fetched: string[] = []
  const forgotten: string[] = []
  const attended: string[] = [], spent: string[] = [], begun: string[] = []
  const vessels: { resolve: (v: Vessel) => void }[] = []
  const fetch = async (url: string) => {
    fetched.push(url)
    return new ArrayBuffer(4)
  }
  const t: Tools = {
    fetch,
    begin: (url) => {
      begun.push(url)
      return fetch(url)
    },
    attend: (url) => void attended.push(url),
    spend: (url) => void spent.push(url),
    vessel: () => new Promise<Vessel>((resolve) => vessels.push({ resolve })),
    picture: async () => new THREE.Texture(),
    forget: (url) => void forgotten.push(url),
    parse: (bytes, r) =>
      new Promise<GLTF>((resolve, reject) => {
        // the url rides in the fetch order: parse n is fetch n
        calls.push({ url: fetched[calls.length], renderer: r, resolve, reject })
        void bytes
      }),
    hidden,
    idle: (work) => idle.push(work),
  }
  // settle drains the microtasks so a fetch has reached its parse
  const settle = () => new Promise((r) => setTimeout(r, 0))
  return { t, calls, vessels, idle, fetched, begun, attended, spent, forgotten, settle }
}
const items = (...urls: string[]): Item[] => urls.map((url) => ({ url }))
const gltf = (name: string) => ({ scene: { name } }) as unknown as GLTF

describe('the library', () => {
  beforeEach(() => reset())

  it('parses a model once and hands the same parse to every asker', async () => {
    const { t, calls, fetched, settle } = tools()
    const r = renderer()
    const first = model('jet.glb', r, t)
    const second = model('jet.glb', r, t)
    expect(second).toBe(first)
    await settle()
    expect(fetched).toEqual(['jet.glb'])
    expect(calls).toHaveLength(1)
    calls[0].resolve(gltf('jet'))
    expect((await first).scene.name).toBe('jet')
    expect((await model('jet.glb', renderer(), t)).scene.name).toBe('jet') // a later asker, another renderer: the result, no parse
    expect(calls).toHaveLength(1)
  })

  it('drops a failed parse so the next ask tries again', async () => {
    const { t, calls, settle } = tools()
    const r = renderer()
    const first = model('jet.glb', r, t)
    await settle()
    calls[0].reject(new Error('bad glTF'))
    await expect(first).rejects.toThrow('bad glTF')
    const second = model('jet.glb', r, t)
    expect(second).not.toBe(first)
    await settle()
    expect(calls).toHaveLength(2)
    calls[1].resolve(gltf('jet'))
    expect((await second).scene.name).toBe('jet')
  })

  // A model as the parser leaves one: a mesh of one material, and one of two,
  // each with images of its own.
  function built() {
    const gone: string[] = []
    const heard = <T extends { addEventListener: (type: 'dispose', heard: () => void) => void }>(name: string, one: T) => {
      one.addEventListener('dispose', () => gone.push(name))
      return one
    }
    const surroundings = heard('surroundings', new THREE.Texture())
    const skin = heard('skin', new THREE.MeshStandardMaterial({ map: heard('paint', new THREE.Texture()), normalMap: heard('relief', new THREE.Texture()), envMap: surroundings }))
    const rim = heard('rim', new THREE.MeshStandardMaterial()), tyre = heard('tyre', new THREE.MeshStandardMaterial({ map: heard('tread', new THREE.Texture()) }))
    const scene = new THREE.Group()
    const hull = new THREE.Group() // meshes hang under nodes, not always at the top
    hull.add(new THREE.Mesh(heard('hull', new THREE.BufferGeometry()), skin))
    scene.add(hull, new THREE.Mesh(heard('wheel', new THREE.BufferGeometry()), [rim, tyre]))
    return { gone, model: { scene } as unknown as GLTF }
  }

  it("lets a finished model go: its bytes, its parse and the graphics card's copies, but not the surroundings it mirrors", async () => {
    const { t, calls, forgotten, settle } = tools()
    const r = renderer()
    const first = model('jet.glb', r, t)
    void model('other.glb', r, t)
    await settle()
    const jet = built(), other = built()
    calls[0].resolve(jet.model)
    calls[1].resolve(other.model)
    await first
    release('jet.glb', t)
    await settle()
    expect(forgotten).toEqual(['jet.glb'])
    expect(jet.gone.sort()).toEqual(['hull', 'paint', 'relief', 'rim', 'skin', 'tread', 'tyre', 'wheel'])
    expect(other.gone).toEqual([])
    const again = model('jet.glb', r, t)
    expect(again).not.toBe(first)
    await settle()
    expect(calls).toHaveLength(3) // parsed afresh
    release('never.glb', t) // one never asked for: nothing to let go of
    await settle()
    expect(other.gone).toEqual([])
  })

  it('lets a model go that is still being parsed, once it is', async () => {
    const { t, calls, settle } = tools()
    void model('jet.glb', renderer(), t)
    await settle()
    release('jet.glb', t)
    const jet = built()
    calls[0].resolve(jet.model)
    await settle()
    expect(jet.gone).toContain('hull')
    void model('bad.glb', renderer(), t).catch(() => {})
    await settle()
    release('bad.glb', t)
    calls[1].reject(new Error('bad glTF')) // and one that never parses is no unhandled failure
    await settle()
  })

  it('warms the models given in order, each when idle, on one hidden renderer released once the last is in', async () => {
    const hidden = renderer()
    let made = 0
    const { t, calls, idle, settle } = tools(() => {
      made++
      return hidden
    })
    const list = ['jet.glb', 'stores.glb', 'cockpit.glb']
    const over = warm(items(...list), t)
    expect(idle).toHaveLength(1) // the first parse waits for an idle moment
    expect(calls).toHaveLength(0)
    for (let i = 0; i < list.length; i++) {
      idle[i]()
      await settle()
      expect(calls).toHaveLength(i + 1)
      expect(calls[i].url).toBe(list[i])
      expect(calls[i].renderer).toBe(hidden)
      expect(hidden.lost).toBe(0) // the context lives until the last model is in
      calls[i].resolve(gltf(list[i]))
      await settle()
    }
    await over
    expect(made).toBe(1)
    expect(hidden.lost).toBe(1)
    expect(hidden.disposed).toBe(1)
    expect(idle).toHaveLength(list.length)
  })

  it('lets a consumer join the warm-up parse, and hands the warmed model to the flight later', async () => {
    const { t, calls, idle, settle } = tools()
    const over = warm(items('jet.glb', 'stores.glb'), t)
    idle[0]()
    await settle()
    const own = renderer()
    const joined = model('jet.glb', own, t) // the preview asks while the menu is parsing
    await settle()
    expect(calls).toHaveLength(1)
    calls[0].resolve(gltf('jet'))
    expect((await joined).scene.name).toBe('jet')
    await settle() // the warm-up moves on after its own then
    idle[1]()
    await settle()
    calls[1].resolve(gltf('stores'))
    await over
    expect((await model('stores.glb', own, t)).scene.name).toBe('stores')
    expect(calls).toHaveLength(2)
  })

  it('skips what is already stocked, and does nothing without WebGL', async () => {
    const { t, calls, idle, settle } = tools()
    const r = renderer()
    void model('jet.glb', r, t)
    await settle()
    calls[0].resolve(gltf('jet'))
    const over = warm(items('jet.glb', 'stores.glb'), t)
    idle[0]()
    await settle()
    expect(calls).toHaveLength(2)
    expect(calls[1].url).toBe('stores.glb')
    calls[1].resolve(gltf('stores'))
    await over
    await warm(items('jet.glb'), t) // nothing left to do
    expect(idle).toHaveLength(1)
    reset()
    const bare = tools(() => null)
    await bare.t.hidden() // no WebGL
    const none = warm(items('jet.glb'), bare.t)
    bare.idle[0]()
    await none
    expect(bare.calls).toHaveLength(0)
  })

  it('takes up another list in place of the one it is on, dropping what it has not begun, and warms again after it is over', async () => {
    const hidden: (Renderer & THREE.WebGLRenderer)[] = []
    const { t, calls, idle, settle } = tools(() => (hidden.push(renderer()), hidden[hidden.length - 1]))
    const over = warm(items('jet.glb', 'cockpit.glb', 'stores.glb'), t)
    idle[0]()
    await settle()
    expect(warm(items('other.glb', 'jet.glb'), t)).toBe(over) // the one under way goes on, with this list
    calls[0].resolve(gltf('jet'))
    await settle()
    idle[1]()
    await settle()
    expect(calls.map((c) => c.url)).toEqual(['jet.glb', 'other.glb'])
    expect(warm([], t)).toBe(over)
    calls[1].resolve(gltf('other'))
    await over
    expect(hidden).toHaveLength(1)
    expect(hidden[0].lost).toBe(1)
    void warm(items('last.glb'), t) // a later one is a warm-up of its own, on a renderer of its own
    idle[2]()
    await settle()
    expect(calls[2].url).toBe('last.glb')
    expect(hidden).toHaveLength(2)
  })

  it('asks for a warmed model as one nobody waits on, until somebody does, and lets its bytes go once it is parsed', async () => {
    const { t, calls, idle, fetched, begun, attended, spent, settle } = tools()
    void warm(items('jet.glb'), t)
    idle[0]()
    await settle()
    expect(begun).toEqual(['jet.glb'])
    expect(attended).toEqual([])
    const joined = model('jet.glb', renderer(), t)
    expect(attended).toEqual(['jet.glb'])
    expect(spent).toEqual([])
    calls[0].resolve(gltf('jet'))
    await joined
    expect(spent).toEqual(['jet.glb'])
    void model('own.glb', renderer(), t)
    await settle()
    expect(fetched).toEqual(['jet.glb', 'own.glb'])
    expect(begun).toEqual(['jet.glb']) // one asked for is waited on from the start
  })

  it('stocks a picture that comes by itself, warmed as any model, its image shared by each clone', async () => {
    const { t, calls, idle, fetched, spent, settle } = tools()
    void warm([{ url: 'lagoon.ktx2', picture: true }], t)
    idle[0]()
    await settle()
    const held = await picture('lagoon.ktx2', renderer(), t)
    expect([held, await picture('lagoon.ktx2', renderer(), t)]).toEqual([held, held])
    expect([fetched, spent, calls.length]).toEqual([['lagoon.ktx2'], ['lagoon.ktx2'], 0])
    const mine = held.clone()
    mine.wrapS = THREE.MirroredRepeatWrapping
    expect([mine.source === held.source, held.wrapS]).toEqual([true, THREE.ClampToEdgeWrapping])
    void warm([{ url: 'lagoon.ktx2', picture: true }], t)
    expect(idle).toHaveLength(1)
  })

  it('stocks ships apart, warmed as any model, and keeps none but those named', async () => {
    const { t, calls, vessels, idle, forgotten, settle } = tools()
    void warm([{ url: 'ford.glb', ship: true }, { url: 'jet.glb' }], t)
    idle[0]()
    await settle()
    expect(vessels).toHaveLength(1)
    expect(calls).toHaveLength(0)
    const gone: string[] = [], heard = <T extends { addEventListener: (type: 'dispose', heard: () => void) => void }>(name: string, one: T) => (one.addEventListener('dispose', () => gone.push(name)), one)
    const hull = new THREE.Mesh(heard('hull', new THREE.BufferGeometry()), new THREE.MeshStandardMaterial())
    const deck = heard('deck', new THREE.Texture())
    vessels[0].resolve({ scene: new THREE.Group().add(hull), maps: { deck: { base: deck, normal: null, surface: null, occluded: false } } })
    expect((await ship('ford.glb', renderer(), t)).maps.deck.base).toBe(deck)
    expect(vessels).toHaveLength(1)
    await settle()
    idle[1]()
    await settle()
    calls[0].resolve(gltf('jet'))
    keep(['ford.glb'], t)
    await settle()
    expect(gone).toEqual([])
    keep(['jet.glb'], t)
    await settle()
    expect(gone.sort()).toEqual(['deck', 'hull']) // her pictures are on no material of the stocked scene
    expect(forgotten).toEqual(['ford.glb'])
    void ship('ford.glb', renderer(), t)
    await settle()
    expect(vessels).toHaveLength(2)
  })

  it('keeps a failed warm-up parse from stopping the rest', async () => {
    const { t, calls, idle, settle } = tools()
    const over = warm(items('jet.glb', 'stores.glb'), t)
    idle[0]()
    await settle()
    calls[0].reject(new Error('bad glTF'))
    await settle()
    idle[1]()
    await settle()
    expect(calls).toHaveLength(2)
    expect(calls[1].url).toBe('stores.glb')
    calls[1].resolve(gltf('stores'))
    await over
  })
})

describe('the wiring', () => {
  const read = (path: string) =>
    readFileSync(fileURLToPath(new URL(path, import.meta.url)), 'utf8')
  const engine = read('./engine.ts')
  const preview = read('../components/LoadoutPreview.tsx')
  const studio = read('./studio.ts')
  const index = read('../routes/_game.tsx')
  const loader = read('./model.ts')

  it('is warmed by the menu with what the settings in hand need, planned again as they change, and left alone while a flight runs', () => {
    expect(index).toMatch(/if \(!settled \|\| flying\) return\n/)
    expect(index).toMatch(/const list = await needs\(JSON\.parse\(setting\)\)\n\s+if \(stale\) return\n\s+keep\(list\.map\(\(\{ url \}\) => url\)\)\n\s+preload\(list\.map\(\(\{ url \}\) => url\)\)\n\s+void warm\(list\.filter\(\(\{ raw \}\) => !raw\)\)/)
    expect(index).toMatch(/\}, \[setting, settled, flying\]\)/)
    expect(index).toMatch(/useAhead\(config, settled, started\)/)
  })

  it('is where the flight takes its jet, stores and missile from, cloning each', () => {
    expect(engine).toMatch(
      /const stocked=await model_stock\(e\.url, renderer\);/
    )
    expect(engine).toMatch(
      /proto\.add\(skins_copy\(stocked\.scene\)\);/
    )
    expect(engine).toMatch(
      /async function load_split\(url\)\{ return \(await model_stock\(url, renderer\)\)\.scene\.clone\(true\); \}/
    )
    expect(engine).not.toMatch(/loader\.parse\(clean, "",\n\t\t\tasync gltf=>/)
  })

  it('is where the setup pages take their models from, cloning before posing, with a loading line until the first picture', () => {
    // every model, the jets and the rounds, comes through the one fetch, and is copied
    expect(studio.match(/\bmodel\(url/g)).toHaveLength(1)
    expect(studio).toMatch(/model: \(url, renderer, ahead\) => model\(url, renderer, undefined, ahead\),/)
    expect(studio).toMatch(/airframes\[aircraft\] \?\?= dressed\(copy\(scene\) as THREE\.Group, drawn\)/)
    expect(studio).toMatch(/missiles\[kind\] \?\?= copy\(scene\) as THREE\.Group/)
    expect(preview).toMatch(/\{!settled && \(/)
    expect(preview).toMatch(/<Trans>Loading aircraft<\/Trans>/)
  })

  it('is warmed with the picture too: the menu holds the studio before it asks anything of it, and rehearses the aircraft the pages open on', () => {
    expect(index).toMatch(/import\('\.\.\/game\/studio'\)\.then\(\(\{ hold \}\) => \{\n\s+if \(!over\) letgo = hold\(\)/)
    expect(index.indexOf('letgo = hold()')).toBeLessThan(index.indexOf('const plan = async'))
    expect(index).toMatch(/Promise\.all\(\[import\('\.\.\/game\/studio'\), fetch_preview\(\)\]\)/)
    expect(index).toMatch(/await rehearse\(\[aircraft, \.\.\.\(task === 'joust' \? \[opponent\] : \[\]\)\]\.map\(\(kind\) => suited\(kind, weapons\)\), \(\) => stale\)/)
    expect(index).toMatch(/plan\(\)\.then\(\(\) => void picture\(\)\.catch\(failed\)\)/)
  })

  it('decodes textures with the anisotropy the flight always gave them', () => {
    expect(loader).toMatch(/texture\.anisotropy = anisotropy/)
    expect(loader).toMatch(/renderer\.capabilities\.getMaxAnisotropy\(\)/)
  })
})
