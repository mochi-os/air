// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import type { GLTF } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import amraam_model_url from '../assets/aim120c.glb?url'
import aim9m_model_url from '../assets/aim9m.glb?url'
import fa18c_cockpit_url from '../assets/fa18c-cockpit.glb?url'
import fa18c_model_url from '../assets/fa18c.glb?url'
import { model, release, reset, wanted, warm, type Tools } from './library'

// The aircraft beside the F/A-18C, as a build with some of their models holds
// them: a clone of the source has none.
const rows = vi.hoisted(() => ({ read: 0 }))
vi.mock('./rows', () => {
  const cockpit = (model: string) => async () => ({ model })
  return {
    get ROWS() {
      rows.read++
      return {
        f22: { exterior: { url: 'f22.glb' }, cockpit: cockpit('f22-cockpit.glb') },
        j20: { exterior: { url: 'j20.glb' }, cockpit: cockpit('j20-cockpit.glb') },
        j35: { exterior: { url: 'j35.glb' }, cockpit: async () => null }, // its cockpit is not built
        a10c: { exterior: { url: 'a10c.glb' } },
        rafale: null, // nor any model of this
      }
    },
  }
})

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
  const t: Tools = {
    fetch: async (url) => {
      fetched.push(url)
      return new ArrayBuffer(4)
    },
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
  return { t, calls, idle, fetched, forgotten, settle }
}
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
    const over = warm(list, t)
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
    const over = warm(['jet.glb', 'stores.glb'], t)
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

  it('skips what is already stocked, does nothing without WebGL, and runs once', async () => {
    const { t, calls, idle, settle } = tools()
    const r = renderer()
    void model('jet.glb', r, t)
    await settle()
    calls[0].resolve(gltf('jet'))
    const over = warm(['jet.glb', 'stores.glb'], t)
    idle[0]()
    await settle()
    expect(calls).toHaveLength(2)
    expect(calls[1].url).toBe('stores.glb')
    calls[1].resolve(gltf('stores'))
    await over
    await warm(['aim120c.glb'], t) // idempotent: no second warm-up this session
    expect(idle).toHaveLength(1)
    reset()
    const bare = tools(() => null)
    await bare.t.hidden() // no WebGL
    const none = warm(['jet.glb'], bare.t)
    bare.idle[0]()
    await none
    expect(bare.calls).toHaveLength(0)
  })

  it('keeps a failed warm-up parse from stopping the rest', async () => {
    const { t, calls, idle, settle } = tools()
    const over = warm(['jet.glb', 'stores.glb'], t)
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

describe('what the menu fetches ahead for an aircraft', () => {
  const stores = [aim9m_model_url, amraam_model_url]

  it('is its own model and cockpit, the cockpit last, and never the F/A-18C\'s for another', async () => {
    expect(await wanted('f22')).toEqual(['f22.glb', ...stores, 'f22-cockpit.glb'])
    expect(await wanted('fa18c')).toEqual([fa18c_model_url, ...stores, fa18c_cockpit_url])
  })

  it('takes in the bandit where one flies, but not its cockpit', async () => {
    expect(await wanted('f22', 'j20')).toEqual(['f22.glb', ...stores, 'j20.glb', 'f22-cockpit.glb'])
    expect(await wanted('f22', 'fa18c')).toEqual(['f22.glb', ...stores, fa18c_model_url, 'f22-cockpit.glb'])
    expect(await wanted('fa18c', 'j20')).toEqual([fa18c_model_url, ...stores, 'j20.glb', fa18c_cockpit_url])
    expect(await wanted('f22', 'f22')).toEqual(['f22.glb', ...stores, 'f22-cockpit.glb']) // two of a kind are one file
  })

  it('has no cockpit for an aircraft flown from its HUD, and the F/A-18C for one this build has no model of', async () => {
    expect(await wanted('j35')).toEqual(['j35.glb', ...stores])
    expect(await wanted('a10c')).toEqual(['a10c.glb', ...stores])
    expect(await wanted('rafale')).toEqual([fa18c_model_url, ...stores, fa18c_cockpit_url])
    expect(await wanted('unknown')).toEqual([fa18c_model_url, ...stores, fa18c_cockpit_url])
  })

  it('leaves the other aircraft\'s chunk alone while only the F/A-18C flies', async () => {
    rows.read = 0
    await wanted('fa18c')
    await wanted('fa18c', 'fa18c')
    expect(rows.read).toBe(0)
    await wanted('fa18c', 'f22')
    expect(rows.read).toBe(1)
  })
})

describe('the wiring', () => {
  const read = (path: string) =>
    readFileSync(fileURLToPath(new URL(path, import.meta.url)), 'utf8')
  const engine = read('./engine.ts')
  const preview = read('../components/LoadoutPreview.tsx')
  const index = read('../routes/_game.tsx')
  const loader = read('./model.ts')

  it('is warmed by the menu once the settings name the aircraft, after its downloads start', () => {
    expect(index).toMatch(
      /if \(!settled\) return\n[\s\S]{0,60}?wanted\(own, bandit\)\.then\(\n\s+\(urls\) => \{\n\s+if \(stale\) return\n\s+preload\(urls\)\n\s+void warm\(urls\)/
    )
    expect(index).toMatch(/\}, \[own, bandit, settled\]\)/)
    expect(index.match(/\bwarm\(/g)).toHaveLength(1)
  })

  it('is where the flight takes its jet, stores and missile from, cloning each', () => {
    expect(engine).toMatch(
      /const stocked=await model_stock\(e\.url, renderer\);/
    )
    expect(engine).toMatch(
      /proto\.add\(stocked\.scene\.clone\(true\)\);/
    )
    expect(engine).toMatch(
      /async function load_split\(url\)\{ return \(await model_stock\(url, renderer\)\)\.scene\.clone\(true\); \}/
    )
    expect(engine).not.toMatch(/loader\.parse\(clean, "",\n\t\t\tasync gltf=>/)
  })

  it('is where the loadout preview takes its models from, cloning before posing, with a loading line until the first render', () => {
    // every model, the jets and the rounds, comes through the one fetch, which
    // hands on a copy
    expect(preview.match(/\bmodel\(/g)).toHaveLength(1)
    expect(preview).toMatch(
      /\(loading\[url\] \?\?= model\(url, renderer\)\.then\(\n\s+\(gltf\) => keep\(copy\(gltf\.scene\) as THREE\.Group\),/
    )
    expect(preview).toMatch(
      /fetched\(drawn\.url, renderer, \(scene\) => void \(airframes\[aircraft\] = dressed\(scene, drawn\)\)\)/
    )
    expect(preview).toMatch(
      /fetched\(ROUNDS\[kind\]!, renderer, \(scene\) => void \(missiles\[kind\] = scene\)\)/
    )
    expect(preview).toMatch(/\{!ready && \(/)
    expect(preview).toMatch(/<Trans>Loading aircraft<\/Trans>/)
    expect(preview).toMatch(
      /settled = true\n\s+flushSync\(\(\) => setReady\(true\)\)/
    )
  })

  it('decodes textures with the anisotropy the flight always gave them', () => {
    expect(loader).toMatch(/texture\.anisotropy = anisotropy/)
    expect(loader).toMatch(/renderer\.capabilities\.getMaxAnisotropy\(\)/)
  })
})
