// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { AXES, BUDGET, CONTROLS, DEPTH, SWITCHES, controls, datagram, queue, room, type Queued } from './batch'
import { cbor_encode } from './cbor'
import type { InputSample } from './net'

// The input datagram's batch: what each sample costs it, and that the whole
// stays inside what a datagram carries.
const sample = (over: Partial<InputSample> = {}): InputSample => ({
  pitch: -0.123456789, roll: 0.123456789, yaw: 0.0123456789, throttle: 0.87654321, speedbrake: 0.25, reheat: 0.5, brake: false, bypass: false, emergency: false, mechanical: false, spin: false, uncooled: false,
  wing: 0, centre: 0, steering: 0, trim: 0, lean: 0, reset: false, flap: 0, unlocked: false, gear: false, hook: false, probe: false, eject: false, override: false, retract: false, dump: false, port: false, starboard: false, fire: false, flare: false, chaff: false, missile: false, radar: false, jammer: false,
  solo: false, extinguish: false, crank: false, parachute: false, mixture: 0, straight: false, automatic: false, onspeed: false, reverted: false, held: 0, visual: false, track: -1, status: { reply: true, challenge: true, link: true, antenna: 'both', tracks: [], deaf: false }, seeker: null, watched: -1, bays: 0, release: undefined, lasing: undefined, steps: 1, ...over,
})
const filled = (samples: InputSample[], from = 100) => { const batch: Queued[] = []; samples.forEach((s, k) => queue(batch, s, from + k)); return batch }
// read unpacks a queued sample's controls as the world server's unpack does.
const read = (entry: Queued) => {
  const bytes = entry.controls as Uint8Array
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength)
  const out: Record<string, number | boolean> = {}
  AXES.forEach((name, k) => (out[name] = view.getFloat64(k * 8, true)))
  const at = AXES.length * 8
  out.wing = view.getInt8(at)
  out.centre = view.getInt8(at + 1)
  out.steering = view.getInt8(at + 2)
  out.flap = view.getUint8(at + 3)
  out.track = view.getInt8(at + 4)
  const bits = view.getUint32(at + 5, true)
  SWITCHES.forEach((name, k) => (out[name] = (bits & (1 << k)) !== 0))
  return out
}

describe('the input batch', () => {
  it('carries the newest three samples, each with its sequence number', () => {
    const batch = filled([sample({ throttle: 0.1 }), sample({ throttle: 0.2 }), sample({ throttle: 0.3 }), sample({ throttle: 0.4 })])
    expect(DEPTH).toBe(3)
    expect(batch.map((s) => [s.sequence, read(s).throttle])).toEqual([[101, 0.2], [102, 0.3], [103, 0.4]])
  })
  it('packs every control into one record of CONTROLS bytes, the axes exactly as the prediction flew them (#294)', () => {
    const [plain] = filled([sample()])
    expect(Object.keys(plain).sort()).toEqual(['controls', 'sequence', 'status', 'steps', 'watched']) // no named control rides the datagram
    expect((plain.controls as Uint8Array).length).toBe(CONTROLS)
    expect(CONTROLS).toBe(81)
    const s = sample()
    for (const name of AXES) expect(read(plain)[name], name).toBe(s[name]) // -0.123456789 stays -0.123456789: the server applies what the core flew
    for (const name of SWITCHES) {
      const [set] = filled([sample({ [name]: true })])
      const got = read(set)
      expect(got[name], name).toBe(true)
      expect(SWITCHES.filter((other) => got[other]), name).toEqual([name]) // its own bit, and no other
    }
    expect(read(filled([sample({ wing: -1, centre: 1, steering: 1, flap: 2, track: 99 })])[0])).toMatchObject({ wing: -1, centre: 1, steering: 1, flap: 2, track: 99 })
    expect(read(plain).track).toBe(-1) // no TWS shot names a slot
    expect(read(filled([sample({ track: 200, flap: 7, wing: 3, pitch: Number.NaN })])[0])).toMatchObject({ track: -1, flap: 2, wing: 1, pitch: 0 }) // past the byte's range, or not a number: none, the end stop, zero
  })
  it('packs a sample byte for byte as the world server reads it (air_test.go TestUnpack holds the same record)', () => {
    const golden = sample({ pitch: -0.25, roll: 0.5, yaw: 0.125, throttle: 0.75, speedbrake: 1, reheat: 0.5, trim: 1, lean: -1, held: 263.5, wing: -1, centre: 1, steering: 1, flap: 2, track: 7, brake: true, fire: true, radar: true, visual: true, extinguish: true })
    const hex = [...controls(golden)].map((b) => b.toString(16).padStart(2, '0')).join('')
    expect(hex).toBe('000000000000d0bf000000000000e03f000000000000c03f000000000000e83f000000000000f03f000000000000e03f000000000000f03f000000000000f0bf0000000000787040ff0101020701008809')
  })
  it('carries a piston engine\'s mixture beside the record on every copy, exactly as the prediction flew it, and nothing of it at full rich', () => {
    expect(filled([sample({ mixture: 0.123456789 }), sample({ mixture: 1 }), sample()]).map((s) => s.mixture)).toEqual([0.123456789, 1, undefined])
    expect('mixture' in filled([sample({ mixture: Number.NaN })])[0]).toBe(false)
  })
  it('carries the setting that a propeller only pulls beside the record on every copy, and nothing of it otherwise', () => {
    const batch = filled([sample({ straight: true }), sample({ straight: true }), sample({ straight: false })])
    expect(batch.map((s) => s.straight)).toEqual([true, true, undefined])
    expect('straight' in batch[2]).toBe(false)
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
  it('carries the bay doors’ switch on every copy while it is off AUTO', () => {
    expect(filled([sample({ bays: 0 }), sample({ bays: 1 }), sample({ bays: -1 })]).map((s) => s.bays)).toEqual([undefined, 1, -1])
  })

  it('carries a bomb release on every copy of its sample, and none on a sample without one (#36)', () => {
    const release = { store: 'blu111', stations: [2, 8], mechanical: 'off', electronic: 'delay1', drag: 'free' }
    const batch = filled([sample(), sample({ release }), sample()])
    expect(batch.map((s) => s.release)).toEqual([undefined, release, undefined]) // the server takes it once, with its own sample, from whichever copy reaches it
    expect('release' in batch[0]).toBe(false)
    expect(filled([sample({ release }), sample(), sample()]).map((s) => s.release)).toEqual([release, undefined, undefined]) // still on the oldest copy, two samples on
  })
  it('carries all three samples of the busiest datagram well inside the 1,024 bytes Chrome reports (#294)', () => {
    // Every switch set, sixteen tracks, the helmet's line at its widest, the weapon
    // view riding a round and sequences past 65,535, which CBOR writes in five bytes:
    // 1,106-1,115 bytes with named fields, so Chrome's report shed a sample.
    const tracks = Array.from({ length: 16 }, (_, k) => 40 + k)
    const all = Object.fromEntries(SWITCHES.map((name) => [name, true]))
    const release = { store: 'blu111', stations: [2, 2, 3, 3, 5, 7, 7, 8, 8], mechanical: 'both', electronic: 'delay2', drag: 'retarded' } // every bomb at once, a pair's station named twice (#36)
    const busy = sample({ ...all, held: 526, trim: 1, lean: -1, track: 99, status: { reply: true, challenge: true, link: true, antenna: 'lower', tracks, deaf: true }, seeker: [-17999, -8999], watched: 65535, release })
    const batch = filled([busy, busy, busy], 2 ** 31)
    const size = cbor_encode({ kind: 'input', inputs: batch }).length
    expect(BUDGET).toBe(1024)
    expect(datagram(batch, BUDGET)).toEqual(cbor_encode({ kind: 'input', inputs: batch })) // whole: nothing shed
    expect(size).toBeLessThanOrEqual(700) // measured 696 with a release of every bomb on each sample (#36), 429 without: a sample's names were three quarters of it
  })
  it('sheds the oldest samples of a datagram past its limit, down to the newest alone (#289)', () => {
    const batch = filled([sample(), sample(), sample()])
    const whole = cbor_encode({ kind: 'input', inputs: batch })
    const sent = datagram(batch, whole.length - 1)
    expect(sent).toEqual(cbor_encode({ kind: 'input', inputs: batch.slice(1) })) // the oldest goes first, the newest stays
    expect(datagram(batch, 10)).toEqual(cbor_encode({ kind: 'input', inputs: batch.slice(2) })) // the newest goes even alone past the limit: the transport refuses it, not the sender
    expect(datagram(batch, whole.length)).toEqual(whole)
  })
  it('holds a datagram to what the transport reports, or the budget where it reports nothing usable', () => {
    expect(room(1228)).toBe(1228) // Firefox once ready, which it enforces
    expect(room(1024)).toBe(1024) // Chrome's report: a hard limit by the spec, though it sends more
    expect(room(Number.POSITIVE_INFINITY)).toBe(BUDGET)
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
