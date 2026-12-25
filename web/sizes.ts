// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import fs from 'fs'
import path from 'path'
import type { Plugin } from 'vite'

// The largest file sent whole. Firefox keeps nothing over 50 MiB between
// visits, so a larger model was downloaded again at every one (#375). That
// counts the bytes as sent; this counts them before compression, which bounds
// them, with room to spare.
const LARGEST = 40_000_000

// A `?size` import of a file is its length in bytes as built: what a download
// of it decodes to, which a compressed response cannot say.
//
// A `?parts` import of a file is the addresses of the parts a build cut it
// into, in order, each its own hashed file: none for a file sent whole, as
// every file is outside a build. The parts ship in the file's place, so its
// own address (`?url`) then only names it: game/preload.ts, through which
// every model is fetched, fetches and joins them.
export function sizes(largest = LARGEST): Plugin {
  let building = false
  let root = ''
  const cut = new Set<string>() // the files cut, as the bundle names their originals
  return {
    name: 'air-sizes',
    enforce: 'pre',
    configResolved(configuration) {
      building = configuration.command === 'build'
      root = configuration.root
    },
    load(id) {
      /* eslint-disable lingui/no-unlocalized-strings -- module source, never shown to users */
      if (id.endsWith('?size')) {
        const file = id.slice(0, -'?size'.length)
        this.addWatchFile(file)
        return `export default ${fs.statSync(file).size}`
      }
      if (id.endsWith('?parts')) {
        const file = id.slice(0, -'?parts'.length)
        this.addWatchFile(file)
        const { size } = fs.statSync(file)
        if (!building || size <= largest) return 'export default []'
        cut.add(path.relative(root, file).split(path.sep).join('/'))
        const whole = fs.readFileSync(file)
        const { name, ext } = path.parse(file)
        const count = Math.ceil(size / largest)
        const length = Math.ceil(size / count)
        const parts = Array.from({ length: count }, (_, i) =>
          this.emitFile({
            type: 'asset',
            name: `${name}-${i + 1}${ext}`,
            source: whole.subarray(i * length, (i + 1) * length),
          })
        )
        return `export default [${parts.map((part) => `import.meta.ROLLUP_FILE_URL_${part}`).join(', ')}]`
      }
      /* eslint-enable lingui/no-unlocalized-strings */
      return null
    },
    generateBundle(_options, bundle) {
      for (const [name, output] of Object.entries(bundle)) {
        if (output.type === 'asset' && output.originalFileNames.some((file) => cut.has(file))) delete bundle[name]
      }
    },
  }
}
