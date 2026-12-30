// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The worker that unpacks models' shapes (unpack.ts): for each packed part sent,
// its bytes or what went wrong.
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js'
import type { Packed } from './unpack'

const scope = globalThis as unknown as {
  onmessage: ((event: { data: Packed & { number: number } }) => void) | null
  postMessage: (message: object, transfer: ArrayBufferLike[]) => void
}

scope.onmessage = ({ data: { number, count, size, source, mode, filter } }) => {
  MeshoptDecoder.ready
    .then(() => {
      const bytes = new Uint8Array(count * size)
      MeshoptDecoder.decodeGltfBuffer(bytes, count, size, source, mode, filter)
      scope.postMessage({ number, bytes }, [bytes.buffer])
    })
    .catch((error: unknown) => scope.postMessage({ number, fault: String(error) }, []))
}
