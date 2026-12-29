import { useState } from 'react'

const DEFAULTS = { start: 'Dallas, TX', finish: 'Chicago, IL' }

export default function RouteForm({ onSubmit, loading }) {
  const [start, setStart] = useState(DEFAULTS.start)
  const [finish, setFinish] = useState(DEFAULTS.finish)
  const [showAdvanced, setShowAdvanced] = useState(false)
  const [rangeMiles, setRangeMiles] = useState(500)
  const [mpg, setMpg] = useState(10)
  const [corridor, setCorridor] = useState(15)

  function handleSubmit(event) {
    event.preventDefault()
    if (!start.trim() || !finish.trim()) return
    onSubmit({
      start: start.trim(),
      finish: finish.trim(),
      range_miles: Number(rangeMiles),
      mpg: Number(mpg),
      corridor_miles: Number(corridor),
    })
  }

  return (
    <form className="form" onSubmit={handleSubmit}>
      <label className="field">
        <span>Start</span>
        <input
          value={start}
          onChange={(event) => setStart(event.target.value)}
          placeholder="City, State"
          autoComplete="off"
        />
      </label>

      <label className="field">
        <span>Finish</span>
        <input
          value={finish}
          onChange={(event) => setFinish(event.target.value)}
          placeholder="City, State"
          autoComplete="off"
        />
      </label>

      <button type="button" className="toggle" onClick={() => setShowAdvanced((on) => !on)}>
        {showAdvanced ? 'Hide' : 'Show'} vehicle settings
      </button>

      {showAdvanced && (
        <div className="advanced">
          <label className="field small">
            <span>Range (mi)</span>
            <input type="number" min="1" max="5000" value={rangeMiles}
                   onChange={(event) => setRangeMiles(event.target.value)} />
          </label>
          <label className="field small">
            <span>MPG</span>
            <input type="number" min="0.1" max="200" step="0.1" value={mpg}
                   onChange={(event) => setMpg(event.target.value)} />
          </label>
          <label className="field small">
            <span>Corridor (mi)</span>
            <input type="number" min="0.5" max="100" value={corridor}
                   onChange={(event) => setCorridor(event.target.value)} />
          </label>
        </div>
      )}

      <button type="submit" className="primary" disabled={loading}>
        {loading ? 'Planning…' : 'Plan route'}
      </button>
    </form>
  )
}
