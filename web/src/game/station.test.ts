// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { describe, expect, it } from 'vitest'

import { lettered, ordered, pen, spoken, tangents, trimmed, type Canvas, type Field } from './station'

describe('the language', () => {
  it('is the cockpit’s own unless English is asked for and there', () => {
    expect(spoken(['chinese', 'english'], false)).toBe('chinese')
    expect(spoken(['chinese', 'english'], true)).toBe('english')
    expect(spoken(['russian'], true)).toBe('russian')
    expect(spoken([], false)).toBe('english')
  })

  it('puts a legend’s words in it, and keeps those that have none', () => {
    const legends = [{ text: 'GEAR', chinese: '起落架', height: 3 }, { text: '7', height: 3 }]
    expect(lettered(legends, 'chinese').map((l) => l.text)).toEqual(['起落架', '7'])
    expect(lettered(legends, 'english').map((l) => l.text)).toEqual(['GEAR', '7'])
    expect(legends[0].text).toBe('GEAR')
  })
})

describe('ordered', () => {
  it('works a wire from a switch whose positions stand the other way', () => {
    let held = 0 // the wire's: 0 armed, 1 safe
    const wire = ordered({ read: () => held, set: (v) => { held = v } }, [1, 0])
    expect(wire.read?.()).toBe(1)
    wire.set?.(0)
    expect(held).toBe(1)
    expect(wire.read?.()).toBe(0)
  })

  it('leaves out what the wire lacks', () => {
    const wire = ordered({ press: () => undefined }, [0, 1])
    expect(wire.read).toBeUndefined()
    expect(wire.set).toBeUndefined()
    expect(wire.press).toBeDefined()
  })
})

const LEVEL = { forward: { x: 0, y: 0, z: -1 }, right: { x: 1, y: 0, z: 0 }, up: { x: 0, y: 1, z: 0 } } // flying north

describe('tangents', () => {
  it('puts east on the right of a jet that flies north, and what is above it up', () => {
    const at = tangents(LEVEL, { x: 0.1, y: 0.2, z: -1 })
    expect(at.ahead).toBe(true)
    expect(at.x).toBeCloseTo(0.1)
    expect(at.y).toBeCloseTo(0.2)
    expect(tangents(LEVEL, { x: 0, y: 0, z: 1 }).ahead).toBe(false)
  })
})

const FIELD: Field = { left: -0.2, right: 0.2, bottom: -0.3, top: 0.1 }

describe('trimmed', () => {
  it('cuts a line at the field’s edges', () => {
    expect(trimmed(FIELD, -1, 0, 1, 0)).toEqual([-0.2, 0, 0.2, 0].map((v) => expect.closeTo(v)))
    expect(trimmed(FIELD, 0, 0, 0, 0.05)).toEqual([0, 0, 0, 0.05])
  })

  it('drops one that misses it', () => {
    expect(trimmed(FIELD, -1, 0.5, 1, 0.5)).toBeNull()
    expect(trimmed(FIELD, 0.3, -1, 0.3, 1)).toBeNull()
    expect(trimmed(FIELD, 0.15, 0.2, 0.4, 0)).toBeNull()
  })
})

// a canvas that notes where it is asked to draw
function recorder() {
  const seen: { kind: string; at: number[]; words?: string }[] = []
  const on = {
    beginPath: () => undefined, stroke: () => undefined, fill: () => undefined, save: () => undefined, restore: () => undefined,
    moveTo: (x: number, y: number) => seen.push({ kind: 'from', at: [x, y] }),
    lineTo: (x: number, y: number) => seen.push({ kind: 'to', at: [x, y] }),
    arc: (x: number, y: number, r: number) => seen.push({ kind: 'arc', at: [x, y, r] }),
    translate: (x: number, y: number) => seen.push({ kind: 'move', at: [x, y] }),
    rotate: (a: number) => seen.push({ kind: 'turn', at: [a] }),
    fillText: (words: string) => seen.push({ kind: 'text', at: [], words }),
  } as unknown as Canvas
  return { on, seen }
}

describe('pen', () => {
  it('lays tangents on the picture, up the screen and to its right', () => {
    const { on, seen } = recorder()
    pen(on, FIELD, { x: 400, y: 300, scale: 1000 }, 'monospace').line(0, 0, 0.1, 0.05)
    expect(seen).toEqual([{ kind: 'from', at: [400, 300] }, { kind: 'to', at: [500, 250] }])
  })

  it('turns with the glass, anticlockwise', () => {
    const { on, seen } = recorder()
    pen(on, FIELD, { x: 0, y: 0, scale: 100, turn: Math.PI / 2 }, 'monospace').line(0, 0, 0.1, 0)
    expect(seen[1].at[0]).toBeCloseTo(0)
    expect(seen[1].at[1]).toBeCloseTo(-10)
  })

  it('writes nothing whose middle is off the glass, and cuts a ring that crosses its edge', () => {
    const { on, seen } = recorder()
    const p = pen(on, FIELD, { x: 0, y: 0, scale: 100 }, 'monospace')
    p.text('350', 0.25, 0, 0.01, 'center', 0)
    p.dot(0, 0.2, 0.01)
    expect(seen).toEqual([])
    p.ring(0, 0, 0.05)
    expect(seen).toEqual([{ kind: 'arc', at: [0, 0, 5] }].map((s) => ({ ...s, at: s.at.map((v) => expect.closeTo(v)) })))
    seen.length = 0
    p.ring(0.2, 0, 0.05)
    expect(seen.length).toBeGreaterThan(20)
    for (const s of seen) expect(s.at[0]).toBeLessThanOrEqual(20.0001)
  })

  it('fills a shape that lies wholly on the glass', () => {
    const { on, seen } = recorder()
    const { fill } = pen(on, FIELD, { x: 0, y: 0, scale: 100 }, 'monospace')
    fill!([0, 0, 0.25, 0, 0, 0.1])
    expect(seen).toEqual([])
    fill!([0, 0, 0.1, 0, 0, 0.1])
    expect(seen).toEqual([{ kind: 'from', at: [0, 0] }, { kind: 'to', at: [10, 0] }, { kind: 'to', at: [0, -10] }].map((s) => ({ ...s, at: s.at.map((v) => expect.closeTo(v)) })))
  })

  it('lays each point where the picture puts it, and letters at the size and turn it has there', () => {
    const { on, seen } = recorder()
    const p = pen(on, FIELD, (x, y) => [400 - 1000 * y, 300 - 2000 * x], 'monospace')
    p.line(0, 0, 0.1, 0.05)
    expect(seen).toEqual([{ kind: 'from', at: [400, 300] }, { kind: 'to', at: [350, 100] }].map((s) => ({ ...s, at: s.at.map((v) => expect.closeTo(v)) })))
    seen.length = 0
    p.text('350', 0, 0, 0.01, 'center', 0)
    expect(seen.find((s) => s.kind === 'text')?.words).toBe('350')
    expect(seen.find((s) => s.kind === 'move')?.at.map(Math.round)).toEqual([400, 300])
    expect(seen.find((s) => s.kind === 'turn')?.at[0], 'x runs up the picture there').toBeCloseTo(-Math.PI / 2)
  })
})
