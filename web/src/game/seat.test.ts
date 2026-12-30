// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

import { readFileSync } from 'node:fs'
import * as THREE from 'three'
import { describe, expect, it, vi } from 'vitest'
import type { Fitted, Points } from './cockpit'
import { blank, cautioned, enlarged, feel, fitted, lay, lifted, lit, motion, moved, NAMED, reach, show, strip, touched, worn, write, type Laid } from './seat'
import { CAUTIONS, type Canvas, type Face, type Station, type Symbols, type Touch } from './station'

const engine = readFileSync(new URL('./engine.ts', import.meta.url), 'utf8')

// a pane 0.2 by 0.1 m square to the x axis and facing the pilot aft of it, its corners
// from the top left as he sees it, and a dial beside it
const points = {
  joints: {},
  cockpit: {
    grips: { knob: { centre: [0, 0, 0], size: 1 }, lever: { centre: [0, 0, 0], size: 1 }, cap: { centre: [0, 0, 0], size: 1, on: 'lever' } },
    legends: [
      { joint: 'panel', text: 'FUEL', chinese: '燃油' },
      { joint: 'lever', text: 'GEAR' },
    ],
    screens: { wide: [[1, 0.1, -0.1], [1, 0.1, 0.1], [1, 0, 0.1], [1, 0, -0.1]] },
    dials: { clock: { centre: [1, 0, 0.5], normal: [-1, 0, 0], up: [0, 1, 0], radius: 0.03 } },
  },
} as unknown as Points

const context = () => ({ setTransform: vi.fn(), clearRect: vi.fn(), save: vi.fn(), restore: vi.fn() })
function laid(...faces: Face[]): { list: Laid[]; contexts: ReturnType<typeof context>[] } {
  const contexts: ReturnType<typeof context>[] = []
  const list = lay(
    faces, points,
    (width, height) => {
      const on = context()
      contexts.push(on)
      return { canvas: { getContext: () => on } as unknown as HTMLCanvasElement, tex: new THREE.Texture(), pixels: [width, height], scale: 1 }
    },
    () => new THREE.MeshBasicMaterial({ side: THREE.DoubleSide }),
  )
  for (const f of list) f.mesh.updateMatrixWorld(true)
  return { list, contexts }
}
const face = (more: Partial<Face> = {}): Face => ({ glass: 'wide', width: 400, height: 200, draw: () => {}, ...more })
const sight = (y: number, z: number) => new THREE.Raycaster(new THREE.Vector3(0, y, z), new THREE.Vector3(1, 0, 0))

describe('the displays', () => {
  it('lie on the glass the model gives them, a pane or a dial', () => {
    const { list } = laid(face(), face({ glass: 'clock', round: true, width: 100, height: 100 }))
    expect(list.map((f) => f.mesh.name)).toEqual(['face_wide', 'face_clock'])
    expect(list[0].mesh.position.toArray().map((v) => +v.toFixed(6))).toEqual([0.9995, 0.05, 0]) // half a millimetre off its glass (cockpit.ts pane)
    expect((list[0].mesh.geometry as THREE.PlaneGeometry).parameters).toMatchObject({ width: 0.2, height: 0.1 })
    expect((list[1].mesh.geometry as THREE.CircleGeometry).parameters.radius).toBe(0.03)
  })

  it('refuse a glass the model has not', () => {
    expect(() => laid(face({ glass: 'left' }))).toThrow(/no screen left/)
    expect(() => laid(face({ round: true }))).toThrow(/no dial wide/)
  })

  it('lie on several small glasses together, a piece of one sheet on each', () => {
    const small = { left: [[1, 0.1, -0.1], [1, 0.1, -0.08], [1, 0.08, -0.08], [1, 0.08, -0.1]], tilted: [[1, 0.3, 0.2], [1, 0.3, 0.24], [0.98, 0.28, 0.24], [0.98, 0.28, 0.2]] }
    const other = { ...points, cockpit: { ...points.cockpit, screens: small } } as unknown as Points
    const material = () => new THREE.MeshBasicMaterial({ side: THREE.DoubleSide })
    const canvas = (width: number, height: number) => ({ canvas: {} as HTMLCanvasElement, tex: new THREE.Texture(), pixels: [width, height], scale: 1 })
    const parts = [{ glass: 'left', x: 0, y: 0, width: 100, height: 100 }, { glass: 'tilted', x: 100, y: 50, width: 200, height: 100 }]
    const list = lay([face({ glass: 'keys', parts, touch: () => {} })], other, canvas, material)
    expect(list.map((f) => f.mesh.name)).toEqual(['face_keys'])
    list[0].mesh.updateMatrixWorld(true)
    list[0].level = 1
    const at = (y: number, z: number) => {
      const hit = touched(list, sight(y, z))
      return hit && [Math.round(hit.x), Math.round(hit.y)]
    }
    // The sheet stands GLASS_LIFT (0.5 mm) off each glass: a level sight meets it 1.8 dots further down the one tilted 45 degrees.
    expect([at(0.09, -0.09), at(0.095, -0.095), at(0.29, 0.22), at(0.295, 0.21), at(0.2, 0.05)]).toEqual([[50, 50], [25, 25], [200, 102], [150, 77], null])
    const hit = sight(0.29, 0.22).intersectObject(list[0].mesh)[0]
    expect(hit.point.x).toBeLessThan(0.99) // off its glass, toward the pilot
    expect(hit.normal!.clone().transformDirection(list[0].mesh.matrixWorld).x).toBeLessThan(-0.5)
    expect(() => lay([face({ glass: 'keys', parts: [...parts, { ...parts[0], glass: 'right' }] })], other, canvas, material)).toThrow(/no screen right/)
  })

  it('are drawn as often as they ask, and at once when they light', () => {
    let level = 1
    const draw = vi.fn()
    const { list } = laid(face({ every: 0.1, bright: () => level, draw }))
    const flight = blank()
    expect(show(list, flight, 10)).toBe(1)
    expect(show(list, flight, 10.05)).toBe(0)
    expect(show(list, flight, 10.11)).toBe(1)
    level = 0
    expect(show(list, flight, 11)).toBe(0)
    expect((list[0].mesh.material as THREE.MeshBasicMaterial).color.r).toBe(0)
    level = 0.5
    expect(show(list, flight, 11.01)).toBe(1)
    expect((list[0].mesh.material as THREE.MeshBasicMaterial).color.r).toBe(0.5)
    expect(show(list, flight, 2), 'a clock set back').toBe(1)
    expect(draw).toHaveBeenCalledTimes(4)
  })

  // the frames in which each of some faces is drawn, a frame every `step` seconds from 0
  function drawn(faces: Partial<Face>[], frames: number, step: number, before = (_: number) => {}): number[][] {
    const times: number[][] = faces.map(() => [])
    let frame = 0
    const { list } = laid(...faces.map((one, k) => face({ ...one, draw: () => void times[k].push(frame) })))
    for (; frame < frames; frame++) {
      before(frame)
      show(list, blank(), frame * step)
    }
    return times
  }
  const large = { width: 1000, height: 1000, every: 0.05 }

  it('are drawn one of the large ones a frame, in turn, and the small ones as they ask', () => {
    // twenty frames a second, slower than any of them asks for
    expect(drawn([large, large, large, { every: 0.05 }], 8, 0.06)).toEqual([[0, 1, 4, 7], [0, 2, 5], [0, 3, 6], [0, 1, 2, 3, 4, 5, 6, 7]])
    // sixty-four, enough for them all: none waits more than a frame past its time
    const [a, b, slow] = drawn([{ ...large, every: 1 / 16 }, { ...large, every: 1 / 16 }, { ...large, every: 1 / 4 }], 65, 1 / 64)
    const longest = (times: number[]) => Math.max(...times.slice(1).map((n, k) => n - times[k]))
    expect([longest(a), longest(b), longest(slow)]).toEqual([4, 5, 17])
    expect(a.slice(1).filter((n) => b.includes(n) || slow.includes(n))).toEqual([])
    expect(b.slice(1).filter((n) => slow.includes(n))).toEqual([])
  })

  it('wait for no turn when they ask for every frame, are dials, or stand alone', () => {
    const every = [0, 1, 2, 3]
    expect(drawn([large, { ...large, every: undefined }, { ...large, reflective: true }], 4, 0.06)).toEqual([every, every, every])
  })

  it('wait for no turn when they light', () => {
    let level = 0
    const times = drawn([large, { ...large, bright: () => level }, { ...large, bright: () => level }], 4, 0.06, (frame) => { level = frame < 2 ? 0 : 1 })
    expect(times).toEqual([[0, 1, 2, 3], [2], [2]])
  })

  it('are drawn in their own dots, whatever the canvas has', () => {
    const { list, contexts } = laid(face())
    list[0].scale = 4
    show(list, blank(), 0)
    expect(contexts[0].setTransform).toHaveBeenCalledWith(4, 0, 0, 4, 0, 0)
    expect(contexts[0].clearRect).toHaveBeenCalledWith(0, 0, 400, 200)
  })

  it('leave a reflective face to the light on it', () => {
    const { list } = laid(face({ reflective: true, bright: () => 0 }))
    expect(show(list, blank(), 0)).toBe(1)
    expect((list[0].mesh.material as THREE.MeshBasicMaterial).color.r).toBe(1)
  })

  it('fill a window as far as their shape lets them', () => {
    expect(fitted(face(), 1000, 1000, 0.8)).toEqual({ x: 100, y: 300, width: 800, height: 400 })
    expect(fitted(face(), 1000, 200, 0.8)).toEqual({ x: 340, y: 20, width: 320, height: 160 })
  })
})

describe('a hand on a display', () => {
  const pressed: [number, number, Touch, number][] = []
  const touch = (x: number, y: number, phase: Touch, way: number) => void pressed.push([Math.round(x), Math.round(y), phase, way])

  it('lands where the line of sight meets it, from the top left', () => {
    const { list } = laid(face({ touch }))
    show(list, blank(), 0)
    const at = touched(list, sight(0.075, -0.05))!
    expect([Math.round(at.x), Math.round(at.y)]).toEqual([100, 50])
    expect(touched(list, sight(0.2, 0))).toBeNull()
  })

  it('finds nothing on one that is dark or takes no touch', () => {
    const dark = laid(face({ touch, bright: () => 0 })).list
    show(dark, blank(), 0)
    expect(touched(dark, sight(0.05, 0))).toBeNull()
    const plain = laid(face()).list
    show(plain, blank(), 0)
    expect(touched(plain, sight(0.05, 0))).toBeNull()
  })

  it('is told down, moved and up on the one face, and up once', () => {
    pressed.length = 0
    const { list } = laid(face({ touch }), face({ touch }))
    const hand = reach({ laid: list[0], x: 10, y: 20 }, -1)
    moved(hand, { laid: list[0], x: 30, y: 40 })
    moved(hand, { laid: list[1], x: 90, y: 90 })
    moved(hand, null)
    lifted(hand)
    lifted(hand)
    expect(pressed).toEqual([[10, 20, 'down', -1], [30, 40, 'move', -1], [30, 40, 'up', -1]])
  })

  it('lets a held control go once', () => {
    const release = vi.fn()
    const hand = { face: null, release, way: 1, x: 0, y: 0 }
    lifted(hand)
    lifted(hand)
    expect(release).toHaveBeenCalledTimes(1)
  })
})

describe('the symbols', () => {
  const recorded = () => {
    const moves: [number, number][] = []
    const on = new Proxy({ globalAlpha: 0.5 } as Record<string, unknown>, {
      get: (o, k) => (k in o ? o[k as string] : (...a: number[]) => void ((k === 'moveTo' || k === 'lineTo') && moves.push([a[0], a[1]]))),
    })
    return { on: on as unknown as Canvas, moves, seen: on as { globalAlpha: number; strokeStyle?: string } }
  }
  // the picture: 1000 px to a unit of tangent, looking north
  const land = (d: { x: number; y: number; z: number }): [number, number] | null => (d.z < 0 ? [(1000 * d.x) / -d.z, (-1000 * d.y) / -d.z] : null)
  const symbols = (more: Partial<Symbols> = {}): Symbols => ({ field: { left: -0.2, right: 0.2, bottom: -0.2, top: 0.2 }, draw: (p) => p.line(0, 0, 0.1, 0.1), ...more })

  it('stand on the jet for a glass and on the head for a helmet', () => {
    const flight = blank()
    flight.head = { forward: { x: 1, y: 0, z: 0 }, right: { x: 0, y: 0, z: 1 }, up: { x: 0, y: 1, z: 0 } }
    const glass = recorded()
    write(glass.on, symbols(), flight, false, land, '#0f0', 'x')
    expect(glass.moves.map((p) => p.map((v) => Math.round(v) || 0))).toEqual([[0, 0], [100, -100]])
    const helmet = recorded()
    write(helmet.on, symbols(), flight, true, land, '#0f0', 'x')
    expect(helmet.moves[0].every(Number.isFinite), 'straight abeam is no place on a picture looking north').toBe(false)
  })

  it('are drawn larger than life about their middle where the picture asks', () => {
    const large = recorded(), told: number[] = []
    write(large.on, symbols({ legible: { letter: 0.008, middle: -0.05 }, draw: (p, _f, scale) => { told.push(scale); p.line(0, -0.05, 0.1, 0.05) } }), blank(), false, land, '#0f0', 'x', 2)
    expect(large.moves.map((p) => p.map((v) => Math.round(v) || 0))).toEqual([[0, 50], [200, -150]])
    expect(told).toEqual([2])
  })

  it('stand in the HUD view with their capitals 12 px high, whatever the zoom, within the picture', () => {
    const glass = symbols({ field: { left: -0.27, right: 0.27, bottom: -0.283, top: 0.162 }, legible: { letter: 0.00803, middle: -0.0577 } })
    const focal = (high: number, field: number) => high / 2 / Math.tan((field * Math.PI) / 360)
    for (const [high, field] of [[1000, 60], [1000, 40], [1300, 60]]) expect(enlarged(glass, high, focal(high, field)) * 0.00803 * focal(high, field)).toBeCloseTo(12, 9)
    expect(enlarged(glass, 2200, focal(2200, 60))).toBe(1) // large enough at life size
    expect(enlarged(glass, 1000, focal(1000, 15))).toBe(1)
    for (const high of [400, 760]) {
      const f = focal(high, 60), scale = enlarged(glass, high, f), foot = f * (-0.0577 - (0.283 - 0.0577) * scale)
      expect(scale).toBeGreaterThan(1)
      expect(foot).toBeCloseTo(-0.85 * high / 2, 6)
    }
    expect(enlarged(symbols(), 1000, focal(1000, 60))).toBe(1) // one that does not say how
  })

  it('are dimmed over what they are drawn on, and at nothing not drawn', () => {
    const half = recorded()
    let within = 0
    write(half.on, symbols({ bright: () => 0.5, colour: '#abc', draw: () => { within = half.seen.globalAlpha } }), blank(), false, land, '#0f0', 'x')
    expect(within).toBe(0.25)
    expect(half.seen.strokeStyle).toBe('#abc')
    const draw = vi.fn()
    write(recorded().on, symbols({ bright: () => 0, draw }), blank(), false, land, '#0f0', 'x')
    expect(draw).not.toHaveBeenCalled()
  })
})

describe('the cautions', () => {
  it('are all named, and each word the engine raises stands for one', () => {
    const named = new Set(Object.values(NAMED).flat())
    expect(CAUTIONS.filter((name) => !named.has(name))).toEqual([])
    for (const name of named) expect(CAUTIONS).toContain(name)
    const lift = (name: string) => {
      const from = engine.indexOf(`\nfunction ${name}(`)
      expect(from, name).toBeGreaterThan(0)
      return engine.slice(from + 1, engine.indexOf('\nfunction ', from + 1))
    }
    const raised = [...lift('cautions_update').matchAll(/push\("([^"]+)"/g)].map((m) => m[1])
    expect(raised.length).toBeGreaterThan(15)
    expect(raised.filter((words) => !NAMED[words])).toEqual([])
  })

  it('come once each, at the level they first came at', () => {
    const into: ReturnType<typeof blank>['cautions'] = [{ name: 'canopy', level: 'caution' }]
    cautioned(into, [['FLAMEOUT', 'warning'], ['L FLAMEOUT', 'caution'], ['BINGO', 'caution'], ['NO SUCH', 'caution']])
    expect(into).toEqual([{ name: 'flameout_left', level: 'warning' }, { name: 'flameout_right', level: 'warning' }, { name: 'fuel_bingo', level: 'caution' }])
  })
})

describe('the cockpit as this pilot has it', () => {
  const station = (more: Partial<Station> = {}): Station => ({ wires: {}, faces: [], ...more }) as Station

  it('is lettered in his language, without what the aircraft has not', () => {
    const chinese = worn(points, station(), 'chinese').cockpit
    expect(chinese.legends!.map((l) => l.text)).toEqual(['燃油', 'GEAR'])
    const less = worn(points, station({ hidden: ['lever'] }), 'english').cockpit
    expect(Object.keys(less.grips)).toEqual(['knob'])
    expect(less.legends!.map((l) => l.text)).toEqual(['FUEL'])
    expect(Object.keys(points.cockpit.grips), 'the model’s own file is left alone').toHaveLength(3)
  })

  it('draws nothing of a part it has not, whatever moves it', () => {
    const lever = new THREE.Object3D(), knob = new THREE.Object3D()
    const f = { root: new THREE.Group(), nodes: new Map([['lever', lever], ['knob', knob]]), posed: [{ name: 'lever' }, { name: 'knob' }] } as unknown as Fitted
    strip(f, station({ hidden: ['lever'] }))
    expect(lever.scale.x).toBeLessThan(1e-3)
    expect(knob.scale.x).toBe(1)
    expect(f.posed.map((p) => p.name)).toEqual(['knob'])
  })

  it('lights the lamps it says, and only those', () => {
    const set = new Set(['old'])
    expect([...lit(set, station({ lamps: () => ['gear', 'hook'] }), blank())]).toEqual(['gear', 'hook'])
    expect([...lit(set, station(), blank())]).toEqual([])
  })
})

describe('what the pilot feels', () => {
  it('is how his speed changes, and nothing of being put somewhere else', () => {
    const m = motion()
    for (let i = 0; i <= 120; i++) feel(m, i / 60, 0, 0, (-20 * i) / 60)
    expect(m.felt.z).toBeCloseTo(-20, 1)
    expect(feel(m, 2, 0, 0, -40), 'the same instant again').toMatchObject({ x: 0, y: 0 })
    expect(m.felt.z).toBeCloseTo(-20, 1)
    expect(feel(m, 60, 200, 0, 0)).toEqual({ x: 0, y: 0, z: 0 })
    expect(feel(m, 1, 0, 0, 0)).toEqual({ x: 0, y: 0, z: 0 })
  })
})

describe('the record a cockpit reads', () => {
  it('has every part of it filled by the engine', () => {
    const from = engine.indexOf('\nfunction station_fill('), to = engine.indexOf('\n// ---- what a station does to the game ----')
    expect(from).toBeGreaterThan(0)
    expect(to).toBeGreaterThan(from)
    const text = engine.slice(from, to)
    const missing: string[] = []
    const whole = new Set(['body', 'head', 'cautions']) // filled by a helper that takes the part
    for (const [key, value] of Object.entries(blank())) {
      if (whole.has(key)) { if (!new RegExp(`\\(f\\.${key},`).test(text)) missing.push(key); continue }
      if (!new RegExp(`\\bf\\.${key}\\b`).test(text)) { missing.push(key); continue }
      if (value && typeof value === 'object' && !Array.isArray(value)) {
        for (const part of Object.keys(value)) {
          const held = new RegExp(`\\bf\\.${key}\\.${part}\\s*=`).test(text)
          const alias = new RegExp(`const [^;]*\\b(\\w+)=f\\.${key}\\b`).exec(text)?.[1]
          if (!held && !(alias && new RegExp(`\\b${alias}\\.${part}\\s*=`).test(text))) missing.push(`${key}.${part}`)
        }
      }
    }
    expect(missing).toEqual([])
  })
})
