// The frontend asks for GeoJSON rather than the default encoded polyline:
// Leaflet consumes coordinate arrays directly, so decoding in the browser
// would be work for no gain. The compact polyline default still serves
// API clients that care about payload size.

const BASE = import.meta.env.VITE_API_BASE ?? ''

export async function planRoute(body, signal) {
  const response = await fetch(`${BASE}/api/route/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...body, geometry: 'geojson', quality: 'overview' }),
    signal,
  })

  const payload = await response.json().catch(() => null)

  if (!response.ok) {
    throw new Error(describeFailure(response.status, payload))
  }
  return payload
}

function describeFailure(status, payload) {
  if (!payload) return `Request failed (${status}).`
  if (payload.error) return payload.error
  // DRF field errors arrive as { field: ["message"] }.
  const first = Object.entries(payload)[0]
  if (first) {
    const [field, messages] = first
    const text = Array.isArray(messages) ? messages[0] : String(messages)
    return `${field}: ${text}`
  }
  return `Request failed (${status}).`
}

export const money = (value) =>
  new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(value ?? 0)

export const number = (value, digits = 0) =>
  new Intl.NumberFormat('en-US', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(value ?? 0)
