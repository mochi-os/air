// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The parsed-model library: the models every match draws, parsed once for the
// session and shared. The menu warms it in the background with what its
// settings call for (needs.ts), the loadout preview and the flight take their
// prototypes from it, and every consumer clones what it takes - a stocked scene
// is never posed, dressed or re-textured in place. A parse needs a renderer only
// to pick the compressed-texture format this GPU decodes, so the warm-up borrows
// a hidden one and hands its context back when the last model is in; the
// textures upload lazily to whichever canvas draws them. A ship is stocked too,
// but only while the settings call for her or a flight draws her: she is several
// times the size of anything else.
import * as THREE from 'three'
import type { GLTF } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { load, picture as pictured, vessel, type Vessel } from './model'
import { asset, attend, begin, forget, spend } from './preload'

// Tools are the library's dependencies, injectable so the cache can be tested
// without a download, a GLTF parse or a GPU.
export interface Tools {
  fetch: (url: string) => Promise<ArrayBuffer>
  begin: (url: string) => Promise<ArrayBuffer> // fetch, for the warm-up, which nobody waits on
  attend: (url: string) => void // says that somebody now waits on one the warm-up began
  spend: (url: string) => void // lets go of a parsed model's bytes
  forget: (url: string) => void // forgets a model's download altogether
  parse: (bytes: ArrayBuffer, renderer: THREE.WebGLRenderer) => Promise<GLTF>
  vessel: (bytes: ArrayBuffer, renderer: THREE.WebGLRenderer) => Promise<Vessel>
  picture: (bytes: ArrayBuffer, renderer: THREE.WebGLRenderer) => Promise<THREE.Texture>
  hidden: () => THREE.WebGLRenderer | null // a renderer for the warm-up's format detection; null where WebGL is missing
  idle: (work: () => void) => void // when the browser has a moment
}

// offscreen is a renderer that draws nothing anybody sees; null where WebGL is missing.
export function offscreen(): THREE.WebGLRenderer | null {
  try {
    return new THREE.WebGLRenderer({ antialias: false, alpha: true })
  } catch {
    return null // no WebGL 2 (#55): the consumers parse on their own renderers, which will fail the same way and say so
  }
}

// later has a piece of work done when the browser has a moment.
export function later(work: () => void): void {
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
  begin,
  attend,
  spend,
  forget,
  parse: load,
  vessel,
  picture: pictured,
  hidden: offscreen,
  idle: later,
}

// Item is what to warm: a model, a ship's or any other, or a picture.
export interface Item {
  url: string
  ship?: boolean
  picture?: boolean
}

type Shelf<T> = Map<string, Promise<T>>
const stock: Shelf<GLTF> = new Map()
const ships: Shelf<Vessel> = new Map()
const pictures: Shelf<THREE.Texture> = new Map()
let list: Item[] = [] // what is still to be warmed, the first needed first
let warming: Promise<void> | null = null

// taken returns a URL's parsed model off its shelf, parsing it once: a second
// asker joins the parse in flight, a later one gets the result. A failed parse
// is dropped so the next ask tries again, the way preload drops a failed
// download.
function taken<T>(shelf: Shelf<T>, url: string, parse: (bytes: ArrayBuffer) => Promise<T>, tools: Tools, ahead: boolean): Promise<T> {
  const held = shelf.get(url)
  if (held) {
    if (!ahead) tools.attend(url)
    return held
  }
  const parsing = (async () => {
    const parsed = await parse(await (ahead ? tools.begin(url) : tools.fetch(url)))
    tools.spend(url)
    return parsed
  })()
  shelf.set(url, parsing)
  parsing.catch(() => {
    if (shelf.get(url) === parsing) shelf.delete(url)
  })
  return parsing
}

export function model(url: string, renderer: THREE.WebGLRenderer, tools: Tools = TOOLS, ahead = false): Promise<GLTF> {
  return taken(stock, url, (bytes) => tools.parse(bytes, renderer), tools, ahead)
}

// ship is model for a ship drawn in full.
export function ship(url: string, renderer: THREE.WebGLRenderer, tools: Tools = TOOLS, ahead = false): Promise<Vessel> {
  return taken(ships, url, (bytes) => tools.vessel(bytes, renderer), tools, ahead)
}

// picture is model for a picture that comes by itself, the map's or the fire's.
// Whoever draws it takes a clone, which shares its image and has settings of its
// own.
export function picture(url: string, renderer: THREE.WebGLRenderer, tools: Tools = TOOLS, ahead = false): Promise<THREE.Texture> {
  return taken(pictures, url, (bytes) => tools.picture(bytes, renderer), tools, ahead)
}

// release lets a model go that nothing draws any more (#374): its bytes, its
// parsed scene and the graphics card's copies of its geometry and images. The
// next ask downloads and parses it afresh. The clones made of it share all of
// those, so they leave the scene first; one still drawn would only upload them
// again.
export function release(url: string, tools: Tools = TOOLS): void {
  const held = stock.get(url)
  const vessel = ships.get(url)
  stock.delete(url)
  ships.delete(url)
  tools.forget(url)
  held?.then(
    ({ scene }) => scene.traverse(unload),
    () => {}
  )
  vessel?.then(
    ({ scene, maps }) => {
      scene.traverse(unload)
      for (const { base, normal, surface } of Object.values(maps)) for (const one of [base, normal, surface]) one?.dispose()
    },
    () => {}
  )
}

// keep lets every ship go but those named: no flight is drawing one.
export function keep(urls: string[], tools: Tools = TOOLS): void {
  for (const url of [...ships.keys()]) if (!urls.includes(url)) release(url, tools)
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

// warm parses the listed models in order, each when the browser is idle, on
// one hidden renderer released once the last is in, in place of those listed
// before: of those, any not yet begun is dropped. Resolves when the warm-up is
// over, a failed parse included - the consumer that needs that model asks again.
export function warm(items: Item[], tools: Tools = TOOLS): Promise<void> {
  list = [...items]
  return (warming ??= warmed(tools).finally(() => {
    warming = null
  }))
}

async function warmed(tools: Tools): Promise<void> {
  let renderer: THREE.WebGLRenderer | null = null
  const next = () => {
    while (list.length && (list[0].ship ? ships : list[0].picture ? pictures : stock).has(list[0].url)) list.shift()
    return list.length > 0
  }
  while (next()) {
    await new Promise<void>((resolve) => tools.idle(resolve))
    if (!next()) break // another list came meanwhile
    renderer ??= tools.hidden()
    if (!renderer) return
    const item = list.shift()!
    const take: (url: string, renderer: THREE.WebGLRenderer, tools: Tools, ahead: boolean) => Promise<unknown> = item.ship ? ship : item.picture ? picture : model
    await take(item.url, renderer, tools, true).catch(() => {})
  }
  renderer?.forceContextLoss()
  renderer?.dispose()
}

// reset empties the library and forgets the warm-up: for tests, which share
// the module across cases.
export function reset(): void {
  stock.clear()
  ships.clear()
  pictures.clear()
  list = []
  warming = null
}
