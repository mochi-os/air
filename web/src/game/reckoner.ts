// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The second flight core (aside.ts), a WORKER: the same wasm as the game's, for
// the calls that take a few tenths of a second, which on the page's own thread
// stop the whole game while they run.
//
// Protocol in:  {kind:'load', code}   the compiled core
// {kind:'world', payload}   the mission, as the game's own core was given it
// {kind:'ask', number, call, input, store, state, frame}
// Protocol out: {kind:'answer', number, output, fault} | {kind:'dead', message}
import '../assets/wasm_exec.js'
import type { Question } from './aside'

const OUTPUT = 25 // words, as flight.ts's round_output

type Export = (...words: unknown[]) => unknown
const scope = globalThis as unknown as {
  onmessage: ((event: { data: Message }) => void) | null
  postMessage: (message: object) => void
  air_flight?: Record<string, Export>
}
export type Message =
  | { kind: 'load'; code: WebAssembly.Module }
  | { kind: 'world'; payload: string }
  | ({ kind: 'ask'; number: number } & Question)

let core: Record<string, Export> | null = null
let framed = ''

async function load(code: WebAssembly.Module): Promise<void> {
  const go = new globalThis.Go()
  const instance = await WebAssembly.instantiate(code, go.importObject)
  // run() resolves only when the Go program exits, which a panic alone causes
  void go
    .run(instance)
    .then(() => scope.postMessage({ kind: 'dead', message: 'the core exited' }))
  while (!scope.air_flight) await new Promise((done) => setTimeout(done, 5))
  core = scope.air_flight
}

const words = (values: Float64Array) => new Uint8Array(values.buffer)

function answer(question: Question): { output: Float64Array; fault: string } {
  const output = new Float64Array(OUTPUT)
  if (!core) return { output, fault: 'no core' }
  const { call, input, store, state, frame } = question
  if (frame && framed !== frame.join()) {
    core.reframe(frame[0], frame[1])
    framed = frame.join()
  }
  const fault =
    core.set(words(state)) || core[call](words(input), words(output), store)
  return { output, fault: typeof fault === 'string' ? fault : '' }
}

// Each message waits for the load, and so is served in the order it came.
let loaded: Promise<void> = Promise.resolve()
scope.onmessage = ({ data }) => {
  if (data.kind === 'load') loaded = load(data.code)
  void loaded
    .then(() => {
      if (data.kind === 'world') {
        const fault = core?.init(data.payload)
        if (fault) throw new Error(String(fault))
      }
      if (data.kind === 'ask')
        scope.postMessage({
          kind: 'answer',
          number: data.number,
          ...answer(data),
        })
    })
    .catch((error: unknown) =>
      scope.postMessage({ kind: 'dead', message: String(error) })
    )
}
