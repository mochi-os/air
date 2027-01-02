// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import {
  Fragment,
  lazy,
  Suspense,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ComponentType,
  type ReactNode,
} from 'react'
import { Link, useNavigate } from '@tanstack/react-router'
import { plural } from '@lingui/core/macro'
import { Trans, useLingui } from '@lingui/react/macro'
import {
  cn,
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
  LazyBoundary,
  naturalCompare,
  useFormat,
  useShellStorage,
} from '@mochi/web'
import { Button } from '@mochi/web/components/ui/button'
import { Input } from '@mochi/web/components/ui/input'
import { Label } from '@mochi/web/components/ui/label'
import {
  ResponsiveDialog,
  ResponsiveDialogContent,
  ResponsiveDialogHeader,
  ResponsiveDialogTitle,
  ResponsiveDialogTrigger,
} from '@mochi/web/components/ui/responsive-dialog'
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectSeparator,
  SelectTrigger,
  SelectValue,
} from '@mochi/web/components/ui/select'
import { Switch } from '@mochi/web/components/ui/switch'
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from '@mochi/web/components/ui/tooltip'
import {
  Box,
  ChevronsRight,
  CircleDot,
  CloudRain,
  Crosshair,
  Fuel,
  History,
  Info,
  Loader2,
  LogIn,
  MessageSquare,
  Moon,
  MoreHorizontal,
  MapPin,
  Plane,
  PlaneLanding,
  PlaneTakeoff,
  Play,
  Radar,
  Send,
  Settings,
  Ship,
  Signal,
  SignalHigh,
  SignalLow,
  SignalMedium,
  SquareParking,
  Sun,
  TriangleAlert,
  type LucideIcon,
  Users,
  X,
} from 'lucide-react'
import { flight_catalog, flight_load } from '../game/flight'
import {
  default_server,
  lobby_hold,
  lobby_say,
  lobby_watch,
  normalize_server,
  pilot_known,
  pilot_secret,
  pilot_token,
  world_withdraw,
  world_say,
  type Join,
  type LobbyWatch,
  type WorldChatLine,
} from '../game/net'
import * as countermeasures from '../game/countermeasures'
import {
  asymmetry,
  bots,
  family,
  FAMILIES,
  type FUEL,
  missiles_loaded,
  offers,
  permitted,
  granted,
  JAMMERS,
  normalize,
  ORDNANCE,
  rockets as rocketry,
  outcome,
  outcomes,
  podded,
  put,
  setup,
  weight,
  resolve,
  type Catalog,
  type Loadout,
} from '../game/stores'
import { gauged, MASS, pounds, tank } from '../game/units'
import { available } from '../game/ground'
import * as fleet from '../game/aircraft'
import { aboard, airframe, ashore, CLASS } from '../game/airframes'
import { deck, decks, sailing } from '../game/fleet'
import { registered } from '../game/registration'
import * as tanker from '../game/tanker'
import { useServers } from '../hooks/use-servers'
import { type Launch, type MissionConfig, type Start, type StationSlot, type Weapons, answered, fight_of, launch_of, rearm, seedStart, start_of, weapons_of } from '../lib/config'
import { useIdentityName } from '../lib/config-store'
import { developing } from '../lib/developer'
import { diagnose } from '../lib/graphics'
import { LobbyFailure, Multiplayer } from './Multiplayer'
import { Row, ServerList, ServerRow } from './ServerList'
import { SettingsDialog } from './SettingsDialog'
import {
  Cheats,
  type Choice,
  Conditions,
  Engagement,
  MenuDialog,
  MenuPage,
  Picker,
  Segmented,
  SliderRow,
  SplitRow,
  TILE,
} from './menu-parts'
import { FeedbackDialog } from './Feedback'
import type { PreviewProps } from './LoadoutPreview'

let fetched: ComponentType<PreviewProps> | null = null
// fetch_preview fetches its chunk, which the menu does ahead. React holds a lazy
// component back for some 300 ms even where its chunk is in, so one that is in is
// drawn as it is.
export const fetch_preview = () =>
  import('./LoadoutPreview').then((m) => {
    fetched = m.LoadoutPreview
    return { default: m.LoadoutPreview }
  })
const LazyPreview = lazy(fetch_preview)

// The menu's options take an optional icon each (Choice, menu-parts.tsx). The
// Select trigger and the item row are already laid out as an icon-and-text flex
// pair upstream, so the icon travels into the closed control along with the
// selection, and a list of five near-identical words reads as a picture instead.

function TileFace({
  icon: Icon,
  title,
}: {
  icon: LucideIcon
  title: ReactNode
}) {
  return (
    <>
      <span className='text-foreground group-hover:text-primary flex size-8 shrink-0 items-center justify-center transition-colors'>
        <Icon className='size-4' />
      </span>
      <span className='min-w-0 flex-1 truncate text-sm font-semibold'>
        {title}
      </span>
    </>
  )
}

function Tile({
  icon,
  title,
  onOpen,
  className,
}: {
  icon: LucideIcon
  title: ReactNode
  onOpen: () => void
  className?: string
}) {
  return (
    <button type='button' onClick={onOpen} className={cn(TILE, className)}>
      <TileFace icon={icon} title={title} />
    </button>
  )
}

// AircraftChoice is a jet's aircraft (game/aircraft.ts), listed by name, shown
// only where the page may fly more than one: a match that allows a single one
// still names it. Those planned are listed greyed.
function AircraftChoice({
  label,
  value,
  onChange,
  offered,
  planned = [],
}: {
  label: React.ReactNode
  value: string
  onChange: (value: string) => void
  offered: fleet.Aircraft[]
  planned?: fleet.Planned[]
}) {
  if (offered.length < 2 && fleet.offered().length < 2) return null
  return (
    <div className='space-y-1'>
      <Label className='text-muted-foreground text-xs font-medium'>{label}</Label>
      <Picker
        value={offered.some((a) => a.kind === value) ? value : offered[0].kind}
        onChange={onChange}
        options={[
          ...offered.map((a) => ({ value: a.kind, label: a.name })),
          ...planned.map((a) => ({ value: a.kind, label: a.name, disabled: true })),
        ].sort((a, b) => naturalCompare(a.label, b.label))}
      />
    </div>
  )
}

// The free flight's Position (#167): the place it starts - Midway Island or
// aboard the carrier, or one of them where the aircraft can start on more - then
// the starting point there: a runway end, a catapult, parking, an approach, or
// in the air over Midway. An aircraft that
// does not work from the carrier is offered Midway's points alone, still under
// the place's name, and a start of hers in hand is shown and flown as the
// runway; the saved one is left as it was, for the next aircraft that can use
// it. Developers have a third place: the KC-30A, in an aircraft that can take
// its fuel, close behind it, closing on it or far off (game/tanker.ts).
type Place = 'field' | 'ship' | 'tanker'
// point is the second select's value: the start, with the runway end, catapult
// or takeoff run it uses, the last of a carrier with fewer than the one saved.
function point(config: MissionConfig, lanes: number): string {
  const start = config.start === 'landing' ? 'case2' : config.start
  if (start === 'runway' || start === 'final') return `${start}:${config.end === '24' ? '24' : '06'}`
  if (start === 'carrier') return `carrier:${Math.min(config.cat, lanes)}`
  return start
}
const Runway = ({ end }: { end: string }) => <Trans>Runway {end}</Trans>
const Final = ({ end }: { end: string }) => <Trans>Final, runway {end}</Trans>
const Catapult = ({ number }: { number: number }) => <Trans>Catapult {number}</Trans>
// Run is a takeoff run down a carrier's deck: with how much deck lies ahead of
// the jet where she has several to choose from.
function Run({ feet }: { feet?: number }) {
  const { formatNumber } = useFormat()
  if (feet === undefined) return <Trans>Takeoff run</Trans>
  const length = `${formatNumber(feet)} ft`
  return <Trans>Takeoff run, {length}</Trans>
}

// Carrier is the name of the ship an aircraft flies from, by her key.
function Carrier({ ship }: { ship: string }) {
  if (ship === 'fujian') return <Trans context='ship'>Fujian</Trans>
  if (ship === 'wales') return <Trans>HMS Prince of Wales</Trans>
  return <Trans>USS Gerald R. Ford</Trans>
}

function StartPosition({ config, onChange }: { config: MissionConfig; onChange: (config: MissionConfig) => void }) {
  const aircraft = fleet.choose(config.aircraft)
  const flown = tanker.starts(ashore(config.start, aircraft), aircraft)
  const place: Place = tanker.meets(flown) ? 'tanker' : aboard(flown) ? 'ship' : 'field'
  const ships = sailing('free', developing())
  const carriers = decks(aircraft, ships)
  const carrier = deck(aircraft, ships, config.ship)
  const { catapults = 0, runs = [] } = carrier
  const { hook } = airframe(aircraft) // without one it has no use of her catapults or wires
  const lanes = hook ? catapults : runs.length
  const choose = (value: string, ship: string = carrier.key) => {
    const [start, detail] = value.split(':') as [MissionConfig['start'], string | undefined]
    const seeded = seedStart(config, start, aircraft)
    if (carriers.length > 1) seeded.ship = ship // an aircraft with one carrier says nothing for one with a choice
    if (start === 'runway' || start === 'final') seeded.end = detail === '24' ? '24' : '06'
    if (start === 'carrier' && detail) seeded.cat = parseInt(detail, 10)
    onChange(seeded)
  }
  const first: Record<Place, string> = { field: 'runway:06', ship: 'carrier', tanker: 'tanker' } // where each place starts when it is picked: a carrier on the catapult or run saved, or her last
  const move = (value: string) => {
    const [to, ship] = value.split(':') as [Place, string | undefined]
    choose(first[to], ship)
  }
  const recoveries: Choice<string>[] = [
    { value: 'groove', label: <Trans>In the groove</Trans>, icon: CircleDot },
    { value: 'case1', label: <Trans>Case I (day)</Trans>, icon: Sun },
    { value: 'case2', label: <Trans>Case II (weather)</Trans>, icon: CloudRain },
    { value: 'case3', label: <Trans>Case III (night)</Trans>, icon: Moon },
  ]
  const points: Record<Place, Choice<string>[]> = {
    field: [
      { value: 'runway:06', label: <Runway end='6' />, icon: PlaneTakeoff },
      { value: 'runway:24', label: <Runway end='24' />, icon: PlaneTakeoff },
      { value: 'apron', label: <Trans>Parking</Trans>, icon: SquareParking },
      { value: 'final:06', label: <Final end='6' />, icon: PlaneLanding },
      { value: 'final:24', label: <Final end='24' />, icon: PlaneLanding },
      { value: 'air', label: <Trans>In air</Trans>, icon: Plane },
    ],
    ship: [
      ...Array.from({ length: lanes }, (_, k) => k + 1).map((n) => ({ value: `carrier:${n}`, label: hook ? <Catapult number={n} /> : <Run feet={lanes > 1 ? runs[n - 1] : undefined} />, icon: PlaneTakeoff })),
      { value: 'deck', label: <Trans>Parking</Trans>, icon: SquareParking },
      ...(hook ? recoveries : []),
    ],
    tanker: [
      { value: 'tanker', label: <Trans context='tanker start'>Behind</Trans>, icon: Fuel },
      { value: 'closing', label: <Trans context='tanker start'>Closing</Trans>, icon: ChevronsRight },
      { value: 'distant', label: <Trans context='tanker start'>Distant</Trans>, icon: Radar },
    ],
  }
  const places: Choice<string>[] = [
    { value: 'field', label: <Trans>Midway Island</Trans>, icon: MapPin },
    ...(airframe(aircraft).carrier ? carriers.map(({ key }) => ({ value: `ship:${key}`, label: <Carrier ship={key} />, icon: Ship })) : []),
    ...(tanker.joins(aircraft) ? [{ value: 'tanker', label: 'KC-30A', icon: Fuel }] : []),
  ]
  return (
    <div className='space-y-2'>
      <div className='space-y-1'>
        <Label className='text-muted-foreground text-xs font-medium'>
          <Trans context='flight start'>Position</Trans>
        </Label>
        <Picker
          value={place === 'ship' ? `ship:${carrier.key}` : place}
          onChange={move}
          options={places}
        />
        {points[place].length > 0 && <Picker value={point({ ...config, start: flown }, lanes)} onChange={choose} options={points[place]} />}
      </div>

      {(flown === 'apron' || flown === 'deck') && (
        <Segmented
          value={config.cold ? 'cold' : 'ready'}
          onChange={(v) => onChange({ ...config, cold: v === 'cold' })}
          options={[
            { value: 'ready', label: <Trans context='aircraft state'>Ready</Trans> },
            { value: 'cold', label: <Trans>Cold and dark</Trans> },
          ]}
        />
      )}
    </div>
  )
}

// The dispenser programme of the fight a loadout is armed for (#221), which
// decides the split a preset leaves to it and whether chaff is carried at all,
// read as the engine's dispenser_programme reads the fight: single player's
// BVR duel is the radar programme's, a dogfight's its engagement's and free
// flight's heaters or guns by the loadout; a match is its weapons class and, in a
// joust, its start, the class derived from the missiles boolean for an old
// server's match as the world server's Create derives it.
function solo(config: MissionConfig): countermeasures.Programme {
  const rule =
    config.duel === 'bvr'
      ? 'open'
      : config.task === 'joust'
        ? weapons_of(config)
        : missiles_loaded(normalize(config.stores, fleet.choose(config.aircraft)))
          ? 'fox2'
          : 'guns'
  return countermeasures.programme(
    rule,
    config.task === 'joust' && config.duel === 'bvr'
  )
}
function rival(fight: {
  parameters: Record<string, unknown>
  mode: string
}): countermeasures.Programme {
  return countermeasures.programme(
    fleet.ruled(fight.parameters),
    fight.mode === 'joust' && fight.parameters.start === 'bvr'
  )
}

// The loadout presets the editor's ⋯ menu offers, in its order: each a fit of the
// aircraft and its fuel (stores.ts setup), loaded with the fight's own dispenser
// split, and left out where the aircraft has none of that name (stores.ts offers)
// or the fight does not fly it whole.
const PRESET_MENU: { name: keyof typeof FUEL; title: ReactNode }[] = [
  { name: 'gun', title: <Trans>Gun only</Trans> },
  { name: 'fox2', title: 'Fox 2' },
  { name: 'fox3', title: 'Fox 3' },
  { name: 'strike', title: <Trans context='loadout'>Strike</Trans> },
  { name: 'support', title: <Trans context='loadout'>Close air support</Trans> },
  { name: 'ships', title: <Trans context='loadout'>Anti-ship</Trans> },
]

// catalogue is an aircraft's resolved fitment catalogue, null until the flight
// core has loaded.
function catalogue(kind: string): Catalog | null {
  const raw = flight_catalog(kind)
  return raw ? resolve(raw, kind) : null
}

// GRID is how the editor lays out an aircraft's stations, seen from behind as its
// pilot sits and as the picture above starts: its port ones, those in the middle
// and its starboard ones, each from the top down.
// An aircraft not written out is laid out by where its sheet hangs its stores,
// those stations left out that carry none, and one for a targeting pod alone
// where air-to-ground is not open: never by the flight core's catalogue, which is
// not there until the core has loaded.
const GRID: Record<string, number[][]> = { [fleet.STANDARD]: [[1, 2, 3, 4], [5], [9, 8, 7, 6]] }
function grid(kind: string, loadout: Loadout): number[][] {
  if (GRID[kind]) return GRID[kind]
  const { across, stores } = airframe(kind)
  const { stations } = stores
  const arm = (station: number) => across[station - 1] ?? 0
  const all = Object.keys(loadout).map(Number).filter((s) => stations[s - 1]?.fixtures.some((fixture) => fixture.places?.length || fixture.gun || (fixture.sole && available())))
  return [
    all.filter((s) => arm(s) < 0).sort((a, b) => arm(a) - arm(b)),
    all.filter((s) => arm(s) === 0),
    all.filter((s) => arm(s) > 0).sort((a, b) => arm(b) - arm(a) || b - a), // two as far out pair with their opposites, numbered from the other end
  ]
}

// PODS are the pods an F-16 carries beside its intake, a name in every language.
const PODS: Record<string, string> = { sniper: 'AN/AAQ-33 · Sniper' }

// piloted is the config with the player in another aircraft: the bandit's follows
// while the page shows the two the same, and stays once they differ (#362), or
// where the player's has nothing to fight with.
function piloted(config: MissionConfig, aircraft: string): MissionConfig {
  const shown = (kind: string) => fleet.suited(kind, weapons_of(config))
  const follows = fleet.fights(aircraft) && shown(config.opponent) === shown(config.aircraft)
  return { ...config, aircraft, opponent: follows ? aircraft : config.opponent }
}

// Portrait is an aircraft wearing a loadout. A wide one takes the width it is
// given, up to what leaves the rest of its page in view on a short screen.
function Portrait({
  stores,
  aircraft,
  wide,
}: {
  stores: Record<string, StationSlot>
  aircraft: string
  wide?: boolean
}) {
  const [LoadoutPreview] = useState<ComponentType<PreviewProps>>(() => fetched ?? LazyPreview)
  return (
    <div
      className={[
        'mx-auto w-full',
        wide ? 'max-w-[max(340px,(100dvh_-_42rem)*2.9)]' : 'max-w-[340px]',
      ].join(' ')}
    >
      {/* The preview is an enhancement, so a chunk that cannot be fetched
          leaves the page standing without it, exactly as a machine with no
          WebGL 2 already does. The empty box holds the panel's height so
          nothing below it jumps. */}
      <LazyBoundary fallback={<div className='aspect-[29/10] w-full' />}>
        <Suspense fallback={<div className='aspect-[29/10] w-full' />}>
          <LoadoutPreview stores={stores} aircraft={aircraft} />
        </Suspense>
      </LazyBoundary>
    </div>
  )
}

function Armament({
  aircraft,
  choice,
  wide,
  stores,
  fuel,
  chaff,
  fight,
  weapons,
  launch,
  onChange,
  onFuel,
  onChaff,
  onPreset,
}: {
  aircraft: string // whose loadout it is
  choice: ReactNode // the choice of aircraft, under its picture
  wide?: boolean // the picture spans the grid the editor stands in, the rest of it the grid's first column
  stores: Record<string, StationSlot>
  fuel: number
  chaff?: number | null // the dispenser's chaff bundles the pilot set, the rest of its cartridges flares (#233); null or none for the fight's own
  fight: countermeasures.Programme // the programme of the fight the loadout is armed for (#221): the slider shows what the jet loads in it
  weapons: Weapons // the class the loadout is held to (#358): the editor shows and offers no other store
  launch: Launch
  onChange: (stores: Record<string, StationSlot>) => void
  onFuel: (fuel: number) => void
  onChaff: (chaff: number) => void
  onPreset: (stores: Record<string, StationSlot>, fuel: number, chaff: null) => void
}) {
  const { t } = useLingui()
  const [kept, setKept] = useState(() => ({ aircraft, book: catalogue(aircraft) }))
  const book = useMemo(() => (kept.aircraft === aircraft ? kept.book : catalogue(aircraft)), [kept, aircraft])
  useEffect(() => {
    if (book) return
    let gone = false
    void flight_load().then(() => {
      if (!gone) setKept({ aircraft, book: catalogue(aircraft) })
    })
    return () => {
      gone = true
    }
  }, [book, aircraft])
  const { presets, fuel: loads } = setup(aircraft)
  const menu = PRESET_MENU.filter(({ name }) => offers(name, aircraft) && permitted(presets[name], weapons, aircraft, available()))
  const { across, bays, cartridges, stores: rack, units } = airframe(aircraft)
  const internal = tank(aircraft)
  const tanks = rack.stations.some(({ fixtures }) => fixtures.some(({ places }) => places?.some((place) => Object.keys(place).some((store) => CLASS[store] === 'fuel')))) // it can carry fuel outside too
  const loadout = granted(normalize(stores, aircraft), weapons, true, aircraft)
  const positions: Record<number, ReactNode> = {
    1: <Trans>Left wingtip</Trans>,
    2: <Trans>Left wing</Trans>,
    3: <Trans>Left wing</Trans>,
    4: <Trans>Fuselage</Trans>,
    5: <Trans>Centreline</Trans>,
    6: <Trans>Fuselage</Trans>,
    7: <Trans>Right wing</Trans>,
    8: <Trans>Right wing</Trans>,
    9: <Trans>Right wingtip</Trans>,
  }
  // side names a station of an aircraft without its own names by where it hangs
  const side = (station: number): ReactNode => {
    const arm = across[station - 1] ?? 0
    if (bays?.some((bay) => bay.stations.includes(station))) return arm > 0 ? <Trans>Right weapon bay</Trans> : <Trans>Left weapon bay</Trans>
    if (Math.abs(arm) < 0.6) return <Trans>Fuselage</Trans> // metres: a pod beside an intake hangs from no wing
    return arm > 0 ? <Trans>Right wing</Trans> : <Trans>Left wing</Trans>
  }
  const label = (id: string): ReactNode => {
    const pod = podded(id)
    if (pod) return pod
    if (id === 'sling:') return <Trans>Sling hook</Trans>
    if (id.includes(':')) {
      // stores.ts hung: a fixture and the stores it holds, each kind once with its count
      const held = id.slice(id.indexOf(':') + 1).split('@')[0].split('+').filter(Boolean)
      const pod = PODS[id.split(':')[0]]
      if (pod) return pod
      const jammer = JAMMERS[id.split(':')[0]]
      if (jammer) return `${jammer} · ${t`Jammer`}`
      if (id.startsWith('litening:')) return label('litening')
      if (id.startsWith('conformal:')) return <Trans>Conformal fuel tanks</Trans>
      if (held.length === 0) return <Trans>Empty pylon</Trans>
      return [...new Set(held)].map((store, at) => {
        const count = held.filter((other) => other === store).length
        return (
          <Fragment key={store}>
            {at > 0 && ' + '}
            {count > 1 && `${count}× `}
            {label(store)}
          </Fragment>
        )
      })
    }
    // A missile is named as a bomb is, its description its name: AIM-9M ·
    // Sidewinder.
    switch (id) {
      case '9m':
        return 'AIM-9M · Sidewinder'
      case '9m2':
        return '2× AIM-9M · Sidewinder'
      case '9x':
        return 'AIM-9X · Sidewinder'
      case '120c':
        return 'AIM-120C · AMRAAM'
      case '120c2':
        return '2× AIM-120C · AMRAAM'
      case 'r74m2':
        return 'R-74M2 · Archer'
      case 'r77m':
        return 'R-77M · Adder'
      case 'pl10':
        return 'PL-10'
      case 'pl15':
        return 'PL-15'
      case 'yj83k':
        return 'YJ-83K'
      case 'kh58':
        return 'Kh-58UShK · Kilter'
      case 'kh69':
        return 'Kh-69'
      case 'mica-infrared':
        return 'MICA IR'
      case 'mica-radar':
        return 'MICA RF'
      case 'meteor':
        return 'Meteor'
      case 'asraam':
        return 'ASRAAM'
      case 'scalp':
        return 'SCALP'
      case 'agm84d':
        return 'AGM-84D · Harpoon'
      case 'agm88':
        return 'AGM-88 · HARM'
      case 'agm65d':
      case 'agm65e':
      case 'agm65g':
      case 'agm65h':
      case 'agm65l':
        return `${ORDNANCE[id].name} · Maverick`
      case 'suu25':
        return 'SUU-25 · 8× LUU-2'
      case 'belly':
      case 'tank':
      case 'tank-small': {
        // its description a full tank's fuel, in the unit the jet's fuel
        // readouts give it, once the catalogue has loaded
        const fuel = book?.stores.find((entry) => entry.fuel > 0 && entry.name.replace(/\d+$/, '') === id)?.fuel ?? 0
        const held = `${Math.round(fuel / MASS[units.fuel] / 10) * 10}${units.fuel}`
        return fuel ? `${t`Fuel tank`} · ${held}` : t`Fuel tank`
      }
      case 'litening':
        return <Trans>Litening targeting pod</Trans>
      case 'pylon':
        return <Trans>Empty pylon</Trans>
      case 'twin1':
      case 'twin1b':
        return 'AIM-9M · Sidewinder'
      case '120c1':
      case '120c1b':
        return 'AIM-120C · AMRAAM'
      case 'mixed':
      case 'mixedb':
        return 'AIM-9M + AIM-120C · Sidewinder + AMRAAM'
      case 'twin0':
        return <Trans>Empty dual pylon</Trans>
      default: {
        const store = ORDNANCE[id]
        if (store) {
          // as a store is named, GBU-31 · 2000lb GPS: a dot between the name
          // and its description, the weight ungrouped and run into its unit
          const guidance = store.guidance === 'gps' ? t({ message: 'GPS', context: 'bomb guidance' }) : store.guidance === 'laser' ? t({ message: 'laser', context: 'bomb guidance' }) : store.guidance === 'dual' ? t({ message: 'laser and GPS', context: 'bomb guidance' }) : ''
          const rockets = rocketry(id)
          const description = [
            store.retard
              ? t({ message: 'high drag', context: 'bomb tail' })
              : '',
            store.pounds ? `${store.pounds}lb` : '',
            guidance,
            // a pod is known by what it holds, its rockets' calibre in inches
            rockets ? `${t({ message: plural(rockets, { one: '# rocket', other: '# rockets' }), context: 'rocket pod' })} ${ORDNANCE[store.holds!.store].calibre}in` : '',
          ]
            .filter(Boolean)
            .join(' ')
          return `${store.name} · ${description}`
        }
        return <Trans>None</Trans>
      }
    }
  }
  const w = book ? weight(loadout, book) : { hardware: 0, fuel: 0 }
  const gross = book
    ? Math.round(((book.empty + w.hardware + w.fuel) / MASS.lb + fuel) * (MASS.lb / MASS[units.weight]) / 10) * 10
    : 0
  const moment = book
    ? Math.round((Math.abs(asymmetry(loadout, book)) * MOMENT[units.weight].size) / 10) * 10
    : 0
  return (
    <div className={wide ? 'contents' : 'space-y-2.5'}>
      <div className={wide ? 'relative -mb-4 lg:col-span-full' : 'relative'}>
        {menu.length > 0 && (
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button
                type='button'
                variant='ghost'
                size='sm'
                className='absolute end-0 top-0 z-10'
                icon={<MoreHorizontal className='size-4' />}
                aria-label={t`More options`}
              />
            </DropdownMenuTrigger>
            <DropdownMenuContent align='end'>
              {menu.map((preset) => (
                <DropdownMenuItem
                  key={preset.name}
                  onClick={() => onPreset(structuredClone(presets[preset.name]), loads[preset.name], null)}
                >
                  {preset.title}
                </DropdownMenuItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>
        )}
        <Portrait stores={loadout} aircraft={aircraft} wide={wide} />
      </div>

      <div className='space-y-2.5'>
        {choice}

        {(() => {
          const cell = (station: number) => {
            const slot = loadout[String(station)]
            const open = outcomes(station, available(), aircraft).filter((o) => permitted(put(loadout, station, o.slot, aircraft), weapons, aircraft))
            const current = outcome(station, slot, aircraft)
            // a fight of guns alone has no use for a bomb, a targeting pod or an empty pylon: none is offered in one (#358)
            const useless = (id: string) => weapons === 'guns' && ['bombs', 'pods', 'other'].includes(family(id))
            const usable = open.filter((o) => o.id === current || (!o.hidden && !useless(o.id)))
            // the choices by kind, in FAMILIES' order, each kind set off by a
            // rule where the station mixes kinds
            const kinds = FAMILIES.map((f) => ({ f, items: usable.filter((o) => family(o.id) === f) })).filter((k) => k.items.length > 0)
            const mixed = kinds.filter((k) => k.f !== '').length > 1
            const dead = usable.length <= 1
            // The dense pre-merge cell: a label line and the dropdown, no card
            // chrome — nine bordered cells pushed the dialog past its height and
            // scrolled the Fly button away.
            return (
              <div key={station} className='space-y-1'>
                <div className='text-muted-foreground text-xs'>
                  {(aircraft in GRID ? positions[station] : null) ?? side(station)}{' '}
                  <span className='opacity-60'>{station}</span>
                </div>
                {dead ? (
                  <div className='text-muted-foreground/60 py-1 text-xs'>—</div>
                ) : (
                  <Select
                    value={current || 'none'}
                    onValueChange={(v) => {
                      const picked = open.find((o) => (o.id || 'none') === v)
                      if (picked) onChange(put(loadout, station, picked.slot, aircraft))
                    }}
                  >
                    <SelectTrigger size='sm' className='h-7 w-full gap-1 px-1.5 text-xs'>
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {kinds.map((k, i) => (
                        <SelectGroup key={k.f || 'none'}>
                          {mixed && i > 0 && <SelectSeparator />}
                          {k.items.map((o) => (
                            <SelectItem
                              key={o.id || 'none'}
                              value={o.id || 'none'}
                              className='text-xs'
                            >
                              {label(o.id)}
                            </SelectItem>
                          ))}
                        </SelectGroup>
                      ))}
                    </SelectContent>
                  </Select>
                )}
              </div>
            )
          }
          const [left, middle, right] = grid(aircraft, loadout)
          return (
            // each column as wide as its choices' names, and the three never wider than
            // the editor: a name past its share is cut short. The left wing is on the
            // left whichever way the page is read
            <div className='grid grid-cols-[repeat(3,minmax(0,auto))] gap-2'>
              <div className='space-y-1.5 rtl:order-last'>{left.map(cell)}</div>
              {/* the centreline at the foot of the middle column, level with the fuselage stations */}
              <div className='flex flex-col justify-end'>{middle.map(cell)}</div>
              <div className='space-y-1.5 rtl:order-first'>{right.map(cell)}</div>
            </div>
          )
        })()}

        <SliderRow
          label={tanks ? <Trans>Internal fuel</Trans> : <Trans>Fuel</Trans>}
          value={gauged(fuel, aircraft)}
          min={internal.least}
          max={internal.most}
          step={internal.step}
          decimals={0}
          suffix={` ${internal.unit}`}
          tight
          onChange={(value) => onFuel(pounds(value, aircraft))}
        />

        {/* One slider across the dispenser's cartridges (#233): the track left of
            the thumb is chaff, the rest flares, so more of one is less of the
            other. */}
        {cartridges > 0 && (
          <SplitRow
            left={<Trans>Chaff</Trans>}
            right={<Trans>Flares</Trans>}
            value={countermeasures.split(chaff ?? undefined, fight, cartridges).chaff}
            total={cartridges}
            tight
            disabled={fight.chaff.count === 0}
            onChange={onChaff}
          />
        )}

        {book && <Weight aircraft={aircraft} gross={gross} moment={moment} launch={launch} />}
      </div>
    </div>
  )
}

// MOMENT is what an asymmetry is given in beside each unit of weight, and how
// many of it a kilogram a metre out makes.
const MOMENT = { lb: { name: 'ft·lb', size: 7.233 }, kg: { name: 'kg·m', size: 1 } }

// LIMITS are the weights and asymmetries an aircraft's own manual limits, in its
// own units; one whose are not known is warned of none.
const LIMITS: Record<string, { weight: number; asymmetry: (gross: number) => Record<Launch, number> }> = {
  // NATOPS 4.1.7: the most the jet may weigh for a field takeoff or a catapult
  // launch, 51,900 lb for both. NATOPS 4.1.5: a catapult launch allows 6,000
  // ft·lb of asymmetry on a weight board of 36,000 lb or less and 22,000 ft·lb
  // from 37,000 lb, the board being the gross weight rounded up to the next
  // thousand; a field takeoff 22,000 ft·lb, and flight 26,000 ft·lb.
  [fleet.STANDARD]: { weight: 51900, asymmetry: (gross) => ({ catapult: gross > 36000 ? 22000 : 6000, runway: 22000, air: 26000 }) },
}

// Weight is the loadout's gross weight line, in the aircraft's own unit: the weight and its
// asymmetry in brackets, then how far each is past its limit, the asymmetry's
// for how the jet leaves.
export function Weight({
  aircraft = fleet.STANDARD,
  gross,
  moment,
  launch,
}: {
  aircraft?: string
  gross: number
  moment: number // as MOMENT gives it
  launch: Launch
}) {
  // Through the app's formatter, not the browser's: the flight log and the
  // server list group their numbers on the account's locale.
  const { formatNumber } = useFormat()
  const { weight: unit } = airframe(aircraft).units
  const MAXIMUM = LIMITS[aircraft]?.weight ?? Infinity
  const LIMIT = LIMITS[aircraft]?.asymmetry(gross)[launch] ?? Infinity
  const heavy = `${formatNumber(gross - MAXIMUM)} ${unit}`
  const uneven = `${formatNumber(moment - LIMIT)} ${MOMENT[unit].name}`
  return (
    <div className='px-3 text-xs'>
      {/* px-3 matches SliderRow's p-3, so this line's left edge sits under
          the fuel label above it. */}
      <Trans>Gross weight</Trans>{' '}
      <span className='tabular-nums' style={{ fontFamily: 'var(--air-mono)' }}>
        {formatNumber(gross)} {unit}
      </span>
      {/* The asymmetry rides in brackets on the gross-weight line: it is a
          property of the same loadout, and its own line read as a second
          headline for what is really a qualifier. */}
      {moment > 0 && (
        <>
          {' ('}
          {/* Lower case as a mid-sentence qualifier, and a msgid of its own rather than a
              CSS transform of the capitalised one: German capitalises its nouns, so
              Asymmetrie must stay capitalised where English asymmetry does not. */}
          <Trans>asymmetry</Trans>{' '}
          <span
            className='tabular-nums'
            style={{ fontFamily: 'var(--air-mono)' }}
          >
            {formatNumber(moment)} {MOMENT[unit].name}
          </span>
          {')'}
        </>
      )}
      {/* Each figure past its limit ends the line. */}
      {gross > MAXIMUM && (
        <span className='ms-2 inline-flex items-center gap-1 align-bottom text-amber-500'>
          <TriangleAlert className='size-4' />
          <Trans>{heavy} over maximum weight</Trans>
        </span>
      )}
      {moment > LIMIT && (
        <span className='ms-2 inline-flex items-center gap-1 align-bottom text-amber-500'>
          <TriangleAlert className='size-4' />
          <Trans>{uneven} over asymmetry limit</Trans>
        </span>
      )}
    </div>
  )
}

// Armed is the loadout editor for one aircraft's start (#293): each remembers the
// loadout it was last armed with, so the editor first puts that start's in hand
// (arm), keeping the one it held for the start it was armed for. The free
// flight, dogfight and BVR starts each start on their preset. It arms only once
// config/load has answered (settled): before that config is the cache or the
// defaults, and an arm is an edit, which the load lays over the saved config,
// kept loadouts and all.
function Armed({
  aircraft,
  choice,
  wide,
  config,
  settled,
  onChange,
  start,
  fight,
  weapons,
  launch,
}: {
  aircraft: string // the one the jet will be: offered to this page, and allowed in the match
  choice: ReactNode
  wide?: boolean
  config: MissionConfig
  settled: boolean
  onChange: (config: MissionConfig) => void
  start: Start
  fight: countermeasures.Programme
  weapons: Weapons // the class the fight is flown with, which the loadout is held to
  launch: Launch
}) {
  useEffect(() => {
    const next = rearm(config, settled, start, aircraft)
    if (next) onChange(next)
  }, [config, settled, onChange, start, aircraft])
  return (
    <Armament
      aircraft={aircraft}
      choice={choice}
      wide={wide}
      stores={config.stores}
      fuel={Number(config.fuel) || setup(aircraft).full}
      chaff={config.chaff}
      fight={fight}
      weapons={weapons}
      launch={launch}
      onChange={(stores) => onChange({ ...config, stores })}
      onFuel={(fuel) => onChange({ ...config, fuel })}
      onChaff={(chaff) => onChange({ ...config, chaff })}
      onPreset={(stores, fuel, chaff) => onChange({ ...config, stores, fuel, chaff })}
    />
  )
}

// what the menu's foot holds, beside one another: the credits, and the model viewer
const FOOTNOTE =
  'text-muted-foreground hover:text-foreground h-7 gap-1.5 px-2 text-xs'

function CreditsDialog() {
  return (
    <ResponsiveDialog>
      <ResponsiveDialogTrigger asChild>
        <Button
          type='button'
          variant='ghost'
          size='sm'
          className={FOOTNOTE}
        >
          <Info className='size-3.5' />
          <Trans>Credits</Trans>
        </Button>
      </ResponsiveDialogTrigger>
      <ResponsiveDialogContent aria-describedby={undefined}>
        <ResponsiveDialogHeader>
          <ResponsiveDialogTitle>
            <Trans>Credits</Trans>
          </ResponsiveDialogTitle>
        </ResponsiveDialogHeader>
        <div className='text-muted-foreground space-y-3 text-sm'>
          <p className='leading-relaxed'>
            <Trans>
              Midway Atoll map — imagery contains modified{' '}
              <b>Copernicus Sentinel-2</b> data (2026); airfield geometry
              (runway, taxiways, aprons) © <b>OpenStreetMap</b> contributors,
              licensed under <b>ODbL</b>; coastline and reef data from{' '}
              <b>NOAA</b> (public domain).
            </Trans>{' '}
            <a
              className='text-primary hover:underline'
              href='https://dataspace.copernicus.eu/'
              target='_blank'
              rel='noopener noreferrer'
            >
              {/* jsx-text-ok: brand name */}
              Copernicus
            </a>{' '}
            ·{' '}
            <a
              className='text-primary hover:underline'
              href='https://www.openstreetmap.org/copyright'
              target='_blank'
              rel='noopener noreferrer'
            >
              {/* jsx-text-ok: brand name */}
              OpenStreetMap
            </a>{' '}
            ·{' '}
            <a
              className='text-primary hover:underline'
              href='https://coast.noaa.gov/digitalcoast/'
              target='_blank'
              rel='noopener noreferrer'
            >
              {/* jsx-text-ok: brand name */}
              NOAA
            </a>
          </p>
          <p className='leading-relaxed'>
            <Trans>
              Magnetic field from the <b>World Magnetic Model 2025</b> of{' '}
              <b>NOAA NCEI</b> and the <b>British Geological Survey</b> (public
              domain).
            </Trans>{' '}
            <a
              className='text-primary hover:underline'
              href='https://www.ncei.noaa.gov/products/world-magnetic-model'
              target='_blank'
              rel='noopener noreferrer'
            >
              {/* jsx-text-ok: brand name */}
              NOAA NCEI
            </a>{' '}
            <a
              className='text-primary hover:underline'
              href='https://www.ncei.noaa.gov/products/international-geomagnetic-reference-field'
              target='_blank'
              rel='noopener noreferrer'
            >
              {/* jsx-text-ok: names */}
              IGRF-14, IAGA
            </a>
          </p>
          <p className='leading-relaxed'>
            <Trans>
              Sea level from the <b>Earth Gravitational Model 2008</b> of the{' '}
              <b>National Geospatial-Intelligence Agency</b> (a US government
              work), as <b>GeographicLib</b> distributes it. Modified: sampled
              at every whole degree.
            </Trans>{' '}
            <a
              className='text-primary hover:underline'
              href='https://earth-info.nga.mil/'
              target='_blank'
              rel='noopener noreferrer'
            >
              {/* jsx-text-ok: brand name */}
              NGA
            </a>{' '}
            ·{' '}
            <a
              className='text-primary hover:underline'
              href='https://geographiclib.sourceforge.io/C++/doc/geoid.html'
              target='_blank'
              rel='noopener noreferrer'
            >
              {/* jsx-text-ok: brand name */}
              GeographicLib
            </a>
          </p>
          <p className='leading-relaxed'>
            <Trans>
              Moon from the <b>CGI Moon Kit</b> by{' '}
              <b>NASA’s Scientific Visualization Studio</b>, built from the{' '}
              <b>Lunar Reconnaissance Orbiter</b> camera mosaic (public
              domain); positions from <b>JPL Horizons</b>. Modified: rendered as
              the near side seen from Midway at the game’s day and night times.
            </Trans>{' '}
            <a
              className='text-primary hover:underline'
              href='https://svs.gsfc.nasa.gov/4720'
              target='_blank'
              rel='noopener noreferrer'
            >
              {/* jsx-text-ok: brand name */}
              NASA SVS
            </a>{' '}
            ·{' '}
            <a
              className='text-primary hover:underline'
              href='https://ssd.jpl.nasa.gov/horizons/'
              target='_blank'
              rel='noopener noreferrer'
            >
              {/* jsx-text-ok: brand name */}
              JPL Horizons
            </a>
          </p>
          <p className='leading-relaxed'>
            <Trans>
              Haze from NASA’s <b>MERRA-2</b> aerosol reanalysis by the{' '}
              <b>Global Modeling and Assimilation Office</b> (public domain):
              each month’s mean over 2015-2024.
            </Trans>{' '}
            <a
              className='text-primary hover:underline'
              href='https://gmao.gsfc.nasa.gov/gmao-products/merra-2/'
              target='_blank'
              rel='noopener noreferrer'
            >
              {/* jsx-text-ok: brand name */}
              NASA GMAO
            </a>
          </p>
          <p className='leading-relaxed'>
            <Trans>
              Cockpit display font <b>“Hornet Display”</b> by{' '}
              <b>Mørkvitnir</b>, © 2022, licensed under <b>MIT</b>.
            </Trans>{' '}
            <a
              className='text-primary hover:underline'
              href='https://github.com/0x408/hornet-display'
              target='_blank'
              rel='noopener noreferrer'
            >
              {/* jsx-text-ok: brand name */}
              GitHub
            </a>{' '}
            ·{' '}
            <a
              className='text-primary hover:underline'
              href='https://opensource.org/license/mit'
              target='_blank'
              rel='noopener noreferrer'
            >
              {/* jsx-text-ok: licence name */}
              MIT
            </a>
          </p>
          <p className='leading-relaxed'>
            <Trans>
              Cockpit display font <b>“Noto Sans CJK SC”</b> by{' '}
              <b>Adobe</b>, © 2014-2021, licensed under{' '}
              <b>SIL OFL 1.1</b>.
            </Trans>{' '}
            <a
              className='text-primary hover:underline'
              href='https://github.com/notofonts/noto-cjk'
              target='_blank'
              rel='noopener noreferrer'
            >
              {/* jsx-text-ok: brand name */}
              GitHub
            </a>{' '}
            ·{' '}
            <a
              className='text-primary hover:underline'
              href='https://openfontlicense.org'
              target='_blank'
              rel='noopener noreferrer'
            >
              {/* jsx-text-ok: licence name */}
              SIL OFL 1.1
            </a>
          </p>
          <p className='leading-relaxed'>
            <Trans>
              Helicopter tail rotor figures from{' '}
              <b>heli-archive Bazzani - Sementina/Switzerland</b>, for
              non-commercial use.
            </Trans>{' '}
            <a
              className='text-primary hover:underline'
              href='https://www.heli-archive.ch/'
              target='_blank'
              rel='noopener noreferrer'
            >
              {/* jsx-text-ok: brand name */}
              heli-archive.ch
            </a>
          </p>
          <p className='leading-relaxed'>
            <Trans>
              Rendering by <b>three.js</b> (MIT licence).
            </Trans>{' '}
            <a
              className='text-primary hover:underline'
              href='https://threejs.org/'
              target='_blank'
              rel='noopener noreferrer'
            >
              {/* jsx-text-ok: brand name */}
              three.js
            </a>
          </p>
        </div>
      </ResponsiveDialogContent>
    </ResponsiveDialog>
  )
}

// A touch screen, where focusing a text field raises the keyboard over the
// match list uninvited. Asking what the device IS NOT, rather than what it is:
// a headless browser reports neither hover nor a fine pointer, so a positive
// test disables the focus in every probe that would otherwise check it.
const TOUCH = '(pointer: coarse)'

function LobbyChat({ server, callsign }: { server: string; callsign: string }) {
  const { t } = useLingui()
  const identity = useIdentityName()
  const [lounge, setLounge] = useState<WorldChatLine[]>([])
  const [failure, setFailure] = useState<unknown>(null) // the last send's, null once one goes
  const [up, setUp] = useState(true)
  // A send is out: Send and Enter wait for it, so one line cannot go twice.
  // The ref answers at once, the state redraws the button.
  const flight = useRef(false)
  const [sending, setSending] = useState(false)
  const watch = useRef<LobbyWatch | null>(null)
  const lineRef = useRef<HTMLInputElement>(null)
  const boxRef = useRef<HTMLDivElement>(null)
  // Whether the reader is parked on the newest line. Recorded when they SCROLL,
  // never when a line lands: appending to a box that is already at the bottom
  // moves the bottom away from an unchanged scrollTop and fires no scroll
  // event, so the same measurement taken from the effect reads as "scrolled up"
  // on any burst longer than the slack.
  const stuck = useRef(true)
  const address = normalize_server(server || default_server())
  const name = (callsign || identity || t`pilot`).slice(0, 32)

  // The server page's one text control, and typing is what most people came
  // back for: put the caret in it when the page opens. Not on a touch screen,
  // where focusing raises the keyboard over the match list uninvited.
  useEffect(() => {
    if (!matchMedia(TOUCH).matches) lineRef.current?.focus()
  }, [])

  // The room is read through the poll the match list beside it shares: one
  // read of the server a poll for the whole page.
  useEffect(() => {
    setLounge([])
    stuck.current = true // a different server is a different room: start at its newest line
    const handle = lobby_watch(address, 'air', undefined, (view) => {
      setUp(!view.failure)
      setLounge(view.lines)
    })
    watch.current = handle
    return () => {
      handle.stop()
      if (watch.current === handle) watch.current = null
    }
  }, [address])

  useEffect(() => {
    if (!stuck.current) return // reading back through the room: a new line must not drag the view off it
    const box = boxRef.current
    box?.scrollTo({ top: box.scrollHeight })
  }, [lounge])

  // One line goes once, and the box is cleared only once the server has it,
  // so a send that failed leaves it to send again (net.ts lobby_say).
  const say = () =>
    lobby_say(flight, {
      read: () => lineRef.current?.value ?? '',
      clear: () => {
        if (lineRef.current) lineRef.current.value = ''
      },
      send: (words) => world_say(address, name, words),
      sending: setSending,
      // Pinned once the line is actually in the room: saying something is
      // asking to be shown it, but a send that failed must not drag the reader
      // off what they had scrolled back to.
      sent: async () => {
        stuck.current = true
        setFailure(null)
        await watch.current?.refresh()
      },
      failed: (e) => {
        setUp(false)
        setFailure(e)
      },
    })

  return (
    <div className='flex h-full flex-col'>
      <div className='text-muted-foreground mb-2 text-xs font-semibold'>
        <Trans>Chat</Trans>
      </div>
      <div
        ref={boxRef}
        // A row's worth of slack, deliberately: 24px is a full line at text-sm,
        // so a reader within one line of the newest still counts as parked on
        // it, and scrollTop lands fractional at some zoom levels.
        onScroll={(e) => {
          const box = e.currentTarget
          stuck.current =
            box.scrollHeight - box.scrollTop - box.clientHeight < 24
        }}
        className='border-border bg-card flex-1 space-y-0.5 overflow-y-auto rounded-lg border p-2.5 text-sm'
      >
        {lounge.length === 0 && (
          <div className='text-muted-foreground text-xs'>
            {up ? (
              <Trans>Nothing yet — say hello.</Trans>
            ) : (
              <Trans>No world server.</Trans>
            )}
          </div>
        )}
        {lounge.map((line) =>
          line.event === 'made' ? (
            <div
              key={line.sequence}
              className='text-muted-foreground text-xs italic'
            >
              <Trans>
                {line.name} created “{line.label}”
              </Trans>
            </div>
          ) : (
            <div key={line.sequence} className='break-words'>
              <span className='text-muted-foreground font-medium'>
                {line.name}:{' '}
              </span>
              {line.text}
            </div>
          )
        )}
      </div>
      {failure !== null && (
        <div className='text-destructive mt-1 text-xs'>
          <LobbyFailure
            error={failure}
            fallback={<Trans>Could not send the message</Trans>}
          />
        </div>
      )}
      <div className='border-input bg-card focus-within:ring-ring mt-2 flex items-center gap-1 rounded-lg border p-1 focus-within:ring-1'>
        {/* The wordless placeholder: it marks the box as somewhere to write
            whether or not there is anything in it, and needs no translation. */}
        <MessageSquare
          className='text-muted-foreground ml-2 size-4 shrink-0'
          aria-hidden='true'
        />
        <label className='min-w-0 flex-1'>
          <span className='sr-only'>
            <Trans>Message</Trans>
          </span>
          <Input
            ref={lineRef}
            maxLength={200}
            className='border-0 bg-transparent shadow-none focus-visible:ring-0'
            onKeyDown={(e) => {
              if (e.key === 'Enter') void say()
            }}
          />
        </label>
        <Button
          type='button'
          size='sm'
          loading={sending}
          icon={<Send className='size-4' />}
          onClick={() => void say()}
        >
          <Trans>Send</Trans>
        </Button>
      </div>
    </div>
  )
}

// Mounted only while the join dialog is open. useServers polls the public
// listing every 30 seconds and cannot sit above an `if (!open) return null` —
// hooks run either way, so the old shape polled from the moment the front page
// loaded, for a dialog most sessions never open.
// bookmarked reads the server a bookmarked URL names (?server=...), so the
// address bar written on entering a server reopens the app on that server.
function bookmarked(search: string): string {
  return (new URLSearchParams(search).get('server') || '').trim()
}

function ServerFlow({
  onClose,
  config,
  settled,
  set,
  onChange,
  onJoin,
}: {
  onClose: () => void
  config: MissionConfig
  settled: boolean // config/load has answered: until then config is the cache, perhaps another account's or the defaults
  set: <K extends keyof MissionConfig>(key: K, value: MissionConfig[K]) => void
  onChange: (config: MissionConfig) => void
  onJoin: (join: Join) => void
}) {
  // A server named in the URL is entered straight away, no list - and read
  // HERE, at each opening of the dialog, not once when the menu mounted: the
  // menu stays mounted across leaving a server, so a snapshot taken at its
  // mount kept naming a server the player had since left, and reopening the
  // dialog walked straight back into it instead of offering the list.
  const initial = bookmarked(window.location.search)
  const aircraft = fleet.choose(config.aircraft)
  const [entered, setEntered] = useState(!!initial)
  // A server entered before config/load answered - a bookmark, as the page
  // opens - is shown at once and written to the config once it has: written
  // to the cache before then, its edit carried a freshly minted pilot secret
  // and a recent-servers list of one over the account's own (#96).
  const [held, setHeld] = useState(initial)
  const here = held || config.world
  const [address, setAddress] = useState(config.world || '')
  // The address bar follows the entered server so the page can be bookmarked:
  // ?server=<address> while on a server, gone again on leaving. Through the
  // router, not history directly - inside the menu shell's sandboxed iframe a
  // bare pushState changes nothing the user can see, and the router's calls
  // are relayed to the top window.
  const navigate = useNavigate()
  const bar = (server: string | null) =>
    void navigate({
      to: '/',
      replace: true,
      search: (prev: Record<string, unknown>) => {
        const { server: _was, ...rest } = prev
        return server ? { ...rest, server } : rest
      },
    })
  const { servers, version } = useServers()
  const { t } = useLingui()
  const [world, setWorld] = useState('')
  const lobby = normalize_server(here || default_server())
  // The heading is the server's name from the page's one shared poll, as the
  // match list and the chat read it: a failed poll keeps the name it had, and
  // a later one fills it in.
  useEffect(() => {
    if (!entered) return
    setWorld('')
    const handle = lobby_watch(lobby, 'air', undefined, (view) => {
      if (view.status) setWorld(view.status.name)
    })
    return () => handle.stop()
  }, [entered, lobby])

  // The token this server sees (#102): derived from the account's secret and
  // the server's address, so no server holds one another server takes. Worked
  // out in an effect, not in render (SubtleCrypto answers asynchronously), and
  // only from the secret as loaded; until then no token rides the poll.
  const [token, setToken] = useState<{ key: string; value?: string } | null>(null)
  const secret = pilot_secret(settled, config)
  const key = secret + '\n' + lobby
  useEffect(() => {
    if (!secret) return
    let live = true
    void pilot_token(secret, lobby).then((value) => {
      if (live) setToken({ key, value })
    })
    return () => {
      live = false
    }
  }, [secret, lobby, key])
  // A match is entered only once it is known (#568): undefined while the load,
  // the secret entering mints or the digest is still out, null where none can
  // be had (no SubtleCrypto, or no secret to work it from), else the token.
  const pilot = pilot_known(settled, secret, held, token, key)
  const recents = String(config.servers ?? '')
    .split('\n')
    .filter(Boolean)
  const enter = (server: string) => {
    const chosen = server.trim() || default_server()
    // The secret is minted here, in the handler, never during render; and
    // from the config as loaded, so an account's own secret and list stand:
    // until it has, the entry is held (net.ts lobby_hold).
    const entry = lobby_hold(settled, config, chosen)
    if (entry.config) onChange(entry.config)
    else setHeld(entry.held)
    setEntered(true)
    bar(chosen)
  }
  useEffect(() => {
    const entry = lobby_hold(settled, config, held)
    if (!entry.config) return
    onChange(entry.config)
    setHeld(entry.held)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once the load has answered, with the config it answered
  }, [settled, held])
  // A server joined once - a test instance, a friend's machine that has gone
  // away, an address typed wrong - would otherwise sit in the list for good,
  // and the list is the first thing read when choosing where to fly.
  const forget = (server: string) => {
    onChange({
      ...config,
      servers: recents.filter((r) => r !== server).join('\n'),
    })
  }
  const leave = () => {
    if (pilot) void world_withdraw(lobby, pilot)
    setEntered(false)
    bar(null)
    onClose()
  }
  if (!entered) {
    const matched = (r: string) =>
      (servers ?? []).find(
        (s) => normalize_server(s.address) === normalize_server(r)
      )
    const publics = (servers ?? []).filter(
      (s) =>
        !recents.some(
          (r) => normalize_server(r) === normalize_server(s.address)
        )
    )
    return (
      <MenuDialog open onClose={onClose} title={<Trans>Join server</Trans>}>
        <div className='space-y-4'>
          {/* One plain list: the servers joined before, each with its remove
              button, then the public ones, every row the same width. */}
          <div className='grid grid-cols-[minmax(0,1fr)_auto] items-center gap-y-2'>
            {recents.map((r) => {
              const s = matched(r)
              return (
                <Fragment key={r}>
                  {s ? (
                    <ServerRow
                      server={s}
                      version={version}
                      onPick={(a) => enter(a)}
                    />
                  ) : (
                    <Row onClick={() => enter(r)}>{r}</Row>
                  )}
                  {/* Beside the row, not inside it: the row is itself a
                      button, and a button cannot hold another. */}
                  <Button
                    type='button'
                    variant='ghost'
                    size='icon'
                    className='ms-1'
                    aria-label={t`Remove ${r}`}
                    onClick={() => forget(r)}
                  >
                    <X className='size-4' />
                  </Button>
                </Fragment>
              )
            })}
            <ServerList
              servers={publics}
              version={version}
              onPick={(a) => enter(a)}
            />
            {/* null until the first answer lands: without a sign of its own the
                address below alone read as "there are no public servers". */}
            {servers === null && (
              <Loader2
                className='text-muted-foreground col-start-1 mx-3 my-2 size-4 animate-spin'
                aria-busy='true'
              />
            )}
          </div>
          <div className='space-y-1'>
            <Label
              htmlFor='server-address'
              className='text-muted-foreground text-xs font-medium'
            >
              <Trans>Connect to private server</Trans>
            </Label>
            <div className='flex items-center gap-2'>
              <Input
                id='server-address'
                value={address}
                placeholder={default_server()}
                onChange={(e) => setAddress(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && enter(address)}
              />
              <Button variant='outline' onClick={() => enter(address)}>
                <LogIn className='size-4' />
                <Trans>Connect</Trans>
              </Button>
            </div>
          </div>
        </div>
      </MenuDialog>
    )
  }
  return (
    <div className='bg-background fixed inset-0 z-50 flex flex-col p-6'>
      <div className='mx-auto flex min-h-0 w-full max-w-5xl flex-1 flex-col gap-6 lg:flex-row'>
        <div className='flex min-h-0 min-w-0 flex-1 flex-col'>
          <div className='mb-4 flex items-center justify-between'>
            <Tooltip>
              <TooltipTrigger asChild>
                <h2 className='text-2xl font-semibold tracking-tight'>
                  {world || <Trans>Matches</Trans>}
                </h2>
              </TooltipTrigger>
              <TooltipContent className='font-mono'>{here}</TooltipContent>
            </Tooltip>
          </div>
          <Multiplayer
            rules={config.rules}
            onRules={(rules) => set('rules', rules)}
            stores={config.stores}
            fuel={Number(config.fuel) || setup(aircraft).full}
            chaff={config.chaff}
            /* The same editor the mission panel uses, so a match is armed and
               fuelled exactly as single player is (2026-09-15). Every join
               carries it — the creator's as much as anyone else's — and the
               match's weapons class holds it here and at the server. Every
               spawn is airborne on the merge ring, so its jet is judged in
               flight. */
            aircraft={aircraft}
            loadout={(fight, wide) => (
              <Armed
                wide={wide}
                aircraft={fleet.asked(aircraft, fight.parameters)}
                choice={
                  <AircraftChoice
                    label={<Trans>Aircraft</Trans>}
                    value={config.aircraft}
                    onChange={(v) => onChange(piloted(config, v))}
                    offered={fleet.allowed(fight.parameters)}
                  />
                }
                config={config}
                settled={settled}
                onChange={onChange}
                start={fight_of(fight)}
                fight={rival(fight)}
                weapons={fleet.ruled(fight.parameters)}
                launch='air'
              />
            )}
            /* The recordings question rides the dialog every join passes
               through, and the page a match is created on, until it is
               answered, as single player's Fly asks it (#106). */
            sharing={
              <SharingSwitch
                sharing={config.sharing}
                settled={settled}
                onChange={(v) => set('sharing', v)}
              />
            }
            onFly={() => {
              // as the fly page's Fly: answered only once the saved config has
              // loaded, when its switch can have shown
              const flown = settled ? answered(config) : config
              if (flown !== config) onChange(flown)
            }}
            hideServer
            pilot={pilot}
            server={here}
            callsign={config.callsign}
            registration={registered(config.registration)}
            onServer={(v) => set('world', v)}
            onCallsign={(v) => set('callsign', v)}
            onJoin={onJoin}
            onLeave={leave}
          />
        </div>
        <div className='flex min-h-0 w-full flex-col max-lg:h-96 lg:w-80'>
          <LobbyChat server={here} callsign={config.callsign} />
        </div>
      </div>
    </div>
  )
}

// Whether the developers may read this player's flight recordings: beside the
// fly page's Fly button and on a match's loadout page until the player has
// set it, and from then on only in the general settings. Unset reads as
// allowed. Judged once per opening, as each page and dialog mounts its content
// afresh, so the switch stays put while it is flipped, and only once the saved
// config has loaded (settled): until then the config is this device's cache
// or the defaults, which read unset whatever the player saved, and a page
// opened at its address, or reloaded, opens before the load answers.
function SharingSwitch({
  sharing,
  settled,
  onChange,
}: {
  sharing: boolean | undefined
  settled: boolean
  onChange: (value: boolean) => void
}) {
  const [unset, setUnset] = useState<boolean | null>(() =>
    settled ? sharing === undefined : null
  )
  if (unset === null && settled) setUnset(sharing === undefined)
  if (!unset) return null
  return (
    <div className='flex min-w-0 items-center gap-3'>
      <Switch
        id='mission-sharing'
        checked={sharing !== false}
        onCheckedChange={onChange}
      />
      <Label
        htmlFor='mission-sharing'
        className='text-card-foreground cursor-pointer text-sm leading-5 font-medium'
      >
        <Trans>
          Allow developers to read your flight recordings to improve the game
        </Trans>
      </Label>
    </div>
  )
}

function MissionPanel({
  config,
  settled,
  set,
  setCheat,
  onChange,
}: {
  config: MissionConfig
  settled: boolean // config/load has answered (Armed)
  set: <K extends keyof MissionConfig>(key: K, value: MissionConfig[K]) => void
  setCheat: (name: string, value: boolean) => void
  onChange: (config: MissionConfig) => void
}) {
  // An engagement of guns alone is flown by aircraft that have one, on either
  // side, as a match of guns alone is.
  const weapons = weapons_of(config)
  const offered = fleet.offered().filter((a) => weapons !== 'guns' || fleet.armed(a.kind))
  const planned = fleet.planned().filter((a) => weapons !== 'guns' || a.gun)

  const opponent = fleet.rival(config.opponent, weapons)
  const free = config.task === 'free'

  // The player's own aircraft and its loadout on the left, the wider column;
  // where the flight starts, or the bandit, and the conditions on the right.
  // Alone in free flight, the player's aircraft is pictured across both.
  return (
    <div className='grid grid-cols-1 gap-y-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)] lg:gap-x-10'>
      <section className={free ? 'contents' : undefined}>
        <Armed
          wide={free}
          aircraft={fleet.suited(config.aircraft, weapons)}
          choice={
            <AircraftChoice
              label={<Trans>Aircraft</Trans>}
              value={config.aircraft}
              onChange={(v) => onChange(piloted(config, v))}
              offered={offered}
              planned={planned}
            />
          }
          config={config}
          settled={settled}
          onChange={onChange}
          start={start_of(config)}
          fight={solo(config)}
          weapons={weapons}
          launch={launch_of({ ...config, start: ashore(config.start, fleet.choose(config.aircraft)) })}
        />
      </section>

      <div className='space-y-4'>
        <section>
          <div className='space-y-3'>
            {config.task === 'joust' && (
              <div className='space-y-2.5'>
                {/* the bandit beside the player's own, in what the engine arms it with (engine.ts bandit_fit) */}
                <Portrait stores={bots(weapons, opponent)} aircraft={opponent} />
                <AircraftChoice
                  label={<Trans>Bandit aircraft</Trans>}
                  value={config.opponent}
                  onChange={(v) => set('opponent', v)}
                  offered={offered.filter((a) => fleet.fights(a.kind))}
                  planned={planned.filter((a) => a.gun)}
                />
                <div className='space-y-1'>
                  <Label className='text-muted-foreground text-xs font-medium'>
                    <Trans>Bandit skill</Trans>
                  </Label>
                  <Picker
                    value={
                      String(config.bandit || 'intermediate') as
                        'novice' | 'intermediate' | 'expert' | 'superhuman'
                    }
                    onChange={(v) => set('bandit', v)}
                    options={[
                      {
                        value: 'novice',
                        label: <Trans>Novice</Trans>,
                        icon: SignalLow,
                      },
                      {
                        value: 'intermediate',
                        label: <Trans>Intermediate</Trans>,
                        icon: SignalMedium,
                      },
                      {
                        value: 'expert',
                        label: <Trans>Expert</Trans>,
                        icon: SignalHigh,
                      },
                      {
                        value: 'superhuman',
                        label: (
                          <Trans>Superhuman, no human factor limitations</Trans>
                        ),
                        chosen: <Trans>Superhuman</Trans>,
                        icon: Signal,
                      },
                    ]}
                  />
                </div>
                <Engagement
                  value={config.duel}
                  onChange={(v) => set('duel', v)}
                  joust
                />
              </div>
            )}

            {free && (
              <StartPosition config={config} onChange={onChange} />
            )}
          </div>
        </section>

        <section>
          <Conditions
            tod={config.tod}
            onTod={(v) => set('tod', v)}
            clouds={config.clouds}
            onClouds={(v) => set('clouds', v)}
          />
        </section>

        <Cheats
          cheats={config.cheats ?? {}}
          onChange={setCheat}
          alone={config.task === 'free'}
        />
      </div>
    </div>
  )
}

export function MissionSetup({
  config,
  settled,
  onChange,
  tab,
  onTabChange,
  page,
  onPage,
  onBack,
  onStart,
  onJoin,
}: {
  config: MissionConfig
  settled: boolean // config/load has answered (useMissionConfig's third value)
  onChange: (config: MissionConfig) => void
  tab: string
  onTabChange: (tab: string) => void
  page: MissionConfig['task'] | null // the fly page showing, for its address's task (/free, /joust)
  onPage: (task: MissionConfig['task']) => void // go to a task's fly page
  onBack: () => void // leave it for the menu
  onStart: () => void
  onJoin: (join: Join) => void
}) {
  // The fly page's task is its address's: a reload or a bookmark of /joust
  // shows the joust whatever was saved last, and a change there, or Fly,
  // saves it.
  const current =
    page && config.task !== page ? { ...config, task: page } : config
  const set = <K extends keyof MissionConfig>(
    key: K,
    value: MissionConfig[K]
  ) => onChange({ ...current, [key]: value })

  const cheats = useRef<Record<string, boolean>>({})
  cheats.current = { ...((config.cheats as Record<string, boolean>) ?? {}) }
  const setCheat = (name: string, value: boolean) => {
    cheats.current = { ...cheats.current, [name]: value }
    set('cheats', cheats.current)
  }

  // A bookmarked server (?server=...) opens straight onto that server's page.
  const [dialog, setDialog] = useState<string | null>(
    bookmarked(window.location.search) ? 'server' : null
  )
  // A task's tile opens that task's fly page, saved as the player's task only
  // when it changes.
  const begin = (task: MissionConfig['task']) => {
    if (config.task !== task) set('task', task)
    onPage(task)
  }
  const { t } = useLingui()
  const [verdict] = useState(() => diagnose())
  const [strained] = useShellStorage('air.performance', 0)
  const [dismissed, setDismissed] = useShellStorage('air.graphics', '')
  const alert = verdict ?? (strained ? 'performance' : null)
  const close = () => setDialog(null)

  return (
    <div className='bg-background fixed inset-0 z-50 overflow-x-hidden overflow-y-auto'>
      <div className='flex min-h-full items-center justify-center p-6'>
        <div className='relative z-10 w-full max-w-lg space-y-6'>
          <div className='flex items-center gap-2.5'>
            <svg
              viewBox='0 0 24 24'
              aria-hidden='true'
              className='text-primary size-6 shrink-0'
              fill='none'
              stroke='currentColor'
              strokeWidth={2}
              strokeLinecap='round'
              strokeLinejoin='round'
            >
              <path d='M17.8 19.2 16 11l3.5-3.5C21 6 21.5 4 21 3c-1-.5-3 0-4.5 1.5L13 8 4.8 6.2c-.5-.1-.9.1-1.1.5l-.3.5c-.2.5-.1 1 .3 1.3L9 12l-2 3H4l-1 1 3 2 2 3 1-1v-3l3-2 3.5 5.3c.3.4.8.5 1.3.3l.5-.2c.4-.3.6-.7.5-1.2z' />
            </svg>
            <h1 className='text-2xl font-bold tracking-tight'>
              {/* jsx-text-ok: app name */}Air
            </h1>
          </div>

          {alert && dismissed !== alert && (
            <div className='flex items-start gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-sm text-amber-600'>
              <TriangleAlert className='mt-0.5 size-4 shrink-0' />
              <div className='flex-1'>
                {alert === 'webgl2' ? (
                  <Trans>
                    This browser does not support WebGL 2, so the game cannot
                    run — try a different browser.
                  </Trans>
                ) : alert === 'software' ? (
                  <Trans>
                    Hardware graphics acceleration is off — check browser
                    settings or graphics drivers.
                  </Trans>
                ) : (
                  <Trans>This machine may be too slow for smooth flight.</Trans>
                )}
              </div>
              <Button
                type='button'
                variant='ghost'
                size='icon'
                className='size-6 shrink-0'
                aria-label={t`Dismiss`}
                onClick={() => setDismissed(alert)}
              >
                <X className='size-4' />
              </Button>
            </div>
          )}

          {/* Every flight starts at its task's tile, through the fly page: the
              menu never launches one unseen. */}
          <div className='grid grid-cols-2 gap-3'>
            <Tile
              icon={Plane}
              title={<Trans>Free flight</Trans>}
              onOpen={() => begin('free')}
            />
            <Tile
              icon={Crosshair}
              title={<Trans>Joust against bot</Trans>}
              onOpen={() => begin('joust')}
            />
            <Tile
              icon={Users}
              title={<Trans>Join server</Trans>}
              onOpen={() => setDialog('server')}
            />
            <Link to='/log' search={(prev) => prev} className={TILE}>
              <TileFace icon={History} title={<Trans>Flight log</Trans>} />
            </Link>
            <Tile
              icon={Settings}
              title={<Trans>Settings</Trans>}
              onOpen={() => setDialog('settings')}
            />
            <Tile
              icon={MessageSquare}
              title={<Trans>Feedback</Trans>}
              onOpen={() => setDialog('feedback')}
            />
          </div>

          <div className='text-muted-foreground border-border flex items-center justify-center gap-2 border-t pt-4 text-xs'>
            <CreditsDialog />
            {config.developer && (
              <Button asChild variant='ghost' size='sm' className={FOOTNOTE}>
                <Link to='/models' search={(prev) => prev}>
                  <Box className='size-3.5' />
                  <Trans>Model viewer</Trans>
                </Link>
              </Button>
            )}
          </div>
        </div>
      </div>

      <MenuPage
        open={!!page}
        onClose={onBack}
        title={
          page === 'joust' ? (
            <Trans>Joust against bot</Trans>
          ) : (
            <Trans>Free flight</Trans>
          )
        }
        footer={
          <div className='flex items-center gap-4'>
            <SharingSwitch
              sharing={config.sharing}
              settled={settled}
              onChange={(v) => set('sharing', v)}
            />
            <Button
              className='ms-auto min-w-36 shrink-0 gap-2 font-semibold shadow-sm'
              onClick={() => {
                // Flying with the switch shown answers it as shown: allowed
                // unless turned off. Saved, so it shows on the first flight
                // only. Before the saved config has loaded no switch shows,
                // and Fly answers nothing.
                const flown = settled ? answered(current) : current
                if (flown !== config) onChange(flown)
                onStart()
              }}
            >
              <Play className='size-4 fill-current' />
              <Trans>Fly</Trans>
            </Button>
          </div>
        }
      >
        <MissionPanel
          config={current}
          settled={settled}
          set={set}
          setCheat={setCheat}
          onChange={onChange}
        />
      </MenuPage>

      <FeedbackDialog open={dialog === 'feedback'} onClose={close} />

      <SettingsDialog
        open={dialog === 'settings'}
        onClose={close}
        config={config}
        onChange={onChange}
        tab={tab}
        onTabChange={onTabChange}
      />

      {dialog === 'server' && (
        <ServerFlow
          onClose={close}
          config={config}
          settled={settled}
          set={set}
          onChange={onChange}
          onJoin={onJoin}
        />
      )}
    </div>
  )
}
