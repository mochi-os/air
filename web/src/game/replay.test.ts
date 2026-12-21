// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { filename, identity, publish, recording, settle } from './replay'
import * as stores from './stores'

// The recording has to carry the key of the history row it belongs to, and the
// two kinds of row are keyed differently (#118). Getting this wrong is silent:
// the recorder keeps filling memory for a whole match and nothing can reach
// what it produced, because MatchLog offers the in-memory copy only when
// `replay.session === m.session` and the upload binds on (session, started).
describe('identity', () => {
  it('keys a single-player recording on the local pair', () => {
    expect(identity(false, '', 0, 1700)).toEqual({
      session: 'local-1700',
      started: 1700,
    })
  })

  it('keys a multiplayer recording on the world session and the match start', () => {
    // NOT "local-"+mission_began, which is what shipped: net_finish writes the
    // row with the world's session and match_started, so a local key matched
    // no row and the recording was unreachable by either route.
    expect(identity(true, 'world-session-42', 900, 1700)).toEqual({
      session: 'world-session-42',
      started: 900,
    })
  })

  it('uses the match start, not the local mission start, when they differ', () => {
    // They always differ: mission_began is set when the flight begins,
    // match_started when net_dial resolves. Pinning this separately means the
    // session half of the previous case cannot carry the test on its own.
    const row = identity(true, 'world-session-42', 900, 1700)
    expect(row?.started).not.toBe(1700)
  })

  it('binds to nothing when multiplayer never got a welcome', () => {
    // match_started stays 0, net_finish writes no row, so there is nothing for
    // an upload to attach to and it must not be attempted.
    expect(identity(true, 'world-session-42', 0, 1700)).toBeNull()
  })

  it('still produces a single-player row when the world session is absent', () => {
    expect(identity(false, '', 0, 42)).toEqual({
      session: 'local-42',
      started: 42,
    })
  })
})

// What outlives the engine is the recording, not the engine: the function the
// engine publishes is one of its own and reaches everything it made, so when
// it stops it settles the recording as a value in its place.
describe('a recording after its engine stops', () => {
  it('is the value settled, and the function published is let go', () => {
    let calls = 0
    publish(() => {
      calls++
      return { text: 'live', session: 'local-1', started: 1, kind: 'flight' }
    })
    expect(recording()?.text).toBe('live')
    settle({ text: 'final', session: 'local-1', started: 1, kind: 'flight' })
    expect(recording()?.text).toBe('final')
    expect(calls).toBe(1)
  })
  it('is settled by the engine as it stops, before anything else is torn down', () => {
    const engine = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
    const at = engine.indexOf('  function stop() {')
    const stop = engine.slice(at, engine.indexOf('\n  }\n', at))
    expect(stop).toMatch(/exit_match\(\)[^\n]*\n\s*if\(!playback\) settle_recording\(recording_file\(\)\)/)
  })
})

// A downloaded recording is named in the player's time zone setting, the zone
// the flight log's Date column reads, not the browser's, so the file and the
// row it came from tell the same time.
describe('the downloaded recording is named in the player\'s time zone', () => {
  const started = Date.UTC(2026, 11, 5, 15, 55, 3)
  it('names the flight in the zone the setting holds', () => {
    expect(filename(started, 'Asia/Tokyo')).toBe('20261206_005503.acmi')
    expect(filename(started, 'America/Chicago')).toBe('20261205_095503.acmi')
    expect(filename(started, 'UTC')).toBe('20261205_155503.acmi')
  })
})

// A replay reads the rounds burning on a jet's rails from its Cooking channel
// (#596), by the names the recording wrote: one made before the catalogue
// split names a wingtip's round tip9 and a single wing AIM-9 9m2, which the
// launch order today calls 9m9 and 9m2a.
describe('a recording made before the catalogue split', () => {
  const engine = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
  const block = /\n\t\{ const cooking=String\(pose\.properties\.Cooking\?\?""\);[^\n]*\n/.exec(engine)?.[0] ?? ''
  const replayed = (channel: string) => {
    expect(block).not.toBe('')
    const st: stores.Rails = { loadout: stores.PRESETS.fox2, msl: 6 }
    new Function('st', 'pose', 'adopt', 'stores_renamed', 'store_fires', 'dt', block)(st, { properties: { Cooking: channel } }, stores.adopt, stores.renamed, () => {}, 1 / 60)
    return { first: stores.sequence(st).heaters[0], burning: stores.burning(st) }
  }
  it('burns its round first in the launch order, by today\'s name', () => {
    expect(replayed('tip9')).toEqual({ first: '9m9', burning: ['9m9'] })
    expect(replayed('tip1+9m2')).toEqual({ first: '9m2a', burning: ['9m1', '9m2a'] })
    expect(replayed('9m3a')).toEqual({ first: '9m3a', burning: ['9m3a'] }) // today's names as they are
  })
})
