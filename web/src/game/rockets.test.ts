// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { built } from './rockets'

describe('the rockets', () => {
  it('lists the rocket where it is built, and leaves the pod to what hangs on the jet', () => {
    const files = ['hydra70-new.glb'].filter((name) => existsSync(fileURLToPath(new URL(`../assets/${name}`, import.meta.url))))
    expect(Object.keys(built).sort()).toEqual(files)
  })

  it('are listed by the model viewer for everyone who opens it', () => {
    const viewer = readFileSync(fileURLToPath(new URL('../components/ModelViewer.tsx', import.meta.url)), 'utf8')
    const listed = viewer.split('\n').filter((line) => line.includes('rockets.built'))
    expect(listed).toHaveLength(1)
    expect(listed[0]).toMatch(/^\s*\.\.\.Object\.entries\(rockets\.built\)\.map\(.*\),$/)
  })
})
