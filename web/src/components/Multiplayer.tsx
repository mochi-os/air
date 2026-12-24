// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The multiplayer panel on the Mission tab: pick a world server, see its live
// matches, join one or create your own. Creators choose match type, weather and
// rules, carried as session parameters the world relays to every participant.
// The standing "Furball" match is listed first.
import {
  useCallback,
  useEffect,
  useId,
  useReducer,
  useRef,
  useState,
} from 'react'
import { Plural, Trans, useLingui } from '@lingui/react/macro'
import { Button } from '@mochi/web/components/ui/button'
import { Input } from '@mochi/web/components/ui/input'
import { Label } from '@mochi/web/components/ui/label'
import {
  RadioGroup,
  RadioGroupItem,
} from '@mochi/web/components/ui/radio-group'
import {
  ResponsiveDialog,
  ResponsiveDialogContent,
  ResponsiveDialogDescription,
  ResponsiveDialogFooter,
  ResponsiveDialogHeader,
  ResponsiveDialogTitle,
} from '@mochi/web/components/ui/responsive-dialog'
import { Switch } from '@mochi/web/components/ui/switch'
import { LogIn, Plus, RefreshCw, type LucideIcon, X } from 'lucide-react'
import {
  default_server,
  normalize_server,
  supported,
  lobby_creating,
  lobby_fight,
  lobby_gates,
  lobby_join,
  lobby_listed,
  lobby_request,
  lobby_row,
  lobby_rules,
  lobby_shown,
  lobby_watch,
  lobby_wording,
  LOBBY_CREATING,
  world_create,
  world_withdraw,
  type Join,
  type LobbyPending,
  type LobbyReason,
  type LobbyWatch,
  type WorldSession,
  type WorldStatus,
  crossHost,
} from '../game/net'
import { available } from '../game/ground'
import * as fleet from '../game/aircraft'
import { developer } from '../game/stores'
import { useIdentityName } from '../lib/config-store'
import {
  CLOUD_ICONS,
  MODE_ICONS,
  START_ICONS,
  TOD_ICONS,
  WEAPON_ICONS,
} from './menu-icons'
import { NumberField } from './menu-parts'

function Option({
  value,
  label,
  group,
  icon: Icon,
}: {
  value: string
  label: React.ReactNode
  group: string
  icon?: LucideIcon
}) {
  const id = `${group}-${value}`
  return (
    <div className='flex items-center gap-2'>
      <RadioGroupItem value={value} id={id} />
      {/* The icon sits inside the label so it is part of the click target, and
          it is decorative: the words beside it already name the choice. */}
      <Label htmlFor={id} className='font-normal'>
        {Icon && (
          <Icon aria-hidden className='text-muted-foreground size-4 shrink-0' />
        )}
        {label}
      </Label>
    </div>
  )
}

// deviations lists a match's non-standard settings as stable keys in canonical
// order - weapons, time, weather, cheats (#19); a fully standard match returns
// nothing. The creator's fuel choice is deliberately absent: every player picks
// their own load.
function deviations(parameters: Record<string, unknown> | undefined): string[] {
  const out: string[] = []
  if (!parameters) return out
  if (
    parameters.weapons === 'guns' ||
    (parameters.weapons == null && parameters.missiles === false)
  )
    out.push('guns')
  if (parameters.weapons === 'fox2') out.push('fox2')
  if (parameters.ground === true) out.push('ground')
  if (Array.isArray(parameters.aircraft)) out.push('aircraft')
  if (parameters.start === 'bvr') out.push('bvr')
  if (parameters.spaced === true) out.push('spaced') // teams: anchored sides
  if (parameters.tod === 'night') out.push('night')
  if (
    parameters.clouds === 'cumulus' ||
    parameters.clouds === 'high_stratus' ||
    parameters.clouds === 'mid_stratus' ||
    parameters.clouds === 'low_stratus'
  )
    out.push(String(parameters.clouds))
  const cheats = (parameters.cheats ?? {}) as Record<string, unknown>
  for (const key of ['invulnerable', 'ammunition', 'fuel'])
    if (cheats[key] === true) out.push('cheat.' + key)
  return out
}

// allowed is the aircraft a match's own list allows, by their designations,
// the same in every language.
function allowed(parameters: Record<string, unknown> | undefined): string {
  return fleet.allowed(parameters).map((a) => a.name).join(', ')
}

// The most bots one match can fly.
const BOTS = 99

const DEVIATIONS: Record<string, React.ReactNode> = {
  guns: <Trans>Guns only</Trans>,
  fox2: 'Fox 2',
  ground: <Trans>Air-to-ground</Trans>,
  bvr: 'BVR',
  spaced: <Trans>Anchored sides</Trans>, // the chip reuses the switch's own words rather than a second string to translate
  night: <Trans context='daytime'>Night</Trans>,
  cumulus: <Trans>Cumulus</Trans>,
  high_stratus: <Trans>High stratus</Trans>,
  mid_stratus: <Trans>Mid stratus</Trans>,
  low_stratus: <Trans>Low stratus</Trans>,
  'cheat.invulnerable': <Trans>Invulnerable</Trans>,
  'cheat.ammunition': <Trans>Unlimited ammunition</Trans>,
  'cheat.fuel': <Trans>Unlimited fuel</Trans>,
}

// The reasons a world server names when it refuses, worded here: the server's
// own text is never shown as it stands, and a reason this table does not know
// is shown by its status.
const REFUSALS: Record<LobbyReason, React.ReactNode> = {
  rate: <Trans>Too many requests to the world server</Trans>,
  full: <Trans>The world server has no room for another match</Trans>,
  offers: <Trans>Too many matches offered from your address</Trans>,
}

// LobbyFailure words a world server's failure (net.ts LobbyError) in the
// player's language, as lobby_wording picks it. Anything else shows the
// caller's fallback.
export function LobbyFailure({
  error,
  fallback,
}: {
  error: unknown
  fallback: React.ReactNode
}) {
  const wording = lobby_wording(error)
  if (wording.kind === 'fallback') return <>{fallback}</>
  if (wording.kind === 'refused') return <>{REFUSALS[wording.reason]}</>
  if (wording.kind === 'unreachable')
    return <Trans>World server not reachable</Trans>
  if (wording.kind === 'timeout')
    return <Trans>The world server did not answer in time</Trans>
  if (wording.kind === 'malformed')
    return <Trans>The world server sent an answer that could not be read</Trans>
  const status = wording.status
  return <Trans>The world server answered with error {status}</Trans>
}

export function Multiplayer({
  server,
  callsign,
  onServer,
  onCallsign,
  onJoin,
  onLeave,
  pilot,
  hideServer,
  rules,
  onRules,
  stores,
  fuel,
  chaff,
  aircraft,
  loadout,
  sharing,
  onFly,
}: {
  server: string
  callsign: string
  onServer: (value: string) => void
  onCallsign: (value: string) => void
  onJoin: (join: Join) => void
  onLeave?: () => void // the server page's way out, on the panel's bottom row with the list's other actions
  pilot?: string | null // this player's stable offer token (#77): undefined until it is known, null where none can be had (#568)
  hideServer?: boolean // the server page owns the address and the callsign (Settings does): show only the match list and its controls
  rules?: Record<string, unknown> // the creator's persisted match rules (#17/#32): the weapons class (missiles derived for old servers), spacing
  onRules?: (rules: Record<string, unknown>) => void
  stores?: Record<string, { fixture: string; stores: string[] }> // the player's persisted loadout, sent as the join request (#17)
  fuel?: number // the player's own spawn fuel in pounds (#221), sent with the loadout; the server bounds it by the tank and nothing else
  chaff?: number | null // the player's own dispenser split (#233), chaff bundles of the 60 cartridges, sent with the loadout; null or none for the match's own
  aircraft?: string // the aircraft the player chose (game/aircraft.ts), asked for in the join; the server gives the match's own where it is not allowed there
  loadout?: (fight: { parameters: Record<string, unknown>; mode: string }) => React.ReactNode // the loadout editor, rendered in this panel's own dialog for the match it opens on (its parameters and mode: the weapons class, and a joust's start, decide the dispenser split a preset leaves to the fight, #221) — the page below owns it, and passing a render function avoids importing the mission setup back into here
  sharing?: React.ReactNode // the recordings question, shown in the same dialog until the player has answered it: every join and every create passes through there
  onFly?: () => void // that dialog's Join or Create and fly was pressed: flying with the question shown answers it as shown, as the single-player Fly does
}) {
  const { t } = useLingui()
  const identity = useIdentityName()
  const group = useId()
  const [status, setStatus] = useState<WorldStatus | null>(null)
  const [redirect, setRedirect] = useState<{
    host: string
    proceed: () => void
  } | null>(null)
  const [sessions, setSessions] = useState<WorldSession[]>([])
  const [failure, setFailure] = useState<unknown>(null) // the last poll's, null when it answered
  // The create form and its one create (net.ts lobby_creating): whether the
  // form is open, whether a create is out, and the last create's failure,
  // shown beside its button until the next attempt: the status line above is
  // the poll's, and the create made from the loadout dialog has closed that
  // dialog by the time it fails.
  const [{ making, busy, fault }, step] = useReducer(
    lobby_creating,
    LOBBY_CREATING
  )
  // Nothing creates or joins until the token is known (#568), so every offer
  // has its owner and every join is armed with the loadout as loaded.
  const gates = lobby_gates(status, pilot, busy)
  // Refresh's own pending flag, not the poll's: the poll's tick must never
  // spin the button under a reader who did not press it.
  const [refreshing, setRefreshing] = useState(false)
  // The join waiting on a loadout choice (#221). Every way into a match goes
  // through the editor, because a loadout is a decision about THIS fight and a
  // button you have to remember to press beforehand is one nobody presses.
  const [pending, setPending] = useState<LobbyPending | null>(null)
  // shown is the fight the loadout dialog was opened for, kept while it closes:
  // its content stays mounted for the exit animation, and read from pending,
  // now null, a join's editor re-rendered as the create form's fight and armed
  // that fight's loadout under the join already sent.
  const opened = useRef(pending)
  if (pending) opened.current = pending
  const shown = lobby_shown(pending, opened.current)
  const [mode, setMode] = useState<'furball' | 'joust' | 'teams'>('furball')
  const [tod, setTod] = useState<'day' | 'night'>('day')
  const [clouds, setClouds] = useState('none')
  // The weapons class (#32) defaults to open and persists per-creator; the
  // missiles boolean is derived from it for old servers and old rows.
  const [weapons, setWeaponsState] = useState<'guns' | 'fox2' | 'open'>(
    rules?.weapons === 'guns' ||
      rules?.weapons === 'fox2' ||
      rules?.weapons === 'open'
      ? rules.weapons
      : rules?.missiles === false
        ? 'guns'
        : 'open'
  )
  const setWeapons = (value: 'guns' | 'fox2' | 'open') => {
    setWeaponsState(value)
    onRules?.({ ...rules, weapons: value, missiles: value !== 'guns' })
  }
  const [start, setStart] = useState<'merge' | 'bvr'>('merge') // joust start (#32): today's merge, or the BVR pair across the derived separation
  const [spaced, setSpaced] = useState(false) // open/teams (#32): spaced re-entries / anchored walls
  const [cheats, setCheats] = useState<Record<string, boolean>>({}) // invulnerable (humans only), ammunition, fuel
  const [ground, setGround] = useState(false) // air-to-ground open: offered to developers only, until it is opened to every player (game/ground.ts)
  const [kinds, setKinds] = useState<string[]>([]) // the aircraft the match allows, none for every released one: offered to developers only while there is one not released (game/aircraft.ts)
  const [bots, setBots] = useState<Record<string, number>>({
    drone: 0,
    novice: 0,
    intermediate: 0,
    expert: 0,
    superhuman: 0,
  }) // server-flown aircraft per skill level; drones cruise, the rest fight (also the 100-player verification lever)
  const [blueBots, setBlueBots] = useState<Record<string, number>>({
    drone: 0,
    novice: 0,
    intermediate: 0,
    expert: 0,
    superhuman: 0,
  }) // teams mode: the blue side's bots (the row above places red's)
  const address = normalize_server(server || default_server())
  const name = (callsign || identity || t`pilot`).slice(0, 32)

  // Watch the server while the panel is visible so the match list stays live.
  // The poll is shared with the lobby chat beside it - one read of the server
  // a poll for the whole page - and stopping the watch on unmount or an
  // address change aborts what is in flight, so a stale failure never lands.
  const watch = useRef<LobbyWatch | null>(null)
  useEffect(() => {
    const handle = lobby_watch(address, 'air', pilot ?? undefined, (view) => {
      setStatus(view.status)
      // A match with air-to-ground open is listed to developers alone.
      setSessions(lobby_listed(view.sessions, { ground: available(), aircraft: fleet.developer() }))
      setFailure(view.failure ?? null)
    })
    watch.current = handle
    return () => {
      handle.stop()
      if (watch.current === handle) watch.current = null
    }
  }, [address, pilot])
  const refresh = useCallback(
    () => watch.current?.refresh() ?? Promise.resolve(),
    []
  )

  // enter gates every join on a cross-host check: if the lobby is redirecting
  // the game connection to a different host, confirm before dialling it.
  // Every join carries the persisted loadout as the request (#17); the server
  // clamps it against the match rules and spawns the granted result.
  const dispatch = useCallback(
    (params: Join, parameters?: Record<string, unknown>) => {
      // Fuel rides in the SAME map as the loadout (#221): the world server
      // passes Stores through verbatim and its normalizer walks stations 1..9
      // only, so the extra key needs no protocol change to carry. Both are read
      // HERE rather than captured when the dialog opened, so the jet that flies
      // is the one the pilot just finished arming. A developer's &stores fit
      // takes the loadout's place, so the server grants the jet the engine
      // flies, which is the join's request (#599).
      const request = lobby_request(params, developer(), {
        stores,
        fuel,
        chaff,
        aircraft: fleet.asked(aircraft, parameters), // one the match allows, as the dialog shows it
      })
      const other = crossHost(params.address, address)
      if (other) setRedirect({ host: other, proceed: () => onJoin(request) })
      else onJoin(request)
    },
    [address, onJoin, stores, fuel, chaff, aircraft]
  )

  const join = useCallback(
    (session: string, team?: string) => {
      // What the join carries, and whose offer it retires, is decided here
      // (net.ts lobby_join) and SPENT on confirm - withdrawing when the dialog
      // merely opens would retire the offer of someone who then cancels.
      const entry = lobby_join(
        { status, sessions, server: address, name, pilot },
        session,
        team
      )
      if (!entry) return
      if (loadout) {
        setPending(entry)
        return
      }
      if (entry.withdraw) void world_withdraw(address, entry.withdraw)
      dispatch(entry.params, entry.parameters)
    },
    [address, name, status, dispatch, sessions, pilot, loadout]
  )

  const create = async () => {
    step({ kind: 'attempt' })
    try {
      // The match's rules (net.ts lobby_rules): the class, the start, the
      // bots per level and per side, the cheats, and for a developer who
      // turned them on, air-to-ground and the aircraft allowed.
      const parameters = lobby_rules(
        {
          mode,
          tod,
          clouds,
          weapons,
          start,
          spaced,
          cheats,
          ground,
          aircraft: kinds,
          bots,
          blue: blueBots,
        },
        { ground: available(), aircraft: fleet.developer() }
      )
      const made = await world_create(address, {
        pilot: pilot ?? undefined,
        game: 'air',
        mode,
        label: t`${name}'s match`,
        name,
        capacity: mode === 'joust' ? 2 : 0,
        parameters,
      })
      dispatch({
        server: address,
        title: status?.name ?? '',
        address: made.address,
        certificate: made.certificate ?? status?.certificate,
        session: made.session,
        name,
      }, parameters)
      step({ kind: 'made' })
    } catch (e) {
      step({ kind: 'failed', error: e })
    }
  }

  // The editor's two ways out. Confirming spends the withdraw decision taken
  // when the tile was clicked, then joins; a creator's match is made only now,
  // so cancelling leaves no empty match behind on the server.
  const fly = () => {
    const now = pending
    setPending(null)
    if (!now) return
    onFly?.()
    if (now.kind === 'create') {
      void create()
      return
    }
    if (now.withdraw) void world_withdraw(address, now.withdraw)
    dispatch(now.params, now.parameters)
  }

  if (!supported()) {
    return (
      <p className='text-muted-foreground text-sm'>
        <Trans>
          Multiplayer needs WebTransport, which this browser does not support
          yet.
        </Trans>
      </p>
    )
  }

  const redirectHost = redirect?.host ?? ''
  // The bot ceiling is shared by the whole match, not held per side: the world
  // server sums every side's counts and truncates the total at 99, so a teams
  // match set up with 99 a side asked for 198 and had half of them dropped
  // without a word.
  const placed = (mode === 'teams' ? [bots, blueBots] : [bots]).reduce(
    (all, set) => all + Object.values(set).reduce((sum, n) => sum + n, 0),
    0
  )
  const limit = BOTS // named for the message below: the msgid reads {placed} of {limit}, not a shouting constant
  return (
    // A full-height flex column: the controls and the create form size to
    // their content, and the match list takes whatever is left and scrolls —
    // so the panel fills the server page instead of stacking at the top.
    <div className='flex h-full flex-col gap-4'>
      <ResponsiveDialog
        open={!!redirect}
        onOpenChange={(open) => !open && setRedirect(null)}
      >
        <ResponsiveDialogContent>
          <ResponsiveDialogHeader>
            <ResponsiveDialogTitle>
              <Trans>Different game host</Trans>
            </ResponsiveDialogTitle>
            <ResponsiveDialogDescription>
              <Trans>
                This lobby is sending your game connection to a different host (
                {redirectHost}). Only continue if you trust this server.
              </Trans>
            </ResponsiveDialogDescription>
          </ResponsiveDialogHeader>
          <ResponsiveDialogFooter>
            <Button variant='outline' onClick={() => setRedirect(null)}>
              <Trans>Cancel</Trans>
            </Button>
            <Button
              onClick={() => {
                redirect?.proceed()
                setRedirect(null)
              }}
            >
              <LogIn className='size-4' />
              <Trans>Continue</Trans>
            </Button>
          </ResponsiveDialogFooter>
        </ResponsiveDialogContent>
      </ResponsiveDialog>
      {loadout && (
        <ResponsiveDialog
          open={!!pending}
          onOpenChange={(open) => !open && setPending(null)}
        >
          <ResponsiveDialogContent className='max-h-[85vh] overflow-y-auto sm:max-w-md'>
            <ResponsiveDialogHeader>
              <ResponsiveDialogTitle>
                <Trans>Loadout</Trans>
              </ResponsiveDialogTitle>
            </ResponsiveDialogHeader>
            {loadout(lobby_fight(shown, { mode, weapons, start, spaced, aircraft: kinds }))}
            {sharing}
            <ResponsiveDialogFooter>
              <Button variant='outline' onClick={() => setPending(null)}>
                <Trans>Cancel</Trans>
              </Button>
              <Button onClick={fly} disabled={!gates.confirm}>
                {shown?.kind === 'create' ? (
                  <>
                    <Plus className='size-4' />
                    <Trans>Create and fly</Trans>
                  </>
                ) : (
                  <>
                    <LogIn className='size-4' />
                    <Trans>Join</Trans>
                  </>
                )}
              </Button>
            </ResponsiveDialogFooter>
          </ResponsiveDialogContent>
        </ResponsiveDialog>
      )}
      {!hideServer && (
        <div className='grid gap-4 sm:grid-cols-2'>
          <div className='space-y-2'>
            <Label htmlFor='world-server'>
              <Trans>World server</Trans>
            </Label>
            <Input
              id='world-server'
              value={server}
              placeholder={default_server()}
              onChange={(e) => onServer(e.target.value)}
            />
          </div>
          <div className='space-y-2'>
            <Label htmlFor='callsign'>
              <Trans>Callsign</Trans>
            </Label>
            <Input
              id='callsign'
              value={callsign}
              placeholder={identity || t`pilot`}
              maxLength={32}
              onChange={(e) => onCallsign(e.target.value)}
            />
          </div>
        </div>
      )}

      <div className='text-muted-foreground flex items-center text-sm'>
        {status ? (
          <span>
            <Plural
              value={status.present ?? status.players}
              one='# player'
              other='# players'
            />{' '}
            · <Plural value={status.players} one='# flying' other='# flying' />
            {gates.waiting && (
              <>
                {' '}
                · <Trans>Loading your account…</Trans>
              </>
            )}
          </span>
        ) : (
          <span>
            {failure ? (
              <LobbyFailure
                error={failure}
                fallback={<Trans>World server not reachable</Trans>}
              />
            ) : (
              <Trans>Connecting…</Trans>
            )}
          </span>
        )}
      </div>

      <div className='min-h-0 flex-1 divide-y overflow-y-auto rounded-md border'>
        {sessions.length === 0 && (
          <div className='text-muted-foreground p-4 text-sm'>
            {status ? (
              <Trans>No open matches — create one.</Trans>
            ) : (
              <Trans>No world server.</Trans>
            )}
          </div>
        )}
        {[...sessions]
          .sort((a, b) => Number(!!b.mine) - Number(!!a.mine)) // your own offer pins to the top
          .map((s) => {
            // The one gate, shared by the row and every button in it: a full or
            // finished match must not be joinable by any of them, nor any
            // match before this player's token is known (#568). And the token
            // its Cancel withdraws the match with, where the row offers one
            // (net.ts lobby_row).
            const { closed, cancel } = lobby_row(s, pilot)
            // The whole row joins, not just the button on the end - a match is
            // the thing being picked, and the button is a small target for it.
            // A click that landed on one of the row's own controls (withdraw,
            // a team side) belongs to that control: closest() catches them all,
            // including any added later, without threading stopPropagation
            // through each one.
            const pick = (event: { target: EventTarget | null }) => {
              if (closed) return
              if ((event.target as HTMLElement | null)?.closest('button'))
                return
              join(s.session)
            }
            return (
              <div
                key={s.session}
                role='button'
                tabIndex={closed ? -1 : 0}
                aria-disabled={closed || undefined}
                onClick={pick}
                onKeyDown={(event) => {
                  if (event.key !== 'Enter' && event.key !== ' ') return
                  event.preventDefault() // Space scrolls the list otherwise
                  pick(event)
                }}
                className={
                  'group flex items-center justify-between gap-3 p-3' +
                  (s.mine ? ' bg-muted/40' : '') +
                  (closed
                    ? ''
                    : ' hover:bg-muted/60 focus-visible:ring-ring cursor-pointer focus-visible:ring-2 focus-visible:outline-none')
                }
              >
                <div className='min-w-0'>
                  <div className='truncate text-sm font-medium'>
                    {s.label || s.mode}
                    {s.mine && (
                      <span className='text-muted-foreground ml-2 text-xs font-normal'>
                        · <Trans>your offer</Trans>
                      </span>
                    )}
                  </div>
                  <div className='text-muted-foreground truncate text-xs'>
                    {s.mode === 'joust' ? (
                      <Trans>Joust</Trans>
                    ) : s.mode === 'teams' ? (
                      <Trans>Teams</Trans>
                    ) : (
                      <Trans context='match mode'>Open</Trans>
                    )}{' '}
                    ·{' '}
                    {(s.players ?? []).map((p) => p.name).join(', ') || (
                      <Trans>empty</Trans>
                    )}{' '}
                    ·{' '}
                    <Plural
                      value={(s.players ?? []).length}
                      one={`#/${s.capacity} player`}
                      other={`#/${s.capacity} players`}
                    />
                  </div>
                  {/* Non-standard settings only (#19), canonical order — weapons,
                  time, weather, cheats. A fully standard match shows nothing:
                  the absence IS the signal. */}
                  {deviations(s.parameters).length > 0 && (
                    <div className='text-muted-foreground truncate text-xs'>
                      {deviations(s.parameters).map((key, i) => (
                        <span key={key}>
                          {i > 0 && ', '}
                          {key === 'aircraft' ? allowed(s.parameters) : DEVIATIONS[key]}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
                <div className='flex shrink-0 gap-2'>
                  {/* Your own match is cancellable while it is an offer or
                      stands empty: flying it yourself ends its life as an
                      offer, and without this the match you then left would
                      sit in every list until the idle sweep. One somebody is
                      flying is theirs now. */}
                  {cancel && (
                    <Button
                      type='button'
                      variant='outline'
                      size='sm'
                      onClick={async () => {
                        await world_withdraw(address, cancel)
                        void refresh()
                      }}
                    >
                      <Trans context='withdraw'>Cancel</Trans>
                    </Button>
                  )}
                  {s.mode === 'teams' && (
                    <>
                      <Button
                        type='button'
                        variant='outline'
                        size='sm'
                        className='text-red-600'
                        disabled={closed}
                        onClick={() => join(s.session, 'red')}
                      >
                        <Trans>Red</Trans>
                      </Button>
                      <Button
                        type='button'
                        variant='outline'
                        size='sm'
                        className='text-blue-600'
                        disabled={closed}
                        onClick={() => join(s.session, 'blue')}
                      >
                        <Trans>Blue</Trans>
                      </Button>
                    </>
                  )}
                  {/* The row is the affordance and this is its label, so
                      the button stays quiet until the row is hovered or
                      focused, then reads as the call to action - two controls
                      competing for one action is what looked redundant. The
                      transparent border is always there, so nothing shifts
                      when it colours in. A CLOSED row keeps the plain outline:
                      there the button is not a duplicate at all, it is the
                      only thing on the row saying the match cannot be joined,
                      and it must stay as legible as it ever was. */}
                  <Button
                    type='button'
                    variant={closed ? 'outline' : 'ghost'}
                    size='sm'
                    disabled={closed}
                    className={
                      closed
                        ? ''
                        : 'group-hover:border-border group-focus-visible:border-border group-hover:bg-background group-focus-visible:bg-background dark:group-hover:bg-surface-1 border-[length:var(--border-width)] border-transparent'
                    }
                    onClick={() => join(s.session)}
                  >
                    <LogIn className='size-4' />
                    <Trans>Join</Trans>
                  </Button>
                </div>
              </div>
            )
          })}
      </div>

      {making && (
        <div className='space-y-3 rounded-md border p-3'>
          <div className='grid gap-3 sm:grid-cols-2'>
            <div className='space-y-2'>
              <div className='text-muted-foreground text-xs font-medium'>
                <Trans>Match type</Trans>
              </div>
              <RadioGroup
                value={mode}
                onValueChange={(v) =>
                  setMode(v as 'furball' | 'joust' | 'teams')
                }
              >
                <Option
                  group={group + 'mode'}
                  value='furball'
                  icon={MODE_ICONS.furball}
                  label={<Trans>Open — anyone may join or leave</Trans>}
                />
                <Option
                  group={group + 'mode'}
                  value='joust'
                  icon={MODE_ICONS.joust}
                  label={<Trans>Joust — 1v1, first kill wins</Trans>}
                />
                <Option
                  group={group + 'mode'}
                  value='teams'
                  icon={MODE_ICONS.teams}
                  label={<Trans>Teams — red versus blue</Trans>}
                />
              </RadioGroup>
            </div>
            <div className='space-y-2'>
              <div className='text-muted-foreground text-xs font-medium'>
                <Trans>Weather</Trans>
              </div>
              <RadioGroup
                value={tod}
                onValueChange={(v) => setTod(v as 'day' | 'night')}
              >
                <Option
                  group={group + 'tod'}
                  value='day'
                  icon={TOD_ICONS.day}
                  label={<Trans context='daytime'>Day</Trans>}
                />
                <Option
                  group={group + 'tod'}
                  value='night'
                  icon={TOD_ICONS.night}
                  label={<Trans context='daytime'>Night</Trans>}
                />
              </RadioGroup>
              <RadioGroup value={clouds} onValueChange={setClouds}>
                <Option
                  group={group + 'clouds'}
                  value='none'
                  icon={CLOUD_ICONS.none}
                  label={<Trans context='weather'>Clear</Trans>}
                />
                <Option
                  group={group + 'clouds'}
                  value='cumulus'
                  icon={CLOUD_ICONS.cumulus}
                  label={<Trans>Cumulus</Trans>}
                />
                <Option
                  group={group + 'clouds'}
                  value='high_stratus'
                  icon={CLOUD_ICONS.high_stratus}
                  label={<Trans>High stratus</Trans>}
                />
                <Option
                  group={group + 'clouds'}
                  value='mid_stratus'
                  icon={CLOUD_ICONS.mid_stratus}
                  label={<Trans>Mid stratus</Trans>}
                />
                <Option
                  group={group + 'clouds'}
                  value='low_stratus'
                  icon={CLOUD_ICONS.low_stratus}
                  label={<Trans>Low stratus</Trans>}
                />
              </RadioGroup>
            </div>
          </div>
          {/* A GRID of named groups, not one flex row. Twelve controls on a
              single unwrapped row overflowed every narrow viewport, and this is
              the surface a host drives while other people wait in the lobby.
              Every header reuses an msgid the app already ships. */}
          <div className='grid gap-4 sm:grid-cols-2'>
            <div className='space-y-2'>
              <div className='text-muted-foreground text-xs font-medium'>
                <Trans>Weapons</Trans>
              </div>
              <RadioGroup
                value={weapons}
                onValueChange={(v) => setWeapons(v as 'guns' | 'fox2' | 'open')}
              >
                <Option
                  group={group + 'weapons'}
                  value='guns'
                  icon={WEAPON_ICONS.guns}
                  label={<Trans>Guns only</Trans>}
                />
                <Option
                  group={group + 'weapons'}
                  value='fox2'
                  icon={WEAPON_ICONS.fox2}
                  label='Fox 2'
                />
                <Option
                  group={group + 'weapons'}
                  value='open'
                  icon={WEAPON_ICONS.open}
                  label={<Trans>Unlimited</Trans>}
                />
              </RadioGroup>
              {available() && (
                <div className='flex items-center gap-2'>
                  <Switch
                    id='rule-ground'
                    checked={ground}
                    onCheckedChange={setGround}
                  />
                  <Label htmlFor='rule-ground' className='font-normal'>
                    <Trans>Air-to-ground</Trans>
                  </Label>
                </div>
              )}
              {fleet.developer() &&
                fleet.offered().length > 1 &&
                fleet
                  .offered()
                  .filter((a) => weapons !== 'guns' || fleet.armed(a.kind))
                  .map(({ kind, name }) => (
                    <div key={kind} className='flex items-center gap-2'>
                      <Switch
                        id={'rule-aircraft-' + kind}
                        checked={kinds.includes(kind)}
                        onCheckedChange={(on) =>
                          setKinds((held) =>
                            on ? [...held, kind] : held.filter((k) => k !== kind)
                          )
                        }
                      />
                      <Label
                        htmlFor={'rule-aircraft-' + kind}
                        className='font-normal'
                      >
                        {name}
                      </Label>
                    </div>
                  ))}
            </div>

            {/* An open match has no start rule to choose: arrivals are placed
                clear of the fight and pointed at it, always. */}
            {mode !== 'furball' && (
              <div className='space-y-2'>
                <div className='text-muted-foreground text-xs font-medium'>
                  <Trans>Start</Trans>
                </div>
                {mode === 'joust' ? (
                  <RadioGroup
                    value={start}
                    onValueChange={(v) => setStart(v as 'merge' | 'bvr')}
                  >
                    <Option
                      group={group + 'start'}
                      value='merge'
                      icon={START_ICONS.merge}
                      label={<Trans>Merge — fight on at the pass</Trans>}
                    />
                    <Option
                      group={group + 'start'}
                      value='bvr'
                      icon={START_ICONS.bvr}
                      label={<Trans>BVR — weapons free from spawn</Trans>}
                    />
                  </RadioGroup>
                ) : (
                  <div className='flex items-center gap-2'>
                    <Switch
                      id='rule-spaced'
                      checked={spaced}
                      onCheckedChange={setSpaced}
                    />
                    <Label htmlFor='rule-spaced' className='font-normal'>
                      <Trans>Anchored sides</Trans>
                    </Label>
                  </div>
                )}
              </div>
            )}

            <div className='space-y-2'>
              <div className='text-muted-foreground text-xs font-medium'>
                <Trans>Cheats</Trans>
              </div>
              <div className='flex items-center gap-2'>
                <Switch
                  id='rule-invulnerable'
                  checked={!!cheats.invulnerable}
                  onCheckedChange={(v) =>
                    setCheats((c) => ({ ...c, invulnerable: v }))
                  }
                />
                <Label htmlFor='rule-invulnerable' className='font-normal'>
                  <Trans>Invulnerable (human players only)</Trans>
                </Label>
              </div>
              <div className='flex items-center gap-2'>
                <Switch
                  id='rule-ammunition'
                  checked={!!cheats.ammunition}
                  onCheckedChange={(v) =>
                    setCheats((c) => ({ ...c, ammunition: v }))
                  }
                />
                <Label htmlFor='rule-ammunition' className='font-normal'>
                  <Trans>Unlimited ammunition</Trans>
                </Label>
              </div>
              <div className='flex items-center gap-2'>
                <Switch
                  id='rule-fuel-unlimited'
                  checked={!!cheats.fuel}
                  onCheckedChange={(v) => setCheats((c) => ({ ...c, fuel: v }))}
                />
                <Label htmlFor='rule-fuel-unlimited' className='font-normal'>
                  <Trans>Unlimited fuel</Trans>
                </Label>
              </div>
            </div>

            <div className='space-y-2'>
              <div className='text-muted-foreground text-xs font-medium'>
                <Trans>Bots</Trans>
              </div>
              {(mode === 'teams'
                ? (['red', 'blue'] as const)
                : (['all'] as const)
              ).map((side) => {
                const counts = side === 'blue' ? blueBots : bots
                const update = side === 'blue' ? setBlueBots : setBots
                // The cap used to be enforced by REFUSING the edit that broke
                // it, which looked like a dead input box: the typed number
                // vanished and nothing said why. Each box now carries the room
                // actually left as its own ceiling, and the count under the
                // grid says where that ceiling is.
                return (
                  <div key={side} className='space-y-1'>
                    {mode === 'teams' && (
                      <Label className='text-muted-foreground text-xs font-normal'>
                        {side === 'red' ? (
                          <Trans>Red bots</Trans>
                        ) : (
                          <Trans>Blue bots</Trans>
                        )}
                      </Label>
                    )}
                    <div className='grid grid-cols-5 gap-1'>
                      {(
                        [
                          ['drone', t`Drone`],
                          ['novice', t`Novice`],
                          ['intermediate', t`Intermediate`],
                          ['expert', t`Expert`],
                          ['superhuman', t`Superhuman`],
                        ] as const
                      ).map(([level, label]) => (
                        <div key={level} className='min-w-0'>
                          <Label
                            htmlFor={'bots-' + side + '-' + level}
                            className='text-muted-foreground block truncate text-xs font-normal'
                            title={label}
                          >
                            {label}
                          </Label>
                          <NumberField
                            id={'bots-' + side + '-' + level}
                            min={0}
                            max={BOTS - (placed - counts[level])}
                            value={counts[level]}
                            onChange={(value) =>
                              update((b) => ({ ...b, [level]: value }))
                            }
                            className='h-8 w-full'
                          />
                        </div>
                      ))}
                    </div>
                  </div>
                )
              })}
              <div className='text-muted-foreground text-xs tabular-nums'>
                <Plural
                  value={placed}
                  one={`# of ${limit} bot`}
                  other={`# of ${limit} bots`}
                />
              </div>
            </div>
          </div>

          <div className='flex items-center justify-end gap-2 border-t pt-3'>
            <Button
              type='button'
              variant='outline'
              size='sm'
              disabled={busy}
              onClick={() => step({ kind: 'close' })}
            >
              <X className='size-4' />
              <Trans>Cancel</Trans>
            </Button>
            <Button
              type='button'
              size='sm'
              disabled={!gates.create}
              loading={busy}
              icon={<Plus className='size-4' />}
              /* The creator arms the same way everyone else does (#221), and
                 asking BEFORE the match is made means a cancel leaves no empty
                 match standing on the server. */
              onClick={() =>
                loadout ? setPending({ kind: 'create' }) : void create()
              }
            >
              <Trans>Create and fly</Trans>
            </Button>
          </div>
        </div>
      )}

      {/* The page's actions on one row at the bottom, level with the chat's
          input beside it and right-justified with the list: the way out at
          the far left, away from the chat's Send, then the two that act on
          the list, the constructive one last. */}
      <div className='flex justify-end gap-2'>
        {onLeave && (
          <Button type='button' variant='outline' onClick={onLeave}>
            <X className='size-4' />
            <Trans>Leave server</Trans>
          </Button>
        )}
        <Button
          type='button'
          variant='outline'
          loading={refreshing}
          icon={<RefreshCw className='size-4' />}
          onClick={() => {
            setRefreshing(true)
            void refresh().finally(() => setRefreshing(false))
          }}
        >
          <Trans>Refresh</Trans>
        </Button>
        {/* The last create's failure, here and not in the form, which may
            have closed while it was out (#569); the next attempt clears it. */}
        {fault !== null && (
          <span role='alert' className='text-destructive self-center text-sm'>
            <LobbyFailure
              error={fault}
              fallback={<Trans>Could not create the match</Trans>}
            />
          </span>
        )}
        <Button
          type='button'
          variant='outline'
          disabled={!gates.toggle}
          onClick={() => step({ kind: 'toggle' })}
        >
          <Plus className='size-4' />
          <Trans>Create match</Trans>
        </Button>
      </div>
    </div>
  )
}
