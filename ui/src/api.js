// Thin client for the FastAPI backend (proxied at /api by Vite).

export class ApiError extends Error {
  constructor(message, status, detail) {
    super(message)
    this.status = status
    this.detail = detail
  }
}

async function request(method, path, body) {
  const res = await fetch(`/api${path}`, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : {},
    body: body ? JSON.stringify(body) : undefined,
  })
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    const d = data?.detail
    const msg = typeof d === 'string' ? d : d?.message ?? (Array.isArray(d) ? d.map((e) => e.msg).join('; ') : res.statusText)
    throw new ApiError(msg || `HTTP ${res.status}`, res.status, d)
  }
  return data
}

export const api = {
  get: (path) => request('GET', path),
  post: (path, body) => request('POST', path, body ?? {}),
  del: (path) => request('DELETE', path),
}

/** A browser File -> { filename, content_b64 } for the upload endpoints. */
export async function fileToUpload(file) {
  const bytes = new Uint8Array(await file.arrayBuffer())
  let bin = ''
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000))
  return { filename: file.name, content_b64: btoa(bin) }
}
