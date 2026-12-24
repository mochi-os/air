// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Join, WorldSession, WorldStatus } from '../game/net'

// The server page's decisions (Multiplayer.tsx and the server flow in
// MissionSetup.tsx), run as the functions those components call (game/net.ts).
// The loadout a start keeps and the recordings question are the config's own
// rules, tested beside it (lib/config.test.ts).

vi.mock('@mochi/web', () => ({ createAppClient: () => ({}) }))
const net = await import('../game/net')
const { fight_of } = await import('../lib/config')
const { developer } = await import('../game/stores')
const { LobbyError } = net

afterEach(() => {
  vi.unstubAllGlobals()
})

const status: WorldStatus = {
  name: 'World',
  version: 'v',
  protocol: 1,
  games: ['air'],
  sessions: 2,
  players: 1,
  address: 'https://w.example:4433/play',
  certificate: { hash: 'h', expires: 0 },
}
const match = (over: Partial<WorldSession> = {}): WorldSession => ({
  session: 's',
  game: 'air',
  mode: 'furball',
  label: 'a match',
  capacity: 8,
  players: [],
  created: 0,
  state: 'active',
  ...over,
})
const flown = [{ name: 'Bo', slot: 0 }]

// The lobby row's Cancel button (#34). A match is an offer only until anyone
// connects, and its creator flies it the moment it is made, so a Cancel tied
// to the offer flag vanished a second after the match appeared. The button
// stays for the creator's own match while it stands empty, which is what the
// server's withdraw now honours too.
// players and developers are what each may use (net.ts LobbyOpen).
const players = { ground: false, aircraft: false }
const developers = { ground: true, aircraft: true }

describe('the lobby row', () => {
  const cancel = (session: WorldSession, pilot: string | null | undefined) => net.lobby_row(session, pilot).cancel
  const closed = (session: WorldSession, pilot: string | null | undefined) => net.lobby_row(session, pilot).closed

  it('offers Cancel on your own match while it is an offer or stands empty', () => {
    expect(cancel(match({ mine: true, offer: true }), 'token')).toBe('token') // the token that withdraws it
    expect(cancel(match({ mine: true, offer: false }), 'token')).toBe('token') // flown and left: it stands empty
    expect(cancel(match({ mine: true, offer: true, players: flown }), 'token')).toBe('token')
    expect(cancel(match({ mine: true, offer: false, players: flown }), 'token')).toBeNull() // one somebody is flying is theirs now
    expect(cancel(match({ mine: true, players: flown }), 'token')).toBeNull()
    expect(cancel(match({ offer: true }), 'token')).toBeNull() // somebody else's
    expect(cancel(match({ mine: false, offer: true }), 'token')).toBeNull()
    for (const none of [null, undefined, '']) expect(cancel(match({ mine: true, offer: true }), none)).toBeNull() // nothing to withdraw it with
  })

  it('closes a full or a finished match to the row and every button in it', () => {
    const open = match({ capacity: 2, players: flown })
    expect(closed(open, 'token')).toBe(false)
    expect(closed(match({ capacity: 1, players: flown }), 'token')).toBe(true)
    expect(closed(match({ capacity: 2, players: [...flown, ...flown, ...flown] }), 'token')).toBe(true)
    expect(closed(match({ state: 'finished' }), 'token')).toBe(true)
  })
})

// A failed create (#97): its own message beside its own button, where the
// player who pressed it is looking, and kept after the loadout dialog that
// made the create has closed.
describe('creating a match', () => {
  const step = net.lobby_creating
  const after = (...events: Parameters<typeof step>[1][]) => events.reduce(step, net.LOBBY_CREATING)
  const error = new LobbyError('refused', 400, 'full')

  // The form may be closed once its create is back, so the failure is kept
  // beside the bottom row's Create match; only the next attempt clears it.
  it('shows a failure beside Create match, until the next attempt', () => {
    expect(net.LOBBY_CREATING).toEqual({ making: false, busy: false, fault: null })
    const failed = after({ kind: 'toggle' }, { kind: 'attempt' }, { kind: 'failed', error })
    expect(failed).toEqual({ making: true, busy: false, fault: error })
    const shut = step(failed, { kind: 'close' }) // the form's own Cancel
    expect(shut).toEqual({ making: false, busy: false, fault: error })
    expect(step(failed, { kind: 'toggle' })).toEqual({ making: false, busy: false, fault: error }) // or Create match, closing it
    expect(step(shut, { kind: 'toggle' })).toEqual({ making: true, busy: false, fault: error }) // and opening it again
    const again = step(shut, { kind: 'attempt' })
    expect(again).toEqual({ making: false, busy: true, fault: null })
    expect(step(again, { kind: 'made' })).toEqual({ making: false, busy: false, fault: null })
  })

  it('keeps a failure that names nothing, to show the fallback', () => {
    expect(after({ kind: 'attempt' }, { kind: 'failed', error: undefined }).fault).not.toBeNull()
  })

  // A create in flight keeps the form from closing (#569).
  it('keeps the form as it is while its create is out', () => {
    const out = after({ kind: 'toggle' }, { kind: 'attempt' })
    expect(out).toEqual({ making: true, busy: true, fault: null })
    expect(step(out, { kind: 'toggle' })).toBe(out)
    expect(step(out, { kind: 'close' })).toBe(out)
    expect(step(step(out, { kind: 'made' }), { kind: 'close' })).toEqual({ making: false, busy: false, fault: null })
  })

  it('carries the rules the form chose: the class, a joust’s start, a teams match’s sides', () => {
    const bots = { drone: 1, novice: 0, intermediate: 0, expert: 2, superhuman: 0 }
    const blue = { drone: 0, novice: 3, intermediate: 0, expert: 0, superhuman: 0 }
    const form = { mode: 'furball', tod: 'night', clouds: 'cumulus', weapons: 'open', start: 'bvr', spaced: true, cheats: { fuel: true }, ground: false, bots, blue } as const
    expect(net.lobby_rules(form, players)).toEqual({ tod: 'night', clouds: 'cumulus', weapons: 'open', missiles: true, bots, cheats: { fuel: true } }) // an open match has no start rule
    expect(net.lobby_rules({ ...form, mode: 'joust', weapons: 'guns' }, players)).toEqual({ tod: 'night', clouds: 'cumulus', weapons: 'guns', missiles: false, start: 'bvr', bots, cheats: { fuel: true } })
    expect(net.lobby_rules({ ...form, mode: 'teams', weapons: 'fox2' }, players)).toEqual({ tod: 'night', clouds: 'cumulus', weapons: 'fox2', missiles: true, spaced: true, bots: { red: bots, blue }, cheats: { fuel: true } })
  })
})

// An aircraft not released is a developer's the same way, by a gate of its own
// (game/aircraft.ts): opening air-to-ground opens none of them.
describe('the aircraft a match allows', () => {
  const counts = { drone: 0, novice: 0, intermediate: 0, expert: 0, superhuman: 0 }
  const form = { mode: 'furball', tod: 'day', clouds: 'none', weapons: 'open', start: 'merge', spaced: false, cheats: {}, ground: false, aircraft: ['j20'], bots: counts, blue: counts } as const
  const made = { ...form, aircraft: [...form.aircraft] }

  it('are listed in a match only by a developer who chose them', () => {
    expect(net.lobby_rules(made, developers)).toMatchObject({ aircraft: ['j20'] })
    expect(net.lobby_rules(made, players)).not.toHaveProperty('aircraft')
    expect(net.lobby_rules(made, { ground: true, aircraft: false })).not.toHaveProperty('aircraft')
    expect(net.lobby_rules({ ...made, aircraft: [] }, developers)).not.toHaveProperty('aircraft')
  })

  it('hide a match with one not released from players, whatever else is open to them', () => {
    const sessions = [match({ session: 'a' }), match({ session: 'j', parameters: { aircraft: ['j20'] } }), match({ session: 'f', parameters: { aircraft: ['fa18c'] } }), match({ session: 'g', parameters: { ground: true } })]
    expect(net.lobby_listed(sessions, developers).map((s) => s.session)).toEqual(['a', 'j', 'f', 'g'])
    expect(net.lobby_listed(sessions, players).map((s) => s.session)).toEqual(['a', 'f'])
    expect(net.lobby_listed(sessions, { ground: true, aircraft: false }).map((s) => s.session)).toEqual(['a', 'f', 'g'])
    expect(net.lobby_listed(sessions, { ground: false, aircraft: true }).map((s) => s.session)).toEqual(['a', 'j', 'f'])
  })

  it('reach the loadout dialog of a match being made', () => {
    expect(net.lobby_fight({ kind: 'create' }, made).parameters).toEqual({ weapons: 'open', aircraft: ['j20'] })
  })
})

// Air-to-ground is for developers until it is opened to every player
// (game/ground.ts): only their create form offers it, only they see such a
// match listed, and a match carries the rule only when it is on.
describe('air-to-ground', () => {
  it('is sent and listed to developers alone', () => {
    const counts = { drone: 0, novice: 0, intermediate: 0, expert: 0, superhuman: 0 }
    const form = { mode: 'furball', tod: 'day', clouds: 'none', weapons: 'open', start: 'merge', spaced: false, cheats: {}, ground: true, bots: counts, blue: counts } as const
    expect(net.lobby_rules(form, developers)).toMatchObject({ ground: true })
    expect(net.lobby_rules(form, players)).not.toHaveProperty('ground') // a form that is not a developer's sends none, whatever it holds
    expect(net.lobby_rules({ ...form, ground: false }, developers)).not.toHaveProperty('ground')
    const sessions = [match({ session: 'a' }), match({ session: 'g', parameters: { ground: true } }), match({ session: 'b', parameters: { ground: false, weapons: 'guns' } })]
    expect(net.lobby_listed(sessions, developers).map((s) => s.session)).toEqual(['a', 'g', 'b'])
    expect(net.lobby_listed(sessions, players).map((s) => s.session)).toEqual(['a', 'b'])
  })
})

// A lobby failure in the player's language (#99): by its kind, and a reason a
// server named only through the reasons the page knows.
describe('a lobby failure', () => {
  const wording = net.lobby_wording

  it('is worded by its kind, never as the browser or the server put it', () => {
    for (const kind of ['unreachable', 'timeout', 'malformed'] as const) expect(wording(new LobbyError(kind, 200, 'rate'))).toEqual({ kind })
    expect(wording(new LobbyError('status', 502))).toEqual({ kind: 'status', status: 502 })
    for (const reason of ['rate', 'full', 'offers']) expect(wording(new LobbyError('refused', 429, reason))).toEqual({ kind: 'refused', reason })
    // A reason the page does not know is the server's own text: the failure
    // is shown by its status, as one naming no reason is.
    expect(wording(new LobbyError('refused', 400, 'visit evil.example to go on'))).toEqual({ kind: 'status', status: 400 })
    for (const reason of ['constructor', 'toString', '__proto__', 'hasOwnProperty', 'length', '0'])
      expect(wording(new LobbyError('refused', 400, reason))).toEqual({ kind: 'status', status: 400 }) // not a name every table has
    expect(wording(new LobbyError('status', 500, 'rate'))).toEqual({ kind: 'status', status: 500 }) // a reason words a refusal alone
  })

  it('leaves anything that is not a world server’s failure to the caller’s own words', () => {
    for (const other of [new TypeError('Failed to fetch'), new Error('rate'), 'rate', { kind: 'timeout' }, null, undefined])
      expect(wording(other)).toEqual({ kind: 'fallback' })
  })
})

// The server page around the panel (MissionSetup.tsx).
describe('entering a server', () => {
  const cache = { world: '', pilot: 'c'.repeat(32), servers: 'https://theirs.example' } // another account's, or the defaults
  const loaded = { world: '', pilot: 'a'.repeat(32), servers: 'https://mine.example' }

  it('writes the entry to the config only once it has loaded (#96)', () => {
    // A bookmark, as the page opens: the server is held, nothing is written.
    const before = net.lobby_hold(false, cache, 'https://x.example')
    expect(before).toEqual({ config: null, held: 'https://x.example' })
    // The load answers: written to the config it answered, the account's own
    // secret and recent servers standing.
    const written = net.lobby_hold(true, loaded, before.held)
    expect(written).toEqual({
      config: { world: 'https://x.example', pilot: loaded.pilot, servers: 'https://x.example\nhttps://mine.example' },
      held: '',
    })
    // And once: nothing is held any more, so nothing is written again.
    expect(net.lobby_hold(true, written.config!, written.held)).toEqual({ config: null, held: '' })
    expect(net.lobby_hold(false, cache, '')).toEqual({ config: null, held: '' })
  })

  it('writes an entry made after the load at once', () => {
    expect(net.lobby_hold(true, loaded, 'https://y.example')).toEqual({ config: net.lobby_enter(loaded, 'https://y.example'), held: '' })
  })

  // The secret is minted on entering, by the handler or the effect that
  // writes the entry, and from the config as loaded (#110).
  it('mints nothing while it holds an entry', () => {
    const real = globalThis.crypto
    const random = vi.fn((bytes: Uint8Array) => real.getRandomValues(bytes))
    vi.stubGlobal('crypto', { getRandomValues: random }) // no randomUUID: an insecure context has none
    const fresh = { world: '', pilot: '', servers: '' }
    expect(net.lobby_hold(false, fresh, 'https://x.example').config).toBeNull()
    expect(random).not.toHaveBeenCalled()
    expect(net.lobby_hold(true, fresh, 'https://x.example').config?.pilot).toMatch(/^[0-9a-f]{32}$/)
    expect(random).toHaveBeenCalledTimes(1)
  })

  it("hands the server its own token, worked out from the account's loaded secret (#102)", async () => {
    expect(net.pilot_secret(false, cache)).toBe('') // the cache's is not this account's until the load says so
    expect(net.pilot_secret(true, loaded)).toBe(loaded.pilot)
    expect(net.pilot_secret(true, {})).toBe('')
    // The page's token is the one worked out for this secret and this server.
    const lobby = 'https://w.example:4433'
    const secret = net.pilot_secret(true, loaded)
    const key = secret + '\n' + lobby
    const value = await net.pilot_token(secret, lobby)
    expect(value).toMatch(/^[0-9a-f]{64}$/)
    expect(net.pilot_known(true, secret, '', { key, value }, key)).toBe(value)
    expect(net.pilot_known(true, secret, '', { key: secret + '\nhttps://other.example:4433', value }, key)).toBeUndefined()
  })

  // A match entered before the token is known had no owner (#568): the page
  // hands the panel undefined until it is, null where none can be had, and
  // the panel creates and joins nothing while it waits.
  it('enters no match until the token is known, and says so', () => {
    const pilot = (settled: boolean, secret: string, held: string, token: { key: string; value?: string } | null, key = 'k') =>
      net.pilot_known(settled, secret, held, token, key)
    expect(pilot(false, '', '', null)).toBeUndefined() // config/load has not answered
    expect(pilot(false, 's', '', { key: 'k', value: 'token' })).toBeUndefined()
    expect(pilot(true, '', 'server', null)).toBeUndefined() // the secret entering mints is on its way
    expect(pilot(true, 's', '', null)).toBeUndefined() // the digest is out
    expect(pilot(true, 's', '', { key: 'old', value: 'x' })).toBeUndefined() // another server's
    expect(pilot(true, 's', '', { key: 'k', value: 'token' })).toBe('token')
    expect(pilot(true, 's', '', { key: 'k' })).toBeNull() // no SubtleCrypto
    expect(pilot(true, '', '', null)).toBeNull()

    const sessions = [match({ session: 'theirs' })]
    const page = { status, sessions, server: 'https://w.example:4433', name: 'Ann' }
    // Waiting: no join, every row closed, nothing created, and the status line says so.
    expect(net.lobby_join({ ...page, pilot: undefined }, 'theirs')).toBeNull()
    expect(net.lobby_row(sessions[0], undefined).closed).toBe(true)
    expect(net.lobby_gates(status, undefined, false)).toEqual({ waiting: true, create: false, confirm: false, toggle: false })
    // No token to be had is an answer, and waits for nothing.
    for (const known of ['token', null]) {
      expect(net.lobby_join({ ...page, pilot: known }, 'theirs')).not.toBeNull()
      expect(net.lobby_row(sessions[0], known).closed).toBe(false)
      expect(net.lobby_gates(status, known, false)).toEqual({ waiting: false, create: true, confirm: true, toggle: true })
    }
    // Nor before the server has answered, nor a second create while one is out.
    expect(net.lobby_join({ ...page, status: null, pilot: 'token' }, 'theirs')).toBeNull()
    expect(net.lobby_gates(null, 'token', false)).toEqual({ waiting: false, create: false, confirm: true, toggle: false })
    expect(net.lobby_gates(status, 'token', true)).toEqual({ waiting: false, create: true, confirm: false, toggle: false }) // Create and fly spins while busy
  })

  it('joins a listed match with what it carries, retiring your own offer for somebody else’s match alone', () => {
    const sessions = [match({ session: 'mine', mine: true, mode: 'joust', parameters: { start: 'bvr' } }), match({ session: 'theirs', mode: 'teams', parameters: { spaced: true } })]
    const page = { status, sessions, server: 'https://w.example:4433', name: 'Ann', pilot: 'token' }
    expect(net.lobby_join(page, 'theirs', 'red')).toEqual({
      kind: 'join',
      params: { server: 'https://w.example:4433', title: 'World', address: status.address, certificate: status.certificate, session: 'theirs', name: 'Ann', team: 'red' },
      withdraw: 'token',
      parameters: { spaced: true },
      mode: 'teams',
    })
    // Joining your own offer must not withdraw it: the withdraw would win the
    // race against the game dial and kill the match before its creator arrives.
    expect(net.lobby_join(page, 'mine')).toMatchObject({ withdraw: null, parameters: { start: 'bvr' }, mode: 'joust' })
    expect(net.lobby_join({ ...page, pilot: null }, 'theirs')?.withdraw).toBeNull() // no offer to retire
    const gone = net.lobby_join(page, 'gone') // a match the list no longer holds
    expect([gone?.withdraw, gone?.parameters, gone?.mode]).toEqual(['token', undefined, undefined])
  })
})

describe('the lobby chat', () => {
  // chat stands in for the chat box and the server it sends to. The send
  // stays out until answer or refuse is called; read, where given, is the
  // read of the room that follows a line the server took.
  function chat(typed: string, read?: Promise<void>) {
    const log: string[] = []
    const box = { value: typed }
    const gate = { current: false }
    let settle: { resolve: () => void; reject: (error: unknown) => void } = { resolve: () => {}, reject: () => {} }
    const say: Parameters<typeof net.lobby_say>[1] = {
      read: () => box.value,
      clear: () => {
        box.value = ''
        log.push('clear')
      },
      send: (words) => {
        log.push('send ' + words)
        return new Promise<void>((resolve, reject) => (settle = { resolve, reject }))
      },
      sending: (out) => void log.push(out ? 'out' : 'back'),
      sent: () => {
        log.push('sent')
        return read
      },
      failed: (error) => void log.push('failed ' + (error as Error).message),
    }
    return { log, box, gate, say, answer: () => settle.resolve(), refuse: (error: unknown) => settle.reject(error) }
  }
  const turn = () => new Promise((resolve) => setTimeout(resolve, 0))

  it('keeps the line until the server has it, and sends one line once (#112)', async () => {
    const room = chat('  hello  ')
    const first = net.lobby_say(room.gate, room.say)
    const second = net.lobby_say(room.gate, room.say) // Enter again, or Send, while the first is out
    await turn()
    expect(room.log).toEqual(['out', 'send hello'])
    expect(room.box.value).toBe('  hello  ') // still in the box: the server has not answered
    room.answer()
    await Promise.all([first, second])
    expect(room.log).toEqual(['out', 'send hello', 'clear', 'back', 'sent'])
    expect(room.box.value).toBe('')
    expect(room.gate.current).toBe(false)
  })

  it('leaves a line that failed in the box, to send again', async () => {
    const room = chat('hello')
    const first = net.lobby_say(room.gate, room.say)
    room.refuse(new LobbyError('unreachable'))
    await first
    expect(room.log).toEqual(['out', 'send hello', 'failed unreachable', 'back'])
    expect(room.box.value).toBe('hello')
    const again = net.lobby_say(room.gate, room.say)
    room.answer()
    await again
    expect(room.log.slice(4)).toEqual(['out', 'send hello', 'clear', 'back', 'sent'])
    expect(room.box.value).toBe('')
  })

  it('leaves what the player typed on while the line was out', async () => {
    const room = chat('hello')
    const first = net.lobby_say(room.gate, room.say)
    room.box.value = 'hello there'
    room.answer()
    await first
    expect(room.log).toEqual(['out', 'send hello', 'back', 'sent'])
    expect(room.box.value).toBe('hello there')
  })

  it('sends nothing for a line of no words', async () => {
    const room = chat('   ')
    await net.lobby_say(room.gate, room.say)
    expect(room.log).toEqual([])
    expect(room.box.value).toBe('   ')
  })

  // read is a read of the room after a line, held out until it is settled
  function reading() {
    let settle: { resolve: () => void; reject: (error: unknown) => void } = { resolve() {}, reject() {} }
    const read = new Promise<void>((resolve, reject) => (settle = { resolve: () => resolve(), reject }))
    return { read, settle: () => settle }
  }

  // Send is free again once the server has the line: the room is read again
  // behind it, and the next line need not wait on that read.
  it('frees Send as soon as the server has the line, reading the room again behind it', async () => {
    const { read, settle } = reading()
    const room = chat('one', read)
    const first = net.lobby_say(room.gate, room.say)
    room.answer()
    await first // over, the room's read still out
    expect(room.log).toEqual(['out', 'send one', 'clear', 'back', 'sent'])
    expect(room.gate.current).toBe(false)
    room.box.value = 'two'
    const second = net.lobby_say(room.gate, room.say)
    await turn()
    expect(room.log.slice(5)).toEqual(['out', 'send two']) // sent while the read is out
    room.answer()
    await second
    settle().resolve()
    expect(room.log.slice(5)).toEqual(['out', 'send two', 'clear', 'back', 'sent'])
    expect(room.box.value).toBe('')
  })

  // The server has the line, so a read of the room after it that fails is no
  // failed send: the poll tells the room's watchers of its own failure.
  it('reports no failed send when the read of the room after it fails', async () => {
    const { read, settle } = reading()
    const room = chat('one', read)
    const first = net.lobby_say(room.gate, room.say)
    room.answer()
    await first
    settle().reject(new LobbyError('unreachable'))
    await turn()
    expect(room.log).toEqual(['out', 'send one', 'clear', 'back', 'sent'])
    expect([room.box.value, room.gate.current]).toEqual(['', false])
  })
})

describe('the loadout', () => {
  const params: Join = { server: 'https://w.example:4433', title: 'World', address: status.address, session: 'theirs', name: 'Ann' }
  const form = { mode: 'teams', weapons: 'fox2', start: 'merge', spaced: true } as const

  // The dialog's content stays mounted for its exit animation: read from
  // pending, now null, a join's editor re-rendered as the create form's fight
  // and armed that fight's loadout under the join already sent.
  it('keeps the fight the loadout dialog was opened for while it closes, and arms anchored teams as BVR', () => {
    const join = { kind: 'join', params, withdraw: null, parameters: { start: 'bvr' }, mode: 'joust' } as const
    const create = { kind: 'create' } as const
    expect(net.lobby_shown(join, null)).toBe(join)
    expect(net.lobby_shown(null, join)).toBe(join) // closing: still the join it was opened for
    expect(net.lobby_shown(create, join)).toBe(create) // opened again, for the create form's match
    expect(net.lobby_shown(null, null)).toBeNull()
    expect(net.lobby_fight(net.lobby_shown(null, join), form)).toEqual({ parameters: { start: 'bvr' }, mode: 'joust' })
    expect(net.lobby_fight({ kind: 'join', params, withdraw: null }, form)).toEqual({ parameters: {}, mode: '' }) // a match the list no longer holds
    // The create form's fight: its class, a joust's start, a teams match's anchored sides.
    expect(net.lobby_fight(create, form)).toEqual({ parameters: { weapons: 'fox2', spaced: true }, mode: 'teams' })
    expect(fight_of(net.lobby_fight(create, form))).toBe('bvr')
    expect(fight_of(net.lobby_fight(create, { ...form, spaced: false }))).toBe('merge')
    expect(net.lobby_fight(create, { ...form, mode: 'joust', start: 'bvr' })).toEqual({ parameters: { weapons: 'fox2', start: 'bvr' }, mode: 'joust' })
    expect(net.lobby_fight(null, { ...form, mode: 'furball' })).toEqual({ parameters: { weapons: 'fox2' }, mode: 'furball' })
  })

  // A developer's &stores fit is asked for in the join, which the engine
  // flies in a match, so the server grants the jet the pilot flies (#599).
  it("asks the server for a developer's fit in the join", () => {
    const mine = { 1: { fixture: 'rail', stores: ['9m'] } }
    const load = { stores: mine, fuel: 9000, chaff: 12 }
    expect(net.lobby_request(params, developer('?stores=fox3'), load)).toEqual({ ...params, stores: mine, fuel: 9000, chaff: 12 }) // not a developer: the loadout as armed
    const fit = developer('?developer=1&stores=fox3')
    expect(fit).not.toBeNull()
    expect(net.lobby_request(params, fit, load)).toEqual({ ...params, stores: fit, fuel: 9000, chaff: 12 })
    expect(net.lobby_request(params, developer('?developer=1&stores=nothing'), load).stores).toBe(mine) // a name that is no fit
    expect(net.lobby_request(params, null, { stores: mine, chaff: null })).toEqual({ ...params, stores: mine, chaff: null }) // a preset's split: the match's own
  })
})
