// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Whether this copy of Air has the models a release leaves out (withheld.ts).
// The server looks for them and says so with the account's settings (air.star
// config_load), and the page's settings hook (config-store.ts) hands the answer
// here on every render, as it does Development features' (developer.ts). Where
// they are not there, nothing offers or draws what they show, whatever the
// settings say.

import { FOLDER } from './withheld'

let on = import.meta.env.DEV // Vite's own server and the tests run from the source, which has every model

// hold takes the server's answer.
export function hold(answer: boolean): void {
  on = answer || import.meta.env.DEV
}

// held reports whether this copy has them.
export function held(): boolean {
  return on
}

// present reports whether a model's file is in this copy, by its address.
export function present(url: string): boolean {
  return on || !url.includes(`/${FOLDER}/`)
}
