// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Names in the order a reader looks for them.

// naturally puts names in order whatever their case, with the numbers in them by their value: USR9 before USR10.
export function naturally(a: string, b: string): number {
  const parts = (t: string): string[] => t.toUpperCase().match(/\d+|\D+/g) ?? [], x = parts(a), y = parts(b)
  for (let i = 0; i < Math.min(x.length, y.length); i++) {
    if (x[i] === y[i]) continue
    const both = /^\d/.test(x[i]) && /^\d/.test(y[i]), by = both ? Number(x[i]) - Number(y[i]) : 0
    return by || (x[i] < y[i] ? -1 : 1)
  }
  return x.length - y.length
}

const two = (n: number): string => String(n).padStart(2, '0')
export interface Day { year: number; month: number; day: number }
// day is the date of a time in seconds since 1970, by the calendar's own arithmetic.
export function day(seconds: number): Day {
  const z = Math.floor(seconds / 86400) + 719468, era = Math.floor(z / 146097), through = z - era * 146097, year = Math.floor((through - Math.floor(through / 1460) + Math.floor(through / 36524) - Math.floor(through / 146096)) / 365)
  const of = through - (365 * year + Math.floor(year / 4) - Math.floor(year / 100)), month = Math.floor((5 * of + 2) / 153), m = month < 10 ? month + 3 : month - 9
  return { year: year + era * 400 + (m <= 2 ? 1 : 0), month: m, day: of - Math.floor((153 * month + 2) / 5) + 1 }
}
// midnight is when a day began, in seconds since 1970.
export function midnight(d: Day): number {
  const year = d.month <= 2 ? d.year - 1 : d.year, era = Math.floor(year / 400), of = year - era * 400, through = Math.floor((153 * (d.month + (d.month > 2 ? -3 : 9)) + 2) / 5) + d.day - 1
  return (era * 146097 + of * 365 + Math.floor(of / 4) - Math.floor(of / 100) + through - 719468) * 86400
}
export const dated = (d: Day): string => `${two(d.month)}/${two(d.day)}/${two(d.year % 100)}` // as the unit writes a date
export const sortable = (d: Day): string => `${d.year}-${two(d.month)}-${two(d.day)}` // as the databases do
