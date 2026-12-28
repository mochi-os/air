// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The phrases the GMA 350H's voice recognition knows, and what each asks for
// (190-01134-14 Rev D, 23 to 27). A phrase is taken whole: one word amiss and the
// panel answers that it did not understand.

export type Com = 1 | 2 | 3
export type Position = 'pilot' | 'copilot' | 'passengers'
export type Level = 'pilot' | 'copilot' | 'passengers' | 'speaker' | 'marker' | 'auxiliary' | 'telephone' | 'music' | 'squelch' // what the cursor can stand on
export type Quiet = 'monitored' | 'telephone' | 'music' | 'passengers' // what can be muted while the radio is heard
export type Command =
  | { kind: 'press'; key: string }
  | { kind: 'transmit'; com: Com }
  | { kind: 'split'; pair: [Com, Com] }
  | { kind: 'quiet'; what: Quiet; on: boolean }
  | { kind: 'crew'; on: boolean }
  | { kind: 'spatial'; on: boolean }
  | { kind: 'volume'; of: Level; way: -1 | 0 | 1 }
  | { kind: 'distribute'; what: 'telephone' | 'music'; to: Position[] }
  | { kind: 'address' | 'play' | 'cancel' }

const NUMBERS: Record<string, Com> = { one: 1, two: 2, three: 3 }
const FIGURES: Record<string, string> = { '1': 'one', '2': 'two', '3': 'three' }
// what is said for each source; the keys pressed by saying their name alone
const NAMES: Record<string, Level> = { speaker: 'speaker', pilot: 'pilot', copilot: 'copilot', passenger: 'passengers', pass: 'passengers', marker: 'marker', aux: 'auxiliary', auxiliary: 'auxiliary', telephone: 'telephone', phone: 'telephone', jack: 'telephone', music: 'music' }
const QUIET: Record<string, Quiet> = { 'monitored com': 'monitored', telephone: 'telephone', phone: 'telephone', jack: 'telephone', music: 'music', passenger: 'passengers', pass: 'passengers' }

// heed is what a phrase asks for, or null where it is none the panel knows.
export function heed(phrase: string): Command | null {
  const words = phrase.toLowerCase().replace(/\b(three|3)[- ]?d\b/g, 'spatial').replace(/\bp\s*-?\s*a\b/g, 'address').replace(/[^a-z0-9]+/g, ' ').trim().split(' ').map((x) => FIGURES[x] ?? x)
  const all = words.join(' ')
  let m = /^com (one|two|three)$/.exec(all)
  if (m) return { kind: 'press', key: `com_${NUMBERS[m[1]]}` }
  m = /^(?:mic (one|two|three)|com (one|two|three) mic)$/.exec(all)
  if (m) return { kind: 'transmit', com: NUMBERS[m[1] ?? m[2]] }
  if (all === 'split com') return { kind: 'split', pair: [1, 2] }
  m = /^split (?:com )?(one|two) (two|three)$/.exec(all)
  if (m) return m[1] === m[2] ? null : { kind: 'split', pair: [NUMBERS[m[1]], NUMBERS[m[2]]] }
  if (all === 'nav one' || all === 'nav') return { kind: 'press', key: 'nav_1' }
  if (all === 'nav two') return { kind: 'press', key: 'nav_2' }
  if (all === 'address') return { kind: 'address' }
  if (all === 'marker mute' || all === 'mute marker') return { kind: 'press', key: 'marker' }
  if (all === 'play' || all === 'read back' || all === 'say again') return { kind: 'play' }
  if (all === 'cursor off' || all === 'cursor cancel' || all === 'cancel cursor') return { kind: 'cancel' }
  if (all === 'spatial audio' || all === 'standard audio') return { kind: 'spatial', on: words[0] === 'spatial' }
  if (/^copilot is (passenger|pass|crew)$/.test(all)) return { kind: 'crew', on: words[2] === 'crew' }
  if (/^man(ual)? squelch$/.test(all)) return { kind: 'press', key: 'squelch' }
  m = /^man(?:ual)? squelch (?:threshold|volume) (up|down)$/.exec(all)
  if (m) return { kind: 'volume', of: 'squelch', way: m[1] === 'up' ? 1 : -1 }
  m = /^(\w+) volume(?: (up|down))?$/.exec(all)
  if (m) return NAMES[m[1]] ? { kind: 'volume', of: NAMES[m[1]], way: m[2] === 'up' ? 1 : m[2] === 'down' ? -1 : 0 } : null
  m = /^distribute (telephone|phone|jack|music)(?: to)? (.+)$/.exec(all)
  if (m) return shared(m[1] === 'music' ? 'music' : 'telephone', m[2].split(' '))
  const off = words[0] === 'disable' || words[words.length - 1] === 'disable', rest = all.replace(/^disable | disable$/, '')
  m = /^(?:mute (.+)|(.+) mute)$/.exec(rest)
  if (m) { const what = QUIET[m[1] ?? m[2]]; return what ? { kind: 'quiet', what, on: !off } : null }
  return NAMES[all] ? { kind: 'press', key: NAMES[all] } : null
}
function shared(what: 'telephone' | 'music', to: string[]): Command | null {
  if (to.length === 1 && to[0] === 'all') return { kind: 'distribute', what, to: ['pilot', 'copilot', 'passengers'] }
  if (to.length === 1 && to[0] === 'none') return { kind: 'distribute', what, to: [] }
  const places = to.filter((x) => x !== 'and').map((x) => NAMES[x])
  return places.length && places.every((x) => x === 'pilot' || x === 'copilot' || x === 'passengers') ? { kind: 'distribute', what, to: places as Position[] } : null
}
