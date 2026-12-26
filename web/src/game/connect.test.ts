// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { afterEach, describe, expect, it, vi } from 'vitest'

// A pilot can leave while the dial to a match is still under way. The dial
// must then come to nothing: no transport left open and joined, and nothing
// applied to the engine that stopped.

vi.mock('@mochi/web', () => ({ createAppClient: () => ({}) }))
const { connect } = await import('./net')
const { cbor_decode, cbor_encode } = await import('./cbor')
const { frame } = await import('./framing')

// Transport is a stand-in WebTransport: ready when told, a stream whose
// reader never answers (the welcome still in flight) unless it is given an
// opening frame, a writer that is granted credit unless told otherwise, and
// its closes counted.
class Transport {
  static made: Transport[] = []
  static credit = true // the stream takes the join's write
  static opening: Uint8Array | null = null // the server's first frame, or none ever
  closed = 0
  open: () => void = () => {}
  ready = new Promise<void>((resolve) => (this.open = resolve))
  constructor() {
    Transport.made.push(this)
  }
  createBidirectionalStream() {
    let opening = Transport.opening
    const read = () => {
      if (!opening) return new Promise(() => {})
      const value = opening
      opening = null
      return Promise.resolve({ value, done: false })
    }
    return Promise.resolve({
      writable: { getWriter: () => ({ write: () => (Transport.credit ? Promise.resolve() : new Promise(() => {})) }) },
      readable: { getReader: () => ({ read, releaseLock: () => {}, cancel: () => Promise.resolve() }) },
    })
  }
  close() {
    this.closed++
  }
}
;(globalThis as unknown as { WebTransport: unknown }).WebTransport = Transport
afterEach(() => {
  Transport.made = []
  Transport.credit = true
  Transport.opening = null
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

const join = { address: 'https://127.0.0.1:4433', session: 's', name: 'n', server: 'https://127.0.0.1:4433' } as Parameters<typeof connect>[0]
const handlers = { event: () => {}, end: () => {}, close: () => {} } as unknown as Parameters<typeof connect>[1]

describe('a dial the engine abandons', () => {
  it('closes its transport and rejects while the transport is still opening', async () => {
    const quit = new AbortController()
    const dialled = connect(join, handlers, quit.signal)
    quit.abort()
    await expect(dialled).rejects.toThrow()
    expect(Transport.made[0].closed).toBe(1)
  })

  it('closes its transport and rejects while the welcome is in flight', async () => {
    const quit = new AbortController()
    const dialled = connect(join, handlers, quit.signal)
    Transport.made[0].open()
    await new Promise((r) => setTimeout(r, 0)) // through the stream and the join, to the welcome's wait
    quit.abort()
    await expect(dialled).rejects.toThrow()
    expect(Transport.made[0].closed).toBe(1)
  })

  // A server that never grants the stream credit leaves the join's write
  // pending: abandoned there, the dial held its transport open for good.
  it('closes its transport and rejects while the join waits for the stream to take it', async () => {
    Transport.credit = false
    const quit = new AbortController()
    const dialled = connect(join, handlers, quit.signal)
    Transport.made[0].open()
    await new Promise((r) => setTimeout(r, 0)) // through the stream, to the join's write
    quit.abort()
    await expect(dialled).rejects.toThrow()
    expect(Transport.made[0].closed).toBe(1)
  })

  it('fails at the deadline when the stream never takes the join', async () => {
    vi.useFakeTimers()
    Transport.credit = false
    const dialled = connect(join, handlers)
    const failed = expect(dialled).rejects.toThrow('join timeout')
    Transport.made[0].open()
    await vi.advanceTimersByTimeAsync(10000)
    await failed
    expect(Transport.made[0].closed).toBe(1)
  })

  it("lets the map's fetch go and closes its transport when abandoned while the map loads", async () => {
    Transport.opening = frame(cbor_encode({ kind: 'welcome', slot: 1, players: [], spawn: { map: { name: 'midway' } } }))
    const asked: AbortSignal[] = []
    vi.stubGlobal(
      'fetch',
      vi.fn((_url: string, init: RequestInit) => {
        const signal = init.signal as AbortSignal
        asked.push(signal)
        return new Promise((_, reject) => signal.addEventListener('abort', () => reject(signal.reason)))
      })
    )
    vi.spyOn(console, 'warn').mockImplementation(() => {})
    const quit = new AbortController()
    const dialled = connect(join, handlers, quit.signal)
    Transport.made[0].open()
    await vi.waitFor(() => expect(asked).toHaveLength(1)) // the welcome is in, the map on its way
    quit.abort()
    await expect(dialled).rejects.toThrow()
    expect(asked[0].aborted).toBe(true)
    expect(Transport.made[0].closed).toBe(1)
  })

  it('opens nothing when it was abandoned before it began', async () => {
    const quit = new AbortController()
    quit.abort()
    await expect(connect(join, handlers, quit.signal)).rejects.toThrow()
    expect(Transport.made).toHaveLength(0)
  })
})

// engine.ts cannot be imported (WebGL at module scope): net_connect is lifted
// from its source and run against stand-ins.
const engine = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
function lift(name: string): string {
  const start = engine.indexOf(`\nfunction ${name}(`) + 1
  expect(start, name).toBeGreaterThan(0)
  const rest = engine.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  return end ? rest.slice(0, end.index + 1) : rest
}

describe("the engine's dial", () => {
  // dial runs net_connect against a dial the test settles, with the engine
  // stopped (session_over, its signal aborted) before it settles or not
  async function dial(settle: 'resolve' | 'reject', stopped: boolean) {
    let finish: { resolve: (n: unknown) => void; reject: (e: unknown) => void } = { resolve: () => {}, reject: () => {} }
    const pending = new Promise((resolve, reject) => (finish = { resolve, reject }))
    const seen = { left: 0, lounge: 0, notices: [] as string[], joined: null as unknown, situation: 0, filled: 0, cheats: undefined as unknown }
    const quit = new AbortController()
    const world = new Function(
      'pending',
      'seen',
      'signal',
      `let net = null, session_over = false, match_started = 0
       const join = {}, net_event = () => {}, net_end = () => {}
       const net_dial = () => pending
       const lounge_start = () => seen.lounge++, ships_muster = () => {}
       const notice = (s) => seen.notices.push(s), translate = (s) => s
       const apply_own_state = () => {}, arrival = () => {}, apply_model_all = () => {}, assign_loadout = () => {}, loadout = () => {}, magazine = () => 0, update_rails = () => {}, default_master = () => '', default_radar = () => {}
       const sa_reset = () => seen.situation++, dispenser_fill = () => seen.filled++
       const ownship = {}, cfg = {}, TOD = {}, CLOUDS = {}
       let net_waiting = false, weapons_hold = false, weapons_rule = '', master = ''
       let running = true, onExit = null
       ${lift('net_connect')}
       net_connect()
       return { stop() { session_over = true }, get net() { return net }, get cheats() { return cfg.cheats } }`
    )(pending, seen, quit.signal) as { stop(): void; net: unknown; cheats: unknown }
    if (stopped) {
      world.stop()
      quit.abort()
    }
    const n = { leave: () => seen.left++, welcome: { parameters: { cheats: { ammunition: true } } } }
    if (settle === 'resolve') finish.resolve(n)
    else finish.reject(new Error('aborted'))
    await new Promise((r) => setTimeout(r, 0))
    seen.joined = world.net
    seen.cheats = world.cheats
    return seen
  }

  it('leaves a match that answers after the engine stopped, and applies nothing', async () => {
    const seen = await dial('resolve', true)
    expect(seen.left).toBe(1)
    expect(seen.lounge).toBe(0)
    expect(seen.joined).toBeNull()
  })

  it('takes the match it dialled while it runs', async () => {
    const failed = vi.spyOn(console, 'error').mockImplementation(() => {})
    const seen = await dial('resolve', false)
    expect([seen.left, seen.lounge]).toEqual([0, 1])
    expect(seen.joined).not.toBeNull()
    // The welcome runs to its end: the SA page cleared, the dispenser filled
    // for the match's rule, and the creator's cheats taken, nothing thrown.
    expect([seen.situation, seen.filled]).toEqual([1, 1])
    expect(seen.cheats).toEqual({ ammunition: true })
    expect(failed).not.toHaveBeenCalled()
    failed.mockRestore()
  })

  it('reports no failure for a dial it abandoned, and does for one that failed', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    expect((await dial('reject', true)).notices).toEqual([])
    expect((await dial('reject', false)).notices).toEqual(['CONNECTION FAILED'])
  })
})

// Every join broadcast the whole roster to every player, and a few dozen joins
// in one tick filled each player's reliable queue, which the server answers by
// closing the player. The joiner is told every aircraft in its welcome, and
// each newcomer after it comes as a roster event of its own.
describe('the roster a match tells', () => {
  // Live is a stand-in WebTransport for a match that runs: its stream hands
  // over the server's frames once, then waits, and no datagram ever comes.
  class Live {
    static frames: Uint8Array = new Uint8Array(0)
    closed = new Promise<void>(() => {})
    ready = Promise.resolve()
    datagrams = {
      writable: { getWriter: () => ({ write: () => Promise.resolve() }) },
      readable: { getReader: () => ({ read: () => new Promise(() => {}) }) },
    }
    createBidirectionalStream() {
      let opening: Uint8Array | null = Live.frames
      const read = () => {
        if (!opening) return new Promise(() => {})
        const value = opening
        opening = null
        return Promise.resolve({ value, done: false })
      }
      return Promise.resolve({
        writable: { getWriter: () => ({ write: (_chunk: Uint8Array) => Promise.resolve() }) },
        readable: { getReader: () => ({ read, releaseLock: () => {}, cancel: () => Promise.resolve() }) },
      })
    }
    close() {}
  }

  it('names every aircraft flying from the welcome, and each newcomer from its event', async () => {
    const rail = { '1': { fixture: 'rail', stores: ['9m'] } }, pylon = { '5': { fixture: 'pylon', stores: ['tank'] } }
    const welcome = frame(cbor_encode({ kind: 'welcome', slot: 1, players: [{ slot: 1, name: 'me' }], spawn: { roster: [
      { slot: 1, name: 'me', team: 'red', stores: rail },
      { slot: 99, name: 'bot', team: 'blue', stores: pylon },
      'junk',
      { slot: -4, name: 'nobody', team: 'red', stores: rail },
    ] } }))
    const newcomer = frame(cbor_encode({ kind: 'event', tick: 2, event: { kind: 'roster', slot: 2, name: 'late', team: 'blue', stores: rail } }))
    Live.frames = new Uint8Array([...welcome, ...newcomer])
    vi.stubGlobal('WebTransport', Live)
    const net = await connect(join, handlers)
    await vi.waitFor(() => expect(net.names.get(2)).toBe('late'))
    expect([...net.names].sort(([a], [b]) => a - b)).toEqual([[1, 'me'], [2, 'late'], [99, 'bot']])
    expect([...net.teams].sort(([a], [b]) => a - b)).toEqual([[1, 'red'], [2, 'blue'], [99, 'blue']])
    expect(net.racks.get(99)).toEqual(pylon)
    expect(net.racks.get(2)).toEqual(rail)
    expect(net.racksRevision).toBe(3)
    net.leave()
  })

  it('asks for the aircraft chosen, and learns from the roster what each jet is', async () => {
    const written: Uint8Array[] = []
    class Told extends Live {
      createBidirectionalStream() {
        return super.createBidirectionalStream().then((stream) => ({ ...stream, writable: { getWriter: () => ({ write: (chunk: Uint8Array) => (written.push(chunk), Promise.resolve()) }) } }))
      }
    }
    const roster = [{ slot: 1, name: 'me', team: '', aircraft: 'j20', stores: {} }, { slot: 3, name: 'old', team: '', stores: {} }, { slot: 4, name: 'odd', team: '', aircraft: 7, stores: {} }]
    const welcome = frame(cbor_encode({ kind: 'welcome', slot: 1, players: [], spawn: { aircraft: 'j20', roster } }))
    const newcomer = frame(cbor_encode({ kind: 'event', tick: 2, event: { kind: 'roster', slot: 2, name: 'late', team: '', aircraft: 'x'.repeat(500), registration: 'g-abcd <b>', stores: null } }))
    Live.frames = new Uint8Array([...welcome, ...newcomer])
    vi.stubGlobal('WebTransport', Told)
    const net = await connect({ ...join, aircraft: 'j20', registration: 'N22SI' }, handlers)
    await vi.waitFor(() => expect(net.names.get(2)).toBe('late'))
    expect(cbor_decode(written[0].slice(4))).toMatchObject({ kind: 'join', aircraft: 'j20', registration: 'N22SI' })
    expect([...net.kinds]).toEqual([[1, 'j20'], [2, 'x'.repeat(32)]]) // a slot whose type nobody named, or named as no text, has none
    expect([...net.registrations]).toEqual([[1, 'M-OCHI'], [3, 'M-OCHI'], [4, 'M-OCHI'], [2, 'G-ABCDB']]) // held to what one may be, and the standing one where none is told
    const before = net.racksRevision
    net.roster({ slot: 3, name: 'old', team: '', aircraft: 'j20' })
    expect(net.racksRevision).toBe(before + 1) // a jet already drawn is drawn again, though its stores did not change
    net.roster({ slot: 3, name: 'old', team: '', aircraft: 'j20' })
    expect(net.racksRevision).toBe(before + 1)
    net.leave()
  })

  it("reads a hostile server's names, sides, banners and end as the honest server writes them: no control or format character, cut to its limits", async () => {
    const [override, space, isolate] = [0x202e, 0x200b, 0x2066].map((c) => String.fromCodePoint(c)) // a bidi override, a zero-width space, a bidi isolate
    const long = 'V' + override + 'iper' + space + 'x'.repeat(30000), side = isolate + 'blue' + 'e'.repeat(40)
    const welcome = frame(cbor_encode({ kind: 'welcome', slot: 1, players: [{ slot: 3, name: long }], spawn: { team: side, roster: [{ slot: 4, name: long, team: side }] } }))
    const events = [
      { kind: 'roster', slot: 5, name: long, team: side },
      { kind: 'join', slot: 6, name: long },
      { kind: 'chat', slot: 6, name: long, text: override + 'y'.repeat(500), scope: 'all' },
      { kind: 'leave', slot: 6, name: long },
    ].map((event) => frame(cbor_encode({ kind: 'event', tick: 2, event })))
    const end = frame(cbor_encode({ kind: 'end', reason: 'r'.repeat(5000), results: { winner: 3, loser: 1, name: long } }))
    Live.frames = new Uint8Array([...welcome, ...events.flatMap((e) => [...e]), ...end])
    vi.stubGlobal('WebTransport', Live)
    const heard: Record<string, unknown>[] = [], ended: unknown[][] = []
    const net = await connect(join, { event: (e: Record<string, unknown>) => heard.push({ ...e }), end: (reason: string, results: unknown) => ended.push([reason, results]), close: () => {} } as unknown as Parameters<typeof connect>[1])
    await vi.waitFor(() => expect(ended).toHaveLength(1))
    const name = 'Viper' + 'x'.repeat(27)
    expect([net.names.get(3), net.names.get(4), net.names.get(5)]).toEqual([name, name, name])
    expect([net.teams.get(1), net.teams.get(4), net.teams.get(5)]).toEqual(Array(3).fill('blue' + 'e'.repeat(12)))
    expect(heard.map((e) => e.name)).toEqual([name, name, name, name])
    expect(heard[2].text).toBe('y'.repeat(200))
    expect(ended[0]).toEqual(['r'.repeat(32), { winner: 3, loser: 1, name }])
  })
})
