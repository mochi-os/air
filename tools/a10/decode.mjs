// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
//
// Writes a KTX2 picture's full size out as plain RGBA, decoded by the game's own transcoder (three's), and prints its width,
// its height and how many sizes it carries. For pack.py.
//
// usage: node decode.mjs IN.ktx2 OUT.raw
import { readFileSync, writeFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'

const [input, output] = process.argv.slice(2)
const folder = fileURLToPath(new URL('../../web/node_modules/three/examples/jsm/libs/basis/', import.meta.url))
const file = `${folder}basis_transcoder.js`
// three's copy is a plain script that leaves its maker in BASIS
const make = new Function('require', '__filename', '__dirname', 'module', 'exports', `${readFileSync(file, 'utf8')}; return BASIS`)(createRequire(file), file, folder, {}, {})
const basis = await make({ wasmBinary: readFileSync(`${folder}basis_transcoder.wasm`) })
basis.initializeBasis()
const picture = new basis.KTX2File(new Uint8Array(readFileSync(input)))
if (!picture.isValid() || !picture.startTranscoding()) throw new Error(`${input}: not a picture`)
const RGBA = 13
const out = new Uint8Array(picture.getImageTranscodedSizeInBytes(0, 0, 0, RGBA))
if (!picture.transcodeImage(out, 0, 0, 0, RGBA, 0, -1, -1)) throw new Error(`${input}: does not decode`)
writeFileSync(output, out)
console.log(picture.getWidth(), picture.getHeight(), picture.getLevels())
