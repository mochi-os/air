// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The KC-30A tanker and its drogue (claude/plans/air-kc30a.md), for developers
// only until they are opened to every player.

// available reports whether this page may show or use the tanker: whether it
// was opened in developer mode, ?developer=1, or the ?developer="1" the router
// writes. Its own gate, apart from air-to-ground's (ground.ts), so opening
// either opens nothing of the other.
export function available(search: string = window.location.search): boolean {
  return (new URLSearchParams(search).get('developer') ?? '').replace(/"/g, '') === '1'
}

// built is each model tools/kc30a has built, by its file's name, to its url. A
// build sits beside the game as <name>-new.glb until it ships, kept out of git,
// so a clone without one lists none.
const files = import.meta.glob<string>(['../assets/kc30a-new.glb', '../assets/drogue-new.glb'], {
  query: '?url',
  import: 'default',
  eager: true,
})
export const built: Record<string, string> = Object.fromEntries(Object.entries(files).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))
