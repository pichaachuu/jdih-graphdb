const API_BASE =
  import.meta.env.VITE_API_BASE_URL ||
  (import.meta.env.DEV ? '/api' : '')

async function getJson(path) {
  const res = await fetch(`${API_BASE}${path}`)
  if (!res.ok) {
    const errText = await res.text()
    throw new Error(`HTTP ${res.status}: ${errText}`)
  }
  return res.json()
}

export function fetchHealth() {
  return getJson('/health')
}

export function fetchGraph(includeMeta = true) {
  return getJson(`/graph?include_meta=${includeMeta}`)
}

export function fetchStatus(key) {
  return getJson(`/peraturan/${encodeURIComponent(key)}/status`)
}

export function fetchRiwayat(key) {
  return getJson(`/peraturan/${encodeURIComponent(key)}/riwayat`)
}

export function fetchDasarHukum(key) {
  return getJson(`/peraturan/${encodeURIComponent(key)}/dasar-hukum`)
}

export function fetchDampak(key) {
  return getJson(`/peraturan/${encodeURIComponent(key)}/dampak`)
}

export function fetchKejanggalan() {
  return getJson('/analisis/kejanggalan')
}

export function fetchBerpengaruh(limit = 5) {
  return getJson(`/analisis/berpengaruh?limit=${limit}`)
}

export function fetchTopik() {
  return getJson('/topik')
}

export function fetchPeraturanByTopik(topikKey) {
  return getJson(`/topik/${encodeURIComponent(topikKey)}/peraturan`)
}
