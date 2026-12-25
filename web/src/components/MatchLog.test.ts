// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

const read = (relative: string) =>
  readFileSync(fileURLToPath(new URL(relative, import.meta.url)), 'utf8')
const source = read('./MatchLog.tsx')

// One of the log's label functions, from its declaration to its closing brace.
function labeller(name: string): string {
  const found = new RegExp(
    `const ${name} = \\(\\w+: string\\): string => \\{[\\s\\S]*?\\n  \\}\\n`
  ).exec(source)
  expect(found, `${name} in MatchLog.tsx`).toBeTruthy()
  return found![0]
}

describe('the flight log labels', () => {
  // world/server: session_close(s, ...) in tick.go and session.go, broadcast
  // as the end message's reason and recorded by the engine unchanged.
  it('labels every end reason the world server sends', () => {
    const reasons = labeller('reasonLabel')
    for (const reason of ['finished', 'withdrawn', 'idle', 'shutdown', 'fault'])
      expect(reasons, `no label for ${reason}`).toMatch(
        new RegExp(`\\n\\s*${reason}: t[\`(]`)
      )
  })

  it('never shows a raw mode or end reason: an unknown one reads as a translated word', () => {
    for (const name of ['modeLabel', 'reasonLabel']) {
      const body = labeller(name)
      const fallback = /return labels\[\w+\] \?\? ([^\n]*)\n/.exec(body)
      expect(fallback, `${name}'s fallback`).toBeTruthy()
      expect(fallback![1], `${name} falls back to the raw value`).toMatch(
        /^t\(\{ message: '[^']+', context: '[^']+' \}\)$/
      )
    }
  })

  // Read off the English catalogue, which the build extracts from both
  // components (CI fails a catalogue left behind them): each message, its
  // context and the files that show it. One entry both name is one message,
  // translated once, in the one sense.
  it('names the free-for-all Open, in the sense the lobby gives it', () => {
    const catalogue = read('../locales/en/messages.po')
      .split(/\n\n+/)
      .map((entry) => ({
        files: [...entry.matchAll(/^#: (.+)$/gm)].flatMap((m) => m[1].split(' ')),
        context: /^msgctxt "(.*)"$/m.exec(entry)?.[1],
        message: /^msgid "(.*)"$/m.exec(entry)?.[1],
      }))
    const shown = (file: string, message: string) =>
      catalogue.filter((e) => e.message === message && e.files.includes(`src/components/${file}`))
    const open = shown('MatchLog.tsx', 'Open')
    expect(open, "the log's Open").toHaveLength(1)
    expect(open[0].context, 'a sense of its own').toBeTruthy()
    expect(shown('Multiplayer.tsx', 'Open')).toEqual(open) // the lobby's
    expect(shown('MatchLog.tsx', 'Furball')).toEqual([])
  })

  it('marks a flight with Development features on as it marks a cheated one', () => {
    expect(source).toMatch(
      /\{m\.developer \? \(\s*<span\s+role='img'\s+aria-label=\{t`Development features`\}\s+title=\{t`Development features`\}/
    )
  })
})

// The log shows the LSO's write-up verbatim and explains each of its
// abbreviations on hover, in the reader's language, at the size the LSO
// wrote it (lso.ts terms reads it back).
describe("the LSO's write-up", () => {
  const label = /const termLabel = \(term: Term\): string => \{[\s\S]*?\n {2}\}\n/.exec(source)?.[0] ?? ''
  const phrase = (context: string) => `t\\(\\{ message: '[^']+', context: '${context}' \\}\\)`

  it('explains every abbreviation the LSO writes', () => {
    expect(label, 'termLabel in MatchLog.tsx').not.toBe('')
    for (const code of ['H', 'LO', 'LUL', 'LUR', 'S', 'SLO', 'F'])
      expect(label, `${code}, a little, plain and a lot`).toMatch(
        new RegExp(`\\n\\s*${code}: \\[\\s*${phrase('landing deviation')},\\s*${phrase('landing deviation')},\\s*${phrase('landing deviation')},\\s*\\]`)
      )
    for (const code of ['X', 'IM', 'IC', 'AR', 'IW'])
      expect(label, code).toMatch(new RegExp(`\\n\\s*${code}: ${phrase('landing segment')},`))
    for (const code of ['OWO', 'WOFD'])
      expect(label, code).toMatch(new RegExp(`\\n\\s*${code}: ${phrase('landing')},`))
  })

  it('shows each abbreviation with its explanation as hover text', () => {
    expect(source).toMatch(/terms\(text\)\.map\(/)
    expect(source).toMatch(/<abbr\s+key=\{i\}\s+title=\{termLabel\(part\)\}/)
    expect(source).toContain('{shorthand(m.remarks)}')
  })
})
