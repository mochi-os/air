// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Chinese carrier Fujian (claude/plans/air-fujian.md).

// built is each model tools/fujian has built, by its file's name, to its url.
// A build sits beside the game as <name>-new.glb until it ships, kept out of
// git, so a clone without one lists none.
const files = import.meta.glob<string>(['../assets/fujian-new.glb', '../assets/fujian-far-new.glb'], {
  query: '?url',
  import: 'default',
  eager: true,
})
export const built: Record<string, string> = Object.fromEntries(Object.entries(files).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))

// missiles is her missile as tools/fujian/missiles has built it, the HQ-10, by
// its file's name, to its url, for the model viewer. The Type 055s carry the
// same one (type055.ts).
const rounds = import.meta.glob<string>('../assets/hq10{,-far}-new.glb', { query: '?url', import: 'default', eager: true })
export const missiles: Record<string, string> = Object.fromEntries(Object.entries(rounds).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))
