// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// Single-flight loader for the big flight assets (models, the map and the
// flight core). The menu has the files its settings call for begun ahead, a few
// at a time in the order they are needed (needs.ts), and the engine consumes the
// SAME in-flight fetches through asset(), so nothing downloads twice. Bytes are
// counted to drive the loading screen and stall signal, against each file's size
// as built: the server compresses these files, and a compressed response carries
// no length, or the compressed one, while the stream yields decoded bytes.
import { carried } from './carried'

interface Load {
  promise: Promise<ArrayBuffer> | null // null once its bytes are let go (spend)
  received: number
  total: number // decoded bytes: the size as built, else an unencoded Content-Length, else 0
  done: boolean
  asked: boolean // whether somebody waits on it, rather than its having been begun ahead: the loading page counts those alone
}

// Every model and the flight core, by path, to its URL, which keys what the
// build says of it.
const urls = import.meta.glob<string>('../assets/*.{glb,wasm}', {
  query: '?url',
  import: 'default',
  eager: true,
})
function keyed<T>(built: Record<string, T>): Map<string, T> {
  return new Map(Object.entries(built).map(([path, value]) => [urls[path], value]))
}

// Each one's size as built.
const sizes = keyed(
  import.meta.glob<number>('../assets/*.{glb,wasm}', {
    query: '?size',
    import: 'default',
    eager: true,
  })
)

// The parts of one too large for a browser to keep whole between visits, which
// the build ships in its place (sizes.ts); none for a file sent whole.
const parts = keyed(
  import.meta.glob<string[]>('../assets/*.{glb,wasm}', {
    query: '?parts',
    import: 'default',
    eager: true,
  })
)

const loads = new Map<string, Load>()
let moved = 0 // performance.now() of the last byte progress of any that is asked for

// PAUSES are the waits, ms, before each new try at a download that failed: a
// connection dropped for a moment does not end a load.
export const PAUSES = [500, 2500]

const FEW = 4 // files begun ahead that come at once: more would share the line, and the first needed come later
let queue: string[] = [] // those to begin ahead, the first needed first
let coming = 0 // how many of them are on their way

// joined lays chunks end to end in a buffer of their whole length.
function joined(chunks: Uint8Array[]): ArrayBuffer {
  const whole = new Uint8Array(chunks.reduce((sum, chunk) => sum + chunk.length, 0))
  let at = 0
  for (const chunk of chunks) {
    whole.set(chunk, at)
    at += chunk.length
  }
  return whole.buffer
}

// download fetches one file, a whole asset or one part of it, telling heard
// how many of its bytes are in as they come.
async function download(url: string, load: Load, heard: (received: number) => void): Promise<ArrayBuffer> {
  // Through the shell first, whose cache keeps it for the next visit; its
  // progress keeps the stall clock moving as a direct read's chunks do.
  const kept = await carried(url, heard)
  if (kept) {
    heard(kept.byteLength)
    return kept
  }
  // A carried download that failed part way counted bytes this one will not
  // hold: its count and the stall clock start again, as for a fresh fetch.
  heard(0)
  const response = await fetch(url)
  if (!response.ok) throw new Error('HTTP ' + response.status)
  if (!load.total && !response.headers.get('Content-Encoding')) {
    load.total = Number(response.headers.get('Content-Length')) || 0
  }
  if (!response.body) {
    const buffer = await response.arrayBuffer()
    heard(buffer.byteLength)
    return buffer
  }
  const reader = response.body.getReader()
  const chunks: Uint8Array[] = []
  let received = 0
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    chunks.push(value)
    received += value.length
    heard(received)
  }
  return joined(chunks)
}

// tried is a download begun again after each pause where it fails, and the last
// failure where every try does.
async function tried(url: string, load: Load, heard: (received: number) => void): Promise<ArrayBuffer> {
  for (const pause of PAUSES) {
    try {
      return await download(url, load, heard)
    } catch {
      await new Promise((resolve) => setTimeout(resolve, pause))
    }
  }
  return download(url, load, heard)
}

function started(url: string): Load {
  // A failed download leaves the map, so the next ask fetches it afresh and one
  // failure does not poison the page for the next mission. Its failure reaches
  // whoever asked for it through the promise; the engine's loading gate fails on
  // its own loads (the carrier, the aircraft, the flight core), never on a
  // download the menu began that this mission does not use.
  const existing = loads.get(url)
  if (existing?.promise) return existing
  const load: Load = {
    promise: null,
    received: 0,
    total: sizes.get(url) ?? 0,
    done: false,
    asked: false,
  }
  const promise = (async () => {
    try {
      const cut = parts.get(url)
      const files = cut?.length ? cut : [url]
      const received = files.map(() => 0)
      const buffers = await Promise.all(
        files.map((file, i) =>
          tried(file, load, (bytes) => {
            received[i] = bytes
            load.received = received.reduce((sum, part) => sum + part, 0)
            if (load.asked) moved = performance.now()
          })
        )
      )
      load.done = true
      load.total = load.received // one whose size nothing said is all in
      return buffers.length === 1 ? buffers[0] : joined(buffers.map((buffer) => new Uint8Array(buffer)))
    } catch (error) {
      if (loads.get(url) === load) loads.delete(url) // the current waiters still see the rejection
      throw error
    }
  })()
  // Nobody may be waiting: the menu has downloads begun ahead, and a failure
  // there would otherwise be an unhandled rejection. asset() hands out this same
  // promise, so its callers still see the failure.
  promise.catch(() => {}).then(next)
  load.promise = promise
  loads.set(url, load)
  return load
}

// next begins the queue's first files, as many as may come at once, and none
// while somebody waits on a download.
function next(): void {
  if ([...loads.values()].some((load) => load.asked && !load.done)) return
  while (coming < FEW && queue.length) {
    const url = queue.shift()!
    if (loads.has(url)) continue
    coming++
    const over = () => {
      coming--
      next()
    }
    started(url).promise!.then(over, over)
  }
}

// preload has files begun ahead, in the order given, in place of those given
// before: of those, any not yet begun is dropped.
export function preload(urls: string[]): void {
  queue = [...urls]
  next()
}

// asset returns the bytes for a URL, joining the in-flight download if the
// menu already started it.
export function asset(url: string): Promise<ArrayBuffer> {
  const load = started(url)
  attend(url)
  return load.promise!
}

// begin is asset for one nobody waits on, which the loading page does not count.
export function begin(url: string): Promise<ArrayBuffer> {
  return started(url).promise!
}

// attend says that somebody waits on a download already begun, whose bytes
// another has asked for: the loading page counts it, and its stall clock starts
// now, not at the last byte of some earlier one.
export function attend(url: string): void {
  const load = loads.get(url)
  if (!load || load.asked) return
  load.asked = true
  if (!load.done) moved = performance.now()
}

// afresh is a new flight's loading: what was asked for before it is no longer
// waited on until it is asked for again.
export function afresh(): void {
  for (const load of loads.values()) load.asked = false
}

// spend lets go of a downloaded file's bytes, once a model has been made of
// them, and keeps it in the count; the next ask fetches the file afresh.
export function spend(url: string): void {
  const load = loads.get(url)
  if (load?.done) load.promise = null
}

// forget lets go of a file's bytes, which are otherwise held for the session: a
// model the flight has finished with (library.ts release). A download under way
// still reaches those waiting on it; the next ask fetches the file afresh.
export function forget(url: string): void {
  loads.delete(url)
}

// progress reports the aggregate download state for the loading page: the
// bytes in and expected across every download asked for, as a percentage too,
// and how long since a byte last arrived while any is outstanding.
export function progress(): { percent: number; idle: number; received: number; total: number } {
  let received = 0
  let total = 0
  let outstanding = false
  for (const load of loads.values()) {
    if (!load.asked) continue
    received += load.received
    total += load.total
    outstanding = outstanding || !load.done
  }
  return {
    percent:
      total > 0 ? Math.min(100, Math.floor((received / total) * 100)) : 0,
    // A stall needs OUTSTANDING work with no bytes moving: with every download
    // complete (a restart off cache fetches nothing) the idle clock would
    // otherwise grow forever.
    idle: outstanding ? performance.now() - moved : 0,
    received,
    total,
  }
}
