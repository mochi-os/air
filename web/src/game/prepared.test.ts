// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { afterAll, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { JOBS } from './jobs'
import { arrive, prepare, prepared, reset } from './prepared'

// The worker is stood in for by a class that runs the worker's own module here,
// and answers when told to (line.run).
interface Made {
  onmessage: ((event: { data: object }) => void) | null
  onerror: ((event: object) => void) | null
  sent: { key: string; name: string; given: unknown[] }[][]
  ended: boolean
}
const line = vi.hoisted(() => ({ made: [] as Made[], refuse: false }))
vi.mock('./preparer.ts?worker&inline', () => ({
  default: class {
    onmessage = null
    onerror = null
    sent: Made['sent'] = []
    ended = false
    constructor() {
      if (line.refuse) throw new Error('refused')
      line.made.push(this)
    }
    postMessage(jobs: Made['sent'][number]) {
      this.sent.push(structuredClone(jobs))
    }
    terminate() {
      this.ended = true
    }
  },
}))

const scope = globalThis as unknown as { Worker?: unknown; postMessage?: unknown; onmessage?: (event: object) => void }
const settled = () => new Promise((done) => setTimeout(done, 5))
const last = () => line.made[line.made.length - 1]
const transfers: ArrayBuffer[][] = []
// run has the worker answer all it has been sent.
const run = () => {
  const worker = last()
  for (const jobs of worker.sent.splice(0)) scope.onmessage!({ data: jobs })
}
const never = () => {
  throw new Error('worked out here')
}

describe('work done ahead', () => {
  beforeAll(async () => {
    scope.Worker = class {}
    scope.postMessage = (data: object, transfer: ArrayBuffer[]) => {
      transfers.push(transfer)
      last().onmessage?.({ data: structuredClone(data, { transfer }) })
    }
    await import('./preparer')
    JOBS.sum = (...n: number[]) => Float32Array.of(n.reduce((a, b) => a + b, 0))
    JOBS.pair = (n: number) => ({ one: Float32Array.of(n), two: [Uint8Array.of(n)] })
    JOBS.broken = () => {
      throw new Error('broken')
    }
  })
  afterAll(() => {
    delete scope.Worker
    delete scope.postMessage
    delete scope.onmessage
    for (const name of ['sum', 'pair', 'broken']) delete JOBS[name]
  })
  beforeEach(() => {
    reset()
    line.made.length = transfers.length = 0
    line.refuse = false
  })

  it('is held for whoever needs it, flight after flight, and the worker let go once it is all in', async () => {
    prepare([{ name: 'sum', given: [1, 2] }, { name: 'pair', given: [7] }])
    await settled()
    expect(last().sent[0].map((job) => job.name)).toEqual(['sum', 'pair'])
    run()
    expect([...prepared('sum', [1, 2], never)]).toEqual([3])
    expect(prepared('sum', [1, 2], never)).toBe(prepared('sum', [1, 2], never))
    expect(prepared('pair', [7], never)).toEqual({ one: Float32Array.of(7), two: [Uint8Array.of(7)] })
    expect(transfers.map((t) => t.length)).toEqual([1, 2]) // sent without a copy
    await settled()
    expect(last().ended).toBe(true)
    prepare([{ name: 'sum', given: [1, 2] }, { name: 'pair', given: [7] }])
    await settled()
    expect(line.made).toHaveLength(1) // nothing left to do
  })

  it('is worked out there and then where it is not in, and once', async () => {
    let made = 0
    const make = () => ++made
    prepare([{ name: 'sum', given: [4] }])
    expect([prepared('sum', [4], make), prepared('sum', [4], make)]).toEqual([1, 1])
    await settled()
    run()
    expect(prepared('sum', [4], make)).toBe(1) // the worker's late answer does not take its place
    expect(prepared('sum', [5], make)).toBe(2) // and what it was given tells one from another
  })

  it('lets go what the menu no longer asks for', async () => {
    prepare([{ name: 'sum', given: [1] }, { name: 'sum', given: [2] }])
    await settled()
    prepare([{ name: 'sum', given: [2] }]) // before the answers are in
    run()
    expect([...prepared('sum', [2], never)]).toEqual([2])
    expect(() => prepared('sum', [1], never)).toThrow('worked out here')
    prepare([{ name: 'sum', given: [3] }]) // and after
    expect(() => prepared('sum', [2], never)).toThrow('worked out here')
  })

  it('arrives at once where it is in, and otherwise when the worker has it', async () => {
    const got: number[] = []
    const take = (value: Float32Array) => got.push(value[0])
    prepare([{ name: 'sum', given: [1] }, { name: 'sum', given: [2] }])
    await settled()
    arrive('sum', [2], never, take)
    expect(got).toEqual([])
    run()
    expect(got).toEqual([2])
    arrive('sum', [1], never, take)
    expect(got).toEqual([2, 1])
    arrive('sum', [9], never, take) // not asked for by the menu
    await settled()
    run()
    expect(got).toEqual([2, 1, 9])
    prepare([{ name: 'sum', given: [1] }, { name: 'sum', given: [2] }]) // they have been taken: not again
    await settled()
    expect(last().sent).toEqual([])
  })

  it('hands a job’s answer to its own taker the moment it is in', async () => {
    const got: number[] = []
    prepare([{ name: 'sum', given: [6], take: (value: Float32Array) => got.push(value[0]) }])
    await settled()
    run()
    expect(got).toEqual([6])
  })

  it('is worked out here where the worker fails, faults or was never there', async () => {
    const quiet = vi.spyOn(console, 'warn').mockImplementation(() => {})
    const got: string[] = []
    arrive('broken', [], () => 'mended', (value) => got.push(value))
    await settled()
    run()
    expect(got).toEqual(['mended'])
    arrive('sum', [1], () => 'died', (value) => got.push(value))
    await settled()
    last().onerror?.({ preventDefault() {}, message: 'gone' })
    expect(got).toEqual(['mended', 'died'])
    arrive('sum', [2], () => 'after', (value) => got.push(value)) // at once, with no worker tried again
    expect(got).toEqual(['mended', 'died', 'after'])
    reset()
    line.refuse = true
    arrive('sum', [3], () => 'refused', (value) => got.push(value))
    await settled()
    expect(got[3]).toBe('refused')
    reset()
    delete scope.Worker
    arrive('sum', [4], () => 'none', (value) => got.push(value))
    expect(got[4]).toBe('none')
    scope.Worker = class {}
    expect(quiet).toHaveBeenCalledTimes(3)
  })
})
