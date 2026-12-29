// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Type 055 destroyer, second batch: Zhuhai (183), and Anqing (110) with
// other markings (claude/plans/air-type055.md).

// built is each model tools/type055 has built, by its file's name, to its url.
// A build sits beside the game as <name>-new.glb until it ships, kept out of
// git, so a clone without one lists none.
const files = import.meta.glob<string>('../assets/type055{,-far}{,-new}.glb', {
  query: '?url',
  import: 'default',
  eager: true,
})
export const built: Record<string, string> = Object.fromEntries(Object.entries(files).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))

// hull is her whole model's url, whichever of the two names she is built as: the
// marks of her sisters are laid over it, and a clone without her model has none.
export const hull: string | undefined = built['type055.glb'] ?? built['type055-new.glb']

// missiles is her missile as tools/type055/missiles has built it, the HHQ-9, by
// its file's name, to its url, for the model viewer. Her HQ-10 is the Fujian's
// (fujian.ts).
const rounds = import.meta.glob<string>('../assets/hhq9{,-far}-new.glb', { query: '?url', import: 'default', eager: true })
export const missiles: Record<string, string> = Object.fromEntries(Object.entries(rounds).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))

// marks is what another ship of her class wears instead, by its file's name, to
// its url: the picture of the model's marks sheet, which carries the number on
// her bows and flight deck (burke.ts wear). The model wears Zhuhai's own.
const sheets = import.meta.glob<string>('../assets/type055-*.{ktx2,jpg}', { query: '?url', import: 'default', eager: true })
export const marks: Record<string, string> = Object.fromEntries(Object.entries(sheets).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))
