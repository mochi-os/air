// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The flight log: every flight this player has recorded (match_list), with a
// career summary aggregated SERVER-side over all of them and a table of the
// flights a page at a time, newest first, "Load more" reaching back through
// every one (#57: recordings are kept forever). Raw mode/reason enums are
// mapped to labels before display.
import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { Plural, Trans, useLingui } from '@lingui/react/macro'
import {
  EmptyState,
  getErrorMessage,
  LoadMore,
  naturalCompare,
  shellSaveBlob,
  toast,
  useFormat,
  useLocale,
} from '@mochi/web'
import { Button } from '@mochi/web/components/ui/button'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@mochi/web/components/ui/select'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  TableSortHeader,
} from '@mochi/web/components/ui/table'
import {
  CircleAlert,
  Download,
  History,
  Play,
  ShieldAlert,
  Wrench,
} from 'lucide-react'
import { conceal } from '../game/acmi'
import { filename } from '../game/replay'
import { points, terms, type Term } from '../game/lso'
import {
  log,
  recording_load,
  type MatchRow,
  type MatchTotals,
} from '../game/net'
import { server_label } from '../game/servers'
import { clock } from '../lib/clock'
import { developing } from '../lib/developer'

// Replay is the in-memory recording the engine still holds for this session's
// flights - the fallback for a row whose upload has not landed yet.
export interface Replay {
  text: string
  session: string
  kind: string
}

// save writes the recording out. shellSaveBlob posts the blob to the parent
// shell inside the sandboxed iframe (where an anchor download is silently
// dropped) and falls back to a direct anchor outside it.
async function save(
  replay: Replay,
  started: number,
  timezone: string,
  done: (ok: boolean) => void
) {
  const name = filename(started, timezone)
  // The player's copy leaves out the bot's hand; a developer's keeps it.
  const text = developing() ? replay.text : conceal(replay.text)
  done(await shellSaveBlob(new Blob([text], { type: 'text/plain' }), name))
}

// The columns worth ordering by: when the flight was, how long it ran, and how
// it went. The rest are labels the filters above the table already narrow.
type SortKey = 'started' | 'duration' | 'kills' | 'deaths'
type Sort = { key: SortKey; direction: 'asc' | 'desc' }

// The sorting headers of this table. Shape and aria live in the shared
// TableSortHeader; what stays here is the flight log's own rule for where a
// column starts: a new column opens on the order that reads as "most
// interesting first" - newest flight, longest flight, most kills. Clicking the
// column already in force is what flips it.
function SortHead({
  column,
  sort,
  onSort,
  right,
  children,
}: {
  column: SortKey
  sort: Sort
  onSort: (sort: Sort) => void
  right?: boolean
  children: ReactNode
}) {
  const active = sort.key === column
  return (
    <TableSortHeader
      active={active}
      direction={sort.direction}
      align={right ? 'end' : 'start'}
      onToggle={() =>
        onSort(
          active
            ? {
                key: column,
                direction: sort.direction === 'asc' ? 'desc' : 'asc',
              }
            : { key: column, direction: 'desc' }
        )
      }
    >
      {children}
    </TableSortHeader>
  )
}

export function MatchLog({
  recording,
  onReplay,
}: {
  recording?: () => Replay | null
  onReplay?: (text: string) => void // watch a flight's recording flown back
}) {
  const { t } = useLingui()
  // Rendering the buffered flight costs 25-75 ms for a 5-20 minute sortie, and
  // the accessor rebuilds the whole ACMI string every call. The log only needs
  // it twice - to decide whether a row carries a Recording button, and to hand
  // over the text when one is pressed - so it is read once per mount rather
  // than on every filter, sort and hover.
  const replay = useMemo(() => recording?.() ?? null, [recording])
  // A row's recording: the stored copy, which exists for every flight, or the
  // in-memory buffer for a flight whose upload has not landed yet.
  const recorded = async (m: MatchRow): Promise<string | null> =>
    (m.recording ? await recording_load(m.recording) : null) ??
    (replay && replay.session === m.session ? replay.text : null)
  const { formatDateTime, formatNumber } = useFormat()
  const { locale } = useLocale()
  const [matches, setMatches] = useState<MatchRow[] | null>(null)
  const [more, setMore] = useState(false) // older flights remain on the server
  const [loading, setLoading] = useState(false) // the next page is on its way
  const [totals, setTotals] = useState<MatchTotals | null>(null)
  const [failure, setFailure] = useState<unknown>(null)
  const [mode, setMode] = useState('all')
  const [world, setWorld] = useState('all')
  const [sort, setSort] = useState<Sort>({ key: 'started', direction: 'desc' })

  useEffect(() => {
    let live = true
    log()
      .then((result) => {
        if (!live) return
        setMatches(result.matches)
        setMore(result.more)
        setTotals(result.totals)
      })
      .catch((problem: unknown) => {
        if (live) setFailure(problem ?? new Error())
      })
    return () => {
      live = false
    }
  }, [])

  // older reads the page after the oldest flight loaded, the last row the
  // server sent (the table's own sort is applied to a copy).
  const older = () => {
    const last = matches?.[matches.length - 1]
    if (!last || loading) return
    setLoading(true)
    log(last)
      .then((result) => {
        setMatches((rows) => [...(rows ?? []), ...result.matches])
        setMore(result.more)
      })
      .catch((problem: unknown) =>
        toast.error(getErrorMessage(problem, t`Could not load your flights`))
      )
      .finally(() => setLoading(false))
  }

  // A value this build has no label for - a mode or an end reason a newer
  // client or world server added - reads as a translated generic word, never
  // as it came off the wire.
  const modeLabel = (mode: string): string => {
    const labels: Record<string, string> = {
      furball: t({ message: 'Open', context: 'match mode' }), // the lobby's name for the free-for-all, which the wire still calls furball
      joust: t`Joust`,
      teams: t`Teams`,
      free: t`Free flight`,
    }
    return labels[mode] ?? t({ message: 'Other', context: 'match mode' })
  }
  const reasonLabel = (reason: string): string => {
    const labels: Record<string, string> = {
      left: t`Left`,
      gone: t`Disconnected`,
      silent: t`No response`, // the server heard nothing from the game for too long
      finished: t`Finished`,
      flown: t`Flown`,
      victory: t`Victory`,
      killed: t`Killed`,
      traded: t`Mutual kill`, // a joust where each jet was downed, the second by what the first left flying
      flying: t`Unfinished`, // saved while flying and never finished: the tab froze, crashed or closed (#16)
      // The world server's own ends of a session.
      withdrawn: t({ message: 'Withdrawn', context: 'match end' }), // its creator took the match down
      idle: t`Timed out`, // it stood empty too long
      shutdown: t`Server shut down`,
      fault: t`Server error`,
    }
    return labels[reason] ?? t({ message: 'Ended', context: 'match end' })
  }
  // The LSO's grades and the wire, the same words the HUD banner shows at the
  // trap (GameCanvas's catalogue), so the log and the glass agree.
  const gradeLabel = (grade: string): string => {
    const labels: Record<string, string> = {
      OK: t({ message: 'OK', context: 'landing grade' }),
      FAIR: t`Fair`,
      'NO-GRADE': t`No grade`,
      CUT: t`Cut`,
      BOLTER: t`Bolter`,
      'WAVE OFF': t`Wave off`,
    }
    return labels[grade] ?? grade
  }
  // The perfect pass is OK underlined, as the LSO writes it; the write-up's
  // underlined deviations (_LUL_) are underlined the same way.
  const gradeText = (grade: string): ReactNode =>
    grade === 'PERFECT' ? (
      <span className='underline underline-offset-2'>{gradeLabel('OK')}</span>
    ) : (
      gradeLabel(grade)
    )
  // What each of the write-up's abbreviations says, at the size the LSO wrote
  // it: a little in parentheses, plain, or a lot underlined.
  const termLabel = (term: Term): string => {
    const deviations: Record<string, [string, string, string]> = {
      H: [
        t({ message: 'A little high', context: 'landing deviation' }),
        t({ message: 'High', context: 'landing deviation' }),
        t({ message: 'Very high', context: 'landing deviation' }),
      ],
      LO: [
        t({ message: 'A little low', context: 'landing deviation' }),
        t({ message: 'Low', context: 'landing deviation' }),
        t({ message: 'Very low', context: 'landing deviation' }),
      ],
      LUL: [
        t({ message: 'Lined up a little left', context: 'landing deviation' }),
        t({ message: 'Lined up left', context: 'landing deviation' }),
        t({ message: 'Lined up well left', context: 'landing deviation' }),
      ],
      LUR: [
        t({ message: 'Lined up a little right', context: 'landing deviation' }),
        t({ message: 'Lined up right', context: 'landing deviation' }),
        t({ message: 'Lined up well right', context: 'landing deviation' }),
      ],
      S: [
        t({ message: 'Settled a little', context: 'landing deviation' }),
        t({ message: 'Settled', context: 'landing deviation' }),
        t({ message: 'Settled a lot', context: 'landing deviation' }),
      ],
      SLO: [
        t({ message: 'A little slow', context: 'landing deviation' }),
        t({ message: 'Slow', context: 'landing deviation' }),
        t({ message: 'Very slow', context: 'landing deviation' }),
      ],
      F: [
        t({ message: 'A little fast', context: 'landing deviation' }),
        t({ message: 'Fast', context: 'landing deviation' }),
        t({ message: 'Very fast', context: 'landing deviation' }),
      ],
    }
    const others: Record<string, string> = {
      X: t({ message: 'At the start', context: 'landing segment' }),
      IM: t({ message: 'In the middle', context: 'landing segment' }),
      IC: t({ message: 'In close', context: 'landing segment' }),
      AR: t({ message: 'At the ramp', context: 'landing segment' }),
      IW: t({ message: 'In the wires', context: 'landing segment' }),
      OWO: t({ message: 'Own wave-off', context: 'landing' }),
      WOFD: t({ message: 'Waved off for a foul deck', context: 'landing' }),
    }
    const sized = deviations[term.code]
    if (sized)
      return sized[term.size === 'little' ? 0 : term.size === 'plain' ? 1 : 2]
    return others[term.code] ?? term.code
  }
  // The write-up verbatim, each abbreviation explained on hover, and the
  // deviations written a lot underlined as the LSO underlines them.
  const shorthand = (text: string): ReactNode =>
    terms(text).map((part, i) =>
      typeof part === 'string' ? (
        part
      ) : (
        <abbr
          key={i}
          title={termLabel(part)}
          className={
            part.size === 'lot'
              ? 'cursor-help underline underline-offset-2'
              : 'cursor-help no-underline'
          }
        >
          {part.size === 'little' ? '(' + part.code + ')' : part.code}
        </abbr>
      )
    )
  // What the pilot did to the ships and to the aircraft parked on the airfield,
  // each kind counted by itself and named only where there is one: over a flight,
  // and over all of them.
  const struck = (
    counts: Pick<
      MatchRow,
      'disabled' | 'carriers' | 'destroyers' | 'hits' | 'parked'
    >
  ): string[] => {
    const kinds: [string, number][] = [
      [
        t({ message: 'Carriers out of action', context: 'warships' }),
        counts.disabled,
      ],
      [t({ message: 'Carriers sunk', context: 'warships' }), counts.carriers],
      [
        t({ message: 'Destroyers sunk', context: 'warships' }),
        counts.destroyers,
      ],
      [t({ message: 'Hits on ships', context: 'warships' }), counts.hits],
      [t`Parked aircraft destroyed`, counts.parked],
    ]
    return kinds
      .filter(([, count]) => count > 0)
      .map(([name, count]) => `${name}: ${formatNumber(count)}`)
  }
  const worth = (value: number): string =>
    formatNumber(value, Number.isInteger(value) ? 0 : 1)
  const wireLabel = (wire: number): string => {
    const labels: Record<number, string> = {
      1: t`1 wire`,
      2: t`2 wire`,
      3: t`3 wire`,
    }
    return labels[wire] ?? String(wire)
  }

  // A failed load is an error, never the empty state: the empty state says
  // "you have no flights", which for a 401 or a down server is a lie about
  // the player's whole logbook.
  if (failure !== null) {
    const title = t`Could not load your flights`
    const detail = getErrorMessage(failure, title)
    return (
      <EmptyState
        icon={CircleAlert}
        title={title}
        description={detail === title ? undefined : detail}
      />
    )
  }

  // A skeleton shaped like the table that is coming, not a spinner and not
  // nothing: returning null left the page as a Back button and a heading over
  // empty space, which reads as "you have no flights" — the exact thing the
  // real empty state below says properly.
  if (matches === null)
    return (
      <div className='space-y-4' aria-busy='true'>
        <div className='flex flex-wrap gap-x-4 gap-y-1'>
          {[64, 72, 52, 60, 44].map((w, i) => (
            <div
              key={i}
              className='bg-muted h-4 animate-pulse rounded'
              style={{ width: w }}
            />
          ))}
        </div>
        <div className='space-y-2'>
          {Array.from({ length: 6 }, (_, i) => (
            <div
              key={i}
              className='bg-muted h-8 animate-pulse rounded'
              style={{ animationDelay: `${i * 60}ms` }}
            />
          ))}
        </div>
      </div>
    )

  if (matches.length === 0) {
    return (
      <EmptyState
        icon={History}
        title={t`No flights yet`}
        description={t`Your flights appear here once you've flown one.`}
      />
    )
  }

  // Career totals are the server's aggregate over every flight (the rows on
  // screen are only the fifty most recent), cheated and developer-mode flights
  // included - a logbook, not a leaderboard.
  const flights = totals?.flights ?? matches.length
  const kills = totals?.kills ?? 0
  const deaths = totals?.deaths ?? 0
  const seconds = totals?.seconds ?? 0
  const ratio = deaths ? kills / deaths : kills
  // The carrier passes over every flight: the grade average over those that
  // score (points in tenths), and the boarding rate, traps out of the passes
  // that count
  const passes = totals?.passes ?? 0
  const scored = totals?.scored ?? 0
  const average = scored ? (totals?.points ?? 0) / 10 / scored : 0
  const boarding = passes ? (totals?.traps ?? 0) / passes : 0
  // The pickers offer only what the rows actually contain: a menu of every mode
  // the game has would mostly filter to nothing.
  // Sorted on what the MENU shows, not the raw key: modeLabel is translated, so
  // sorting the enum ordered every non-English menu by an invisible English word.
  const modes = Array.from(new Set(matches.map((m) => m.mode))).sort((a, b) =>
    naturalCompare(modeLabel(a), modeLabel(b))
  )
  const worlds = Array.from(
    new Set(matches.map((m) => server_label(m.world, m.title)))
  ).sort(naturalCompare)
  const filtered = matches.filter(
    (m) =>
      (mode === 'all' || m.mode === mode) &&
      (world === 'all' || server_label(m.world, m.title) === world)
  )
  const rank = (m: MatchRow): number => {
    switch (sort.key) {
      // A row with no end stamp has no duration to compare; -1 keeps it below
      // every real one instead of sorting as a zero-second flight.
      case 'duration':
        return m.ended > m.started ? m.ended - m.started : -1
      case 'kills':
        return m.kills
      case 'deaths':
        return m.deaths
      default:
        return m.started
    }
  }
  // Copied first: sort() works in place, and matches is the state array.
  const ordered = [...filtered].sort(
    (a, b) => (rank(a) - rank(b)) * (sort.direction === 'asc' ? 1 : -1)
  )
  const filtering = mode !== 'all' || world !== 'all'
  const clear = () => {
    setMode('all')
    setWorld('all')
  }

  return (
    <div className='space-y-4'>
      <div className='text-muted-foreground flex flex-wrap gap-x-4 gap-y-1 text-sm'>
        <span>
          <Trans>Flights</Trans>: {formatNumber(flights)}
        </span>
        <span>
          <Trans>Time</Trans>: {clock(seconds)}
        </span>
        <span>
          <Trans>Kills</Trans>: {formatNumber(kills)}
        </span>
        <span>
          <Trans>Deaths</Trans>: {formatNumber(deaths)}
        </span>
        <span>
          <Trans>K/D</Trans>: {formatNumber(ratio, 2)}
        </span>
        {scored ? (
          <span>
            <Trans context='carrier landings'>Grade average</Trans>:{' '}
            {formatNumber(average, 2)}
          </span>
        ) : null}
        {passes ? (
          <span>
            <Trans context='carrier landings'>Boarding rate</Trans>:{' '}
            {formatNumber(boarding * 100, 0)}%
          </span>
        ) : null}
        {totals
          ? struck(totals).map((line) => <span key={line}>{line}</span>)
          : null}
      </div>

      {/* Only worth showing once there is something to narrow: one server and
          one mode make both pickers a menu of a single choice. */}
      {(modes.length > 1 || worlds.length > 1) && (
        <div className='flex flex-wrap items-center gap-2'>
          {modes.length > 1 && (
            <Select value={mode} onValueChange={setMode}>
              <SelectTrigger size='sm' className='w-40' aria-label={t`Mode`}>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value='all'>
                  <Trans>All modes</Trans>
                </SelectItem>
                {modes.map((m) => (
                  <SelectItem key={m} value={m}>
                    {modeLabel(m)}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          )}
          {worlds.length > 1 && (
            <Select value={world} onValueChange={setWorld}>
              <SelectTrigger size='sm' className='w-56' aria-label={t`Server`}>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value='all'>
                  <Trans>All servers</Trans>
                </SelectItem>
                {worlds.map((w) => (
                  <SelectItem key={w} value={w}>
                    {w}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          )}
          {filtering && (
            <>
              <Button
                type='button'
                variant='ghost'
                size='sm'
                className='text-muted-foreground'
                onClick={clear}
              >
                <Trans>Clear</Trans>
              </Button>
              {/* The career line above counts every flight ever, so a filtered
                  table needs its own count or the two read as a contradiction. */}
              <span className='text-muted-foreground text-xs'>
                <Plural
                  value={ordered.length}
                  one={`# of ${formatNumber(matches.length)} flight`}
                  other={`# of ${formatNumber(matches.length)} flights`}
                />
              </span>
            </>
          )}
        </div>
      )}

      <Table>
        <TableHeader>
          <TableRow>
            <SortHead column='started' sort={sort} onSort={setSort}>
              <Trans>Date</Trans>
            </SortHead>
            <SortHead column='duration' sort={sort} onSort={setSort} right>
              <Trans>Duration</Trans>
            </SortHead>
            <TableHead>
              <Trans>Server</Trans>
            </TableHead>
            <TableHead>
              <Trans>Mode</Trans>
            </TableHead>
            <TableHead className='text-right'>
              <Trans>Players</Trans>
            </TableHead>
            <SortHead column='kills' sort={sort} onSort={setSort} right>
              <Trans>Kills</Trans>
            </SortHead>
            <SortHead column='deaths' sort={sort} onSort={setSort} right>
              <Trans>Deaths</Trans>
            </SortHead>
            <TableHead>
              <Trans>Result</Trans>
            </TableHead>
            {/* Remarks on the flight - whether cheats were on, and the last
                pass as the LSO wrote it up - in the sense of notes on a
                record, which some languages word apart from people's comments
                on a post. */}
            <TableHead>
              <Trans context='flight log'>Comments</Trans>
            </TableHead>
            <TableHead />
          </TableRow>
        </TableHeader>
        <TableBody>
          {ordered.length === 0 && (
            <TableRow>
              {/* Inside the table, not above it: the headers stay put so it
                  reads as this table with nothing in it, not as a page that
                  has lost its flights. */}
              <TableCell
                colSpan={10}
                className='text-muted-foreground py-8 text-center text-sm'
              >
                <Trans>No flight matches these filters.</Trans>{' '}
                <button
                  type='button'
                  className='text-primary hover:underline'
                  onClick={clear}
                >
                  <Trans>Clear</Trans>
                </button>
              </TableCell>
            </TableRow>
          )}
          {ordered.map((m) => (
            // session and start together: one session can leave more than one
            // row, and an index key hands the wrong row's download button to
            // the wrong flight the moment the table is sorted.
            <TableRow key={`${m.session}-${m.started}`} className='group'>
              <TableCell>{formatDateTime(new Date(m.started))}</TableCell>
              {/* started/ended are epoch milliseconds, stamped by the client
                  and summed server-side for the career total above — so the
                  row reads on the same clock as the summary. */}
              <TableCell className='text-right tabular-nums'>
                {m.ended > m.started
                  ? clock((m.ended - m.started) / 1000)
                  : '—'}
              </TableCell>
              <TableCell>{server_label(m.world, m.title)}</TableCell>
              <TableCell>{modeLabel(m.mode)}</TableCell>
              {/* tabular-nums like the Duration column beside them: without it
                  a 1 and a 0 are different widths and the column edge wobbles. */}
              <TableCell className='text-right tabular-nums'>
                {formatNumber(Number(m.players) || 0)}
              </TableCell>
              <TableCell className='text-right tabular-nums'>
                {formatNumber(m.kills)}
              </TableCell>
              <TableCell className='text-right tabular-nums'>
                {formatNumber(m.deaths)}
              </TableCell>
              <TableCell>{reasonLabel(m.reason)}</TableCell>
              {/* The cheat and developer marks first, where they always sit,
                  then what was done to the ships and the parked aircraft, then the last pass as the LSO wrote it up: the grade, its points and the wire
                  translated, the shorthand verbatim - it is the same in every
                  language, like the radio calls - with each abbreviation
                  explained on hover, in the reader's language. The grade and wire hold
                  together; the write-up wraps (the table's cells otherwise
                  never do), so a long one does not push the row's buttons off
                  the side. */}
              <TableCell className='min-w-40 whitespace-normal'>
                {m.cheated ? (
                  <span
                    role='img'
                    aria-label={t`Cheats`}
                    title={t`Cheats`}
                    className='text-muted-foreground me-2 inline-block align-text-bottom'
                  >
                    <ShieldAlert className='size-4' />
                  </span>
                ) : null}
                {/* Flown with Development features on, whose scripted approaches and
                    console probes a row cannot tell from honest flying. */}
                {m.developer ? (
                  <span
                    role='img'
                    aria-label={t`Development features`}
                    title={t`Development features`}
                    className='text-muted-foreground me-2 inline-block align-text-bottom'
                  >
                    <Wrench className='size-4' />
                  </span>
                ) : null}
                {struck(m).map((line) => (
                  <span key={line} className='me-3 whitespace-nowrap'>
                    {line}
                  </span>
                ))}
                {m.grade ? (
                  <>
                    <span className='whitespace-nowrap'>
                      {gradeText(m.grade)}
                      {(() => {
                        const value = points(m.grade, m.remarks)
                        return value === null ? '' : ' (' + worth(value) + ')'
                      })()}
                      {m.wire ? ', ' + wireLabel(m.wire) : ''}
                    </span>
                    {m.remarks ? (
                      <span className='text-muted-foreground'>
                        {' '}
                        · {shorthand(m.remarks)}
                      </span>
                    ) : null}
                  </>
                ) : null}
              </TableCell>
              <TableCell className='text-right whitespace-nowrap'>
                {onReplay &&
                (m.recording || (replay && replay.session === m.session)) ? (
                  <Button
                    type='button'
                    variant='outline'
                    size='sm'
                    // An icon alone, like Download: the label is for a screen
                    // reader and the tooltip. Its own context, so this sense
                    // never meets a Play that starts a game.
                    aria-label={t({ message: 'Play', context: 'recording' })}
                    title={t({ message: 'Play', context: 'recording' })}
                    // Revealed with the download button beside it.
                    className='mr-1 opacity-0 transition-opacity group-hover:opacity-100 focus-visible:opacity-100 pointer-coarse:opacity-100'
                    onClick={() =>
                      void (async () => {
                        const text = await recorded(m)
                        if (!text) {
                          toast.error(t`Could not play the recording`)
                          return
                        }
                        onReplay(text)
                      })()
                    }
                  >
                    <Play className='size-4' />
                  </Button>
                ) : null}
                {m.recording || (replay && replay.session === m.session) ? (
                  <Button
                    type='button'
                    variant='outline'
                    size='sm'
                    aria-label={t`Download`}
                    title={t`Download`}
                    // Revealed on hover (and kept for keyboard focus, which
                    // hover alone would strand): a button on every row competes
                    // with the flight data for attention. A coarse pointer has
                    // no hover at all, so there it stays visible — otherwise a
                    // tablet could see recordings it had no way to save.
                    className='opacity-0 transition-opacity group-hover:opacity-100 focus-visible:opacity-100 pointer-coarse:opacity-100'
                    onClick={() =>
                      void (async () => {
                        const text = await recorded(m)
                        if (!text) {
                          toast.error(t`Could not save the recording`)
                          return
                        }
                        save(
                          { text, session: m.session, kind: m.mode },
                          m.started,
                          locale.timezone,
                          (ok) =>
                            ok
                              ? toast.success(t`Recording saved`)
                              : toast.error(t`Could not save the recording`)
                        )
                      })()
                    }
                  >
                    <Download className='size-4' />
                  </Button>
                ) : null}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <LoadMore
        hasMore={more}
        isLoading={loading}
        onLoadMore={older}
        totalShown={matches.length}
        total={flights}
      />
    </div>
  )
}
