// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The voice of every Garmin unit here. It speaks in recorded phrases
// (phrases.json, made by tools/garmin/voice.py into assets/voice/garmin), so
// what a unit says is cut here into those it has.

import PHRASES from './phrases.json'

// recording is a phrase's file, without its ending.
export const recording = (phrase: string): string => phrase.toLowerCase().replace(/'/g, '').replace(/[^a-z0-9]+/g, '-')

const plain = (words: string): string[] => words.toLowerCase().replace(/[^a-z0-9' -]/g, ' ').split(/\s+/).filter(Boolean)
const known = new Map(PHRASES.map((phrase) => [plain(phrase).join(' '), recording(phrase)]))
const longest = Math.max(...[...known.keys()].map((k) => k.split(' ').length))
const letters = Object.fromEntries(PHRASES.slice(PHRASES.indexOf('Alfa'), PHRASES.indexOf('Zulu') + 1).map((word) => [word[0], word.toLowerCase()]))
const small = PHRASES.slice(PHRASES.indexOf('Zero'), PHRASES.indexOf('Twenty')).map((word) => word.toLowerCase())
const tens = PHRASES.slice(PHRASES.indexOf('Twenty'), PHRASES.indexOf('Ninety') + 1).map((word) => word.toLowerCase())

// counted is a whole number under a thousand in words.
export function counted(n: number): string {
  if (n < 20) return small[n]
  if (n < 100) return tens[Math.floor(n / 10) - 2] + (n % 10 ? ` ${small[n % 10]}` : '')
  return `${small[Math.floor(n / 100)]} hundred${n % 100 ? ` ${counted(n % 100)}` : ''}`
}

// spelled is a registration or an identifier letter by letter.
export const spelled = (words: string): string =>
  [...words.toUpperCase()].flatMap((c) => (letters[c] ? [letters[c]] : c >= '0' && c <= '9' ? [small[Number(c)]] : [])).join(' ')

// strip is a runway's name: its figures one by one, and which of two or three.
export const strip = (name: string): string => `${spelled(name.replace(/\D/g, ''))}${{ L: ' left', R: ' right', C: ' center' }[name.slice(-1)] ?? ''}`

// place is an airport's name where it is recorded, or its identifier spelled.
const SAID: Record<string, string> = { 'HENDERSON FLD': 'Henderson Field' }
export const place = (airport: { name: string; identifier: string }): string => SAID[airport.name] ?? spelled(airport.identifier)

// cut is something to say as the recordings of it, in turn, each as much as one
// holds, and the words that none does.
export function cut(words: string): { clips: string[]; lost: string[] } {
  const all = plain(words), clips: string[] = [], lost: string[] = []
  for (let i = 0; i < all.length; ) {
    let n = Math.min(longest, all.length - i)
    while (n && !known.has(all.slice(i, i + n).join(' '))) n--
    if (n) clips.push(known.get(all.slice(i, i + n).join(' '))!)
    else lost.push(all[i])
    i += Math.max(n, 1)
  }
  return { clips, lost }
}
