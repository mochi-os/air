// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// A model is tens of megabytes, and one that comes while a flight is flown was
// laid out in a copy or two that held the game for a tenth of a second. Here the
// bytes go a little at a time, whoever's they are, with a frame let in between.

// LAID is the most that is copied before a frame that is due is let in, bytes.
export const LAID = 2e6

let left = LAID
let last: Promise<unknown> = Promise.resolve()

// breath ends the page's turn, so that a frame that is due comes before what follows.
function breath(): Promise<void> {
  return new Promise((resolve) => {
    const { port1, port2 } = new MessageChannel()
    port1.onmessage = () => {
      port1.close()
      resolve()
    }
    port2.postMessage(null)
  })
}

async function copied(chunks: Uint8Array[]): Promise<Uint8Array<ArrayBuffer>> {
  const whole = new Uint8Array(chunks.reduce((sum, chunk) => sum + chunk.length, 0))
  let at = 0
  for (const chunk of chunks) {
    for (let from = 0; from < chunk.length; ) {
      if (left <= 0) {
        await breath()
        left = LAID
      }
      const size = Math.min(left, chunk.length - from)
      whole.set(chunk.subarray(from, from + size), at)
      at += size
      from += size
      left -= size
    }
  }
  return whole
}

// lay copies chunks end to end into bytes of their own, after any asked for before.
export function lay(chunks: Uint8Array[]): Promise<Uint8Array<ArrayBuffer>> {
  const own = last.then(() => copied(chunks))
  last = own.catch(() => {})
  return own
}
