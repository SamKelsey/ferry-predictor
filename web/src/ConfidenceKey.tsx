import { useState, type CSSProperties } from 'react'
import { FerryDrawing } from './Ferry'
import { Buoy, LikelyRange } from './LikelyRange'
import type { Confidence } from './predictions'

/** The same prediction at each confidence, so only the distance between the buoys differs. */
const EXAMPLE_CHANCE = 0.75
const EXAMPLES: { level: Confidence; range: [number, number]; meaning: string }[] = [
  { level: 'high', range: [0.65, 0.84], meaning: "Buoys close together. The prediction shouldn't change much." },
  { level: 'medium', range: [0.5, 0.91], meaning: 'Buoys further apart. The prediction could still shift a bit.' },
  { level: 'low', range: [0.15, 0.95], meaning: 'Buoys far apart. The prediction could still change a lot.' },
]

/** A box that drops down to explain where the buoys and confidence labels come from. It closes itself when it's hidden. */
export function ConfidenceKey({ shown }: { shown: boolean }) {
  const [open, setOpen] = useState(false)
  if (open && !shown) setOpen(false)

  return (
    <div className={`drawer${shown ? ' open' : ''}`}>
      <div>
        <div className="confidence-key">
          <button aria-expanded={open} aria-controls="confidence-explained" onClick={() => setOpen(!open)}>
            <Buoy />
            How we calculate confidence
            <span className="chevron" aria-hidden="true" />
          </button>
          <div id="confidence-explained" className={`drawer${open ? ' open' : ''}`}>
            <div>
              <p>
                We look back at similar previous sailings to see how much their predictions swung before the day. We then use this swing
                to place the buoys.
              </p>
              <ul className="examples deep">
                {EXAMPLES.map(({ level, range, meaning }) => (
                  <li key={level}>
                    <ConfidenceLabel level={level} />
                    <span className="track ranged" aria-hidden="true" style={{ '--chance': `${EXAMPLE_CHANCE * 100}%` } as CSSProperties}>
                      <span className="sea" />
                      <LikelyRange range={range} />
                      <span className="marker"><FerryDrawing width={28} height={15} /></span>
                    </span>
                    <span className="example-meaning">{meaning}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

/** "High confidence" and so on, beside a three-bar meter. */
export function ConfidenceLabel({ level }: { level: Confidence }) {
  return (
    <span className={`confidence ${level}`}>
      <span className="meter" aria-hidden="true"><i /><i /><i /></span>
      {level[0].toUpperCase() + level.slice(1)} confidence
    </span>
  )
}
