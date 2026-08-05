export const getApiUrl = () => {
  if (typeof window === "undefined") {
    return process.env.NEXT_PUBLIC_API_URL || "http://fastapi:8000"
  }
  const publicUrl = process.env.NEXT_PUBLIC_API_URL;
  if (publicUrl && !publicUrl.includes("fastapi")) {
    return publicUrl;
  }
  return `http://${window.location.hostname}:8000`
}

// Restore token from cookies if in browser context
let authToken: string | null = null
if (typeof document !== "undefined") {
  const match = document.cookie.match(/(?:^|; )auth_token=([^;]*)/)
  if (match) {
    authToken = match[1]
  }
}

let currentUser: {
  email: string
  role: string
  tenant_id: string
} | null = null

export const auth = {
  getToken: () => authToken,
  getUser: () => currentUser,
  isAuthenticated: () => authToken !== null,
  clear: () => {
    authToken = null
    currentUser = null
    document.cookie = "auth_token=;expires=Thu, 01 Jan 1970 00:00:00 GMT;path=/"
  }
}

/**
 * tokenStore – a stable accessor for the auth token that works correctly
 * even when this module is loaded via dynamic import() from a page component.
 * Always reads the live module-level variable (which may have been set after
 * the initial module evaluation by the login() call).
 */
export const tokenStore = {
  get: (): string | null => {
    // Re-read from cookie every time so dynamic-import callers always see the
    // latest token even if the module variable hasn't been updated yet.
    if (typeof document !== "undefined") {
      const match = document.cookie.match(/(?:^|; )auth_token=([^;]*)/)
      if (match) authToken = match[1]
    }
    return authToken
  }
}

export async function apiFetch(path: string, options: RequestInit = {}) {
  const token = tokenStore.get()
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string>)
  }
  if (token) {
    headers["Authorization"] = `Bearer ${token}` 
  }
  try {
    const API_URL = getApiUrl()
    const response = await fetch(`${API_URL}${path}`, {
      ...options, headers
    })
    if (response.status === 401) {
      auth.clear()
      window.location.href = "/login"
      throw new Error("Unauthorized")
    }
    if (!response.ok) {
      const error = await response.json().catch(() => ({}))
      throw new Error(error.detail || "Request failed")
    }
    return response.json()
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error("Cannot connect to server")
    }
    throw error
  }
}

export async function login(email: string, password: string) {
  const params = new URLSearchParams({ email, password })
  const API_URL = getApiUrl()
  const response = await fetch(
    `${API_URL}/api/v1/auth/login?${params.toString()}`,
    { method: "POST" }
  )
  if (response.status === 401) throw new Error("Invalid email or password")
  if (!response.ok) {
    const err = await response.json().catch(() => ({}))
    throw new Error(err.detail || "Login failed")
  }
  const data = await response.json()
  authToken = data.access_token
  currentUser = {
    email,
    role: data.role,
    tenant_id: data.tenant_id
  }
  document.cookie = `auth_token=${data.access_token};path=/;SameSite=Lax`
  return data
}

export async function getPosts(filters?: {
  status?: string, platform?: string
}) {
  const params = new URLSearchParams()
  if (filters?.status) params.append("status", filters.status)
  if (filters?.platform) params.append("platform", filters.platform)
  return apiFetch(`/api/v1/posts?${params.toString()}`)
}

export async function approvePost(id: string, scheduledFor: string) {
  return apiFetch(`/api/v1/posts/${id}/approve`, {
    method: "PATCH",
    body: JSON.stringify({ scheduled_for: scheduledFor })
  })
}

export async function rejectPost(id: string, reason: string) {
  return apiFetch(`/api/v1/posts/${id}/reject`, {
    method: "PATCH",
    body: JSON.stringify({ reason })
  })
}

export async function revisePost(id: string, note: string) {
  return apiFetch(`/api/v1/posts/${id}/revise`, {
    method: "PATCH",
    body: JSON.stringify({ note })
  })
}

export async function getFeedback(filters?: {
  sentiment?: string, is_escalated?: boolean
}) {
  const params = new URLSearchParams()
  if (filters?.sentiment) params.append("sentiment", filters.sentiment)
  if (filters?.is_escalated !== undefined)
    params.append("is_escalated", String(filters.is_escalated))
  return apiFetch(`/api/v1/feedback?${params.toString()}`)
}

export async function resolveFeedback(id: string) {
  return apiFetch(`/api/v1/feedback/${id}/resolve`, {
    method: "PATCH"
  })
}

function parseJwt(token: string) {
  try {
    const base64Url = token.split('.')[1]
    const base64 = base64Url.replace(/-/g, '+').replace(/_/g, '/')
    const jsonPayload = decodeURIComponent(
      atob(base64)
        .split('')
        .map(c => '%' + ('00' + c.charCodeAt(0).toString(16)).slice(-2))
        .join('')
    )
    return JSON.parse(jsonPayload)
  } catch (e) {
    return null
  }
}

export function getTenantId(): string | null {
  if (currentUser?.tenant_id) return currentUser.tenant_id
  const token = tokenStore.get()
  if (!token) return null
  const payload = parseJwt(token)
  return payload?.tenant_id || null
}

export async function getAnalytics() {
  const tenantId = getTenantId()
  if (!tenantId) throw new Error("No tenant ID found")
  return apiFetch(`/api/v1/analytics/overview/${tenantId}`)
}

export async function getSystemHealth() {
  return apiFetch("/api/v1/admin/system/health")
}

export async function getLinkedInStatus() {
  return apiFetch("/api/v1/integrations/linkedin/status")
}

export async function publishToLinkedIn(postId: string) {
  return apiFetch(`/api/v1/integrations/linkedin/publish/${postId}`, {
    method: "POST",
  })
}

export async function publishPost(
  postId: string,
  content?: string
) {
  return apiFetch(`/api/v1/posts/${postId}/publish-direct`, {
    method: "POST",
    body: JSON.stringify({
      edited_content: content || undefined,
      platform: "linkedin"
    })
  })
}

export async function generatePosts(content: string, contentType: string, topicTags?: string[]) {
  return apiFetch("/api/v1/posts/generate", {
    method: "POST",
    body: JSON.stringify({
      content,
      content_type: contentType,
      topic_tags: topicTags || ["healthcare"]
    })
  })
}

export async function generateContent(payload: {
  content_type: string
  topic_tags: string[]
  source_text: string
}) {
  return apiFetch("/api/v1/posts/generate", {
    method: "POST",
    body: JSON.stringify({
      content: payload.source_text,
      content_type: payload.content_type,
      topic_tags: payload.topic_tags,
    })
  })
}

export async function createPost(payload: {
  platform: string
  content: string
  hashtags: string[]
  content_type?: string
}) {
  // Send via the generate endpoint with a single platform, 1 variant
  // The post is already saved by the generate flow; this is a direct save
  return apiFetch("/api/v1/posts/generate", {
    method: "POST",
    body: JSON.stringify({
      content: payload.content,
      content_type: payload.content_type || "medical_awareness",
      topic_tags: payload.hashtags.length ? payload.hashtags : ["healthcare"],
      platforms: [payload.platform],
      variants_per_platform: 1,
    })
  })
}

export async function editPost(id: string, content: string) {
  return apiFetch(`/api/v1/posts/${id}/edit`, {
    method: "PATCH",
    body: JSON.stringify({ content })
  })
}

export async function getPost(id: string) {
  return apiFetch(`/api/v1/posts/${id}`)
}

export async function publishDirect(
  postId: string,
  payload: { edited_content?: string; scheduled_for?: string }
) {
  return apiFetch(`/api/v1/posts/${postId}/publish-direct`, {
    method: "POST",
    body: JSON.stringify(payload)
  })
}

export async function getDriveFiles() {
  return apiFetch("/api/v1/settings/google-drive/files")
}

export async function ingestDriveFile(fileId: string, metadata?: any) {
  return apiFetch("/api/v1/ingest/process-file", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      file_id: fileId,
      file_name: metadata?.name || "file.pdf",
      file_type: metadata?.name?.split(".").pop() || "pdf",
      file_size_bytes: metadata?.size_bytes || 1024,
      mime_type: metadata?.mime_type || "application/pdf",
      drive_download_url: metadata?.drive_download_url || "",
      mock_content: metadata?.content || null
    })
  })
}

export async function getJobStatus(jobId: string) {
  return apiFetch(`/api/v1/ingest/job-status/${jobId}`)
}

export async function getIngestedFiles() {
  return apiFetch("/api/v1/settings/google-drive/ingested")
}
