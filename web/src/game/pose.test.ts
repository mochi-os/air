// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, it, expect, vi } from 'vitest'

// net.ts reaches @mochi/web for the lobby REST client, which drags in the
// Lingui macro chain. The pose decode under test never touches it.
vi.mock('@mochi/web', () => ({ createAppClient: () => ({}) }))

const { Net, local } = await import('./net')
type Net = InstanceType<typeof Net>

// The server's 40-byte pose record (world/games/air/air.go, func pose): slot,
// position f32x3, ..., flags at 26, both engine fires in byte 29 (fifteenths,
// the left high), his sideslip at 30, leak at 31, the radar emitter at 34
// (#30), the gun expenditure at 35 (#163), his alpha and g at 37/38
// (#164) and the wire his hook holds at 39. Only the fields this test asserts
// on are filled; the rest stay zero.
const RECORD = 40
function pose(options: {
  slot: number
  alive?: boolean
  burning?: boolean
  jamming?: boolean
  guiding?: boolean
  fire?: [number, number]
  leak?: number
  emitter?: number
  target?: number
  spent?: number
  aoa?: number
  load?: number
  beta?: number
  wire?: number
  brake?: number
  direction?: [number, number, number]
  speed?: number
}): Uint8Array {
  const b = new Uint8Array(RECORD)
  const v = new DataView(b.buffer)
  v.setUint8(0, options.slot)
  const [dx, dy, dz] = options.direction ?? [127, 0, 0] // the flight path, an int8 a component
  v.setInt8(21, dx)
  v.setInt8(22, dy)
  v.setInt8(23, dz)
  v.setUint16(24, Math.round((options.speed ?? 0) * 10), true)
  let flags = 0
  if (options.alive ?? true) flags |= 1
  flags |= 16 // pilot alive
  if (options.burning) flags |= 32
  if (options.jamming) flags |= 64 // #31: the radiating-jammer bit
  if (options.guiding) flags |= 128 // #241: his STT guiding a round at the slot he holds
  v.setUint8(26, flags)
  v.setUint8(28, options.brake ?? 0) // the speed brake in seven bits, his refuelling probe in the eighth
  const fire = (level: number) => Math.ceil(level * 15) // rounded up, as the server does
  v.setUint8(29, (fire(options.fire?.[0] ?? 0) << 4) | fire(options.fire?.[1] ?? 0))
  v.setInt8(30, options.beta ?? 0) // sideslip, whole degrees
  v.setUint8(31, Math.round((options.leak ?? 0) * 10))
  const target = options.target ?? -1
  v.setUint8(34, target >= 0 ? 0x80 | target : (options.emitter ?? 0)) // STT on a slot sets the high bit
  v.setUint16(35, options.spent ?? 0, true)
  v.setInt8(37, options.aoa ?? 0) // #164: alpha, whole degrees
  v.setInt8(38, Math.round((options.load ?? 0) * 10)) // #164: g at a tenth
  v.setUint8(39, options.wire ?? 0) // the caught wire, from 1; 0 on none
  return b
}

function concat(list: Uint8Array[]): Uint8Array {
  const out = new Uint8Array(list.length * RECORD)
  list.forEach((p, i) => out.set(p, i * RECORD))
  return out
}

// A session with the decode path reachable and no live transport: the
// constructor only stores its arguments.
function session(slot: number) {
  const s = new Net({} as WebTransport, {})
  ;(s as unknown as { slot: number }).slot = slot
  return s
}

function feed(s: Net, blob: Uint8Array, tick = 60) {
  ;(s as unknown as { handle(m: Record<string, unknown>): void }).handle({
    kind: 'poses',
    blob,
    tick,
  })
}

// A pilot who leaves goes at once (#462): his last pose, alive even when he was
// already lost, drew his jet for the two seconds it took to age out.
describe('a pilot who leaves', () => {
  const leave = (s: Net, slot: unknown) =>
    (s as unknown as { handle(m: Record<string, unknown>): void }).handle({ kind: 'event', tick: 61, event: { kind: 'leave', slot, name: 'x' } })
  it('is listed, drawn and heard no more, and nobody else goes with him', () => {
    const s = session(3)
    feed(s, concat([pose({ slot: 3 }), pose({ slot: 7 }), pose({ slot: 8 })]))
    s.remote(7) // its glide is kept from here
    expect([s.slots().sort(), [...s.emitters.keys()].sort()]).toEqual([[7, 8], [3, 7, 8]])
    leave(s, 7)
    expect([s.slots(), s.remote(7), [...s.emitters.keys()].sort()]).toEqual([[8], null, [3, 8]])
    expect((s as unknown as { glide: Map<number, unknown> }).glide.has(7)).toBe(false)
    leave(s, 'x')
    expect(s.slots()).toEqual([8])
  })

  it('takes his side, his Link 16 status, his name, his rails and his tally with him, and nobody else\'s', () => {
    const s = session(3)
    const handle = (event: Record<string, unknown>) => (s as unknown as { handle(m: Record<string, unknown>): void }).handle({ kind: 'event', tick: 61, event })
    for (const slot of [7, 8]) {
      handle({ kind: 'roster', slot, name: 'p' + slot, team: 'blue', stores: { '1': { fixture: 'rail', stores: ['9m'] } } })
      handle({ kind: 'status', slot, link: true, tracks: [9] })
    }
    handle({ kind: 'kill', slot: 9, by: 7 })
    handle({ kind: 'kill', slot: 9, by: 8 })
    const tallies = (s as unknown as { tallies: Map<number, unknown> }).tallies
    leave(s, 7)
    expect([s.teams.has(7), s.statuses.has(7), s.names.has(7), s.racks.has(7), tallies.has(7)]).toEqual([false, false, false, false, false])
    expect([s.teams.has(8), s.statuses.has(8), s.names.has(8), s.racks.has(8), tallies.has(8)]).toEqual([true, true, true, true, true])
  })
})

describe('a jet refuelling', () => {
  it('shows its probe by the top bit of the speed brake, and the brake without it', () => {
    const s = session(3)
    feed(s, concat([pose({ slot: 3 }), pose({ slot: 7, brake: 127 }), pose({ slot: 8, brake: 128 }), pose({ slot: 9, brake: 255 })]))
    expect([7, 8, 9].map((slot) => [s.remote(slot)?.probe, s.remote(slot)?.speedbrake])).toEqual([[false, 1], [true, 0], [true, 1]])
  })
})

describe('self pose', () => {
  it('surfaces the ownship damage the cockpit annunciates (#40)', () => {
    const s = session(3)
    feed(
      s,
      concat([
        pose({ slot: 3, fire: [0.6, 0], burning: true, leak: 1.5 }), // self first, as the server packs it
        pose({ slot: 7 }),
      ])
    )
    const mine = s.own()
    expect(mine).not.toBeNull()
    expect(mine!.burn[0]).toBeCloseTo(0.6, 1)
    expect(mine!.burn[1]).toBe(0)
    expect(mine!.burning).toBe(true)
    expect(mine!.leak).toBeCloseTo(1.5, 1)
  })

  it('is null before any pose arrives, and never picks up another slot', () => {
    const s = session(3)
    expect(s.own()).toBeNull()
    feed(s, concat([pose({ slot: 7, fire: [1, 1], burning: true, leak: 2 })]))
    expect(s.own()).toBeNull() // slot 7 is not us: their fire must not light our cockpit
  })

  it('an undamaged own pose annunciates nothing', () => {
    const s = session(0)
    feed(s, concat([pose({ slot: 0 })]))
    const mine = s.own()!
    expect(mine.burn).toEqual([0, 0])
    expect(mine.burning).toBe(false)
    expect(mine.leak).toBe(0)
  })

  it('lights a fire the server rounded up from the faintest flame, on the engine it is in', () => {
    const s = session(2)
    feed(s, concat([pose({ slot: 2, fire: [0, 0.01] })]))
    const mine = s.own()!
    expect(mine.burn[0]).toBe(0)
    expect(mine.burn[1]).toBeGreaterThan(0) // the right engine's FIRE light reads anything above zero
  })

  it('reads his sideslip either way, whole degrees', () => {
    const s = session(4)
    feed(s, concat([pose({ slot: 4, beta: 7 }), pose({ slot: 5, beta: -12 })]))
    expect(s.own()!.beta).toBe(7)
    expect(s.remote(5)!.beta).toBe(-12)
  })

  it('follows the newest sample as the fire grows', () => {
    const s = session(1)
    feed(s, concat([pose({ slot: 1, fire: [0.2, 0] })]), 60)
    feed(s, concat([pose({ slot: 1, fire: [0.9, 0], burning: true })]), 120)
    const mine = s.own()!
    expect(mine.burn[0]).toBeCloseTo(0.9, 1)
    expect(mine.burning).toBe(true)
  })

  // Cross-language contract: these bytes are the real server encoder's
  // (world/games/air/air.go func pose) for the jet Go's TestPoseGolden builds,
  // which asserts the same bytes. If either side's layout drifts, one of the
  // two tests fails.
  it('decodes the bytes the server actually produces', () => {
    const golden = Uint8Array.from(
      '005b7ec23db7cd043dbb2008bceb7eae008a05950f7f0000d00731330093050f000000f0000e4002'
        .match(/../g)!
        .map((h) => parseInt(h, 16))
    )
    expect(golden.length).toBe(RECORD)
    const s = session(0)
    feed(s, golden)
    const mine = s.own()!
    expect(mine.burn[0]).toBeCloseTo(0.6, 3) // 9 fifteenths, the high half of byte 29
    expect(mine.burn[1]).toBeCloseTo(0.2, 3) // 3 fifteenths, the low half
    expect(mine.burning).toBe(true)
    expect(mine.leak).toBeCloseTo(1.5, 2)
    expect(mine.alive).toBe(true)
    expect(mine.spent).toBe(240) // the uint16 at 35, from the same encoder run
    expect(mine.beta).toBe(5) // byte 30: the flow from his right
    expect(mine.aoa).toBe(14) // byte 37 (#164)
    expect(mine.g).toBeCloseTo(6.4, 3) // byte 38 (#164)
    expect(mine.wire).toBe(2) // byte 39: the core's wire index 1, counted from 1
  })

  it('leaves remote decoding alone', () => {
    const s = session(0)
    feed(
      s,
      concat([
        pose({ slot: 0 }),
        pose({ slot: 5, fire: [0.4, 0.4], burning: true }),
      ])
    )
    expect(s.slots()).toContain(5)
    expect(s.slots()).not.toContain(0) // your own jet is never drawn from the wire
  })
})

// #164: the two channels a debrief cannot reconstruct from the pose stream.
// They are the reason the record grew from 37 to 39 bytes; the stride is NOT
// guarded by the protocol byte, so a server that disagrees misparses silently.
describe('alpha and load (#164)', () => {
  it('reads his alpha and g off bytes 37 and 38', () => {
    const s = session(0)
    feed(
      s,
      concat([pose({ slot: 0 }), pose({ slot: 3, aoa: 14, load: 6.4 })])
    )
    expect(s.remote(3)!.aoa).toBe(14)
    expect(s.remote(3)!.g).toBeCloseTo(6.4, 3)
  })

  it('keeps a pushover negative rather than reading it as a hard pull', () => {
    const s = session(0)
    feed(
      s,
      concat([pose({ slot: 0 }), pose({ slot: 3, aoa: -5, load: -1.3 })])
    )
    expect(s.remote(3)!.aoa).toBe(-5)
    expect(s.remote(3)!.g).toBeCloseTo(-1.3, 3)
  })
})

// How hard his engines work, in one byte: his contrail is drawn and his jet
// heard by it.
describe('power', () => {
  it('reads dry power to 127 and reheat above it', () => {
    const told = [0, 64, 127, 128, 191, 255].map((byte) => {
      const s = session(0)
      const b = pose({ slot: 3 })
      b[27] = byte
      feed(s, concat([pose({ slot: 0 }), b]))
      return [s.remote(3)!.power, s.remote(3)!.reheat]
    })
    expect(told.map(([power]) => Math.round(power * 100))).toEqual([0, 50, 100, 100, 100, 100])
    expect(told.map(([, reheat]) => Math.round(reheat * 100))).toEqual([0, 0, 0, 1, 50, 100])
  })
})

// The wire a remote's hook holds: his client drags it into a V under his
// hook and swings the hook to its pull, as the pilot's own does from his core.
describe('caught wire', () => {
  it('reads the wire his hook holds off byte 39, counted from 1', () => {
    const s = session(0)
    feed(
      s,
      concat([pose({ slot: 0 }), pose({ slot: 3, wire: 3 }), pose({ slot: 4 })])
    )
    expect(s.remote(3)!.wire).toBe(3)
    expect(s.remote(4)!.wire).toBe(0) // off every wire
  })
})

describe('emitters (#30)', () => {
  it("reads each slot's radar state from byte 34 — the RWR's feed", () => {
    const s = session(0)
    feed(
      s,
      concat([
        pose({ slot: 0 }),
        pose({ slot: 3, emitter: 2, target: 0 }), // slot 3 has us locked
        pose({ slot: 5, emitter: 1 }), // slot 5 is searching
      ])
    )
    expect(s.emitters.get(3)).toEqual({ mode: 2, target: 0, guiding: false })
    expect(s.emitters.get(5)).toEqual({ mode: 1, target: -1, guiding: false })
    expect(s.emitters.get(0)).toEqual({ mode: 0, target: -1, guiding: false })
  })
  it('names any slot, a server bot from 99 down included', () => {
    const s = session(0)
    feed(
      s,
      concat([
        pose({ slot: 0, emitter: 2, target: 99 }), // our STT on the bot at 99
        pose({ slot: 99, emitter: 2, target: 0 }), // and its on us
        pose({ slot: 4, emitter: 2 }), // STT holding nothing
      ])
    )
    expect(s.emitters.get(0)).toEqual({ mode: 2, target: 99, guiding: false })
    expect(s.emitters.get(99)).toEqual({ mode: 2, target: 0, guiding: false })
    expect(s.emitters.get(4)).toEqual({ mode: 2, target: -1, guiding: false })
  })
  it('a later record replaces the state — a broken lock goes quiet', () => {
    const s = session(0)
    feed(s, concat([pose({ slot: 3, emitter: 2, target: 0 })]), 60)
    feed(s, concat([pose({ slot: 3, emitter: 1 })]), 120)
    expect(s.emitters.get(3)).toEqual({ mode: 1, target: -1, guiding: false })
  })
  // The flags' high bit (#241): his STT is guiding a round of his at the slot it
  // holds, which that slot's RWR flashes for. A bit with no lock beside it is
  // read as nothing: there is no one it could be guiding a round at.
  it('reads the guiding bit beside an STT, and only beside one', () => {
    const s = session(0)
    feed(s, concat([pose({ slot: 3, emitter: 2, target: 0, guiding: true }), pose({ slot: 5, emitter: 1, guiding: true }), pose({ slot: 6, emitter: 2, target: 0 })]))
    expect(s.emitters.get(3)).toEqual({ mode: 2, target: 0, guiding: true })
    expect(s.emitters.get(5)).toEqual({ mode: 1, target: -1, guiding: false })
    expect(s.emitters.get(6)).toEqual({ mode: 2, target: 0, guiding: false })
  })
})

describe('jamming (#31)', () => {
  it('reads the radiating-jammer bit from the flags byte', () => {
    const s = session(0)
    feed(s, concat([pose({ slot: 3, jamming: true }), pose({ slot: 5 })]))
    expect(s.remote(3)?.jamming).toBe(true)
    expect(s.remote(5)?.jamming).toBe(false)
  })
})

describe('gun expenditure (#163)', () => {
  // A remote used to record as position and attitude alone, so a debrief of
  // the first human-versus-human match could not say whether the opponent had
  // fired - he emptied all 578 rounds and the file showed nothing. The trigger
  // flag alone cannot answer it: at a 20 Hz snapshot rate a 100 rounds/s belt
  // falls between samples.
  it("reads each aircraft's cumulative rounds off the record tail", () => {
    const s = session(0)
    feed(
      s,
      concat([pose({ slot: 0, spent: 40 }), pose({ slot: 3, spent: 578 })])
    )
    expect(s.own()!.spent).toBe(40)
    expect(s.remote(3)!.spent).toBe(578)
  })

  it('steps with the bursts and never runs backwards', () => {
    const s = session(0)
    feed(s, concat([pose({ slot: 3, spent: 120 })]), 60)
    expect(s.remote(3)!.spent).toBe(120)
    feed(s, concat([pose({ slot: 3, spent: 245 })]), 120)
    expect(s.remote(3)!.spent).toBe(245) // the step IS the burst: 125 rounds between snapshots
  })

  it("a jet that has not fired reports zero, not the neighbour's belt", () => {
    const s = session(0)
    feed(s, concat([pose({ slot: 3, spent: 578 }), pose({ slot: 5 })]))
    expect(s.remote(5)!.spent).toBe(0)
  })
})

// His velocity is his flight path times his speed: the pose's direction, which
// sits off his nose by his alpha and his crab. The gunsight's lead, the
// closure and his wake in the pilot's core all read it.
describe('his velocity', () => {
  const engine = readFileSync(
    fileURLToPath(new URL('./engine.ts', import.meta.url)),
    'utf8'
  )
  function lift(name: string): string {
    const start = engine.indexOf(`function ${name}(`)
    expect(start, `${name} in engine.ts`).toBeGreaterThan(0)
    const rest = engine.slice(start)
    const end = /\n(?=\S)/.exec(rest.slice(1))
    return end ? rest.slice(0, end.index + 1) : rest
  }
  // remote() turns a pose into the engine's frame, so a world direction is
  // compared with his through the same turn.
  const dot = (a: number[], b: number[]) =>
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
  function turned(s: Net, v: [number, number, number]): number[] {
    return local({ ...s.remote(3)!, direction: v }).direction
  }

  it('decodes his direction at unit length, so dead reckoning flies his speed', () => {
    let now = 10000
    const clock = vi.spyOn(performance, 'now').mockImplementation(() => now)
    try {
      const s = session(0)
      // 90/127 a component is 1.4% long.
      feed(
        s,
        concat([pose({ slot: 3, direction: [90, 90, 10], speed: 250 })]),
        60
      )
      const was = s.remote(3)!.position
      // Half a second past the only snapshot, drawn 100 ms behind the 9 s clock.
      now = 10600
      const ahead = s.remote(3)!
      const d = ahead.direction
      expect(Math.hypot(d[0], d[1], d[2])).toBeCloseTo(1, 12)
      expect(dot(d, turned(s, [1, 0, 0]))).toBeCloseTo(
        dot(d, turned(s, [0, 1, 0])),
        12
      )
      const moved = Math.hypot(
        ahead.position[0] - was[0],
        ahead.position[1] - was[1],
        ahead.position[2] - was[2]
      )
      expect(moved).toBeCloseTo(125, 6)
    } finally {
      clock.mockRestore()
    }
  })

  it('carries his direction between snapshots as his position is', () => {
    let now = 10000
    const clock = vi.spyOn(performance, 'now').mockImplementation(() => now)
    try {
      const s = session(0)
      feed(s, concat([pose({ slot: 3, direction: [127, 0, 0] })]), 60)
      feed(s, concat([pose({ slot: 3, direction: [0, 127, 0] })]), 66)
      // The clock is 9 s after the first datagram and moves 8% toward the
      // second's 8.9: drawn 100 ms behind it, the instant halfway between
      // the two ticks (1.05 s) comes at 10.142 s.
      now = 10142
      const d = s.remote(3)!.direction
      expect(dot(d, turned(s, [1, 0, 0]))).toBeCloseTo(Math.SQRT1_2, 3) // halfway, 45 degrees from each
      expect(dot(d, turned(s, [0, 1, 0]))).toBeCloseTo(Math.SQRT1_2, 3)
      expect(Math.hypot(d[0], d[1], d[2])).toBeCloseTo(1, 12)
    } finally {
      clock.mockRestore()
    }
  })

  it('is his flight path times his speed, not his nose', () => {
    const remote_velocity = new Function(
      `${lift('remote_velocity')}; return remote_velocity`
    )() as (
      st: Record<string, unknown>,
      pose: { direction: number[]; speed: number }
    ) => void
    // Fifteen degrees of alpha: his nose is up, his flight path level.
    const alpha = (15 * Math.PI) / 180
    const st: Record<string, unknown> = {
      fwd: { x: Math.cos(alpha), y: Math.sin(alpha), z: 0 },
    }
    remote_velocity(st, { direction: [1, 0, 0], speed: 250 })
    expect(st.velx).toBeCloseTo(250, 9)
    expect(st.vely).toBeCloseTo(0, 9)
    expect(st.velz).toBeCloseTo(0, 9)
  })

  it('is what the remote loop gives every jet off the wire', () => {
    const loop = engine.slice(
      engine.indexOf(
        'for(const slot of net.slots()){ const pose=net.remote(slot);'
      )
    )
    const block = loop.slice(0, loop.indexOf('st.group.visible=pose.alive;'))
    expect(block.length).toBeGreaterThan(0)
    expect(block).toContain('remote_velocity(st,pose);')
    expect(block).not.toMatch(/st\.velx=st\.fwd\.x\*pose\.speed/)
  })
})
