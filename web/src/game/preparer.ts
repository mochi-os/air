// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The worker that works things out ahead (prepared.ts): a list of jobs in, and
// for each, in order, its answer or what went wrong.
import { JOBS } from './jobs'

const scope = globalThis as unknown as {
  onmessage: ((event: { data: { key: string; name: string; given: unknown[] }[] }) => void) | null
  postMessage: (message: object, transfer: ArrayBufferLike[]) => void
}

// buffers is what an answer's arrays lie in, which go to the page without a copy.
function buffers(value: unknown): ArrayBufferLike[] {
  if (ArrayBuffer.isView(value)) return [value.buffer]
  return value && typeof value === 'object' ? Object.values(value).flatMap(buffers) : []
}

scope.onmessage = ({ data }) => {
  for (const { key, name, given } of data) {
    try {
      const value = JOBS[name](...given)
      scope.postMessage({ key, value }, buffers(value))
    } catch (error) {
      scope.postMessage({ key, fault: `${name}: ${String(error)}` }, [])
    }
  }
}
