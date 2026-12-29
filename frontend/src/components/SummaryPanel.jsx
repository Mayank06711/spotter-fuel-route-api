import { money, number } from '../api.js'

export default function SummaryPanel({ result }) {
  const { route, fuel, meta } = result

  return (
    <section className="summary">
      <div className="stats">
        <Stat label="Distance" value={`${number(route.total_miles)} mi`} />
        <Stat label="Fuel cost" value={money(fuel.total_cost_usd)} accent />
        <Stat label="Fuel used" value={`${number(fuel.total_gallons, 1)} gal`} />
        <Stat label="Stops" value={number(fuel.stop_count)} />
      </div>

      {route.duration_hours != null && (
        <p className="meta-line">Driving time about {number(route.duration_hours, 1)} hours.</p>
      )}

      {!fuel.feasible && (
        <p className="error" role="alert">
          No viable fuelling plan on this route.
        </p>
      )}

      {fuel.notes?.map((note) => (
        <p className="note" key={note}>{note}</p>
      ))}

      <p className="meta-line subtle">
        {meta.routing_provider} · {meta.external_api_calls} external{' '}
        {meta.external_api_calls === 1 ? 'call' : 'calls'}
        {meta.route_cached ? ' · route cached' : ''} · {number(meta.elapsed_ms)} ms
      </p>
    </section>
  )
}

function Stat({ label, value, accent }) {
  return (
    <div className={accent ? 'stat accent' : 'stat'}>
      <span className="stat-label">{label}</span>
      <span className="stat-value">{value}</span>
    </div>
  )
}
