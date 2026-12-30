// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The files a flight fetches by name from beside the page, rather than by the
// hashed URL a build gives an asset: the map's (app.json "maps") and the pictures
// of fire and smoke ("effects"). The menu fetches them ahead by these addresses
// and the engine asks for the same, so each comes once.

// MAP is Midway's folder, the only map there is.
export const MAP = 'maps/midway/'

// address is a map file's, by its name.
export const address = (name: string): string => new URL(MAP + name, window.location.href).href

// FILES is every file of the map; its map.json names the airfield's and its
// land.json the ground's.
export const FILES = ['map.json', 'land.json', 'coastline.json', 'pmdy.json', 'trees.bin', 'lagoon.ktx2', 'calm.png', 'surf.png', 'ground-detail.jpg', 'pavement.png', 'ground-sand.ktx2', 'cover-sand.png', 'ground-eastern.ktx2', 'cover-eastern.png']

// PICTURES is the fire and smoke's, their shapes and how each takes the light.
export const PICTURES = ['shape', 'light'].map((name) => `effects/billow-${name}.ktx2`)
