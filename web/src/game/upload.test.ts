// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { Backlog, PART, upload } from './upload'

// A graphics card that keeps every byte of an image it is sent, by its size and
// row, and a three that sends an image whole, as WebGLTextures does.
function card() {
  const levels = new Map<object, Uint8Array[]>()
  const calls: { method: string; bytes: number; level?: number; y?: number; height?: number; bound: object | null }[] = []
  const kept = new Map<object, { __webglTexture?: object }>()
  const sources = new Map<object, object>()
  let bound: object | null = null
  const gl = Object.create({
    TEXTURE_2D: 3553,
    compressedTexSubImage2D(_target: number, level: number, x: number, y: number, width: number, height: number, _format: number, data: Uint8Array) {
      calls.push({ method: 'compressed', bytes: data.byteLength, level, y, height, bound })
      const whole = levels.get(bound!)![level], across = Math.ceil(width / 4) * 16
      if (y % 4 || x || (y / 4) * across + data.byteLength > whole.byteLength) throw new Error('INVALID_OPERATION')
      whole.set(data, (y / 4) * across)
    },
    texSubImage2D(...a: unknown[]) {
      const image = a[a.length - 1] as { width: number; height: number }
      calls.push({ method: 'plain', bytes: image.width * image.height * 4, bound })
    },
  }) as Record<string, (...a: unknown[]) => void> & { TEXTURE_2D: number }
  const properties = { get: (t: object) => kept.get(t) ?? kept.set(t, {}).get(t)! }
  const state = { bindTexture: (_type: number, t: object) => { bound = t }, unbindTexture: () => { bound = null } }
  const renderer = {
    getContext: () => gl,
    properties,
    state,
    initTexture(t: THREE.CompressedTexture) {
      if (properties.get(t).__webglTexture) return
      const shared = sources.get(t.source)
      if (shared) { properties.get(t).__webglTexture = shared; return } // a copy of one that is there
      const made = {}
      sources.set(t.source, made)
      properties.get(t).__webglTexture = made
      state.bindTexture(gl.TEXTURE_2D, made)
      if (t.mipmaps?.length) {
        levels.set(made, t.mipmaps.map((m) => new Uint8Array(data(m).byteLength)))
        t.mipmaps.forEach((m, i) => gl.compressedTexSubImage2D(gl.TEXTURE_2D, i, 0, 0, m.width, m.height, 1, data(m)))
      } else gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, 1, 2, t.image)
      state.unbindTexture()
    },
  }
  return { renderer: renderer as never, calls, levels, kept, gl, bound: () => bound, made: (t: object) => kept.get(t)!.__webglTexture! }
}

const data = (m: unknown) => (m as { data: Uint8Array }).data

// An image square to so many pixels in every size down to one, each byte of it its own.
function image(side: number, format: THREE.CompressedPixelFormat = THREE.RGBA_BPTC_Format) {
  const mipmaps: { data: Uint8Array; width: number; height: number }[] = []
  for (let size = side, seed = 1; size >= 1; size = Math.floor(size / 2), seed += 7) {
    const bytes = new Uint8Array(Math.ceil(size / 4) ** 2 * 16)
    for (let i = 0; i < bytes.length; i++) bytes[i] = (i * 31 + (i >> 8) + seed) & 255
    mipmaps.push({ data: bytes, width: size, height: size })
  }
  return new THREE.CompressedTexture(mipmaps as never, side, side, format)
}

describe('an image on its way to the graphics card', () => {
  it('goes a part at a time, none above the most, and is all there in the end', () => {
    const c = card(), t = image(4096)
    const sizes: number[] = []
    for (const size of upload(c.renderer, t)) {
      expect(c.calls.reduce((sum, call) => sum + call.bytes, 0)).toBe(sizes.reduce((a, b) => a + b, 0) + size) // no more has gone than it says
      sizes.push(size)
    }
    expect(Math.max(...sizes)).toBeLessThanOrEqual(PART)
    expect(sizes.length).toBeLessThan(16) // the small sizes go together, not one a part
    expect(sizes.reduce((a, b) => a + b, 0)).toBe(t.mipmaps.reduce((sum, m) => sum + data(m).byteLength, 0))
    expect(c.calls.every((call) => call.bound === c.made(t))).toBe(true)
    t.mipmaps.forEach((m, i) => expect(Buffer.compare(c.levels.get(c.made(t))![i], data(m)), `size ${i}`).toBe(0))
    expect(c.bound()).toBeNull()
  })

  it('goes in one part where it is small, and in none where it is there already', () => {
    const c = card(), t = image(256)
    expect([...upload(c.renderer, t)]).toHaveLength(1)
    expect([...upload(c.renderer, t)]).toEqual([])
  })

  it('leaves the graphics card\'s own calls as they were, though three fails', () => {
    const c = card(), was = c.gl.compressedTexSubImage2D
    ;[...upload(c.renderer, image(64))]
    expect([Object.keys(c.gl), c.gl.compressedTexSubImage2D === was]).toEqual([[], true])
    const broken = { ...(c.renderer as object), initTexture: () => { throw new Error('lost') } } as never
    expect(() => [...upload(broken, image(64))]).toThrow('lost')
    expect(Object.keys(c.gl)).toEqual([])
  })

  // Two jets of a type may be readied at once, each with textures that are copies of the same ones: neither may be
  // shown before the images are all there.
  it('is sent once for two that ask for it, or for copies of it, and is there for both', () => {
    const c = card(), t = image(4096), copy = t.clone()
    const one = upload(c.renderer, t)
    one.next()
    one.next()
    const rest = [...upload(c.renderer, copy)]
    expect(rest.length).toBeGreaterThan(5)
    expect([...one]).toEqual([])
    t.mipmaps.forEach((m, i) => expect(Buffer.compare(c.levels.get(c.made(t))![i], data(m)), `size ${i}`).toBe(0))
    expect(c.calls.reduce((sum, call) => sum + call.bytes, 0)).toBe(t.mipmaps.reduce((sum, m) => sum + data(m).byteLength, 0))
  })

  it('stops for one let go of on its way', () => {
    const c = card(), t = image(4096), going = upload(c.renderer, t)
    going.next()
    const sent = c.calls.length
    c.kept.delete(t)
    expect(going.next().done).toBe(true)
    expect(c.calls).toHaveLength(sent)
  })

  it('goes whole, saying how much it was, where its rows are not known or it is no more than a picture', () => {
    const c = card(), odd = image(4096, THREE.RGBA_PVRTC_4BPPV1_Format)
    const sizes = [...upload(c.renderer, odd)]
    expect(sizes[0]).toBe(4096 * 4096) // the largest size in one, for it cannot be cut
    const picture = new THREE.Texture({ width: 512, height: 256 } as never)
    expect([...upload(c.renderer, picture)]).toEqual([512 * 256 * 4])
  })
})

describe('what is on its way to the graphics card', () => {
  // A card that answers for each mark only once it is told the mark is passed.
  const chip = () => {
    const passed = new Set<object>(), held = new Set<object>()
    const gl = {
      SYNC_GPU_COMMANDS_COMPLETE: 1, SYNC_STATUS: 2, UNSIGNALED: 3,
      fenceSync: () => { const mark = {}; held.add(mark); return mark as WebGLSync | null },
      getSyncParameter: (mark: object) => (passed.has(mark) ? 4 : 3),
      deleteSync: (mark: object) => { held.delete(mark) },
    }
    return { gl, held, pass: () => passed.add([...held].find((m) => !passed.has(m))!) }
  }

  it('is counted until the card has taken it up, in the order it went', () => {
    const c = chip(), backlog = new Backlog(() => c.gl as never, () => 0)
    const first = backlog.add(3), second = backlog.add(5)
    expect([backlog.left, first(), second()]).toEqual([8, false, false])
    c.pass()
    expect([first(), second(), backlog.left]).toEqual([true, false, 5])
    c.pass()
    expect([backlog.left, second(), c.held.size]).toEqual([0, true, 0]) // no mark left on the card
  })

  it('is not waited for for ever: a card that never answers, or is lost, holds nothing back', () => {
    let now = 0
    const c = chip(), backlog = new Backlog(() => c.gl as never, () => now)
    const never = backlog.add(3)
    now = 900
    expect([never(), backlog.left]).toEqual([false, 3])
    now = 1100
    expect([never(), backlog.left, c.held.size]).toEqual([true, 0, 0])
    c.gl.fenceSync = () => null
    const lost = backlog.add(4)
    expect([lost(), backlog.left]).toEqual([true, 0])
  })
})
