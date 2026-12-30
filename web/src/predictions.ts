import type { Route } from './notice'

export type Sailing = {
  origin: string
  destination: string
  departs: string
  arrives: string
  rescheduled_departs: string | null
  status: string
  gust_knots: number | null
  chance_of_sailing: number | null
  /** The low and high chance that predictions like this one usually end up between by the day of sailing. Null on the day. */
  usually_ends_up?: [number, number] | null
  /** The title of the CalMac notice that cancelled it, if that's how we know. */
  cancelled_by?: string | null
  /** The title of the CalMac notice that added it or changed its time or port. */
  changed_by?: string | null
  /** The departure it was moved from, if the notice says. */
  moved_from?: string | null
  /** The port it would normally use, if the notice switched it to another. */
  usual_port?: Port | null
  /** The shuttle bus between its usual port and its new one that connects with it, if the notice gives a time. */
  bus?: string | null
}

export type Predictions = {
  generated_at: string
  sailings: Sailing[]
  routes?: Route[]
}

export type Port = 'Troon' | 'Ardrossan'
export type Direction = 'To Brodick' | 'From Brodick'
export type Outlook = 'likely' | 'hopeful' | 'possible' | 'doubtful' | 'unlikely'

export const SERVICE_STATUS = 'https://www.calmac.co.uk/service-status'
const LONDON = 'Europe/London'
const DAY_MS = 86_400_000
const time = new Intl.DateTimeFormat('en-GB', { timeZone: LONDON, hour: '2-digit', minute: '2-digit' })
const isoDate = new Intl.DateTimeFormat('en-CA', { timeZone: LONDON, year: 'numeric', month: '2-digit', day: '2-digit' })
const weekday = new Intl.DateTimeFormat('en-GB', { timeZone: 'UTC', weekday: 'short', day: 'numeric', month: 'short' })

export async function load(): Promise<Predictions> {
  const response = await fetch('predictions.json', { cache: 'no-cache' })
  if (!response.ok) {
    throw new Error(`predictions.json: ${response.status}`)
  }
  return response.json()
}

export function localTime(instant: string): string {
  return time.format(new Date(instant))
}

export function localDate(instant: string | number | Date): string {
  return isoDate.format(new Date(instant))
}

/** A UK date and time as 'YYYY-MM-DD HH:MM', which sorts in time order. */
export function localStamp(instant: string): string {
  return `${localDate(instant)} ${localTime(instant)}`
}

export function daysBetween(from: string, to: string): number {
  return Math.round((Date.parse(to) - Date.parse(from)) / DAY_MS)
}

export function dayLabel(date: string, today: string): string {
  const ahead = daysBetween(today, date)
  if (ahead === 0) return 'Today'
  if (ahead === 1) return 'Tomorrow'
  return weekday.format(new Date(date))
}

/** Every UK date from `today` to the last sailing, including any with no sailings, such as New Year's Day. */
export function days(sailings: Sailing[], today: string): string[] {
  const dates = [today, ...sailings.map((s) => localDate(s.departs))].sort()
  const first = dates[0]
  const count = daysBetween(first, dates[dates.length - 1]) + 1
  return Array.from({ length: count }, (_, i) => new Date(Date.parse(first) + i * DAY_MS).toISOString().slice(0, 10))
}

/** Whether a sailing belongs on a route's page. One switched to another port also stays on the page for its usual port. */
export function onRoute(sailing: Sailing, port: Port, direction: Direction): boolean {
  const toBrodick = sailing.destination === 'Brodick'
  return toBrodick === (direction === 'To Brodick') && (mainlandPort(sailing) === port || sailing.usual_port === port)
}

/** The end of the crossing that isn't Brodick. */
export function mainlandPort({ origin, destination }: Sailing): string {
  return destination === 'Brodick' ? origin : destination
}

/** What a CalMac notice changed about a sailing, for someone looking at one port's page. One that took no other's place is new. */
export function describeChange(sailing: Sailing, port: Port): string[] {
  const { departs, destination, moved_from, usual_port } = sailing
  if (usual_port && usual_port !== port) {
    return [`Diverted from ${usual_port}${moved_from ? `, originally ${localTime(moved_from)}` : ''}`]
  }
  const changes = []
  if (moved_from) changes.push(`${departs > moved_from ? 'Delayed' : 'Moved earlier'} from ${localTime(moved_from)}`)
  if (usual_port) changes.push(`${destination === 'Brodick' ? 'Leaves from' : 'Arrives at'} ${mainlandPort(sailing)}, not ${port}`)
  return changes.length ? changes : ['New sailing']
}

export function outlook(chance: number): Outlook {
  if (chance >= 0.9) return 'likely'
  if (chance >= 0.7) return 'hopeful'
  if (chance >= 0.5) return 'possible'
  if (chance >= 0.4) return 'doubtful'
  return 'unlikely'
}

export type Confidence = 'high' | 'medium' | 'low'

/**
 * How much to trust that a prediction will hold until the day, from how wide a range predictions like it end up in. This is about
 * the prediction moving, not whether the ferry sails. Null when there's no range, as on the day itself.
 */
export function confidence(sailing: Pick<Sailing, 'chance_of_sailing' | 'usually_ends_up'>): Confidence | null {
  const { chance_of_sailing: chance, usually_ends_up: range } = sailing
  if (chance === null || !range) return null
  const points = Math.round((range[1] - range[0]) * 100)
  // Below hopeful, a narrower range is still low confidence if it runs from unlikely to fairly likely.
  const eitherWay = chance < 0.7 && range[0] < 0.4 && range[1] > 0.6
  if (points >= 50 || eitherWay) return 'low'
  return points <= 20 ? 'high' : 'medium'
}
