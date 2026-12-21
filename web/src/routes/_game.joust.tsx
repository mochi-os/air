// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { createFileRoute } from '@tanstack/react-router'

// The fly page for a joust against the bot: drawn by its layout (_game.tsx),
// the menu showing its page.
export const Route = createFileRoute('/_game/joust')({})
