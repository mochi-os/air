// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The rebuilt Gerald R. Ford (claude/plans/air-ford.md, decision 29).

// built is each model tools/ford has built, by its file's name: its url, and
// the ship file written with it. A build sits beside the game's as ford-new.glb
// until it takes over, kept out of git, so a clone without one lists none.
const files = import.meta.glob<string>('../assets/ford-new.glb', { query: '?url', import: 'default', eager: true })
const ships = import.meta.glob<unknown>('../assets/ford-new.json', { import: 'default', eager: true })
export const built: Record<string, { url: string; ship: unknown }> = Object.fromEntries(
  Object.entries(files)
    .map(([path, url]) => ({ path, url, ship: ships[path.replace(/\.glb$/, '.json')] }))
    .filter(({ ship }) => ship !== undefined)
    .map(({ path, url, ship }) => [path.slice(path.lastIndexOf('/') + 1), { url, ship }])
)
