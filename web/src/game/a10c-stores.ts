// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Air Force stores the A-10C carries (claude/plans/air-a10.md, Weapons) that
// belong to no one aircraft: its cluster and guided bombs, racks, launchers, rockets,
// flares and pods, and its refuelling probe, as tools/stores, tools/bombs and
// tools/rockets build them.

// built is each of them there is, by its file's name, to its url. A build sits
// beside the game as <name>-new.glb until it is finished, kept out of git, so a
// clone without one lists none.
const files = import.meta.glob<string>(
  ['../assets/cbu{87,97,103,105}.glb', '../assets/{ter9a,lau105,suu25,luu2,alq184,tank600}.glb', '../assets/gbu*_plain-new.glb', '../assets/{lau88,bsu49}-new.glb', '../assets/{lau131,apkws,probe}{,-new}.glb'],
  { query: '?url', import: 'default', eager: true }
)
export const built: Record<string, string> = Object.fromEntries(Object.entries(files).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))
