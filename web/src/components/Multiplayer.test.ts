// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

// The lobby row's Cancel button (#34). A match is an offer only until anyone
// connects, and its creator flies it the moment it is made, so a Cancel tied
// to the offer flag vanished a second after the match appeared. The button
// stays for the creator's own match while it stands empty, which is what the
// server's withdraw now honours too.
const source = readFileSync(fileURLToPath(new URL('./Multiplayer.tsx', import.meta.url)), 'utf8')

describe('the lobby row', () => {
  it('offers Cancel on your own match while it is an offer or stands empty', () => {
    expect(source).toMatch(/\{pilot\s*&&\s*s\.mine\s*&&\s*\(s\.offer \|\| \(s\.players \?\? \[\]\)\.length === 0\)\s*&&\s*\(/)
    expect(source).toMatch(/await world_withdraw\(address, pilot\)/)
  })
})

// A failed create (#97): its own message beside its own button, where the
// player who pressed it is looking, and kept after the loadout dialog that
// made the create has closed.
describe('creating a match', () => {
  // The form may be closed while its create is out, so the failure is shown
  // beside the bottom row's Create match, which a create in flight keeps
  // from closing the form (#569); only the next attempt clears it.
  it('shows a failure beside Create match, until the next attempt', () => {
    expect(source).toMatch(/const create = async \(\) => \{\s*setFault\(null\)/)
    expect(source).toMatch(/\} catch \(e\) \{\s*setFault\(e\)\s*\}/)
    expect(source.match(/setFault\(/g)).toHaveLength(2)
    expect(source.match(/\{fault !== null && \(/g)).toHaveLength(1)
    const bottom = source.indexOf("<div className='flex justify-end gap-2'>") // the page's own row, below the form
    expect(bottom).toBeGreaterThan(0)
    const start = source.indexOf('{fault !== null && (')
    expect(start).toBeGreaterThan(bottom)
    const row = source.slice(start, source.indexOf('<Trans>Create match</Trans>', start))
    expect(row).toMatch(/<LobbyFailure\s+error=\{fault\}\s+fallback=\{<Trans>Could not create the match<\/Trans>\}/)
    expect(row).toMatch(/disabled=\{!status \|\| busy \|\| waiting\}\s+onClick=\{\(\) => setMaking\(\(v\) => !v\)\}/)
  })
})

// Air-to-ground is for developers until it is opened to every player
// (game/ground.ts): only their create form offers it, only they see such a
// match listed, and a match carries the rule only when it is on.
describe('air-to-ground', () => {
  it('is offered, sent and listed to developers alone', () => {
    expect(source).toMatch(/\{available\(\) && \(\s*<div className='flex items-center gap-2'>\s*<Switch\s+id='rule-ground'/)
    expect(source).toMatch(/\.\.\.\(ground && available\(\) \? \{ ground: true \} : \{\}\)/)
    expect(source).toMatch(/available\(\)\s*\?\s*view\.sessions\s*:\s*view\.sessions\.filter\(\(s\) => s\.parameters\?\.ground !== true\)/)
  })
})

// A lobby failure in the player's language (#99): by its kind, and a reason a
// server named only through the reasons the page knows.
describe('a lobby failure', () => {
  it('is worded by its kind, never as the browser or the server put it', () => {
    expect(source).not.toMatch(/getErrorMessage/)
    expect(source).toMatch(/Object\.prototype\.hasOwnProperty\.call\(REFUSALS, error\.reason\)\s*\)\s*return <>\{REFUSALS\[error\.reason\]\}<\/>/)
    for (const kind of ['unreachable', 'timeout', 'malformed']) expect(source).toContain(`error.kind === '${kind}'`)
    expect(source).toContain('<Trans>The world server answered with error {status}</Trans>')
    expect(source).not.toMatch(/\{error\.(reason|message)\}/)
  })

  it("shows the poll's failure on the status line", () => {
    expect(source).toMatch(/setFailure\(view\.failure \?\? null\)/)
    expect(source).toMatch(/\{failure \? \(\s*<LobbyFailure\s+error=\{failure\}\s+fallback=\{<Trans>World server not reachable<\/Trans>\}/)
  })
})

// The recordings question on the way into a match (#106): every join and
// create passes through the loadout dialog, so it is asked there.
describe('the loadout dialog', () => {
  it('asks the recordings question, and its Join or Create and fly answers it', () => {
    expect(source).toMatch(/\{loadout\([^]*?\)\}\s*\{sharing\}\s*<ResponsiveDialogFooter>/)
    expect(source).toMatch(/const fly = \(\) => \{\s*const now = pending\s*setPending\(null\)\s*if \(!now\) return\s*onFly\?\.\(\)/)
  })
})

describe('the match mode', () => {
  it("names the open mode in its own sense, as the flight log does (#120)", () => {
    expect(source).toContain("<Trans context='match mode'>Open</Trans>")
    expect(source).not.toMatch(/<Trans>Open<\/Trans>/)
  })
})

// The server page around the panel (MissionSetup.tsx).
const menu = readFileSync(fileURLToPath(new URL('./MissionSetup.tsx', import.meta.url)), 'utf8')
const flow = menu.slice(menu.indexOf('function ServerFlow('), menu.indexOf('function SharingSwitch('))
const chat = menu.slice(menu.indexOf('function LobbyChat('), menu.indexOf('function bookmarked('))

describe('entering a server', () => {
  it('writes the entry to the config only once it has loaded (#96)', () => {
    expect(flow).toMatch(/if \(settled\) onChange\(lobby_enter\(config, chosen\)\)\s*else setHeld\(chosen\)/)
    expect(flow).toMatch(/if \(!settled \|\| !held\) return\s*onChange\(lobby_enter\(config, held\)\)\s*setHeld\(''\)/)
    expect(flow).toMatch(/const \[held, setHeld\] = useState\(initial\)/)
  })

  it('mints nothing during render (#110)', () => {
    expect(menu).not.toContain('randomUUID')
  })

  it("hands the server its own token, worked out from the account's loaded secret (#102)", () => {
    expect(flow).toMatch(/const secret = settled \? String\(config\.pilot \?\? ''\) : ''/)
    expect(flow).toMatch(/void pilot_token\(secret, lobby\)\.then/)
    expect(flow).toMatch(/\n\s*pilot=\{pilot\}\n/)
    expect(flow).toMatch(/if \(pilot\) void world_withdraw\(lobby, pilot\)/)
    expect(flow).not.toMatch(/config\.pilot\s*\|\|/)
  })

  // A match entered before the token is known had no owner (#568): the page
  // hands the panel undefined until it is, null where none can be had, and
  // the panel creates and joins nothing while it waits.
  it('enters no match until the token is known, and says so', () => {
    const expression = /const pilot = (!settled[^]*?: undefined)\n/.exec(flow)![1]
    const pilot = (settled: boolean, secret: string, held: string, token: { key: string; value?: string } | null, key = 'k') =>
      new Function('settled', 'secret', 'held', 'token', 'key', `return ${expression}`)(settled, secret, held, token, key)
    expect(pilot(false, '', '', null)).toBeUndefined() // config/load has not answered
    expect(pilot(true, '', 'server', null)).toBeUndefined() // the secret entering mints is on its way
    expect(pilot(true, 's', '', null)).toBeUndefined() // the digest is out
    expect(pilot(true, 's', '', { key: 'old', value: 'x' })).toBeUndefined() // another server's
    expect(pilot(true, 's', '', { key: 'k', value: 'token' })).toBe('token')
    expect(pilot(true, 's', '', { key: 'k' })).toBeNull() // no SubtleCrypto
    expect(pilot(true, '', '', null)).toBeNull()
    expect(source).toMatch(/const waiting = pilot === undefined/)
    expect(source).toMatch(/if \(!status \|\| waiting\) return/) // join()
    expect(source).toMatch(/const closed =\s*waiting \|\|/) // every row and its buttons
    expect(source).toMatch(/<Button onClick=\{fly\} disabled=\{busy \|\| waiting\}>/) // the loadout dialog's confirm
    expect(source).toMatch(/disabled=\{!status \|\| waiting\}\s+loading=\{busy\}/) // Create and fly
    expect(source).toMatch(/\{waiting && \(\s*<>\s*\{' '\}\s*· <Trans>Loading your account…<\/Trans>/)
    expect(source).toMatch(/lobby_watch\(address, 'air', pilot \?\? undefined,/)
    expect(source).toMatch(/pilot: pilot \?\? undefined,\n\s*game: 'air',/)
  })

  it('asks the recordings question in the loadout dialog, and records the answer on flying (#106)', () => {
    expect(flow).toMatch(/sharing=\{\s*<SharingSwitch\s+sharing=\{config\.sharing\}\s+onChange=\{\(v\) => set\('sharing', v\)\}\s*\/>\s*\}/)
    expect(flow).toMatch(/onFly=\{\(\) => \{\s*if \(config\.sharing === undefined\) set\('sharing', true\)\s*\}\}/)
  })
})

describe('the lobby chat', () => {
  it('keeps the line until the server has it, and sends one line once (#112)', () => {
    const say = chat.slice(chat.indexOf('const say = async'), chat.indexOf('return (', chat.indexOf('const say = async')))
    const sent = say.indexOf('await world_say(address, name, words)')
    const cleared = say.indexOf("lineRef.current.value = ''")
    expect(sent).toBeGreaterThan(0)
    expect(cleared).toBeGreaterThan(sent)
    expect(say).toMatch(/if \(!words \|\| flight\.current\) return\s*flight\.current = true/)
    expect(say).toMatch(/finally \{\s*flight\.current = false\s*setSending\(false\)/)
    expect(chat).toMatch(/loading=\{sending\}\s*icon=\{<Send className='size-4' \/>\}/)
  })

  it('words a failed send by its kind (#99)', () => {
    expect(chat).toMatch(/<LobbyFailure\s+error=\{failure\}\s+fallback=\{<Trans>Could not send the message<\/Trans>\}/)
    expect(menu).not.toMatch(/getErrorMessage/)
  })
})

describe('the loadout', () => {
  // The dialog's content stays mounted for its exit animation: read from
  // pending, now null, a join's editor re-rendered as the create form's fight
  // and armed that fight's loadout under the join already sent.
  it('keeps the fight the loadout dialog was opened for while it closes, and arms anchored teams as BVR', () => {
    expect(source).toContain('const shown = pending ?? opened.current')
    expect(source).toMatch(/\{loadout\(\s*shown\?\.kind === 'join'/)
    expect(source).toMatch(/\{shown\?\.kind === 'create' \?/)
    expect(source).toMatch(/parameters: \{ weapons, \.\.\.\(mode === 'joust' \? \{ start \} : \{\}\), \.\.\.\(mode === 'teams' \? \{ spaced \} : \{\}\) \}/)
  })
  it('spells the centre station as the rest of the base English does (#119)', () => {
    expect(menu).toContain('<Trans>Centreline</Trans>')
    expect(menu).not.toContain('Centerline')
  })

  it('arms each start with the loadout it keeps, single player\u2019s and a match\u2019s, and offers no presets (#293)', () => {
    expect(menu).toMatch(/<Armed\s+config=\{config\}\s+settled=\{settled\}\s+onChange=\{onChange\}\s+start=\{start_of\(config\)\}\s+fight=\{solo\(config\)\}/)
    expect(menu).toMatch(/<Armed\s+config=\{config\}\s+settled=\{settled\}\s+onChange=\{onChange\}\s+start=\{fight_of\(fight\)\}\s+fight=\{rival\(fight\)\}/)
    expect(menu).toMatch(/<MissionPanel\s+config=\{config\}\s+settled=\{settled\}/)
    // A change of start puts its loadout in hand, once config/load has answered:
    // an arm before it is an edit the load lays over the saved kept loadouts.
    expect(menu).toMatch(/useEffect\(\(\) => \{\s*if \(settled && config\.armed !== start\) onChange\(arm\(config, start\)\)\s*\}, \[config, settled, onChange, start\]\)/)
    expect(menu).not.toMatch(/onPreset|preset_cell|DropdownMenu|t`Presets`/)
    expect(menu).toContain("<div className='flex flex-col justify-end'>{[5].map(cell)}</div>") // the centreline alone at the middle column's foot
  })

  // A developer's &stores fit is asked for in the join, which the engine
  // flies in a match, so the server grants the jet the pilot flies (#599).
  it("asks the server for a developer's fit in the join", () => {
    expect(source).toMatch(/import \{ developer \} from '\.\.\/game\/stores'/)
    expect(source).toMatch(/const request = \{ \.\.\.params, stores: developer\(\) \?\? stores, fuel, chaff \}/)
  })
})
