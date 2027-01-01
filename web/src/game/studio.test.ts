// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import * as THREE from 'three'
import type { GLTF } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Tools } from './studio'

// no page: lib/web's theme provider reads the page's root element as it loads
vi.mock('@mochi/web/context/theme-provider.tsx', () => ({ ThemeProvider: () => null, useTheme: () => ({ theme: 'light', setTheme: () => {} }) }))

// The studio with a renderer that notes what it is asked, a box for every model,
// and a browser whose idle moments the test gives.
const JET = 'fa18c'
const VIEW = { azimuth: 0, elevation: -3 }
const RAILS = { 1: { fixture: 'rail', stores: ['9m'] }, 9: { fixture: 'rail', stores: ['9m'] } }
// AIR_STUDIO_MODULE runs a negative control's copy of it instead.
let studio: typeof import('./studio')
beforeEach(async () => {
  vi.resetModules()
  studio = (await import(/* @vite-ignore */ process.env.AIR_STUDIO_MODULE ?? './studio')) as typeof import('./studio')
}, 60_000) // it reads every aircraft's points, slow the first time
const letters: (() => void)[] = []
const hold = () => {
  const letgo = studio.hold()
  letters.push(letgo)
  return letgo
}
afterEach(() => letters.splice(0).forEach((letgo) => letgo()))

function bench() {
  const log: string[] = []
  const lost: (() => void)[] = []
  const idle: (() => void)[] = []
  const compiled: (() => void)[] = []
  const renderer = () => {
    const element = { width: 0, height: 0, addEventListener: (_: string, take: () => void) => lost.push(take) }
    log.push('made')
    return {
      domElement: element,
      setPixelRatio: () => {},
      setSize: (width: number, height: number) => Object.assign(element, { width, height }),
      compileAsync: () => {
        log.push('compile')
        return new Promise<void>((resolve) => compiled.push(resolve))
      },
      initTexture: () => log.push('texture'),
      render: (scene: THREE.Scene) => {
        const jet = scene.children.find((c) => c instanceof THREE.Group)!.children[0]
        log.push(`render ${element.width}x${element.height} ${((jet.userData.rounds as unknown[] | undefined) ?? []).length}`)
      },
      forceContextLoss: () => log.push('lost'),
      dispose: () => log.push('disposed'),
    } as unknown as THREE.WebGLRenderer
  }
  const asked: { url: string; ahead: boolean }[] = []
  let broken = false
  const model = async (url: string, _: THREE.WebGLRenderer, ahead: boolean) => {
    asked.push({ url, ahead })
    if (broken) throw new Error('offline')
    const scene = new THREE.Group()
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(17, 4, 11), new THREE.MeshStandardMaterial({ map: new THREE.Texture(), normalMap: new THREE.Texture() }))
    scene.add(mesh)
    for (const name of ['rail_1', 'rail_9']) scene.add(Object.assign(new THREE.Group(), { name }))
    return { scene } as unknown as GLTF
  }
  const tools: Tools = { renderer, model, idle: (work) => idle.push(work) }
  return { log, lost, idle, compiled, asked, tools, fail: (now: boolean) => (broken = now) }
}
const settle = async () => {
  for (let k = 0; k < 5; k++) await new Promise((resolve) => setTimeout(resolve, 2))
}
// page is a page's own canvas, which notes what is drawn on it.
function page(width = 580, height = 200) {
  const drawn: string[] = []
  const canvas = { width, height, getContext: () => ({ clearRect: () => drawn.push('clear'), drawImage: (from: HTMLCanvasElement) => drawn.push(`${from.width}x${from.height}`) }) }
  return { canvas: canvas as unknown as HTMLCanvasElement, drawn }
}
async function stood(b: ReturnType<typeof bench>) {
  const raised = studio.raise(JET, false, b.tools)
  await settle()
  b.compiled.forEach((done) => done())
  expect(await raised).toBe(true)
}

describe('the studio', () => {
  it('draws a page that opens at once, with nothing left to compile or send, once the menu has rehearsed it', async () => {
    const b = bench()
    hold()
    const over = studio.rehearse([JET, JET], () => false, b.tools)
    for (let k = 0; k < 20; k++) {
      await settle()
      b.idle.splice(0).forEach((work) => work())
      b.compiled.forEach((done) => done())
    }
    await over
    expect(b.asked.length).toBeGreaterThan(1)
    expect(b.asked.every(({ ahead }) => ahead)).toBe(true)
    expect(b.log.slice(0, 2)).toEqual(['made', 'compile'])
    expect(b.log.filter((e) => e === 'texture').length).toBeGreaterThan(1)
    expect(b.log[b.log.length - 1]).toMatch(/^render 29x10 /) // its shapes sent too
    const before = b.log.length
    expect(studio.ready(JET)).toBe(true)
    const { canvas, drawn } = page()
    studio.draw(canvas, JET, RAILS, VIEW)
    expect(drawn).toEqual(['clear', '580x200'])
    expect(b.log.slice(before)).toEqual(['render 580x200 2'])
  })

  it('takes a step of the rehearsal only when the browser has a moment, and all the rest at once when a page asks for it', async () => {
    const b = bench()
    hold()
    void studio.rehearse([JET], () => false, b.tools)
    await settle()
    expect(b.asked).toEqual([])
    b.idle.splice(0).forEach((work) => work())
    await settle()
    const begun = b.asked.length
    expect(begun).toBeGreaterThan(1)
    expect(b.log).toEqual(['made']) // the models are in, and it waits again
    const raised = studio.raise(JET, false, b.tools)
    expect(b.asked.slice(begun).every(({ ahead }) => !ahead)).toBe(true) // what is still coming is waited on now
    expect(b.asked.length).toBe(2 * begun)
    b.idle.splice(0).forEach((work) => work()) // the moment it was already waiting for
    await settle()
    b.compiled.forEach((done) => done())
    expect(await raised).toBe(true)
    expect(b.idle).toEqual([])
    expect(b.log.filter((e) => e === 'compile')).toHaveLength(1) // the same work, not another
  })

  it('has one renderer behind every picture, two of one aircraft each in its own loadout', async () => {
    const b = bench()
    hold()
    hold()
    await stood(b)
    await stood(b)
    const [one, two] = [page(), page(340, 118)]
    const before = b.log.length
    studio.draw(one.canvas, JET, RAILS, VIEW)
    studio.draw(two.canvas, JET, {}, VIEW)
    studio.draw(one.canvas, JET, RAILS, VIEW)
    expect(b.log.slice(before)).toEqual(['render 580x200 2', 'render 340x118 0', 'render 580x200 2'])
    expect(b.log.filter((e) => e === 'made')).toHaveLength(1)
  })

  it('hands the renderer back as the last holder lets go, and not before, and sets one up again for the next', async () => {
    const b = bench()
    const [menu, picture] = [hold(), hold()]
    await stood(b)
    menu()
    menu() // a second time says nothing more
    expect(b.log).not.toContain('lost')
    picture()
    await settle()
    expect(b.log.slice(-2)).toEqual(['lost', 'disposed'])
    expect(studio.ready(JET)).toBe(false)
    expect(await studio.raise(JET, false, b.tools)).toBe(false) // nobody holds it: a flight runs
    expect(b.log.filter((e) => e === 'made')).toHaveLength(1)
    hold()
    await stood(b)
    expect(b.log.filter((e) => e === 'made')).toHaveLength(2)
  })

  it('stops a rehearsal a flight overtakes, and disposes of the renderer only once it has finished compiling', async () => {
    const b = bench()
    const menu = hold()
    const over = studio.rehearse([JET], () => true, b.tools)
    await over
    expect(b.log).toEqual([])
    const raised = studio.raise(JET, false, b.tools)
    await settle()
    expect(b.log).toEqual(['made', 'compile'])
    menu()
    await settle()
    expect(b.log).toEqual(['made', 'compile', 'lost'])
    b.compiled.forEach((done) => done())
    expect(await raised).toBe(false)
    await settle()
    expect(b.log).toEqual(['made', 'compile', 'lost', 'disposed'])
  })

  it('sets itself up again after the browser takes its context away', async () => {
    const b = bench()
    hold()
    await stood(b)
    b.lost[0]()
    expect(studio.ready(JET)).toBe(false)
    const { canvas, drawn } = page()
    studio.draw(canvas, JET, RAILS, VIEW)
    expect(drawn).toEqual([]) // the picture that is there stays
    b.compiled.length = 0
    await stood(b)
    studio.draw(canvas, JET, RAILS, VIEW)
    expect(drawn).toEqual(['clear', '580x200'])
  })

  it('asks again for an aircraft whose models did not arrive, and says there is none without WebGL', async () => {
    const b = bench()
    hold()
    b.fail(true)
    expect(await studio.raise(JET, false, b.tools)).toBe(false)
    b.fail(false)
    await stood(b)
    studio = (await (vi.resetModules(), import(/* @vite-ignore */ process.env.AIR_STUDIO_MODULE ?? './studio'))) as typeof import('./studio')
    hold()
    expect(await studio.raise(JET, false, { ...b.tools, renderer: () => null })).toBe(false)
  })
})
