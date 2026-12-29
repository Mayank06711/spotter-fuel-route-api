import { useCallback, useRef, useState } from 'react'
import RouteForm from './components/RouteForm.jsx'
import RouteMap from './components/RouteMap.jsx'
import SummaryPanel from './components/SummaryPanel.jsx'
import StopList from './components/StopList.jsx'
import { planRoute } from './api.js'

export default function App() {
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(false)
  const [activeStop, setActiveStop] = useState(null)

  // Keeps a slow request from overwriting a newer one.
  const inFlight = useRef(null)

  const submit = useCallback(async (values) => {
    inFlight.current?.abort()
    const controller = new AbortController()
    inFlight.current = controller

    setLoading(true)
    setError(null)
    setActiveStop(null)

    try {
      const data = await planRoute(values, controller.signal)
      setResult(data)
    } catch (caught) {
      if (caught.name !== 'AbortError') {
        setError(caught.message)
        setResult(null)
      }
    } finally {
      if (inFlight.current === controller) setLoading(false)
    }
  }, [])

  return (
    <div className="app">
      <aside className="sidebar">
        <header className="brand">
          <h1>Fuel Route</h1>
          <p>Cost-optimal refuelling across the USA</p>
        </header>

        <RouteForm onSubmit={submit} loading={loading} />

        {error && <p className="error" role="alert">{error}</p>}

        {result && (
          <>
            <SummaryPanel result={result} />
            <StopList
              stops={result.fuel.stops}
              activeStop={activeStop}
              onHover={setActiveStop}
            />
          </>
        )}

        {!result && !error && !loading && (
          <p className="hint">
            Enter two places in the USA. The route is planned with a single
            call to the routing service; the fuel stops are worked out locally.
          </p>
        )}
      </aside>

      <main className="map-pane">
        <RouteMap result={result} activeStop={activeStop} onHover={setActiveStop} />
      </main>
    </div>
  )
}
