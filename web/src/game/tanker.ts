// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The KC-30A tanker and its drogue (claude/plans/air-kc30a.md), for developers
// only until they are opened to every player.

import { developing } from '../lib/developer'
import { airframe } from './airframes'

// available reports whether this page may show or use the tanker: whether
// Development features is on. Its own gate, apart from air-to-ground's
// (ground.ts), so opening either opens nothing of the other.
export function available(): boolean {
  return developing()
}

// VOICE is the crew's recordings (tools/kc30a/voice.py) by name.
export const VOICE: Record<string, string> = Object.fromEntries(
  Object.entries(import.meta.glob<string>('../assets/voice/tanker/*.mp3', { query: '?url', import: 'default', eager: true })).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1, -4), url])
)

// joins reports whether free flight may start an aircraft behind the tanker:
// one that can take its fuel, and starts is the start a flight opens it at,
// asked for this one: in the air over Midway in place of behind a tanker it
// may not use.
export function joins(kind?: string): boolean {
  return available() && airframe(kind).refuel !== ''
}
export function starts<T extends string>(start: T, kind?: string): T | 'air' {
  return start === 'tanker' && !joins(kind) ? 'air' : start
}

// built is each model tools/kc30a has built, by its file's name, to its url. A
// build sits beside the game as <name>-new.glb until it ships, kept out of git,
// so a clone without one lists none.
const files = import.meta.glob<string>(['../assets/kc30a-new.glb', '../assets/kc30a-far-new.glb', '../assets/drogue-new.glb'], {
  query: '?url',
  import: 'default',
  eager: true,
})
export const built: Record<string, string> = Object.fromEntries(Object.entries(files).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))

// data is each one's points file, by its name in the same way.
const beside = import.meta.glob<unknown>(['../assets/kc30a-new.json', '../assets/drogue-new.json'], { import: 'default', eager: true })
export const data: Record<string, unknown> = Object.fromEntries(Object.entries(beside).map(([path, points]) => [path.slice(path.lastIndexOf('/') + 1), points]))
