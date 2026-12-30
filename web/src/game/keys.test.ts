// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { PARTNERS, PROFILES, profileFor, slot } from '../lib/config'
import { KEY_DEFAULTS, pretty } from './keys'
import { BARS, Radar, SCALES } from './radar'

const read = (relative: string) =>
  readFileSync(fileURLToPath(new URL(relative, import.meta.url)), 'utf8')

// The settings tab's rows in their order, and the controls its Buttons tab offers.
function rows(settings: string): { id: string; group: string }[] {
  const block = /const KEY_ROWS: Row\[\] = \[([\s\S]*?)\n\]/.exec(settings)
  expect(block, 'KEY_ROWS not found').toBeTruthy()
  return Array.from(
    block![1].matchAll(/id:\s*'([\w.]+)',[\s\S]*?group:\s*'(\w+)'/g),
    (m) => ({ id: m[1], group: m[2] })
  )
}
function buttonIds(settings: string): string[] {
  const block = /const BUTTONS = new Set\(\[([\s\S]*?)\]\)/.exec(settings)
  expect(block, 'BUTTONS not found').toBeTruthy()
  return Array.from(block![1].matchAll(/'([\w.]+)'/g), (m) => m[1])
}

// The engine and the menu's Keys tab share KEY_DEFAULTS, so the tables cannot
// disagree; these tests guard the two remaining ways the sets can fall out of
// step.
describe('key bindings', () => {
  it('binds every action the engine dispatches', () => {
    const engine = read('./engine.ts')
    const used = new Set(
      Array.from(
        engine.matchAll(/(?:key_of|held)\("([\w.]+)"\)/g),
        (m) => m[1]
      )
    )
    expect(used.size).toBeGreaterThan(20) // the scan found the call sites at all
    expect(used.has('lights.test')).toBe(true) // held actions count
    const unbound = [...used]
      .filter((action) => !(action in KEY_DEFAULTS))
      .sort()
    expect(unbound).toEqual([])
  })

  it('dispatches every bound action, so no Settings row is a dead key', () => {
    const engine = read('./engine.ts')
    const used = new Set(
      Array.from(
        engine.matchAll(/(?:key_of|held)\("([\w.]+)"\)/g),
        (m) => m[1]
      )
    )
    const dead = Object.keys(KEY_DEFAULTS)
      .filter((action) => !used.has(action))
      .sort()
    expect(dead).toEqual([])
  })

  it('offers every bindable action in the Keys and Buttons tabs', () => {
    const settings = read('../components/SettingsDialog.tsx')
    // KEY_ROWS is every row, `{ id: '...'` each; the Buttons tab is the subset
    // the BUTTONS set names. A row whose id has no default renders as '—',
    // telling the player a working control is unbound.
    const keys = rows(settings).map((row) => row.id)
    const buttons = buttonIds(settings)
    for (const [table, ids] of [
      ['KEY_ROWS', keys],
      ['BUTTONS', buttons],
    ] as const) {
      expect(ids.length).toBeGreaterThan(10)
      const missing = ids.filter((id) => !(id in KEY_DEFAULTS)).sort()
      expect(missing, `${table} rows with no default binding`).toEqual([])
    }
    const orphans = buttons.filter((id) => !keys.includes(id)).sort()
    expect(orphans, 'BUTTONS naming a control KEY_ROWS lacks').toEqual([])
  })

  it('offers the displays view and its next page in the Buttons tab, so a stick button can glance at them (#332, #335)', () => {
    const buttons = buttonIds(read('../components/SettingsDialog.tsx'))
    for (const id of ['view.displays', 'option.displays'])
      expect(buttons, `BUTTONS lacks ${id}`).toContain(id)
  })

  it('offers the antenna elevation in the Keys and Buttons tabs', () => {
    const settings = read('../components/SettingsDialog.tsx')
    const keys = rows(settings).map((row) => row.id)
    for (const id of ['antenna.up', 'antenna.down']) {
      expect(keys, `KEY_ROWS lacks ${id}`).toContain(id)
      expect(buttonIds(settings), `BUTTONS lacks ${id}`).toContain(id)
    }
  })

  it('reads a held action by its key, a live shift-chord owning its bare key', () => {
    const engine = read('./engine.ts')
    const fn = /\nfunction held\(action\)\{[^\n]*\n[^\n]*\n[^\n]*\n/.exec(engine)?.[0] ?? ''
    expect(fn).not.toBe('')
    const held = (action: string, down: string[], taken: string[] = []) => new Function('action', 'down', 'taken', `const keys=new Set(down), radio_held=new Set(taken), bind={ "trim.down":"Comma", "trim.left":"Shift+Comma", reject:"None", "look.up":"ArrowUp" }, key_of=(a)=>bind[a]; ${fn} return held(action);`)(action, down, taken) as boolean
    expect(held('trim.down', ['Comma'])).toBe(true)
    expect(held('trim.down', ['Comma', 'Shift+Comma'])).toBe(false) // Shift+, is roll trim
    expect(held('trim.left', ['Comma', 'Shift+Comma'])).toBe(true)
    expect(held('trim.left', ['Comma'])).toBe(false)
    expect(held('reject', ['None'])).toBe(false) // an unbound action is never held
    expect(held('look.up', ['ArrowUp'], ['ArrowUp'])).toBe(false) // the radio menu took it (#323): it looks nowhere until let go
    expect(held('look.up', ['ArrowUp'], ['ArrowDown'])).toBe(true)
  })

  it('gives each chord to one action, so a keypress is never ambiguous', () => {
    // Enter deliberately serves both: on deck it launches the jet from the
    // catapult, and in the air it acquires a target. They can never both
    // apply at once. Space fires in flight and pauses a replay, which answers
    // no key that works the jet. A rebind leaves these pairs together
    // (SHARED, lib/config.ts).
    const shared = new Set(['acquire/launch', 'fire/pause'])
    const byChord = new Map<string, string[]>()
    for (const [action, chord] of Object.entries(KEY_DEFAULTS)) {
      if (chord === 'None') continue // unbound is not a collision
      byChord.set(chord, [...(byChord.get(chord) ?? []), action])
    }
    const clashes = [...byChord.entries()]
      .filter(([, actions]) => actions.length > 1)
      .map(([chord, actions]) => `${chord}: ${actions.sort().join('/')}`)
      .filter((line) => !shared.has(line.split(': ')[1]))
      .sort()
    expect(clashes).toEqual([])
  })

  it('offers every view, look, zoom and replay key in the Keys tab', () => {
    const settings = read('../components/SettingsDialog.tsx')
    const block = rows(settings).map((row) => row.id)
    for (const id of [
      'view.cockpit',
      'view.hud',
      'view.displays',
      'view.chase',
      'view.flypast',
      'view.weapon',
      'option.cockpit',
      'option.hud',
      'option.displays',
      'look.up',
      'look.down',
      'look.left',
      'look.right',
      'look.target',
      'zoom.in',
      'zoom.out',
      'pause',
      'dump',
      'secure.port',
      'secure.starboard',
    ])
      expect(block, `KEY_ROWS lacks ${id}`).toContain(id)
  })

  it('groups the rows in the order the tabs draw them, each group in one run', () => {
    const settings = read('../components/SettingsDialog.tsx')
    const order = Array.from(
      /const GROUP_ORDER = \[([^\]]*)\]/
        .exec(settings)![1]
        .matchAll(/'(\w+)'/g),
      (m) => m[1]
    )
    const runs = rows(settings)
      .map((row) => row.group)
      .filter((group, index, all) => group !== all[index - 1])
    expect(runs).toEqual(order) // every group drawn, in order, none split
  })

  it('keeps each control beside the ones it works with', () => {
    const settings = read('../components/SettingsDialog.tsx')
    const group = new Map(rows(settings).map((row) => [row.id, row.group]))
    // The pilot's example: the gear, the brakes, the hook and the flaps are all
    // takeoff and landing, and the parking brake sat in Flight.
    for (const id of [
      'gear',
      'brake.wheel',
      'brake.parking',
      'hook',
      'flaps.extend',
      'launch',
    ])
      expect(group.get(id), id).toBe('landing')
    for (const id of ['acquire', 'tdc.designate', 'antenna.up', 'radar.silent'])
      expect(group.get(id), id).toBe('sensors')
    for (const id of ['dump', 'secure.port', 'lights', 'eject'])
      expect(group.get(id), id).toBe('systems')
    for (const id of ['altitude', 'reject', 'baro.up', 'heading.left'])
      expect(group.get(id), id).toBe('instruments')
    for (const id of ['menu', 'time.faster', 'pause', 'chat', 'shout'])
      expect(group.get(id), id).toBe('game')
    for (const id of ['pitch.up', 'throttle.up', 'trim.up', 'trim.reset'])
      expect(group.get(id), id).toBe('flight')
  })

  it('pairs each control with its opposite, up before down, left before right', () => {
    const ids = rows(read('../components/SettingsDialog.tsx')).map(
      (row) => row.id
    )
    const pairs: [string, string][] = []
    for (const [first, second] of [
      ['up', 'down'],
      ['left', 'right'],
      ['extend', 'retract'],
      ['in', 'out'],
      ['faster', 'slower'],
      ['forward', 'aft'],
      ['port', 'starboard'],
    ])
      for (const id of ids)
        if (id.endsWith('.' + first))
          pairs.push([id, id.slice(0, -first.length) + second])
    expect(pairs.length).toBeGreaterThan(15)
    for (const [first, second] of pairs)
      expect(ids.indexOf(second), `${second} right after ${first}`).toBe(
        ids.indexOf(first) + 1
      )
  })

  it('starts each pair in the left column, so its halves share a line in both tabs', () => {
    const settings = read('../components/SettingsDialog.tsx')
    const buttons = new Set(buttonIds(settings))
    const all = rows(settings)
    for (const [tab, shown] of [
      ['Keys', all],
      ['Buttons', all.filter((row) => buttons.has(row.id))],
    ] as const) {
      const column = new Map<string, number>()
      const seen = new Map<string, number>()
      for (const row of shown) {
        const index = seen.get(row.group) ?? 0
        column.set(row.id, index % 2)
        seen.set(row.group, index + 1)
      }
      const opposite = (id: string) =>
        id
          .replace(/\.up$/, '.down')
          .replace(/\.left$/, '.right')
          .replace(/\.extend$/, '.retract')
          .replace(/\.in$/, '.out')
          .replace(/\.faster$/, '.slower')
          .replace(/\.forward$/, '.aft')
          .replace(/\.port$/, '.starboard')
      const split = shown
        .filter(
          (row) => opposite(row.id) !== row.id && column.has(opposite(row.id))
        )
        .filter((row) => column.get(row.id) !== 0)
        .map((row) => row.id)
      expect(split, `${tab} pairs that straddle two lines`).toEqual([])
    }
  })

  it('shows no hand-written key caps in the Keys tab: every key there is a binding', () => {
    const settings = read('../components/SettingsDialog.tsx')
    const caps = Array.from(
      settings.matchAll(/<Key>([^<{][^<]*)<\/Key>/g),
      (m) => m[1]
    )
    expect(caps, 'a fixed key the player can no longer trust').toEqual([])
  })

  it('draws the Buttons tab from the same rows, so its order cannot drift', () => {
    expect(read('../components/SettingsDialog.tsx')).toContain(
      'const BUTTON_ROWS = KEY_ROWS.filter((row) => BUTTONS.has(row.id))'
    )
  })

  it('keeps the number row, the arrows, −/= and Space as defaults', () => {
    expect(
      [
        'view.cockpit',
        'view.hud',
        'view.displays',
        'view.chase',
        'view.flypast',
        'view.weapon',
      ].map((action) => KEY_DEFAULTS[action])
    ).toEqual(['Digit1', 'Digit2', 'Digit3', 'Digit4', 'Digit5', 'Digit6'])
    // and with Shift, each view's minor option (#260): the I key that toggled the SA panel is the radar's bars now (#318)
    expect(
      ['option.cockpit', 'option.hud', 'option.displays'].map((action) => KEY_DEFAULTS[action])
    ).toEqual(['Shift+Digit1', 'Shift+Digit2', 'Shift+Digit3'])
    expect(Object.entries(KEY_DEFAULTS).filter(([, key]) => key === 'KeyI')).toEqual([['radar.bars', 'KeyI']])
    expect(KEY_DEFAULTS).not.toHaveProperty('repeater')
    expect(KEY_DEFAULTS).not.toHaveProperty('view.padlock')
    expect(KEY_DEFAULTS).not.toHaveProperty('option.weapon') // the weapon view has one camera (#315): Shift+6 does nothing
    expect(Object.values(KEY_DEFAULTS)).not.toContain('Shift+Digit6')
    expect(
      ['look.up', 'look.down', 'look.left', 'look.right'].map(
        (action) => KEY_DEFAULTS[action]
      )
    ).toEqual(['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight'])
    // −/= step the radar's range in the cockpit and HUD views, and Shift the zoom (#329)
    expect([KEY_DEFAULTS['range.up'], KEY_DEFAULTS['range.down']]).toEqual([
      'Minus',
      'Equal',
    ])
    expect([KEY_DEFAULTS['zoom.in'], KEY_DEFAULTS['zoom.out']]).toEqual([
      'Shift+Equal',
      'Shift+Minus',
    ])
    expect(KEY_DEFAULTS.pause).toBe('Space')
  })

  it('reads no player key by its code: views, looks, zoom and the replay pause go through the bindings', () => {
    const engine = read('./engine.ts')
    expect(engine).not.toMatch(/keys\.has\("(Arrow\w+|Minus|Equal)"\)/)
    expect(engine).not.toMatch(/k==="(Digit[1-6]|Space)"/)
    expect(engine).not.toMatch(/\^Digit\[1-6\]/)
    const views: Record<string, string> = {
      'view.cockpit': 'cockpit',
      'view.chase': 'chase',
      'view.flypast': 'flypast',
    }
    for (const [action, view] of Object.entries(views))
      expect(engine).toContain(
        `if(ch===key_of("${action}")) set_view("${view}",source);`
      )
    expect(engine).toContain('if(ch===key_of("view.displays")) peek_press(k,source);') // head-down at once, and back from a glance (#332)
    expect(engine).toMatch(
      /if\(ch===key_of\("view\.hud"\)\)\{ if\(cfg\.view==="hud"\) overlay_press\(source\); else set_view\("hud",source\); \}/
    )
    expect(engine).toContain('if(ch===key_of("view.weapon")) weapon_press(source);')
    for (const press of [
      'if(ch===key_of("option.cockpit")){ if(cfg.view==="cockpit"){ if(!playback) pit_press("reject",0); } else set_view("cockpit",source); }',
      'if(ch===key_of("option.hud")){ if(cfg.view==="hud"){ if(!playback) pit_press("reject",0); } else set_view("hud",source); }',
      'if(ch===key_of("option.displays")){ if(cfg.view==="ddi") page_press(); else set_view("ddi",source); }',
    ])
      expect(engine).toContain(press)
    expect(engine).not.toContain('key_of("option.weapon")')
    for (const action of ['look.up', 'look.down', 'look.left', 'look.right'])
      expect(
        engine.match(
          new RegExp(`held\\("${action.replace('.', '\\.')}"\\)`, 'g')
        )
      ).toHaveLength(3) // the head, the chase orbit and the map's pan
    for (const action of ['zoom.in', 'zoom.out', 'range.up', 'range.down'])
      expect(
        engine.match(
          new RegExp(`held\\("${action.replace('.', '\\.')}"\\)`, 'g')
        )
      ).toHaveLength(1) // in zooming, which the sweep, the chase dolly and the map read (#329)
    expect(engine.match(/\bzooming\((?:1|-1)\)/g)).toHaveLength(6)
    expect(engine).not.toMatch(/replace\(\/\^Shift\\\+\/,""\)/) // a held zoom honours its chord, never its bare key
  })

  it('answers a replay on the keys the pilot bound: a rebound view, and a rebound pause', () => {
    const engine = read('./engine.ts')
    const fn =
      /\nfunction watching\(ch\)\{[^\n]*\n[^\n]*\n/.exec(engine)?.[0] ?? ''
    expect(fn).not.toBe('')
    const watch = (ch: string) =>
      new Function(
        'ch',
        `let playback_held=false; const bind={ "view.chase":"KeyQ", pause:"KeyP" }, key_of=(a)=>bind[a]??({ "view.cockpit":"Digit1", map:"KeyM", fire:"Space" })[a], playback_hold=(v)=>{ playback_held=v; };
        ${fn} return [watching(ch), playback_held];`
      )(ch) as [boolean, boolean]
    expect(watch('KeyQ')).toEqual([true, false]) // the chase view, rebound
    expect(watch('Digit4')).toEqual([false, false]) // its old key is gone
    expect(watch('Digit1')).toEqual([true, false])
    expect(watch('KeyP')).toEqual([false, true]) // pause, rebound: it pauses and goes no further
    expect(watch('Space')).toEqual([false, false]) // Space no longer pauses, nor fires
  })

  it('shows both halves of every axis pair the engine reads as a pair', () => {
    // An axis the engine reads as index and index+1 is a POV pair. The settings
    // tab must know about it, or it draws only the bound half — and a hat whose
    // vertical half is missing or mis-bound then looks exactly like a working
    // one, because pushing it up moves nothing on screen.
    const engine = read('./engine.ts')
    const paired = new Set(
      Array.from(
        engine.matchAll(
          /bind\.axes\.(\w+)\s*\?\?\s*""[\s\S]{0,200}?hi\s*\+\s*1/g
        ),
        (m) => m[1]
      )
    )
    expect(paired.size).toBeGreaterThan(0) // the scan found the pair reads at all
    // PAIRS lives in lib/config.ts, not the settings tab: the engine's read,
    // the tab's row marks and unreachable() all need the same answer, and a
    // second copy is how they drift (#152).
    const shared = read('../lib/config.ts')
    const declared = new RegExp(`const PAIRS = new Set\\(\\[([^\\]]*)\\]`).exec(
      shared
    )
    expect(declared, 'PAIRS not found').toBeTruthy()
    const shown = new Set(
      Array.from(declared![1].matchAll(/'([\w.]+)'/g), (m) => m[1])
    )
    expect(
      [...paired].sort(),
      'engine pair reads vs PAIRS in the settings tab'
    ).toEqual([...shown].sort())
  })

  it('binds only real actions in the built-in device maps', () => {
    // A device default naming an action that does not exist binds a physical
    // button to nothing at all, silently — there is no error, the button simply
    // does not work, and it looks like a hardware fault.
    const config = read('../lib/config.ts')
    const block =
      /export const PROFILES: StickProfile\[\] = \[([\s\S]*?)\n\]/.exec(config)
    expect(block, 'PROFILES not found').toBeTruthy()
    const maps = Array.from(
      block![1].matchAll(/buttons:\s*\{([\s\S]*?)\},?\n/g)
    )
    expect(
      maps.length,
      'every profile must declare a button map'
    ).toBeGreaterThan(2)
    const actions = maps.flatMap((m) =>
      Array.from(m[1].matchAll(/'?([\w.]+)'?\s*:\s*'/g), (q) => q[1])
    )
    expect(actions.length).toBeGreaterThan(10)
    const engine = read('./engine.ts')
    const special = new Set(
      Array.from(engine.matchAll(/action===["']([\w.]+)["']/g), (m) => m[1])
    )
    const looks = new Set(['look.up', 'look.down', 'look.left', 'look.right'])
    const unknown = actions
      .filter((a) => !(a in KEY_DEFAULTS) && !special.has(a) && !looks.has(a))
      .sort()
    expect(
      unknown,
      'device map binds actions the engine does not know'
    ).toEqual([])
  })

  it('resolves each device to the right built-in profile, most specific first', () => {
    expect(
      profileFor(
        'Turtle Beach VelocityOne Flightstick (Vendor: 10f5 Product: 7055)',
        ''
      ).name
    ).toContain('VelocityOne')
    expect(
      profileFor('Xbox Wireless Controller (STANDARD GAMEPAD)', 'standard').name
    ).toBe('Standard gamepad')
    expect(profileFor('Some Unknown Stick', '').name).toBe('Generic joystick')
    // Order matters: a MEASURED model beats the generic standard layout, so a
    // known stick does not silently take the gamepad map. That rule assumes
    // the device reports its OWN raw layout - and mapping === 'standard' says
    // it does not. Remapped, the pad reports 4 axes / 17 buttons and the
    // VelocityOne map's trigger (button 17 of 0..16) points past the end: the
    // named map cannot shoot, the standard one can (#152). So the rule is
    // SCOPED to the raw case rather than overturned.
    expect(profileFor('VelocityOne Flightstick', '').name).toContain(
      'VelocityOne'
    )
    expect(profileFor('VelocityOne Flightstick', 'standard').name).toBe(
      'Standard gamepad'
    )
    // The last profile is the catch-all, so resolution can never return nothing.
    expect(PROFILES[PROFILES.length - 1].match('anything at all', '')).toBe(
      true
    )
  })

  it('flies the BVR loop from the VelocityOne stick: castle selects, 16 looks or acquires, 17 steps RWS/TWS or undesignates, 18 fires', () => {
    const stick = profileFor(
      'Turtle Beach VelocityOne Flightstick (Vendor: 10f5 Product: 7055)',
      ''
    )
    expect(stick.axes.weapon).toBe('8')
    expect(stick.axes.trim).toBe('')
    expect(stick.axes.zoom).toBe('')
    // Stored raw, each the stick's label - 1 (#318): 16's click looks at the
    // target and its hold acquires, 17's click steps RWS/TWS and its hold
    // undesignates, and the thumbwheel's click, 15, steps the bars.
    expect(stick.buttons['look.target']).toBe('15')
    expect(stick.buttons.acquire).toBe('15:hold')
    expect(stick.buttons['radar.mode']).toBe('16')
    expect(stick.buttons['radar.undesignate']).toBe('16:hold')
    expect(stick.buttons['radar.bars']).toBe('14')
    expect(stick.buttons.fire).toBe('17')
    // The wheel's roll, forward down: pitch trim, and the antenna under an
    // air-to-air master (engine.ts pad_press). 16 and 17 trim too, in an
    // aircraft with nothing to fight with.
    expect(stick.buttons['trim.down']).toBe('12,15')
    expect(stick.buttons['trim.up']).toBe('13,16')
    expect(stick.buttons['antenna.down']).toBe('12')
    expect(stick.buttons['antenna.up']).toBe('13')
    // The base's front-centre diamond (measured 2026-08-16): deliberate
    // actions only, because a base button cannot be reached in a turn.
    expect(stick.buttons.menu).toBe('19')
    expect(stick.buttons['trim.left']).toBe('20')
    expect(stick.buttons['jettison.emergency']).toBe('21')
    expect(stick.buttons['trim.right']).toBe('22')
    expect(stick.buttons.select).toBeUndefined() // the cycle key stays on the keyboard; the stick selects positionally
    // Buttons 1-4 by the stick's labels (#328): the G-limit override, approach
    // power, chaff and the countermeasures programme. The view cycle has no
    // stick binding.
    expect([stick.buttons.override, stick.buttons.atc, stick.buttons.chaff, stick.buttons.flares]).toEqual(['0', '1', '2', '3'])
    expect(stick.buttons.view).toBeUndefined()
    expect(stick.buttons['zoom.in']).toBeUndefined()
    expect(stick.buttons['zoom.out']).toBeUndefined()
  })

  it('gives each button slot of a built-in map one control, a click and a hold being two, but the partners a default shares (#328)', () => {
    const partners = new Set(PARTNERS.map(([one, two]) => [one, two].sort().join('/')))
    for (const profile of PROFILES) {
      const held = new Map<string, string[]>()
      for (const [action, value] of Object.entries(profile.buttons))
        for (const part of value.split(',')) held.set(part, [...(held.get(part) ?? []), action])
      const shared = [...held.entries()]
        .filter(([, actions]) => actions.length > 1)
        .filter(([, actions]) => !(actions.length === 2 && partners.has([...actions].sort().join('/'))))
        .map(([part, actions]) => `${part}: ${actions.sort().join('/')}`)
      expect(shared, profile.name).toEqual([])
    }
    const stick = profileFor('VelocityOne Flightstick', '')
    expect(stick.buttons['look.target']).not.toBe(stick.buttons.acquire) // one button, two slots
    expect(slot(stick.buttons.acquire).index).toBe(slot(stick.buttons['look.target']).index)
  })

  it('keeps the standard gamepad profile inside the layout the spec guarantees', () => {
    // This is the one profile written without the hardware in hand, and it is
    // only safe because the W3C standard mapping fixes the indices: 17 buttons
    // (0-16) and 4 axes (0-3). An index outside that is a guess, not a spec.
    const standard = PROFILES.find((p) => p.name === 'Standard gamepad')
    expect(standard).toBeTruthy()
    for (const [action, value] of Object.entries(standard!.buttons)) {
      const index = slot(value).index // a hold is on its button (#322)
      expect(index, `${action} button index`).toBeGreaterThanOrEqual(0)
      expect(index, `${action} button index`).toBeLessThanOrEqual(16)
    }
    // The right stick's press looks at the target and, held, acquires; back
    // undesignates (#333).
    expect([standard!.buttons['look.target'], standard!.buttons.acquire, standard!.buttons['radar.undesignate']]).toEqual(['11', '11:hold', '8'])
    // An unknown stick: the trigger, then acquire and undesignate on the next two.
    expect(profileFor('Some Unknown Stick', '').buttons).toEqual({ fire: '0', acquire: '1', 'radar.undesignate': '2' })
    for (const [axis, value] of Object.entries(standard!.axes)) {
      if (value === '') continue
      const index = Number(value.replace('-', ''))
      expect(index, `${axis} axis index`).toBeGreaterThanOrEqual(0)
      // look is a PAIR and reads index+1, so it must leave room for its second half.
      expect(
        index +
          (axis === 'look' || axis === 'trim' || axis === 'weapon' ? 1 : 0),
        `${axis} axis index`
      ).toBeLessThanOrEqual(3)
    }
  })

  it('offers 1-based axis and button numbers while storing the 0-based index', () => {
    // Hardware and the platform controller panels number controls from 1, the
    // Gamepad API from 0. Only the DISPLAY carries the +1: the stored value
    // indexes pad.axes/pad.buttons and travels in exported profiles.
    const settings = read('../components/SettingsDialog.tsx')
    for (const kind of ['axisOptions', 'buttonOptions']) {
      const block = new RegExp(
        `${kind}\\.map\\(\\(option\\) => \\{([\\s\\S]*?)\\n\\s*\\}\\)\\}`
      ).exec(settings)
      expect(block, `${kind} list not found`).toBeTruthy()
      const body = block![1]
      // stored: the raw option, never the incremented one
      expect(body, `${kind} must store the raw index`).toMatch(
        /value=\{option\}/
      )
      expect(body, `${kind} must not store an incremented index`).not.toMatch(
        /value=\{[^}]*\+\s*1[^}]*\}/
      )
      // displayed: option + 1
      expect(body, `${kind} must display 1-based`).toMatch(
        /Number\(option\)\s*\+\s*1/
      )
    }
  })

  it('renders an unbound action as a dash rather than the word None', () => {
    expect(pretty('None')).toBe('—')
    expect(pretty(KEY_DEFAULTS['trim.reset'])).toBe('—')
  })

  it('binds the radio to the character \\, and names it as itself', () => {
    expect(KEY_DEFAULTS.radio).toBe('\\') // the key that types it on the player's layout (radar-input.test.ts)
    expect(pretty(KEY_DEFAULTS.radio)).toBe('\\')
  })

  it('puts chat on the backtick key, with chat to everyone on its Shift chord', () => {
    expect(KEY_DEFAULTS.chat).toBe('Backquote')
    expect(KEY_DEFAULTS.shout).toBe('Shift+Backquote')
    // the key cap's glyph, not the raw KeyboardEvent code, in the help line and settings
    expect(pretty(KEY_DEFAULTS.chat)).toBe('`')
    expect(pretty(KEY_DEFAULTS.shout)).toBe('Shift+`')
  })
})

// The canvas prompts that tell the pilot which key to press name the key bound
// to that action, as the help line does: the default's letter inside the
// sentence sent a pilot who had moved the launch or the map to a dead key, on
// the catapult where the prompt is the only thing naming the shot's key.
describe('the prompts that name a key', () => {
  const engine = read('./engine.ts')
  const key_of = /\nfunction key_of\(action\)\{[^\n]*\n/.exec(engine)?.[0] ?? ''
  // translate as the engine's: the catalogue key with its placeholders filled
  const run = (code: string, keys: Record<string, string>) => new Function('pretty', 'KEYS', 'keys', `const cfg={ keys }, translate=(t,v)=>t.replace(/\\{(\\w+)\\}/g,(_,n)=>v[n]), shown=[];
    const hud_message=(t)=>shown.push(t), launch_status=()=>2, net_notice_t=0, messages_shown=()=>true, mctx={ fillText:(t)=>shown.push(t) };
    ${key_of} ${code} return shown;`)(pretty, KEY_DEFAULTS, keys) as string[]
  const banner = /\n\tif\(net_notice_t<=0&&messages_shown\(\)\)\{[^\n]*\n/.exec(engine)?.[0] ?? ''
  const map = /mctx\.fillText\(translate\("\{key\} to close"[^;]*;/.exec(engine)?.[0] ?? ''

  it('names the launch key in the catapult banner, as bound', () => {
    expect(banner).not.toBe('')
    expect(run(banner, {})).toEqual(['PRESS Enter TO LAUNCH'])
    expect(run(banner, { launch: 'Space' })).toEqual(['PRESS Space TO LAUNCH'])
  })
  it('names the map key in the map\'s close prompt, as bound', () => {
    expect(map).not.toBe('')
    expect(run(map, {})).toEqual(['M to close'])
    expect(run(map, { map: 'Shift+KeyN' })).toEqual(['Shift+N to close'])
  })
})

// The air-to-ground controls (#22): the weapon release button on a chord of
// the trigger and the air-to-ground weapon on one of weapon select, offered in
// the Keys and Buttons tabs only where air-to-ground is (game/ground.ts).
describe('the air-to-ground controls', () => {
  const settings = read('../components/SettingsDialog.tsx')
  it('sit on Shift+Space and Shift+Tab', () => {
    expect([KEY_DEFAULTS.release, KEY_DEFAULTS['select.ground']]).toEqual(['Shift+Space', 'Shift+Tab'])
  })
  it('are the rows marked air-to-ground, in both tabs', () => {
    const block = /const KEY_ROWS: Row\[\] = \[([\s\S]*?)\n\]/.exec(settings)?.[1] ?? ''
    const marked = Array.from(block.matchAll(/\{\s*id:\s*'([\w.]+)',[^}]*?ground: true[^}]*\}/g), (m) => m[1])
    expect(marked).toEqual(['select.ground', 'release'])
    for (const id of marked) expect(buttonIds(settings), id).toContain(id)
  })
  it('are offered only where air-to-ground is, in each tab and in the warning a rebind gives', () => {
    const line = /\nconst offered = \(row: Row\) => ([^\n]*)\n/.exec(settings)?.[1] ?? ''
    expect(line).not.toBe('')
    const offered = (row: { ground?: boolean }, open: boolean) => new Function('row', 'available', `return ${line}`)(row, () => open) as boolean
    expect([offered({ ground: true }, false), offered({ ground: true }, true), offered({}, false)]).toEqual([false, true, true])
    expect(settings).toContain('const hits = KEY_ROWS.filter((row) => offered(row) && found(row))')
    expect(settings).toMatch(/const buttonHits = BUTTON_ROWS\.filter\(\n\s*\(row\) => offered\(row\) && shows\(/)
    expect(settings).toMatch(/const told = next\.taken\.filter\(\n\s*\(id\) => !KEY_ROWS\.some\(\(row\) => row\.id === id && !offered\(row\)\)\n\s*\)\n\s*setTaken\(told\.length \? \{ from: told, chord \} : null\)/)
  })
})

// The keyboard's chords and the keys that share −, = and the arrows (#324, #329,
// #318, #330): engine functions and keydown lines lifted, over a real Radar.
describe('the keyboard: Shift chords, the range keys and the radar keys', () => {
  const engine = read('./engine.ts')
  const lift = (name: string) => {
    const start = engine.indexOf(`\nfunction ${name}(`) + 1
    expect(start, name).toBeGreaterThan(0)
    const rest = engine.slice(start)
    const end = /\n(?=\S)/.exec(rest.slice(1))
    return end ? rest.slice(0, end.index + 1) : rest
  }
  const keydown = (pattern: RegExp) => {
    const found = pattern.exec(engine)?.[0]
    expect(found, String(pattern)).toBeTruthy()
    return found!
  }
  type Held = { down(code: string, shift: boolean, fresh?: boolean): void; up(code: string): void; held(action: string): boolean; trigger(): boolean; release(): boolean }
  const keyboard = (zoomed: { keys?: Record<string, string> } = {}) =>
    new Function('KEYS', 'saved', `const cfg={ keys:saved }, keys=new Set(), radio_held=new Set(), chord_first=new Set();
      ${[lift('key_of'), lift('held'), lift('chord_down'), lift('chord_up'), lift('trigger_held'), lift('release_held')].join('\n')}
      return { down:chord_down, up:chord_up, held, trigger:trigger_held, release:release_held };`)(KEY_DEFAULTS, zoomed.keys ?? {}) as Held

  it('keeps a burst firing through a Shift pressed after the trigger, and reads a trigger pressed with Shift as the weapon release until it comes up (#318)', () => {
    expect([KEY_DEFAULTS.fire, KEY_DEFAULTS.release]).toEqual(['Space', 'Shift+Space'])
    const k = keyboard()
    const reads = () => [k.trigger(), k.release()]
    k.down('Space', false)
    expect(reads()).toEqual([true, false])
    k.down('ShiftLeft', true)
    expect(reads()).toEqual([true, false]) // Shift to slew or zoom mid-burst: the gun keeps firing, and it is no release
    k.down('Space', true) // the key's own repeat, now with Shift
    expect(reads()).toEqual([true, false])
    k.up('ShiftLeft')
    expect(reads()).toEqual([true, false])
    k.up('Space')
    expect(reads()).toEqual([false, false])
    k.down('ShiftRight', true)
    k.down('Space', true)
    expect(reads()).toEqual([false, true]) // Shift first: the weapon release
    k.up('ShiftRight')
    expect(reads()).toEqual([false, true]) // Shift let go first: still the release, never a gun burst
    k.up('Space')
    expect(reads()).toEqual([false, false])
    const rebound = keyboard({ keys: { fire: 'KeyG' } })
    rebound.down('KeyG', false)
    rebound.down('ShiftLeft', true)
    expect([rebound.trigger(), rebound.release()]).toEqual([true, false])
  })

  it('counts every press of the weapon release, however short the press or long the frame, and none made while paused or lost', () => {
    const w = new Function('KEYS', `const cfg={}, keys=new Set(), radio_held=new Set(), chord_first=new Set(), input={}, hotas={}, MULTIPLAYER=false, net_waiting=false;
      let release_tapped=false, game_paused=false, crash_t=0, mission_done=false, SURFACE=true, pad_release=false, was=false, presses=0;
      const lost=()=>crash_t>0, aim_update=()=>{}, release_hold=(down)=>{ if(down&&!was) presses++; was=down; };
      ${['key_of', 'held', 'chord_down', 'chord_up', 'release_held', 'hands'].map(lift).join('\n')}
      function read_input(){ ${keydown(/aim_update\(\); [^\n]*?release_hold\(SURFACE[^;]*\);/)} }
      return { set:(state)=>{ for(const [name,value] of Object.entries(state)) eval(name+'=value'); }, frame:()=>{ if(!game_paused) hands(0.02); return presses; }, up:chord_up,
        down:(k,shift)=>{ const ch=(shift?'Shift+':'')+k; if(!keys.has(k)){ ${keydown(/if\(ch===key_of\("release"\)[^\n]*/)}\n } chord_down(k,shift,true); } };`)(KEY_DEFAULTS) as {
      set(state: Record<string, unknown>): void
      frame(): number
      up(code: string): void
      down(code: string, shift: boolean): void
    }
    const tap = () => { w.down('Space', true); w.up('Space') }
    w.down('ShiftLeft', true)
    tap()
    expect([w.frame(), w.frame()]).toEqual([1, 1]) // come and gone between two frames
    w.down('Space', true)
    expect([w.frame(), w.frame(), w.frame()]).toEqual([2, 2, 2]) // held
    w.up('Space')
    w.down('Space', true)
    expect([w.frame(), w.frame()]).toEqual([3, 3]) // let go and pressed again within a frame
    w.up('Space')
    w.frame()
    w.set({ crash_t: 1 })
    tap()
    w.frame()
    w.set({ crash_t: 0 })
    expect(w.frame()).toBe(3)
    w.set({ game_paused: true })
    tap()
    w.set({ game_paused: false })
    expect(w.frame()).toBe(3)
    w.set({ SURFACE: false })
    tap()
    expect(w.frame()).toBe(3) // developers alone
  })

  it("reads a trigger pressed afresh without Shift as the trigger, though the page never heard it let go after a press with Shift (#318)", () => {
    const k = keyboard()
    k.down('ShiftLeft', true)
    k.down('Space', true)
    k.up('ShiftLeft') // and Space let go where the page never heard it
    k.down('Space', false, false) // a repeat of the press it did hear: still the release
    expect([k.trigger(), k.release()]).toEqual([false, true])
    k.down('Space', false, true) // pressed again
    expect([k.trigger(), k.release()]).toEqual([true, false])
    k.down('ShiftLeft', true)
    k.down('Space', true, true) // and again with Shift
    expect([k.trigger(), k.release()]).toEqual([false, true])
    expect(engine).toContain('chord_down(k,e.shiftKey,!e.repeat); }') // the key handler's own word on which press is fresh
  })

  it('slews the radar cursor on Shift and an arrow, and turns the head on the arrow alone, whichever went down first (#324)', () => {
    expect(['tdc.up', 'tdc.down', 'tdc.left', 'tdc.right'].map((action) => KEY_DEFAULTS[action])).toEqual(['Shift+ArrowUp', 'Shift+ArrowDown', 'Shift+ArrowLeft', 'Shift+ArrowRight'])
    expect(KEY_DEFAULTS['tdc.designate']).toBe('None') // Enter acquires
    const k = keyboard()
    const reads = () => [k.held('tdc.up'), k.held('look.up')]
    k.down('ArrowUp', false)
    expect(reads()).toEqual([false, true]) // the arrow alone looks
    k.down('ShiftLeft', true)
    expect(reads()).toEqual([true, false]) // Shift pressed on a held arrow: the cursor, and the head still
    k.up('ShiftLeft')
    expect(reads()).toEqual([false, true]) // Shift let go: the head again
    k.up('ArrowUp')
    expect(reads()).toEqual([false, false])
    k.down('ShiftRight', true)
    k.down('ArrowLeft', true)
    expect([k.held('tdc.left'), k.held('look.left')]).toEqual([true, false]) // Shift first
    k.up('ArrowLeft')
    expect([k.held('tdc.left'), k.held('look.left')]).toEqual([false, false])
  })

  it('reads a held zoom only on its chord: = held for the radar never sweeps the zoom on Shift+= (#329)', () => {
    const k = keyboard()
    k.down('Equal', false)
    expect([k.held('range.down'), k.held('zoom.in')]).toEqual([true, false])
    k.down('ShiftLeft', true)
    expect([k.held('range.down'), k.held('zoom.in')]).toEqual([false, true])
    const zooming = new Function('KEYS', `const cfg={ view:"cockpit", keys:{} }, keys=new Set(), radio_held=new Set(), chord_first=new Set();
      ${[lift('key_of'), lift('held'), lift('chord_down'), lift('chord_up'), lift('radar_ranging'), lift('zooming')].join('\n')}
      return (view,down,shift)=>{ cfg.view=view; keys.clear(); if(shift) chord_down("ShiftLeft",true); for(const code of down) chord_down(code,shift); return [zooming(1),zooming(-1)]; };`)(KEY_DEFAULTS) as (view: string, down: string[], shift: boolean) => boolean[]
    for (const view of ['cockpit', 'hud']) {
      expect(zooming(view, ['Equal'], false), view).toEqual([false, false]) // the radar's step, once a press
      expect(zooming(view, ['Equal'], true), view).toEqual([true, false])
      expect(zooming(view, ['Minus'], true), view).toEqual([false, true])
    }
    for (const view of ['chase', 'flypast', 'weapon', 'ddi', 'map']) {
      expect(zooming(view, ['Equal'], false), view).toEqual([true, false]) // as the plain keys swept before
      expect(zooming(view, ['Minus'], false), view).toEqual([false, true])
      expect(zooming(view, ['Equal'], true), view).toEqual([true, false])
    }
  })

  // press runs the keydown lines for the zoom, range and radar keys with ch the chord pressed, recording zoom_step.
  type Pressed = { RADAR: Radar; sa: { scale: number }; zoomed: string[]; modes: number; mapped: number[]; press(ch: string): void }
  const presser = (view: string, options: { playback?: boolean; ag?: boolean; taken?: boolean } = {}) =>
    new Function('Radar', 'RADAR_SCALES', 'RADAR_BARS', 'KEYS', 'options', `const THREE={MathUtils:{clamp:(v,a,b)=>Math.min(Math.max(v,a),b)}};
      const cfg={ view:${JSON.stringify(view)}, keys:{} }, playback=!!options.playback, RADAR=new Radar(), sa_state={ scale:20 }, zoomed=[], mapped=[];
      let ddi_dirty=false, modes=0; const surfaced=()=>!!options.ag, map_press=(pb)=>{ mapped.push(pb); return true; }, zoom_step=(d,s)=>zoomed.push(d+" "+s), mode_press=()=>modes++;
      ${[lift('key_of'), lift('rdr_range'), lift('rdr_press'), lift('radar_ranging'), lift('range_step')].join('\n')}
      return { RADAR, sa:sa_state, zoomed, mapped, get modes(){ return modes; }, press:(ch)=>{ const source="key", taken=!!options.taken;
        ${keydown(/\t\tif\(ch===key_of\("radar\.mode"\)\)[^\n]*\n\t\tif\(ch===key_of\("radar\.bars"\)[^\n]*/)}
        ${keydown(/\t\tif\(ch===key_of\("zoom\.in"\)[^\n]*\n\t\tif\(ch===key_of\("zoom\.out"\)[^\n]*\n\t\tif\(!taken&&\(ch===key_of\("range\.up"\)[^\n]*\n[^\n]*/)}
      } };`)(Radar, SCALES, BARS, KEY_DEFAULTS, options) as Pressed

  it('steps the radar range in the cockpit and HUD views, longer on − and shorter on =, the SA page following, to the scales\' ends (#329)', () => {
    for (const view of ['cockpit', 'hud']) {
      const r = presser(view)
      expect(r.RADAR.scale).toBe(40)
      r.press('Minus')
      expect([r.RADAR.scale, r.sa.scale], view).toEqual([80, 80])
      r.press('Equal')
      r.press('Equal')
      expect([r.RADAR.scale, r.sa.scale], view).toEqual([20, 20])
      for (let i = 0; i < 4; i++) r.press('Equal')
      expect([r.RADAR.scale, r.sa.scale], view).toEqual([5, 5])
      for (let i = 0; i < 7; i++) r.press('Minus')
      expect([r.RADAR.scale, r.sa.scale], view).toEqual([160, 160])
      expect(r.zoomed, view).toEqual([]) // never the zoom
      r.press('Shift+Equal')
      r.press('Shift+Minus')
      expect(r.zoomed, view).toEqual(['1 key', '-1 key']) // Shift zooms
      expect(r.RADAR.scale, view).toBe(160)
      const pod = presser(view, { taken: true }) // the cockpit's own had the key
      for (const key of ['Minus', 'Equal']) pod.press(key)
      expect([pod.RADAR.scale, pod.zoomed], view).toEqual([40, []])
    }
  })

  it("steps the air-to-ground picture's range in A/G, as the format's arrows do, leaving the SA page", () => {
    const r = presser('cockpit', { ag: true })
    r.press('Minus')
    r.press('Equal')
    expect([r.mapped, r.RADAR.scale, r.sa.scale]).toEqual([[4, 3], 40, 20])
  })

  it('does what the zoom keys do everywhere else, and in a replay leaves the radar to the recording (#329)', () => {
    for (const [view, options] of [['ddi', {}], ['flypast', {}], ['weapon', {}], ['chase', {}], ['map', {}]] as const) {
      const range = presser(view, options), zoom = presser(view, options)
      for (const ch of ['Minus', 'Equal']) range.press(ch)
      for (const ch of ['Shift+Minus', 'Shift+Equal']) zoom.press(ch)
      expect(range.zoomed, view).toEqual(zoom.zoomed)
      expect(range.zoomed, view).toEqual(view === 'chase' ? [] : ['-1 key', '1 key']) // chase dollies on the held keys
      expect(range.RADAR.scale, view).toBe(40)
    }
    const replay = presser('cockpit', { playback: true })
    replay.press('Minus')
    expect([replay.RADAR.scale, replay.zoomed]).toEqual([40, []])
  })

  it('keeps Tab from the browser while flying, however it is bound, and leaves it be on the loading page and in a replay', () => {
    const tab = keydown(/if\(e\.key==="Tab"[^\n]*?;/)
    const kept = (running: boolean, loading: boolean, playback: object | null, key = 'Tab') => {
      let prevented = false
      new Function('e', 'running', 'loading', 'playback', tab)({ key, preventDefault: () => (prevented = true) }, running, loading, playback)
      return prevented
    }
    expect(kept(true, false, null)).toBe(true)
    expect([kept(true, true, null), kept(true, false, {}), kept(false, false, null), kept(true, false, null, 'a')]).toEqual([false, false, false, false])
  })

  it('steps the RWS/TWS and the bars on their own keys, as the attack format\'s pushbuttons 6 and 13 (#318, #330)', () => {
    expect([KEY_DEFAULTS['radar.mode'], KEY_DEFAULTS['radar.bars']]).toEqual(['Quote', 'KeyI'])
    expect(pretty(KEY_DEFAULTS['radar.mode'])).toBe("'")
    const r = presser('hud')
    r.press('Quote')
    expect(r.modes).toBe(1) // mode_press: radar-input.test.ts flies it
    r.press('KeyV')
    r.press('Shift+KeyV')
    expect(r.modes).toBe(1)
    expect(read('./engine.ts')).toContain(`"End","/","'"].includes(e.key)) e.preventDefault();`) // ' would open Firefox's quick find (links only)
    expect(r.RADAR.bars).toBe(2) // four
    r.press('KeyI')
    expect(r.RADAR.bars).toBe(3)
    r.press('KeyI')
    expect(r.RADAR.bars).toBe(0) // round to one
    expect(lift('mode_press')).toContain('else if(!surfaced()) rdr_press(6);') // in A/G the map's button 6 is its mode, not RWS/TWS
    const ag = presser('hud', { ag: true })
    ag.press('KeyI')
    expect([ag.mapped, ag.RADAR.bars]).toEqual([[], 2]) // and its 13 is EXP3, not the bars
    const settings = read('../components/SettingsDialog.tsx')
    const ids = rows(settings).map((row) => row.id)
    for (const id of ['radar.mode', 'radar.bars', 'range.up', 'range.down']) {
      expect(ids, id).toContain(id)
      expect(buttonIds(settings), id).toContain(id)
    }
    expect(ids.indexOf('radar.bars')).toBe(ids.indexOf('radar.mode') + 1)
    expect(ids.indexOf('range.down')).toBe(ids.indexOf('range.up') + 1)
  })
})
