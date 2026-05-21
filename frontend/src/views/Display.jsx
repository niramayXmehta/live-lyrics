import { useState, useEffect, useRef } from 'react'
import { useBhajanWS } from '../useBhajanWS'
import './Display.css'

export default function Display() {
  const { state, connected } = useBhajanWS()
  const [visibleIdx, setVisibleIdx] = useState(null)
  const [fading, setFading] = useState(false)
  const prevIdx = useRef(null)

  const { lines, current_idx, bhajan_title } = state

  // Animate line changes
  useEffect(() => {
    if (current_idx === prevIdx.current) return
    if (prevIdx.current === null) {
      setVisibleIdx(current_idx)
      prevIdx.current = current_idx
      return
    }
    setFading(true)
    const t = setTimeout(() => {
      setVisibleIdx(current_idx)
      prevIdx.current = current_idx
      setFading(false)
    }, 180)
    return () => clearTimeout(t)
  }, [current_idx])

  const idx = visibleIdx ?? current_idx

  const prevLine  = lines[idx - 1]
  const currLine  = lines[idx]
  const nextLine1 = lines[idx + 1]
  const nextLine2 = lines[idx + 2]

  if (!connected) {
    return (
      <div className="display-root display-connecting">
        <div className="connecting-pulse">
          <span className="om">ॐ</span>
        </div>
      </div>
    )
  }

  if (!bhajan_title || lines.length === 0) {
    return (
      <div className="display-root display-waiting">
        <div className="waiting-inner">
          <div className="waiting-om">ॐ</div>
          <p className="waiting-text">Jai Swaminarayan</p>
        </div>
      </div>
    )
  }

  return (
    <div className="display-root">
      {/* Ambient glow behind current line */}
      <div className="ambient-glow" />

      <div className={`lyric-stage ${fading ? 'fading' : ''}`}>
        {/* Previous */}
        {prevLine && (
          <div className="line-row line-prev">
            <span className="line-text">{prevLine.display}</span>
          </div>
        )}

        {/* Current */}
        {currLine && (
          <div className="line-row line-current">
            <span className="line-marker">❧</span>
            <span className="line-text">{currLine.display}</span>
          </div>
        )}

        {/* Next 1 */}
        {nextLine1 && (
          <div className="line-row line-next1">
            <span className="line-text">{nextLine1.display}</span>
          </div>
        )}

        {/* Next 2 */}
        {nextLine2 && (
          <div className="line-row line-next2">
            <span className="line-text">{nextLine2.display}</span>
          </div>
        )}
      </div>

      {/* Subtle line counter bottom-right */}
      <div className="line-counter">
        {idx + 1} / {lines.length}
      </div>
    </div>
  )
}
