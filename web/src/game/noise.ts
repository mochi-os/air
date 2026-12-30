// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Noise with a spectrum of our choosing, laid as a loop that runs into its own
// start: it is a sum of tones that each fit the loop a whole number of times.

// dice is a run of numbers from 0 to 1 that a seed fixes, so a loop is always
// the same one.
export function dice(seed: number): () => number {
  let a = seed | 0
  return () => {
    a = (a + 0x6d2b79f5) | 0
    let t = Math.imul(a ^ (a >>> 15), 1 | a)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

// transform is the inverse Fourier transform in place; its length is a power of 2.
function transform(real: Float64Array, imaginary: Float64Array): void {
  const n = real.length
  for (let i = 1, j = 0; i < n; i++) {
    let bit = n >> 1
    for (; j & bit; bit >>= 1) j ^= bit
    j ^= bit
    if (i < j) {
      const r = real[i]
      real[i] = real[j]
      real[j] = r
      const m = imaginary[i]
      imaginary[i] = imaginary[j]
      imaginary[j] = m
    }
  }
  const cosines = new Float64Array(n / 2)
  const sines = new Float64Array(n / 2)
  for (let k = 0; k < n / 2; k++) {
    cosines[k] = Math.cos((2 * Math.PI * k) / n)
    sines[k] = Math.sin((2 * Math.PI * k) / n)
  }
  for (let size = 2; size <= n; size <<= 1) {
    const half = size >> 1
    const step = n / size
    for (let start = 0; start < n; start += size)
      for (let k = 0, w = 0; k < half; k++, w += step) {
        const a = start + k
        const b = a + half
        const r = real[b] * cosines[w] - imaginary[b] * sines[w]
        const m = real[b] * sines[w] + imaginary[b] * cosines[w]
        real[b] = real[a] - r
        imaginary[b] = imaginary[a] - m
        real[a] += r
        imaginary[a] += m
      }
  }
}

// lines fills a loop, whose length is a power of 2, with steady tones: each a
// pitch, Hz, and its strength, dB, moved to the nearest that fits it a whole
// number of times.
export function lines(d: Float32Array, rate: number, tones: readonly (readonly [number, number])[], loud: number, seed: number): void {
  const n = d.length
  const random = dice(seed)
  const real = new Float64Array(n)
  const imaginary = new Float64Array(n)
  for (const [pitch, strength] of tones) {
    const k = Math.round((pitch * n) / rate)
    if (k < 1 || k >= n / 2) continue
    const angle = 2 * Math.PI * random()
    real[k] += 10 ** (strength / 20) * Math.cos(angle)
    imaginary[k] += 10 ** (strength / 20) * Math.sin(angle)
  }
  settle(d, real, imaginary, loud)
}

// settle lays a spectrum as a wave of a strength, root mean square.
function settle(d: Float32Array, real: Float64Array, imaginary: Float64Array, loud: number): void {
  transform(real, imaginary)
  let sum = 0
  for (const v of real) sum += v * v
  const scale = loud / Math.sqrt(sum / d.length || 1)
  for (let i = 0; i < d.length; i++) d[i] = real[i] * scale
}

// coloured fills a loop, whose length is a power of 2, with noise whose power at
// each pitch is as given, in dB, to a root mean square of loud.
export function coloured(d: Float32Array, rate: number, power: (pitch: number) => number, loud: number, seed: number): void {
  const n = d.length
  const random = dice(seed)
  const real = new Float64Array(n)
  const imaginary = new Float64Array(n)
  for (let k = 1; k < n / 2; k++) {
    // two normal numbers a pitch, so that the sum is noise and not a chord
    const size = 10 ** (power((k * rate) / n) / 20) * Math.sqrt(-2 * Math.log(1 - random()))
    const angle = 2 * Math.PI * random()
    real[k] = size * Math.cos(angle)
    imaginary[k] = size * Math.sin(angle)
  }
  settle(d, real, imaginary, loud)
}

// steepened makes of a loop what a wave too strong for the air becomes on its
// way: its crests run ahead of its troughs until each front stands upright, a
// shock. reach is how far a wave of the loop's own strength runs ahead, in samples.
export function steepened(d: Float32Array, reach: number): void {
  const n = d.length
  let sum = 0
  for (const v of d) sum += v * v
  const strength = Math.sqrt(sum / n) || 1
  const out = new Float32Array(n).fill(-Infinity)
  // each stretch between two samples is laid where it has run to; where one has
  // overrun another the stronger is heard
  for (let i = 0; i < n; i++) {
    const a = d[i]
    const b = d[(i + 1) % n]
    const from = i - (reach * a) / strength
    const to = i + 1 - (reach * b) / strength
    const low = Math.ceil(Math.min(from, to))
    const high = Math.floor(Math.max(from, to))
    for (let k = low; k <= high; k++) {
      const v = to === from ? Math.max(a, b) : a + ((b - a) * (k - from)) / (to - from)
      const at = ((k % n) + n) % n
      if (v > out[at]) out[at] = v
    }
  }
  let mean = 0
  for (const v of out) mean += v
  mean /= n
  let all = 0
  for (let i = 0; i < n; i++) {
    out[i] -= mean
    all += out[i] * out[i]
  }
  const scale = strength / Math.sqrt(all / n || 1)
  for (let i = 0; i < n; i++) d[i] = out[i] * scale
}

// skewness is how much a wave leans to one side: none for ordinary noise.
export function skewness(d: ArrayLike<number>): number {
  let mean = 0
  for (let i = 0; i < d.length; i++) mean += d[i]
  mean /= d.length
  let second = 0
  let third = 0
  for (let i = 0; i < d.length; i++) {
    const v = d[i] - mean
    second += v * v
    third += v * v * v
  }
  return third / d.length / (second / d.length) ** 1.5
}

// change is how fast a loop changes, sample by sample, over its own seam too.
export function change(d: Float32Array): Float32Array {
  return d.map((v, i) => v - d[(i || d.length) - 1])
}

// The plain noises: every pitch as loud as the next, and one that falls away.
export function white_shape(d: Float32Array): void {
  coloured(d, RATE, () => 0, 0.577, 2)
}
export function brown_shape(d: Float32Array): void {
  coloured(d, RATE, (pitch) => -10 * Math.log10(1 + (pitch / 150) ** 2), 0.2, 1)
}

// laid is a loop as a buffer of a context, made once for each name: from the
// samples filled ahead for it, where there are any.
export const RATE = 24000 // samples a second: nothing in a loop is higher than half of it
export const LENGTH = 1 << 17 // samples: 5.5 s, long enough that its coming round is not noticed
export const filled = new Map<string, Float32Array>()
const buffers = new WeakMap<BaseAudioContext, Map<string, AudioBuffer>>()
export function laid(c: BaseAudioContext, name: string, fill: (d: Float32Array) => void, length = LENGTH): AudioBuffer {
  let made = buffers.get(c)
  if (!made) buffers.set(c, (made = new Map()))
  let buffer = made.get(name)
  if (!buffer) {
    buffer = c.createBuffer(1, length, RATE)
    const ready = filled.get(name)
    filled.delete(name)
    if (ready) buffer.getChannelData(0).set(ready)
    else fill(buffer.getChannelData(0))
    made.set(name, buffer)
  }
  return buffer
}

// looping plays a loop on a node from somewhere in it, so that two of the same
// are never heard in step.
export function looping(c: BaseAudioContext, buffer: AudioBuffer, out: AudioNode): AudioBufferSourceNode {
  const source = c.createBufferSource()
  source.buffer = buffer
  source.loop = true
  source.connect(out)
  source.start(0, Math.random() * buffer.duration)
  return source
}
