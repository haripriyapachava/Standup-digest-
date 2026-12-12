const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'
).replace(/\/+$/, '')
const API_KEY = import.meta.env.VITE_API_KEY?.trim() || ''

export class ApiError extends Error {
  constructor(message, status, body) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.body = body
  }
}

function messageFromResponse(body, fallback) {
  const detail = body?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail?.errors)) return detail.errors.join(' ')
  if (detail?.message) return detail.message
  if (body?.message) return body.message
  return fallback
}

async function request(path, options = {}) {
  if (!API_KEY) {
    throw new ApiError(
      'The API key is not configured. Set VITE_API_KEY and restart the frontend.',
      0,
      null,
    )
  }

  const headers = new Headers(options.headers)
  headers.set('X-API-Key', API_KEY)
  if (options.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  let response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers,
    })
  } catch {
    throw new ApiError(
      `Could not connect to the API at ${API_BASE_URL}. Check that the backend is running.`,
      0,
      null,
    )
  }

  const text = await response.text()
  let body = null
  if (text) {
    try {
      body = JSON.parse(text)
    } catch {
      body = { message: text }
    }
  }
  if (!response.ok) {
    throw new ApiError(
      messageFromResponse(body, `The API request failed (${response.status}).`),
      response.status,
      body,
    )
  }
  return body
}

export function healthCheck() {
  return request('/health')
}

export function getEmployeeUpdates(limit = 100) {
  return request(`/employee-updates?limit=${encodeURIComponent(limit)}`)
}

export function submitEmployeeUpdate(update) {
  return request('/employee-updates', {
    method: 'POST',
    body: JSON.stringify(update),
  })
}

export function getLatestDigest() {
  return request('/workflow/latest')
    .then((result) => result.digest)
    .catch((error) => {
      if (error.status === 404) return null
      throw error
    })
}

export function runWorkflow() {
  return request('/workflow/run', { method: 'POST' })
}

export function getWorkflowHistory(limit = 100) {
  return request(`/workflow/history?limit=${encodeURIComponent(limit)}`)
}

export function getWorkflowLogs(limit = 200) {
  return request(`/workflow/logs?limit=${encodeURIComponent(limit)}`)
}

export function previewNotification() {
  return request('/notification/preview', { method: 'POST' })
}

export function updateNotificationApproval(approval) {
  return request('/notification/approve', {
    method: 'POST',
    body: JSON.stringify(approval),
  })
}
