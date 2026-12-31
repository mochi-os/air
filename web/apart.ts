// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import type { Plugin } from 'vite'
import { FOLDER, withheld } from './src/lib/withheld'

// The models a release leaves out go to a folder of their own under the
// build's assets, the parts of one cut by sizes.ts too, which the app's zip
// line excludes whole (claude/scripts/makefiles.py).
export function apart(): Plugin {
  return {
    name: 'air-apart',
    config: () => ({
      build: {
        rollupOptions: {
          output: {
            assetFileNames: ({ names }) => `assets/${names.some((name) => name.endsWith('.glb') && withheld(name)) ? `${FOLDER}/` : ''}[name]-[hash][extname]`,
          },
        },
      },
    }),
  }
}
