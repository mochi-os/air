// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The H125's optional sling hook (tools/h125): the parts its points file names, in the
// built model, by the loadout that shows them.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { Object3D } from 'three'
import { describe, expect, it, vi } from 'vitest'

vi.mock('@mochi/web', () => ({ getErrorMessage: (_error: unknown, fallback: string) => fallback }))

import { row } from './h125'
import { outfit, type Carriage } from './hang'

const file = fileURLToPath(new URL('../assets/h125-new.glb', import.meta.url))
const points = row?.exterior.points.points as unknown as { stores?: string[]; carriage: Carriage['parts']; hardpoints: Record<string, never> } | undefined

describe.runIf(points?.stores && existsSync(file))('the sling hook', () => {
  it('is on the aircraft only when its loadout has it', () => {
    const raw = readFileSync(file), { nodes, scenes } = JSON.parse(raw.subarray(20, 20 + raw.readUInt32LE(12)).toString()) as { nodes: { name: string; children?: number[] }[]; scenes: { nodes: number[] }[] }
    const made = nodes.map((n) => Object.assign(new Object3D(), { name: n.name })), model = new Object3D()
    nodes.forEach((n, i) => n.children?.forEach((c) => made[i].add(made[c])))
    model.add(...scenes[0].nodes.map((i) => made[i]))
    const drawn = () => {
      const names = new Set<string>()
      model.traverseVisible((o) => void names.add(o.name))
      return names
    }
    const parts = ['hook_side', 'hook_body', 'hook_beam', 'mirror_mount', 'mirror_tilt']
    const fittings = { stores: points!.stores!, hardpoints: points!.hardpoints, mounts: {}, carriage: { aircraft: 'h125', parts: points!.carriage } }
    outfit(model, {}, null, fittings)
    const bare = drawn()
    expect(parts.filter((name) => bare.has(name))).toEqual([])
    outfit(model, { '1': { fixture: 'sling', stores: [] } }, null, fittings)
    const fitted = drawn()
    expect(parts.filter((name) => !fitted.has(name))).toEqual([])
    expect([...fitted].filter((name) => !bare.has(name) && name !== 'sling' && !/^(hook|mirror)_/.test(name))).toEqual([]) // and nothing else comes with it
  })
})
