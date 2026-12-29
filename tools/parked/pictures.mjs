// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
//
// Writes a packed model's KTX2 pictures as raw RGBA, decoded by the transcoder the game itself uses: for each its largest copy no
// wider than MOST texels, as DIR/N.raw, and what they are as DIR/list.json.
//
// usage: node pictures.mjs GAME.glb DIR LIBS MOST     (LIBS: three's examples/jsm/libs)
import { readFileSync, writeFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import vm from 'node:vm'

const RGBA = 13 // the transcoder's name for eight bits a channel
const [game, dir, libs, most] = process.argv.slice(2)
const holder = { exports: {} }
vm.runInThisContext(
  `(function(module,exports,require,__dirname,__filename){${readFileSync(libs + '/basis/basis_transcoder.js', 'utf8')}\n;module.exports=BASIS})`
)(holder, holder.exports, createRequire(import.meta.url), libs + '/basis', 'basis_transcoder.js')
const basis = await holder.exports({ wasmBinary: readFileSync(libs + '/basis/basis_transcoder.wasm') })
basis.initializeBasis()

const data = readFileSync(game)
const length = data.readUInt32LE(12)
const gltf = JSON.parse(data.subarray(20, 20 + length))
const listed = []
for (const [i, image] of (gltf.images ?? []).entries()) {
  if (image.mimeType !== 'image/ktx2') throw new Error(`picture ${i} is not KTX2`)
  const view = gltf.bufferViews[image.bufferView]
  const from = 28 + length + (view.byteOffset || 0)
  const file = new basis.KTX2File(new Uint8Array(data.subarray(from, from + view.byteLength)))
  if (!file.isValid() || !file.startTranscoding()) throw new Error(`picture ${i} cannot be read`)
  let level = 0
  while (level + 1 < file.getLevels() && file.getImageLevelInfo(level, 0, 0).origWidth > Number(most)) level++
  const info = file.getImageLevelInfo(level, 0, 0)
  const out = new Uint8Array(file.getImageTranscodedSizeInBytes(level, 0, 0, RGBA))
  if (!file.transcodeImage(out, level, 0, 0, RGBA, 0, -1, -1)) throw new Error(`picture ${i} was not decoded`)
  writeFileSync(`${dir}/${i}.raw`, out)
  listed.push({ width: info.origWidth, height: info.origHeight })
  file.close()
  file.delete()
}
writeFileSync(`${dir}/list.json`, JSON.stringify(listed))
