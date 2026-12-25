// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The parsed-model library: the models every match draws, parsed once for the
// session and shared. The menu warms it in the background as the downloads
// land, the loadout preview and the flight take their prototypes from it, and
// every consumer clones what it takes - a stocked scene is never posed,
// dressed or re-textured in place. A parse needs a renderer only to pick the
// compressed-texture format this GPU decodes, so the warm-up borrows a hidden
// one and hands its context back when the last model is in; the textures
// upload lazily to whichever canvas draws them.
import * as THREE from 'three'
import type { GLTF } from 'three/examples/jsm/loaders/GLTFLoader.js'
import amraam_model_url from '../assets/aim120c.glb?url'
import fa18c_model_url from '../assets/fa18c.glb?url'
import fa18c_cockpit_url from '../assets/fa18c-cockpit.glb?url'
import aim9m_model_url from '../assets/aim9m.glb?url'
import { STANDARD } from './airframes'
import { load } from './model'
import { asset, forget } from './preload'

// Tools are the library's dependencies, injectable so the cache can be tested
// without a download, a GLTF parse or a GPU.
export interface Tools {
  fetch: (url: string) => Promise<ArrayBuffer>
  forget: (url: string) => void // lets go of a fetched model's bytes
  parse: (bytes: ArrayBuffer, renderer: THREE.WebGLRenderer) => Promise<GLTF>
  hidden: () => THREE.WebGLRenderer | null // a renderer for the warm-up's format detection; null where WebGL is missing
  idle: (work: () => void) => void // when the browser has a moment
}

function offscreen(): THREE.WebGLRenderer | null {
  try {
    return new THREE.WebGLRenderer({ antialias: false, alpha: true })
  } catch {
    return null // no WebGL 2 (#55): the consumers parse on their own renderers, which will fail the same way and say so
  }
}

function later(work: () => void): void {
  const w = window as unknown as {
    requestIdleCallback?: (
      work: () => void,
      options?: { timeout: number }
    ) => void
  }
  if (w.requestIdleCallback) w.requestIdleCallback(work, { timeout: 2000 })
  else setTimeout(work, 200)
}

const TOOLS: Tools = {
  fetch: asset,
  forget,
  parse: load,
  hidden: offscreen,
  idle: later,
}

const stock = new Map<string, Promise<GLTF>>()
let warmed = false

// model returns a URL's parsed model, parsing it once: a second asker joins
// the parse in flight, a later one gets the result. A failed parse is dropped
// so the next ask tries again, the way preload drops a failed download.
export function model(
  url: string,
  renderer: THREE.WebGLRenderer,
  tools: Tools = TOOLS
): Promise<GLTF> {
  const held = stock.get(url)
  if (held) return held
  const parsing = (async () => tools.parse(await tools.fetch(url), renderer))()
  stock.set(url, parsing)
  parsing.catch(() => {
    if (stock.get(url) === parsing) stock.delete(url)
  })
  return parsing
}

// release lets a model go that nothing draws any more (#374): its bytes, its
// parsed scene and the graphics card's copies of its geometry and images. The
// next ask downloads and parses it afresh. The clones made of it share all of
// those, so they leave the scene first; one still drawn would only upload them
// again.
export function release(url: string, tools: Tools = TOOLS): void {
  const held = stock.get(url)
  stock.delete(url)
  tools.forget(url)
  held?.then(
    ({ scene }) => scene.traverse(unload),
    () => {}
  )
}

function unload(node: THREE.Object3D): void {
  const { geometry, material } = node as THREE.Mesh
  geometry?.dispose()
  for (const one of material ? [material].flat() : []) {
    for (const [name, value] of Object.entries(one)) {
      if (name !== 'envMap' && (value as THREE.Texture | null)?.isTexture) (value as THREE.Texture).dispose() // the surroundings are the scene's, not the model's
    }
    one.dispose()
  }
}

// wanted is the models a flight in an aircraft needs, in the order the menu
// parses them: the pilot's own aircraft and the missiles first, which the
// loadout preview draws, then the bandit's where one flies, and last the cockpit
// the pilot sits in, far the largest. An aircraft this build has no model of is
// drawn as the standard one, cockpit and all (engine.ts jet_kind); one with no
// cockpit is flown from its HUD.
export async function wanted(own: string, bandit?: string): Promise<string[]> {
  // the other aircraft's points files are left out of the menu's own chunk
  const rows = [own, bandit ?? STANDARD].every((kind) => kind === STANDARD) ? {} : (await import('./rows')).ROWS
  const exterior = (kind: string) => rows[kind]?.exterior.url ?? fa18c_model_url
  const row = rows[own]
  const cockpit = row ? (await row.cockpit?.())?.model : fa18c_cockpit_url
  return [...new Set([exterior(own), aim9m_model_url, amraam_model_url, ...(bandit ? [exterior(bandit)] : []), ...(cockpit ? [cockpit] : [])])]
}

// warm parses the listed models in order, each when the browser is idle, on
// one hidden renderer released once the last is in. Only a session's first call
// parses, as the menu mounts more than once: what an aircraft chosen later needs
// is parsed by whoever draws it. Resolves when the warm-up is over, a
// failed parse included - the consumer that needs that model asks again.
export function warm(urls: string[], tools: Tools = TOOLS): Promise<void> {
  if (warmed) return Promise.resolve()
  warmed = true
  return new Promise((done) => {
    let renderer: THREE.WebGLRenderer | null | undefined
    const pending = urls.filter((url) => !stock.has(url))
    const next = () => {
      const url = pending.shift()
      if (!url) {
        if (renderer) {
          renderer.forceContextLoss()
          renderer.dispose()
        }
        return done()
      }
      tools.idle(() => {
        if (renderer === undefined) renderer = tools.hidden()
        if (!renderer) return done()
        model(url, renderer, tools)
          .catch(() => {})
          .then(next)
      })
    }
    next()
  })
}

// reset empties the library and forgets the warm-up: for tests, which share
// the module across cases.
export function reset(): void {
  stock.clear()
  warmed = false
}
