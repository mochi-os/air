// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it, vi } from 'vitest'
import { Arrivals, type Work } from './arrivals'

describe('the models that come in flight', () => {
  // Each takes `steps` steps of 2 ms, after it has waited `fetch` calls on its download.
  function sky() {
    let now = 0
    const log: string[] = []
    const arrivals = new Arrivals(() => now)
    const add = (name: string, away: number | (() => number), steps: number, fetch = 0) =>
      arrivals.add(
        function* () {
          log.push(`${name} begun`)
          for (let i = 0; i < fetch; i++) yield true
          for (let i = 1; i < steps; i++) {
            now += 2
            log.push(name)
            yield
          }
          now += 2
          log.push(`${name} in`)
        },
        typeof away === 'number' ? () => away : away
      )
    const frame = () => {
      log.length = 0
      arrivals.step(4)
      return [...log]
    }
    return { arrivals, add, frame }
  }

  it('come one after another, the nearest first, no more of one in a frame than its budget', () => {
    const { arrivals, add, frame } = sky()
    add('far', 9000, 1)
    add('near', 100, 4)
    expect(frame()).toEqual(['near begun', 'near', 'near'])
    expect(frame()).toEqual(['near', 'near in']) // one that ends gives the rest of the frame back
    expect(frame()).toEqual(['far begun', 'far in'])
    expect(arrivals.waiting).toBe(0)
    expect(frame()).toEqual([])
  })

  it('fetch one at a time, but for a nearer one, and work on while another is fetched', () => {
    const { add, frame } = sky()
    let away = 5000
    add('ship', 1000, 2, 2)
    add('tanker', () => away, 2, 1)
    expect(frame()).toEqual(['ship begun']) // the tanker waits its turn
    away = 10
    expect(frame()).toEqual(['tanker begun'])
    expect(frame()).toEqual(['tanker', 'tanker in'])
    expect(frame()).toEqual(['ship', 'ship in'])
  })

  it('go on without one that fails, and drop all that are left as the flight ends', () => {
    const heard = vi.spyOn(console, 'error').mockImplementation(() => {})
    const { arrivals, add, frame } = sky()
    arrivals.add(
      function* (): Work {
        yield
        throw new Error('bad glTF')
      },
      () => 0
    )
    add('jet', 100, 1)
    add('ship', 200, 1)
    frame()
    expect(heard).toHaveBeenCalledTimes(1)
    expect(frame()).toEqual(['jet begun', 'jet in'])
    arrivals.clear()
    expect(frame()).toEqual([])
    heard.mockRestore()
  })
})
