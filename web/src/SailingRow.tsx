import { useState, type CSSProperties } from 'react'
import { ConfidenceLabel } from './ConfidenceKey'
import { FerryDrawing } from './Ferry'
import { LikelyRange } from './LikelyRange'
import { SERVICE_STATUS, confidence, eitherWay, localTime, outlook, type Sailing } from './predictions'

type Props = {
  sailing: Sailing
  now: number
  index: number
  disrupted: boolean
  /** Whether the visitor turned on Deep dive, which marks out how far each sailing's prediction could still move. */
  deepDive: boolean
}

export function SailingRow({ sailing, now, index, disrupted, deepDive }: Props) {
  // The range opens out from the ferry, so it waits for the ferry to finish sailing in.
  const [arrived, setArrived] = useState(() => matchMedia('(prefers-reduced-motion: reduce)').matches)
  const cancelled = sailing.status === 'CANCELLED'
  const passed = !cancelled && Date.parse(sailing.rescheduled_departs ?? sailing.departs) < now
  // On a disrupted day only CalMac can say what sails, including whether a past sailing really left.
  const paused = disrupted && !cancelled
  const departed = passed && !paused
  const chance = sailing.chance_of_sailing
  const open = eitherWay(sailing)
  const sureness = confidence(sailing)
  const state = cancelled ? 'cancelled' : departed ? 'departed' : paused ? 'paused' : chance === null ? 'unknown' : open ? 'open' : outlook(chance)
  const predicted = !cancelled && !departed && !paused && chance !== null
  const range = sailing.usually_ends_up

  return (
    <li className={`sailing ${state}${passed ? ' passed' : ''}${deepDive && arrived ? ' deep' : ''}`} style={{ '--index': index } as CSSProperties}>
      <div className="times">
        <span className="departs">{localTime(sailing.departs)}</span>
        <span className="arrives">arrives {localTime(sailing.arrives)}</span>
      </div>

      <div className="verdict">
        {cancelled && <span className="headline">Cancelled by CalMac</span>}
        {departed && <span className="headline">Departed</span>}
        {predicted && (
          <>
            <span className="chance">{Math.round(chance * 100)}%</span>
            <span className="reading">
              <span className="meaning">chance it sails</span>
              <span className="headline">{open ? 'Could go either way' : `Ferry ${outlook(chance)}`}</span>
            </span>
            <span className={`track${range ? ' ranged' : ''}`} aria-hidden="true" style={{ '--chance': `${chance * 100}%` } as CSSProperties}>
              <span className="sea" />
              <span className="fill" />
              {range && <LikelyRange range={range} />}
              {state === 'unlikely' && <Gust />}
              <span className="marker" onAnimationEnd={(e) => e.target === e.currentTarget && setArrived(true)}>
                <FerryDrawing width={40} height={22} />
                {state === 'unlikely' && <span className="shout">whoa!</span>}
              </span>
              {state === 'likely' && <Celebration />}
            </span>
          </>
        )}
      </div>

      <div className="notes">
        {cancelled && sailing.cancelled_by && <a href={SERVICE_STATUS}>CalMac notice: {sailing.cancelled_by}</a>}
        {sailing.status === 'DELAYED' && sailing.rescheduled_departs && (
          <span className="status">Delayed to {localTime(sailing.rescheduled_departs)}</span>
        )}
        {!['SCHEDULED', 'CANCELLED', 'DELAYED'].includes(sailing.status) && (
          <span className="status">CalMac: {sailing.status.toLowerCase().replaceAll('_', ' ')}</span>
        )}
        {sailing.gust_knots !== null && !cancelled && !departed && !paused && <span>Gusts {sailing.gust_knots} kn</span>}
        {predicted && sureness && <ConfidenceLabel level={sureness} />}
      </div>
    </li>
  )
}

const CONFETTI_PIECES = 10

function Celebration() {
  return (
    <span className="celebration">
      {Array.from({ length: CONFETTI_PIECES }, (_, piece) => (
        <span key={piece} className="confetti" style={{ '--piece': piece } as CSSProperties} />
      ))}
      <span className="shout">toot toot!</span>
    </span>
  )
}

const GUST_STREAKS = 3

function Gust() {
  return (
    <span className="gust">
      {Array.from({ length: GUST_STREAKS }, (_, streak) => <span key={streak} className="streak" />)}
    </span>
  )
}
