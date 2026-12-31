// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { useEffect, useId, useState, type ReactNode } from 'react'
import { Trans, useLingui } from '@lingui/react/macro'
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
  isInShell,
  useFormat,
} from '@mochi/web'
import { Button } from '@mochi/web/components/ui/button'
import { Input } from '@mochi/web/components/ui/input'
import { Label } from '@mochi/web/components/ui/label'
import {
  ResponsiveDialog,
  ResponsiveDialogContent,
  ResponsiveDialogHeader,
  ResponsiveDialogTitle,
} from '@mochi/web/components/ui/responsive-dialog'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@mochi/web/components/ui/select'
import { Slider } from '@mochi/web/components/ui/slider'
import { Switch } from '@mochi/web/components/ui/switch'
import { Tabs, TabsList, TabsTrigger } from '@mochi/web/components/ui/tabs'
import { ArrowLeft, ChevronRight, type LucideIcon } from 'lucide-react'
import type { MissionConfig } from '../lib/config'
import { CLOUD_ICONS, DUEL_ICONS, TOD_ICONS } from './menu-icons'

// The front page's buttons, and the join page's servers (ServerList.tsx):
// compact cards, the icon beside the name. They are real buttons, so Enter and
// Space open them as any button does, and a button holds phrasing content only,
// so the parts are spans and the box is the Card's classes rather than a Card.
// Flight log is a real link instead (middle-click, open in a new tab), dressed
// the same.
export const TILE =
  'group bg-surface-1 text-card-foreground border-border hover:border-primary/40 hover:bg-hover focus-visible:border-ring focus-visible:ring-ring/50 flex cursor-pointer flex-row items-center gap-3 rounded-lg border-[length:var(--card-border-width)] px-3.5 py-3 text-start shadow-[var(--card-shadow)] transition-all outline-none focus-visible:ring-[3px]'

export function SectionLabel({
  id,
  children,
}: {
  id?: string
  children: ReactNode
}) {
  return (
    <div
      id={id}
      className='text-muted-foreground mt-4 mb-2 text-xs font-medium first:mt-0'
    >
      {children}
    </div>
  )
}

export function SliderRow({
  label,
  value,
  min,
  max,
  step,
  suffix,
  decimals = 0,
  tight,
  disabled,
  onChange,
}: {
  label: ReactNode
  value: number
  min: number
  max: number
  step: number
  suffix?: string
  decimals?: number
  tight?: boolean // trim the vertical padding where the row sits in a dense stack (the armament column)
  disabled?: boolean
  onChange: (value: number) => void
}) {
  // Through useFormat, not toFixed/String: a slider reading "1.5x" must read
  // "1,5x" for a French or German pilot like every other number in the menu.
  const { formatNumber } = useFormat()
  const display = formatNumber(value, decimals) + (suffix ?? '')
  const labelId = useId()
  return (
    <div
      className={[
        tight ? 'space-y-2 px-3 py-1' : 'space-y-2 p-3',
        disabled ? 'opacity-50' : '',
      ].join(' ')}
    >
      <div className='flex items-center justify-between text-sm'>
        <Label id={labelId} className='text-card-foreground font-medium'>
          {label}
        </Label>
        <span
          className='text-foreground bg-muted border-border rounded border px-1.5 py-0.5 font-mono text-xs font-semibold tabular-nums'
          style={{ fontFamily: 'var(--air-mono)' }}
        >
          {display}
        </span>
      </div>
      <Slider
        aria-labelledby={labelId}
        value={[value]}
        min={min}
        max={max}
        step={step}
        disabled={disabled}
        onValueChange={([v]) => onChange(v)}
      />
    </div>
  )
}

// SplitRow divides a whole between two loads with one slider (#233, the
// dispenser's chaff and flares): the track left of the thumb is the left load
// and the rest the right, so the thumb all the way right is all of the left
// one. Each is named with its count at its own end.
export function SplitRow({
  left,
  right,
  value,
  total,
  tight,
  disabled,
  onChange,
}: {
  left: ReactNode
  right: ReactNode
  value: number // the left load
  total: number
  tight?: boolean
  disabled?: boolean // nothing the slider sets would change the load
  onChange: (value: number) => void
}) {
  const { formatNumber } = useFormat()
  const labelId = useId()
  const count = (n: number) => (
    <span
      className='text-foreground bg-muted border-border rounded border px-1.5 py-0.5 font-mono text-xs font-semibold tabular-nums'
      style={{ fontFamily: 'var(--air-mono)' }}
    >
      {formatNumber(n)}
    </span>
  )
  return (
    <div className={tight ? 'space-y-2 px-3 py-1' : 'space-y-2 p-3'}>
      <div className='flex items-center justify-between gap-2 text-sm'>
        <span className='flex items-center gap-1.5'>
          <Label id={labelId} className='text-card-foreground font-medium'>
            {left}
          </Label>
          {count(value)}
        </span>
        <span className='flex items-center gap-1.5'>
          <span className='text-card-foreground font-medium'>{right}</span>
          {count(total - value)}
        </span>
      </div>
      <Slider
        aria-labelledby={labelId}
        value={[value]}
        min={0}
        max={total}
        step={1}
        disabled={disabled}
        onValueChange={([v]) => onChange(v)}
      />
    </div>
  )
}

// A number box that can actually be typed into. Clamping on every keystroke
// rewrote the value mid-entry: in a field with a floor of 1500, the first digit
// of 2000 became 1500, and emptying the box snapped it to a default. The draft
// keeps exactly what was typed and is only committed once it is a number the
// range allows, or on blur / Enter, where it is clamped.
export function NumberField({
  id,
  value,
  min,
  max,
  step,
  className,
  onChange,
}: {
  id?: string
  value: number
  min: number
  max: number
  step?: number
  className?: string
  onChange: (value: number) => void
}) {
  const [draft, setDraft] = useState(String(value))
  // The owner stays the source of truth: whatever it holds after a commit (or
  // after changing the value itself) is what the box shows.
  useEffect(() => setDraft(String(value)), [value])

  const settle = () => {
    const parsed = Number(draft)
    const next =
      draft.trim() === '' || !Number.isFinite(parsed)
        ? value
        : Math.max(min, Math.min(max, parsed))
    setDraft(String(next))
    if (next !== value) onChange(next)
  }

  return (
    <Input
      id={id}
      type='number'
      inputMode='numeric'
      min={min}
      max={max}
      step={step}
      value={draft}
      className={className}
      onChange={(e) => {
        const text = e.target.value
        setDraft(text)
        const parsed = Number(text)
        // Live only while the typed number is already inside the range; a
        // half-typed one waits for blur rather than being rewritten under the
        // cursor.
        if (
          text.trim() !== '' &&
          Number.isFinite(parsed) &&
          parsed >= min &&
          parsed <= max &&
          parsed !== value
        )
          onChange(parsed)
      }}
      onBlur={settle}
      onKeyDown={(e) => {
        if (e.key === 'Enter') settle()
      }}
    />
  )
}

export function SwitchRow({
  id,
  label,
  checked,
  tight,
  disabled,
  onChange,
}: {
  id: string
  label: ReactNode
  checked: boolean
  tight?: boolean // trim the vertical padding where the row sits in a dense stack
  disabled?: boolean
  onChange: (value: boolean) => void
}) {
  return (
    <div
      className={
        tight
          ? 'flex items-center justify-between gap-4 px-3 py-1'
          : 'flex items-center justify-between gap-4 p-3'
      }
    >
      <Label
        htmlFor={id}
        className='text-card-foreground cursor-pointer text-sm font-medium'
      >
        {label}
      </Label>
      <Switch
        id={id}
        checked={checked}
        disabled={disabled}
        onCheckedChange={onChange}
      />
    </div>
  )
}

export function MenuDialog({
  open,
  onClose,
  title,
  wide,
  steady,
  guarded,
  footer,
  children,
}: {
  open: boolean
  onClose: () => void
  title: ReactNode
  wide?: boolean
  steady?: boolean
  guarded?: boolean
  footer?: ReactNode
  children: ReactNode
}) {
  return (
    <ResponsiveDialog open={open} onOpenChange={(v) => !v && onClose()}>
      <ResponsiveDialogContent
        // No DialogDescription anywhere in this app: an explanatory line under
        // a dialog title is exactly what the client removed across the estate.
        // Saying so explicitly is what stops Radix warning on every open; the
        // alternative it suggests is to write the sentence back.
        aria-describedby={undefined}
        onInteractOutside={guarded ? (e) => e.preventDefault() : undefined}
        // Joined, not interpolated: prettier-plugin-tailwindcss trims the
        // whitespace inside a quoted class string, so a leading space carrying
        // the separator does not survive a reformat — which is how this became
        // `sm:max-w-4xlh-[...]`, one nonsense class, and the dialog fell back to
        // the default width.
        className={[
          wide ? 'sm:max-w-4xl' : 'sm:max-w-2xl',
          steady ? 'h-[min(53rem,calc(100svh-2rem))]' : '',
        ].join(' ')}
      >
        <ResponsiveDialogHeader className='border-border border-b pb-3'>
          <ResponsiveDialogTitle className='text-lg font-semibold tracking-tight'>
            {title}
          </ResponsiveDialogTitle>
        </ResponsiveDialogHeader>
        <div className='flex min-h-0 flex-1 flex-col overflow-y-auto pt-2'>
          {children}
        </div>
        {/* Outside the scroller: a footer holds the dialog's primary action,
            which must never scroll out of reach with the body. */}
        {footer && <div className='border-border border-t pt-2'>{footer}</div>}
      </ResponsiveDialogContent>
    </ResponsiveDialog>
  )
}

// MenuPage is a menu surface too large for a dialog: the whole screen, its
// title beside a way back to the menu, its content scrolling between, and its
// footer (the page's action) kept in view at the foot. Escape leaves it as it
// leaves a dialog, unless a list or menu open on the page takes it first.
// Drawn by the menu, whatever address shows it, so its action still runs
// inside the click that pressed it (fullscreen and audio need one).
export function MenuPage({
  open,
  onClose,
  title,
  footer,
  children,
}: {
  open: boolean
  onClose: () => void
  title: ReactNode
  footer?: ReactNode
  children: ReactNode
}) {
  const { t } = useLingui()
  useEffect(() => {
    if (!open) return
    const leave = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !e.defaultPrevented) onClose()
    }
    document.addEventListener('keydown', leave)
    return () => document.removeEventListener('keydown', leave)
  }, [open, onClose])
  if (!open) return null
  return (
    <div
      className={[
        'bg-background fixed inset-0 z-50 flex flex-col',
        // clear of the shell's menu, painted over the page's top corner
        isInShell() && 'md:ps-24',
      ]
        .filter(Boolean)
        .join(' ')}
    >
      <div className='min-h-0 flex-1 overflow-y-auto'>
        <div className='mx-auto w-full max-w-5xl p-6'>
          <div className='mb-6 flex items-center gap-3'>
            <Button
              type='button'
              variant='ghost'
              size='icon'
              aria-label={t`Back`}
              className='shrink-0'
              onClick={onClose}
            >
              <ArrowLeft className='size-4 shrink-0 rtl:rotate-180' />
            </Button>
            <h2 className='text-2xl font-semibold tracking-tight'>{title}</h2>
          </div>
          {children}
        </div>
      </div>
      {footer && (
        <div className='border-border border-t'>
          <div className='mx-auto w-full max-w-5xl px-6 py-4'>{footer}</div>
        </div>
      )}
    </div>
  )
}

// An option of the menu's choices: its label, and an icon if it has one
export interface Choice<T extends string> {
  value: T
  label: ReactNode
  chosen?: ReactNode // a Picker's closed control shows this in the label's place
  icon?: LucideIcon
  disabled?: boolean // a Picker lists it, greyed
}

// Segmented picks one of a few options, every one in view: full width unless
// the caller sizes it (className)
export function Segmented<T extends string>({
  value,
  onChange,
  options,
  className = 'w-full',
}: {
  value: T
  onChange: (value: T) => void
  options: Choice<T>[]
  className?: string
}) {
  return (
    <Tabs
      variant='segmented'
      value={value}
      onValueChange={(v) => onChange(v as T)}
      className={className}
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

// Picker is a select over a few options, each with its icon. A name too long for
// the control wraps rather than being cut off.
export function Picker<T extends string>({
  value,
  onChange,
  options,
}: {
  value: T
  onChange: (value: T) => void
  options: Choice<T>[]
}) {
  const { chosen, icon: Icon } = options.find((o) => o.value === value) ?? {}
  return (
    <Select value={value} onValueChange={(v) => onChange(v as T)}>
      <SelectTrigger className='w-full py-1.5 text-start whitespace-normal data-[size=default]:h-auto data-[size=default]:min-h-[var(--control-height-md)] *:data-[slot=select-value]:line-clamp-none *:data-[slot=select-value]:flex'>
        <SelectValue>
          {chosen ? (
            <>
              {Icon && <Icon />}
              {chosen}
            </>
          ) : undefined}
        </SelectValue>
      </SelectTrigger>
      <SelectContent className='max-w-(--radix-select-content-available-width)'>
        {options.map(({ value: v, label, icon: Icon, disabled }) => (
          <SelectItem key={v} value={v} disabled={disabled}>
            {Icon && <Icon />}
            {label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}

// Engagement picks a fight's engagement type (#358): the weapons both sides
// bring, and in a joust when they are free, which its list says and its closed
// control leaves out. An unknown one reads as the missile dogfight, as config.ts
// start_of reads it.
export function Engagement({
  value,
  onChange,
  joust,
}: {
  value: MissionConfig['duel']
  onChange: (value: MissionConfig['duel']) => void
  joust: boolean // an open or a teams match holds no weapons for a merge
}) {
  const names = {
    guns: <Trans>Gun dogfight</Trans>,
    merge: <Trans>Missile dogfight</Trans>,
    bvr: <Trans>Beyond visual range combat</Trans>,
  }
  return (
    <div className='space-y-1'>
      <Label className='text-muted-foreground text-xs font-medium'>
        <Trans>Engagement</Trans>
      </Label>
      <Picker
        value={value === 'guns' || value === 'bvr' ? value : 'merge'}
        onChange={onChange}
        options={[
          {
            value: 'guns',
            label: joust ? (
              <Trans>Gun dogfight, weapons disabled until merge</Trans>
            ) : (
              names.guns
            ),
            chosen: names.guns,
            icon: DUEL_ICONS.guns,
          },
          {
            value: 'merge',
            label: joust ? (
              <Trans>Missile dogfight, weapons disabled until merge</Trans>
            ) : (
              names.merge
            ),
            chosen: names.merge,
            icon: DUEL_ICONS.merge,
          },
          {
            value: 'bvr',
            label: joust ? (
              <Trans>
                Beyond visual range combat, weapons available immediately
              </Trans>
            ) : (
              names.bvr
            ),
            chosen: names.bvr,
            icon: DUEL_ICONS.bvr,
          },
        ]}
      />
    </div>
  )
}

// Conditions is a flight's time of day and clouds.
export function Conditions({
  tod,
  onTod,
  clouds,
  onClouds,
}: {
  tod: MissionConfig['tod']
  onTod: (value: MissionConfig['tod']) => void
  clouds: MissionConfig['clouds']
  onClouds: (value: MissionConfig['clouds']) => void
}) {
  return (
    <div className='grid grid-cols-2 gap-2.5'>
      <div className='space-y-1'>
        <Label className='text-muted-foreground text-xs font-medium'>
          <Trans>Time of day</Trans>
        </Label>
        <Picker
          value={tod}
          onChange={onTod}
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
        <Label className='text-muted-foreground text-xs font-medium'>
          <Trans>Clouds</Trans>
        </Label>
        <Picker
          value={clouds}
          onChange={onClouds}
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
  )
}

// Cheats is a flight's cheats, folded away until one is on. A flight alone
// names them without the players they reach.
export function Cheats({
  cheats,
  onChange,
  alone,
}: {
  cheats: Record<string, boolean>
  onChange: (name: string, value: boolean) => void
  alone: boolean
}) {
  const any = Object.values(cheats).some(Boolean)
  const [open, setOpen] = useState(any)
  useEffect(() => {
    if (any) setOpen(true)
  }, [any])
  return (
    <Collapsible open={open} onOpenChange={setOpen}>
      <CollapsibleTrigger className='text-muted-foreground hover:text-foreground mt-4 mb-2 flex w-full items-center gap-1.5 text-xs font-medium'>
        <ChevronRight
          className={`size-4 transition-transform ${open ? 'rotate-90' : ''}`}
        />
        <Trans>Cheats</Trans>
      </CollapsibleTrigger>
      <CollapsibleContent>
        <SwitchRow
          id='cheat-invulnerable'
          tight
          label={
            alone ? (
              <Trans>Invulnerable</Trans>
            ) : (
              <Trans>Invulnerable (human players only)</Trans>
            )
          }
          checked={!!cheats.invulnerable}
          onChange={(v) => onChange('invulnerable', v)}
        />
        <SwitchRow
          id='cheat-ammunition'
          tight
          label={
            alone ? (
              <Trans>Unlimited ammunition</Trans>
            ) : (
              <Trans>Unlimited ammunition (all players)</Trans>
            )
          }
          checked={!!cheats.ammunition}
          onChange={(v) => onChange('ammunition', v)}
        />
        <SwitchRow
          id='cheat-fuel'
          tight
          label={
            alone ? (
              <Trans>Unlimited fuel</Trans>
            ) : (
              <Trans>Unlimited fuel (all players)</Trans>
            )
          }
          checked={!!cheats.fuel}
          onChange={(v) => onChange('fuel', v)}
        />
      </CollapsibleContent>
    </Collapsible>
  )
}
