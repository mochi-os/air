// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What a release of Air leaves out (the user, 2026-12-31): every ground-attack
// and anti-ship weapon, with the racks, launchers and dispensers that only
// those hang from. The build puts
// their models in a folder of their own (apart.ts), which the app's zip line
// excludes (claude/scripts/makefiles.py), so that one build serves this
// computer whole and a release without them. held.ts is whether a copy has it.
//
// Releasing one is taking its name off this list.

export const STORES: readonly string[] = [
  ...['blu110', 'blu111', 'blu117', 'bsu49', 'bsu86', 'mk82', 'mk84', 'cbu87', 'cbu97', 'cbu103', 'cbu105'],
  ...['gbu10', 'gbu12', 'gbu16', 'gbu31', 'gbu32', 'gbu38', 'gbu54', 'hammer', 'scalp', 'paveway4'],
  ...['agm65d', 'agm65e', 'agm65g', 'agm65h', 'agm65l', 'agm84d', 'agm88', 'kh58', 'kh69', 'yj83k'],
  ...['lau10', 'zuni', 'lau61', 'lau68', 'lau131', 'hydra70', 'apkws', 'suu25', 'luu2'],
  ...['bru33', 'bru55', 'ter9a', 'at730', 'lau88', 'lau117', 'lau118'],
  'litening-british', // the Typhoon's targeting pod; the other jets' stay
]

// FOLDER is where the build puts their models, under its assets.
export const FOLDER = 'withheld'

const NAMES = new Set(STORES)

// withheld is whether a name is one of theirs: a store, or a model of one by
// its file, whose own part of the name ends at the first mark
// (gbu10_plain-far.glb, lau131-apkws-far.glb), or at the one after a name that is
// itself two words (litening-british-far.glb).
export function withheld(name: string): boolean {
  const [whole, first] = /^([a-z0-9]*)(?:-[a-z]+)?/.exec(name)!
  return NAMES.has(first) || NAMES.has(whole)
}
