import { useState, useEffect } from 'react'
import { useBhajanWS } from '../useBhajanWS'
import './Admin.css'

async function api(path, body) {
  const res = await fetch(path, {
    method:  body ? 'POST' : 'GET',
    headers: body ? { 'Content-Type': 'application/json' } : {},
    body:    body ? JSON.stringify(body) : undefined,
  })
  return res.json()
}

export default function Admin() {
  const { state, connected } = useBhajanWS()
  const [bhajans, setBhajans]     = useState([])
  const [loading, setLoading]     = useState('')
  const [advancing, setAdvancing] = useState(null)

  const { bhajan_title, current_idx, total_lines, last_score, last_heard, is_paused, lines } = state

  useEffect(() => {
    api('/bhajans').then(d => setBhajans(d.bhajans || []))
  }, [])

  async function loadBhajan(filename) {
    setLoading(filename)
    await api('/load', { filename })
    setLoading('')
  }

  async function pause() {
    await api('/pause', {})
  }

  async function advance(delta) {
    setAdvancing(delta)
    await api('/advance', { delta })
    setTimeout(() => setAdvancing(null), 200)
  }

  const prevLine  = lines[current_idx - 1]
  const currLine  = lines[current_idx]
  const nextLine1 = lines[current_idx + 1]
  const nextLine2 = lines[current_idx + 2]

  const scoreColor = last_score >= 75 ? '#7ecf8e' : last_score >= 50 ? '#d4af64' : '#c07070'

  return (
    <div className="admin-root">
      <header className="admin-header">
        <div className="admin-header-left">
          <span className="admin-om">ॐ</span>
          <span className="admin-title">Bhajan Live</span>
        </div>
        <div className="admin-connection">
          <span className={`dot ${connected ? 'dot-on' : 'dot-off'}`} />
          <span>{connected ? 'Connected' : 'Reconnecting…'}</span>
        </div>
      </header>

      <div className="admin-body">

        {/* ── Left column ── */}
        <div className="col-left">

          {/* Bhajan selector */}
          <section className="card">
            <h2 className="card-title">Bhajans</h2>
            <div className="bhajan-list">
              {bhajans.length === 0 && (
                <p className="empty-hint">No bhajan JSON files found in lyrics/</p>
              )}
              {bhajans.map(f => {
                const name = f.replace('_en.json', '').replace(/_/g, ' ')
                const active = bhajan_title && f.toLowerCase().includes(bhajan_title.toLowerCase().replace(/ /g, '_'))
                return (
                  <button
                    key={f}
                    className={`bhajan-item ${active ? 'bhajan-item-active' : ''}`}
                    onClick={() => loadBhajan(f)}
                    disabled={loading === f}
                  >
                    <span className="bhajan-name">{name}</span>
                    {loading === f && <span className="loading-dots">···</span>}
                    {active && <span className="active-pip" />}
                  </button>
                )
              })}
            </div>
          </section>

          {/* Status */}
          {bhajan_title && (
            <section className="card status-card">
              <h2 className="card-title">Status</h2>
              <div className="status-grid">
                <div className="status-item">
                  <span className="status-label">Bhajan</span>
                  <span className="status-value">{bhajan_title}</span>
                </div>
                <div className="status-item">
                  <span className="status-label">Line</span>
                  <span className="status-value">{current_idx + 1} / {total_lines}</span>
                </div>
                <div className="status-item">
                  <span className="status-label">Match</span>
                  <span className="status-value" style={{ color: scoreColor }}>
                    {last_score.toFixed(0)}%
                  </span>
                </div>
              </div>
              {last_heard && (
                <div className="heard-line">
                  <span className="heard-label">heard</span>
                  <span className="heard-text">{last_heard}</span>
                </div>
              )}
            </section>
          )}
        </div>

        {/* ── Right column ── */}
        <div className="col-right">

          {/* Controls */}
          <section className="card controls-card">
            <h2 className="card-title">Controls</h2>

            <button
              className={`btn-pause ${is_paused ? 'paused' : ''}`}
              onClick={pause}
            >
              {is_paused ? (
                <>
                  <span className="pause-icon">◼</span>
                  <span>PAUSED — mic muted</span>
                </>
              ) : (
                <>
                  <span className="pause-icon">⏸</span>
                  <span>Pause Mic</span>
                </>
              )}
            </button>

            <div className="nav-buttons">
              <button
                className={`btn-nav ${advancing === -1 ? 'pressed' : ''}`}
                onClick={() => advance(-1)}
              >
                ◀ Back
              </button>
              <button
                className={`btn-nav ${advancing === 1 ? 'pressed' : ''}`}
                onClick={() => advance(1)}
              >
                Forward ▶
              </button>
            </div>
          </section>

          {/* Mini preview */}
          {bhajan_title && lines.length > 0 && (
            <section className="card preview-card">
              <h2 className="card-title">Preview</h2>
              <div className="preview-stage">
                {prevLine  && <div className="preview-line prev">{prevLine.display}</div>}
                {currLine  && (
                  <div className="preview-line curr">
                    <span className="preview-marker">❧</span>
                    {currLine.display}
                  </div>
                )}
                {nextLine1 && <div className="preview-line next1">{nextLine1.display}</div>}
                {nextLine2 && <div className="preview-line next2">{nextLine2.display}</div>}
              </div>
            </section>
          )}
        </div>
      </div>
    </div>
  )
}
