// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What each jet's own voice says, and when. The F/A-18C's is its NATOPS's
// (voice.ts). The others' words are in voices.json, spoken by tools/voices, and
// where each comes from is in claude/plans/air-plan.md, 11.2. A jet speaks
// of what the F/A-18C's voice does, in its own words, and of what else a source
// gives it or a close relative; one said to give a tone or a lamp alone is not
// given words.
import type { Language } from './station'
import { type Call, type Condition, HORNET } from './voice'

const TERRAIN: readonly Condition[] = ['PULL UP', 'POWER', 'ROLL LEFT', 'ROLL RIGHT'] // the F/A-18C alone says how to recover
const FIRES: readonly Condition[] = ['ENGINE FIRE LEFT', 'ENGINE FIRE RIGHT']
const ENGINES: readonly Condition[] = ['ENGINE LEFT', 'ENGINE RIGHT']
const MISSILES: readonly Condition[] = ['MISSILE AHEAD', 'MISSILE BEHIND', 'MISSILE LEFT', 'MISSILE RIGHT']
const pull: Call = { on: TERRAIN, say: 'pull-up', repeat: 0 }
const calls = (...rows: [Condition | readonly Condition[], string, number?][]): Call[] => rows.map(([on, say, repeat]) => ({ on: typeof on === 'string' ? [on] : on, say, repeat }))
const sided = (missile: number | undefined) => calls(['MISSILE AHEAD', 'missile-ahead', missile], ['MISSILE BEHIND', 'missile-behind', missile], ['MISSILE LEFT', 'missile-left', missile], ['MISSILE RIGHT', 'missile-right', missile])

// The F-16's red lights all say WARNING and its amber ones CAUTION, a second and
// a half and seven seconds after they light. Its order is the Block 50's.
const FALCON: Call[] = [
  pull,
  ...calls(['ALTITUDE', 'altitude']),
  { on: [...FIRES, ...ENGINES, 'FLIGHT CONTROLS'], say: 'warning', delay: 1.5 },
  ...calls(['DISPENSING', 'dispensing'], ['DECOYS LOW', 'low'], ['DECOYS OUT', 'out'], ['LOCK', 'lock']),
  { on: ['CAUTION'], say: 'caution', delay: 7 },
  ...calls(['BINGO', 'bingo']),
]
const WARTHOG: Call[] = [
  pull,
  ...calls(['ALTITUDE', 'altitude'], ['ENGINE FIRE LEFT', 'engine-fire-left'], ['ENGINE FIRE RIGHT', 'engine-fire-right'], ['AUTOPILOT', 'autopilot'], ['SPEED BRAKES', 'speed-brakes', 5]),
]
const RAPTOR: Call[] = [
  pull,
  ...calls(
    ['ENGINE FIRE LEFT', 'engine-fire-left'], ['ENGINE FIRE RIGHT', 'engine-fire-right'], ['ALTITUDE', 'altitude'], ['FLIGHT CONTROLS', 'flight-controls'], ['FLAMEOUT', 'flameout'],
    ['ENGINE LEFT', 'engine-left'], ['ENGINE RIGHT', 'engine-right'], ['CHECK GEAR', 'gear', 5], ['FUEL LOW', 'fuel-low'], ['BINGO', 'bingo'],
  ),
]
const LIGHTNING: Call[] = [
  pull,
  ...calls([FIRES, 'engine-fire'], ['ALTITUDE', 'altitude'], ['FLIGHT CONTROLS', 'flight-controls'], ['FLAMEOUT', 'flameout'], [ENGINES, 'engine'], ['CHECK GEAR', 'gear', 5], ['FUEL LOW', 'fuel-low'], ['BINGO', 'bingo']),
]
const TYPHOON: Call[] = [
  pull,
  ...calls(
    ['SPEED LOW', 'speed-low', 3], ['ALTITUDE', 'altitude'], ['ENGINE FIRE LEFT', 'engine-fire-left'], ['ENGINE FIRE RIGHT', 'engine-fire-right'], ['FLIGHT CONTROLS', 'flight-controls'],
    ['ENGINE LEFT', 'engine-left'], ['ENGINE RIGHT', 'engine-right'], ['CHECK GEAR', 'gear', 5], ['FUEL LOW', 'fuel-low'], ['BINGO', 'bingo'],
  ),
]
const SUKHOI: Call[] = [
  pull,
  ...sided(undefined),
  ...calls(
    ['ENGINE FIRE LEFT', 'engine-fire-left', 10], ['ENGINE FIRE RIGHT', 'engine-fire-right', 10], ['FLIGHT CONTROLS', 'flight-controls'], ['ALTITUDE', 'altitude'],
    ['ENGINE LEFT', 'engine-left'], ['ENGINE RIGHT', 'engine-right'], ['CHECK GEAR', 'gear', 5], ['FUEL LOW', 'fuel-low'], ['BINGO', 'bingo'],
  ),
]
// The Chinese jets' are the J-10's messages, as the press lists them; the J-15T's
// and J-35's gear and fires are in the words a J-15 was heard to use.
const chinese = (missiles: Call[], fire: string, gear: string): Call[] => [
  pull,
  ...missiles,
  ...calls(
    ['ENGINE FIRE LEFT', `${fire}-left`, 10], ['ENGINE FIRE RIGHT', `${fire}-right`, 10], ['FLIGHT CONTROLS', 'flight-controls'], ['SPEED LOW', 'stall', 3], ['TRACKED', 'tracked', 5], ['FLAMEOUT', 'flameout'],
    ['ENGINE LEFT', 'engine-left'], ['ENGINE RIGHT', 'engine-right'], ['CHECK GEAR', gear, 5], ['ALTITUDE', 'altitude'], ['FUEL LOW', 'fuel-low'], ['BINGO', 'bingo'], ['LOCK', 'lock'],
  ),
]
const missile = calls([MISSILES, 'missile', 4])

// Voice is a jet's calls, and by language the speaker whose recordings
// (assets/voice) they are.
interface Voice {
  calls: readonly Call[]
  speakers: Partial<Record<Language, string>>
}
const FALCONS: Voice = { calls: FALCON, speakers: { english: 'f16' } }
const LIGHTNINGS: Voice = { calls: LIGHTNING, speakers: { english: 'f35' } }
const CHINESE = { chinese: 'chinese', english: 'chinese-english' }
export const VOICES: Record<string, Voice> = {
  a10c: { calls: WARTHOG, speakers: { english: 'a10' } },
  f16c52: FALCONS,
  f16c52plus: FALCONS,
  f22: { calls: RAPTOR, speakers: { english: 'f22' } },
  f35a: LIGHTNINGS,
  f35b: LIGHTNINGS,
  f35c: LIGHTNINGS,
  fa18c: { calls: HORNET, speakers: { english: '' } },
  j15t: { calls: chinese(missile, 'engine-fire', 'lower-gear'), speakers: CHINESE },
  j20: { calls: chinese(missile, 'engine-alight', 'gear'), speakers: CHINESE },
  j35: { calls: chinese(sided(4), 'engine-fire', 'lower-gear'), speakers: CHINESE },
  rafale: { calls: TYPHOON, speakers: { english: 'rafale' } },
  su57: { calls: SUKHOI, speakers: { russian: 'russian', english: 'russian-english' } },
  typhoon: { calls: [...TYPHOON, ...calls(['TANKS EMPTY', 'tanks-empty'])], speakers: { english: 'typhoon' } },
}

const FILES: Record<string, string> = Object.fromEntries(
  Object.entries(import.meta.glob<string>(['../assets/voice/*.mp3', '../assets/voice/{a10,f16,f22,f35,typhoon,rafale,russian,russian-english,chinese,chinese-english}/*.mp3'], { query: '?url&no-inline', import: 'default', eager: true })).map(([path, url]) => [path.replace(/^.*\/voice\/|\.mp3$/g, ''), url])
)

// voice is an aircraft's calls and, for each condition, its recording's address,
// in the language its cockpit is shown in.
export function voice(kind: string, language: Language): { calls: readonly Call[]; recordings: Partial<Record<Condition, string>> } {
  const { calls, speakers } = VOICES[kind] ?? VOICES.fa18c
  const speaker = speakers[language] ?? Object.values(speakers)[0]
  const recordings = Object.fromEntries(calls.flatMap(({ on, say }) => on.map((condition) => [condition, FILES[speaker ? `${speaker}/${say}` : say]])))
  return { calls, recordings }
}
