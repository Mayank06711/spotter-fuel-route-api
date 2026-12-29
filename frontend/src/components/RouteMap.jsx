import { useEffect, useMemo } from 'react'
import { CircleMarker, MapContainer, Polyline, TileLayer, Tooltip, useMap } from 'react-leaflet'
import { money, number } from '../api.js'

const USA_CENTRE = [39.5, -98.35]

// Leaflet's default marker icon needs bundler-specific asset wiring.
// CircleMarker avoids that entirely and reads better at route scale.
const STOP_STYLE = { color: '#0f172a', weight: 2, fillColor: '#f59e0b', fillOpacity: 1 }
const ENDPOINT_STYLE = { color: '#0f172a', weight: 2, fillColor: '#38bdf8', fillOpacity: 1 }

function FitToRoute({ positions }) {
  const map = useMap()
  useEffect(() => {
    if (positions?.length) {
      map.fitBounds(positions, { padding: [40, 40] })
    }
  }, [map, positions])
  return null
}

export default function RouteMap({ result, activeStop, onHover }) {
  // GeoJSON is [longitude, latitude]; Leaflet wants [latitude, longitude].
  const positions = useMemo(() => {
    const coordinates = result?.route?.geometry?.coordinates
    if (!Array.isArray(coordinates)) return []
    return coordinates.map(([lon, lat]) => [lat, lon])
  }, [result])

  const stops = result?.fuel?.stops ?? []

  return (
    <MapContainer center={USA_CENTRE} zoom={4} className="map" scrollWheelZoom>
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />

      {positions.length > 1 && (
        <>
          <Polyline positions={positions} pathOptions={{ color: '#0ea5e9', weight: 5, opacity: 0.85 }} />
          <FitToRoute positions={positions} />
          <CircleMarker center={positions[0]} radius={7} pathOptions={ENDPOINT_STYLE}>
            <Tooltip>Start — {result.start.query}</Tooltip>
          </CircleMarker>
          <CircleMarker center={positions[positions.length - 1]} radius={7} pathOptions={ENDPOINT_STYLE}>
            <Tooltip>Finish — {result.finish.query}</Tooltip>
          </CircleMarker>
        </>
      )}

      {stops.map((stop, index) => (
        <CircleMarker
          key={`${stop.opis_id}-${index}`}
          center={[stop.latitude, stop.longitude]}
          radius={activeStop === index ? 11 : 7}
          pathOptions={STOP_STYLE}
          eventHandlers={{
            mouseover: () => onHover?.(index),
            mouseout: () => onHover?.(null),
          }}
        >
          <Tooltip>
            <strong>{stop.name}</strong>
            <br />
            {stop.city}, {stop.state} · mile {number(stop.mile_marker)}
            <br />
            {number(stop.gallons, 1)} gal at {money(stop.price_per_gallon)} = {money(stop.cost_usd)}
          </Tooltip>
        </CircleMarker>
      ))}
    </MapContainer>
  )
}
