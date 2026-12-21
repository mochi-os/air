// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The air-to-ground gate (claude/plans/air-ground.md). Air-to-ground weapons,
// and the damage rules that come with them (a jet hit by its own stores,
// missile bursts reaching every jet near them), are for developers only until
// they are opened to every player.
//
// Single player opens them in developer mode. A match opens them with its own
// `ground` rule: the server never sees a page's developer mode, so the rule is
// the match's, which only a developer's create form offers and which the
// server enforces for everyone in that match, whoever joins.

// available reports whether this page may use air-to-ground at all: whether it
// was opened in developer mode, ?developer=1, or the ?developer="1" the router
// writes when it carries the flag through a navigation (its search values are
// JSON-encoded). Opening air-to-ground to every player is this function's
// change alone.
export function available(search: string = window.location.search): boolean {
  return (new URLSearchParams(search).get('developer') ?? '').replace(/"/g, '') === '1'
}
