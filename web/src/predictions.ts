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

export function days(sailings: Sailing[]): string[] {
  return [...new Set(sailings.map((s) => localDate(s.departs)))].sort()
}

export function onRoute(sailing: Sailing, port: Port, direction: Direction): boolean {
  return direction === 'To Brodick'
    ? sailing.origin === port && sailing.destination === 'Brodick'
    : sailing.origin === 'Brodick' && sailing.destination === port
}

export function outlook(chance: number): Outlook {
  if (chance >= 0.9) return 'likely'
  if (chance >= 0.7) return 'hopeful'
  if (chance >= 0.5) return 'possible'
  if (chance >= 0.4) return 'doubtful'
  return 'unlikely'
}

/**
 * Whether a sailing could still go either way: predictions like it end up anywhere from unlikely to fairly likely by the day.
 * One that's already hopeful keeps its own label, as most of those hold.
 */
export function eitherWay({ chance_of_sailing: chance, usually_ends_up: range }: Pick<Sailing, 'chance_of_sailing' | 'usually_ends_up'>): boolean {
  return chance !== null && chance < 0.7 && !!range && range[0] < 0.4 && range[1] > 0.6
}

export type Confidence = 'high' | 'medium' | 'low'

/**
 * How much to trust that a prediction will hold until the day, from how wide a range predictions like it end up in. This is about
 * the prediction moving, not whether the ferry sails. Null when there's no range, as on the day itself.
 */
export function confidence(sailing: Pick<Sailing, 'chance_of_sailing' | 'usually_ends_up'>): Confidence | null {
  const range = sailing.usually_ends_up
  if (sailing.chance_of_sailing === null || !range) return null
  const points = Math.round((range[1] - range[0]) * 100)
  if (points >= 50 || eitherWay(sailing)) return 'low'
  return points <= 20 ? 'high' : 'medium'
}
