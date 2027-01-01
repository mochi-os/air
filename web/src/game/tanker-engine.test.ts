// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { blank, carry, copied, MOST, noted, phrase, pressing, quit, read, replayed, spoken, WORDS, type State } from './refuelling'
import { apart, hail, meets, sees } from './tanker'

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
const PARTS = ['tanker_replay', 'tanker_smoke', 'tanker_warm', 'tanker_jams', 'tankers_begin', 'tankers_step', 'tanker_event', 'tanker_said', 'tanker_fallen', 'tanker_beside', 'tanker_moved', 'tanker_ready', 'tankers_eased', 'tanker_wear', 'tanker_load', 'tanker_join'] as const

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
    tanker_quit: quit,
    tanker_read: read,
    tanker_replayed: replayed,
    tanker_spoken: spoken,
    tanker_available: () => true,
    tanker_apart: apart,
    tanker_hail: hail,
    tanker_meets: meets,
    tanker_sees: sees,
    tanker_built: {},
    tanker_data: {},
    TANKER_VOICE: {},
    TANKER_LENGTHS: { tanker: 58.8 },
    TANKER_DOT: [0.3, 0.3, 0.3],
    DOT_LIMIT: 2,
    DOT_RANGE: 1000,
    loading: true,
    arrivals: { add: (begin: () => unknown) => log.push(['arrival', begin]) },
    mission_start: () => 'tanker',
    camera: { position: new THREE.Vector3() },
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
    flight_tanker_behind: note('behind', true),
    flight_tanker_apart: note('apart', true),
    flight_get: () => [0.53],
    sync_core: () => {},
    STATE: { engine: 0 },
    IDLE: 0.06,
    FUEL: () => 2000,
    own_aircraft: () => 'fa18c',
    compass: (dx: number, dz: number) => `${String(Math.round((Math.atan2(dx, -dz) * 180) / Math.PI + 360) % 360).padStart(3, '0')}\u00b0`,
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
    explosion_at: (...a: unknown[]) => note('explosion')(...a.slice(0, 4)),
    falling: [] as Record<string, number>[],
    separate_debris: (_: Seen, names: string[], more: unknown[]) => {
      log.push(['debris', names, more])
      for (const _ of more) (scope.falling as object[]).push({})
    },
    burn_trail: (at: THREE.Vector3, level: number) => log.push(['burn', at.toArray(), level]),
    engine_smoke: (at: THREE.Vector3) => log.push(['smoke', at.toArray()]),
    leak_trail: (at: THREE.Vector3, rate: number) => log.push(['leak', at.toArray(), rate]),
    jet_claimed: note('claimed'),
    fall_note: (slot: number, _: unknown, at: unknown, end: unknown) => log.push(['end', slot, at, end]),
    flight_debris_lay: note('strewn'),
    ground_height: () => -1e9,
    playback_jets: new Map(),
    playback_snap: false,
    playback_attitude: () => {},
    tanker_near: new Map(),
    crash_ownship: note('crash'),
    audio_hit: note('hit'),
    jet_heard: note('heard'),
    presenting: true,
    audio_radio: note('radio'),
    notice: note('notice'),
    comm: note('comm', true),
    ...options,
  }
  const run = new Function('scope', `with (scope) { ${radio}${block}\n return { ${PARTS.join(', ')}, wear: (parts) => { tanker_parts = parts }, plain: (object) => { tanker_plain = object } } }`)(scope) as Record<(typeof PARTS)[number] | 'wear' | 'plain', (...a: unknown[]) => unknown>
  const of = (name: string) => log.filter((l) => l[0] === name).map((l) => l.slice(1))
  return { ...run, scope, remotes, flown, saying, log, of }
}

// staged is the engine's choice of what to draw a tanker by, of a size on the
// screen, its stages as tanker_build gives them.
function staged(limits = [40, 2, 2]) {
  const lift = (name: string) => new RegExp(`\nfunction ${name}\\([^]*?\n(?=\\S)`).exec(engine)![0]
  const group = Object.assign(new THREE.Group(), { userData: { stage: 0 } as Record<string, unknown> })
  const shown: number[] = []
  const animated: unknown[] = []
  group.userData.stages = { length: 58.8, limits, reach: 80000, albedo: new THREE.Color(1, 1, 1), show: (i: number) => shown.push(i) }
  const st = { group, tanker: true, told: { lost: 0 } }
  const dots = { setXYZ: () => {}, setXYZW: () => {} }
  const run = new Function('scope', `with (scope) { ${/\nconst STAGES=[^\n]*/.exec(engine)![0]}\n${/\nconst DOT_SIZE=[^\n]*/.exec(engine)![0]}\n${['screen_size', 'stage_for', 'stage_show', 'stage_pass'].map(lift).join('\n')}\n return stage_pass }`)({
    THREE, pod_near: () => Infinity, D2R: Math.PI / 180, camera: { fov: 60 }, AIRCRAFT_MODELS: { fa18c: { length: 17 } }, stage_limits: () => [], presenting: true, apply_anim: (o: unknown) => animated.push(o), stage_dots: {},
    _stage_eye: new THREE.Vector3(), _stage_light: new THREE.Color(1, 1, 1),
  }) as (list: unknown[], n: number, pos: unknown, col: unknown) => number
  const at = (size: number) => {
    group.position.set((58.8 * 1080) / (2 * size * Math.tan(Math.PI / 6)), 0, 0)
    return [run([st], 0, dots, dots), group.userData.stage]
  }
  return { at, st, shown, animated }
}

describe('the stage a tanker is drawn at', () => {
  it('goes by its own length, and tells it only when that changes', () => {
    const w = staged()
    expect([100, 41, 39, 45, 47, 3, 1.9, 2.2, 2.4].map(w.at)).toEqual([[0, 0], [0, 0], [0, 1], [0, 1], [0, 0], [0, 1], [1, 3], [1, 3], [0, 1]]) // and 1.9 pixels long it is a dot, past where a jet's is gone
    expect(w.shown).toEqual([1, 0, 1, 3, 1])
    expect(w.animated).toEqual([]) // it is no jet, to have its surfaces posed afresh
  })

  it('is the whole one while a piece is missing', () => {
    const w = staged()
    w.at(10)
    w.st.told.lost = 1
    expect(w.at(10)).toEqual([0, 0])
  })

  it('is the whole one at every range where none is measured', () => {
    expect([100, 5, 0.5].map(staged([0, 2, 2]).at)).toEqual([[0, 0], [0, 0], [0, 0]])
  })
})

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
    expect([w.tanker_join(), w.of('behind'), w.of('apart')]).toEqual([false, [], []])
  })

  it('has him behind her, closing on her or far off, as he starts, and no other start by her', () => {
    const start = (at: string) => {
      const w = world({ mission_start: () => at })
      w.tankers_begin()
      return { w, joined: w.tanker_join(), laid: w.of('lay')[0][1] as Record<string, unknown>, behind: w.of('behind'), apart: w.of('apart') }
    }
    const behind = start('tanker')
    expect([behind.joined, behind.behind, behind.apart]).toEqual([true, [[127, [-240, -30, -10], 2000]], []])
    expect((behind.w.scope.ownship as { throttle: number }).throttle).toBeCloseTo(0.5)
    const closing = start('closing')
    expect([closing.joined, closing.behind, closing.apart, closing.laid.low, closing.laid.lap]).toEqual([true, [], [[127, apart('closing', 'fa18c'), 2000]], true, undefined])
    const laps = Array.from({ length: 20 }, () => start('distant')).map(({ joined, apart: [[slot, place, fuel]], laid }) => {
      expect([joined, slot, (place as { distance: number }).distance, fuel, laid.low]).toEqual([true, 127, 55560, 2000, undefined])
      return laid.lap as number
    })
    expect(Math.min(...laps)).toBeGreaterThanOrEqual(0)
    expect(Math.max(...laps) - Math.min(...laps)).toBeGreaterThan(0.2) // anywhere on her lap
    const air = start('air')
    expect([air.joined, air.behind, air.apart]).toEqual([false, [], []])
    expect([behind.laid.lap, behind.laid.low, air.laid.lap, air.laid.low]).toEqual([undefined, undefined, undefined, undefined])
  })

  it('calls him once, five seconds after a start far off, with where she is from him, and after no other', () => {
    const heard = (at: string, options: Record<string, unknown> = {}) => {
      const w = world({ mission_start: () => at, ...options })
      w.tankers_begin()
      w.flown.push(words(127, 100)) // at 100, -300: north of him and a little east
      w.tanker_join()
      for (const clock of [0, 4.9, 5, 5.1, 60]) {
        w.scope.sim_time = clock
        w.tankers_step(1 / 60)
        if (clock < 5) expect(w.of('comm')).toEqual([])
      }
      return [w.of('comm').map(([text]) => text), w.of('radio')]
    }
    expect(heard('distant')).toEqual([['KC-30A: AT 20000 ft, 275 kt, BEARING 020° FROM YOU, 30 NM'], [[['at-20000-feet-275-knots', 'bearing-020-30-miles']]]])
    expect(heard('distant', { uhf: { one: { on: false } } })).toEqual([[], []])
    for (const at of ['tanker', 'closing', 'air']) expect(heard(at), at).toEqual([[], []])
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

  it('is waited for in full only behind her, and stands in plain paint, at any range, until her models have come', async () => {
    const start = (at: string) => { const w = world({ mission_start: () => at }); return [w.tanker_ready(), w] as const }
    const [behind, near] = start('tanker')
    expect(behind).toBe(false)
    await new Promise((r) => setTimeout(r, 0))
    expect([near.tanker_ready(), near.of('arrival').length]).toEqual([true, 0]) // a build without her has none to wait for
    const [, away] = start('air')
    await new Promise((r) => setTimeout(r, 0))
    expect(away.tanker_ready()).toBe(true)
    away.scope.loading = false
    away.tankers_begin()
    away.tanker_load(); away.tanker_load()
    expect(away.of('arrival')).toHaveLength(1) // asked for once, in its turn among what comes in flight
    const st = away.remotes.get(127)!, plain = Object.assign(new THREE.Group(), { name: 'plain' })
    away.plain(plain)
    away.tanker_wear(st); away.tanker_wear(st)
    const worn = st.group.children.filter((o) => o.name === 'plain')
    expect([worn.length, worn[0] === plain]).toEqual([1, false])
    const { limits, show } = st.group.userData.stages as { limits: number[]; show: (i: number) => void }
    expect(limits[0]).toBe(Infinity)
    show(3)
    expect(worn[0].visible).toBe(false) // but as a dot
    show(1)
    expect(worn[0].visible).toBe(true)
  })

  it('is ready to draw before she is worn, when she comes in flight', async () => {
    const body = /\nfunction\* tanker_arrive\([^]*?\n(?=\S)/.exec(engine)![0], log: string[] = []
    const run = new Function('log', `let tanker_parts=null, tanker_settled=false; const tanker_spare=[], tanker_missed=()=>{}, drawn={ group:{ visible:true } }, tanker_fetched=async()=>'parts', tanker_build=()=>drawn;
      function* model_ready(group){ log.push('readying, shown '+group.visible); yield; log.push('ready'); }
      ${body} return { arrive:tanker_arrive, now:()=>[tanker_parts,tanker_spare.length,tanker_settled] };`)(log) as { arrive(): Generator<unknown>; now(): unknown[] }
    const work = run.arrive()
    expect(work.next().value).toBe(true) // waiting on her download
    await new Promise((r) => setTimeout(r, 0))
    work.next()
    expect([log, run.now()]).toEqual([['readying, shown false'], [null, 0, false]])
    expect(work.next().done).toBe(true)
    expect([log[1], run.now()]).toEqual(['ready', ['parts', 1, true]])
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
    expect([w.of('drop'), w.of('explosion'), w.remotes.get(127)!.group.visible]).toEqual([[[127]], [[100, 6000, -300, 'air']], false])
    expect([w.of('strewn').length, w.of('end')]).toEqual([1, [[127, null, { fate: 'battle' }]]])
    w.scope.sim_time = 349
    w.tankers_step(1 / 60)
    expect(w.of('lay').length).toBe(1)
    w.scope.sim_time = 350
    w.tankers_step(1 / 60)
    w.tankers_step(1 / 60)
    expect([w.of('lay').length, w.remotes.get(127)!.group.visible]).toEqual([2, true])
  })
})

describe('one shot down', () => {
  const shot = (options = {}) => {
    const w = world(options)
    w.tankers_begin()
    w.flown.push(words(127, 100))
    w.tankers_step(1 / 60)
    w.scope.sim_time = 50
    w.flown[0][25] = 3
    w.saying.push({ fell: 127 })
    w.tankers_step(1 / 60)
    return w
  }
  it('falls in sight, told of once, until it comes down in the sea', () => {
    const w = shot()
    expect([w.of('claimed').length, w.of('drop'), w.of('explosion'), w.remotes.get(127)!.group.visible]).toEqual([1, [], [], true])
    w.flown.length = 0
    w.saying.push({ splashed: 127 })
    w.scope.sim_time = 110
    w.tankers_step(1 / 60)
    expect([w.of('claimed').length, w.of('explosion'), w.of('strewn'), w.of('end'), w.remotes.get(127)!.group.visible]).toEqual([1, [[100, 6000, -300, 'water']], [], [[127, null, { fate: 'sea' }]], false])
    w.scope.sim_time = 349
    w.tankers_step(1 / 60)
    expect(w.of('lay').length).toBe(1)
    w.scope.sim_time = 350 // counted from when it was shot down
    w.tankers_step(1 / 60)
    expect(w.of('lay').length).toBe(2)
  })
  it('burns on the ground where it meets that', () => {
    const w = shot({ ground_height: () => 5990 })
    w.saying.push({ splashed: 127 })
    w.tankers_step(1 / 60)
    expect([w.of('explosion')[0][3], w.of('end')[0][2]]).toEqual(['ground', { fate: 'ground' }])
  })
  it('that has flown home is gone without a sound, and another is there at once', () => {
    const w = world()
    w.tankers_begin()
    w.flown.push(words(127, 100))
    w.tankers_step(1 / 60)
    w.saying.push({ gone: 127 })
    w.tankers_step(1 / 60)
    expect([w.of('lay').length, w.of('explosion'), w.of('claimed'), w.of('end')]).toEqual([2, [], [], []])
  })
})

describe('what a tanker loses', () => {
  const kept = { points: { points: { engines: { left: { exit: [2, -2, -9] }, right: { exit: [2, -2, 9] } } } } }
  const drawn = (fall: string[] = ['piece']) => ({ group: new THREE.Group(), fall: (lost: number) => fall.map((name) => `${name} ${lost}`) })
  const wearing = (w: ReturnType<typeof world>, slot: number) => {
    const st = w.remotes.get(slot)! as Seen & { drawn: unknown }
    st.drawn = drawn()
    return st
  }

  it('falls from it once, and longer and slower than a store does', () => {
    const w = world()
    w.tankers_begin()
    w.flown.push(words(127, 100))
    w.tankers_step(1 / 60)
    wearing(w, 127)
    w.flown[0][26] = 32
    w.tankers_step(1 / 60)
    w.tankers_step(1 / 60)
    w.flown[0][26] = 32 + 128
    w.tankers_step(1 / 60)
    expect(w.of('debris')).toEqual([[[], ['piece 32']], [[], ['piece 128']]])
    expect(w.scope.falling).toEqual([{ age: -75, drag: 0.1 }, { age: -75, drag: 0.1 }])
  })

  it('had gone already for one who joins later: nothing falls', () => {
    const w = world(match())
    w.tankers_begin()
    const first = words(127, 100)
    first[26] = 32
    w.flown.push(first)
    w.tankers_step(1 / 60)
    wearing(w, 127)
    w.tankers_step(1 / 60)
    expect([w.of('debris'), w.remotes.get(127)!.told.lost]).toEqual([[], 32])
  })

  it('falls as the match says it, before the word that it is shot down, and is told to the core', () => {
    const w = world(match())
    w.flown.push(words(127, 100))
    w.tankers_step(1 / 60)
    wearing(w, 127)
    w.tanker_event({ slot: 127, lost: 2 })
    expect([w.of('debris'), w.remotes.get(127)!.told.lost, w.of('take')]).toEqual([[[[], ['piece 2']]], 2, [[127, { lost: 2, serves: false }]]])
    w.flown[0][26] = 2
    w.tankers_step(1 / 60)
    expect(w.of('debris').length).toBe(1)
    w.tanker_event({ slot: 127, lost: 0, track: [[4]] }) // another in its place, whole
    expect([w.of('debris').length, w.remotes.get(127)!.told.lost]).toEqual([1, 0])
  })

  it('leaves fire and smoke at the engine they are in, and fuel at the stump of its wing', () => {
    const w = world()
    w.scope.tanker_parts = null
    const group = new THREE.Group()
    group.position.set(100, 0, 0)
    const trail = (told: object) => {
      w.log.length = 0
      w.tanker_smoke(group, { lost: 0, fires: [0, 0], burning: false, leak: 0, ...told }, { x: 0, y: 0, z: 0 }, 0.1)
      return w.log.map((l) => l.slice(0, 3))
    }
    expect(trail({ fires: [1, 1] })).toEqual([]) // nothing to place it by yet
    w.wear(kept)
    expect(trail({})).toEqual([])
    expect(trail({ fires: [0, 0.5] })).toEqual([['burn', [102, -2, 9], 0.5]])
    expect(trail({ lost: 1 << 8 })).toEqual([['smoke', [102, -2, -9]]])
    expect(trail({ lost: 32, fires: [0.5, 0] })).toEqual([])
    expect(trail({ lost: 2, burning: true, leak: 0.1 })).toEqual([['burn', [95, 0.8, 17], 0.8], ['leak', [95, 0.8, 17], expect.closeTo(0.3)]])
    w.log.length = 0
    w.tanker_smoke(group, { lost: 0, fires: [1, 1], burning: true, leak: 1 }, { x: 0, y: 0, z: 0 }, 0)
    expect(w.log).toEqual([]) // a clock that stands still
  })

  it('has a match’s fires from what its server says of each jet', () => {
    const w = world(match())
    const net = w.scope.net as { remote: (slot: number) => unknown }
    net.remote = () => ({ burn: [0, 0.6], burning: true, leak: 0.2, thrust: 0.5 })
    w.flown.push(words(127, 100))
    w.tankers_step(1 / 60)
    expect(w.remotes.get(127)!.told).toMatchObject({ fires: [0, 0.6], burning: true, leak: 0.2, thrust: 0.5 })
  })

  it('is left out of a replay from the moment it went, and falls only as the clock runs', () => {
    const w = world({ playback: {} })
    const pose = (lost: string) => ({ id: 137, x: 0, y: 0, z: 0, vx: 0, vy: 0, vz: 0, properties: { Lost: lost } })
    w.tanker_replay(pose('0'), 0.1)
    wearing(w, 137)
    w.tanker_replay(pose('32'), 0.1)
    expect(w.of('debris').length).toBe(1)
    w.scope.playback_snap = true
    w.tanker_replay(pose('160'), 0)
    expect([w.of('debris').length, w.remotes.get(137)!.told.lost]).toEqual([1, 160])
  })
})

describe("a heat-seeker at a tanker", () => {
  const go = readFileSync(fileURLToPath(new URL('../../../../../world/games/air/refuel.go', import.meta.url)), 'utf8')
  const aimed = () => {
    const w = world()
    w.wear({ points: { points: { engines: { left: { exit: [2, -2, -9] }, right: { exit: [2, -2, 9] } } } } })
    const told = blank()
    return { w, told, target: { told, pos: new THREE.Vector3(100, 0, 0) } }
  }
  it('goes for the nozzle of the nearer engine that runs', () => {
    const { w, told, target } = aimed()
    const warm = (z: number) => {
      const p = w.tanker_warm({ px: -900, py: 0, pz: z }, target) as THREE.Vector3
      return [p.x, p.y, p.z]
    }
    expect([warm(-50), warm(50)]).toEqual([[2, -2, -9], [2, -2, 9]])
    told.lost = 1 << 5
    expect(warm(-50)).toEqual([2, -2, 9])
    told.lost = 3 << 8
    expect(warm(-50)).toEqual([0, 0, 0])
  })
  it('meets its jammer once, as near and with the odds a match gives', () => {
    const constant = (name: string) => Number(new RegExp(`\\t${name}\\s*= ([\\d.]+)`).exec(go)![1])
    const { w } = aimed()
    const at = { x: 0, y: 0, z: 0 }
    let turned = 0
    for (let shot = 1; shot <= 2000; shot++) {
      const m = { shot, px: constant('jams') + 1, py: 0, pz: 0 }
      expect(w.tanker_jams(m, at)).toBe(false)
      m.px -= 2
      if (w.tanker_jams(m, at)) turned++
      expect(w.tanker_jams(m, at)).toBe(false)
    }
    expect(turned / 2000).toBeGreaterThan(constant('turns') - 0.06)
    expect(turned / 2000).toBeLessThan(constant('turns') + 0.06)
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
    one.splice(32 + 3, 1, 2)
    one.splice(32 + 8, 6, 95, 5995, -320, 70, 5990, -320)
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
