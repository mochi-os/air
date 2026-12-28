// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The channels an aircraft's radios are tuned to: which there are, how a knob
// steps through them, and how one is typed and shown. Every Garmin radio does
// this alike. Frequencies are whole hertz, so that tuning never drifts.

export type Band = 'com' | 'nav'
export type Spacing = 8330 | 25000
export const LEAST = { com: 118000000, nav: 108000000 }, TOP = { com: 137000000, nav: 118000000 } // the first megahertz and the one past the last
export const EMERGENCY = 121500000

// steps are the channels in one megahertz. With 8.33 kHz spacing a channel is named by the 5 kHz it is dialled as, and the names ending in 20, 45, 70 and 95 are not used.
export function steps(band: Band, spacing: Spacing): number[] {
  if (band === 'nav') return Array.from({ length: 20 }, (_, i) => i * 50000)
  if (spacing === 25000) return Array.from({ length: 40 }, (_, i) => i * 25000)
  return Array.from({ length: 200 }, (_, i) => i * 5000).filter((k) => k % 25000 !== 20000)
}
// legal is whether a radio can be tuned to a frequency.
export function legal(band: Band, frequency: number, spacing: Spacing): boolean {
  return frequency >= LEAST[band] && frequency < TOP[band] && steps(band, spacing).includes(frequency % 1000000)
}
// turned is a frequency after a knob's clicks: the large ring its megahertz, the small one the rest. Each comes round to its beginning.
export function turned(band: Band, frequency: number, spacing: Spacing, ring: 'large' | 'small', clicks: number): number {
  const whole = Math.floor(frequency / 1000000), rest = frequency % 1000000
  if (ring === 'large') {
    const first = LEAST[band] / 1000000, count = TOP[band] / 1000000 - first
    return ((((whole - first + clicks) % count) + count) % count + first) * 1000000 + rest
  }
  const list = steps(band, spacing), at = list.findIndex((k) => k >= rest), from = at < 0 ? 0 : at
  // between two channels, as when the spacing was changed, the first click comes to the next one that way
  const by = list[from] === rest || clicks < 0 ? clicks : clicks - 1
  return whole * 1000000 + list[(((from + by) % list.length) + list.length) % list.length]
}
// typed is what a keypad's figures come to: "2185" and "12185" are both 121.85, as the unit fills in the leading 1 and the places after.
export function typed(band: Band, figures: string, spacing: Spacing): number | null {
  if (!figures) return null
  return reckoned(band, figures[0] === '1' ? figures : `1${figures}`, spacing) ?? (figures[0] === '1' ? reckoned(band, `1${figures}`, spacing) : null)
}
function reckoned(band: Band, whole: string, spacing: Spacing): number | null {
  const n = Number(whole.padEnd(6, '0').slice(0, 6)) * 1000
  if (legal(band, n, spacing)) return n
  // 121.02 stands for 121.025, and 121.07 for 121.075
  const over = n + 5000
  return whole.length <= 5 && legal(band, over, spacing) ? over : null
}
// shown is a frequency as a radio writes it.
export function shown(band: Band, frequency: number, spacing: Spacing): string {
  const n = Math.round(frequency / 1000), all = `${Math.floor(n / 1000)}.${String(n % 1000).padStart(3, '0')}`
  return band === 'com' && spacing === 8330 ? all : all.slice(0, -1)
}
