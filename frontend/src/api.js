const BASE = import.meta.env.VITE_API_BASE ?? (import.meta.env.DEV ? '/api' : '')

function authHeaders(apiKey) {
  return apiKey ? { Authorization: `Bearer ${apiKey}` } : {}
}

async function parseError(res) {
  const text = await res.text()
  try {
    const json = JSON.parse(text)
    if (json && json.detail) return json.detail
  } catch {
    // plain text fallback
  }
  return text || `Request failed: ${res.status}`
}

export async function api(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
  })
  if (!res.ok) {
    throw new Error(await parseError(res))
  }
  return res.json()
}

export function createTenant(data, accessToken) {
  return api('/tenants', { method: 'POST', headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {}, body: JSON.stringify(data) })
}

export function listMyTenants(accessToken) {
  return api('/workspaces', { headers: { Authorization: `Bearer ${accessToken}` } })
}

export function rotateApiKey(tenantId, accessToken) {
  return api(`/tenants/${tenantId}/rotate-key`, { method: 'POST', headers: { Authorization: `Bearer ${accessToken}` } })
}

export function getTenant(id, apiKey) {
  return api(`/tenants/${id}`, { headers: authHeaders(apiKey) })
}

export function getGmail(id, apiKey) {
  return api(`/tenants/${id}/gmail`, { headers: authHeaders(apiKey) })
}

export function beginGmailConnection(id, apiKey) {
  return api(`/tenants/${id}/gmail/connect`, { method: 'POST', headers: authHeaders(apiKey) })
}

export function updateGmailSettings(id, apiKey, replyMode) {
  return api(`/tenants/${id}/gmail`, { method: 'PUT', headers: authHeaders(apiKey), body: JSON.stringify({ reply_mode: replyMode }) })
}

export function disconnectGmail(id, apiKey) {
  return api(`/tenants/${id}/gmail`, { method: 'DELETE', headers: authHeaders(apiKey) })
}

export function addWebpage(id, apiKey, url) {
  return api(`/tenants/${id}/webpages`, { method: 'POST', headers: authHeaders(apiKey), body: JSON.stringify({ url }) })
}

export async function uploadDoc(tenantId, file, apiKey) {
  const form = new FormData()
  form.append('file', file)
  const res = await fetch(`${BASE}/tenants/${tenantId}/docs`, {
    method: 'POST',
    headers: authHeaders(apiKey),
    body: form,
  })
  if (!res.ok) {
    throw new Error(await parseError(res))
  }
  return res.json()
}

export async function reingestDoc(tenantId, documentId, apiKey, file = null) {
  const form = new FormData()
  if (file) form.append('file', file)
  const res = await fetch(`${BASE}/tenants/${tenantId}/docs/${documentId}/reingest`, {
    method: 'POST',
    headers: authHeaders(apiKey),
    body: form,
  })
  if (!res.ok) {
    throw new Error(await parseError(res))
  }
  return res.json()
}

export async function deleteDoc(tenantId, documentId, apiKey) {
  return api(`/tenants/${tenantId}/docs/${documentId}`, {
    method: 'DELETE',
    headers: authHeaders(apiKey),
  })
}
