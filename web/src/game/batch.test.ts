// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { BUDGET, DEPTH, datagram, queue, room, type Queued } from './batch'
import { cbor_encode } from './cbor'
import type { InputSample } from './net'

// The input datagram's batch: what each sample costs it, and that the whole
// stays inside what a datagram carries.
const sample = (over: Partial<InputSample> = {}): InputSample => ({
  pitch: -0.123456789, roll: 0.123456789, yaw: 0.0123456789, throttle: 0.87654321, speedbrake: 0.25, reheat: 0.5, brake: false, bypass: false, emergency: false, mechanical: false, spin: false, uncooled: false,
  wing: 0, centre: 0, steering: 0, trim: 0, lean: 0, reset: false, flap: 0, unlocked: false, gear: false, hook: false, probe: false, eject: false, override: false, retract: false, dump: false, port: false, starboard: false, fire: false, flare: false, chaff: false, missile: false, radar: false, jammer: false,
  solo: false, extinguish: false, onspeed: false, reverted: false, held: 0, visual: false, track: -1, status: { reply: true, challenge: true, link: true, antenna: 'both', tracks: [], deaf: false }, seeker: null, watched: -1, steps: 1, ...over,
})
const filled = (samples: InputSample[]) => { const batch: Queued[] = []; samples.forEach((s, k) => queue(batch, s, 100 + k)); return batch }

describe('the input batch', () => {
  it('carries the newest three samples, each with its sequence number', () => {
    const batch = filled([sample({ throttle: 0.1 }), sample({ throttle: 0.2 }), sample({ throttle: 0.3 }), sample({ throttle: 0.4 })])
    expect(DEPTH).toBe(3)
    expect(batch.map((s) => [s.sequence, s.throttle])).toEqual([[101, 0.2], [102, 0.3], [103, 0.4]])
  })
  it('carries every control of a sample', () => {
    const [sent] = filled([sample()])
    for (const key of ['pitch', 'roll', 'yaw', 'throttle', 'speedbrake', 'reheat', 'brake', 'gear', 'hook', 'fire', 'flare', 'chaff', 'missile', 'radar', 'jammer', 'port', 'starboard', 'steps']) expect(sent, key).toHaveProperty(key)
  })
  it('leaves solo, extinguish and visual out unless they are set', () => {
    const [plain] = filled([sample()])
    expect('solo' in plain || 'extinguish' in plain || 'visual' in plain).toBe(false)
    expect(filled([sample({ radar: true, visual: true })])[0]).toMatchObject({ radar: true, visual: true }) // the AIM-120's VISUAL edge (#155)
    expect('track' in plain).toBe(false) // no TWS shot: nothing named, the bytes not spent (#270)
    expect(filled([sample({ radar: true, track: 3 })])[0]).toMatchObject({ radar: true, track: 3 }) // a TWS shot names the L&S's slot
    const [set] = filled([sample({ solo: true, extinguish: true })])
    expect([set.solo, set.extinguish]).toEqual([true, true])
    expect(filled([sample({ solo: true })])[0]).not.toHaveProperty('extinguish')
  })
  it('leaves the wing fold handle out unless it is out of LOCK, which it is only on deck (NATOPS 2.11)', () => {
    expect('unlocked' in filled([sample()])[0]).toBe(false) // THE POINT: a datagram in flight spends nothing on it
    expect(filled([sample({ unlocked: true })])[0]).toMatchObject({ unlocked: true })
  })
  it('leaves the launch bar out unless it is retracted, which the engine says only on the wheels (#127)', () => {
    expect('retract' in filled([sample()])[0]).toBe(false)
    expect(filled([sample({ retract: true })])[0].retract).toBe(true)
  })
  it('leaves the spin recovery switch and IR COOL out unless RCVY or OFF is selected (#141)', () => {
    const [plain] = filled([sample()])
    expect('spin' in plain || 'uncooled' in plain).toBe(false)
    const [set] = filled([sample({ spin: true, uncooled: true })])
    expect([set.spin, set.uncooled]).toEqual([true, true])
  })
  it('leaves the trim reset, the reversion and the held fuel out unless there is one', () => {
    const [plain] = filled([sample()])
    expect('onspeed' in plain || 'reverted' in plain || 'held' in plain).toBe(false)
    const [set] = filled([sample({ onspeed: true, reverted: true, held: 263 })])
    expect([set.onspeed, set.reverted, set.held]).toEqual([true, true, 263])
    const [one] = filled([sample({ reverted: true })])
    expect(['onspeed' in one, one.reverted, 'held' in one]).toEqual([false, true, false])
    expect(filled([sample({ onspeed: true })])[0]).not.toHaveProperty('reverted')
    expect(filled([sample({ held: 1 })])[0].held).toBe(1)
  })
  it('carries the status packed, on the newest sample alone', () => {
    const tracking = { reply: true, challenge: false, link: true, antenna: 'upper' as const, tracks: [4, 9], deaf: false }
    const batch = filled([sample(), sample(), sample({ status: tracking })])
    expect(batch.map((s) => s.status)).toEqual([undefined, undefined, [13, 4, 9]])
    expect('status' in batch[0]).toBe(false) // gone, not sent as an empty field
  })
  // Nothing decides whether a status has changed: the newest sample always
  // carries it, so the ECM knob's turn goes with the sample it was turned in.
  it('carries the jammer set going deaf, and hearing again, on the very sample, nothing else having changed', () => {
    const heard = { reply: true, challenge: true, link: true, antenna: 'both' as const, tracks: [4], deaf: false }
    const batch: Queued[] = []
    const sent = [false, true, true, false].map((deaf, k) => {
      queue(batch, sample({ status: { ...heard, deaf } }), k + 1)
      return batch[batch.length - 1].status
    })
    expect(sent).toEqual([[7, 4], [39, 4], [39, 4], [7, 4]])
  })
  it('carries the seeker\'s line on the newest sample alone, and none while the helmet does not slave it', () => {
    const batch = filled([sample({ seeker: [100, 200] }), sample({ seeker: [300, 400] }), sample({ seeker: [-17999, 8999] })])
    expect(batch.map((s) => s.seeker)).toEqual([undefined, undefined, [-17999, 8999]])
    expect('seeker' in filled([sample()])[0]).toBe(false)
  })
  it('carries the round the weapon view rides on the newest sample alone, as -1 while it rides none (#285)', () => {
    const batch = filled([sample({ watched: 7 }), sample({ watched: 7 }), sample({ watched: 65535 })])
    expect(batch.map((s) => s.watched)).toEqual([undefined, undefined, 65535])
    // The server keeps the last round it was told through samples without one,
    // so riding none has to be said, or the round left would be kept.
    expect(filled([sample(), sample()]).map((s) => s.watched)).toEqual([undefined, -1])
    expect(filled([sample({ watched: 0 })])[0].watched).toBe(0) // the round numbered 0 after the count wraps is a round
  })
  it('carries all three samples of a fight’s busiest datagram: sixteen tracks, its levels set and every edge on its sample', () => {
    // The levels - the dispenser at BYPASS, mission computer 1 lost, both wings' fuel held - ride every
    // sample; an edge is one sample's, and the datagram carries that sample once. The rarer levels (the
    // spin switch, the cooling, the wings unlocked, the launch bar) set all at once as well do not fit,
    // and the oldest sample gives way (below).
    const tracks = Array.from({ length: 16 }, (_, k) => 40 + k)
    const level = sample({ solo: true, reverted: true, held: 526, trim: 1, lean: -1, status: { reply: true, challenge: true, link: true, antenna: 'lower', tracks, deaf: true } })
    const edge = { ...level, extinguish: true, onspeed: true, radar: true, visual: true, seeker: [-17999, -8999] as [number, number], watched: 65535 } // the newest, with the helmet's line at its widest, a VISUAL shot and the weapon view riding a round
    const size = cbor_encode({ kind: 'input', inputs: filled([level, level, edge]) }).length
    expect(BUDGET).toBe(1110)
    expect(size).toBeLessThanOrEqual(BUDGET)
    expect(size).toBeGreaterThan(BUDGET - 60) // which is most of the room: a field added to every sample has to be paid for
    expect(size - cbor_encode({ kind: 'input', inputs: filled([sample(), sample(), sample()]) }).length).toBeLessThan(165) // what the worst costs over a quiet one: the helmet's line is 14 bytes of it, the VISUAL flag 8, the weapon view's round 11
  })
  it('sheds the oldest samples of a datagram past its limit, down to the newest alone (#289)', () => {
    // Every level that rides each sample set at once, as no fight sets them,
    // with a TWS shot while the helmet slaves the seeker: past the datagram.
    const tracks = Array.from({ length: 16 }, (_, k) => 40 + k)
    const level = sample({ solo: true, reverted: true, spin: true, uncooled: true, unlocked: true, retract: true, held: 526, trim: 1, lean: -1, status: { reply: true, challenge: true, link: true, antenna: 'lower', tracks, deaf: true } })
    const edge = { ...level, extinguish: true, onspeed: true, radar: true, track: 99, seeker: [-17999, -8999] as [number, number], watched: 65535 }
    const batch = filled([level, level, edge])
    const whole = cbor_encode({ kind: 'input', inputs: batch })
    expect(whole.length).toBeGreaterThan(BUDGET) // which is why the sender must shed
    const sent = datagram(batch, BUDGET)
    expect(sent.length).toBeLessThanOrEqual(BUDGET)
    expect(sent).toEqual(cbor_encode({ kind: 'input', inputs: batch.slice(1) })) // the oldest goes first, the newest stays
    expect(datagram(batch, 10)).toEqual(cbor_encode({ kind: 'input', inputs: batch.slice(2) })) // the newest goes even alone past the limit: the transport refuses it, not the sender
    expect(datagram(batch, whole.length)).toEqual(whole)
  })
  it('holds a datagram to what the transport reports, or the budget where it reports nothing', () => {
    expect(room(1180)).toBe(1180)
    expect(room(undefined)).toBe(BUDGET)
    expect(room(0)).toBe(BUDGET)
    expect(room(Number.NaN)).toBe(BUDGET)
  })
  it('measures the sample the engine sends: the same fields, no more and no fewer', () => {
    const engine = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
    const literal = /\n\tconst sample=\{ ([\s\S]*?) \};\n/.exec(engine)?.[1] ?? ''
    const sent = [...literal.replace(/\/\/[^\n]*/g, '').matchAll(/(?:^|[,{]\s*)([a-z]+)(?=[:,]|\s*$)/g)].map((m) => m[1])
    expect(sent.length).toBeGreaterThan(30)
    expect([...sent, 'steps'].sort()).toEqual(Object.keys(sample()).sort())
  })
  it('is what the session sends', () => {
    const net = readFileSync(fileURLToPath(new URL('./net.ts', import.meta.url)), 'utf8')
    expect(net).toMatch(/\n {4}queue\(this\.batch, sample, this\.sequence\)\n {4}this\.send\(this\.datagrams, datagram\(this\.batch, room\(this\.transport\.datagrams\.maxDatagramSize\)\)\)/)
  })
})
