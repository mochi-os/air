// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The open sea as a spectrum, drawn by FFT (Tessendorf, "Simulating Ocean Water",
// 2001). The wind over a long fetch fixes how much energy each wavelength carries
// (JONSWAP) and how it spreads about the wind (Donelan-Banner), and a
// distant storm's swell crosses it. Each cascade is one square tile of the sea
// holding its own band of wavenumbers, so the four together carry every wavelength
// from the swell's down to centimetres without counting any twice.
//
// This half runs once on the CPU: the initial amplitudes, a gaussian random
// pair per wavevector scaled by the spectrum. The GPU evolves them in time
// and transforms them every frame (waves.ts).

export const SIZES = [128, 128, 256, 256] // a tile's side in texels, by the effects setting
export const CASCADES = [1820, 260, 37, 5.2] // m, each tile's side; the second divides the first, so the foam laid over the first (waves.ts) meets itself at the tile's edge
const GRAVITY = 9.81
const TENSION = 7.4e-5 // surface tension over density, m^3/s^2: capillary dispersion

export interface Wind {
  speed: number // m/s at 10 m
  direction: number // radians in the xz plane the wind blows toward
  fetch: number // m of open water it has blown over
}

// The trades the world's weather blows, 25 kt from 070 degrees: the way the air
// moves, x east and z south, m/s.
const FROM = (70 * Math.PI) / 180
export const TRADES = { x: -12.9 * Math.sin(FROM), z: 12.9 * Math.cos(FROM) }

// blowing is the wind a sea is raised by, from the way the air moves. The trades
// blow over the open Pacific: past this fetch the sea grows no further.
export const blowing = ({ x, z }: { x: number; z: number }): Wind => ({ speed: Math.hypot(x, z), direction: Math.atan2(z, x), fetch: 200000 })

export const omega = (k: number) => Math.sqrt(GRAVITY * k + TENSION * k * k * k)

// Donelan, Hamilton and Hui (1985) with Banner's (1990) tail: how the energy
// at a frequency spreads in direction, narrowest at the peak.
function spread(theta: number, w: number, peak: number): number {
  const ratio = w / peak
  let beta: number
  if (ratio < 0.95) beta = 2.61 * Math.pow(ratio, 1.3)
  else if (ratio < 1.6) beta = 2.28 * Math.pow(ratio, -1.3)
  else
    beta = Math.pow(
      10,
      -0.4 + 0.8393 * Math.exp(-0.567 * Math.log(ratio * ratio))
    )
  const sech = 1 / Math.cosh(Math.max(-20, Math.min(20, beta * theta)))
  return (beta / (2 * Math.tanh(beta * Math.PI))) * sech * sech
}

export function peak(wind: Wind): number {
  return 22 * Math.pow((GRAVITY * GRAVITY) / (wind.speed * wind.fetch), 1 / 3)
}

const wrap = (a: number) =>
  a - 2 * Math.PI * Math.floor((a + Math.PI) / (2 * Math.PI))

// The swell crossing the wind sea: a distant storm's, long and narrow in frequency
// and direction. The north Pacific's winter storms send Midway theirs from the
// north-west.
export const SWELL = {
  height: 4,
  length: 420,
  from: 316,
  width: 0.13,
  spread: 0.2,
} // m; m; degrees true; a share of its wavenumber; radians

// JONSWAP (Hasselmann and others, 1973): energy per unit angular frequency.
function jonswap(w: number, top: number, alpha: number): number {
  const sigma = w <= top ? 0.07 : 0.09
  const d = (w - top) / (sigma * top)
  return (
    ((alpha * GRAVITY * GRAVITY) / Math.pow(w, 5)) *
    Math.exp(-1.25 * Math.pow(top / w, 4)) *
    Math.pow(3.3, Math.exp(-0.5 * d * d))
  )
}

// The directional wavenumber spectrum, m^4: the sea's energy per unit area of k, as
// a function of k in the xz plane (x east, z south).
export function spectrum(wind: Wind): (x: number, z: number) => number {
  const calm = wind.speed < 0.1 // a calm raises no waves of its own
  const top = peak(wind)
  const alpha =
    0.076 * Math.pow((wind.speed * wind.speed) / (wind.fetch * GRAVITY), 0.22)
  const swell = (2 * Math.PI) / SWELL.length
  const toward = Math.atan2(
    Math.cos((SWELL.from * Math.PI) / 180),
    -Math.sin((SWELL.from * Math.PI) / 180)
  )
  const energy =
    Math.pow(SWELL.height / 4, 2) /
    (2 * Math.PI * SWELL.width * swell * SWELL.spread)
  return (x, z) => {
    const k = Math.hypot(x, z)
    if (k < 1e-6) return 0
    const theta = Math.atan2(z, x)
    const off = (k / swell - 1) / SWELL.width
    const aside = wrap(theta - toward) / SWELL.spread
    const storm =
      off > 8 ? 0 : (energy * Math.exp(-0.5 * (off * off + aside * aside))) / k
    if (calm) return storm
    const w = omega(k)
    const pace = (GRAVITY + 3 * TENSION * k * k) / (2 * w) // d omega / dk
    return (
      (jonswap(w, top, alpha) *
        spread(wrap(theta - wind.direction), w, top) *
        pace) /
        k +
      storm
    )
  }
}

// The slopes of every wave longer than each of ROUGH.count lengths, along the wind and across it: what
// the sea's shader takes from the whole sea's (Cox and Munk) for the slopes a pixel cannot show. A row of
// wavenumbers evenly spaced in their logarithm from ROUGH.low to ROUGH.high.
export const ROUGH = { count: 64, low: 0.01, high: 1000 } // texels; rad/m
export function rough(wind: Wind): Float32Array<ArrayBuffer> {
  const out = new Float32Array(ROUGH.count * 4)
  const density = spectrum(wind)
  const angles = 48
  const fine = 8
  let along = 0
  let across = 0
  const step = Math.log(ROUGH.high / ROUGH.low) / ((ROUGH.count - 1) * fine)
  for (let i = 0; i < ROUGH.count; i++) {
    out[i * 4] = along
    out[i * 4 + 1] = across
    for (let j = 0; j < fine; j++) {
      const k = ROUGH.low * Math.exp((i * fine + j + 0.5) * step)
      for (let a = 0; a < angles; a++) {
        const turn = ((a + 0.5) / angles) * 2 * Math.PI
        const s =
          density(
            k * Math.cos(wind.direction + turn),
            k * Math.sin(wind.direction + turn)
          ) *
          k *
          k *
          k *
          k *
          step *
          ((2 * Math.PI) / angles)
        along += s * Math.cos(turn) ** 2
        across += s * Math.sin(turn) ** 2
      }
    }
  }
  return out
}

// The band each cascade owns: from where the larger tile's resolution ends
// (six of its own cycles short of its Nyquist) to where the smaller begins.
export function bands(size: number): [number, number][] {
  return CASCADES.map((L, c) => {
    const low = c === 0 ? 0 : (2 * Math.PI * 6) / L
    const high =
      c < CASCADES.length - 1
        ? (2 * Math.PI * 6) / CASCADES[c + 1]
        : ((Math.PI * size) / L) * 0.98
    return [low, high]
  })
}

function random(seed: number): () => number {
  let s = seed >>> 0
  return () => {
    s = (s + 0x6d2b79f5) >>> 0
    let t = s
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

// The initial amplitudes, RGBA per texel of a (size * cascades) x size strip:
// h0(k) in rg and conj(h0(-k)) in ba, so the GPU's evolution needs no second
// lookup. Each is a complex gaussian scaled so the sea's height variance is
// the spectrum's. Wavevector (n - size/2) * 2 pi / L for texel n, the spectrum's
// centre in the middle of each tile.
export function amplitudes(
  wind: Wind,
  seed: number,
  size: number
): Float32Array<ArrayBuffer> {
  const n = size
  const table = new Float32Array(n * CASCADES.length * n * 4)
  const density = spectrum(wind)
  const limits = bands(size)
  const next = random(seed)
  const gauss = () => {
    const u = Math.max(next(), 1e-12),
      v = next()
    const r = Math.sqrt(-2 * Math.log(u))
    return [r * Math.cos(2 * Math.PI * v), r * Math.sin(2 * Math.PI * v)]
  }
  for (let c = 0; c < CASCADES.length; c++) {
    const L = CASCADES[c]
    const dk = (2 * Math.PI) / L
    const [low, high] = limits[c]
    // each wave is the same on every grid, which leaves out only the shortest: the ships
    // ride the longest as the flight core has them (world/games/air/sea), whatever the setting
    const draws = new Float32Array(n * n * 2)
    const most = Math.max(...SIZES), edge = (most - n) / 2
    for (let i = 0; i < most * most; i++) {
      const [a, b] = gauss(), x = (i % most) - edge, y = Math.floor(i / most) - edge
      if (x < 0 || y < 0 || x >= n || y >= n) continue
      draws[(y * n + x) * 2] = a
      draws[(y * n + x) * 2 + 1] = b
    }
    const scale = new Float32Array(n * n)
    for (let y = 0; y < n; y++)
      for (let x = 0; x < n; x++) {
        const kx = (x - n / 2) * dk,
          kz = (y - n / 2) * dk
        const k = Math.hypot(kx, kz)
        if (k < low || k >= high) continue
        if (k * SWELL.length < 2 * Math.PI * 1.6) {
          // so few waves carry the swell that chance could leave it at half its height: each has its own share, at a random phase
          const o = (y * n + x) * 2
          const size = Math.SQRT2 / Math.hypot(draws[o], draws[o + 1])
          draws[o] *= size
          draws[o + 1] *= size
        }
        scale[y * n + x] = Math.sqrt(density(kx, kz) / 4) * dk // each wavevector's wave is 2 Re(h0 e^(i(kx - wt))), variance 2|h0|^2, and E|xi|^2 is 2
      }
    for (let y = 0; y < n; y++)
      for (let x = 0; x < n; x++) {
        const mx = (n - x) % n,
          my = (n - y) % n
        const a = scale[y * n + x],
          b = x && y ? scale[my * n + mx] : 0
        const o = (y * n * CASCADES.length + c * n + x) * 4
        table[o] = draws[(y * n + x) * 2] * a
        table[o + 1] = draws[(y * n + x) * 2 + 1] * a
        table[o + 2] = draws[(my * n + mx) * 2] * b
        table[o + 3] = -draws[(my * n + mx) * 2 + 1] * b
      }
  }
  return table
}

// The sea's height variance the spectrum holds, m^2, summed over every
// cascade's band: four times its root is the significant wave height. Read by
// the tests alone, which hold the spectrum to the sea state it is built for.
export function variance(wind: Wind, size: number): number {
  const n = size
  const density = spectrum(wind)
  const limits = bands(size)
  let sum = 0
  for (let c = 0; c < CASCADES.length; c++) {
    const dk = (2 * Math.PI) / CASCADES[c]
    const [low, high] = limits[c]
    for (let y = 0; y < n; y++)
      for (let x = 0; x < n; x++) {
        const kx = (x - n / 2) * dk,
          kz = (y - n / 2) * dk
        const k = Math.hypot(kx, kz)
        if (k < low || k >= high) continue
        sum += density(kx, kz) * dk * dk
      }
  }
  return sum
}

// The slope variance each cascade's band holds (both components), for the foam's
// share of the sea (waves.ts).
export function slopes(wind: Wind, size: number): number[] {
  const n = size
  const density = spectrum(wind)
  return bands(size).map(([low, high], c) => {
    const dk = (2 * Math.PI) / CASCADES[c]
    let sum = 0
    for (let y = 0; y < n; y++)
      for (let x = 0; x < n; x++) {
        const kx = (x - n / 2) * dk,
          kz = (y - n / 2) * dk
        const k = Math.hypot(kx, kz)
        if (k < low || k >= high) continue
        sum += density(kx, kz) * k * k * dk * dk
      }
    return sum
  })
}

// sea is all the waves of a wind start from (waves.ts), on a grid of a size.
export interface Sea {
  table: Float32Array<ArrayBuffer>
  slopes: number[]
}
export function sea(wind: Wind, seed: number, size: number): Sea {
  return { table: amplitudes(wind, seed, size), slopes: slopes(wind, size) }
}
