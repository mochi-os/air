// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The models that come while a flight is flown: a ship as she nears, the tanker,
// another aircraft's type first met. Each is fetched, built and made ready for the
// graphics card a step at a time, a few milliseconds a frame, the nearest first,
// so that none of it is felt. One waits on its download at a time, but for a
// nearer one, which does not wait for those further off.

// Work is one's way in, a step a call: it answers true while it waits on a
// download and anything else between its steps.
export type Work = Iterator<unknown, unknown, undefined>

interface Arrival {
  begin: () => Work
  away: () => number // how far off it is, m
  work: Work | null
}

export class Arrivals {
  private list: Arrival[] = []

  constructor(private readonly now: () => number = () => performance.now()) {}

  // add puts one in the queue, which begin starts once its turn has come.
  add(begin: () => Work, away: () => number): void {
    this.list.push({ begin, away, work: null })
  }

  get waiting(): number {
    return this.list.length
  }

  // step spends a frame's budget, ms, on the nearest that has anything to do.
  // One that ends or fails gives the rest of the frame back.
  step(budget: number): void {
    if (!this.list.length) return
    const began = this.now()
    const near = this.list.map((one) => ({ one, away: one.away() })).sort((a, b) => a.away - b.away)
    let fetching = false
    for (const { one } of near) {
      if (!one.work && fetching) continue
      for (;;) {
        let result: IteratorResult<unknown, unknown>
        try {
          one.work ??= one.begin()
          result = one.work.next()
        } catch (error) {
          this.list = this.list.filter((other) => other !== one)
          console.error('a model did not arrive:', error)
          return
        }
        if (result.done) {
          this.list = this.list.filter((other) => other !== one)
          return
        }
        if (result.value === true) {
          fetching = true
          break
        }
        if (this.now() - began >= budget) return
      }
    }
  }

  // clear drops them all, as a flight ends.
  clear(): void {
    this.list = []
  }
}
