// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { useEffect, useId, useState, type ReactNode } from 'react'
import { useLingui } from '@lingui/react/macro'
import { isInShell, useFormat } from '@mochi/web'
import { Button } from '@mochi/web/components/ui/button'
import { Input } from '@mochi/web/components/ui/input'
import { Label } from '@mochi/web/components/ui/label'
import {
  ResponsiveDialog,
  ResponsiveDialogContent,
  ResponsiveDialogHeader,
  ResponsiveDialogTitle,
} from '@mochi/web/components/ui/responsive-dialog'
import { Slider } from '@mochi/web/components/ui/slider'
import { Switch } from '@mochi/web/components/ui/switch'
import { Tabs, TabsList, TabsTrigger } from '@mochi/web/components/ui/tabs'
import { ArrowLeft, type LucideIcon } from 'lucide-react'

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
  onChange,
}: {
  id: string
  label: ReactNode
  checked: boolean
  tight?: boolean // trim the vertical padding where the row sits in a dense stack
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
      <Switch id={id} checked={checked} onCheckedChange={onChange} />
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
  icon?: LucideIcon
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
