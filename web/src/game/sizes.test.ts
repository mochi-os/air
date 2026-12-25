// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// sizes.ts in a real build of a small page: a model over the largest size is
// shipped as parts in its place, and one under it whole.
import { randomBytes } from 'crypto'
import { mkdtempSync, rmSync, writeFileSync } from 'fs'
import { tmpdir } from 'os'
import path from 'path'
import { build, type Rollup } from 'vite'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import { sizes } from '../../sizes'

const LARGEST = 10_007 // no round number, which the build would write as 1e4
const large = randomBytes(24_001) // three parts, the last a byte or two short of the others
const small = randomBytes(LARGEST) // the largest sent whole

describe('a build', () => {
  let folder: string
  let assets: Rollup.OutputAsset[]
  let code: string
  beforeAll(async () => {
    folder = mkdtempSync(path.join(tmpdir(), 'air-sizes-'))
    writeFileSync(path.join(folder, 'large.glb'), large)
    writeFileSync(path.join(folder, 'small.glb'), small)
    writeFileSync(
      path.join(folder, 'main.js'),
      ['large', 'small']
        .flatMap((name) => ['url', 'size', 'parts'].map((query) => `import ${name}_${query} from './${name}.glb?${query}'\nconsole.log('${name} ${query}', ${name}_${query})`))
        .join('\n')
    )
    const { output } = (await build({
      root: folder,
      base: './', // as the app's
      configFile: false,
      logLevel: 'silent',
      plugins: [sizes(LARGEST)],
      build: { write: false, minify: false, rollupOptions: { input: path.join(folder, 'main.js') } },
    })) as Rollup.RollupOutput
    assets = output.filter((file) => file.type === 'asset')
    code = output.filter((file) => file.type === 'chunk').map((file) => file.code).join('\n')
  }, 60_000)
  afterAll(() => rmSync(folder, { recursive: true, force: true }))

  const named = (name: string) => assets.filter((asset) => path.basename(asset.fileName).startsWith(name)).sort((a, b) => (a.fileName < b.fileName ? -1 : 1))

  it('ships a large model as parts that join to it, and not whole', () => {
    const parts = named('large')
    expect(parts).toHaveLength(3)
    for (const part of parts) expect(part.source.length).toBeLessThanOrEqual(LARGEST)
    expect(Buffer.concat(parts.map((part) => Buffer.from(part.source as Uint8Array))).equals(large)).toBe(true)
  })

  it('gives the parts addresses in order, under names the server lets a browser keep', () => {
    const parts = named('large')
    const at = parts.map((part) => code.indexOf(path.basename(part.fileName)))
    expect(at.every((place) => place >= 0)).toBe(true)
    expect(at).toEqual([...at].sort((a, b) => a - b))
    // core's match_hashed (core/server/web.go), which marks a file immutable
    for (const part of parts) expect(part.fileName).toMatch(/assets\/.*-[\w-]{8}\.[0-9A-Za-z]+$/)
  })

  it('ships a model of the largest size whole, and tells the size of both', () => {
    expect(named('small').map((asset) => Buffer.from(asset.source as Uint8Array).equals(small))).toEqual([true])
    expect(code).toContain('large_size = 24001')
    expect(code).toContain('small_size = 10007')
  })
})
