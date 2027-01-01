// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { LAID, lay } from './lay'

// What goes on in order: each copy by its size, and each end of the page's turn.
function watched() {
  const log: (number | 'breath')[] = [], set = Uint8Array.prototype.set, post = MessagePort.prototype.postMessage
  vi.spyOn(Uint8Array.prototype, 'set').mockImplementation(function (this: Uint8Array, from: ArrayLike<number>, at?: number) {
    log.push(from.length)
    set.call(this, from, at)
  })
  vi.spyOn(MessagePort.prototype, 'postMessage').mockImplementation(function (this: MessagePort, ...a: unknown[]) {
    log.push('breath')
    ;(post as (...a: unknown[]) => void).apply(this, a)
  })
  return log
}

describe('bytes laid out while a flight is flown', () => {
  afterEach(() => vi.restoreAllMocks())

  it('are all there, in order, in bytes of their own', async () => {
    const chunk = (size: number, seed: number) => Uint8Array.from({ length: size }, (_, i) => (i * 7 + (i >> 8) + seed) & 255)
    const chunks = [chunk(LAID + 5, 1), chunk(0, 2), chunk(9, 3), chunk(LAID * 2, 4).subarray(3)]
    const whole = await lay(chunks)
    expect(Buffer.compare(whole, Buffer.concat(chunks))).toBe(0)
    expect(whole.buffer.byteLength).toBe(whole.length)
    expect(await lay([])).toHaveLength(0)
  })

  it('go a little between one end of the page\'s turn and the next, however many are asked for at once', async () => {
    const log = watched(), bytes = new Uint8Array(LAID * 1.5)
    await Promise.all([lay([bytes]), lay([bytes, bytes]), lay([bytes])])
    vi.restoreAllMocks()
    const turns = [0]
    for (const one of log) {
      if (one === 'breath') turns.push(0)
      else turns[turns.length - 1] += one
    }
    expect(turns.reduce((a, b) => a + b)).toBe(LAID * 6)
    expect(Math.max(...turns)).toBeLessThanOrEqual(LAID)
  })
})
