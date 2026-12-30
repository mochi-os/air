// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// A model's shapes unpacked in a worker (unpacker.ts), for GLTFLoader in the place
// of MeshoptDecoder: a ship's or an aircraft's took the page a tenth of a second
// and more at once, which held the game as she arrived. They are unpacked here
// where there is no worker, or it fails.
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js'

/** What of a file is packed: how many of how many bytes each, the bytes, and how. */
export interface Packed {
  count: number
  size: number
  source: Uint8Array
  mode: string
  filter?: string
}
interface Waiting extends Packed {
  resolve: (bytes: Uint8Array) => void
  reject: (error: unknown) => void
}

const waiting = new Map<number, Waiting>()
let worker: Promise<Worker> | null = null
let failed = false // it could not be started, or died: not tried again this visit
let count = 0

async function here(p: Packed): Promise<Uint8Array> {
  await MeshoptDecoder.ready
  const bytes = new Uint8Array(p.count * p.size)
  MeshoptDecoder.decodeGltfBuffer(bytes, p.count, p.size, p.source, p.mode, p.filter)
  return bytes
}

function end(): void {
  worker?.then((made) => made.terminate()).catch(() => {})
  worker = null
}

function fail(message: string): void {
  if (failed) return
  failed = true
  console.warn('unpacking a model:', message)
  end()
  const left = [...waiting.values()]
  waiting.clear()
  for (const one of left) here(one).then(one.resolve, one.reject)
}

function begin(): Promise<Worker> {
  // inline: a blob of the whole script, as the shell's frame has an opaque
  // origin, which may start no worker from an address (head.ts)
  return (worker ??= import('./unpacker.ts?worker&inline').then(({ default: Unpacker }) => {
    const made: Worker = new Unpacker()
    made.onmessage = ({ data }: MessageEvent<{ number: number; bytes?: Uint8Array; fault?: string }>) => {
      const one = waiting.get(data.number)
      waiting.delete(data.number)
      if (data.bytes) one?.resolve(data.bytes)
      else one?.reject(new Error(data.fault))
      if (!waiting.size) end() // and the memory it unpacked them in with it
    }
    made.onerror = (event: ErrorEvent) => {
      event.preventDefault()
      fail(event.message || 'the worker failed')
    }
    return made
  }))
}

function unpack(p: Packed): Promise<Uint8Array> {
  if (failed || typeof Worker === 'undefined') return here(p)
  return new Promise((resolve, reject) => {
    const number = ++count
    waiting.set(number, { ...p, resolve, reject })
    begin()
      .then((made) => {
        if (!waiting.has(number)) return
        const source = p.source.slice() // its own bytes alone: a view is sent with the whole file it lies in
        made.postMessage({ ...p, number, source }, [source.buffer])
      })
      .catch((error) => fail(String(error)))
  })
}

/** What GLTFLoader's setMeshoptDecoder is given. */
export const unpacking = {
  supported: MeshoptDecoder.supported,
  ready: MeshoptDecoder.ready,
  decodeGltfBufferAsync: (count: number, size: number, source: Uint8Array, mode: string, filter?: string) => unpack({ count, size, source, mode, filter }),
}

/** reset forgets it all: for tests, which share the module across cases. */
export function reset(): void {
  waiting.clear()
  worker = null
  failed = false
}
