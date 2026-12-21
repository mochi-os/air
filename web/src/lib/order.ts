// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
//
// The Keys and Joystick tabs' second view: key by key or button by button,
// each with the control it works chosen from a list. Keys go letters, digits,
// function keys, then the rest by their caps; buttons go by number.
import { naturalCompare } from '@mochi/web'
import { pretty } from '../game/keys'
import { slot } from './config'

// The view the tabs open in, remembered between visits (shell storage)
export type Order = 'function' | 'binding'
export const ORDER_STORAGE = 'air.order'

export type Place = readonly (number | string)[]

// keyPlace is where a key sits in key order. A key is a KeyboardEvent code, or
// a single character a control is bound by (the key that types it,
// KEY_DEFAULTS), and a chord, the key after its modifiers ("Shift+KeyB"),
// sits straight after the key alone.
export function keyPlace(chord: string): Place {
  const parts = chord.split('+')
  // a lone "+" is the plus key, not a chord
  const code = chord.endsWith('+') ? '+' : parts[parts.length - 1]
  const modifiers = chord.endsWith('+')
    ? parts.slice(0, -2).join('+')
    : parts.slice(0, -1).join('+')
  if (/^Key[A-Z]$/.test(code)) return [0, code.slice(3), modifiers]
  if (/^Digit\d$/.test(code)) return [1, Number(code.slice(5)), modifiers]
  if (/^F\d{1,2}$/.test(code)) return [2, Number(code.slice(1)), modifiers]
  if (/^\p{L}$/u.test(code)) return [0, code.toUpperCase(), modifiers]
  if (/^\d$/.test(code)) return [1, Number(code), modifiers]
  // then punctuation, the arrows, and the keys named on their caps
  const cap = pretty(code)
  const rank = cap.length > 1 ? 5 : /^[←→↑↓]$/.test(cap) ? 4 : 3
  return [rank, cap, modifiers]
}

function compare(a: Place, b: Place): number {
  for (let i = 0; i < Math.max(a.length, b.length); i++) {
    const x = a[i] ?? ''
    const y = b[i] ?? ''
    const order =
      typeof x === 'number' && typeof y === 'number'
        ? x - y
        : naturalCompare(String(x), String(y))
    if (order !== 0) return order
  }
  return 0
}

// key is the key a chord is pressed on: a code without its Shift, or the
// character a control is bound by, which Shift would change.
export const key = (chord: string) =>
  chord.length === 1 ? chord : chord.replace(/^Shift\+/, '')

// chords are what a key's row offers: the key alone and with Shift, or for a
// character only itself.
export const chords = (name: string) =>
  name.length === 1 ? [name] : [name, 'Shift+' + name]

// used lists the keys the given chords are on, each once, in key order. A
// control on no key is bound to "None".
export function used(bound: readonly string[]): string[] {
  const used = new Set(
    bound.filter((chord) => chord && chord !== 'None').map(key)
  )
  return [...used].sort((a, b) => compare(keyPlace(a), keyPlace(b)))
}

// holding lists the actions on one of a stick's buttons, pressed or held, in
// the order given. A binding lists its buttons comma-separated ("3,5:hold",
// lib/config.ts).
export function holding(
  buttons: Record<string, string>,
  actions: readonly string[],
  index: number,
  hold: boolean
): string[] {
  return actions.filter((action) =>
    String(buttons[action] ?? '')
      .split(',')
      .map(slot)
      .some((part) => part.index === index && part.hold === hold)
  )
}

// release takes one button's press or hold off every action on it.
export function release(
  buttons: Record<string, string>,
  index: number,
  hold: boolean
): Record<string, string> {
  const next: Record<string, string> = {}
  for (const [action, value] of Object.entries(buttons))
    next[action] = String(value ?? '')
      .split(',')
      .filter((part) => {
        const at = slot(part)
        return !(at.index === index && at.hold === hold)
      })
      .join(',')
  return next
}

// reach is one past the highest button any action is on, so a binding past
// the stick's own buttons is still listed.
export function reach(buttons: Record<string, string>): number {
  let most = 0
  for (const value of Object.values(buttons))
    for (const part of String(value ?? '').split(',')) {
      const { index } = slot(part)
      if (Number.isInteger(index) && index >= 0) most = Math.max(most, index + 1)
    }
  return most
}
