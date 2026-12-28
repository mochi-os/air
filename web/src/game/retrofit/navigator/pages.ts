// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Every page there is, by the name it is opened by.

import { airway } from './airways'
import * as catalogues from './catalogue'
import * as choices from './choices'
import * as clocks from './clocks'
import * as crossings from './crossings'
import { create } from './creating'
import { demo } from './demo'
import { calculator } from './descent'
import { direct } from './direct'
import { emergency } from './emergency'
import type { Sheet } from './frame'
import * as homes from './home'
import * as lists from './lists'
import * as maps from './map'
import { messages } from './messages'
import { near } from './near'
import { needles } from './needles'
import * as patterns from './patterns'
import * as planning from './planning'
import * as plans from './plans'
import * as procedures from './procedures'
import * as radios from './radios'
import { squawk } from './squawk'
import * as services from './services'
import * as setup from './setup'
import type { Desk, Page } from './state'
import * as status from './status'
import { terrain } from './terrain'
import { traffic } from './traffic'
import * as waypoints from './waypoints'
import { weather } from './weather'

export type Builder = (d: Desk, p: Page) => Sheet
export const PAGES = {
  home: homes.home, sources: homes.sources, waypoints: homes.waypoints, nearest: homes.nearest, utilities: homes.utilities, system: homes.system, services: homes.services,
  com: radios.com, nav: radios.nav, frequency: radios.frequency, frequencies: radios.frequencies, radio: radios.radio, squawk,
  map: maps.map, mapping: maps.maps, airspace: maps.airspace, needles,
  plan: plans.plan, stored: plans.stored, catalogue: catalogues.catalogue, preview: catalogues.glance, airway, hold: patterns.hold, pattern: patterns.search, vertical: crossings.profile, constraint: crossings.constraint, direct,
  waypoint: waypoints.waypoint, search: waypoints.search, create, near,
  procedures: procedures.procedures, procedure: procedures.procedure, visual: procedures.sights,
  descent: calculator, trip: planning.trip, fuel: planning.fuel, air: planning.air, raim: planning.raim, timers: clocks.timers, notices: clocks.notices, notice: clocks.notice, checklist: lists.checklist, logs: lists.logs, monoxide: lists.monoxide,
  setup: setup.setup, scale: setup.scale, hours: setup.hours, criteria: setup.criteria, alerts: choices.alerts, units: choices.measured, audio: choices.audio, light: choices.light, fields: choices.strip, slots: choices.slots,
  status: status.status, updates: status.updates, satellites: status.satellites, equipment: status.equipment, connext: status.connext,
  traffic, terrain, weather,
  music: services.music, phone: services.phone, text: services.text, reports: services.reports, contacts: services.contacts, emergency, messages, demo,
} satisfies Record<string, Builder>
export type Name = keyof typeof PAGES
