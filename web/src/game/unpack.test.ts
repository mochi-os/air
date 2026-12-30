// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { afterAll, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js'
import { reset, unpacking } from './unpack'

// The worker is stood in for by a class that runs the worker's own module here,
// and answers when told to (run).
interface Sent { number: number; source: Uint8Array }
interface Made {
  onmessage: ((event: { data: object }) => void) | null
  onerror: ((event: object) => void) | null
  sent: Sent[]
  ended: boolean
}
const line = vi.hoisted(() => ({ made: [] as Made[], refuse: false }))
vi.mock('./unpacker.ts?worker&inline', () => ({
  default: class {
    onmessage = null
    onerror = null
    sent: Sent[] = []
    ended = false
    constructor() {
      if (line.refuse) throw new Error('refused')
      line.made.push(this)
    }
    postMessage(data: Sent, transfer: ArrayBuffer[]) {
      this.sent.push(structuredClone(data, { transfer }))
    }
    terminate() {
      this.ended = true
    }
  },
}))

const scope = globalThis as unknown as { Worker?: unknown; postMessage?: unknown; onmessage?: (event: object) => void }
const settled = () => new Promise((done) => setTimeout(done, 5))
const last = () => line.made[line.made.length - 1]
const run = () => { for (const data of last().sent.splice(0)) scope.onmessage!({ data }) }

const COUNT = 64, SIZE = 12
const shape = (seed: number) => Uint8Array.from({ length: COUNT * SIZE }, (_, i) => ((i * seed) % 12) + (i >> 6))
// those of 3 and 5, as meshoptimizer's encodeVertexBuffer packs them
const PACKED = [
  'oFUACAIAgAgCAIAIAgCACAIAVQAIAgCACAIAgAgCAIAIAgBVAAgCAIAIAgCACAIAgAgCAFUACAIAgAgCAIAIAgCACAIAVQAgAgCAIAIAgCACAIAgAgBVACACAIAgAgCAIAIAgCACAFUAIAIAgCACAIAgAgCAIAIAVQAgAgCAIAIAgCACAIAgAgBVACAIAIAgCACAIAgAgCAIAFUAIAgAgCAIAIAgCACAIAgAVQAgCACAIAgAgCAIAIAgCABVACAIAIAgCACAIAgAgCAIAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAMGCQADBgkAAwYJ',
  'oFUACAIAgAgCAIAIAgCACAIAVQAIAgCACAIAgAgCAIAIAgBVAAgCAIAIAgCACAIAgAgCAFUACAIAgAgCAIAIAgCACAIAVQAgAgCAIAIAgCACAIAgAgBVACACAIAgAgCAIAIAgCACAFUAIAIAgCACAIAgAgCAIAIAVQAgAgCAIAIAgCACAIAgAgBVACAIAIAgCACAIAgAgCAIAFUAIAgAgCAIAIAgCACAIAgAVQAgCACAIAgAgCAIAIAgCABVACAIAIAgCACAIAgAgCAIAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAUKAwgBBgsECQIH',
]
let file: Uint8Array // two packed shapes, in the middle of a larger file
let parts: Uint8Array[]
const ask = (k: number) => unpacking.decodeGltfBufferAsync(COUNT, SIZE, parts[k], 'ATTRIBUTES', 'NONE')

describe('a model\'s shapes', () => {
  beforeAll(async () => {
    await MeshoptDecoder.ready
    const packed = PACKED.map((text) => new Uint8Array(Buffer.from(text, 'base64')))
    file = new Uint8Array(100 + packed[0].length + packed[1].length)
    file.set(packed[0], 50)
    file.set(packed[1], 50 + packed[0].length)
    parts = [file.subarray(50, 50 + packed[0].length), file.subarray(50 + packed[0].length, 50 + packed[0].length + packed[1].length)]
    scope.postMessage = (data: object, transfer: ArrayBuffer[]) => { last().onmessage?.({ data: structuredClone(data, { transfer }) }) }
    await import('./unpacker')
  })
  beforeEach(() => {
    scope.Worker = class {}
    line.made.length = 0
    line.refuse = false
    reset()
  })
  afterAll(() => {
    delete scope.Worker
    delete scope.postMessage
    delete scope.onmessage
  })

  it('are unpacked in a worker, each as it was, and the worker let go when there are no more', async () => {
    const here = vi.spyOn(MeshoptDecoder, 'decodeGltfBuffer')
    const both = [ask(0), ask(1)]
    await settled()
    expect(line.made).toHaveLength(1)
    expect(here).not.toHaveBeenCalled()
    expect(last().sent.map((s) => s.source.buffer.byteLength)).toEqual(parts.map((p) => p.length)) // not the whole file with each
    expect(file.byteLength).toBeGreaterThan(0) // nor the file taken from the page
    expect(last().ended).toBe(false)
    run()
    expect(await Promise.all(both)).toEqual([shape(3), shape(5)])
    await settled()
    expect(last().ended).toBe(true)
    const again = ask(0)
    await settled()
    expect(line.made).toHaveLength(2)
    run()
    expect(await again).toEqual(shape(3))
    here.mockRestore()
  })

  it('are unpacked on the page where there is no worker, or it is refused or dies', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    delete scope.Worker
    expect(await ask(0)).toEqual(shape(3))
    expect(line.made).toHaveLength(0)
    scope.Worker = class {}
    line.refuse = true
    expect(await ask(1)).toEqual(shape(5))
    reset()
    line.refuse = false
    const left = [ask(0), ask(1)]
    await settled()
    last().onerror!({ message: 'died', preventDefault() {} })
    expect(await Promise.all(left)).toEqual([shape(3), shape(5)])
    expect(last().ended).toBe(true)
    expect(await ask(0)).toEqual(shape(3)) // and is not tried again
    expect(line.made).toHaveLength(1)
    warn.mockRestore()
  })

  it('that cannot be unpacked fail their model alone', async () => {
    const [good, bad] = [ask(0), unpacking.decodeGltfBufferAsync(COUNT, SIZE, new Uint8Array(40), 'ATTRIBUTES', 'NONE')]
    bad.catch(() => {})
    await settled()
    run()
    await expect(bad).rejects.toThrow(/Malformed/)
    expect(await good).toEqual(shape(3))
  })
})
