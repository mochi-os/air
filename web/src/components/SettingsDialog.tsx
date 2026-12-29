// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import {
  Fragment,
  useEffect,
  useId,
  useRef,
  useState,
  type ChangeEvent,
  type ReactNode,
} from 'react'
import { type MessageDescriptor } from '@lingui/core'
import { msg, plural } from '@lingui/core/macro'
import { useLingui as useI18n } from '@lingui/react'
import { Trans, useLingui } from '@lingui/react/macro'
import {
  IconButton,
  shellSaveBlob,
  toast,
  useFormat,
  useShellStorage,
} from '@mochi/web'
import { Badge } from '@mochi/web/components/ui/badge'
import { Button } from '@mochi/web/components/ui/button'
import { Input } from '@mochi/web/components/ui/input'
import { Label } from '@mochi/web/components/ui/label'
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectLabel,
  SelectTrigger,
  SelectValue,
} from '@mochi/web/components/ui/select'
import { Slider } from '@mochi/web/components/ui/slider'
import { Switch } from '@mochi/web/components/ui/switch'
import {
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from '@mochi/web/components/ui/tabs'
import {
  Check,
  Download,
  Gamepad2,
  Keyboard,
  Monitor,
  RotateCcw,
  Search,
  TriangleAlert,
  Upload,
  User,
  Volume2,
  X,
} from 'lucide-react'
import { helicopters, lettered, propellers } from '../game/aircraft'
import { available } from '../game/ground'
import { KEY_DEFAULTS, pretty } from '../game/keys'
import { LONGEST, REGISTRATION, tidy } from '../game/registration'
import {
  DEFAULT_CONFIG,
  GRAPHICS_PRESETS,
  TAB_FIELDS,
  type GraphicsPreset,
  graphicsPreset,
  type MissionConfig,
  type StickBindings,
  assign,
  bindings,
  detector,
  deviceDefaults,
  LEVELS,
  profileBindings,
  profileFor,
  PAIRS,
  reaches,
  rebind,
  slot,
} from '../lib/config'
import { useIdentityName } from '../lib/config-store'
import {
  chords,
  holding,
  ORDER_STORAGE,
  reach,
  release,
  used,
  type Order,
} from '../lib/order'
import {
  MenuDialog,
  SectionLabel,
  Segmented,
  SliderRow,
  SwitchRow,
} from './menu-parts'

// A connected pad as the Joystick tab polls it: the live axes and buttons
// drive the meters and the press-to-bind capture.
interface PadState {
  id: string
  mapping: string
  axes: number[]
  buttons: boolean[]
}

function useGamepads(): PadState[] {
  const [pads, setPads] = useState<PadState[]>([])
  useEffect(() => {
    const timer = setInterval(() => {
      // Nobody is watching the axis meters this drives while the tab is
      // minimised or in the background, and the pads cannot be moved there
      // either. Browsers already throttle a hidden tab's timers to about one a
      // second, so this drops that last poll rather than the full 8 Hz.
      if (document.hidden) return
      const raw = navigator.getGamepads ? navigator.getGamepads() : []
      const list: PadState[] = []
      for (const p of raw) {
        if (p && p.connected && p.axes.length >= 2)
          list.push({
            id: p.id,
            mapping: p.mapping ?? '',
            axes: Array.from(p.axes),
            buttons: p.buttons.map((b) => b.pressed),
          })
      }
      setPads((old) =>
        old.length === list.length &&
        old.every(
          (o, i) =>
            o.id === list[i].id &&
            o.axes.every((a, k) => Math.abs(a - list[i].axes[k]) < 0.005) &&
            o.buttons.every((b, k) => b === list[i].buttons[k])
        )
          ? old
          : list
      )
    }, 120)
    return () => clearInterval(timer)
  }, [])
  return pads
}

// The Keys and Buttons tabs group the controls by what they work, in the order a
// pilot meets them: flying the jet, its takeoff and landing controls, the
// weapons and the sensors that find their targets, the instruments and the
// jet's other systems, then the views and the game itself.
const GROUP_ORDER = [
  'flight',
  'landing',
  'weapons',
  'sensors',
  'instruments',
  'systems',
  'view',
  'game',
] as const
type Group = (typeof GROUP_ORDER)[number]
const GROUP_TITLES: Record<Group, ReactNode> = {
  flight: <Trans>Flight</Trans>,
  landing: <Trans>Takeoff and landing</Trans>,
  weapons: <Trans>Weapons</Trans>,
  sensors: <Trans>Sensors</Trans>,
  instruments: <Trans>Instruments</Trans>,
  systems: <Trans>Systems</Trans>,
  view: <Trans>View</Trans>,
  game: <Trans>Game</Trans>,
}
// ground: an air-to-ground control, offered only where air-to-ground is
// (game/ground.ts).
type Row = { id: string; label: MessageDescriptor; group: Group; ground?: boolean }
const offered = (row: Row) => !row.ground || available()

const AXIS_ROWS: { id: string; label: MessageDescriptor }[] = [
  { id: 'pitch', label: msg`Pitch` },
  { id: 'roll', label: msg`Roll` },
  { id: 'yaw', label: msg`Yaw` },
  { id: 'throttle', label: msg`Throttle` },
  { id: 'speedbrake', label: msg`Speed brake` },
  { id: 'look', label: msg`Look` },
  { id: 'trim', label: msg`Trim hat` },
  { id: 'weapon', label: msg`Weapon select hat` },
  { id: 'zoom', label: msg`Zoom` },
  { id: 'tdc', label: msg`Designator controller` },
  { id: 'antenna', label: msg`Antenna elevation` },
]
const LEVERS = new Set(['throttle', 'speedbrake', 'antenna'])
const COLLECTIVE = msg`Helicopter collective reverses throttle`

function AxisMeter({ live }: { live: number }) {
  const percent = Math.round(live * 100)
  return (
    <div className='flex min-w-24 flex-1 items-center gap-2'>
      <div className='bg-muted border-border relative h-2 flex-1 overflow-hidden rounded border'>
        <div className='bg-foreground/30 absolute top-0 bottom-0 left-1/2 z-10 w-0.5' />
        <div className='bg-foreground/15 absolute top-0 bottom-0 left-1/4 w-px' />
        <div className='bg-foreground/15 absolute top-0 bottom-0 left-3/4 w-px' />
        {/* The fill spans the track and is placed with a transform, never with
            left/width: those are layout properties, and the pad poll (120 ms)
            would cost a layout and a paint per tick on up to eleven meters at
            once. translateX is a percentage of the track, scaleX grows from the
            left edge, and both stay on the compositor. */}
        <div
          className='absolute top-0 bottom-0 left-0 w-full origin-left rounded transition-transform duration-75'
          style={{
            transform: `translateX(${50 + Math.min(0, live) * 50}%) scaleX(${Math.abs(live) / 2})`,
            background: 'var(--air-accent)',
          }}
        />
      </div>
      <span
        className='text-muted-foreground w-9 text-right font-mono text-[10px] tabular-nums'
        style={{ fontFamily: 'var(--air-mono)' }}
      >
        {live >= 0 ? `+${percent}` : percent}%
      </span>
    </div>
  )
}

// Every bindable control, grouped and in order: within a group the commonest
// first, and each pair up before down, left before right, raise before lower,
// starting in the left of the tab's two columns so the two halves sit side by
// side. The Buttons tab shows the same rows, in the same order, for the
// controls a stick button can work.
const KEY_ROWS: Row[] = [
  { id: 'pitch.up', label: msg`Pitch up`, group: 'flight' },
  { id: 'pitch.down', label: msg`Pitch down`, group: 'flight' },
  { id: 'roll.left', label: msg`Roll left`, group: 'flight' },
  { id: 'roll.right', label: msg`Roll right`, group: 'flight' },
  { id: 'yaw.left', label: msg`Yaw left`, group: 'flight' },
  { id: 'yaw.right', label: msg`Yaw right`, group: 'flight' },
  { id: 'throttle.up', label: msg`Throttle up`, group: 'flight' },
  { id: 'throttle.down', label: msg`Throttle down`, group: 'flight' },
  { id: 'trim.up', label: msg`Trim nose up`, group: 'flight' },
  { id: 'trim.down', label: msg`Trim nose down`, group: 'flight' },
  { id: 'trim.left', label: msg`Trim roll left`, group: 'flight' },
  { id: 'trim.right', label: msg`Trim roll right`, group: 'flight' },
  { id: 'trim.reset', label: msg`Reset trim`, group: 'flight' },
  { id: 'brake.speed', label: msg`Speed brake`, group: 'flight' },
  { id: 'atc', label: msg`Approach power (ATC)`, group: 'flight' },
  { id: 'override', label: msg`Override G limit`, group: 'flight' },
  { id: 'gear', label: msg`Landing gear`, group: 'landing' },
  {
    id: 'gear.emergency',
    label: msg`Emergency gear extension`,
    group: 'landing',
  },
  { id: 'flaps.extend', label: msg`Extend flaps`, group: 'landing' },
  { id: 'flaps.retract', label: msg`Retract flaps`, group: 'landing' },
  { id: 'hook', label: msg`Arrestor hook`, group: 'landing' },
  { id: 'hook.bypass', label: msg`Hook bypass`, group: 'landing' },
  { id: 'brake.wheel', label: msg`Wheel brakes`, group: 'landing' },
  { id: 'brake.parking', label: msg`Parking brake`, group: 'landing' },
  { id: 'launch', label: msg`Launch (catapult)`, group: 'landing' },
  { id: 'launch.bar', label: msg`Launch bar`, group: 'landing' },
  { id: 'fold', label: msg`Wing fold`, group: 'landing' },
  { id: 'canopy', label: msg`Canopy`, group: 'landing' },
  { id: 'arm', label: msg`Master arm`, group: 'weapons' },
  { id: 'select', label: msg`Select weapon`, group: 'weapons' },
  {
    id: 'select.ground',
    label: msg`Select air-to-ground weapon`,
    group: 'weapons',
    ground: true,
  },
  { id: 'fire', label: msg`Fire weapon`, group: 'weapons' },
  { id: 'release', label: msg`Release weapon`, group: 'weapons', ground: true },
  { id: 'uncage', label: msg`Cage / uncage`, group: 'weapons' },
  { id: 'flares', label: msg`Countermeasures`, group: 'weapons' },
  { id: 'chaff', label: msg`Chaff`, group: 'weapons' },
  { id: 'dispenser', label: msg`Dispenser`, group: 'weapons' },
  { id: 'jammer', label: msg`Jammer`, group: 'weapons' },
  { id: 'jettison.tanks', label: msg`Jettison tanks`, group: 'weapons' },
  {
    id: 'jettison.emergency',
    label: msg`Emergency jettison (hold)`,
    group: 'weapons',
  },
  { id: 'acquire', label: msg`Acquire target`, group: 'sensors' },
  { id: 'radar.silent', label: msg`Radar silent`, group: 'sensors' },
  { id: 'tdc.designate', label: msg`Designate`, group: 'sensors' },
  { id: 'radar.undesignate', label: msg`Undesignate target`, group: 'sensors' },
  { id: 'radar.mode', label: msg`Radar mode (RWS/TWS)`, group: 'sensors' },
  { id: 'radar.bars', label: msg`Radar bars`, group: 'sensors' },
  {
    id: 'sensor.forward',
    label: msg`Sensor control forward`,
    group: 'sensors',
  },
  { id: 'sensor.aft', label: msg`Sensor control aft`, group: 'sensors' },
  { id: 'sensor.left', label: msg`Sensor control left`, group: 'sensors' },
  { id: 'sensor.right', label: msg`Sensor control right`, group: 'sensors' },
  { id: 'tdc.up', label: msg`Designator up`, group: 'sensors' },
  { id: 'tdc.down', label: msg`Designator down`, group: 'sensors' },
  { id: 'tdc.left', label: msg`Designator left`, group: 'sensors' },
  { id: 'tdc.right', label: msg`Designator right`, group: 'sensors' },
  { id: 'antenna.up', label: msg`Raise radar antenna`, group: 'sensors' },
  { id: 'antenna.down', label: msg`Lower radar antenna`, group: 'sensors' },
  { id: 'range.up', label: msg`Increase radar range`, group: 'sensors' },
  { id: 'range.down', label: msg`Decrease radar range`, group: 'sensors' },
  { id: 'altitude', label: msg`HUD altitude source`, group: 'instruments' },
  { id: 'reject', label: msg`HUD declutter`, group: 'instruments' },
  { id: 'baro.up', label: msg`Raise altimeter setting`, group: 'instruments' },
  {
    id: 'baro.down',
    label: msg`Lower altimeter setting`,
    group: 'instruments',
  },
  {
    id: 'index.up',
    label: msg`Raise low-altitude index`,
    group: 'instruments',
  },
  {
    id: 'index.down',
    label: msg`Lower low-altitude index`,
    group: 'instruments',
  },
  { id: 'heading.left', label: msg`Heading set left`, group: 'instruments' },
  { id: 'heading.right', label: msg`Heading set right`, group: 'instruments' },
  { id: 'course.left', label: msg`Course set left`, group: 'instruments' },
  { id: 'course.right', label: msg`Course set right`, group: 'instruments' },
  { id: 'probe', label: msg`Fuel probe`, group: 'systems' },
  { id: 'dump', label: msg`Fuel dump`, group: 'systems' },
  { id: 'secure.port', label: msg`Secure left engine`, group: 'systems' },
  { id: 'secure.starboard', label: msg`Secure right engine`, group: 'systems' },
  { id: 'lights', label: msg`Lights`, group: 'systems' },
  { id: 'lights.test', label: msg`Lights test`, group: 'systems' },
  { id: 'caution.reset', label: msg`Reset master caution`, group: 'systems' },
  { id: 'tone.silence', label: msg`Silence gear tone`, group: 'systems' },
  { id: 'parachute', label: msg`Braking parachute`, group: 'systems' },
  { id: 'canopy.jettison', label: msg`Jettison canopy`, group: 'systems' },
  { id: 'eject', label: msg`Eject`, group: 'systems' },
  { id: 'view.cockpit', label: msg`Cockpit view`, group: 'view' },
  { id: 'option.cockpit', label: msg`Cockpit view options`, group: 'view' },
  { id: 'view.hud', label: msg`HUD view`, group: 'view' },
  { id: 'option.hud', label: msg`HUD view options`, group: 'view' },
  { id: 'view.displays', label: msg`Display view`, group: 'view' },
  { id: 'option.displays', label: msg`Display view options`, group: 'view' },
  { id: 'view.chase', label: msg`Chase view`, group: 'view' },
  { id: 'view.flypast', label: msg`Flypast view`, group: 'view' },
  { id: 'view.weapon', label: msg`Weapon view`, group: 'view' },
  { id: 'view', label: msg`Cycle view`, group: 'view' },
  { id: 'view.reset', label: msg`Reset view`, group: 'view' },
  { id: 'map', label: msg`Map`, group: 'view' },
  { id: 'look.up', label: msg`Look up`, group: 'view' },
  { id: 'look.down', label: msg`Look down`, group: 'view' },
  { id: 'look.left', label: msg`Look left`, group: 'view' },
  { id: 'look.right', label: msg`Look right`, group: 'view' },
  { id: 'zoom.in', label: msg`Zoom in`, group: 'view' },
  { id: 'zoom.out', label: msg`Zoom out`, group: 'view' },
  { id: 'look.target', label: msg`Look at target`, group: 'view' },
  { id: 'time.faster', label: msg`Speed up time`, group: 'game' },
  { id: 'time.slower', label: msg`Slow down time`, group: 'game' },
  { id: 'pause', label: msg`Pause replay`, group: 'game' },
  { id: 'menu', label: msg`Menu`, group: 'game' },
  { id: 'chat', label: msg`Chat`, group: 'game' },
  { id: 'shout', label: msg`Chat to everyone`, group: 'game' },
  { id: 'radio', label: msg`Radio`, group: 'game' },
]

// The controls a stick button can work: the rest are on the keyboard alone.
const BUTTONS = new Set([
  'yaw.left',
  'yaw.right',
  'throttle.up',
  'throttle.down',
  'brake.speed',
  'atc',
  'override',
  'trim.up',
  'trim.down',
  'trim.left',
  'trim.right',
  'trim.reset',
  'gear',
  'gear.emergency',
  'tone.silence',
  'flaps.extend',
  'flaps.retract',
  'hook',
  'hook.bypass',
  'parachute',
  'brake.wheel',
  'launch',
  'launch.bar',
  'fold',
  'arm',
  'select',
  'select.ground',
  'fire',
  'release',
  'uncage',
  'flares',
  'chaff',
  'dispenser',
  'jammer',
  'jettison.tanks',
  'jettison.emergency',
  'acquire',
  'tdc.designate',
  'radar.undesignate',
  'radar.mode',
  'radar.bars',
  'sensor.forward',
  'sensor.aft',
  'sensor.left',
  'sensor.right',
  'tdc.up',
  'tdc.down',
  'tdc.left',
  'tdc.right',
  'antenna.up',
  'antenna.down',
  'range.up',
  'range.down',
  'radar.silent',
  'index.up',
  'index.down',
  'heading.left',
  'heading.right',
  'course.left',
  'course.right',
  'lights',
  'lights.test',
  'caution.reset',
  'canopy.jettison',
  'view',
  'view.reset',
  'view.hud', // in the HUD view it steps the overlay, the display repeater's work
  'option.hud',
  'view.displays', // held, a glance at the displays until let go (#332, #335)
  'option.displays',
  'look.up',
  'look.down',
  'look.left',
  'look.right',
  'look.target',
  'zoom.in',
  'zoom.out',
  'menu',
  'radio',
  'time.faster',
  'time.slower',
])
const BUTTON_ROWS = KEY_ROWS.filter((row) => BUTTONS.has(row.id))

export function JoystickPanel({
  config,
  set,
  order,
  onOrder,
}: {
  config: MissionConfig
  set: (key: string, value: MissionConfig[string]) => void
  order: Order
  onOrder: (order: Order) => void
}) {
  const { t } = useLingui()
  const { i18n } = useI18n()
  const pads = useGamepads()
  const sticks = (config.sticks ?? {}) as Record<string, StickBindings>
  const known = Array.from(
    new Set([...pads.map((p) => p.id), ...Object.keys(sticks)])
  )
  const active =
    config.joystick && known.includes(config.joystick)
      ? config.joystick
      : (pads[0]?.id ?? known[0] ?? '')
  const pad = pads.find((p) => p.id === active) ?? null
  const defaults = deviceDefaults(active, pad?.mapping ?? '')
  const saved = sticks[active]
  // Through bindings: every value below is worked on as text, and a stored
  // number (an imported profile's, before import checked them) threw on every
  // render of the tab.
  const axes = { ...defaults.axes, ...bindings(saved?.axes) }
  const pressed = bindings(saved?.buttons, true)
  const buttons = Object.keys(pressed).length ? pressed : defaults.buttons
  const axisCount = pad ? pad.axes.length : 10
  const buttonCount = pad ? pad.buttons.length : 24
  const [detecting, setDetecting] = useState<string | null>(null)
  const [baseline, setBaseline] = useState<{
    axes: number[]
    buttons: boolean[]
  } | null>(null)

  const store = (
    nextAxes: Record<string, string>,
    nextButtons: Record<string, string>
  ) => {
    set('sticks', {
      ...sticks,
      [active]: { axes: nextAxes, buttons: nextButtons },
    })
  }
  const setAxis = (name: string, value: string) => {
    const next = { ...axes, [name]: value }
    if (value !== '')
      for (const other of Object.keys(next))
        if (
          other !== name &&
          next[other].replace('-', '') === value.replace('-', '')
        )
          next[other] = ''
    store(next, buttons)
  }
  const setButton = (action: string, value: string) => {
    store(axes, assign(buttons, action, value))
  }
  // Detect's poll binds through the setter of the latest render, so a change
  // made elsewhere while it waits (another row, an axis, an import) stands.
  const bind = useRef(setButton)
  bind.current = setButton

  const fileRef = useRef<HTMLInputElement>(null)
  const exportProfile = async () => {
    const payload = {
      air: 'joystick',
      version: 1,
      device: active,
      axes,
      buttons,
    }
    const name =
      (active
        .replace(/\s*\(Vendor:.*$/, '')
        .replace(/[^\w.-]+/g, '-')
        .replace(/^-+|-+$/g, '')
        .slice(0, 60) || 'joystick') + '.json'
    const saved = await shellSaveBlob(
      new Blob([JSON.stringify(payload, null, 2)], {
        type: 'application/json',
      }),
      name
    )
    if (saved) toast.success(t`Profile saved`)
    else toast.error(t`Could not save the profile`)
  }
  const importProfile = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    try {
      const bindings = profileBindings(JSON.parse(await file.text()), defaults)
      if (!bindings) throw new Error('not a profile')
      store(bindings.axes, bindings.buttons)
      toast.success(t`Profile saved`)
    } catch {
      toast.error(t`Not a joystick profile`)
    }
  }

  useEffect(() => {
    if (!detecting || !pad) return
    if (!baseline) {
      setBaseline({ axes: pad.axes, buttons: pad.buttons })
      return
    }
    const [kind, name] = detecting.split(':')
    if (kind === 'axis') {
      for (let i = 0; i < pad.axes.length; i++) {
        if (Math.abs(pad.axes[i] - (baseline.axes[i] ?? 0)) > 0.6) {
          const reversed = name === 'throttle' && pad.axes[i] > 0
          setAxis(name, (reversed ? '-' : '') + String(i))
          setDetecting(null)
          setBaseline(null)
          return
        }
      }
    }
  }, [detecting, pad, baseline]) // eslint-disable-line react-hooks/exhaustive-deps

  // A button is read off the live stick every few ms rather than the 120 ms
  // poll, so its click and its hold (#322) part at HOLD as the engine parts
  // them. Keyed on the stick, not its state, so the press is timed once.
  const padId = pad?.id
  useEffect(() => {
    if (!detecting || !baseline || padId === undefined) return
    const [kind, name] = detecting.split(':')
    if (kind !== 'button') return
    const read = detector(name, baseline.buttons)
    const timer = setInterval(() => {
      const live = Array.from(navigator.getGamepads?.() ?? []).find(
        (p) => p?.id === padId && p.connected && p.axes.length >= 2
      ) // the stick the tab lists, as useGamepads picks them
      if (!live) return
      const found = read(
        performance.now(),
        live.buttons.map((b) => b.pressed)
      )
      if (found === undefined) return
      clearInterval(timer)
      bind.current(name, found)
      setDetecting(null)
      setBaseline(null)
    }, 8)
    return () => clearInterval(timer)
  }, [detecting, baseline, padId]) // eslint-disable-line react-hooks/exhaustive-deps

  const axisOptions = Array.from({ length: axisCount }, (_, i) => String(i))
  const buttonOptions = Array.from({ length: buttonCount }, (_, i) => String(i))

  const [query, setQuery] = useState('')
  const hunt = query.trim().toLowerCase()
  // The same caps the pickers show ("Axis 3", "Button 5"), so searching for
  // what a stick's button is called finds the control it drives - the Keys tab
  // matches its key caps the same way. The variable HAS to be `i` for the macro
  // to reuse the msgid the pickers already ship.
  const cap = (kind: 'axis' | 'button', mapped: string) => {
    if (kind === 'button') {
      const { index, hold } = slot(mapped)
      const i = String(index + 1)
      return hold ? t`Button ${i} hold` : t`Button ${i}`
    }
    const i = String(Number(mapped.replace('-', '')) + 1)
    return t`Axis ${i}`
  }
  const shows = (
    label: MessageDescriptor,
    mapped: string,
    kind: 'axis' | 'button'
  ) =>
    !hunt ||
    i18n._(label).toLowerCase().includes(hunt) ||
    (mapped !== '' && cap(kind, mapped).toLowerCase().includes(hunt))
  const axisHits = AXIS_ROWS.filter((row) =>
    shows(row.label, axes[row.id] ?? '', 'axis')
  )
  const collective = helicopters() && shows(COLLECTIVE, '', 'axis')
  const buttonHits = BUTTON_ROWS.filter(
    (row) => offered(row) && shows(row.label, buttons[row.id] ?? '', 'button')
  )
  // By button: each of the stick's buttons, and any past them a control is
  // still on, found by its cap or by a control it works
  const pickable = BUTTON_ROWS.filter(offered)
  const named = (id: string) =>
    i18n._(pickable.find((row) => row.id === id)!.label)
  const buttonIndexes = Array.from(
    { length: Math.max(buttonCount, reach(buttons)) },
    (_, index) => index
  ).filter(
    (index) =>
      !hunt ||
      cap('button', String(index)).toLowerCase().includes(hunt) ||
      [false, true].some((hold) =>
        holding(buttons, pickable.map((row) => row.id), index, hold).some(
          (id) => named(id).toLowerCase().includes(hunt)
        )
      )
  )
  const buttonsShown =
    order === 'binding' ? buttonIndexes.length : buttonHits.length
  const listed: readonly Group[] = order === 'binding' ? [] : GROUP_ORDER

  return (
    <div className='space-y-4'>
      <div className='bg-background sticky top-0 z-10 flex items-center gap-2 pb-2'>
        <SearchBox query={query} onQuery={setQuery} />
        <OrderSwitch
          order={order}
          onOrder={onOrder}
          binding={t({ message: 'Button', context: 'sort order' })}
        />
      </div>
      {/* The device picker stays put while filtering: every mapping below it
          belongs to the selected stick, so hiding it would leave the results
          with nothing saying which device they are for. */}
      <section>
        <div className='flex items-center justify-between'>
          <SectionLabel>
            <Trans>Input hardware</Trans>
          </SectionLabel>
          {active !== '' && (
            <Badge
              variant='outline'
              className='text-muted-foreground font-mono text-[10px]'
            >
              {profileFor(active, pad?.mapping ?? '').name}
            </Badge>
          )}
          {/* What the DEVICE reports, beside what the app guessed it is. A
              binding the pad cannot reach is dropped in silence at the read,
              and without this line the two states that produce it - the pad is
              not sending it, or the app is not reading it - look identical. */}
          {pad && (
            <Badge
              variant='outline'
              className='text-muted-foreground font-mono text-[10px]'
            >
              {plural(axisCount, { one: '# axis', other: '# axes' })}
              {' · '}
              {plural(buttonCount, { one: '# button', other: '# buttons' })}
              {pad.mapping ? ` · ${pad.mapping}` : ''}
            </Badge>
          )}
        </div>

        <div className='space-y-3'>
          {known.length ? (
            <Select value={active} onValueChange={(v) => set('joystick', v)}>
              <SelectTrigger className='w-full'>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {known.map((id) => (
                  <SelectItem key={id} value={id}>
                    {id.replace(/\s*\(Vendor:.*$/, '')}
                    {!pads.some((p) => p.id === id) && (
                      <>
                        {' ('}
                        <Trans>disconnected</Trans>
                        {')'}
                      </>
                    )}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          ) : (
            <div className='text-muted-foreground border-border rounded-lg border border-dashed p-3 text-center text-xs'>
              <Trans>
                No joystick detected — press any button on it to wake it up.
              </Trans>
            </div>
          )}

          <div className='flex items-center justify-between gap-2 pt-1'>
            <div className='flex shrink-0 gap-1.5'>
              <Button
                type='button'
                size='sm'
                variant='outline'
                className='gap-1 text-xs'
                disabled={active === ''}
                onClick={exportProfile}
              >
                <Download className='size-3.5' />
                <Trans>Export</Trans>
              </Button>
              <Button
                type='button'
                size='sm'
                variant='outline'
                className='gap-1 text-xs'
                disabled={active === ''}
                onClick={() => fileRef.current?.click()}
              >
                <Upload className='size-3.5' />
                <Trans>Import</Trans>
              </Button>
            </div>
            <input
              ref={fileRef}
              type='file'
              accept='application/json,.json'
              className='hidden'
              onChange={importProfile}
            />
          </div>
        </div>
      </section>

      <section hidden={axisHits.length === 0 && !collective}>
        <SectionLabel>
          <Trans>Axis calibration and mapping</Trans>
        </SectionLabel>

        <div className='space-y-2 text-xs'>
          {axisHits.map(({ id, label }) => {
            const value = axes[id] ?? ''
            const reversed = value.startsWith('-')
            const index = value.replace('-', '')
            const live = pad && index !== '' ? pad.axes[Number(index)] : null
            const vertical =
              PAIRS.has(id) && pad && index !== ''
                ? (pad.axes[Number(index) + 1] ?? null)
                : null
            return (
              <div
                key={id}
                className='flex items-center justify-between gap-3'
              >
                <span className='text-foreground w-24 shrink-0 font-medium'>
                  {i18n._(label)}
                </span>
                {live !== null &&
                  (LEVERS.has(id) ? (
                    <div className='bg-muted border-border relative h-2 min-w-16 flex-1 overflow-hidden rounded border'>
                      <div
                        className='absolute top-0 bottom-0 left-0 w-full origin-left rounded transition-transform duration-75'
                        style={{
                          transform: `scaleX(${((id === 'throttle') !== reversed ? 1 - live : live + 1) / 2})`,
                          background: 'var(--air-accent)',
                        }}
                      />
                    </div>
                  ) : PAIRS.has(id) ? (
                    <div className='flex min-w-24 flex-1 items-center gap-1.5'>
                      <span className='text-muted-foreground shrink-0 text-xs'>
                        ↔
                      </span>
                      <AxisMeter live={live} />
                      <span className='text-muted-foreground shrink-0 text-xs'>
                        ↕
                      </span>
                      {vertical !== null ? (
                        <AxisMeter live={vertical} />
                      ) : (
                        <div className='bg-muted/50 border-border h-2 min-w-12 flex-1 rounded border border-dashed' />
                      )}
                    </div>
                  ) : (
                    <AxisMeter live={live} />
                  ))}
                <div className='flex shrink-0 items-center gap-1.5'>
                  <Select
                    value={index === '' ? 'none' : index}
                    onValueChange={(v) =>
                      setAxis(id, v === 'none' ? '' : (reversed ? '-' : '') + v)
                    }
                  >
                    <SelectTrigger size='sm' className='h-8 min-w-24 text-xs'>
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value='none'>
                        <Trans>None</Trans>
                      </SelectItem>
                      {axisOptions.map((option) => {
                        const i = String(Number(option) + 1)
                        return (
                          <SelectItem key={option} value={option}>
                            <Trans>Axis {i}</Trans>
                          </SelectItem>
                        )
                      })}
                    </SelectContent>
                  </Select>
                  {/* Bound, and past the end of what the pad reports: the read
                      drops it without a word (engine.ts), and an empty picker
                      reads as UNBOUND, which is the wrong repair. Only with a
                      pad ATTACHED - the counts fall back to 10/24 without one,
                      which is a guess, not a report, and must not accuse. */}
                  {pad && !reaches(index, axisCount, PAIRS.has(id)) && (
                    <Badge
                      variant='outline'
                      className='border-destructive/50 text-destructive shrink-0 text-[10px]'
                    >
                      <Trans>Not on this device</Trans>
                    </Badge>
                  )}
                  {!PAIRS.has(id) && index !== '' && (
                    <Button
                      type='button'
                      size='sm'
                      variant='outline'
                      aria-pressed={reversed}
                      className={[
                        'h-8 px-2 text-xs',
                        reversed ? 'bg-primary/10 text-primary' : '',
                      ].join(' ')}
                      title={t`Reversed`}
                      onClick={() => setAxis(id, (reversed ? '' : '-') + index)}
                    >
                      ⇄
                    </Button>
                  )}
                  <Button
                    type='button'
                    size='sm'
                    variant='outline'
                    className='h-8 min-w-16 text-xs'
                    disabled={!pad}
                    onClick={() => {
                      setBaseline(null)
                      setDetecting(
                        detecting === 'axis:' + id ? null : 'axis:' + id
                      )
                    }}
                  >
                    {detecting === 'axis:' + id ? (
                      <Trans>Move…</Trans>
                    ) : (
                      <Trans>Detect</Trans>
                    )}
                  </Button>
                </div>
              </div>
            )
          })}
          {collective && (
            <div className='flex items-center justify-between gap-3'>
              <Label
                htmlFor='collective'
                className='text-foreground cursor-pointer text-xs font-medium'
              >
                {i18n._(COLLECTIVE)}
              </Label>
              <Switch
                id='collective'
                checked={config.collective !== false}
                onCheckedChange={(v) => set('collective', v)}
              />
            </div>
          )}
        </div>
      </section>

      <section hidden={buttonsShown === 0}>
        <SectionLabel>
          <Trans>Button mappings</Trans>
        </SectionLabel>

        {order === 'binding' && (
          <ButtonList
            buttons={buttons}
            actions={pickable}
            indexes={buttonIndexes}
            count={pad ? buttonCount : null}
            live={pad?.buttons ?? null}
            onButtons={(next) => store(axes, next)}
          />
        )}
        <div className='space-y-4'>
          {listed.map((group) => {
            const rows = buttonHits.filter((r) => r.group === group)
            if (!rows.length) return null
            return (
              <div key={group} className='space-y-1.5'>
                <div className='text-muted-foreground text-xs font-semibold'>
                  {GROUP_TITLES[group]}
                </div>
                <div className='grid gap-2 text-xs sm:grid-cols-2'>
                  {rows.map(({ id, label }) => {
                    const value = buttons[id] ?? ''
                    const held =
                      pad &&
                      value
                        .split(',')
                        .some((part) => pad.buttons[slot(part).index])
                    return (
                      <div
                        key={id}
                        className='flex items-center justify-between gap-2'
                      >
                        <span
                          className={
                            held
                              ? 'text-primary font-bold'
                              : 'text-foreground font-medium'
                          }
                        >
                          {i18n._(label)}
                        </span>
                        <div className='flex shrink-0 items-center gap-1'>
                          <Select
                            value={value === '' ? 'none' : value}
                            onValueChange={(v) =>
                              setButton(id, v === 'none' ? '' : v)
                            }
                          >
                            <SelectTrigger
                              size='sm'
                              className='h-7 min-w-20 px-2 text-xs'
                            >
                              <SelectValue />
                            </SelectTrigger>
                            <SelectContent>
                              <SelectItem value='none'>
                                <Trans>None</Trans>
                              </SelectItem>
                              {buttonOptions.map((option) => {
                                const i = String(Number(option) + 1)
                                return (
                                  <Fragment key={option}>
                                    <SelectItem value={option}>
                                      <Trans>Button {i}</Trans>
                                    </SelectItem>
                                    {!LEVELS.has(id) && (
                                      <SelectItem value={`${option}:hold`}>
                                        <Trans>Button {i} hold</Trans>
                                      </SelectItem>
                                    )}
                                  </Fragment>
                                )
                              })}
                            </SelectContent>
                          </Select>
                          {pad && !reaches(value, buttonCount) && (
                            <Badge
                              variant='outline'
                              className='border-destructive/50 text-destructive shrink-0 text-[10px]'
                            >
                              <Trans>Not on this device</Trans>
                            </Badge>
                          )}
                          <Button
                            type='button'
                            size='sm'
                            variant='outline'
                            className='h-7 px-2 text-xs'
                            disabled={!pad}
                            onClick={() => {
                              setBaseline(null)
                              setDetecting(
                                detecting === 'button:' + id
                                  ? null
                                  : 'button:' + id
                              )
                            }}
                          >
                            {detecting === 'button:' + id ? (
                              <Trans>Press…</Trans>
                            ) : (
                              <Trans>Detect</Trans>
                            )}
                          </Button>
                        </div>
                      </div>
                    )
                  })}
                </div>
              </div>
            )
          })}
        </div>
      </section>

      {axisHits.length === 0 && !collective && buttonsShown === 0 && (
        <NoMatch query={query} />
      )}
    </div>
  )
}

const VOLUME_ROWS: { id: string; label: ReactNode }[] = [
  { id: 'master', label: <Trans>Master volume</Trans> },
  { id: 'engine', label: <Trans>Engine</Trans> },
  { id: 'aircraft', label: <Trans>Wind</Trans> },
  { id: 'weapons', label: <Trans>Weapons</Trans> },
  { id: 'environment', label: <Trans>Ambient</Trans> },
  { id: 'alerts', label: <Trans>Alerts</Trans> },
]

function SoundPanel({
  config,
  set,
}: {
  config: MissionConfig
  set: (key: string, value: MissionConfig[string]) => void
}) {
  const volume = {
    ...DEFAULT_CONFIG.volume,
    ...((config.volume ?? {}) as Record<string, number>),
  }
  const sound = config.sound !== false
  const masterVolumeId = useId()
  return (
    <div className='space-y-4'>
      <SwitchRow
        id='sound'
        label={<Trans>Enable sound</Trans>}
        checked={sound}
        onChange={(v) => set('sound', v)}
      />

      <SectionLabel id={masterVolumeId}>
        <Trans>Master volume</Trans>
      </SectionLabel>
      <div
        className={[
          'flex items-center gap-4 p-3',
          sound ? '' : 'opacity-50',
        ].join(' ')}
      >
        <Slider
          aria-labelledby={masterVolumeId}
          value={[volume.master]}
          min={0}
          max={100}
          step={5}
          disabled={!sound}
          className='flex-1'
          onValueChange={([master]) => set('volume', { ...volume, master })}
        />
        <span
          className='text-foreground bg-muted border-border rounded border px-1.5 py-0.5 font-mono text-xs font-semibold tabular-nums'
          style={{ fontFamily: 'var(--air-mono)' }}
        >
          {volume.master}%
        </span>
      </div>

      <SectionLabel>
        <Trans>Volumes</Trans>
      </SectionLabel>
      <div className='grid gap-3 sm:grid-cols-2'>
        {VOLUME_ROWS.filter((r) => r.id !== 'master').map(({ id, label }) => (
          <SliderRow
            key={id}
            label={label}
            value={volume[id]}
            min={0}
            max={100}
            step={5}
            decimals={0}
            suffix='%'
            disabled={!sound}
            onChange={(v) => set('volume', { ...volume, [id]: v })}
          />
        ))}
      </div>
    </div>
  )
}

// Both mapping tabs are long lists of one-line controls, so both get the same
// box. It is sticky at the top of the scroll region: on the Keys tab the match
// can be forty rows down, and a filter you cannot see while reading the result
// looks like the app has lost half its controls.
function SearchBox({
  query,
  onQuery,
}: {
  query: string
  onQuery: (query: string) => void
}) {
  const { t } = useLingui()
  return (
    // Logical inset and padding, not left/right: air ships nine RTL locales
    // (ar, ckb, fa, he, ku, ps, sd, ur, yi) and lib/web flips the document
    // direction for them, so a physical `left-2.5` puts the magnifier on top of
    // the Arabic text and the clear button where the magnifier belongs. Same
    // ps-9 the other apps' search fields use. It takes the row it shares with
    // the order switch.
    <div className='relative min-w-0 flex-1'>
      <Search className='text-muted-foreground pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2' />
      <Input
        value={query}
        placeholder={t`Search controls`}
        aria-label={t`Search controls`}
        className='ps-9'
        onChange={(e) => onQuery(e.target.value)}
      />
      {query !== '' && (
        <IconButton
          type='button'
          variant='ghost'
          label={t`Clear`}
          className='text-muted-foreground hover:text-foreground absolute end-1 top-1/2 size-7 -translate-y-1/2'
          onClick={() => onQuery('')}
        >
          <X className='size-4' />
        </IconButton>
      )}
    </div>
  )
}

// Nothing matched the filter, on either mapping tab.
function NoMatch({ query }: { query: string }) {
  return (
    <p className='text-muted-foreground py-6 text-center text-sm'>
      <Trans>No control matches “{query}”.</Trans>
    </p>
  )
}

export function KeysPanel({
  config,
  set,
  order,
  onOrder,
}: {
  config: MissionConfig
  set: (key: string, value: MissionConfig[string]) => void
  order: Order
  onOrder: (order: Order) => void
}) {
  const { t } = useLingui()
  const { i18n } = useI18n()
  const { formatList } = useFormat()
  const overrides = (config.keys ?? {}) as Record<string, string>
  const [arming, setArming] = useState<string | null>(null)
  // The actions a rebind took the key away from (rebind, lib/config.ts).
  // Taking it is right - two controls on one chord is worse - but it used to
  // happen in silence, and the row that lost its key is usually scrolled off
  // screen.
  const [taken, setTaken] = useState<{
    from: string[]
    chord: string
  } | null>(null)
  const [query, setQuery] = useState('')
  const current = (id: string) => overrides[id] ?? KEY_DEFAULTS[id]
  useEffect(() => {
    if (!arming) return
    const capture = (e: KeyboardEvent) => {
      e.preventDefault()
      e.stopPropagation()
      if (e.code === 'Escape') {
        setArming(null)
        return
      }
      if (/^(Shift|Control|Alt|Meta)/.test(e.code)) return
      const chord = (e.shiftKey ? 'Shift+' : '') + e.code
      // the character the key types, for a control bound by character: an AltGr, Alt, Control or Meta chord types none the chord keeps
      const typed =
        // eslint-disable-next-line lingui/no-unlocalized-strings -- a KeyboardEvent modifier's name, not text
        e.altKey || e.ctrlKey || e.metaKey || e.getModifierState('AltGraph') ? undefined : e.key
      const next = rebind(overrides, arming, chord, typed)
      set('keys', next.keys)
      // a control this page does not offer is not named as having lost its key
      const told = next.taken.filter(
        (id) => !KEY_ROWS.some((row) => row.id === id && !offered(row))
      )
      setTaken(told.length ? { from: told, chord } : null)
      setArming(null)
    }
    window.addEventListener('keydown', capture, { capture: true })
    return () =>
      window.removeEventListener('keydown', capture, { capture: true })
  }, [arming]) // eslint-disable-line react-hooks/exhaustive-deps

  const hunt = query.trim().toLowerCase()
  const found = (row: Row) =>
    !hunt ||
    i18n._(row.label).toLowerCase().includes(hunt) ||
    pretty(current(row.id)).toLowerCase().includes(hunt) // a player looking for what sits on a key searches the CAP, not the action's name
  const hits = KEY_ROWS.filter((row) => offered(row) && found(row))
  // BUTTON_ROWS too, and a fallback below for the handful of actions the engine
  // knows that neither tab lists: naming nothing is how this went silent in the
  // first place.
  const lost = (taken?.from ?? []).map((id) =>
    [...KEY_ROWS, ...BUTTON_ROWS].find((r) => r.id === id)
  )
  const named = lost.every(Boolean) ? (lost as Row[]) : []
  const listed: readonly Group[] = order === 'binding' ? [] : GROUP_ORDER

  return (
    <div className='space-y-4'>
      <div className='bg-background sticky top-0 z-10 space-y-2 pb-2'>
        <div className='flex items-center gap-2'>
          <SearchBox query={query} onQuery={setQuery} />
          <OrderSwitch
            order={order}
            onOrder={onOrder}
            binding={t({ message: 'Key', context: 'sort order' })}
          />
        </div>
        {taken && (
          <div className='flex items-start gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 p-2.5 text-xs text-amber-600'>
            <TriangleAlert className='mt-0.5 size-4 shrink-0' />
            <span className='flex-1'>
              {named.length === 1 ? (
                <Trans>
                  {pretty(taken.chord)} was on {i18n._(named[0].label)}, which
                  is now unbound.
                </Trans>
              ) : named.length > 1 ? (
                <Trans>
                  {pretty(taken.chord)} was on{' '}
                  {formatList(named.map((row) => i18n._(row.label)))}, which are
                  now unbound.
                </Trans>
              ) : (
                <Trans>
                  {pretty(taken.chord)} was already taken, and that control is
                  now unbound.
                </Trans>
              )}
            </span>
            <IconButton
              type='button'
              variant='ghost'
              label={t`Dismiss`}
              className='size-5 shrink-0'
              onClick={() => setTaken(null)}
            >
              <X className='size-3.5' />
            </IconButton>
          </div>
        )}
      </div>
      {order === 'binding' ? (
        <KeyList
          overrides={overrides}
          query={query}
          onKeys={(next) => set('keys', next)}
        />
      ) : (
        hits.length === 0 && <NoMatch query={query} />
      )}
      {listed.map((group) => {
        const rows = hits.filter((r) => r.group === group)
        if (!rows.length) return null
        return (
          <section key={group}>
            <SectionLabel>{GROUP_TITLES[group]}</SectionLabel>

            <div>
              <div className='grid gap-2 text-xs sm:grid-cols-2'>
                {rows.map(({ id, label }) => (
                  <div
                    key={id}
                    className='flex items-center justify-between gap-2'
                  >
                    <span className='text-foreground font-medium'>
                      {i18n._(label)}
                    </span>
                    <span className='flex items-center gap-1'>
                      {arming === id ? (
                        <span className='text-primary animate-pulse font-mono text-xs font-semibold'>
                          <Trans>Press a key…</Trans>
                        </span>
                      ) : (
                        <Key>{pretty(current(id))}</Key>
                      )}
                      <Button
                        type='button'
                        size='sm'
                        variant='ghost'
                        className='h-7 px-2 text-xs'
                        onClick={() => setArming(arming === id ? null : id)}
                      >
                        {arming === id ? (
                          <Trans>Cancel</Trans>
                        ) : (
                          <Trans>Set</Trans>
                        )}
                      </Button>
                      {current(id) !== 'None' && (
                        <Button
                          type='button'
                          size='sm'
                          variant='ghost'
                          className='text-muted-foreground hover:text-destructive h-7 w-7 p-0 text-xs'
                          title={t`None`}
                          onClick={() =>
                            set('keys', { ...overrides, [id]: 'None' })
                          }
                        >
                          ✕
                        </Button>
                      )}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </section>
        )
      })}
    </div>
  )
}

// OrderSwitch picks the mapping tabs' view: by function, or key by key or
// button by button (binding names the tab's key or button). One choice for
// both tabs, kept between visits.
function OrderSwitch({
  order,
  onOrder,
  binding,
}: {
  order: Order
  onOrder: (order: Order) => void
  binding: string
}) {
  const { t } = useLingui()
  return (
    <Segmented<Order>
      value={order === 'binding' ? 'binding' : 'function'}
      onChange={onOrder}
      className='w-auto shrink-0'
      options={[
        {
          value: 'function',
          label: t({ message: 'Function', context: 'sort order' }),
        },
        { value: 'binding', label: binding },
      ]}
    />
  )
}

// KeyList is the Keys tab by key: each key a control is on, with the control
// it works alone and with Shift, each chosen from a list. A key stays listed
// once a choice here moves its controls off it, so the rows do not jump under
// the pointer, until the tab is next opened. Add key lists any other key the
// keyboard has, read from a press of it.
function KeyList({
  overrides,
  query,
  onKeys,
}: {
  overrides: Record<string, string>
  query: string
  onKeys: (keys: Record<string, string>) => void
}) {
  const { i18n } = useI18n()
  const [kept, setKept] = useState<string[]>([])
  const [adding, setAdding] = useState(false)
  // the key Add key last read, a fresh object each press so a key read twice
  // is brought into view twice
  const [found, setFound] = useState<{ name: string } | null>(null)
  const list = useRef<HTMLDivElement>(null)
  const actions = KEY_ROWS.filter(offered)
  const current = (id: string) => overrides[id] ?? KEY_DEFAULTS[id]
  const on = (chord: string) =>
    actions.filter((row) => current(row.id) === chord).map((row) => row.id)
  const listed = used([...kept, ...actions.map((row) => current(row.id))])
  const choose = (chord: string, action: string | null) => {
    setKept(listed)
    if (action) {
      onKeys(rebind(overrides, action, chord).keys)
      return
    }
    const next = { ...overrides }
    for (const id of on(chord)) next[id] = 'None'
    onKeys(next)
  }
  useEffect(() => {
    if (!adding) return
    const capture = (e: KeyboardEvent) => {
      e.preventDefault()
      e.stopPropagation()
      if (e.code === 'Escape') {
        setAdding(false)
        return
      }
      if (!e.code || /^(Shift|Control|Alt|Meta)/.test(e.code)) return
      // the key that types a character a control is bound by is that
      // control's row, as the Set capture binds it (rebind)
      const plain =
        // eslint-disable-next-line lingui/no-unlocalized-strings -- a KeyboardEvent modifier's name, not text
        !(e.shiftKey || e.altKey || e.ctrlKey || e.metaKey || e.getModifierState('AltGraph'))
      const name = plain && listed.includes(e.key) ? e.key : e.code
      setKept((before) => [...before, name])
      setFound({ name })
      setAdding(false)
    }
    window.addEventListener('keydown', capture, { capture: true })
    return () =>
      window.removeEventListener('keydown', capture, { capture: true })
  }, [adding]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!found) return
    const row = list.current?.querySelector<HTMLElement>(
      `[data-key="${CSS.escape(found.name)}"]`
    )
    row?.scrollIntoView({ block: 'center' })
    row
      ?.querySelector<HTMLElement>('[role=combobox]')
      ?.focus({ preventScroll: true })
  }, [found])
  const hunt = query.trim().toLowerCase()
  const rows = listed.filter(
    (name) =>
      !hunt ||
      name === found?.name || // the key just added, whatever the search
      chords(name).some(
        (chord) =>
          pretty(chord).toLowerCase().includes(hunt) ||
          on(chord).some((id) =>
            i18n
              ._(actions.find((row) => row.id === id)!.label)
              .toLowerCase()
              .includes(hunt)
          )
      )
  )
  return (
    <div className='space-y-2'>
      {rows.length === 0 && <NoMatch query={query} />}
      {/* One grid for every row, each row a subgrid of it, so each column of
          caps takes the widest cap in it and the lists line up */}
      <div
        ref={list}
        className='grid grid-cols-[auto_minmax(0,1fr)_auto_minmax(0,1fr)] gap-x-3 gap-y-2 text-xs'
      >
        {rows.map((name) => (
          <div
            key={name}
            data-key={name}
            className='col-span-4 grid grid-cols-subgrid items-center'
          >
            {chords(name).map((chord) => (
              <Fragment key={chord}>
                <span>
                  <Key>{pretty(chord)}</Key>
                </span>
                <ControlPicker
                  label={pretty(chord)}
                  actions={actions}
                  chosen={on(chord)}
                  onChoose={(action) => choose(chord, action)}
                />
              </Fragment>
            ))}
          </div>
        ))}
      </div>
      <div className='flex items-center gap-2 text-xs'>
        <Button
          type='button'
          size='sm'
          variant='outline'
          className='h-7 px-2 text-xs'
          onClick={() => setAdding(!adding)}
        >
          {adding ? (
            <Trans>Cancel</Trans>
          ) : (
            <Trans context='keyboard'>Add key</Trans>
          )}
        </Button>
        {adding && (
          <span className='text-primary animate-pulse font-mono font-semibold'>
            <Trans>Press a key…</Trans>
          </span>
        )}
      </div>
    </div>
  )
}

// ButtonList is the Joystick tab by button: each of the stick's buttons, and
// any past them a control is still on, with the controls it works pressed and
// held. A button's name lights while it is down.
function ButtonList({
  buttons,
  actions,
  indexes,
  count,
  live,
  onButtons,
}: {
  buttons: Record<string, string>
  actions: Row[]
  indexes: number[]
  count: number | null
  live: boolean[] | null
  onButtons: (buttons: Record<string, string>) => void
}) {
  const { t } = useLingui()
  // a control worked for as long as its button is down takes no hold (LEVELS)
  const holds = actions.filter((row) => !LEVELS.has(row.id))
  return (
    <div className='grid gap-2 text-xs'>
      {indexes.map((index) => {
        // `i`, so the macro reuses the pickers' msgids
        const i = String(index + 1)
        const down = !!live?.[index]
        const pick = (hold: boolean, action: string | null) =>
          onButtons(
            action
              ? assign(buttons, action, hold ? `${index}:hold` : String(index))
              : release(buttons, index, hold)
          )
        return (
          <div
            key={index}
            data-button={index}
            className='flex items-center gap-3'
          >
            <span
              className={`w-20 shrink-0 ${
                down ? 'text-primary font-bold' : 'text-foreground font-medium'
              }`}
            >
              {t`Button ${i}`}
            </span>
            <ControlPicker
              label={t`Button ${i}`}
              actions={actions}
              chosen={holding(
                buttons,
                actions.map((row) => row.id),
                index,
                false
              )}
              onChoose={(action) => pick(false, action)}
            />
            <span className='text-muted-foreground shrink-0'>
              {t({ message: 'Hold', context: 'button press' })}
            </span>
            <ControlPicker
              label={t`Button ${i} hold`}
              actions={holds}
              chosen={holding(
                buttons,
                holds.map((row) => row.id),
                index,
                true
              )}
              onChoose={(action) => pick(true, action)}
            />
            {count !== null && index >= count && (
              <Badge
                variant='outline'
                className='border-destructive/50 text-destructive shrink-0 text-[10px]'
              >
                <Trans>Not on this device</Trans>
              </Badge>
            )}
          </div>
        )
      })}
    </div>
  )
}

// ControlPicker chooses the control a key or a button works, by function. Its
// list is drawn only while open: Radix draws a closed Select's items too, to
// find the chosen one's text, and the Keys tab holds over a hundred of these,
// so the trigger names the choice itself. Two controls share some keys and
// buttons by design (SHARED, PARTNERS in lib/config.ts), and both are named.
function ControlPicker({
  label,
  actions,
  chosen,
  onChoose,
}: {
  label: string
  actions: Row[]
  chosen: string[]
  onChoose: (action: string | null) => void
}) {
  const { i18n } = useI18n()
  const { formatList } = useFormat()
  const [open, setOpen] = useState(false)
  const names = chosen.map((id) =>
    i18n._(actions.find((row) => row.id === id)!.label)
  )
  return (
    <Select
      open={open}
      onOpenChange={setOpen}
      value={chosen[0] ?? 'none'}
      onValueChange={(value) => onChoose(value === 'none' ? null : value)}
    >
      <SelectTrigger
        size='sm'
        aria-label={label}
        className='h-7 w-full min-w-0 flex-1 px-2 text-xs'
      >
        <SelectValue>
          {names.length ? formatList(names) : <Trans>None</Trans>}
        </SelectValue>
      </SelectTrigger>
      <SelectContent>
        {open && (
          <>
            <SelectItem value='none'>
              <Trans>None</Trans>
            </SelectItem>
            {GROUP_ORDER.map((group) => {
              const rows = actions.filter((row) => row.group === group)
              if (!rows.length) return null
              return (
                <SelectGroup key={group}>
                  <SelectLabel>{GROUP_TITLES[group]}</SelectLabel>
                  {rows.map((row) => (
                    <SelectItem key={row.id} value={row.id}>
                      {i18n._(row.label)}
                    </SelectItem>
                  ))}
                </SelectGroup>
              )
            })}
          </>
        )}
      </SelectContent>
    </Select>
  )
}

function Key({ children }: { children: ReactNode }) {
  return (
    <kbd className='bg-muted text-foreground border-border inline-flex items-center justify-center rounded border px-1.5 py-0.5 font-mono text-[11px] leading-none font-semibold shadow-2xs'>
      {children}
    </kbd>
  )
}

function GraphicsPanel({
  config,
  set,
  onChange,
}: {
  config: MissionConfig
  set: <K extends keyof MissionConfig>(key: K, value: MissionConfig[K]) => void
  onChange: (config: MissionConfig) => void
}) {
  const active = graphicsPreset(config)
  const presets: { id: GraphicsPreset; label: ReactNode }[] = [
    { id: 'low', label: <Trans>Low</Trans> },
    { id: 'med', label: <Trans context='quality level'>Medium</Trans> },
    { id: 'high', label: <Trans>High</Trans> },
    { id: 'ultra', label: <Trans>Ultra</Trans> },
  ]

  return (
    <div className='space-y-4'>
      <section>
        <SectionLabel>
          <Trans>Graphics preset</Trans>
        </SectionLabel>

        <div>
          <div className='grid grid-cols-2 gap-2 sm:grid-cols-4'>
            {presets.map((p) => (
              <Button
                key={p.id}
                type='button'
                variant='outline'
                aria-pressed={active === p.id}
                size='sm'
                className={[
                  'text-xs font-semibold',
                  active === p.id ? 'bg-primary/10 text-primary' : '',
                ].join(' ')}
                onClick={() =>
                  onChange({ ...config, ...GRAPHICS_PRESETS[p.id] })
                }
              >
                {p.label}
              </Button>
            ))}
          </div>
        </div>
      </section>

      <section>
        <SectionLabel>
          <Trans>Detail</Trans>
        </SectionLabel>

        <div>
          <div className='grid gap-1 sm:grid-cols-2'>
            <SliderRow
              label={<Trans>Resolution</Trans>}
              value={config.render_scale}
              min={0.4}
              max={2}
              step={0.1}
              decimals={1}
              suffix='×'
              onChange={(v) => set('render_scale', v)}
            />
            <SliderRow
              label={<Trans>Exterior detail</Trans>}
              value={config.exterior_detail}
              min={1}
              max={6}
              step={1}
              onChange={(v) => set('exterior_detail', v)}
            />
            <SliderRow
              label={<Trans>Effects detail</Trans>}
              value={config.effects_quality}
              min={0}
              max={3}
              step={1}
              onChange={(v) => set('effects_quality', v)}
            />
            <SliderRow
              label={<Trans>Ocean detail</Trans>}
              value={config.ocean_segments}
              min={64}
              max={512}
              step={32}
              onChange={(v) => set('ocean_segments', v)}
            />
          </div>
        </div>
      </section>

      <section>
        <SectionLabel>
          <Trans>Effects</Trans>
        </SectionLabel>

        <div>
          <div className='grid gap-1 sm:grid-cols-2'>
            <SwitchRow
              id='dyn_res'
              tight
              label={<Trans>Dynamic resolution</Trans>}
              checked={config.dyn_res}
              onChange={(v) => set('dyn_res', v)}
            />
            <SwitchRow
              id='shadows'
              tight
              label={<Trans>Shadows</Trans>}
              checked={config.shadows}
              onChange={(v) => set('shadows', v)}
            />
            <SwitchRow
              id='afterburner'
              tight
              label={<Trans>Afterburner</Trans>}
              checked={config.afterburner}
              onChange={(v) => set('afterburner', v)}
            />
            <SwitchRow
              id='tracers'
              tight
              label={<Trans>Tracers</Trans>}
              checked={config.tracers}
              onChange={(v) => set('tracers', v)}
            />
            <SwitchRow
              id='framerate'
              tight
              label={<Trans>Framerate counter</Trans>}
              checked={config.framerate}
              onChange={(v) => set('framerate', v)}
            />
          </div>
        </div>
      </section>
    </div>
  )
}

function GeneralPanel({
  config,
  set,
}: {
  config: MissionConfig
  set: <K extends keyof MissionConfig>(key: K, value: MissionConfig[K]) => void
}) {
  const identity = useIdentityName()
  const [text, setText] = useState(config.callsign)
  useEffect(() => setText(config.callsign), [config.callsign])
  const seeded = useRef(Boolean(config.callsign))
  useEffect(() => {
    if (seeded.current || config.callsign || !identity) return
    seeded.current = true
    set('callsign', identity)
  }, [config.callsign, identity, set])

  return (
    <div className='space-y-4'>
      <div className='flex items-center justify-between gap-4 px-3 py-1'>
        <Label
          htmlFor='callsign'
          className='text-card-foreground text-sm font-medium'
        >
          <Trans>Callsign</Trans>
        </Label>
        <Input
          id='callsign'
          value={text}
          maxLength={32}
          className='max-w-sm font-mono'
          onChange={(e) => {
            setText(e.target.value)
            set('callsign', e.target.value)
          }}
        />
      </div>

      <div className='flex items-center justify-between gap-4 px-3 py-1'>
        <Label
          htmlFor='registration'
          className='text-card-foreground text-sm font-medium'
        >
          <Trans context='aircraft'>Registration</Trans>
        </Label>
        <Input
          id='registration'
          value={config.registration ?? ''}
          placeholder={REGISTRATION}
          maxLength={LONGEST}
          className='max-w-sm font-mono'
          onChange={(e) => set('registration', tidy(e.target.value))}
        />
      </div>

      <div>
        <SwitchRow
          id='record'
          tight
          label={<Trans>Record flights</Trans>}
          checked={config.record !== false}
          onChange={(v) => set('record', v)}
        />
      </div>

      {/* The create flight dialog shows this switch only until it is set;
          here it always shows. Unset reads as allowed. */}
      <div>
        <SwitchRow
          id='sharing'
          tight
          label={
            <Trans>
              Allow developers to read your flight recordings to improve the
              game
            </Trans>
          }
          checked={config.sharing !== false}
          onChange={(v) => set('sharing', v)}
        />
      </div>

      <div>
        <SwitchRow
          id='developer'
          tight
          label={<Trans>Development features</Trans>}
          checked={config.developer}
          onChange={(v) => set('developer', v)}
        />
      </div>

      {propellers() && (
        <div>
          <SwitchRow
            id='turning'
            tight
            label={<Trans>Propeller turning effects</Trans>}
            checked={config.turning !== false}
            onChange={(v) => set('turning', v)}
          />
        </div>
      )}

      {lettered() && (
        <div>
          <SwitchRow
            id='english'
            tight
            label={<Trans>Cockpit in English</Trans>}
            checked={config.english}
            onChange={(v) => set('english', v)}
          />
        </div>
      )}
    </div>
  )
}

export function SettingsDialog({
  open,
  onClose,
  config,
  onChange,
  tab,
  onTabChange,
  guarded,
}: {
  open: boolean
  onClose: () => void
  config: MissionConfig
  onChange: (config: MissionConfig) => void
  tab: string
  onTabChange: (tab: string) => void
  guarded?: boolean
}) {
  const set = <K extends keyof MissionConfig>(
    key: K,
    value: MissionConfig[K]
  ) => onChange({ ...config, [key]: value })
  const identity = useIdentityName()
  const { t } = useLingui()
  // The order the Joystick and Keys tabs list controls in, read as the dialog
  // opens, before either tab can be reached
  const [order, setOrder] = useShellStorage<Order>(ORDER_STORAGE, 'function')

  return (
    // steady: the five tabs differ wildly in height (General is a handful of
    // rows, Keys is sixty), and without a fixed frame the dialog jumped and
    // moved the tab strip out from under the pointer on every switch.
    <MenuDialog
      open={open}
      onClose={onClose}
      guarded={guarded}
      steady
      title={<Trans>Settings</Trans>}
      footer={
        <div className='flex items-center justify-between'>
          <Button
            type='button'
            variant='ghost'
            size='sm'
            className='text-muted-foreground hover:text-foreground gap-1.5 text-xs'
            onClick={() => {
              const fields = TAB_FIELDS[tab] ?? Object.keys(DEFAULT_CONFIG)
              const next = { ...config }
              for (const field of fields) {
                // A field this tab lists but DEFAULT_CONFIG does not declare has
                // no default to reset TO, and assigning undefined is worse than
                // doing nothing: JSON.stringify drops the key, config/save
                // upserts only what arrives, and the stored row silently keeps
                // its old value while the switch shows the opposite (#116).
                // Leave it alone instead.
                if (DEFAULT_CONFIG[field] === undefined) continue
                next[field] = DEFAULT_CONFIG[field]
              }
              if (next.callsign === '' && identity) next.callsign = identity
              onChange(next)
            }}
          >
            <RotateCcw className='size-3.5' />
            <Trans>Reset</Trans>
          </Button>
          <Button className='min-w-28 gap-1.5 font-semibold' onClick={onClose}>
            <Check className='size-4' />
            <Trans>Done</Trans>
          </Button>
        </div>
      }
    >
      <Tabs
        variant='underline'
        value={tab}
        onValueChange={onTabChange}
        className='flex min-h-0 flex-1 flex-col space-y-4'
      >
        {/* Five tabs are wider than a phone. The strip scrolls on its own so
            the panel below does not slide sideways with it; the wrapper, not
            the list, scrolls so the active tab's underline is not clipped. */}
        <div className='[scrollbar-width:none] overflow-x-auto'>
          <TabsList aria-label={t`Settings`} className='w-max min-w-full'>
            <TabsTrigger value='general' className='gap-2'>
              <User className='size-4' />
              <span>
                <Trans>General</Trans>
              </span>
            </TabsTrigger>
            <TabsTrigger value='graphics' className='gap-2'>
              <Monitor className='size-4' />
              <span>
                <Trans>Graphics</Trans>
              </span>
            </TabsTrigger>
            <TabsTrigger value='sound' className='gap-2'>
              <Volume2 className='size-4' />
              <span>
                <Trans>Sound</Trans>
              </span>
            </TabsTrigger>
            <TabsTrigger value='controls' className='gap-2'>
              <Gamepad2 className='size-4' />
              <span>
                <Trans>Joystick</Trans>
              </span>
            </TabsTrigger>
            <TabsTrigger value='keys' className='gap-2'>
              <Keyboard className='size-4' />
              <span>
                <Trans>Keys</Trans>
              </span>
            </TabsTrigger>
          </TabsList>
        </div>
        <div className='min-h-0 flex-1 overflow-y-auto pr-1'>
          <TabsContent value='general'>
            <GeneralPanel config={config} set={set} />
          </TabsContent>
          <TabsContent value='graphics'>
            <GraphicsPanel config={config} set={set} onChange={onChange} />
          </TabsContent>
          <TabsContent value='sound'>
            <SoundPanel config={config} set={set} />
          </TabsContent>
          <TabsContent value='controls'>
            <JoystickPanel
              config={config}
              set={set}
              order={order}
              onOrder={setOrder}
            />
          </TabsContent>
          <TabsContent value='keys'>
            <KeysPanel
              config={config}
              set={set}
              order={order}
              onOrder={setOrder}
            />
          </TabsContent>
        </div>
      </Tabs>
    </MenuDialog>
  )
}
