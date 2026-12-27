// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
//
// Compresses the buffer views of a plain GLB (EXT_meshopt_compression) with its triangles
// left in their order, which gltfpack changes: attributes by their view's byteStride, 32-bit
// indices as triangles. The encoder is the meshoptimizer package's, which three's types bring.
//
// usage: node compress.mjs IN.glb OUT.glb
import { readFileSync, writeFileSync } from 'node:fs'
import { MeshoptEncoder } from '../../../../node_modules/.pnpm/node_modules/meshoptimizer/meshopt_encoder.module.js'

const [input, output] = process.argv.slice(2)
const data = readFileSync(input)
if (data.readUInt32LE(0) !== 0x46546c67) throw new Error(`${input}: not a GLB`)
const length = data.readUInt32LE(12)
const gltf = JSON.parse(data.subarray(20, 20 + length).toString('utf8'))
const binary = data.subarray(28 + length, 28 + length + data.readUInt32LE(20 + length))
await MeshoptEncoder.ready

const INDICES = 34963
const parts = []
let packed = 0
let plain = 0
for (const view of gltf.bufferViews) {
  const indices = view.target === INDICES
  const stride = indices ? 4 : view.byteStride
  if (!stride || view.byteLength % stride) throw new Error('a view of no even stride')
  const count = view.byteLength / stride
  const mode = indices ? 'TRIANGLES' : 'ATTRIBUTES'
  const source = new Uint8Array(binary.subarray(view.byteOffset || 0, (view.byteOffset || 0) + view.byteLength))
  const bytes = MeshoptEncoder.encodeGltfBuffer(source, count, stride, mode)
  packed += (4 - (packed % 4)) % 4
  view.extensions = { EXT_meshopt_compression: { buffer: 0, byteOffset: packed, byteLength: bytes.length, byteStride: stride, count, mode } }
  parts.push([packed, bytes])
  packed += bytes.length
  // where it lies decoded, in the buffer a reader without the extension would have needed
  view.buffer = 1
  view.byteOffset = plain
  plain += view.byteLength + ((4 - (view.byteLength % 4)) % 4)
}
const chunk = Buffer.alloc(packed + ((4 - (packed % 4)) % 4))
for (const [at, bytes] of parts) chunk.set(bytes, at)
gltf.buffers = [{ byteLength: chunk.length }, { byteLength: plain, extensions: { EXT_meshopt_compression: { fallback: true } } }]
for (const key of ['extensionsUsed', 'extensionsRequired']) gltf[key] = [...(gltf[key] || []), 'EXT_meshopt_compression']
let text = Buffer.from(JSON.stringify(gltf), 'utf8')
text = Buffer.concat([text, Buffer.alloc((4 - (text.length % 4)) % 4, 0x20)])
const word = (...values) => {
  const out = Buffer.alloc(4 * values.length)
  values.forEach((v, i) => out.writeUInt32LE(v, 4 * i))
  return out
}
writeFileSync(output, Buffer.concat([word(0x46546c67, 2, 28 + text.length + chunk.length, text.length, 0x4e4f534a), text, word(chunk.length, 0x004e4942), chunk]))
