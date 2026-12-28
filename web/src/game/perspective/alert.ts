// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Perspective Touch+'s crew alerts and system messages (190-02955-03 Rev A,
// appendix A, and pages 705 and 706 for the pilot's own alertness). An alert
// stands for as long as what raised it does, worst first and the latest of its
// kind on top. A warning or a caution flashes and calls until it is
// acknowledged. A message waits in the list on the touch controllers until it
// has been read and what it told of is over.
// What raises an aircraft's own alerts is in its profile; the unit's are here.
// Design: claude/plans/air-sr22.md, The Perspective Touch+.

import type { Director } from './director'
import type { Flight, Name, Profile } from './flight'
import { D, FOOT, MINUTE } from './paint'

export type Level = 'warning' | 'caution' | 'advisory'
const RANK: Record<Level, number> = { warning: 0, caution: 1, advisory: 2 }

// Look is all a rule may go by.
export interface Look {
  flight: Flight
  profile: Profile
  read: Record<Name, number[]> // the gauges, in the units they are lettered in
  director: Director
  altitude: number // as the altimeter reads
  chosen: number | null // the altitude selected
  path: { course: number; across: number } | null // the navigation source's
  descent: number | null // s to where the plan's descent begins
  idle: number // s since the pilot last pressed anything
  rescue: 'off' | 'soon' | 'on' // Safe Return
  unwatched: boolean // SurfaceWatch is inhibited
}
export interface Rule {
  words: string
  text: string // on the controllers' list
  level: Level
  when: (l: Look) => boolean
  after?: number // s it has to last before it is raised
  quiet?: boolean // raised acknowledged: it neither flashes nor calls
}
export interface Standing { level: Level; text: string; raised: number; clear: number | null; seen: boolean }
export interface Crew {
  since: Record<string, number> // when each rule that now holds began to, by its words and level
  standing: Record<string, Standing> // by its words: one alert may stand at one level at a time
}
export const quiet = (): Crew => ({ since: {}, standing: {} })

const LINGER = 1 // s an alert outlasts its cause, so that a gauge on its limit does not make it flicker

// watch brings the alerts up to this moment.
export function watch(crew: Crew, rules: readonly Rule[], l: Look, now: number): void {
  const worst = new Map<string, Rule>(), holding = new Set<string>()
  for (const r of rules) {
    if (!r.when(l)) continue
    const key = `${r.words}|${r.level}`
    holding.add(key)
    crew.since[key] ??= now
    if (now - crew.since[key] < (r.after ?? 0)) continue
    const other = worst.get(r.words)
    if (!other || RANK[r.level] < RANK[other.level]) worst.set(r.words, r)
  }
  for (const key of Object.keys(crew.since)) if (!holding.has(key)) delete crew.since[key]
  for (const [words, r] of worst) {
    const s = crew.standing[words]
    // Worse calls again; better is the same trouble, already seen or not.
    if (!s || RANK[r.level] < RANK[s.level]) crew.standing[words] = { level: r.level, text: r.text, raised: now, clear: null, seen: !!r.quiet }
    else Object.assign(s, { level: r.level, text: r.text, clear: null })
  }
  for (const words of Object.keys(crew.standing)) {
    if (worst.has(words)) continue
    const s = crew.standing[words]
    s.clear ??= now
    if (now - s.clear >= LINGER) delete crew.standing[words]
  }
}

export interface Raised { words: string; text: string; level: Level; fresh: boolean }
// raised is what the window shows, from the top.
export const raised = (crew: Crew): Raised[] =>
  Object.entries(crew.standing)
    .sort(([a, x], [b, y]) => RANK[x.level] - RANK[y.level] || Number(x.seen) - Number(y.seen) || y.raised - x.raised || (a < b ? -1 : 1))
    .map(([words, s]) => ({ words, text: s.text, level: s.level, fresh: !s.seen }))

// calling is the worst level that still waits to be acknowledged: what the softkey and the controllers' button read.
export const calling = (crew: Crew): Level | null => raised(crew).find((a) => a.fresh)?.level ?? null
export function acknowledge(crew: Crew): void {
  const level = calling(crew)
  for (const s of Object.values(crew.standing)) if (s.level === level) s.seen = true
}

// --- System messages ---

export interface Message { title: string; text: string; live: boolean; seen: boolean; time: number }
export type Messages = Record<string, Message> // by what it is about

// tell raises a message, or keeps the one that stands.
export function tell(m: Messages, about: string, title: string, text: string, now: number): void {
  const s = m[about]
  if (s?.live && s.title === title && s.text === text) return
  m[about] = { title, text, live: true, seen: false, time: now }
}
// over marks what a message told of as past: it greys, and goes once it has been read.
export function over(m: Messages, about: string): void {
  const s = m[about]
  if (!s) return
  s.live = false
  if (s.seen) delete m[about]
}
// open reads the list out, newest first, and counts every one of them as read.
export function open(m: Messages): Message[] {
  const list = Object.values(m).sort((a, b) => Number(b.live) - Number(a.live) || b.time - a.time)
  for (const s of list) s.seen = true
  return list
}
// shut leaves the list: what is over and has been read is dropped.
export function shut(m: Messages): void {
  for (const about of Object.keys(m)) if (m[about].seen && !m[about].live) delete m[about]
}
export const waiting = (m: Messages): 'new' | 'some' | null => {
  const list = Object.values(m)
  return list.some((s) => !s.seen) ? 'new' : list.length ? 'some' : null
}

// --- The unit's own alerts ---

// How long a pilot may touch nothing at a pressure altitude before being asked: figure 8-223 (page 705), in ft and minutes; and lower down with Safe Return fitted, page 686's 27.
const QUIET = [[14900, 30], [16000, 26.7], [17000, 23], [18000, 20], [19000, 17.2], [20000, 14.8], [21000, 12.3], [22000, 10], [23000, 8], [24000, 6.5], [25000, 5], [26000, 3.5], [27000, 2], [28000, 1], [29000, 0.5], [31000, 0]] as const
const LOW = 27 * 60 // s
export function patience(pressure: number): number {
  const feet = pressure / FOOT
  const i = QUIET.findIndex(([a]) => a >= feet)
  if (i === 0) return LOW
  if (i < 0) return QUIET[QUIET.length - 1][1] * 60
  const [a, b] = [QUIET[i - 1], QUIET[i]]
  return (a[1] + ((b[1] - a[1]) * (feet - a[0])) / (b[0] - a[0])) * 60
}
export const HIGH = 14900 * FOOT // above this pressure altitude an unanswered call ends in a descent, below it in Safe Return
const silent = (l: Look, more: number) => l.director.autopilot && l.rescue === 'off' && !l.flight.grounded && l.idle >= patience(l.flight.pressure) + more
const away = (l: Look, up: boolean) => {
  const d = l.director
  if (!d.on || l.chosen === null || !(d.vertical === 'VS' || d.vertical === 'PIT' || d.vertical === 'FLC')) return false
  const off = l.altitude - l.chosen
  return up ? off > 200 * FOOT && l.flight.climb > 300 * MINUTE : off < -200 * FOOT && l.flight.climb < -300 * MINUTE
}
const wrapped = (a: number) => Math.atan2(Math.sin(a), Math.cos(a))
export const OWN: readonly Rule[] = [
  { words: 'ARE YOU ALERT?', text: 'Are you alert?', level: 'advisory', when: (l) => silent(l, 0) && !silent(l, 60), quiet: true },
  { words: 'ARE YOU ALERT?', text: 'Are you alert?', level: 'caution', when: (l) => l.flight.pressure <= HIGH && silent(l, 60) && !silent(l, 120) },
  { words: 'HYPOXIA ALERT', text: 'Hypoxia caution alert.', level: 'caution', when: (l) => l.flight.pressure > HIGH && silent(l, 60) && !silent(l, 120) },
  { words: 'AUTO DESCENT', text: 'Automatic descent to 14,000FT in 60 seconds.', level: 'warning', when: (l) => l.flight.pressure > HIGH && silent(l, 120) },
  { words: 'EMER AUTOLAND', text: 'Emergency Autoland will activate 60 seconds.', level: 'warning', when: (l) => l.flight.pressure <= HIGH && silent(l, 120) },
  { words: 'EMER AUTOLAND ACTIVATING', text: 'Emergency Autoland Activating', level: 'warning', when: (l) => l.rescue === 'soon' },
  { words: 'ALTITUDE SEL', text: 'Climbing away from selected altitude.', level: 'advisory', when: (l) => away(l, true), after: 5 },
  { words: 'ALTITUDE SEL', text: 'Descending away from selected altitude.', level: 'advisory', when: (l) => away(l, false), after: 5 },
  { words: 'HDG MODE', text: 'Heading mode active for extended period.', level: 'advisory', when: (l) => l.director.autopilot && l.director.lateral === 'HDG', after: 600 },
  { words: 'ROL MODE', text: 'Roll mode is active.', level: 'advisory', when: (l) => l.director.autopilot && l.director.lateral === 'ROL', after: 10 },
  { words: 'COURSE SELECT', text: 'Current track will not intercept selected course.', level: 'advisory', after: 10,
    when: (l) => l.director.waiting !== null && l.path !== null && Math.sign(l.path.across) * Math.sin(wrapped(l.path.course - l.flight.track)) < Math.sin(2 * D) },
  { words: 'VNAV NOT ARMED', text: 'Press VNV to arm VPATH capture.', level: 'advisory', when: (l) => l.director.on && l.descent !== null && l.descent < 60 && !l.director.profile },
  { words: 'SFC WATCH INHIB', text: 'SurfaceWatch has been inhibited.', level: 'advisory', when: (l) => l.unwatched, quiet: true },
  { words: 'VNAV ALT SEL', text: 'VNAV needs lower ALT SEL to capture VPATH.', level: 'advisory', when: (l) => l.director.profile && l.descent !== null && l.descent < 60 && l.chosen !== null && l.chosen > l.altitude - 75 * FOOT },
]
