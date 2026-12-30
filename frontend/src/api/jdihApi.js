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

export function fetchGraph(includeMeta = true, includeChunks = false) {
  return getJson(`/graph?include_meta=${includeMeta}&include_chunks=${includeChunks}`)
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

export function fetchPeraturanChunks(key, pasal = '') {
  const qs = pasal ? `?pasal=${encodeURIComponent(pasal)}` : ''
  return getJson(`/peraturan/${encodeURIComponent(key)}/chunks${qs}`)
}

export function fetchIngestStatus() {
  return getJson('/ingest/status')
}

export function fetchDrafts(status = '') {
  const qs = status ? `?status=${encodeURIComponent(status)}` : ''
  return getJson(`/ingest/drafts${qs}`)
}

export async function uploadPdfForIngest(file, urlSumber = '') {
  const form = new FormData()
  form.append('file', file)
  if (urlSumber) form.append('url_sumber', urlSumber)
  const res = await fetch(`${API_BASE}/ingest/upload`, {
    method: 'POST',
    body: form,
  })
  if (!res.ok) {
    const errText = await res.text()
    throw new Error(`HTTP ${res.status}: ${errText}`)
  }
  return res.json()
}

export async function commitDraft(draftId, payload) {
  const res = await fetch(`${API_BASE}/ingest/drafts/${encodeURIComponent(draftId)}/commit`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!res.ok) {
    const errText = await res.text()
    throw new Error(`HTTP ${res.status}: ${errText}`)
  }
  return res.json()
}

export async function deleteDraft(draftId) {
  const res = await fetch(`${API_BASE}/ingest/drafts/${encodeURIComponent(draftId)}`, {
    method: 'DELETE',
  })
  if (!res.ok) {
    const errText = await res.text()
    throw new Error(`HTTP ${res.status}: ${errText}`)
  }
  return res.json()
}

