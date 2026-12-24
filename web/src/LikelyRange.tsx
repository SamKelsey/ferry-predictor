import type { CSSProperties } from 'react'

/** The stretch of the wave a prediction usually ends up in by the day of sailing, between two buoys marked with its ends.
 * Always there but hidden until Deep dive is on, so switching only slides the buoys out from the ferry or back to it. */
export function LikelyRange({ range: [low, high] }: { range: [number, number] }) {
  return (
    <span className="range" style={{ '--low': `${low * 100}%`, '--high': `${high * 100}%` } as CSSProperties}>
      <span className="reach" />
      <span className="water" />
      <span className="buoy low"><Buoy /></span>
      <span className="buoy high"><Buoy /></span>
      <span className="end low">{Math.round(low * 100)}%</span>
      <span className="end high">{Math.round(high * 100)}%</span>
    </span>
  )
}

export function Buoy() {
  return (
    <svg className="buoy-drawing" viewBox="0 0 12 18" width="10" height="15" aria-hidden="true">
      <circle className="lamp" cx="6" cy="2.4" r="1.7" />
      <path className="frame" d="M6 4 L3.2 11 M6 4 L8.8 11 M4.4 8 H7.6" />
      <path className="float" d="M1 11 H11 L9.6 15.6 Q9.3 16.6 8.3 16.6 H3.7 Q2.7 16.6 2.4 15.6 Z" />
    </svg>
  )
}
