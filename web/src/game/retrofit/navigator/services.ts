// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The services that come by satellite (7-1 to 7-24): music, the telephone, text messages,
// position reports, and the pilot's list of people. Air fits neither of the receivers they
// need, so each opens and says so, and what a pilot can still write down is kept.

import { box, INK, write } from '../paint'
import { key, type Layout, panel, type Widget, words, zone } from '../touch'
import { choose, confirm, item, list, PAGE, pane, quit, setting, type Sheet, slide, tabs, toggle, trimmed } from './frame'
import { icon, picture } from './icons'
import { figures, letters, number, put } from './keypad'
import { ask, type Contact, type Desk, type Draft, open, type Page, type Settings } from './state'
import { naturally } from './words'

const X = PAGE.x + 6, WIDTH = PAGE.w - 12, MIDDLE = PAGE.x + PAGE.w / 2
const SUPPRESS: Record<Settings['suppress'], string> = { off: 'Off', on: 'On', approach: 'On During APR/MAPR/TERM' }
const suppressing = (d: Desk): Layout => choose(d, 'Suppress Visuals', (['off', 'on', 'approach'] as const).map((k) => [SUPPRESS[k], k] as const), d.u.settings.suppress, (k) => { d.u.settings.suppress = k })
const status = (y: number, h: number, name: string, text: string): Widget[] => [panel(X + 180, y, WIDTH - 360, h, { tint: INK.black, name: 'status' }), words(MIDDLE, y + 18, name, 19, { align: 'center', ink: INK.label }), words(MIDDLE, y + h / 2 + 12, text, 28, { align: 'center' })]
const telephone = (d: Desk, title: string, done: (digits: string) => void): Sheet => ({ ...figures(d, { title, most: 15, show: (t) => t || '__________', done: (t) => { quit(d)(); done(t) } }), back: quit(d) })
const address = (d: Desk, title: string, done: (text: string) => void): Sheet => ({ ...letters(d, { title, most: 40, words: true, quick: key(0, 0, 0, 0, '@', () => put(d, '@', 40), { size: 40 }), done: (t) => { quit(d)(); done(t) } }), back: quit(d) })

// music is the satellite radio's (7-3): its presets are three groups of five, and none has been filled.
export function music(d: Desk, p: Page): Sheet {
  void d
  const groups = ['XM 1', 'XM 2', 'XM 3'], group = groups.includes(p.tab) ? p.tab : 'XM 1', wide = (WIDTH - 5 * 8) / 6, quarter = (WIDTH - 3 * 10) / 4
  return {
    title: 'Music', sign: 'music', widgets: [
      zone(PAGE.x + PAGE.w - 128, 6, 120, 34, { name: 'signal', paint: (c) => { write(c, 'XM', 8, 17, 19, INK.label); for (let k = 0; k < 4; k++) box(c, 44 + k * 17, 27 - k * 6, 13, 3 + k * 6, 0, INK.dim) } }),
      setting(X, 60, 170, 124, 'CH Number', '___', null, { large: 40 }), words(X + 196, 80, 'Category:', 20, { ink: INK.label }), words(X + 312, 80, '____', 22), words(X + 196, 122, 'No Service', 32, { weight: 600 }), words(X + 196, 164, 'Channel Name:', 20, { ink: INK.label }), words(X + 352, 164, '____', 22),
      key(X, 204, quarter, 122, 'Previous', null, { sign: 'left', size: 22 }), key(X + quarter + 10, 204, quarter, 122, 'Next', null, { sign: 'right', size: 22 }), icon(X + 2 * (quarter + 10), 204, quarter, 122, 'Browse', 'lens', null, { size: 22 }), icon(X + 3 * (quarter + 10), 204, quarter, 122, 'Volume', 'speaker', null, { size: 22 }),
      setting(X, 356, wide, 118, 'Presets', group, () => { p.tab = groups[(groups.indexOf(group) + 1) % 3] }, { large: 30 }), ...[1, 2, 3, 4, 5].map((k) => key(X + k * (wide + 8), 356, wide, 118, '___', null, { size: 30, name: `preset ${k}` })),
    ],
  }
}
export function phone(d: Desk, p: Page): Sheet {
  const number = p.about.name ?? '', x = X + 180, w = WIDTH - 360, half = (w - 10) / 2
  if (p.ask === 'number') return telephone(d, 'Phone Number', (t) => { p.about = { name: t } })
  return {
    title: 'Services – Phone', sign: 'phone', over: p.ask === 'suppress' ? suppressing(d) : null, widgets: [
      ...status(52, 84, 'Status', 'Unavailable'), setting(x, 146, w, 86, 'Phone Number', number || '__________', () => ask(d, 'number', number), { large: 30 }), key(x, 242, half, 78, 'Call', null, { size: 26 }), key(x + half + 10, 242, half, 78, 'End Call', null, { size: 26 }),
      key(X, 344, 130, 130, '', null, { sign: 'down', name: 'quieter' }), panel(X + 138, 344, 190, 130, { tint: INK.black, name: 'volume' }), words(X + 233, 370, 'Volume', 20, { align: 'center', ink: INK.label }), words(X + 233, 418, '___%', 28, { align: 'center', ink: INK.grey }), key(X + 336, 344, 130, 130, '', null, { sign: 'up', name: 'louder' }),
      setting(X + 484, 344, WIDTH - 484, 130, 'Suppress Visuals', SUPPRESS[d.u.settings.suppress], () => ask(d, 'suppress'), { size: 22, large: 24 }),
    ],
  }
}

// ---- text messages (7-15) ----

const TABS = ['Inbox', 'Drafts', 'Outbox']
export function text(d: Desk, p: Page): Sheet {
  const { u } = d, tab = p.tab || 'Inbox'
  if (tab === 'Draft') return draft(d, p)
  const sorted = [...u.drafts].reverse(), all: Draft[] = tab !== 'Drafts' ? [] : u.settings.sorted === 'time' ? sorted : sorted.sort((a, b) => naturally(a.to, b.to)), x = PAGE.x + 152, w = PAGE.w - 160, inner = w - 20
  const rows = all.map((o, i) => { const at = u.drafts.indexOf(o); return key(2, i * 78 + 2, inner - 14, 72, '', () => { p.about = { index: at, draft: { ...o } }; p.tab = 'Draft'; p.ask = '' }, { name: `draft ${at}`, paint: (c) => { picture(c, 'note', 32, 36, 42); write(c, trimmed(o.to || '_____', 38), 68, 24, 24, INK.white); write(c, trimmed(o.words, 50), 68, 52, 20, INK.grey) } }) })
  const over = p.ask === 'suppress' ? suppressing(d) : p.ask === 'erase' ? confirm(d, 'Delete all messages?', () => { u.drafts = [] }) : p.ask !== 'menu' ? null : slide(d, 'SMS Text Messaging Menu', [
    { name: 'Sort Messages By', columns: 2, high: 76, items: (['time', 'address'] as const).map((k) => item(k === 'time' ? 'Time' : 'Address', () => { u.settings.sorted = k }, { chosen: u.settings.sorted === k })) },
    { columns: 3, high: 92, items: [item('Mark All As Read', null), item('Delete All Messages', u.drafts.length ? () => ask(d, 'erase') : null), item('Suppress Visuals', () => ask(d, 'suppress'), { value: SUPPRESS[u.settings.suppress], size: 20, large: 21 })] },
  ])
  return {
    title: 'Services – SMS Text', sign: 'mail', menu: () => ask(d, 'menu'), over, widgets: [
      ...tabs(TABS.map((name) => ({ name })), tab, (name) => { p.tab = name }, PAGE.x + 4, 60, 150, 270), icon(PAGE.x + 6, 372, 138, 106, 'Compose', 'compose', () => { p.about = { draft: { to: '', words: '' } }; p.tab = 'Draft'; p.ask = '' }, { size: 21 }), pane(x, 48, w, 432),
      ...(all.length ? [] : [words(x + w / 2, 240, 'No Messages', 26, { align: 'center', ink: INK.grey })]), words(x + w / 2, 460, `${all.length} Message${all.length === 1 ? '' : 's'}`, 20, { align: 'center' }),
    ],
    lists: all.length ? [list(d, 'texts', x + 10, 58, inner, 384, rows)] : undefined,
  }
}
// draft is a message being written (7-17). There is nothing to send it with.
function draft(d: Desk, p: Page): Sheet {
  const { u } = d, o = p.about.draft ?? { to: '', words: '' }, done = (): void => { p.tab = 'Drafts'; p.ask = ''; p.about = {} }, third = (WIDTH - 20) / 3
  const to = (value: string): void => { p.about.draft = { ...o, to: value } }
  switch (p.ask) {
    case 'number': return telephone(d, 'Phone Number', to)
    case 'address': return address(d, 'Email Address', to)
    case 'words': return { ...letters(d, { title: 'Message', most: 160, words: true, done: (t) => { quit(d)(); p.about.draft = { ...o, words: t } } }), back: quit(d) }
  }
  const known = [...u.contacts].sort((a, b) => naturally(a.name, b.name)).flatMap((c) => [c.phone, c.mail].filter(Boolean).map((way) => [`${c.name}: ${way}`, way] as const))
  const over = p.ask === 'contact' ? choose(d, 'Select Contact', known, null, to, 700) : p.ask !== 'to' ? null : {
    ...confirm(d, '', null), widgets: [
      panel(MIDDLE - 330, 110, 660, 260, { tint: '#05070a', name: 'window' }), words(MIDDLE, 146, 'Do you want to send this message', 25, { align: 'center' }), words(MIDDLE, 180, 'to a phone number or an email address?', 25, { align: 'center' }),
      ...([['Phone Number', 'number', true], ['Email Address', 'address', true], ['Contact', 'contact', known.length > 0]] as const).map(([name, what, may], i) => key(MIDDLE - 310 + i * 210, 230, 200, 110, name, may ? () => ask(d, what) : null, { size: 25 })),
    ],
  }
  return {
    title: 'SMS Text Message Draft', sign: 'mail', back: done, over, widgets: [
      setting(X, 54, WIDTH, 96, 'To', o.to || '_____', () => ask(d, 'to'), { large: 28 }), setting(X, 160, WIDTH, 196, 'Message', o.words ? trimmed(o.words, 60) : '_____', () => ask(d, 'words', o.words), { large: 26 }),
      key(X, 372, third, 104, 'Delete', p.about.index === undefined && !o.to && !o.words ? null : () => { if (p.about.index !== undefined) u.drafts = u.drafts.filter((_, i) => i !== p.about.index); done() }, { size: 26 }),
      key(X + third + 10, 372, third, 104, 'Save', o.to || o.words ? () => { u.drafts = p.about.index === undefined ? [...u.drafts, o] : u.drafts.map((q, i) => (i === p.about.index ? o : q)); done() } : null, { size: 26 }), key(X + 2 * (third + 10), 372, third, 104, 'Send', null, { size: 26 }),
    ],
  }
}

// ---- position reports (7-20) ----

export function reports(d: Desk, p: Page): Sheet {
  const how = d.u.settings.report, half = (WIDTH - 10) / 2
  if (p.ask === 'period') return number(d, { title: 'Report Period', unit: 'min', most: 2, least: 2, top: 60, shut: quit(d), done: (v) => { how.period = v * 60 } })
  const row = (x: number, name: string, value: string): Widget[] => [panel(x, 268, half, 92, { tint: INK.black, name }), words(x + half / 2, 290, name, 20, { align: 'center', ink: INK.label }), words(x + half / 2, 330, value, 30, { align: 'center' })]
  return {
    title: 'Services – Position Reports', sign: 'report', widgets: [
      ...status(52, 92, 'Status', 'Unavailable'), toggle(X, 156, half, 100, 'Automatic Reporting', how.on, () => { how.on = !how.on }, { size: 25 }), setting(X + half + 10, 156, half, 100, 'Report Period', { text: String(how.period / 60), unit: 'min' }, how.on ? () => ask(d, 'period', String(how.period / 60)) : null, { large: 30 }),
      ...row(X, 'Time Until Transmit', '__:__'), ...row(X + half + 10, 'Reports in Queue', '0'), key(MIDDLE - 140, 374, 280, 102, 'Send Report', null, { size: 27 }),
    ],
  }
}

// ---- the people (7-23) ----

const MOST = 250
export function contacts(d: Desk, p: Page): Sheet {
  const { u } = d, one = p.about.contact, old = p.about.index
  if (p.tab === 'one' && one) {
    const set = (how: Partial<Contact>): void => { p.about.contact = { ...one, ...how } }, done = (): void => { p.tab = ''; p.ask = ''; p.about = {} }, x = X + 60, w = WIDTH - 120
    if (p.ask === 'name') return { ...letters(d, { title: 'Name', most: 30, words: true, done: (t) => { quit(d)(); set({ name: t.trim() }) } }), back: quit(d) }
    if (p.ask === 'phone') return telephone(d, 'Phone Number', (t) => set({ phone: t }))
    if (p.ask === 'mail') return address(d, 'Email Address', (t) => set({ mail: t.trim() }))
    return { title: old === undefined ? 'Create Contact' : 'Edit Contact', sign: 'person', back: done, widgets: [
      setting(x, 56, w, 92, 'Name', one.name || '_____', () => ask(d, 'name', one.name), { large: 28 }), setting(x, 158, w, 92, 'Phone Number', one.phone || '_____', () => ask(d, 'phone', one.phone), { large: 28 }), setting(x, 260, w, 92, 'Email Address', one.mail || '_____', () => ask(d, 'mail', one.mail), { large: 28 }),
      key(MIDDLE - 150, 368, 300, 108, 'Save Contact', one.name && (one.phone || one.mail) ? () => { u.contacts = old === undefined ? [...u.contacts, one] : u.contacts.map((c, i) => (i === old ? one : c)); done() } : null, { size: 27 }),
    ] }
  }
  if (p.ask === 'search') return { ...letters(d, { title: 'Contact Name', most: 30, words: true, done: (t) => { quit(d)(); p.about = { name: t.trim() } } }), back: quit(d) }
  const wanted = (p.about.name ?? '').toUpperCase(), all = u.contacts.map((c, i) => ({ c, i })).filter(({ c }) => c.name.toUpperCase().includes(wanted)).sort((a, b) => naturally(a.c.name, b.c.name)), picked = old === undefined ? undefined : u.contacts[old]
  const over = !picked ? null : p.ask === 'erase' ? confirm(d, `Delete ${picked.name}?`, () => { u.contacts = u.contacts.filter((c) => c !== picked); p.about = { name: p.about.name } }) : p.ask !== 'options' ? null : slide(d, trimmed(picked.name, 36), [{ columns: 4, high: 92, items: [
    item('Call', null), item('Send Message', () => open(d, 'text', { draft: { to: picked.phone || picked.mail, words: '' } }, 'Draft')), item('Edit', () => { p.about = { index: old, contact: { ...picked } }; p.tab = 'one'; p.ask = '' }), item('Delete', () => ask(d, 'erase')),
  ] }])
  return {
    title: 'Services – Contacts', sign: 'person', over, widgets: [
      words(PAGE.x + PAGE.w - 14, 22, `${u.contacts.length} / ${MOST}`, 24, { align: 'right' }), icon(X, 52, 200, 100, 'Add', 'person', u.contacts.length < MOST ? () => { p.about = { contact: { name: '', phone: '', mail: '' } }; p.tab = 'one'; p.ask = '' } : null, { size: 24 }),
      wanted ? icon(X + 210, 52, 200, 100, 'Clear Search', 'lens', () => { p.about = {} }, { size: 22 }) : icon(X + 210, 52, 200, 100, 'Search', 'lens', u.contacts.length ? () => ask(d, 'search') : null, { size: 24 }), panel(X, 162, WIDTH, 318, { tint: INK.black, name: 'well' }),
      ...(all.length ? [] : [words(MIDDLE, 320, 'No Contacts', 26, { align: 'center', ink: INK.grey })]),
    ],
    lists: all.length ? [list(d, 'contacts', X + 6, 168, WIDTH - 12, 306, all.map(({ c, i }, k) => key(2, k * 78 + 2, WIDTH - 30, 72, '', () => { p.about = { ...p.about, index: i }; ask(d, 'options') }, { name: `contact ${i}`, paint: (to) => { write(to, trimmed(c.name, 40), 16, 24, 25, INK.white); write(to, trimmed([c.phone, c.mail].filter(Boolean).join('   '), 60), 16, 52, 20, INK.cyan) } })))] : undefined,
  }
}
