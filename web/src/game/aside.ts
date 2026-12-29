// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// Questions put to a second flight core, in a worker (reckoner.ts), so that the
// game goes on while they are worked out: a radar missile's launch zone takes
// the core up to half a second, twice a second. The answer comes some pictures
// later. A question is refused while there is no such core, and its asker then
// works it out on the game's own.

/** What the second core is asked: one of its calls, with the jet's state and the
 *  frame it is in, since the weather a call flies through is read at both. */
export interface Question {
  call: 'round_ladder' | 'heater_ladder'
  input: Float64Array
  store: string
  state: Float64Array
  frame: [number, number] | null
}
type Take = (output: Float64Array | null) => void

let worker: Worker | null = null
let failed = false // it could not be started, or died: not tried again this visit
let started = 0 // which start is the newest, as one takes a while
let count = 0
const waiting = new Map<number, Take>()

function forget(): void {
  const takes = [...waiting.values()]
  waiting.clear()
  for (const take of takes) take(null)
}

function fail(message: string): void {
  if (failed) return
  failed = true
  console.warn('second flight core:', message)
  worker?.terminate()
  worker = null
  forget()
}

/** aside_begin gives the second core a mission, starting it the first time.
 *  Whatever the last mission still waited for is answered with nothing. */
export async function aside_begin(
  code: WebAssembly.Module | null,
  payload: string
): Promise<void> {
  forget()
  if (failed || !code || typeof Worker === 'undefined') return
  const start = ++started
  try {
    if (!worker) {
      // inline: a blob of the whole script, as the shell's frame has an opaque
      // origin, which may start no worker from an address (head.ts)
      const { default: Reckoner } = await import('./reckoner.ts?worker&inline')
      if (start !== started) return // a newer mission began meanwhile
      const made: Worker = new Reckoner()
      made.onmessage = ({ data }: MessageEvent) => {
        if (data.kind === 'dead') return fail(data.message)
        const take = waiting.get(data.number)
        waiting.delete(data.number)
        if (data.fault) console.error('second flight core:', data.fault)
        take?.(data.fault ? null : data.output)
      }
      made.onerror = (event: ErrorEvent) => {
        event.preventDefault()
        fail(event.message || 'the worker failed')
      }
      made.postMessage({ kind: 'load', code })
      worker = made
    }
    worker.postMessage({ kind: 'world', payload })
  } catch (error) {
    fail(String(error))
  }
}

/** aside_ask puts a question to the second core and hands take its answer, null
 *  if it came to none. False, and take never called, where there is no such core. */
export function aside_ask(question: Question, take: Take): boolean {
  if (!worker) return false
  waiting.set(++count, take)
  worker.postMessage({ kind: 'ask', number: count, ...question })
  return true
}
