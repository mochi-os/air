// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { Frame } from './merge'

// a renderer that keeps what three does of a target: its framebuffers, made the first time it is drawn into and let go with it
function kit() {
  const log: string[] = []
  let bound: THREE.WebGLRenderTarget | null = null, made = 0, kept = new Map<object, Record<string, unknown>>()
  const get = (o: object) => kept.get(o) ?? kept.set(o, {}).get(o)!
  const renderer = {
    getContext: () => ({ READ_FRAMEBUFFER: 'read', DRAW_FRAMEBUFFER: 'draw', COLOR_BUFFER_BIT: 'colour', NEAREST: 'nearest', blitFramebuffer: (...a: unknown[]) => log.push(`merge ${a.join(' ')}`) }),
    getRenderTarget: () => bound,
    setRenderTarget(t: THREE.WebGLRenderTarget | null) {
      bound = t
      if (!t || get(t).__webglFramebuffer) return
      Object.assign(get(t), { __webglFramebuffer: `whole ${++made}`, ...(t.samples > 0 ? { __webglMultisampledFramebuffer: `samples ${made}` } : {}) })
      t.addEventListener('dispose', () => kept.delete(t))
    },
    properties: { get, remove: (o: object) => kept.delete(o) },
    state: { bindFramebuffer: (where: string, what: unknown) => log.push(`${where} ${what}`) },
  }
  return { renderer: renderer as unknown as THREE.WebGLRenderer, log, get, lost: () => { kept = new Map() }, held: () => kept.size, bound: () => bound }
}

describe('a frame drawn at other than the screen\'s pixels', () => {
  it('is drawn into the framebuffer that holds its samples, by a target three has nothing to merge of', () => {
    const { renderer, get, bound } = kit(), canvas = new THREE.WebGLRenderTarget(1, 1)
    renderer.setRenderTarget(canvas)
    const frame = new Frame(renderer, 1200, 675, 4)
    expect([frame.picture.samples, frame.target.samples]).toEqual([4, 0])
    expect(get(frame.target).__webglFramebuffer).toBe(get(frame.picture).__webglMultisampledFramebuffer)
    expect(get(frame.target).__webglFramebuffer).toMatch(/^samples/)
    expect(bound()).toBe(canvas) // whatever was being drawn into still is
    for (const t of [frame.target, frame.picture]) expect([t.width, t.height, (t as unknown as { isXRRenderTarget: boolean }).isXRRenderTarget, t.texture.colorSpace, t.texture.internalFormat]).toEqual([1200, 675, true, THREE.SRGBColorSpace, 'RGBA8'])
  })

  it('merges its colour alone, and only when asked, leaving the samples to be drawn into', () => {
    const { renderer, log } = kit(), frame = new Frame(renderer, 1200, 675, 4)
    renderer.setRenderTarget(frame.target)
    expect(log).toEqual([])
    frame.merge()
    expect(log).toEqual(['read samples 1', 'draw whole 1', 'merge 0 0 1200 675 0 0 1200 675 colour nearest', 'read null', 'draw samples 1'])
    log.length = 0
    frame.merge({ x: 300, y: 20 }, { x: 700, y: 90 }) // no more than is asked for, each pixel where it was
    expect(log[2]).toBe('merge 300 20 700 90 300 20 700 90 colour nearest')
  })

  it('finds its samples again at a new size, and after the graphics card\'s memory is lost', () => {
    const { renderer, get, lost } = kit(), frame = new Frame(renderer, 1200, 675, 4)
    frame.size(1440, 810)
    expect([frame.target.width, frame.picture.height, get(frame.target).__webglFramebuffer]).toEqual([1440, 810, 'samples 2'])
    lost()
    frame.link()
    expect(get(frame.target).__webglFramebuffer).toBe('samples 3')
  })

  it('is one target alone on a canvas of single samples', () => {
    const { renderer, log } = kit(), frame = new Frame(renderer, 1200, 675, 0)
    expect(frame.target).toBe(frame.picture)
    frame.merge()
    expect(log).toEqual([])
  })

  it('keeps nothing once it is let go', () => {
    const { renderer, held } = kit(), frame = new Frame(renderer, 1200, 675, 4)
    expect(held()).toBe(2)
    frame.dispose()
    expect(held()).toBe(0)
  })
})
