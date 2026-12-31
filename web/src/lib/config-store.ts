// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { useCallback, useEffect, useRef, useState } from 'react'
import {
  createAppClient,
  isHttpError,
  isInShell,
  useAuthStore,
  useShellStorage,
} from '@mochi/web'
import { DEFAULT_CONFIG, type MissionConfig } from './config'
import { develop } from './developer'
import { hold } from './held'
import {
  type Answer,
  type Label,
  type Taken,
  anonymous,
  answered,
  ask,
  PendingConfig,
  Saver,
  unwrap,
} from './config-persist'

const client = createAppClient({ appName: 'air' })

type ConfigPayload = {
  config?: Partial<MissionConfig>
  name?: string
  identity?: string
  held?: boolean
}

// The signed-in identity's display name (from config/load) — the default
// multiplayer callsign. Empty until loaded / for anonymous visitors.
let identity_name = ''

const identity_waiters: ((name: string) => void)[] = []
// resolve_identity asks CORE for the signed-in name. config/load carries it
// too, but only for callers holding an app token, and the callsign default
// wants it before that: /_/identity needs just the session cookie.
let identity_asked = false
function resolve_identity(): void {
  if (identity_asked || identity_name) return
  identity_asked = true
  // Through the APP CLIENT, not a bare fetch: inside the menu shell's sandboxed
  // iframe the origin is opaque, so credentials:'same-origin' sends no cookies
  // and /_/identity answers 401 — it only appeared to work in a bare-app
  // harness. The client carries the shell's token, which core accepts.
  authenticated()
    .then(() =>
      client.get<{ identity?: { name?: string } }>('/_/identity', {
        baseURL: '/',
      })
    ) // same race as loadConfig: fired before the shell's token lands, this went out bare and the callsign default stayed blank
    .then((res) => unwrap<{ identity?: { name?: string } }>(res)) // the client may hand back the body or {data}: unwrap knows both, as loadConfig does
    .then((body) => {
      const name = body?.identity?.name
      if (!name || identity_name) return
      identity_name = name
      for (const waiter of identity_waiters.splice(0)) waiter(identity_name)
    })
    .catch(() => {}) // best effort: the field simply stays empty
}

export function useIdentityName(): string {
  const [name, setName] = useState(identity_name)
  useEffect(() => {
    if (identity_name) {
      setName(identity_name)
      return
    }
    resolve_identity()
    identity_waiters.push(setName)
    return () => {
      const at = identity_waiters.indexOf(setName)
      if (at >= 0) identity_waiters.splice(at, 1)
    }
  }, [])
  return name
}

// Wait for the auth store to finish initializing before any request fired from
// a route's first effect. The shell delivers the app token by postMessage AFTER
// mount, so such a load goes out bare and 401s - for config/load that silently
// dropped every save for the rest of the session; for match/list it rendered a
// full logbook as "No flights yet".
export function authenticated(): Promise<void> {
  return new Promise((resolve) => {
    if (useAuthStore.getState().isInitialized) return resolve()
    const stop = useAuthStore.subscribe((state) => {
      if (state.isInitialized) {
        stop()
        resolve()
      }
    })
  })
}

// Load the signed-in user's saved settings from the app database: whether
// the load named the account, and its stored keys, null when nothing is saved
// yet (a fresh account, which the caller seeds from its current state). A
// failed load is an answer only when it says no one is signed in; any other
// failure is null, and ask asks again.
async function loadConfig(): Promise<Answer | null> {
  try {
    await authenticated()
    const res = await client.get<ConfigPayload | { data: ConfigPayload }>(
      '-/config/load'
    )
    const payload = unwrap<ConfigPayload>(res)
    const identity = payload?.identity ?? ''
    if (payload?.name) {
      identity_name = payload.name
      for (const waiter of identity_waiters.splice(0)) waiter(identity_name)
    }
    const config = payload?.config ?? {}
    return {
      signed: !!identity,
      saved: Object.keys(config).length ? config : null,
      identity,
      held: payload?.held === true,
    }
  } catch (problem) {
    const status = isHttpError(problem) ? problem.response?.status : undefined
    return anonymous(status, useAuthStore.getState().token, isInShell())
      ? { signed: false, saved: null }
      : null
  }
}

// Persist the keys given, under the label the Saver gives them; the server
// upserts each, and stores each key of fill only where the account has none.
// Answers whether it took them, and the pilot secret it kept over the one
// sent, if it did. Best-effort: the in-memory config still applies this
// session.
async function saveConfig(
  config: Partial<MissionConfig>,
  keepalive: boolean,
  label: Label,
  fill: Partial<MissionConfig>
): Promise<Taken> {
  // Defer until config/load has established the owning identity: the server
  // requires a matching identity, and a save queued before it is known (or for
  // an anonymous visitor) can't be safely attributed, so don't send one.
  if (!label.identity) return false
  try {
    // identity is the account the save was queued under; the server drops the
    // save if the session identity has since changed (in-place account switch).
    const res = await client.post<unknown>(
      '-/config/save',
      {
        config: JSON.stringify(config),
        identity: label.identity,
        session: label.session,
        stamps: JSON.stringify(label.stamps),
        ...(Object.keys(fill).length ? { fill: JSON.stringify(fill) } : {}),
      },
      { keepalive }
    )
    return answered(res)
  } catch {
    return false
  }
}

// Mission/graphics config backed by the Mochi app database (the cross-device
// source of truth), with shell storage as a local cache so the menu renders the
// last-known settings instantly rather than flashing defaults while the server
// responds. Saver debounces the saves, and flushes them when the page hides or
// the hook unmounts.
// The third value is whether config/load has answered: until then the cache
// may be stale or another account's, so nothing that writes what this player
// has saved (the pilot secret, the recent servers) may act on it. An anonymous
// load settles it too, keeping the cache less the last account's own
// settings; a failed one is asked again, and leaves it unsettled until an
// answer comes.
export function useMissionConfig(): [
  MissionConfig,
  (config: MissionConfig) => void,
  boolean,
] {
  const [config, setStored] = useShellStorage<MissionConfig>(
    'air.config',
    DEFAULT_CONFIG
  )
  develop(config.developer)
  // Whether this copy has what a release leaves out, cached beside the config
  // so that the page opens on the last answer, and never saved with it.
  const [held, setHeld] = useShellStorage<boolean>('air.held', false)
  hold(held)
  // pending carries the latest edited config with its dirty flag, updated
  // synchronously in the edit path (see PendingConfig): an edit made while
  // config/load is in flight is newer than the server's value and must survive
  // the late load and be flushed.
  const pendingRef = useRef<PendingConfig | null>(null)
  pendingRef.current ??= new PendingConfig(config)
  const pending = pendingRef.current
  pending.sync(config)
  // The saver lives INSIDE the hook, not module-global: a global timer survived
  // unmount and was shared by every hook instance, so a pending save could fire
  // after navigation or an in-place account change and write stale config
  // under the then-current auth context. It flushes on unmount instead.
  // shown puts a value the server kept over the one sent (a stored pilot
  // secret) on screen, through the latest setter.
  const shownRef = useRef(setStored)
  shownRef.current = setStored
  // The account this mount's own config/load answered for, which its saves
  // go under: empty until that load answers, and saveConfig sends nothing
  // while it is, so an edit made before then waits for the load, which seeds
  // an account with nothing saved. Read from another mount's load, a new
  // mount's first edit went out before its own load and without the seed's
  // fill, and the account kept the defaults over this device's settings.
  const identityRef = useRef('')
  const saverRef = useRef<Saver | null>(null)
  saverRef.current ??= new Saver(
    pending,
    saveConfig,
    undefined,
    () => identityRef.current,
    (shown) => shownRef.current(shown)
  )
  const saver = saverRef.current
  const [settled, setSettled] = useState(false)

  useEffect(() => {
    let stopped = false
    void ask(loadConfig, () => stopped).then((answer) => {
      if (!answer) return
      identityRef.current = answer.identity ?? ''
      if (answer.held !== undefined) setHeld(answer.held)
      const whole = saver.load(answer)
      if (whole) setStored(whole)
      setSettled(true)
    })
    const detach = saver.attach(window, document)
    return () => {
      stopped = true
      detach()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const setConfig = useCallback(
    (next: MissionConfig) => {
      setStored(saver.edit(next))
    },
    [setStored, saver] // saver is a stable ref object; listed to satisfy exhaustive-deps
  )

  return [config, setConfig, settled]
}
