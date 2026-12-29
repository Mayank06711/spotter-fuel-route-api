import { money, number } from '../api.js'

export default function StopList({ stops, activeStop, onHover }) {
  if (!stops.length) {
    return <p className="hint">No refuelling needed on this route.</p>
  }

  return (
    <section className="stops">
      <h2>Fuel stops</h2>
      <ol>
        {stops.map((stop, index) => (
          <li
            key={`${stop.opis_id}-${index}`}
            className={activeStop === index ? 'stop active' : 'stop'}
            onMouseEnter={() => onHover?.(index)}
            onMouseLeave={() => onHover?.(null)}
          >
            <div className="stop-head">
              <span className="stop-index">{index + 1}</span>
              <span className="stop-name">{stop.name}</span>
              <span className="stop-cost">{money(stop.cost_usd)}</span>
            </div>
            <div className="stop-meta">
              {stop.city}, {stop.state} · mile {number(stop.mile_marker)}
              {stop.detour_miles > 1 && ` · ${number(stop.detour_miles, 1)} mi off route`}
            </div>
            <div className="stop-meta">
              {number(stop.gallons, 1)} gal at {money(stop.price_per_gallon)}/gal
              {stop.is_departure_fill && <span className="tag">departure fill</span>}
            </div>
          </li>
        ))}
      </ol>
    </section>
  )
}
