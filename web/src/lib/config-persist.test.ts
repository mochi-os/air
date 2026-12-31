// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { afterEach, describe, it, expect, vi } from 'vitest'
import { PRESETS, migrate, normalize } from '../game/stores'
import { DEFAULT_CONFIG, graphicsPreset, TAB_FIELDS, type MissionConfig } from './config'
import {
  absorb,
  anonymous,
  answered,
  ask,
  DEVICE,
  disclosed,
  loadOutcome,
  merged,
  PendingConfig,
  RETIRED,
  RETRY,
  SAVE_DELAY,
  Saver,
  seeded,
  type Answer,
  type Label,
  type Taken,
  stripRetired,
} from './config-persist'

// Minimal stand-ins; PendingConfig only stores/returns the reference.
const cfg = (fuel: number) => ({ fuel }) as unknown as MissionConfig

describe('loadOutcome', () => {
  it('flushes an edit made during load — it is persisted, never discarded', () => {
    // The regression: an edit during a slow load whose debounced save was
    // dropped (identity not yet known) must be saved at load completion.
    expect(loadOutcome(true, null)).toBe('flush')
    expect(loadOutcome(true, { fuel: 6000 })).toBe('flush')
  })

  it('applies the stored config when the user has not edited and one exists', () => {
    expect(loadOutcome(false, { fuel: 6000 })).toBe('apply')
  })

  it('seeds the server on a fresh account with no edit and no stored config', () => {
    expect(loadOutcome(false, null)).toBe('seed')
  })

  it('keeps what is shown when the load named no account, edited or not', () => {
    expect(loadOutcome(false, null, false)).toBe('keep')
    expect(loadOutcome(true, null, false)).toBe('keep')
  })
})

describe('PendingConfig', () => {
  // The loadout in hand goes with the start it is armed for (#293): sent alone,
  // a station edit from a page armed for free flight could land beside another
  // page's armed BVR, and the next load would file it under BVR.
  it('sends the start the loadout in hand is armed for with every edit of its stores, fuel or split', () => {
    const pending = new PendingConfig({ ...DEFAULT_CONFIG, armed: 'free' })
    pending.edit({ ...pending.current(), stores: PRESETS.fox2 })
    expect(Object.keys(pending.partial()).sort()).toEqual(['armed', 'chaff', 'fuel', 'stores'])
    expect(pending.partial().armed).toBe('free')
    const quiet = new PendingConfig({ ...DEFAULT_CONFIG, armed: 'free' })
    quiet.edit({ ...quiet.current(), callsign: 'VIPER' })
    expect(Object.keys(quiet.partial())).toEqual(['callsign']) // an edit of anything else sends it alone
    const old = new PendingConfig({ ...DEFAULT_CONFIG, armed: undefined })
    old.edit({ ...old.current(), fuel: 5000 })
    expect(Object.keys(old.partial())).toEqual(['fuel']) // a save from before #293 names no start to send
  })

  // Sent with armed alone, a fuel or split edit left the stores the account
  // last saved, perhaps another page's for another start, to be filed under
  // this one.
  it('sends the whole loadout in hand with an edit of any part of it', () => {
    for (const edit of [{ fuel: 5000 }, { chaff: 20 }, { stores: PRESETS.fox2 }]) {
      const pending = new PendingConfig({ ...DEFAULT_CONFIG, armed: 'bvr', chaff: undefined })
      pending.edit({ ...pending.current(), ...edit })
      const sent = pending.partial()
      expect(Object.keys(sent).sort(), JSON.stringify(edit)).toEqual(['armed', 'chaff', 'fuel', 'stores'])
      expect(sent.stores).toEqual(pending.current().stores)
      expect(sent.fuel).toBe(pending.current().fuel)
      expect(sent.chaff, 'a preset split goes as null, which JSON keeps').toBe(edit.chaff ?? null)
      expect(sent.armed).toBe('bvr')
    }
  })

  it('reflects the latest edit synchronously — before any render sync (the load-race fix)', () => {
    const a = cfg(1)
    const b = cfg(2)
    const pending = new PendingConfig(a)
    expect(pending.dirty).toBe(false)
    expect(pending.current()).toBe(a)
    // The player edits. config/load could resolve on the very next microtask,
    // before React commits the render that would sync() the new value — the
    // flush must read b, not the stale a.
    pending.edit(b)
    expect(pending.dirty).toBe(true)
    expect(pending.current()).toBe(b)
  })

  it('mirrors external state via sync until the user edits, then holds the edit', () => {
    const a = cfg(1)
    const b = cfg(2)
    const c = cfg(3)
    const pending = new PendingConfig(a)
    pending.sync(b) // a render delivered new component state
    expect(pending.current()).toBe(b)
    pending.edit(c)
    pending.sync(a) // a later/stale render must not clobber the user's edit
    expect(pending.current()).toBe(c)
    expect(pending.dirty).toBe(true)
  })
})

describe('stripRetired', () => {
  it('drops the retired Sensitivity value a legacy account still carries', () => {
    expect(stripRetired({ fuel: 6000, sens: 0.6 })).toEqual({ fuel: 6000 })
  })

  it('drops the retired missiles boolean the per-station loadout replaced', () => {
    expect(stripRetired({ fuel: 6000, missiles: false })).toEqual({
      fuel: 6000,
    })
  })

  it('leaves a config that carries no retired key untouched', () => {
    expect(stripRetired({ fuel: 6000, callsign: 'Hornet' })).toEqual({
      fuel: 6000,
      callsign: 'Hornet',
    })
  })

  it('copies rather than mutates, so the caller can still read what it strips', () => {
    // loadConfig reads `missiles` to migrate the loadout AFTER stripping; a
    // mutating strip would pull that value out from under it.
    const saved = { fuel: 6000, missiles: false, sens: 0.6 }
    stripRetired(saved)
    expect(saved.missiles).toBe(false)
    expect(saved.sens).toBe(0.6)
  })

  it('names every retired key in one place', () => {
    expect([...RETIRED]).toEqual(['missiles', 'sens', 'ddi', 'vantage', 'exterior_detail'])
    expect(stripRetired({ fuel: 6000, vantage: 'target' })).toEqual({ fuel: 6000 }) // the weapon view's camera choice, one place since #315
  })
})

// The keys an early edit touched, and what a flush makes of them (#41): a
// server deep link enters the server as the page mounts, an edit made on the
// defaults because the saved config has not come back yet. Flushing the
// in-memory config wholesale put the defaults over every saved setting; the
// flush now lays only the edited keys onto what the server had.
describe('the partial a flush applies', () => {
  const saved: Partial<MissionConfig> = {
    callsign: 'Little Nellie',
    tod: 'night',
    clouds: 'cumulus',
    fuel: 6000,
  }

  it('records only the keys an edit changed, accumulates across edits, and keeps them past settle until a save spends them', () => {
    const pending = new PendingConfig(DEFAULT_CONFIG)
    expect(pending.partial()).toEqual({})
    pending.edit({ ...DEFAULT_CONFIG, servers: '127.0.0.1:4433', pilot: 'p1' })
    expect(pending.partial()).toEqual({
      servers: '127.0.0.1:4433',
      pilot: 'p1',
    })
    pending.edit({ ...pending.current(), tod: 'night' })
    expect(pending.partial()).toEqual({
      servers: '127.0.0.1:4433',
      pilot: 'p1',
      tod: 'night',
    })
    const whole = merged(saved, pending.partial())
    pending.settle(whole)
    expect(pending.partial()).toEqual({
      servers: '127.0.0.1:4433',
      pilot: 'p1',
      tod: 'night',
    }) // not yet saved
    expect(pending.dirty).toBe(false)
    expect(pending.current()).toBe(whole)
    const sent = pending.partial()
    pending.spend(sent, pending.stamp(Object.keys(sent)))
    expect(pending.partial()).toEqual({})
    pending.sync(whole)
    pending.sync(DEFAULT_CONFIG) // drawn with what it settled on: renders may sync again
    expect(pending.current()).toBe(DEFAULT_CONFIG)
  })

  // The page redraws a moment after the load answers, and a long one while
  // the aircraft models load: a control used in it still spreads the config
  // from before the load, its defaults and all (#370).
  it('takes a change made on the page as it was before the load as that change alone', () => {
    const pending = new PendingConfig(DEFAULT_CONFIG)
    pending.sync(DEFAULT_CONFIG)
    const whole = merged({ ...saved, developer: true, record: !DEFAULT_CONFIG.record }, {})
    pending.settle(whole)
    pending.sync(DEFAULT_CONFIG) // another render before the loaded config's
    expect(pending.current()).toBe(whole)
    const shown = pending.edit({ ...DEFAULT_CONFIG, view: 'chase' })
    expect(pending.partial()).toEqual({ view: 'chase' })
    expect(shown).toEqual({ ...whole, view: 'chase' })
    expect(pending.current()).toBe(shown)
    expect(pending.edit({ ...DEFAULT_CONFIG, hints: !DEFAULT_CONFIG.hints })).toEqual({ ...whole, view: 'chase', hints: !DEFAULT_CONFIG.hints }) // nor does a second undo the first
    pending.sync(pending.current()) // drawn: from here a key put back to its default is the player's
    pending.edit({ ...pending.current(), tod: DEFAULT_CONFIG.tod, callsign: '' })
    expect(pending.partial()).toEqual({ view: 'chase', hints: !DEFAULT_CONFIG.hints, tod: DEFAULT_CONFIG.tod, callsign: '' })
  })

  it('keeps a key owed after a save went, though the save carried that key', () => {
    const pending = new PendingConfig(DEFAULT_CONFIG)
    pending.edit({ ...DEFAULT_CONFIG, pilot: 'a'.repeat(32) })
    const sent = pending.partial()
    const stamps = pending.stamp(Object.keys(sent))
    pending.owe({ pilot: '' })
    pending.spend(sent, stamps)
    expect(pending.partial()).toEqual({ pilot: '' })
  })

  it('lays the edit onto the saved config, keeping every saved key the edit did not touch', () => {
    const whole = merged(saved, { servers: '127.0.0.1:4433', pilot: 'p1' })
    expect(whole.callsign).toBe('Little Nellie')
    expect(whole.tod).toBe('night')
    expect(whole.clouds).toBe('cumulus')
    expect(whole.fuel).toBe(6000)
    expect(whole.servers).toBe('127.0.0.1:4433')
    expect(whole.pilot).toBe('p1')
    expect(whole.start).toBe(DEFAULT_CONFIG.start) // a key nobody set: the default under it
    expect(merged(null, { servers: 's' })).toEqual({
      ...DEFAULT_CONFIG,
      servers: 's',
    }) // a fresh account: the defaults plus the edit
  })

  it('does not carry the defaults an early edit was made on over the saved config', () => {
    const pending = new PendingConfig(DEFAULT_CONFIG) // a fresh page: nothing loaded yet
    pending.edit({ ...DEFAULT_CONFIG, servers: '127.0.0.1:4433', pilot: 'p1' }) // the deep link entering the server
    expect(pending.current().callsign).toBe('') // what a wholesale flush would have saved
    expect(merged(saved, pending.partial()).callsign).toBe('Little Nellie')
    expect(merged(saved, pending.partial()).tod).toBe('night')
  })

  it('reads a saved config with the retired keys gone and the stores migrated, the same way apply does', () => {
    const whole = absorb({
      fuel: 6000,
      sens: 0.6,
      missiles: false,
    } as unknown as Partial<MissionConfig>)
    expect('sens' in whole).toBe(false)
    expect('missiles' in whole).toBe(false)
    expect(whole.fuel).toBe(6000)
    expect(whole.stores).toEqual(normalize(migrate(false)))
    expect(absorb({ callsign: 'x' }).stores).toEqual(normalize(migrate(true)))
  })

  // The F/A-18C's inboard stations took Sidewinders until 2026-12-29, and its
  // Fox 2 hung one on each: a player who saved it keeps six rounds.
  it('gives a save of the former Fox 2 the present one, in hand and kept, and leaves any other as it was', () => {
    const single = (fixture: string) => ({ fixture, stores: ['9m'] })
    const bare = { fixture: '', stores: [] as string[] }
    const former = { 1: single('rail'), 2: single('rail'), 3: single('pylon'), 4: bare, 5: bare, 6: bare, 7: single('pylon'), 8: single('rail'), 9: single('rail') }
    const kept = { stores: former, fuel: 5000, chaff: null }
    const saved = (stores: unknown, more = {}) => absorb({ stores, ...more } as unknown as Partial<MissionConfig>)
    const whole = saved(former, { armed: 'bvr', loadouts: { merge: kept, 'f16c52:merge': kept } })
    expect(whole.stores).toEqual(PRESETS.fox2)
    expect(whole.loadouts.merge).toEqual({ ...kept, stores: PRESETS.fox2 })
    expect(whole.loadouts['f16c52:merge']?.stores).toEqual(normalize(former, 'f16c52')) // another jet's own stations
    // the pilot's own fit, with a tank, one round short or on another rail, loses the inboard rounds and no more
    for (const change of [{ 5: { fixture: 'pylon', stores: ['tank'] } }, { 9: { fixture: 'rail', stores: [''] } }, { 2: { fixture: 'twin', stores: ['9m', ''] } }]) {
      const own = { ...former, ...change }
      expect(saved(own).stores).toEqual(normalize(own))
      expect(saved(own).stores['3']).toEqual({ fixture: 'pylon', stores: [''] })
    }
    expect(saved(PRESETS.fox3).stores).toEqual(PRESETS.fox3)
  })

  it('brings saved key and stick bindings up to the present controls', () => {
    const whole = absorb({ keys: { 'view.padlock': 'KeyP' }, sticks: { pad: { axes: {}, buttons: { repeater: '3' } } } })
    expect(whole.keys).toMatchObject({ 'view.weapon': 'KeyP' })
    expect(whole.sticks.pad.buttons).toEqual({ 'view.hud': '3' })
    expect(absorb({ keys: 'x' } as unknown as Partial<MissionConfig>).keys).toBe('x') // not a map: left to the defaults' readers, as before
  })

  it("reads a bandit saved under a tier's former name as the tier it became", () => {
    const former = (bandit: string) => absorb({ bandit } as unknown as Partial<MissionConfig>).bandit
    expect(former('pilot')).toBe('intermediate')
    expect(former('ace')).toBe('expert')
    expect(former('rookie')).toBe('novice')
    expect(former('veteran')).toBe('expert')
    for (const tier of ['novice', 'intermediate', 'expert', 'superhuman']) expect(former(tier)).toBe(tier)
    expect(absorb({ callsign: 'x' }).bandit).toBe(DEFAULT_CONFIG.bandit)
    for (const none of ['machine', '', null, 3]) expect(former(none as string)).toBe(DEFAULT_CONFIG.bandit)
  })
  it("keeps a split the player chose, and leaves any other to the fight (#233, #221)", () => {
    expect(absorb({ stores: PRESETS.fox3 }).chaff).toBeUndefined()
    expect(absorb({ callsign: 'x' }).chaff).toBeUndefined()
    expect(absorb({ stores: PRESETS.fox3, chaff: 12 }).chaff).toBe(12)
    expect(absorb({ stores: PRESETS.fox3, chaff: 0 }).chaff).toBe(0) // all flares is a choice
    expect(absorb({ stores: PRESETS.fox3, chaff: Number.NaN } as Partial<MissionConfig>).chaff).toBeUndefined()
    expect(absorb({ stores: PRESETS.fox3, chaff: null }).chaff).toBeUndefined() // a preset pressed after the slider moved: the save kept null
    expect(absorb({ stores: PRESETS.fox3, chaff: '12' } as unknown as Partial<MissionConfig>).chaff).toBeUndefined()
    expect('chaff' in DEFAULT_CONFIG).toBe(false) // the defaults leave it to the fight
  })
})

describe('the answer on sharing', () => {
  it('has no default, so a config never asked reads as unset', () => {
    expect('sharing' in DEFAULT_CONFIG).toBe(false)
    expect(absorb({ callsign: 'x' }).sharing).toBeUndefined()
  })

  it('reads a saved answer either way', () => {
    expect(absorb({ sharing: true }).sharing).toBe(true)
    expect(absorb({ sharing: false }).sharing).toBe(false)
  })

  it('is never seeded onto an account from the config in memory', () => {
    // A shared browser's cache is the last account's settings: its answer is not this one's.
    const cached = { ...DEFAULT_CONFIG, callsign: 'Maverick', sharing: true } as MissionConfig
    const first = seeded(cached)
    expect('sharing' in first).toBe(false)
    expect(cached.sharing).toBe(true) // a copy: the caller's config is untouched
  })
})

// A first-time player has nothing saved: the menu shows DEFAULT_CONFIG, and the
// first load seeds the account with it. A returning player's saved task stands.
describe('a first-time player', () => {
  it('starts in free flight, in the air over Midway (#368)', () => {
    expect(DEFAULT_CONFIG.task).toBe('free')
    expect(DEFAULT_CONFIG.start).toBe('air')
    expect(loadOutcome(false, null)).toBe('seed')
    expect(seeded(DEFAULT_CONFIG).task).toBe('free')
    expect(seeded(DEFAULT_CONFIG).start).toBe('air')
  })

  it('keeps free flight when an edit lands before the first load', () => {
    expect(merged(null, { callsign: 'x' }).task).toBe('free')
    expect(merged(null, { callsign: 'x' }).start).toBe('air')
  })

  it('leaves a returning player on the task and start they saved', () => {
    expect(absorb({ task: 'joust' }).task).toBe('joust')
    expect(absorb({ start: 'carrier' }).start).toBe('carrier') // the old default
    expect(absorb({ start: 'runway' }).start).toBe('runway')
    expect(merged({ task: 'joust' }, { callsign: 'x' }).task).toBe('joust')
    expect(merged({ start: 'carrier' }, { callsign: 'x' }).start).toBe('carrier')
  })

  it("matches the engine's own fallback", () => {
    // engine.ts cannot be imported (WebGL at module scope), so its cfg literal is read as text.
    const engine = readFileSync(fileURLToPath(new URL('../game/engine.ts', import.meta.url)), 'utf8')
    const literal = /\nconst cfg = \{[\s\S]*?\};/.exec(engine)?.[0] ?? ''
    expect(literal).toContain(`task:"${DEFAULT_CONFIG.task}"`)
    expect(literal).toContain(`start:"${DEFAULT_CONFIG.start}"`)
  })
})

// A new account seeded from a shared browser's cache (#103): the cache is not
// keyed by account, so only the device's own settings may carry over.
describe('a new account on a shared browser', () => {
  const cached = {
    ...DEFAULT_CONFIG,
    pilot: 'secret of the last account',
    callsign: 'Maverick',
    world: 'https://w.example',
    servers: 'https://w.example',
    sharing: true,
    tod: 'night',
    joystick: 'pad',
    keys: { fire: 'KeyF' },
    volume: { ...(DEFAULT_CONFIG.volume as Record<string, number>), master: 20 },
    render_scale: 0.6,
    framerate: true,
  } as MissionConfig

  it("takes the device's settings and none of the last account's own", () => {
    const first = seeded(cached)
    expect(first.joystick).toBe('pad')
    expect(first.keys).toEqual({ fire: 'KeyF' })
    expect((first.volume as Record<string, number>).master).toBe(20)
    expect(first.render_scale).toBe(0.6)
    expect(first.framerate).toBe(true)
    expect(first.pilot).toBe('')
    expect(first.callsign).toBe('')
    expect(first.world).toBe('')
    expect(first.servers).toBe('')
    expect(first.tod).toBe(DEFAULT_CONFIG.tod)
    expect('sharing' in first).toBe(false)
  })

  it("names every field of the device's tabs, and nothing else", () => {
    const tabs = ['controls', 'keys', 'sound', 'graphics'].flatMap((tab) => TAB_FIELDS[tab])
    expect([...DEVICE].sort()).toEqual([...tabs].sort())
  })
})

// The saves (#104, #105): only the keys the player edited since the last save
// that took, sent as the edits pause, and at once when the page hides or the
// menu goes away.
describe('the saves', () => {
  afterEach(() => {
    vi.useRealTimers()
  })

  function saving(answers: boolean[] = []) {
    const posts: [Partial<MissionConfig>, boolean][] = []
    const fills: Partial<MissionConfig>[] = []
    const pending = new PendingConfig(DEFAULT_CONFIG)
    const saver = new Saver(pending, async (config, keepalive, _label, fill) => {
      posts.push([config, keepalive])
      fills.push(fill)
      return answers.shift() ?? true
    })
    return { posts, fills, pending, saver }
  }
  const settled = { signed: true, saved: { callsign: 'Little Nellie' } }

  it('send only the keys edited, once the edits pause', async () => {
    vi.useFakeTimers()
    const { posts, pending, saver } = saving()
    saver.load(settled)
    saver.edit({ ...pending.current(), tod: 'night' })
    saver.edit({ ...pending.current(), clouds: 'cumulus' })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY - 1)
    expect(posts).toEqual([])
    await vi.advanceTimersByTimeAsync(1)
    expect(posts).toEqual([[{ tod: 'night', clouds: 'cumulus' }, false]])
    saver.edit({ ...pending.current(), fuel: 6000 })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    expect(posts[1]).toEqual([{ fuel: 6000 }, false]) // the keys the last save took are spent
  })

  it('send again a key the server did not take, and keep a key edited while its save was out', async () => {
    vi.useFakeTimers()
    const { posts, pending, saver } = saving([false])
    saver.load(settled)
    saver.edit({ ...pending.current(), tod: 'night' })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    saver.edit({ ...pending.current(), fuel: 6000 })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    expect(posts[1][0]).toEqual({ tod: 'night', fuel: 6000 })
    // A save that lands after the player changed a key again spends only what it carried.
    const late = saving()
    late.saver.load(settled)
    late.pending.sync(late.pending.current()) // the page draws it
    late.saver.edit({ ...late.pending.current(), tod: 'night' })
    const out = late.saver.save()
    late.saver.edit({ ...late.pending.current(), tod: 'day' })
    await out
    expect(late.pending.partial()).toEqual({ tod: 'day' })
  })

  it('send the edits made while loading laid on the saved config, and only those', () => {
    const { posts, pending, saver } = saving()
    saver.edit({ ...pending.current(), world: 'https://w.example' })
    const whole = saver.load({ signed: true, saved: { callsign: 'Little Nellie', tod: 'night' } })
    expect(whole).toMatchObject({ callsign: 'Little Nellie', tod: 'night', world: 'https://w.example' })
    expect(posts).toEqual([[{ world: 'https://w.example' }, false]])
  })

  it('seed a fresh account, apply a saved one, and send nothing for one never loaded', () => {
    const fresh = saving()
    expect(fresh.saver.load({ signed: true, saved: null })).toEqual(seeded(DEFAULT_CONFIG))
    // No edit to set: the seed's whole config goes as fill, stored only
    // where the account has no value yet (#321).
    expect(fresh.posts).toEqual([[{}, false]])
    expect(fresh.fills).toEqual([seeded(DEFAULT_CONFIG)])
    const returning = saving()
    expect(returning.saver.load(settled)?.callsign).toBe('Little Nellie')
    expect(returning.posts).toEqual([])
    const anonymous = saving()
    anonymous.saver.edit({ ...anonymous.pending.current(), callsign: 'Goose' })
    expect(anonymous.saver.load({ signed: false, saved: null })).toBeNull() // the cache shown stays as it is
    expect(anonymous.posts).toEqual([])
  })

  it("seed a fresh account edited while loading over the device's own settings, the edit set and the rest filled", async () => {
    // The browser's cache holds this device's stick, keys, sound and graphics;
    // a server entered as the page opened edits the config before the load
    // answers that nothing is saved yet.
    const cached = {
      ...DEFAULT_CONFIG,
      joystick: 'pad',
      keys: { fire: 'KeyF' },
      render_scale: 0.6,
      callsign: 'Maverick', // the last account's, not the device's
    } as MissionConfig
    const posts: [Partial<MissionConfig>, boolean][] = []
    const fills: Partial<MissionConfig>[] = []
    const pending = new PendingConfig(cached)
    const saver = new Saver(pending, async (config, keepalive, _label, fill) => {
      posts.push([config, keepalive])
      fills.push(fill)
      return true
    })
    saver.edit({ ...pending.current(), world: 'https://w.example' })
    const whole = saver.load({ signed: true, saved: null })
    expect(whole).toMatchObject({ joystick: 'pad', keys: { fire: 'KeyF' }, render_scale: 0.6, world: 'https://w.example' })
    expect(whole?.callsign).toBe('')
    // The seed: the edit set, as any save sets it, and the device's settings
    // with the defaults filled where the account has none.
    expect(posts).toEqual([[{ world: 'https://w.example' }, false]])
    expect(fills[0]).toEqual(seeded(whole as MissionConfig))
    expect(fills[0]).toMatchObject({ joystick: 'pad', keys: { fire: 'KeyF' }, render_scale: 0.6 })
    await new Promise((resolve) => setTimeout(resolve, 0))
    expect(pending.partial()).toEqual({}) // spent once the server took it
    expect(merged(null, { world: 'w' }, cached).joystick).toBe('pad')
  })

  it('send what is unsaved at once, kept alive, when the page hides or goes away', async () => {
    vi.useFakeTimers()
    const { posts, pending, saver } = saving()
    saver.load(settled)
    const page = new EventTarget()
    const document = Object.assign(new EventTarget(), { visibilityState: 'visible' })
    const detach = saver.attach(page, document)
    saver.edit({ ...pending.current(), tod: 'night' })
    document.dispatchEvent(new Event('visibilitychange')) // still visible: nothing yet
    await vi.advanceTimersByTimeAsync(0)
    expect(posts).toEqual([])
    document.visibilityState = 'hidden'
    document.dispatchEvent(new Event('visibilitychange'))
    await vi.advanceTimersByTimeAsync(0)
    expect(posts).toEqual([[{ tod: 'night' }, true]])
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    expect(posts).toHaveLength(1) // the debounced save went with the flush, not after it
    saver.edit({ ...pending.current(), clouds: 'cumulus' })
    page.dispatchEvent(new Event('pagehide'))
    await vi.advanceTimersByTimeAsync(0)
    expect(posts[1]).toEqual([{ clouds: 'cumulus' }, true])
    page.dispatchEvent(new Event('pagehide'))
    await vi.advanceTimersByTimeAsync(0)
    expect(posts).toHaveLength(2) // nothing unsaved, nothing sent
    saver.edit({ ...pending.current(), fuel: 6000 })
    detach() // the menu unmounting
    await vi.advanceTimersByTimeAsync(0)
    expect(posts[2]).toEqual([{ fuel: 6000 }, true])
    saver.edit({ ...pending.current(), fuel: 7000 })
    page.dispatchEvent(new Event('pagehide'))
    document.dispatchEvent(new Event('visibilitychange'))
    await vi.advanceTimersByTimeAsync(0)
    expect(posts).toHaveLength(3) // detached: the page's events are no longer heard
  })
})

// The saves in turn (#236, #253, #275, #288, #321, #322, #357): config_save
// judges each key a save carries on its own, by the stamp of the page's edit
// it carries. It leaves a key the same page has already had this edit or a
// later one of taken, however the save carrying it is numbered or sent; it
// takes any other, a key another page saved last going to the later save. A
// key a seed only fills is stored where the account has none.
describe('the saves in turn', () => {
  afterEach(() => {
    vi.useRealTimers()
  })

  // The server behind the posts, ordering each key as config_save does: by
  // the stamp of the page's edit each key carries.
  function storage() {
    const values: Partial<MissionConfig> = {}
    const last: Record<string, { session: string; stamp: number }> = {}
    // Each page's highest edit taken, by key.
    const saves: Record<string, number> = {}
    const take = (config: Partial<MissionConfig>, label: Label, fill: Partial<MissionConfig> = {}) => {
      for (const [key, value] of Object.entries(config)) {
        const stamp = label.stamps[key]
        // config_save refuses a save with a key it gives no stamp.
        if (!Number.isInteger(stamp) || stamp < 1) throw new Error(`no stamp for ${key}`)
        const mark = label.session + '\n' + key
        if ((saves[mark] ?? 0) >= stamp) continue
        saves[mark] = stamp
        const before = last[key]
        if (before && before.session === label.session && stamp < before.stamp) continue
        ;(values as Record<string, unknown>)[key] = value
        last[key] = { session: label.session, stamp }
      }
      for (const [key, value] of Object.entries(fill)) {
        if (key in config || key in values) continue
        ;(values as Record<string, unknown>)[key] = value
        last[key] = { session: label.session, stamp: 0 }
      }
    }
    return { values, take }
  }

  // A page's poster whose answers the test gives: answer has the server take
  // a post, if it has not yet, and answers it; take only has it taken, for an
  // answer that comes back late; refuse fails it untaken. It loads `loaded`,
  // unless that is null.
  function holding(store = storage(), loaded: Answer | null = { signed: true, saved: { callsign: 'Little Nellie' } }) {
    const posts: [Partial<MissionConfig>, boolean][] = []
    const labels: Label[] = []
    const fills: Partial<MissionConfig>[] = []
    const takes: (() => void)[] = []
    const answers: ((taken: boolean) => void)[] = []
    const pending = new PendingConfig(DEFAULT_CONFIG)
    const saver = new Saver(
      pending,
      (config, keepalive, label, fill) =>
        new Promise((resolve) => {
          posts.push([config, keepalive])
          labels.push(label)
          fills.push(fill)
          let taken = false
          takes.push(() => {
            if (!taken) store.take(config, label, fill)
            taken = true
          })
          answers.push(resolve)
        })
    )
    const take = async (index: number) => {
      takes[index]()
      await vi.advanceTimersByTimeAsync(0)
    }
    const answer = async (index: number) => {
      takes[index]()
      answers[index](true)
      await vi.advanceTimersByTimeAsync(0)
    }
    const refuse = async (index: number) => {
      answers[index](false)
      await vi.advanceTimersByTimeAsync(0)
    }
    // The server holds what the load answered with.
    for (const [key, value] of Object.entries(loaded?.saved ?? {})) {
      if (!(key in store.values)) (store.values as Record<string, unknown>)[key] = value
    }
    if (loaded) saver.load(loaded)
    pending.sync(pending.current()) // the page draws it
    return { posts, labels, fills, pending, saver, server: store.values, store, take, answer, refuse }
  }

  it('send a save only once the one before it has answered, carrying the edits made meanwhile', async () => {
    vi.useFakeTimers()
    const { posts, pending, saver, server, answer } = holding()
    saver.edit({ ...pending.current(), tod: 'night' })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    saver.edit({ ...pending.current(), tod: 'day', clouds: 'cumulus' })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    expect(posts).toEqual([[{ tod: 'night' }, false]]) // the second waits for the first
    await answer(0)
    expect(posts).toEqual([
      [{ tod: 'night' }, false],
      [{ tod: 'day', clouds: 'cumulus' }, false],
    ])
    await answer(1)
    expect(server).toMatchObject({ tod: 'day', clouds: 'cumulus' })
    expect(pending.partial()).toEqual({})
  })

  for (const [order, first, second] of [
    ['the flush first', 1, 0],
    ['the save first', 0, 1],
  ] as const) {
    it(`send a flush at once over a save still out, and nothing again once both have answered, ${order}`, async () => {
      vi.useFakeTimers()
      const { posts, pending, saver, server, answer } = holding()
      const page = new EventTarget()
      saver.attach(page, Object.assign(new EventTarget(), { visibilityState: 'visible' }))
      saver.edit({ ...pending.current(), tod: 'night', fuel: 6000 })
      await vi.advanceTimersByTimeAsync(SAVE_DELAY)
      saver.edit({ ...pending.current(), tod: 'day' })
      page.dispatchEvent(new Event('pagehide'))
      // The page may be going: the flush goes now, kept alive, with every key unsaved.
      expect(posts).toEqual([
        [{ tod: 'night', fuel: 6000 }, false],
        [{ tod: 'day', fuel: 6000 }, true],
      ])
      await answer(first)
      await answer(second)
      // The server keeps the flush, the page's later save, whichever it took last.
      expect(server).toMatchObject({ tod: 'day', fuel: 6000 })
      expect(pending.partial()).toEqual({})
      await vi.advanceTimersByTimeAsync(SAVE_DELAY)
      expect(posts).toHaveLength(2)
    })
  }

  for (const [order, first, second] of [
    ['the flush taken last', 0, 1],
    ['the save taken last', 1, 0],
  ] as const) {
    it(`leave the server on a value changed back while a flush was out over a save, ${order}`, async () => {
      vi.useFakeTimers()
      const { posts, pending, saver, server, answer } = holding()
      const page = new EventTarget()
      saver.attach(page, Object.assign(new EventTarget(), { visibilityState: 'visible' }))
      saver.edit({ ...pending.current(), tod: 'night' })
      await vi.advanceTimersByTimeAsync(SAVE_DELAY)
      saver.edit({ ...pending.current(), tod: 'day' })
      page.dispatchEvent(new Event('pagehide'))
      // The page stays, and the player goes back to night before either
      // answers: the older save carried night too, but not this edit.
      saver.edit({ ...pending.current(), tod: 'night' })
      await answer(first)
      await answer(second)
      expect(server.tod).toBe('day')
      expect(pending.partial()).toEqual({ tod: 'night' })
      await vi.advanceTimersByTimeAsync(SAVE_DELAY)
      expect(posts[2]).toEqual([{ tod: 'night' }, false])
      await answer(2)
      expect(server.tod).toBe('night')
      expect(pending.partial()).toEqual({})
    })
  }

  it('send a flush that failed again as it went, in turn and with its own stamps, while the page stays', async () => {
    vi.useFakeTimers()
    const { posts, labels, pending, saver, server, answer, refuse } = holding()
    const page = new EventTarget()
    saver.attach(page, Object.assign(new EventTarget(), { visibilityState: 'visible' }))
    saver.edit({ ...pending.current(), fuel: 6000 })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    saver.edit({ ...pending.current(), tod: 'night' })
    page.dispatchEvent(new Event('pagehide')) // the flush goes beside the save
    expect(posts[1]).toEqual([{ fuel: 6000, tod: 'night' }, true])
    await refuse(1)
    expect(posts).toHaveLength(2) // waiting for the save still out
    await answer(0)
    // The flush again, with its own stamps, without the fuel the save
    // beside it delivered.
    expect(posts[2]).toEqual([{ tod: 'night' }, false])
    expect(labels[2]).toEqual({ ...labels[1], stamps: { tod: labels[1].stamps.tod } })
    await answer(2)
    expect(server).toMatchObject({ fuel: 6000, tod: 'night' })
    expect(pending.partial()).toEqual({})
    // A flush alone that failed goes again at once.
    saver.edit({ ...pending.current(), clouds: 'cumulus' })
    page.dispatchEvent(new Event('pagehide'))
    await refuse(3)
    expect(posts[4]).toEqual([{ clouds: 'cumulus' }, false])
    expect(labels[4]).toEqual(labels[3])
  })

  it("send a flush that failed again with its own stamps, so one the server took, its answer lost, does not undo another page's later save", async () => {
    vi.useFakeTimers()
    const store = storage()
    const one = holding(store)
    const two = holding(store)
    const page = new EventTarget()
    one.saver.attach(page, Object.assign(new EventTarget(), { visibilityState: 'visible' }))
    one.saver.edit({ ...one.pending.current(), fuel: 6000 })
    page.dispatchEvent(new Event('pagehide'))
    await one.take(0) // the server took the flush; its answer is lost
    two.saver.edit({ ...two.pending.current(), fuel: 7000 })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    await two.answer(0)
    expect(store.values.fuel).toBe(7000)
    await one.refuse(0)
    expect(one.posts[1]).toEqual([{ fuel: 6000 }, false]) // sent again, in turn
    expect(one.labels[1]).toEqual(one.labels[0])
    await one.answer(1)
    expect(store.values.fuel).toBe(7000) // the other page's later save stands
    expect(one.pending.partial()).toEqual({})
  })

  it("send nothing again for a failed flush whose keys the save beside it delivered, so another page's later save stands", async () => {
    vi.useFakeTimers()
    const store = storage()
    const one = holding(store)
    const two = holding(store)
    const page = new EventTarget()
    one.saver.attach(page, Object.assign(new EventTarget(), { visibilityState: 'visible' }))
    one.saver.edit({ ...one.pending.current(), fuel: 6000 })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY) // save 1 goes
    page.dispatchEvent(new Event('pagehide')) // flush 2 goes beside it, and never arrives
    await one.take(0) // save 1 lands
    two.saver.edit({ ...two.pending.current(), fuel: 7000 })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    await two.answer(0)
    await one.refuse(1) // the flush failed: its retry waits for save 1
    await one.answer(0) // save 1 answers and spends fuel
    expect(one.posts).toHaveLength(2) // nothing unsaved is left to send again
    expect(store.values.fuel).toBe(7000)
    expect(one.pending.partial()).toEqual({})
  })

  // A save the server took whose answer was lost leaves its edit unspent, so
  // the next save to carry the key sends it again, under whatever number:
  // the edit's stamp is what the server takes once (#357).
  it("send a failed flush's edit again when the save beside it was taken with its answer lost too, and leave another page's later save", async () => {
    vi.useFakeTimers()
    const store = storage()
    const one = holding(store)
    const two = holding(store)
    const page = new EventTarget()
    one.saver.attach(page, Object.assign(new EventTarget(), { visibilityState: 'visible' }))
    one.saver.edit({ ...one.pending.current(), fuel: 6000 })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY) // save 1 goes
    page.dispatchEvent(new Event('pagehide')) // flush 2 goes beside it, and never arrives
    await one.take(0) // save 1 lands
    two.saver.edit({ ...two.pending.current(), fuel: 7000 })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    await two.answer(0)
    await one.refuse(1) // the flush failed
    await one.refuse(0) // and save 1's answer is lost
    expect(one.posts[2]).toEqual([{ fuel: 6000 }, false]) // the flush's retry
    await one.answer(2)
    expect(store.values.fuel).toBe(7000)
    expect(one.pending.partial()).toEqual({})
  })

  it("send a save's edit again in the next save once its answer was lost, and leave another page's later save", async () => {
    vi.useFakeTimers()
    const store = storage()
    const one = holding(store)
    const two = holding(store)
    one.saver.edit({ ...one.pending.current(), fuel: 6000 })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    await one.take(0)
    await one.refuse(0) // taken, its answer lost
    two.saver.edit({ ...two.pending.current(), fuel: 7000 })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    await two.answer(0)
    one.saver.edit({ ...one.pending.current(), tod: 'night' })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    expect(one.posts[1]).toEqual([{ fuel: 6000, tod: 'night' }, false]) // the lost edit rides along
    expect(one.labels[1].stamps.fuel).toBe(one.labels[0].stamps.fuel)
    await one.answer(1)
    expect(store.values).toMatchObject({ fuel: 7000, tod: 'night' })
    expect(one.pending.partial()).toEqual({})
  })

  it("send a save's edit again in the flush once its answer was lost, and leave another page's later save", async () => {
    vi.useFakeTimers()
    const store = storage()
    const one = holding(store)
    const two = holding(store)
    const page = new EventTarget()
    one.saver.attach(page, Object.assign(new EventTarget(), { visibilityState: 'visible' }))
    one.saver.edit({ ...one.pending.current(), fuel: 6000 })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    await one.take(0)
    await one.refuse(0) // taken, its answer lost
    two.saver.edit({ ...two.pending.current(), fuel: 7000 })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    await two.answer(0)
    page.dispatchEvent(new Event('pagehide'))
    expect(one.posts[1]).toEqual([{ fuel: 6000 }, true])
    await one.answer(1)
    expect(store.values.fuel).toBe(7000)
  })

  it("send a flush's edit again in the save queued behind it once its answer was lost, and leave another page's later save", async () => {
    vi.useFakeTimers()
    const store = storage()
    const one = holding(store)
    const two = holding(store)
    const page = new EventTarget()
    one.saver.attach(page, Object.assign(new EventTarget(), { visibilityState: 'visible' }))
    one.saver.edit({ ...one.pending.current(), fuel: 6000 })
    page.dispatchEvent(new Event('pagehide')) // the flush alone
    await one.take(0) // taken, its answer to come
    one.saver.edit({ ...one.pending.current(), tod: 'night' }) // the player is back
    await vi.advanceTimersByTimeAsync(SAVE_DELAY) // the save waits behind the flush
    two.saver.edit({ ...two.pending.current(), fuel: 7000 })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    await two.answer(0)
    await one.refuse(0) // the flush's answer is lost
    expect(one.posts[1]).toEqual([{ fuel: 6000, tod: 'night' }, false]) // the queued save goes first
    await one.answer(1)
    expect(one.posts).toHaveLength(2) // the flush's retry finds its edit spent
    expect(store.values).toMatchObject({ fuel: 7000, tod: 'night' })
  })

  it('seed a fresh account from the config as it is when the seed goes: a flush answered while it waited is not written back', async () => {
    vi.useFakeTimers()
    const { posts, fills, pending, saver, server, answer } = holding(storage(), null)
    const page = new EventTarget()
    saver.attach(page, Object.assign(new EventTarget(), { visibilityState: 'visible' }))
    saver.edit({ ...pending.current(), callsign: 'Goose' })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY) // the save goes before the load answers
    saver.load({ signed: true, saved: null }) // the seed waits for the save
    saver.edit({ ...pending.current(), callsign: 'Maverick' })
    page.dispatchEvent(new Event('pagehide')) // the flush goes beside the save
    expect(fills[1]).toEqual(seeded(pending.current())) // and carries the seed's fill
    await answer(1)
    await answer(0)
    expect(server.callsign).toBe('Maverick')
    expect(server.tod).toBe(DEFAULT_CONFIG.tod) // filled
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    expect(posts).toHaveLength(2) // the seed has nothing left to send
    expect(server.callsign).toBe('Maverick')
    expect(pending.partial()).toEqual({})
  })

  it('seed a fresh account with the edits as they are when the seed goes, a flush beside its wait having failed', async () => {
    vi.useFakeTimers()
    const { posts, fills, pending, saver, server, answer, refuse } = holding(storage(), null)
    const page = new EventTarget()
    saver.attach(page, Object.assign(new EventTarget(), { visibilityState: 'visible' }))
    saver.edit({ ...pending.current(), callsign: 'Goose' })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    saver.load({ signed: true, saved: null }) // the seed waits for the save
    saver.edit({ ...pending.current(), callsign: 'Maverick' })
    page.dispatchEvent(new Event('pagehide'))
    await refuse(1) // the flush fails
    await answer(0) // the save answers, and the seed goes
    expect(posts[2]).toEqual([{ callsign: 'Maverick' }, false])
    expect(fills[2]).toEqual(seeded(pending.current()))
    await answer(2)
    expect(server.callsign).toBe('Maverick')
    expect(server.tod).toBe(DEFAULT_CONFIG.tod)
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    expect(posts).toHaveLength(3) // the flush's retry finds nothing owed
  })

  // A seed that failed is owed until a post carrying its fill is taken: the
  // account would otherwise get the edits and never this device's settings,
  // and its next load, an apply, would put the defaults over them (#373).
  it("send a failed seed's fill again with the next save, until one carrying it is taken", async () => {
    vi.useFakeTimers()
    const { posts, fills, pending, saver, server, answer, refuse } = holding(storage(), { signed: true, saved: null })
    expect(fills[0]).toEqual(seeded(DEFAULT_CONFIG)) // the seed goes at once
    await refuse(0) // and fails
    saver.edit({ ...pending.current(), tod: 'night' })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    expect(posts[1]).toEqual([{ tod: 'night' }, false])
    expect(fills[1]).toEqual(seeded(pending.current()))
    await refuse(1) // that fails too
    saver.edit({ ...pending.current(), clouds: 'cumulus' })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    expect(fills[2]).toEqual(seeded(pending.current()))
    await answer(2)
    expect(server).toEqual({ ...seeded(pending.current()), tod: 'night', clouds: 'cumulus' })
    saver.edit({ ...pending.current(), tod: 'day' })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    expect(fills[3]).toEqual({}) // owed no more
  })

  it("flush a failed seed's fill when the page hides with no edit", async () => {
    vi.useFakeTimers()
    const { posts, fills, saver, server, answer, refuse } = holding(storage(), { signed: true, saved: null })
    const page = new EventTarget()
    saver.attach(page, Object.assign(new EventTarget(), { visibilityState: 'visible' }))
    await refuse(0) // the seed fails
    page.dispatchEvent(new Event('pagehide'))
    expect(posts[1]).toEqual([{}, true])
    expect(fills[1]).toEqual(seeded(DEFAULT_CONFIG))
    await answer(1)
    expect(server).toEqual(seeded(DEFAULT_CONFIG))
    page.dispatchEvent(new Event('pagehide'))
    expect(posts).toHaveLength(2) // nothing owed, nothing to flush
  })

  // A mount saves under the account its own load answered for, and a save
  // without one is not sent (saveConfig): an edit made before the load waits
  // for it, and an account with nothing saved is then seeded with it (#392).
  it("hold a mount's edits until its own load answers, then seed them with the fill", async () => {
    vi.useFakeTimers()
    const store = storage()
    const owner = { identity: '' }
    const posts: Partial<MissionConfig>[] = []
    const fills: Partial<MissionConfig>[] = []
    const pending = new PendingConfig(DEFAULT_CONFIG)
    const saver = new Saver(
      pending,
      async (config, _keepalive, label, fill) => {
        if (!label.identity) return false
        posts.push(config)
        fills.push(fill)
        store.take(config, label, fill)
        return true
      },
      SAVE_DELAY,
      () => owner.identity
    )
    saver.edit({ ...pending.current(), tod: 'night' })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    expect(posts).toHaveLength(0) // no account yet: nothing goes
    owner.identity = 'alice' // the mount's own load answers
    saver.load({ signed: true, saved: null, identity: 'alice' })
    await vi.advanceTimersByTimeAsync(0)
    expect(posts).toEqual([{ tod: 'night' }])
    expect(fills[0]).toEqual(seeded(pending.current()))
    expect(store.values).toEqual({ ...seeded(pending.current()), tod: 'night' })
  })

  it('owe no seed to an account once a keep load or a load finding its config answers', async () => {
    vi.useFakeTimers()
    for (const [answer, edit] of [
      [{ signed: false, saved: null }, false], // keep: no one is signed in
      [{ signed: true, saved: { callsign: 'Goose' } }, true], // flush: the edits go onto the saved config
    ] as const) {
      const { posts, fills, pending, saver, refuse } = holding(storage(), { signed: true, saved: null })
      await refuse(0) // the seed fails
      if (edit) saver.edit({ ...pending.current(), tod: 'night' })
      saver.load(answer)
      saver.edit({ ...pending.current(), clouds: 'cumulus' })
      await vi.advanceTimersByTimeAsync(SAVE_DELAY)
      expect(posts.length).toBeGreaterThan(1)
      expect(fills.slice(1).every((fill) => Object.keys(fill).length === 0)).toBe(true)
    }
  })

  it("send a seed's fill only under the account owed it", async () => {
    vi.useFakeTimers()
    const owner = { identity: 'alice' }
    const labels: Label[] = []
    const fills: Partial<MissionConfig>[] = []
    const pending = new PendingConfig(DEFAULT_CONFIG)
    let accept = false
    const saver = new Saver(
      pending,
      async (_config, _keepalive, label, fill) => {
        labels.push(label)
        fills.push(fill)
        return accept
      },
      SAVE_DELAY,
      () => owner.identity
    )
    saver.load({ signed: true, saved: null, identity: 'alice' }) // the seed is owed to alice, and fails
    await vi.advanceTimersByTimeAsync(0)
    expect(fills[0]).toEqual(seeded(DEFAULT_CONFIG))
    owner.identity = 'bob' // an in-place switch
    accept = true
    saver.edit({ ...pending.current(), tod: 'night' })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    expect(labels[labels.length - 1].identity).toBe('bob')
    expect(fills[fills.length - 1]).toEqual({}) // bob is owed nothing
  })

  it('owe no seed to an account once a load answers with its config', async () => {
    vi.useFakeTimers()
    const { posts, fills, pending, saver, refuse } = holding(storage(), { signed: true, saved: null })
    await refuse(0) // the seed fails
    saver.load({ signed: true, saved: { callsign: 'Goose' } }) // a load finds the account's config
    saver.edit({ ...pending.current(), tod: 'night' })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    expect(posts[1]).toEqual([{ tod: 'night' }, false])
    expect(fills[1]).toEqual({})
  })

  it("fill a fresh account's defaults only where nothing is stored: another page's edit stands", async () => {
    vi.useFakeTimers()
    const store = storage()
    const one = holding(store, { signed: true, saved: null }) // its seed goes at once
    const two = holding(store)
    two.saver.edit({ ...two.pending.current(), callsign: 'Goose' })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    await two.answer(0)
    await one.answer(0) // the seed lands after the other page's edit
    expect(store.values.callsign).toBe('Goose')
    expect(store.values.tod).toBe(DEFAULT_CONFIG.tod) // filled, as nothing was stored
  })

  it('seed a fresh account with the edits made while the seed waited behind a save', async () => {
    vi.useFakeTimers()
    const posts: Partial<MissionConfig>[] = []
    const fills: Partial<MissionConfig>[] = []
    const answers: (() => void)[] = []
    const pending = new PendingConfig(DEFAULT_CONFIG)
    const saver = new Saver(
      pending,
      (config, _keepalive, _label, fill) =>
        new Promise((resolve) => {
          posts.push(config)
          fills.push(fill)
          answers.push(() => resolve(true))
        })
    )
    saver.edit({ ...pending.current(), world: 'https://w.example' })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    saver.load({ signed: true, saved: null }) // the seed waits for the save
    saver.edit({ ...pending.current(), tod: 'night' })
    answers[0]()
    await vi.advanceTimersByTimeAsync(0)
    // The save took world; the seed sets the edit made since and fills the rest.
    expect(posts[1]).toEqual({ tod: 'night' })
    expect(fills[1]).toEqual(seeded(pending.current()))
    answers[1]()
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    expect(pending.partial()).toEqual({})
    expect(posts).toHaveLength(2) // the seed carried the edit, so nothing goes after it
  })

  it("send nothing again after a flush over a save still out, so another page's later save stands", async () => {
    vi.useFakeTimers()
    const store = storage()
    const one = holding(store)
    const two = holding(store)
    const page = new EventTarget()
    one.saver.attach(page, Object.assign(new EventTarget(), { visibilityState: 'visible' }))
    one.saver.edit({ ...one.pending.current(), fuel: 6000 })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    page.dispatchEvent(new Event('pagehide')) // the player goes to the other tab
    expect(one.posts).toHaveLength(2)
    await one.take(0)
    await one.take(1)
    two.saver.edit({ ...two.pending.current(), fuel: 7000 })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    await two.answer(0)
    expect(store.values.fuel).toBe(7000)
    // The first tab's answers come back late, on a slow link.
    await one.answer(0)
    await one.answer(1)
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    expect(one.posts).toHaveLength(2)
    expect(one.pending.partial()).toEqual({})
    expect(store.values.fuel).toBe(7000)
  })

  it('seed a fresh account only once a save made before the load has answered', async () => {
    vi.useFakeTimers()
    const posts: Partial<MissionConfig>[] = []
    const fills: Partial<MissionConfig>[] = []
    const answers: (() => void)[] = []
    const pending = new PendingConfig(DEFAULT_CONFIG)
    const saver = new Saver(
      pending,
      (config, _keepalive, _label, fill) =>
        new Promise((resolve) => {
          posts.push(config)
          fills.push(fill)
          answers.push(() => resolve(true))
        })
    )
    saver.edit({ ...pending.current(), world: 'https://w.example' })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    const whole = saver.load({ signed: true, saved: null })
    expect(posts).toEqual([{ world: 'https://w.example' }])
    answers[0]()
    await vi.advanceTimersByTimeAsync(0)
    expect(posts).toEqual([{ world: 'https://w.example' }, {}]) // the save took the edit
    expect(fills[1]).toEqual(seeded(whole as MissionConfig))
  })
})

// A pilot secret from before per-server tokens (#102) was crypto.randomUUID(),
// sent as the token itself to every world server entered: any of them holds
// it, and could work out every token made from it.
describe('a disclosed pilot secret', () => {
  const uuid = '3f2a9c1e-7b4d-4e8a-9c0f-1a2b3c4d5e6f'
  const posting = () => {
    const posts: [Partial<MissionConfig>, boolean][] = []
    const pending = new PendingConfig(DEFAULT_CONFIG)
    const saver = new Saver(pending, async (config, keepalive) => {
      posts.push([config, keepalive])
      return true
    })
    return { posts, pending, saver }
  }

  it('is one of the shape randomUUID gives, and never a minted one', () => {
    expect(disclosed(uuid)).toBe(true)
    expect(disclosed(uuid.toUpperCase())).toBe(true)
    expect(disclosed(crypto.randomUUID())).toBe(true)
    expect(disclosed('3f2a9c1e7b4d4e8a9c0f1a2b3c4d5e6f')).toBe(false) // pilot_mint's 32 hex digits
    expect(disclosed('')).toBe(false)
    expect(disclosed(undefined)).toBe(false)
  })

  it('is blanked as the saved config is applied, and the blank is saved', async () => {
    const { posts, saver } = posting()
    const whole = saver.load({ signed: true, saved: { callsign: 'Goose', pilot: uuid } })
    expect(whole?.pilot).toBe('')
    expect(whole?.callsign).toBe('Goose')
    expect(posts).toEqual([[{ pilot: '' }, false]])
    const minted = posting()
    expect(minted.saver.load({ signed: true, saved: { pilot: 'a'.repeat(32) } })?.pilot).toBe('a'.repeat(32))
    expect(minted.posts).toEqual([]) // a secret of the new shape stands, and nothing is sent
  })

  it('is blanked under an edit made while loading, and the blank goes with the edit', () => {
    const { posts, pending, saver } = posting()
    saver.edit({ ...pending.current(), tod: 'night' })
    const whole = saver.load({ signed: true, saved: { pilot: uuid } })
    expect(whole?.pilot).toBe('')
    expect(posts).toEqual([[{ tod: 'night', pilot: '' }, false]])
  })

  it('is blanked in the cache of a player no one signed in as, with nothing sent', () => {
    const posts: unknown[] = []
    const pending = new PendingConfig({ ...DEFAULT_CONFIG, pilot: uuid })
    const saver = new Saver(pending, async (config) => {
      posts.push(config)
      return true
    })
    expect(saver.load({ signed: false, saved: null })?.pilot).toBe('')
    expect(posts).toEqual([])
    const plain = new Saver(new PendingConfig(DEFAULT_CONFIG), async () => true)
    expect(plain.load({ signed: false, saved: null })).toBeNull() // nothing to blank: the cache shown stays
  })
})

// The Medium and Ultra graphics levels changed their resolution on 2026-12-30: a
// player on one of them stays on it, once, and what they set themselves stands.
describe('a graphics level saved before its resolution changed', () => {
  const medium = { render_scale: 1, ocean_segments: 192, exterior_detail: 3, effects_quality: 1, shadows: false }
  const ultra = { render_scale: 1.5, ocean_segments: 512, exterior_detail: 5, effects_quality: 3, shadows: true }
  const loaded = (saved: Record<string, unknown>, edit?: Partial<MissionConfig>) => {
    const posts: Partial<MissionConfig>[] = []
    const pending = new PendingConfig(DEFAULT_CONFIG)
    const saver = new Saver(pending, async (config) => {
      posts.push(config)
      return true
    })
    if (edit) saver.edit({ ...pending.current(), ...edit })
    return { whole: saver.load({ signed: true, saved: saved as Partial<MissionConfig> })!, posts }
  }

  it('comes back as that level is now, and the account is told so', () => {
    for (const [name, saved, scale] of [['med', medium, 0.8], ['ultra', ultra, 1]] as const) {
      const { whole, posts } = loaded(saved)
      expect(graphicsPreset(whole), name).toBe(name)
      expect(whole).not.toHaveProperty('exterior_detail')
      expect(posts, name).toEqual([{ render_scale: scale, exterior_detail: null }])
    }
  })

  it('is done once: a resolution set on the new level stays as the player set it', () => {
    const { whole, posts } = loaded({ ...medium, exterior_detail: null })
    expect(whole.render_scale).toBe(1)
    expect(posts).toEqual([])
  })

  it('leaves the levels that kept theirs, and settings of the player\'s own, but for the retired one', () => {
    for (const saved of [{ ...medium, render_scale: 0.6, ocean_segments: 96, exterior_detail: 1, effects_quality: 0 }, { ...ultra, render_scale: 1, ocean_segments: 320, exterior_detail: 4, effects_quality: 2 }, { ...ultra, render_scale: 2 }, { ...medium, shadows: true }]) {
      const { whole, posts } = loaded(saved)
      expect(whole.render_scale).toBe(saved.render_scale)
      expect(posts).toEqual([{ exterior_detail: null }])
    }
  })

  it('gives way to a resolution picked while the settings were on their way', () => {
    const { whole, posts } = loaded(ultra, { render_scale: 0.5 })
    expect(whole.render_scale).toBe(0.5)
    expect(posts).toEqual([{ render_scale: 0.5, exterior_detail: null }])
  })

  it('is brought up for a visitor no one signed in as, with nothing sent', () => {
    const posts: unknown[] = []
    const saver = new Saver(new PendingConfig({ ...DEFAULT_CONFIG, ...ultra } as MissionConfig), async (config) => {
      posts.push(config)
      return true
    })
    const shown = saver.load({ signed: false, saved: null })!
    expect(graphicsPreset(shown)).toBe('ultra')
    expect(shown).not.toHaveProperty('exterior_detail')
    expect(posts).toEqual([])
  })
})

// A visitor no one signed in as, on a browser an account last used (#242): the
// cache is that account's, so its own settings are not the visitor's.
describe('a visitor no one signed in as', () => {
  const cached = {
    ...DEFAULT_CONFIG,
    pilot: 'a'.repeat(32),
    callsign: 'Maverick',
    world: 'https://w.example',
    servers: 'https://w.example\nhttps://v.example',
    sharing: false,
    tod: 'night',
    joystick: 'pad',
    render_scale: 0.6,
  } as MissionConfig
  const anonymous = { signed: false, saved: null }
  const quiet = (pending: PendingConfig, posts: unknown[] = []) =>
    new Saver(pending, async (config) => {
      posts.push(config)
      return true
    })

  it("is shown the cache without the account's own settings, and nothing is sent", () => {
    const posts: unknown[] = []
    const pending = new PendingConfig(cached)
    const shown = quiet(pending, posts).load(anonymous)
    expect(shown).toMatchObject({ pilot: '', callsign: '', world: '', servers: '', tod: 'night', joystick: 'pad', render_scale: 0.6 })
    expect(shown && 'sharing' in shown).toBe(false)
    expect(pending.current()).toBe(shown)
    expect(posts).toEqual([])
  })

  it('keeps an edit the visitor made while loading', () => {
    const pending = new PendingConfig(cached)
    const saver = quiet(pending)
    saver.edit({ ...pending.current(), callsign: 'Goose' })
    expect(saver.load(anonymous)).toMatchObject({ callsign: 'Goose', pilot: '', servers: '' })
  })

  it("leaves the account's next load to take them from the server again", () => {
    // What the visitor was shown is what the cache holds when the account signs in again.
    const shown = quiet(new PendingConfig(cached)).load(anonymous) ?? cached
    const saved = { pilot: cached.pilot, callsign: 'Maverick', world: cached.world, servers: cached.servers, sharing: false }
    expect(quiet(new PendingConfig(shown)).load({ signed: true, saved })).toMatchObject(saved)
    const pending = new PendingConfig(shown)
    const edited = quiet(pending)
    edited.edit({ ...pending.current(), tod: 'day' })
    expect(edited.load({ signed: true, saved })).toMatchObject({ ...saved, tod: 'day' })
  })
})

// A load that fails for a signed-in player is not an answer (#229): the cache
// may be another account's, so it stays unsettled and asks again.
describe('a failed load', () => {
  it('reads as anonymous only for a 401 to a request with no token, outside the shell', () => {
    expect(anonymous(401, '', false)).toBe(true)
    expect(anonymous(401, 'token', false)).toBe(false) // a token refused
    expect(anonymous(401, '', true)).toBe(false) // the shell frames signed-in players only; its token is on its way
    expect(anonymous(500, '', false)).toBe(false)
    expect(anonymous(undefined, '', false)).toBe(false) // the network
  })

  it('is asked again, waiting longer each time, until it answers', async () => {
    const answers: (null | { signed: boolean; saved: null })[] = [null, null, null, { signed: true, saved: null }]
    const waits: number[] = []
    const answer = await ask(
      async () => answers.shift() ?? null,
      () => false,
      async (milliseconds) => {
        waits.push(milliseconds)
      }
    )
    expect(answer).toEqual({ signed: true, saved: null })
    expect(waits).toEqual(RETRY.slice(0, 3))
  })

  it('waits the last delay from then on', async () => {
    let tries = 0
    const waits: number[] = []
    await ask(
      async () => (++tries > RETRY.length + 2 ? { signed: false, saved: null } : null),
      () => false,
      async (milliseconds) => {
        waits.push(milliseconds)
      }
    )
    expect(waits.slice(-3)).toEqual([RETRY[RETRY.length - 1], RETRY[RETRY.length - 1], RETRY[RETRY.length - 1]])
  })

  it('stops asking once the hook has gone, but keeps an answer already on its way', async () => {
    let stopped = false
    let tries = 0
    const gone = await ask(
      async () => {
        tries++
        return null
      },
      () => stopped,
      async () => {
        stopped = true
      }
    )
    expect(gone).toBeNull()
    expect(tries).toBe(1)
    expect(await ask(async () => ({ signed: true, saved: null }), () => true)).toEqual({ signed: true, saved: null })
  })
})

// The hook (config-store.ts) is a thin shell over Saver, read as text: React
// hooks need a renderer this suite does not have.
describe('the config hook', () => {
  const hook = readFileSync(fileURLToPath(new URL('./config-store.ts', import.meta.url)), 'utf8')

  it('settles once config/load has answered, and asks again while it fails (#96, #229)', () => {
    expect(hook).toMatch(/ask\(loadConfig, \(\) => stopped\)\.then\(\(answer\) => \{\s*if \(!answer\) return\s*identityRef\.current = answer\.identity \?\? ''\s*if \(answer\.held !== undefined\) setHeld\(answer\.held\)\s*const whole = saver\.load\(answer\)\s*if \(whole\) setStored\(whole\)\s*setSettled\(true\)/)
    expect(hook).toMatch(/catch \(problem\) \{\s*const status = isHttpError\(problem\) \? problem\.response\?\.status : undefined\s*return anonymous\(status, useAuthStore\.getState\(\)\.token, isInShell\(\)\)\s*\? \{ signed: false, saved: null \}\s*: null/) // only an anonymous failure answers
    expect(hook).toMatch(/return \(\) => \{\s*stopped = true\s*detach\(\)/)
    expect(hook).toMatch(/return \[config, setConfig, settled\]/)
    // whether this copy has what a release leaves out: the last answer until the server's comes, which only an account's load gives (held.ts)
    expect(hook).toMatch(/const \[held, setHeld\] = useShellStorage<boolean>\('air\.held', false\)\s*hold\(held\)/)
    expect(hook).toMatch(/held: payload\?\.held === true,/)
    expect(hook).toMatch(/pending\.sync\(config\)/)
    expect(hook).toMatch(/setStored\(saver\.edit\(next\)\)/) // shown as the saver has it, over a load the page is yet to draw (#370)
  })

  it('flushes when the page hides or goes away and when it unmounts (#105)', () => {
    expect(hook).toMatch(/const detach = saver\.attach\(window, document\)/)
  })

  it('sends a save kept alive when asked (#105), under the label the saver gives it (#245, #253)', () => {
    expect(hook).toMatch(/config: JSON\.stringify\(config\),\s*identity: label\.identity,\s*session: label\.session,\s*stamps: JSON\.stringify\(label\.stamps\),\s*\.\.\.\(Object\.keys\(fill\)\.length \? \{ fill: JSON\.stringify\(fill\) \} : \{\}\),\s*\},\s*\{ keepalive \}/)
    // Each mount saves under the account its own load answered for (#392).
    expect(hook).toMatch(/new Saver\(\s*pending,\s*saveConfig,\s*undefined,\s*\(\) => identityRef\.current,/)
    expect(hook).toMatch(/const identityRef = useRef\(''\)/)
    expect(hook).toMatch(/if \(!label\.identity\) return false/)
    expect(hook).not.toMatch(/config_identity/)
    expect(hook).toMatch(/\{ keepalive \}\s*\)\s*return answered\(res\)\s*\} catch \{\s*return false/) // the answer is read by answered, below
  })
})

// What config/save answers, as the app client hands it back: the body, with
// or without the {data: ...} the response handling may already have taken off.
describe("a save's answer", () => {
  it('is taken, with nothing kept, when the server took the save as sent', () => {
    expect(answered({ data: { saved: true, kept: {} } })).toEqual({ kept: {} })
    expect(answered({ saved: true, kept: {} })).toEqual({ kept: {} })
  })

  it('carries the pilot secret the server kept, enveloped or not', () => {
    const stored = 'b'.repeat(32)
    expect(answered({ data: { saved: true, kept: { pilot: stored } } })).toEqual({ kept: { pilot: stored } })
    expect(answered({ saved: true, kept: { pilot: stored } })).toEqual({ kept: { pilot: stored } })
  })

  it('keeps nothing that is not a secret', () => {
    for (const kept of [{ pilot: 5 }, { pilot: null }, { pilot: { a: 1 } }, null, 'b', 7, undefined])
      expect(answered({ data: { saved: true, kept } })).toEqual({ kept: {} })
  })

  it('is not taken when it does not say the save was', () => {
    // A page the SPA catch-all served, a body with no saved flag, or none at all.
    for (const raw of ['<!doctype html><html></html>', { data: { kept: {} } }, { data: { saved: false } }, { data: null }, { saved: 'true' }, null, undefined, 3])
      expect(answered(raw)).toBe(false)
  })
})

// What a save goes under (#245, #253) and what its answer may carry (#254).
describe('the label on a save and its answer', () => {
  afterEach(() => {
    vi.useRealTimers()
  })

  function labelled(
    owner: { identity: string },
    taken: (config: Partial<MissionConfig>) => Taken = () => true,
    show?: (config: MissionConfig) => void
  ) {
    const posts: [Partial<MissionConfig>, boolean, Label][] = []
    const answers: (() => void)[] = []
    const shown: MissionConfig[] = []
    const pending = new PendingConfig(DEFAULT_CONFIG)
    const saver = new Saver(
      pending,
      (config, keepalive, label) =>
        new Promise((resolve) => {
          posts.push([config, keepalive, label])
          answers.push(() => resolve(taken(config)))
        }),
      SAVE_DELAY,
      () => owner.identity,
      show ?? ((config) => shown.push(config))
    )
    const reply = async (index: number) => {
      answers[index]()
      await vi.advanceTimersByTimeAsync(0)
    }
    return { posts, pending, saver, shown, reply }
  }

  it('go under the account they were queued under, not the one current when they are sent', async () => {
    vi.useFakeTimers()
    const owner = { identity: 'alice' }
    const { posts, pending, saver, reply } = labelled(owner)
    saver.load({ signed: true, saved: { callsign: 'Goose' } })
    saver.edit({ ...pending.current(), tod: 'night' })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    saver.edit({ ...pending.current(), clouds: 'cumulus' })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY) // queued behind the first, under alice
    owner.identity = 'bob' // an in-place switch answers a new config/load
    await reply(0)
    expect(posts.map(([config, , label]) => [config, label.identity])).toEqual([
      [{ tod: 'night' }, 'alice'],
      [{ clouds: 'cumulus' }, 'alice'], // the server refuses it, as bob's session
    ])
  })

  it('send a failed flush again under the account it went under', async () => {
    vi.useFakeTimers()
    const owner = { identity: 'alice' }
    let refused = 1
    const { posts, pending, saver, reply } = labelled(owner, () => refused-- <= 0)
    saver.load({ signed: true, saved: { callsign: 'Goose' } })
    const page = new EventTarget()
    saver.attach(page, Object.assign(new EventTarget(), { visibilityState: 'visible' }))
    saver.edit({ ...pending.current(), tod: 'night' })
    page.dispatchEvent(new Event('pagehide'))
    owner.identity = 'bob' // an in-place switch while the flush is out
    await reply(0) // refused: the flush's keys go again
    expect(posts.map(([config, , label]) => [config, label.identity])).toEqual([
      [{ tod: 'night' }, 'alice'],
      [{ tod: 'night' }, 'alice'],
    ])
  })

  it("stamp each key with the page's edit of it, so a flush over a save still out carries the newer", async () => {
    vi.useFakeTimers()
    const { posts, pending, saver } = labelled({ identity: 'alice' })
    saver.load({ signed: true, saved: { callsign: 'Goose' } })
    pending.sync(pending.current()) // the page draws it
    const page = new EventTarget()
    saver.attach(page, Object.assign(new EventTarget(), { visibilityState: 'visible' }))
    saver.edit({ ...pending.current(), tod: 'night', clouds: 'cumulus' })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    saver.edit({ ...pending.current(), tod: 'day' })
    page.dispatchEvent(new Event('pagehide'))
    const [[, , save], [, , flush]] = posts
    expect(save.session).toMatch(/^[0-9a-f]{24}$/)
    expect(flush.session).toBe(save.session)
    expect(Object.keys(save.stamps).sort()).toEqual(['clouds', 'tod']) // a stamp for each key it carries, no more
    expect(flush.stamps.tod).toBeGreaterThan(save.stamps.tod) // the server keeps the flush's, whichever it takes last
    expect(flush.stamps.clouds).toBe(save.stamps.clouds) // the same edit, which the server takes once
    const other = labelled({ identity: 'alice' })
    other.saver.load({ signed: true, saved: null })
    expect(other.posts[0][2].session).not.toBe(save.session) // another page is ordered by time
  })

  it('adopt the pilot secret the server kept over the one sent, and send it no more', async () => {
    vi.useFakeTimers()
    const stored = 'b'.repeat(32)
    const { posts, pending, saver, shown, reply } = labelled({ identity: 'alice' }, (config) =>
      'pilot' in config ? { kept: { pilot: stored } } : true
    )
    saver.load({ signed: true, saved: { callsign: 'Goose' } })
    // This tab minted on entering a server, after another tab had.
    saver.edit({ ...pending.current(), pilot: 'a'.repeat(32), world: 'https://w.example' })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    await reply(0)
    expect(pending.current().pilot).toBe(stored)
    expect(shown[shown.length - 1]?.pilot).toBe(stored)
    expect(pending.partial()).toEqual({})
    saver.edit({ ...pending.current(), tod: 'night' })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    expect(posts[1][0]).toEqual({ tod: 'night' })
  })

  it('go on once an answer has been handled, even when handling it throws', async () => {
    vi.useFakeTimers()
    const stored = 'b'.repeat(32)
    const { posts, pending, saver, reply } = labelled(
      { identity: 'alice' },
      (config) => ('pilot' in config ? { kept: { pilot: stored } } : true),
      () => {
        throw new Error('the cache would not take it')
      }
    )
    saver.load({ signed: true, saved: { callsign: 'Goose' } })
    saver.edit({ ...pending.current(), pilot: 'a'.repeat(32) })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY)
    saver.edit({ ...pending.current(), tod: 'night' })
    await vi.advanceTimersByTimeAsync(SAVE_DELAY) // queued behind the first
    await reply(0)
    expect(pending.current().pilot).toBe(stored)
    expect(posts[1]?.[0]).toEqual({ tod: 'night' })
  })

  it('adopt the secret another tab minted in place of the blank this one owed', async () => {
    vi.useFakeTimers()
    const minted = 'c'.repeat(32)
    const { posts, pending, saver, reply } = labelled({ identity: 'alice' }, () => ({ kept: { pilot: minted } }))
    saver.load({ signed: true, saved: { pilot: '3f2a9c1e-7b4d-4e8a-9c0f-1a2b3c4d5e6f' } })
    expect(posts[0][0]).toEqual({ pilot: '' })
    await reply(0)
    expect(pending.current().pilot).toBe(minted)
    expect(pending.partial()).toEqual({})
  })
})

// Each start's kept loadout (#293) comes back normalized, an entry that is not
// a loadout left to its preset, and a start the save does not name read as none.
describe('absorbing the loadout each start keeps', () => {
  it('keeps each start\u2019s loadout, normalized, and drops what is not one', () => {
    const saved = {
      armed: 'bvr',
      loadouts: {
        free: { stores: PRESETS.gun, fuel: 4000, chaff: 7 },
        merge: { stores: { 1: { fixture: 'rail', stores: ['9m'] } }, fuel: Number.NaN, chaff: 'x' },
        bvr: 'nonsense',
        other: { stores: PRESETS.fox3, fuel: 1, chaff: null },
      },
    } as unknown as Partial<MissionConfig>
    const config = absorb(saved)
    expect(config.armed).toBe('bvr')
    expect(config.loadouts.free).toEqual({ stores: normalize(PRESETS.gun), fuel: 4000, chaff: 7 })
    expect(config.loadouts.merge?.fuel).toBe(6500) // the dogfight preset's, for a fuel that is not one
    expect(config.loadouts.merge?.chaff).toBeNull()
    expect(Object.keys(config.loadouts).sort()).toEqual(['free', 'merge'])
    expect(absorb({ armed: 'carrier' } as unknown as Partial<MissionConfig>).armed).toBeUndefined()
    expect(absorb({}).armed).toBeUndefined() // a save from before #293: its loadout is its task's
  })
})
