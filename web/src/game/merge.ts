// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// A frame is a picture drawn at other than the screen's pixels, to be drawn up
// onto the canvas. Each of its pixels has several samples, as the canvas's do,
// which must be merged before it can be read. three merges a target's after
// every pass drawn into it, its depth's with its colour's, though only the last
// is read and its depth never: from the seat at a 4K screen's size, a third of
// what the frame cost the graphics card. So the passes draw into target, which
// three takes for one of single samples and never merges, but whose framebuffer
// is the one that holds the picture's samples; and merge is called for whoever
// reads the picture.

import * as THREE from 'three'

// what three keeps of a target on the graphics card
type Kept = { __webglFramebuffer?: WebGLFramebuffer; __webglMultisampledFramebuffer?: WebGLFramebuffer }
type Renderer = Pick<THREE.WebGLRenderer, 'getContext' | 'getRenderTarget' | 'setRenderTarget' | 'properties' | 'state'>

export class Frame {
  readonly picture: THREE.WebGLRenderTarget
  readonly target: THREE.WebGLRenderTarget
  private readonly renderer: Renderer

  constructor(renderer: Renderer, width: number, height: number, samples: number) {
    this.renderer = renderer
    this.picture = this.make(width, height, samples)
    this.target = samples > 0 ? this.make(width, height, 0) : this.picture
    this.link()
  }

  size(width: number, height: number): void {
    this.picture.setSize(width, height)
    if (this.target !== this.picture) this.target.setSize(width, height)
    this.link()
  }

  // link gives target the framebuffer that holds the samples, made anew at a
  // new size and after the browser takes the graphics card's memory back.
  link(): void {
    if (this.target === this.picture) return
    const kept = this.kept(this.picture)
    if (!kept.__webglMultisampledFramebuffer) {
      const was = this.renderer.getRenderTarget()
      this.renderer.setRenderTarget(this.picture)
      this.renderer.setRenderTarget(was)
    }
    this.kept(this.target).__webglFramebuffer = kept.__webglMultisampledFramebuffer
  }

  // merge brings the picture up to what has been drawn into target: all of it, or the pixels from low to high alone.
  merge(low = { x: 0, y: 0 }, high: { x: number; y: number } = { x: this.picture.width, y: this.picture.height }): void {
    if (this.target === this.picture) return
    this.link()
    const gl = this.renderer.getContext() as WebGL2RenderingContext
    const { state } = this.renderer
    const { __webglFramebuffer: merged = null, __webglMultisampledFramebuffer: samples = null } = this.kept(this.picture)
    state.bindFramebuffer(gl.READ_FRAMEBUFFER, samples)
    state.bindFramebuffer(gl.DRAW_FRAMEBUFFER, merged)
    gl.blitFramebuffer(low.x, low.y, high.x, high.y, low.x, low.y, high.x, high.y, gl.COLOR_BUFFER_BIT, gl.NEAREST)
    state.bindFramebuffer(gl.READ_FRAMEBUFFER, null)
    state.bindFramebuffer(gl.DRAW_FRAMEBUFFER, samples)
  }

  dispose(): void {
    this.picture.dispose()
    if (this.target !== this.picture) (this.renderer.properties as { remove(o: object): void }).remove(this.target)
  }

  private kept(target: THREE.WebGLRenderTarget): Kept {
    return (this.renderer.properties as { get(o: object): Kept }).get(target)
  }

  // the screen to three (isXRRenderTarget), so that every material tone maps and
  // encodes into it as into the canvas, and keeps the bytes the canvas would
  // (RGBA8, no sRGB storage to decode them again)
  private make(width: number, height: number, samples: number): THREE.WebGLRenderTarget {
    const target = new THREE.WebGLRenderTarget(width, height, { samples })
    ;(target as THREE.WebGLRenderTarget & { isXRRenderTarget: boolean }).isXRRenderTarget = true
    target.texture.colorSpace = THREE.SRGBColorSpace
    target.texture.internalFormat = 'RGBA8'
    return target
  }
}
