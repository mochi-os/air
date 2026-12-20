// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import {
  lazy,
  Suspense,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import { Link, useNavigate } from '@tanstack/react-router'
import { Trans, useLingui } from '@lingui/react/macro'
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
  cn,
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
  LazyBoundary,
  useFormat,
  useShellStorage,
} from '@mochi/web'
import { Button } from '@mochi/web/components/ui/button'
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from '@mochi/web/components/ui/card'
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
  SelectLabel,
  SelectSeparator,
  SelectTrigger,
  SelectValue,
} from '@mochi/web/components/ui/select'
import { Switch } from '@mochi/web/components/ui/switch'
import { Tabs, TabsList, TabsTrigger } from '@mochi/web/components/ui/tabs'
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from '@mochi/web/components/ui/tooltip'
import {
  ChevronRight,
  CircleDot,
  CloudRain,
  Compass,
  Crosshair,
  History,
  Info,
  LogIn,
  MessageSquare,
  Moon,
  MoreHorizontal,
  MapPin,
  Plane,
  PlaneLanding,
  PlaneTakeoff,
  Play,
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
  family,
  FAMILIES,
  FUEL,
  missiles_loaded,
  normalize,
  ORDNANCE,
  outcome,
  outcomes,
  PRESETS,
  weight,
  resolve,
  type Catalog,
} from '../game/stores'
import { available } from '../game/ground'
import { useServers } from '../hooks/use-servers'
import { type MissionConfig, type Start, type StationSlot, answered, fight_of, rearm, seedStart, start_of } from '../lib/config'
import { useIdentityName } from '../lib/config-store'
import { diagnose } from '../lib/graphics'
import { LobbyFailure, Multiplayer } from './Multiplayer'
import { ServerList, ServerRow } from './ServerList'
import { SettingsDialog } from './SettingsDialog'
import { CLOUD_ICONS, START_ICONS, TOD_ICONS } from './menu-icons'
import { SliderRow, SplitRow, SwitchRow, MenuDialog } from './menu-parts'
import { FeedbackDialog } from './Feedback'

const LoadoutPreview = lazy(() =>
  import('./LoadoutPreview').then((m) => ({ default: m.LoadoutPreview }))
)

// Both controls take an optional icon per option. The Select trigger and the
// item row are already laid out as an icon-and-text flex pair upstream, so the
// icon travels into the closed control along with the selection, and a list of
// five near-identical words reads as a picture instead.
interface Choice<T extends string> {
  value: T
  label: ReactNode
  icon?: LucideIcon
}

function Segmented<T extends string>({
  value,
  onChange,
  options,
}: {
  value: T
  onChange: (value: T) => void
  options: Choice<T>[]
}) {
  return (
    <Tabs
      variant='segmented'
      value={value}
      onValueChange={(v) => onChange(v as T)}
      className='w-full'
    >
      <TabsList className='flex w-full'>
        {options.map(({ value: v, label, icon: Icon }) => (
          <TabsTrigger
            key={v}
            value={v}
            className='data-[state=active]:bg-primary data-[state=active]:text-primary-foreground flex-1 text-xs font-semibold'
          >
            {Icon && <Icon className='size-3.5' />}
            {label}
          </TabsTrigger>
        ))}
      </TabsList>
    </Tabs>
  )
}

// The front page's buttons: compact cards, the icon beside its name. They are
// real buttons, so Enter and Space open them as any button does, and a button
// holds phrasing content only, so the parts are spans and the box is the Card's
// classes rather than a Card. Flight log is a real link instead (middle-click,
// open in a new tab), dressed the same.
const TILE =
  'group bg-surface-1 text-card-foreground border-border hover:border-primary/40 hover:bg-hover focus-visible:border-ring focus-visible:ring-ring/50 flex cursor-pointer flex-row items-center gap-3 rounded-lg border-[length:var(--card-border-width)] px-3.5 py-3 text-start shadow-[var(--card-shadow)] transition-all outline-none focus-visible:ring-[3px]'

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

function Picker<T extends string>({
  value,
  onChange,
  options,
}: {
  value: T
  onChange: (value: T) => void
  options: Choice<T>[]
}) {
  return (
    <Select value={value} onValueChange={(v) => onChange(v as T)}>
      <SelectTrigger className='w-full'>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {options.map(({ value: v, label, icon: Icon }) => (
          <SelectItem key={v} value={v}>
            {Icon && <Icon />}
            {label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}

// The free flight's Position (#167): the place it starts - Midway Island or
// aboard the carrier - then the starting point there: a runway end, a
// catapult, parking, an approach, or in the air over Midway.
type Place = 'field' | 'ship'
const PLACE: Record<MissionConfig['start'], Place> = {
  air: 'field', runway: 'field', apron: 'field', final: 'field',
  carrier: 'ship', deck: 'ship', groove: 'ship', case1: 'ship', case2: 'ship', case3: 'ship', landing: 'ship',
}
// point is the second select's value: the start, with the runway end or the
// catapult it uses.
function point(config: MissionConfig): string {
  const start = config.start === 'landing' ? 'case2' : config.start
  if (start === 'runway' || start === 'final') return `${start}:${config.end === '24' ? '24' : '06'}`
  if (start === 'carrier') return `carrier:${config.cat}`
  return start
}
const Runway = ({ end }: { end: string }) => <Trans>Runway {end}</Trans>
const Final = ({ end }: { end: string }) => <Trans>Final, runway {end}</Trans>
const Catapult = ({ number }: { number: number }) => <Trans>Catapult {number}</Trans>

function StartPosition({ config, onChange }: { config: MissionConfig; onChange: (config: MissionConfig) => void }) {
  const place = PLACE[config.start] ?? 'field'
  const choose = (value: string) => {
    const [start, detail] = value.split(':') as [MissionConfig['start'], string | undefined]
    const seeded = seedStart(config, start)
    if (start === 'runway' || start === 'final') seeded.end = detail === '24' ? '24' : '06'
    if (start === 'carrier' && detail) seeded.cat = parseInt(detail, 10)
    onChange(seeded)
  }
  const first: Record<Place, string> = { field: 'runway:06', ship: `carrier:${config.cat || 2}` } // where each place starts when it is picked
  const points: Record<Place, Choice<string>[]> = {
    field: [
      { value: 'runway:06', label: <Runway end='06' />, icon: PlaneTakeoff },
      { value: 'runway:24', label: <Runway end='24' />, icon: PlaneTakeoff },
      { value: 'apron', label: <Trans>Parking</Trans>, icon: SquareParking },
      { value: 'final:06', label: <Final end='06' />, icon: PlaneLanding },
      { value: 'final:24', label: <Final end='24' />, icon: PlaneLanding },
      { value: 'air', label: <Trans>In air</Trans>, icon: Plane },
    ],
    ship: [
      ...[1, 2, 3, 4].map((n) => ({ value: `carrier:${n}`, label: <Catapult number={n} />, icon: PlaneTakeoff })),
      { value: 'deck', label: <Trans>Parking</Trans>, icon: SquareParking },
      { value: 'groove', label: <Trans>In the groove</Trans>, icon: CircleDot },
      { value: 'case1', label: <Trans>Case I (day)</Trans>, icon: Sun },
      { value: 'case2', label: <Trans>Case II (weather)</Trans>, icon: CloudRain },
      { value: 'case3', label: <Trans>Case III (night)</Trans>, icon: Moon },
    ],
  }
  return (
    <div className='space-y-2 pt-1'>
      <div className='space-y-1'>
        <Label className='text-muted-foreground text-xs font-medium uppercase'>
          <Trans context='flight start'>Position</Trans>
        </Label>
        <Picker
          value={place}
          onChange={(v) => choose(first[v])}
          options={[
            { value: 'field', label: <Trans>Midway Island</Trans>, icon: MapPin },
            { value: 'ship', label: <Trans>USS Gerald R. Ford</Trans>, icon: Ship },
          ]}
        />
        <Picker value={point(config)} onChange={choose} options={points[place]} />
      </div>

      {(config.start === 'apron' || config.start === 'deck') && (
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

// Full internal fuel, in pounds: the slider's ceiling, and the load of a
// config that has none.
const FULL_FUEL = 10800

// The dispenser programme of the fight a loadout is armed for (#221), which
// decides the split a preset leaves to it and whether chaff is carried at all,
// read as the engine's dispenser_programme reads the fight: single player's
// BVR duel is the radar programme's, a joust or free flight inside it is
// heaters or guns by the loadout; a match is its weapons class and, in a
// joust, its start, the class derived from the missiles boolean for an old
// server's match as the world server's Create derives it.
function solo(config: MissionConfig): countermeasures.Programme {
  const rule =
    config.duel === 'bvr'
      ? 'open'
      : missiles_loaded(normalize(config.stores))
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
  const rules = fight.parameters
  const weapons =
    rules.weapons === 'guns' ||
    rules.weapons === 'fox2' ||
    rules.weapons === 'open'
      ? rules.weapons
      : rules.missiles === true
        ? 'open'
        : 'guns'
  return countermeasures.programme(
    weapons,
    fight.mode === 'joust' && rules.start === 'bvr'
  )
}

// The loadout presets the editor's ⋯ menu offers, in its order: each a fit
// (PRESETS) and its fuel (FUEL), loaded with the fight's own dispenser split.
const PRESET_MENU: { name: keyof typeof FUEL; title: ReactNode }[] = [
  { name: 'gun', title: <Trans>Gun only</Trans> },
  { name: 'fox2', title: 'Fox 2' },
  { name: 'fox3', title: 'Fox 3' },
]

function Armament({
  stores,
  fuel,
  chaff,
  fight,
  catapult,
  onChange,
  onFuel,
  onChaff,
  onPreset,
}: {
  stores: Record<string, StationSlot>
  fuel: number
  chaff?: number | null // the dispenser's chaff bundles the pilot set, the rest of its cartridges flares (#233); null or none for the fight's own
  fight: countermeasures.Programme // the programme of the fight the loadout is armed for (#221): the slider shows what the jet loads in it
  catapult: boolean
  onChange: (stores: Record<string, StationSlot>) => void
  onFuel: (fuel: number) => void
  onChaff: (chaff: number) => void
  onPreset: (stores: Record<string, StationSlot>, fuel: number, chaff: null) => void
}) {
  const { t } = useLingui()
  // Through the app's formatter, not the browser's: the flight log and the
  // server list already group their numbers on the account's locale, and this
  // was the last screen in air printing a raw one.
  const { formatNumber } = useFormat()
  const read = () => {
    const raw = flight_catalog('fa18c')
    return raw ? resolve(raw) : null
  }
  const [book, setBook] = useState<Catalog | null>(read)
  useEffect(() => {
    if (book) return
    let gone = false
    void flight_load().then(() => {
      if (!gone) setBook(read())
    })
    return () => {
      gone = true
    }
  }, [book])
  const loadout = normalize(stores)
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
  const label = (id: string): ReactNode => {
    switch (id) {
      case '9m':
        return 'AIM-9M'
      case '9m2':
        return '2× AIM-9M'
      case '120c':
        return 'AIM-120C'
      case '120c2':
        return '2× AIM-120C'
      case 'tank':
        return <Trans>Fuel tank</Trans>
      case 'pylon':
        return <Trans>Empty pylon</Trans>
      case 'twin1':
      case 'twin1b':
        return 'AIM-9M'
      case '120c1':
      case '120c1b':
        return 'AIM-120C'
      case 'mixed':
      case 'mixedb':
        return 'AIM-9M + AIM-120C'
      case 'twin0':
        return <Trans>Empty dual pylon</Trans>
      default: {
        const store = ORDNANCE[id]
        if (store)
          return (
            <>
              {store.name} {store.retard && <><Trans context='bomb tail'>high drag</Trans>{' '}</>}
              <span className='text-muted-foreground text-[0.85em]'>
                {`(${formatNumber(store.pounds)} lb)`}
              </span>
            </>
          )
        return <Trans>None</Trans>
      }
    }
  }
  // The heading of each kind of store a station offers, where it mixes kinds.
  const headings: Record<string, ReactNode> = {
    missiles: <Trans>Missiles</Trans>,
    tanks: <Trans>Fuel tanks</Trans>,
    bombs: <Trans>Bombs</Trans>,
    other: <Trans>Other</Trans>,
  }
  const w = book ? weight(loadout, book) : { hardware: 0, fuel: 0 }
  const gross = book
    ? Math.round(((book.empty + w.hardware + w.fuel) * 2.2046 + fuel) / 10) * 10
    : 0
  const LAUNCH = 48000
  const moment = book
    ? Math.round((Math.abs(asymmetry(loadout, book)) * 7.233) / 10) * 10
    : 0
  const CATAPULT = 6000
  return (
    <div className='relative space-y-2.5'>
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
          {PRESET_MENU.map((preset) => (
            <DropdownMenuItem
              key={preset.name}
              onClick={() => onPreset(structuredClone(PRESETS[preset.name]), FUEL[preset.name], null)}
            >
              {preset.title}
            </DropdownMenuItem>
          ))}
        </DropdownMenuContent>
      </DropdownMenu>
      <div className='mx-auto w-full max-w-[340px]'>
        {/* The preview is an enhancement, so a chunk that cannot be fetched
            leaves the dialog standing without it, exactly as a machine with no
            WebGL 2 already does. The empty box holds the panel's height so
            nothing below it jumps. */}
        <LazyBoundary fallback={<div className='aspect-[29/10] w-full' />}>
          <Suspense fallback={<div className='aspect-[29/10] w-full' />}>
            <LoadoutPreview stores={loadout} />
          </Suspense>
        </LazyBoundary>
      </div>

      {(() => {
        const cell = (station: number) => {
          const slot = loadout[String(station)]
          const open = outcomes(station, available())
          const current = outcome(station, slot)
          const usable = open.filter((o) => !o.hidden || o.id === current)
          // the choices by kind, in FAMILIES' order, headed where the station mixes kinds
          const kinds = FAMILIES.map((f) => ({ f, items: usable.filter((o) => family(o.id) === f) })).filter((k) => k.items.length > 0)
          const headed = kinds.filter((k) => k.f !== '').length > 1
          const dead = usable.length <= 1
          // The dense pre-merge cell: a label line and the dropdown, no card
          // chrome — nine bordered cells pushed the dialog past its height and
          // scrolled the Fly button away.
          return (
            <div key={station} className='space-y-1'>
              <div className='text-muted-foreground text-xs'>
                {positions[station]}{' '}
                <span className='opacity-60'>{station}</span>
              </div>
              {dead ? (
                <div className='text-muted-foreground/60 py-1 text-xs'>—</div>
              ) : (
                <Select
                  value={current || 'none'}
                  onValueChange={(v) => {
                    const picked = open.find((o) => (o.id || 'none') === v)
                    if (picked)
                      onChange({
                        ...loadout,
                        [String(station)]: structuredClone(picked.slot),
                      })
                  }}
                >
                  <SelectTrigger size='sm' className='h-7 w-full gap-1 px-1.5 text-xs'>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {kinds.map((k, i) => {
                      // a kind under its heading: set off by a rule, its
                      // heading bold and its choices indented beneath it
                      const under = headed && k.f !== ''
                      return (
                        <SelectGroup key={k.f || 'none'}>
                          {under && i > 0 && <SelectSeparator />}
                          {under && (
                            <SelectLabel className='text-foreground text-xs font-semibold'>
                              {headings[k.f]}
                            </SelectLabel>
                          )}
                          {k.items.map((o) => (
                            <SelectItem
                              key={o.id || 'none'}
                              value={o.id || 'none'}
                              className={under ? 'ps-5 text-xs' : 'text-xs'}
                            >
                              {label(o.id)}
                            </SelectItem>
                          ))}
                        </SelectGroup>
                      )
                    })}
                  </SelectContent>
                </Select>
              )}
            </div>
          )
        }
        return (
          // the wing columns wider than the centreline's: their choices' names are longer
          <div className='grid grid-cols-[1fr_0.75fr_1fr] gap-2'>
            <div className='space-y-1.5'>{[9, 8, 7, 6].map(cell)}</div>
            {/* the centreline at the foot of the middle column, level with the fuselage stations */}
            <div className='flex flex-col justify-end'>{[5].map(cell)}</div>
            <div className='space-y-1.5'>{[1, 2, 3, 4].map(cell)}</div>
          </div>
        )
      })()}

      <SliderRow
        label={<Trans>Internal fuel</Trans>}
        value={fuel}
        min={1500}
        max={FULL_FUEL}
        step={100}
        decimals={0}
        suffix=' lb'
        tight
        onChange={onFuel}
      />

      {/* One slider across the dispenser's cartridges (#233): the track left of
          the thumb is chaff, the rest flares, so more of one is less of the
          other. */}
      <SplitRow
        left={<Trans>Chaff</Trans>}
        right={<Trans>Flares</Trans>}
        value={countermeasures.split(chaff ?? undefined, fight).chaff}
        total={countermeasures.CARTRIDGES}
        tight
        disabled={fight.chaff.count === 0}
        onChange={onChaff}
      />

      {book && (
        <div className='px-3 text-xs'>
          {/* px-3 matches SliderRow's p-3, so this line's left edge sits under
              the fuel label above it. */}
          {/* jsx-text-ok: LB and ft·lb are the cockpit's own unit annunciations, verbatim like the IFEI */}
          <Trans>Gross weight</Trans>{' '}
          <span
            className='tabular-nums'
            style={{ fontFamily: 'var(--air-mono)' }}
          >
            {/* jsx-text-ok: cockpit unit annunciation */}
            {formatNumber(gross)} lb
          </span>
          {/* The asymmetry rides in brackets on the gross-weight line: it is a
              property of the same loadout, and its own line read as a second
              headline for what is really a qualifier. The over-limit warnings
              below stay on their own lines — those ARE headlines. */}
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
                {/* jsx-text-ok: cockpit unit annunciation */}
                {formatNumber(moment)} ft·lb
              </span>
              {')'}
            </>
          )}
          {gross > LAUNCH && (
            <div className='mt-1 flex items-center gap-1.5 text-amber-500'>
              <TriangleAlert className='size-4' />
              <Trans>
                {formatNumber(gross - LAUNCH)} lb over maximum launch weight
              </Trans>
            </div>
          )}
          {catapult && moment > CATAPULT && (
            <div className='mt-1 flex items-center gap-1.5 text-amber-500'>
              <TriangleAlert className='size-4' />
              <Trans>
                {formatNumber(moment - CATAPULT)} ft·lb over the catapult
                asymmetry limit
              </Trans>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

const REFERENCE_ROWS: {
  id: string
  label: ReactNode
  cells: [string, string, string]
}[] = [
  {
    id: 'vx-mil',
    label: <Trans>Steepest climb (Vx, 100% thrust)</Trans>,
    cells: ['186-318', '270-337', '284-343'],
  },
  {
    id: 'vx-ab',
    label: <Trans>Steepest climb (Vx, afterburner)</Trans>,
    cells: ['Vertical', '229-219', '192-259'],
  },
  {
    id: 'vy-mil',
    label: <Trans>Best climb (Vy, 100% thrust)</Trans>,
    cells: ['562-576', '445-387', '342-348'],
  },
  {
    id: 'vy-ab',
    label: <Trans>Best climb (Vy, afterburner)</Trans>,
    cells: ['600-530', '463-475', '354-273'],
  },
  {
    id: 'vyse',
    label: <Trans>Single-engine best climb (Vyse, afterburner)</Trans>,
    cells: ['359-433', '366-232', '178-199'],
  },
  {
    id: 'glide',
    label: <Trans>Best glide (engines out)</Trans>,
    cells: ['223-263', '225-266', '229-274'],
  },
  {
    id: 'corner',
    label: <Trans>Corner speed (best instant turn)</Trans>,
    cells: ['339-386', '337-392', '336-340'],
  },
  {
    id: 'sustained',
    label: <Trans>Best sustained turn speed</Trans>,
    cells: ['373-470', '408-437', '326-328'],
  },
  {
    id: 'tightest',
    label: <Trans>Tightest sustained turn speed</Trans>,
    cells: ['167-196', '173-197', '186-201'],
  },
  {
    id: 'vs1',
    label: <Trans>Stall, clean (Vs1)</Trans>,
    cells: ['159-186', '159-187', '161-191'],
  },
  {
    id: 'vs0',
    label: <Trans>Stall, landing config (Vs0)</Trans>,
    cells: ['110-126', '108-126', '—'],
  },
  {
    id: 'vapp',
    label: <Trans>Approach, on-speed (Vapp)</Trans>,
    cells: ['126-148', '126-147', '—'],
  },
]

// Armed is the loadout editor for one start (#293): each start remembers the
// loadout it was last armed with, so the editor first puts that start's in hand
// (arm), keeping the one it held for the start it was armed for. The free
// flight, dogfight and BVR starts each start on their preset. It arms only once
// config/load has answered (settled): before that config is the cache or the
// defaults, and an arm is an edit, which the load lays over the saved config,
// kept loadouts and all.
function Armed({
  config,
  settled,
  onChange,
  start,
  fight,
  catapult,
}: {
  config: MissionConfig
  settled: boolean
  onChange: (config: MissionConfig) => void
  start: Start
  fight: countermeasures.Programme
  catapult: boolean
}) {
  useEffect(() => {
    const next = rearm(config, settled, start)
    if (next) onChange(next)
  }, [config, settled, onChange, start])
  return (
    <Armament
      stores={config.stores}
      fuel={Number(config.fuel) || FULL_FUEL}
      chaff={config.chaff}
      fight={fight}
      catapult={catapult}
      onChange={(stores) => onChange({ ...config, stores })}
      onFuel={(fuel) => onChange({ ...config, fuel })}
      onChaff={(chaff) => onChange({ ...config, chaff })}
      onPreset={(stores, fuel, chaff) => onChange({ ...config, stores, fuel, chaff })}
    />
  )
}

function ReferenceDialog() {
  return (
    <ResponsiveDialog>
      <ResponsiveDialogTrigger asChild>
        <Button
          type='button'
          variant='ghost'
          size='sm'
          className='text-muted-foreground hover:text-foreground h-7 gap-1.5 px-2 text-xs'
        >
          <Compass className='size-3.5' />
          <Trans>Reference</Trans>
        </Button>
      </ResponsiveDialogTrigger>
      <ResponsiveDialogContent
        className='sm:max-w-2xl'
        aria-describedby={undefined}
      >
        <ResponsiveDialogHeader>
          <ResponsiveDialogTitle>
            <Trans>F/A-18C reference</Trans>
          </ResponsiveDialogTitle>
        </ResponsiveDialogHeader>
        <div className='overflow-x-auto'>
          <table className='w-full text-sm'>
            <thead>
              <tr className='text-muted-foreground border-border border-b text-left'>
                <th className='py-1.5 pr-3 font-medium'></th>
                <th className='px-3 py-1.5 text-right font-medium'>
                  <Trans>Sea level</Trans>
                </th>
                <th className='px-3 py-1.5 text-right font-medium'>
                  <Trans>15,000 AMSL</Trans>
                </th>
                <th className='px-3 py-1.5 text-right font-medium'>
                  <Trans>30,000 AMSL</Trans>
                </th>
              </tr>
            </thead>
            <tbody>
              {REFERENCE_ROWS.map((row) => (
                <tr
                  key={row.id}
                  className='border-border/40 border-b border-dashed last:border-0'
                >
                  <td className='py-1.5 pr-3 whitespace-nowrap'>{row.label}</td>
                  {row.cells.map((cell, i) => (
                    <td
                      key={i}
                      className='text-muted-foreground px-3 py-1.5 text-right whitespace-nowrap tabular-nums'
                    >
                      {cell === 'Vertical' ? <Trans>Vertical</Trans> : cell}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className='text-muted-foreground space-y-1 text-xs leading-relaxed'>
          <p>
            <Trans>
              Speeds in KCAS, as a range from light (minimum fuel, no stores) to
              heavy (maximum gross). Data derived experimentally in-game. Any
              differences from the real aircraft reflect simulator flight model
              errors.
            </Trans>
          </p>
        </div>
      </ResponsiveDialogContent>
    </ResponsiveDialog>
  )
}

function CreditsDialog() {
  return (
    <ResponsiveDialog>
      <ResponsiveDialogTrigger asChild>
        <Button
          type='button'
          variant='ghost'
          size='sm'
          className='text-muted-foreground hover:text-foreground h-7 gap-1.5 px-2 text-xs'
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
              Aircraft model <b>“F/A-18C Hornet”</b> by <b>CreadorDeMu</b>{' '}
              (Sketchfab), licensed under <b>CC BY 4.0</b>. Modified: reoriented
              and rescaled, unused texture payload removed, external stores
              split into a separate file, one shroud mesh mirrored.
            </Trans>{' '}
            <a
              className='text-primary hover:underline'
              href='https://sketchfab.com/3d-models/fa-18c-hornet-1cc5824033d84185b9bf8b222d9bb068'
              target='_blank'
              rel='noopener noreferrer'
            >
              {/* jsx-text-ok: brand name */}
              Sketchfab
            </a>{' '}
            ·{' '}
            <a
              className='text-primary hover:underline'
              href='https://creativecommons.org/licenses/by/4.0/'
              target='_blank'
              rel='noopener noreferrer'
            >
              {/* jsx-text-ok: licence name */}
              CC BY 4.0
            </a>
          </p>
          <p className='leading-relaxed'>
            <Trans>
              Missile model <b>“AIM-120C AMRAAM”</b> by <b>Pippa</b>{' '}
              (Sketchfab), licensed under <b>CC BY 4.0</b>. Modified: rescaled,
              reoriented, and centred for placement.
            </Trans>{' '}
            <a
              className='text-primary hover:underline'
              href='https://sketchfab.com/3d-models/aim-120c-amraam-62b79b0f76e44684ad43adcc2ae3cdb9'
              target='_blank'
              rel='noopener noreferrer'
            >
              {/* jsx-text-ok: brand name */}
              Sketchfab
            </a>{' '}
            ·{' '}
            <a
              className='text-primary hover:underline'
              href='https://creativecommons.org/licenses/by/4.0/'
              target='_blank'
              rel='noopener noreferrer'
            >
              {/* jsx-text-ok: licence name */}
              CC BY 4.0
            </a>
          </p>
          <p className='leading-relaxed'>
            <Trans>
              Explosion animation <b>“Explosion02HD”</b> by{' '}
              <b>Unity Technologies</b> (Unity Labs VFX image sequences),
              released under <b>CC0</b>. Modified: recompressed for the web.
            </Trans>{' '}
            <a
              className='text-primary hover:underline'
              href='https://unity.com/blog/engine-platform/free-vfx-image-sequences-flipbooks'
              target='_blank'
              rel='noopener noreferrer'
            >
              {/* jsx-text-ok: brand name */}
              Unity Labs
            </a>{' '}
            ·{' '}
            <a
              className='text-primary hover:underline'
              href='https://creativecommons.org/publicdomain/zero/1.0/'
              target='_blank'
              rel='noopener noreferrer'
            >
              {/* jsx-text-ok: licence name */}
              CC0
            </a>
          </p>
          <p className='leading-relaxed'>
            <Trans>
              Midway Atoll map — imagery contains modified{' '}
              <b>Copernicus Sentinel-2</b> data (2026); airfield geometry
              (runway, taxiways, aprons) © <b>OpenStreetMap</b> contributors,
              licensed under <b>ODbL</b>; coastline and reef data from{' '}
              <b>NOAA NCCOS</b> (public domain).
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
              href='https://coastalscience.noaa.gov/'
              target='_blank'
              rel='noopener noreferrer'
            >
              {/* jsx-text-ok: brand name */}
              NOAA NCCOS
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
      <div className='text-muted-foreground mb-2 text-xs font-semibold tracking-wider uppercase'>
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
  const [private_, setPrivate] = useState(false)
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
    // servers is null until the first response lands. Without a state of its
    // own that showed the private-server card alone, which reads as "there are
    // no public servers" — the answer this dialog does not have yet.
    const listing = servers === null
    const bare =
      servers !== null && publics.length === 0 && recents.length === 0
    const entry = private_ || bare
    return (
      <MenuDialog open onClose={onClose} title={<Trans>Join server</Trans>}>
        <div className='space-y-4'>
          {recents.length > 0 && (
            <Card>
              <CardHeader className='pb-2'>
                <CardTitle className='text-sm font-semibold'>
                  <Trans>Recent</Trans>
                </CardTitle>
              </CardHeader>
              <CardContent className='flex flex-col gap-1.5'>
                {recents.map((r) => {
                  const s = matched(r)
                  return (
                    <div key={r} className='flex items-center gap-1.5'>
                      <div className='min-w-0 flex-1'>
                        {s ? (
                          <ServerRow
                            server={s}
                            version={version}
                            onPick={(a) => enter(a)}
                          />
                        ) : (
                          <Button
                            type='button'
                            variant='outline'
                            className='w-full justify-start font-mono text-sm'
                            onClick={() => enter(r)}
                          >
                            {r}
                          </Button>
                        )}
                      </div>
                      {/* Beside the row, not inside it: the row is itself a
                          button, and a button cannot hold another. */}
                      <Button
                        type='button'
                        variant='ghost'
                        size='icon'
                        aria-label={t`Remove ${r}`}
                        onClick={() => forget(r)}
                      >
                        <X className='size-4' />
                      </Button>
                    </div>
                  )
                })}
              </CardContent>
            </Card>
          )}
          {listing && (
            <Card>
              <CardHeader className='pb-2'>
                <CardTitle className='text-sm font-semibold'>
                  <Trans>Public servers</Trans>
                </CardTitle>
              </CardHeader>
              <CardContent className='space-y-1' aria-busy='true'>
                {[0, 1, 2].map((i) => (
                  <div
                    key={i}
                    className='bg-muted h-9 animate-pulse rounded-md'
                    style={{ animationDelay: `${i * 60}ms` }}
                  />
                ))}
              </CardContent>
            </Card>
          )}
          {publics.length > 0 && (
            <Card>
              <CardHeader className='pb-2'>
                <CardTitle className='text-sm font-semibold'>
                  <Trans>Public servers</Trans>
                </CardTitle>
              </CardHeader>
              <CardContent>
                <ServerList
                  servers={publics}
                  version={version}
                  onPick={(a) => enter(a)}
                />
              </CardContent>
            </Card>
          )}
          <div>
            <button
              type='button'
              onClick={() => setPrivate(!private_)}
              className='text-muted-foreground hover:text-foreground mt-4 mb-2 flex items-center gap-1.5 text-xs font-semibold tracking-wider uppercase transition-colors'
            >
              <ChevronRight
                className={`size-4 transition-transform ${entry ? 'rotate-90' : ''}`}
              />
              <Trans>Connect to private server</Trans>
            </button>
            {entry && (
              <div className='space-y-2'>
                <Input
                  value={address}
                  placeholder={default_server()}
                  onChange={(e) => setAddress(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && enter(address)}
                />
                <div className='flex justify-end'>
                  <Button onClick={() => enter(address)} className='gap-2'>
                    <LogIn className='size-4' />
                    <Trans>Connect</Trans>
                  </Button>
                </div>
              </div>
            )}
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
            fuel={Number(config.fuel) || FULL_FUEL}
            chaff={config.chaff}
            /* The same editor the mission panel uses, so a match is armed and
               fuelled exactly as single player is (2026-09-15). Every join
               carries it — the creator's as much as anyone else's — and the
               match's weapons class clamps the result at the server. There is
               no catapult in multiplayer (every spawn is airborne on the merge
               ring), so that warning is not passed. */
            loadout={(fight) => (
              <Armed
                config={config}
                settled={settled}
                onChange={onChange}
                start={fight_of(fight)}
                fight={rival(fight)}
                catapult={false}
              />
            )}
            /* The recordings question rides the dialog every join and create
               passes through, until it is answered, as single player's Fly
               asks it (#106). */
            sharing={
              <SharingSwitch
                sharing={config.sharing}
                onChange={(v) => set('sharing', v)}
              />
            }
            onFly={() => {
              const flown = answered(config)
              if (flown !== config) onChange(flown)
            }}
            hideServer
            pilot={pilot}
            server={here}
            callsign={config.callsign}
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
// create flight dialog's Fly button and in a match's loadout dialog until the
// player has set it, and from then on only in the general settings. Unset
// reads as allowed. Judged once per opening, as each dialog mounts its
// content afresh, so the switch stays put while it is flipped.
function SharingSwitch({
  sharing,
  onChange,
}: {
  sharing: boolean | undefined
  onChange: (value: boolean) => void
}) {
  const [unset] = useState(() => sharing === undefined)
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
  const anyCheat = Object.values(config.cheats ?? {}).some(Boolean)
  const [cheatsOpen, setCheatsOpen] = useState(anyCheat)
  useEffect(() => {
    if (anyCheat) setCheatsOpen(true)
  }, [anyCheat])

  return (
    <div className='space-y-6 sm:grid sm:grid-cols-2 sm:space-y-0 sm:gap-x-6'>
      <div className='space-y-4'>
        <section>
          <div className='space-y-3'>
            <div className='space-y-1.5'>
              <Label className='text-muted-foreground text-xs font-medium uppercase'>
                <Trans>Task</Trans>
              </Label>
              <Segmented
                value={config.task}
                onChange={(v) => set('task', v)}
                options={[
                  {
                    value: 'free',
                    label: <Trans>Free flight</Trans>,
                    icon: Plane,
                  },
                  {
                    value: 'joust',
                    label: <Trans>Joust against bot</Trans>,
                    icon: Crosshair,
                  },
                ]}
              />
            </div>

            {config.task === 'joust' && (
              <div className='space-y-2 pt-1'>
                <div className='space-y-1'>
                  <Label className='text-muted-foreground text-xs font-medium uppercase'>
                    <Trans>Engagement</Trans>
                  </Label>
                  <Picker
                    value={config.duel === 'bvr' ? 'bvr' : 'merge'}
                    onChange={(v) => set('duel', v as 'merge' | 'bvr')}
                    options={[
                      {
                        value: 'merge',
                        label: <Trans>Dogfight, weapons disabled until the merge</Trans>,
                        icon: START_ICONS.merge,
                      },
                      {
                        value: 'bvr',
                        label: <Trans>Beyond visual range</Trans>,
                        icon: START_ICONS.bvr,
                      },
                    ]}
                  />
                </div>
                <div className='space-y-1'>
                  <Label className='text-muted-foreground text-xs font-medium uppercase'>
                    <Trans>Bandit</Trans>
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
                        label: <Trans>Superhuman</Trans>,
                        icon: Signal,
                      },
                    ]}
                  />
                </div>
              </div>
            )}

            {config.task === 'free' && (
              <StartPosition config={config} onChange={onChange} />
            )}
          </div>
        </section>

        <section>
          <div className='grid grid-cols-2 gap-2.5'>
            <div className='space-y-1'>
              <Label className='text-muted-foreground text-xs font-medium uppercase'>
                <Trans>Time of day</Trans>
              </Label>
              <Picker
                value={config.tod}
                onChange={(v) => set('tod', v)}
                options={[
                  {
                    value: 'day',
                    label: <Trans context='daytime'>Day</Trans>,
                    icon: TOD_ICONS.day,
                  },
                  {
                    value: 'night',
                    label: <Trans context='daytime'>Night</Trans>,
                    icon: TOD_ICONS.night,
                  },
                ]}
              />
            </div>
            <div className='space-y-1'>
              <Label className='text-muted-foreground text-xs font-medium uppercase'>
                <Trans>Clouds</Trans>
              </Label>
              <Picker
                value={config.clouds}
                onChange={(v) => set('clouds', v)}
                options={[
                  {
                    value: 'none',
                    label: <Trans>None</Trans>,
                    icon: CLOUD_ICONS.none,
                  },
                  {
                    value: 'cumulus',
                    label: <Trans>Cumulus</Trans>,
                    icon: CLOUD_ICONS.cumulus,
                  },
                  {
                    value: 'high_stratus',
                    label: <Trans>High stratus</Trans>,
                    icon: CLOUD_ICONS.high_stratus,
                  },
                  {
                    value: 'mid_stratus',
                    label: <Trans>Mid stratus</Trans>,
                    icon: CLOUD_ICONS.mid_stratus,
                  },
                  {
                    value: 'low_stratus',
                    label: <Trans>Low stratus</Trans>,
                    icon: CLOUD_ICONS.low_stratus,
                  },
                ]}
              />
            </div>
          </div>
        </section>

        <Collapsible open={cheatsOpen} onOpenChange={setCheatsOpen}>
          <CollapsibleTrigger className='text-muted-foreground hover:text-foreground mt-4 mb-2 flex w-full items-center gap-1.5 text-xs font-medium tracking-wide uppercase'>
            <ChevronRight
              className={`size-4 transition-transform ${cheatsOpen ? 'rotate-90' : ''}`}
            />
            <Trans>Cheats</Trans>
          </CollapsibleTrigger>
          <CollapsibleContent>
            <SwitchRow
              id='cheat-invulnerable'
              tight
              label={
                config.task === 'free' ? (
                  <Trans>Invulnerable</Trans>
                ) : (
                  <Trans>Invulnerable (human players only)</Trans>
                )
              }
              checked={!!(config.cheats ?? {}).invulnerable}
              onChange={(v) => setCheat('invulnerable', v)}
            />
            <SwitchRow
              id='cheat-ammunition'
              tight
              label={
                config.task === 'free' ? (
                  <Trans>Unlimited ammunition</Trans>
                ) : (
                  <Trans>Unlimited ammunition (all players)</Trans>
                )
              }
              checked={!!(config.cheats ?? {}).ammunition}
              onChange={(v) => setCheat('ammunition', v)}
            />
            <SwitchRow
              id='cheat-fuel'
              tight
              label={
                config.task === 'free' ? (
                  <Trans>Unlimited fuel</Trans>
                ) : (
                  <Trans>Unlimited fuel (all players)</Trans>
                )
              }
              checked={!!(config.cheats ?? {}).fuel}
              onChange={(v) => setCheat('fuel', v)}
            />
          </CollapsibleContent>
        </Collapsible>
      </div>

      <section>
        <Armed
          config={config}
          settled={settled}
          onChange={onChange}
          start={start_of(config)}
          fight={solo(config)}
          catapult={config.start === 'carrier'}
        />
      </section>
    </div>
  )
}

export function MissionSetup({
  config,
  settled,
  onChange,
  tab,
  onTabChange,
  onStart,
  onJoin,
}: {
  config: MissionConfig
  settled: boolean // config/load has answered (useMissionConfig's third value)
  onChange: (config: MissionConfig) => void
  tab: string
  onTabChange: (tab: string) => void
  onStart: () => void
  onJoin: (join: Join) => void
}) {
  const set = <K extends keyof MissionConfig>(
    key: K,
    value: MissionConfig[K]
  ) => onChange({ ...config, [key]: value })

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

          {/* Every flight starts at Fly, through the create flight dialog: the
              menu never launches one unseen. */}
          <div className='grid grid-cols-2 gap-3'>
            <Tile
              icon={Plane}
              title={<Trans>Fly</Trans>}
              onOpen={() => setDialog('mission')}
              className='col-span-2'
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
            <ReferenceDialog />
            <span>•</span>
            <CreditsDialog />
          </div>
        </div>
      </div>

      <MenuDialog
        open={dialog === 'mission'}
        onClose={close}
        title={<Trans>Create flight</Trans>}
        wide
        steady
        footer={
          <div className='flex items-center gap-4'>
            <SharingSwitch
              sharing={config.sharing}
              onChange={(v) => set('sharing', v)}
            />
            <Button
              className='ms-auto min-w-36 shrink-0 gap-2 font-semibold shadow-sm'
              onClick={() => {
                // Flying with the switch shown answers it as shown: allowed
                // unless turned off. Saved, so it shows on the first flight
                // only.
                const flown = answered(config)
                if (flown !== config) onChange(flown)
                close()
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
          config={config}
          settled={settled}
          set={set}
          setCheat={setCheat}
          onChange={onChange}
        />
      </MenuDialog>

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
