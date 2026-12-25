// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Development features (#365): the switch in the settings that opens what is
// not yet released, the engine's scaffolding and its address parameters
// (&fly, &start, &stores and the rest). Off by default, and the setting is the
// only way in. The page's settings hook (config-store.ts) hands the setting
// here on every render, so whatever is drawn under it, and the flight it
// starts, read one answer without being passed the config.

let on = false

// develop takes the setting: only true turns it on.
export function develop(setting: unknown): void {
  on = setting === true
}

// developing reports whether Development features is on.
export function developing(): boolean {
  return on
}
