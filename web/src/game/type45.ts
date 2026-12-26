// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// HMS Defender, the Type 45 destroyer, and her missiles (claude/plans/air-type45.md).

// built is each model tools/type45 has built, by its file's name, to its url.
// A build sits beside the game as <name>-new.glb until it ships, kept out of
// git, so a clone without one lists none.
const files = import.meta.glob<string>(['../assets/{aster30,ceptor,type45}-new.glb', '../assets/{aster30,ceptor,type45}-far-new.glb'], {
  query: '?url',
  import: 'default',
  eager: true,
})
export const built: Record<string, string> = Object.fromEntries(Object.entries(files).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))
