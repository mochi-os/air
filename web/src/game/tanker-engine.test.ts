// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { blank, carry, copied, MOST, noted, phrase, pressing, read, replayed, spoken, WORDS, type State } from './refuelling'

// The engine's half of the tankers: which it lays or takes from a match, where
// each stands in the world, what their crews say to this pilot, and what
// becomes of one that falls. engine.ts cannot be imported (WebGL at module
// scope), so its block is run against stand-ins for the core, the radio and the
// match. AIR_ENGINE_SOURCE points a negative control at a scratch copy.
const engine = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
const first = engine.indexOf('\nconst TANKER="kc30a"')
const last = engine.indexOf('\n// tanker_stand flies')
const block = engine.slice(first, last)
const radio = /\nfunction radio_beside\([^\n]*\n/.exec(engine)?.[0] ?? ''

interface Seen {
  tanker: boolean
  downed: boolean
  pos: THREE.Vector3
  speed: number
  fwd: THREE.Vector3
  name: string
  aircraft: string
  group: THREE.Group
  told: State
}
type Call = Record<string, unknown>

// words is one tanker as the core writes it, heading east.
function words(slot: number, x: number): number[] {
  const w = new Array(WORDS).fill(0)
  w.splice(0, 12, slot, x, 6000, -300, 1, 0, 0, 0, 160, 0, 0, 1)
  w[25] = 1
  return w
}

// PARTS are the functions of the engine's block that the tests call.
const PARTS = ['tankers_begin', 'tankers_step', 'tanker_event', 'tanker_said', 'tanker_fallen', 'tanker_beside', 'tanker_moved', 'tanker_ready', 'tankers_eased'] as const

// world is the engine round the tankers: `flown` is what the core has of them.
function world(options: Record<string, unknown> = {}) {
  const log: unknown[][] = []
  const note =
    (name: string, answer?: unknown) =>
    (...a: unknown[]) => {
      log.push([name, ...a])
      return answer
    }
  const remotes = new Map<number, Seen>()
  const flown: number[][] = []
  const saying: Call[] = []
  const scope: Record<string, unknown> = {
    THREE,
    TANKERS: MOST,
    TANKER_WORDS: WORDS,
    tanker_blank: blank,
    tanker_carry: carry,
    tanker_copied: copied,
    tanker_noted: noted,
    tanker_phrase: phrase,
    tanker_pressing: pressing,
    tanker_read: read,
    tanker_replayed: replayed,
    tanker_spoken: spoken,
    tanker_available: () => true,
    tanker_built: {},
    tanker_data: {},
    TANKER_VOICE: {},
    audio_crew: () => {},
    MULTIPLAYER: false,
    DEV_MODE: false,
    playback: null,
    cfg: { task: 'free', start: 'tanker' },
    airports: [{ x: 1000, z: 2000 }],
    net: null,
    remotes,
    jets_stale: false,
    flight_active: true,
    sim_time: 0,
    scene: new THREE.Scene(),
    ownship: { aircraft: 'fa18c', pos: new THREE.Vector3() },
    uhf: { one: { on: true } },
    buses: { essential: true },
    fed: () => true,
    lost: () => false,
    cheat: () => false,
    airframe: (kind: string) => ({ refuel: kind === 'f22' ? 'receptacle' : 'probe', units: { weight: kind === 'j15t' ? 'kg' : 'lb' } }),
    figure: (v: number) => String(v),
    translate: (key: string, values: Record<string, string> = {}) => key.replace(/\{(\w+)\}/g, (_, k) => values[k]),
    make_state: (pos: THREE.Vector3, fwd: THREE.Vector3, speed: number) => ({ pos, fwd, speed }),
    flight_tanker_lay: note('lay', true),
    flight_tanker_take: note('take'),
    flight_tanker_drop: note('drop'),
    flight_tanker_seat: note('seat'),
    flight_tanker_kind: note('kind'),
    flight_tanker_broken: note('broken'),
    flight_tanker_said: () => saying.splice(0),
    flight_tanker_others: (at: number, jets: { position: { x: number } }[]) => {
      log.push(['others', at, jets.map((j) => ({ ...j }))])
      if (jets.length) jets[0].position.x += 12
    },
    flight_tankers: (_: number, into: Float64Array) => {
      flown.forEach((w, k) => into.set(w, k * WORDS))
      return flown.length
    },
    explosion_at: note('explosion'),
    crash_ownship: note('crash'),
    audio_hit: note('hit'),
    audio_radio: note('radio'),
    notice: note('notice'),
    comm: note('comm', true),
    ...options,
  }
  const run = new Function('scope', `with (scope) { ${radio}${block}\n return { ${PARTS.join(', ')} } }`)(scope) as Record<(typeof PARTS)[number], (...a: unknown[]) => unknown>
  const of = (name: string) => log.filter((l) => l[0] === name).map((l) => l.slice(1))
  return { ...run, scope, remotes, flown, saying, log, of }
}

// match is a session's side of it: this pilot is slot 4, on the blue side.
const match = (extra: Record<string, unknown> = {}) => ({
  MULTIPLAYER: true,
  net: {
    slot: 4,
    teams: new Map([[4, 'blue'], [5, 'red'], [126, 'blue'], [127, 'red']]),
    names: new Map([[126, 'Blue KC-30A'], [127, 'Red KC-30A']]),
    welcome: { spawn: { tankers: [{ slot: 126, track: [[1]], report: [1] }, { slot: 127, track: [[2]], report: [2] }] } },
    slots: () => [5],
    render: () => 10,
    remote: () => null as unknown,
  },
  ...extra,
})

it('takes the whole of the engine\'s block', () => {
  expect([first > 0, last > first]).toEqual([true, true])
})

describe("single player's own tanker", () => {
  it('is laid ten nautical miles north of the runway in free flight', () => {
    const w = world()
    w.tankers_begin()
    expect(w.of('lay')).toEqual([[127, { x: 1000, z: 2000 - 18520, heading: Math.PI / 2 }]])
    expect([w.remotes.get(127)!.tanker, w.remotes.get(127)!.aircraft, w.remotes.get(127)!.name]).toEqual([true, 'kc30a', 'KC-30A'])
  })

  it.each([
    ['in a joust', { cfg: { task: 'joust' } }],
    ['in a replay', { playback: {} }],
    ['to anyone it is not open to', { tanker_available: () => false }],
  ])('is not laid %s, and holds nothing up', (_, options) => {
    const w = world(options)
    w.tankers_begin()
    expect([w.of('lay'), w.remotes.size, w.tanker_ready()]).toEqual([[], 0, true])
  })

  it('stands in the world where the core has it, and is hidden once the core has it no more', () => {
    const w = world()
    w.tankers_begin()
    w.flown.push(words(127, 100))
    w.tankers_step(1 / 60)
    const st = w.remotes.get(127)!
    expect([st.group.visible, st.pos.toArray(), st.group.position.toArray(), st.speed, st.fwd.toArray()]).toEqual([true, [100, 6000, -300], [100, 6000, -300], 160, [1, 0, 0]])
    w.flown.length = 0
    w.tankers_step(1 / 60)
    expect(st.group.visible).toBe(false)
  })

  it('flies on while the pilot is down and the core stands still', () => {
    let down = false
    const w = world({ lost: () => down })
    w.tankers_begin()
    w.flown.push(words(127, 100))
    w.tankers_step(1 / 60)
    down = true
    w.tankers_step(0.5)
    expect(w.remotes.get(127)!.pos.x).toBeCloseTo(180, 6)
  })

  it('falls, and another is laid in its place 300 s later, not before', () => {
    const w = world()
    w.tankers_begin()
    w.flown.push(words(127, 100))
    w.tankers_step(1 / 60)
    w.scope.sim_time = 50
    w.tanker_fallen(127)
    w.tankers_step(1 / 60) // the core's words may still have it for a step
    expect([w.of('drop'), w.of('explosion'), w.remotes.get(127)!.group.visible]).toEqual([[[127]], [[100, 6000, -300]], false])
    w.scope.sim_time = 349
    w.tankers_step(1 / 60)
    expect(w.of('lay').length).toBe(1)
    w.scope.sim_time = 350
    w.tankers_step(1 / 60)
    w.tankers_step(1 / 60)
    expect([w.of('lay').length, w.remotes.get(127)!.group.visible]).toEqual([2, true])
  })
})

describe('flying into it', () => {
  const rammed = (said: Call, options = {}) => {
    const w = world(options)
    w.tankers_begin()
    w.flown.push(words(127, 100))
    w.saying.push({ rammed: 0, ...said })
    w.tankers_step(1 / 60)
    return [w.of('crash').length, w.of('hit').length, w.of('drop').length]
  }
  it('kills the pilot, the tanker or both, as the core judges it', () => {
    expect([rammed({ fatal: true, lost: true }), rammed({ fatal: true, lost: false }), rammed({ fatal: false, lost: true }), rammed({ fatal: false, lost: false })]).toEqual([[1, 0, 1], [1, 0, 0], [0, 1, 1], [0, 1, 0]])
  })
  it('does not kill a pilot who cannot be hurt', () => {
    expect(rammed({ fatal: true, lost: true }, { cheat: (what: string) => what === 'invulnerable' })).toEqual([0, 1, 1])
  })
})

describe("a crew's calls", () => {
  it('reach the pilot they are for, on the screen and spoken', () => {
    const w = world()
    w.tankers_begin()
    w.tanker_said(127, { to: 0, call: 'join' })
    w.tanker_said(127, { to: 3, call: 'join' })
    expect(w.of('comm')).toEqual([['KC-30A: ' + phrase('join')!.key, '#9fd0ff', undefined]])
    expect(w.of('radio')).toEqual([[spoken('join'), pressing('join')]])
  })

  it('give what was passed in his own aircraft’s unit', () => {
    const w = world()
    w.tankers_begin()
    w.tanker_said(127, { to: 0, call: 'echelon', amount: 3810 })
    ;(w.scope.ownship as { aircraft: string }).aircraft = 'j15t'
    w.tanker_said(127, { to: 0, call: 'echelon', amount: 3810 })
    expect(w.of('comm').map(([line]) => line)).toEqual(['KC-30A: MOVE TO THE RIGHT WING, 8400 lb PASSED', 'KC-30A: MOVE TO THE RIGHT WING, 3800 kg PASSED'])
    expect(w.of('radio').map(([said]) => said)).toEqual([spoken('echelon', 0, 3810), spoken('echelon', 0, 3810, 'kg')])
  })

  it.each([
    ['his radio is off', { uhf: { one: { on: false } } }],
    ['the essential bus is dead', { buses: { essential: false } }],
    ['its breaker is out', { fed: () => false }],
  ])('are not heard while %s', (_, options) => {
    const w = world(options)
    w.tankers_begin()
    w.tanker_said(127, { to: 0, call: 'join' })
    expect([w.of('comm'), w.of('radio')]).toEqual([[], []])
  })

  it('come with his broken probe, which only a jet with a probe has', () => {
    const w = world(match())
    w.tanker_event({ slot: 126, snapped: 4 })
    w.tanker_event({ slot: 126, snapped: 5 })
    expect([w.of('broken'), w.of('notice')]).toEqual([[[true]], [['PROBE BROKEN', 5]]])
    const boom = world({ ...match(), ownship: { aircraft: 'f22', pos: new THREE.Vector3() } })
    boom.tanker_event({ slot: 126, snapped: 4 })
    expect([boom.of('broken'), boom.of('notice')]).toEqual([[], []])
  })
})

describe("a match's tankers", () => {
  it('are taken from its welcome, and only his own side\'s gives him fuel', () => {
    const w = world(match())
    w.tankers_begin()
    expect(w.of('seat')).toEqual([[4]])
    expect(w.of('take')).toEqual([[126, { track: [[1]], report: [1], serves: true }], [127, { track: [[2]], report: [2], serves: false }]])
    expect(w.of('lay')).toEqual([])
  })

  it('are told to the core in turn when it flies, if the match spoke of them first', () => {
    const w = world(match({ flight_active: false }))
    w.tanker_event({ slot: 126, track: [[3]] })
    expect(w.of('take')).toEqual([])
    w.scope.flight_active = true
    w.tankers_begin()
    expect(w.of('take').map((t) => t[0])).toEqual([126, 127, 126])
    expect(w.of('take')[2][1]).toEqual({ track: [[3]], serves: true })
    w.tanker_event({ slot: 127, report: [9] })
    expect(w.of('take')[3]).toEqual([127, { report: [9], serves: false }])
  })

  it('have their crew’s calls told to the core for a developer alone, whose stand-in pilot goes by them', () => {
    const calls = [{ to: 4, call: 'behind', fitting: 1 }]
    for (const developer of [false, true]) {
      const w = world({ ...match(), DEV_MODE: developer })
      w.tanker_event({ slot: 126, calls })
      expect(w.of('take')).toEqual(developer ? [[126, { calls, serves: true }]] : [])
    }
  })

  it('that falls is left to the server to replace', () => {
    const w = world(match())
    w.flown.push(words(126, 100))
    w.tankers_step(1 / 60)
    expect(w.remotes.get(126)!.name).toBe('Blue KC-30A')
    w.tanker_fallen(126)
    w.scope.sim_time = 1e6
    w.tankers_step(1 / 60)
    expect([w.of('explosion'), w.of('lay'), w.remotes.get(126)!.group.visible]).toEqual([[], [], false])
  })

  it('has the jets beside it told to the core, and drawn where the core moves them', () => {
    const w = world(match())
    const net = w.scope.net as { remote: (slot: number) => unknown }
    const pose = { alive: true, probe: true, position: [90, 5990, -300], attitude: [1, 0, 0, 0], direction: [1, 0, 0], speed: 150 }
    net.remote = () => pose
    w.flown.push(words(127, 100))
    w.tankers_step(1 / 60)
    const jet = { aircraft: 'fa18c', pos: new THREE.Vector3(90, 5990, -300), group: new THREE.Group() } as unknown as Seen
    w.remotes.set(5, jet)
    w.tanker_beside()
    expect(w.of('kind')).toEqual([[5, 'fa18c']])
    expect(w.of('others')).toEqual([[10 + 1 / 60, [expect.objectContaining({ slot: 5, ready: true, served: true, velocity: { x: 150, y: 0, z: 0 } })]]])
    w.tanker_moved(jet, 5)
    expect(jet.pos.toArray()).toEqual([102, 5990, -300])
    pose.alive = false
    w.tanker_beside()
    expect(w.of('others')[1][1]).toEqual([])
  })

  it('are drawn by the step a server’s correction leaves his own airframe to hide, their hoses and the jets beside them too', () => {
    const w = world(match({ render_offset: new THREE.Vector3(-3, 0.5, 0) }))
    const net = w.scope.net as { remote: (slot: number) => unknown }
    net.remote = () => ({ alive: true, probe: true, position: [90, 5990, -300], attitude: [1, 0, 0, 0], direction: [1, 0, 0], speed: 150 })
    const one = words(127, 100)
    one.splice(26 + 3, 1, 2)
    one.splice(26 + 8, 6, 95, 5995, -320, 70, 5990, -320)
    w.flown.push(one)
    w.tankers_step(1 / 60)
    const jet = { aircraft: 'fa18c', pos: new THREE.Vector3(90, 5990, -300), group: new THREE.Group() } as unknown as Seen
    w.remotes.set(5, jet)
    w.tanker_beside()
    w.tanker_moved(jet, 5)
    const tanker = w.remotes.get(127)!
    for (const _ of [1, 2]) {
      w.tankers_eased() // drawn twice between steps, it stands no further off
      expect(tanker.told.position.toArray()).toEqual([97, 6000.5, -300])
      expect(tanker.told.hoses[0].line.slice(0, 2).map((p) => p.toArray())).toEqual([[92, 5995.5, -320], [67, 5990.5, -320]])
      expect(jet.group.position.toArray()).toEqual([99, 5990.5, -300])
      expect([tanker.pos.x, jet.pos.x]).toEqual([100, 102]) // where they are, for everything but the eye
    }
  })
})

describe('a free flight’s recording', () => {
  // the engine's own line, over every other jet single player has
  const line = /\n\tif\(!MULTIPLAYER\) for\(const \[slot,st\] of remotes\.entries\(\)\)[^\n]*\n/.exec(engine)?.[0] ?? ''
  const lift = (name: string) => new RegExp(`\\nfunction ${name}\\([\\s\\S]*?\\n(?=function |//)`).exec(engine)?.[0] ?? ''
  const told = blank()
  told.boom.pitch = 0.4
  const kept = (net: unknown, ...jets: [number, unknown][]) => {
    const list: unknown[][] = []
    new Function('remotes', 'net', 'MULTIPLAYER', 'tanker_noted', 'add', `${lift('remote_identity')}${lift('remote_data')}${line}`)(new Map(jets), net, false, noted, (...a: unknown[]) => list.push(a))
    return list
  }
  const tanker = { tanker: true, name: 'KC-30A', told, group: { visible: true } }

  it('has its tanker, with its hoses and boom, and none of its drones', () => {
    const list = kept(null, [127, tanker], [200, { drone: {}, name: 'F-22A', group: { visible: true } }])
    expect(list).toEqual([[tanker, 137, 'KC-30A', 'Blue', undefined, noted(told)]])
  })
  it('has none once it is lost', () => {
    expect(line).not.toBe('')
    expect(kept(null, [127, { ...tanker, group: { visible: false } }])).toEqual([])
  })
})
