// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// An image sent to the graphics card a part at a time, for a flight under way to
// send a few megabytes of a model's a frame. three sends an image whole, all its
// sizes at once, some 22 MB for one 4096 pixels square: more than the browser
// has room for on the way, so the call waits until the graphics card's process
// has taken up everything it was sent before, and the game with it. So three
// makes the image's place there, and what it would have sent is kept back and
// sent here, in bands of its rows.

import * as THREE from 'three'

// PART is the most sent in one part, bytes.
export const PART = 2e6

// PATIENCE is how long a card that never says it has taken something up is waited for, ms.
const PATIENCE = 1000

type Fences = Pick<WebGL2RenderingContext, 'fenceSync' | 'getSyncParameter' | 'deleteSync' | 'SYNC_GPU_COMMANDS_COMPLETE' | 'SYNC_STATUS' | 'UNSIGNALED'>

interface Load {
  sync: WebGLSync | null // none once the card is lost
  size: number // bytes
  sent: number // when, ms
  taken: boolean
}

// Backlog is what has been sent to the graphics card and it has yet to take up.
// With too much of it on the way, the next thing sent holds the game until there
// is room; and so does anything asked of the card, until it has got to that.
export class Backlog {
  private list: Load[] = []

  constructor(
    private readonly card: () => Fences,
    private readonly now: () => number = () => performance.now()
  ) {}

  // add marks the end of what has been sent so far, so many bytes since the last
  // mark, and answers a question to ask each frame: has the card taken it up?
  add(size: number): () => boolean {
    const gl = this.card()
    const load: Load = { sync: gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0), size, sent: this.now(), taken: false }
    this.list.push(load)
    return () => {
      this.look()
      return load.taken
    }
  }

  // left is how much is still on its way, bytes.
  get left(): number {
    this.look()
    return this.list.reduce((sum, load) => sum + load.size, 0)
  }

  // look lets go of what the card has taken up, in the order it was sent.
  private look(): void {
    const gl = this.card()
    while (this.list.length) {
      const load = this.list[0]
      if (load.sync && gl.getSyncParameter(load.sync, gl.SYNC_STATUS) === gl.UNSIGNALED && this.now() - load.sent < PATIENCE) return
      if (load.sync) gl.deleteSync(load.sync)
      load.taken = true
      this.list.shift()
    }
  }
}

// what an image is sent in rows of four pixels as; another's rows are not known
const BLOCKS: number[] = [THREE.RGBA_BPTC_Format, THREE.RGBA_ASTC_4x4_Format, THREE.RGBA_ETC2_EAC_Format, THREE.RGB_ETC2_Format, THREE.RGBA_S3TC_DXT5_Format, THREE.RGB_S3TC_DXT1_Format]
const ROWS = 4

type Renderer = Pick<THREE.WebGLRenderer, 'getContext' | 'initTexture' | 'properties' | 'state'>

interface Part {
  size: number // bytes
  send: () => void
}

// The images still on their way, by what three keeps them in: textures that are
// copies of one another share that, and none may be drawn before it is all there.
const waiting = new WeakMap<WebGLTexture, Part[]>()

// upload sends an image, answering the bytes of each part as it goes. One there
// already takes none, and one another is sending is taken up where that has got to.
export function* upload(renderer: Renderer, texture: THREE.Texture): Generator<number, undefined> {
  const { size, parts: held } = hold(renderer, texture)
  const place = () => (renderer.properties.get(texture) as { __webglTexture?: WebGLTexture }).__webglTexture
  const made = place()
  if (size) yield size
  if (!made) return
  if (held.length) waiting.set(made, held)
  const parts = waiting.get(made) ?? []
  while (parts.length && place() === made) {
    const part = parts.shift()!
    part.send()
    yield part.size
  }
  if (!parts.length) waiting.delete(made)
}

// hold has three begin an image, and answers what it sent of it, and what was
// kept back in parts.
function hold(renderer: Renderer, texture: THREE.Texture): { size: number; parts: Part[] } {
  const gl = renderer.getContext() as WebGL2RenderingContext
  const parts: Part[] = []
  let size = 0
  const { compressedTexSubImage2D: compressed, texSubImage2D: plain } = gl
  const own = Object.prototype.hasOwnProperty
  const had = [own.call(gl, 'compressedTexSubImage2D'), own.call(gl, 'texSubImage2D')]
  const rows = BLOCKS.includes(texture.format) ? ROWS : 0
  const send = (call: () => void) => {
    renderer.state.bindTexture(gl.TEXTURE_2D, (renderer.properties.get(texture) as { __webglTexture: WebGLTexture }).__webglTexture)
    call()
    renderer.state.unbindTexture()
  }
  gl.compressedTexSubImage2D = ((...a: unknown[]) => {
    const [target, level, x, y, width, height, format, data] = a as [number, number, number, number, number, number, number, Uint8Array]
    if (target !== gl.TEXTURE_2D || !ArrayBuffer.isView(data)) {
      size += ArrayBuffer.isView(data) ? data.byteLength : 0
      return (compressed as (...a: unknown[]) => void).apply(gl, a)
    }
    const count = rows ? Math.ceil(height / rows) : 1, row = data.byteLength / count, most = Number.isInteger(row) ? Math.max(1, Math.floor(PART / row)) : count
    for (let from = 0; from < count; from += most) {
      const to = Math.min(count, from + most), band = data.subarray(from * row, to * row)
      const top = from * rows, tall = to === count ? height - top : (to - from) * rows
      parts.push({ size: band.byteLength, send: () => send(() => compressed.call(gl, target, level, x, y + top, width, tall, format, band)) })
    }
  }) as typeof gl.compressedTexSubImage2D
  gl.texSubImage2D = ((...a: unknown[]) => {
    const image = a[a.length - 1] as { byteLength?: number; width?: number; height?: number }
    size += image?.byteLength ?? (image?.width ?? 0) * (image?.height ?? 0) * 4
    return (plain as (...a: unknown[]) => void).apply(gl, a)
  }) as typeof gl.texSubImage2D
  try {
    renderer.initTexture(texture)
  } finally {
    if (had[0]) gl.compressedTexSubImage2D = compressed
    else delete (gl as Partial<WebGL2RenderingContext>).compressedTexSubImage2D
    if (had[1]) gl.texSubImage2D = plain
    else delete (gl as Partial<WebGL2RenderingContext>).texSubImage2D
  }
  return { size, parts: gathered(parts) }
}

// gathered puts the smaller sizes of an image together, up to a part's worth.
function gathered(parts: Part[]): Part[] {
  const out: Part[] = []
  for (const part of parts) {
    const last = out[out.length - 1]
    if (last && last.size + part.size <= PART) {
      const { send } = last
      last.size += part.size
      last.send = () => {
        send()
        part.send()
      }
    } else out.push({ ...part })
  }
  return out
}
