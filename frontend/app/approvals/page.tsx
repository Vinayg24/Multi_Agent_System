"use client"

import { useState, useEffect, useCallback } from "react"
import { useRouter } from "next/navigation"
import DashboardLayout from "@/components/DashboardLayout"
import { ArrowRight, CheckCircle, XCircle, Send, Loader2, RefreshCw } from "lucide-react"
import toast from "react-hot-toast"
import confetti from "canvas-confetti"
import { approvePost, rejectPost, publishPost, tokenStore } from "@/lib/api"

const PLATFORM_FILTERS = ["All", "LinkedIn", "Instagram", "Facebook", "Twitter"]

const platformColors: Record<string, string> = {
  linkedin: "#0A66C2",
  instagram: "#E1306C",
  facebook: "#1877F2",
  twitter: "#1DA1F2",
}

const API_URL = {
  toString: () => {
    if (typeof window === "undefined") return "http://fastapi:8000"
    const publicUrl = process.env.NEXT_PUBLIC_API_URL
    if (publicUrl && !publicUrl.includes("fastapi")) return publicUrl
    return `http://${window.location.hostname}:8000`
  }
} as unknown as string

function getMediaBadge(fileName: string | null | undefined): { label: string; color: string } | null {
  if (!fileName) return null
  const ext = fileName.split(".").pop()?.toLowerCase() || ""
  const badges: Record<string, { label: string; color: string }> = {
    jpg:  { label: "\ud83d\uddbc\ufe0f Image",  color: "bg-purple-100 text-purple-700" },
    jpeg: { label: "\ud83d\uddbc\ufe0f Image",  color: "bg-purple-100 text-purple-700" },
    png:  { label: "\ud83d\uddbc\ufe0f Image",  color: "bg-purple-100 text-purple-700" },
    gif:  { label: "\ud83d\uddbc\ufe0f Image",  color: "bg-purple-100 text-purple-700" },
    webp: { label: "\ud83d\uddbc\ufe0f Image",  color: "bg-purple-100 text-purple-700" },
    mp4:  { label: "\ud83c\udfa5 Video",  color: "bg-rose-100 text-rose-700" },
    mov:  { label: "\ud83c\udfa5 Video",  color: "bg-rose-100 text-rose-700" },
    pdf:  { label: "\ud83d\udcd5 PDF",    color: "bg-orange-100 text-orange-700" },
    docx: { label: "\ud83d\udcdd Doc",    color: "bg-blue-100 text-blue-700" },
    doc:  { label: "\ud83d\udcdd Doc",    color: "bg-blue-100 text-blue-700" },
    pptx: { label: "\ud83d� Slides", color: "bg-amber-100 text-amber-700" },
    ppt:  { label: "\ud83d\udcca Slides", color: "bg-amber-100 text-amber-700" },
  }
  return badges[ext] || null
}

const MEDIA_EXTS = new Set(["jpg","jpeg","png","gif","webp","mp4","mov","pdf","docx","doc","pptx","ppt"])

export default function ApprovalsPage() {
  const router = useRouter()
  const [selectedPlatform, setSelectedPlatform] = useState("All")
  const [posts, setPosts] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  const [pendingCount, setPendingCount] = useState(0)

  const [approvingId, setApprovingId] = useState<string | null>(null)
  const [publishing, setPublishing] = useState<string | null>(null)
  const [publishedIds, setPublishedIds] = useState<string[]>([])
  const [editing, setEditing] = useState<string | null>(null)
  const [editedContent, setEditedContent] = useState<Record<string, string>>({})
  const [tokenErrors, setTokenErrors] = useState<Record<string, boolean>>({})

  const [rejectModal, setRejectModal] = useState<{ postId: string; busy: boolean } | null>(null)
  const [rejectReason, setRejectReason] = useState("Rejected by reviewer")

  async function getToken(): Promise<string | null> {
    return tokenStore.get()
  }

  async function fetchPendingPosts() {
    setLoading(true)
    try {
      const token = await getToken()
      const resp = await fetch(
        `${API_URL}/api/v1/posts?status=pending_review&limit=100`,
        { headers: { "Authorization": `Bearer ${token}` } }
      )
      if (resp.ok) {
        const data = await resp.json()
        const pending = Array.isArray(data)
          ? data.filter(p => p.current_state === "pending_review")
          : []
        setPosts(pending)
        setPendingCount(pending.length)
      } else {
        setPosts([])
      }
    } catch {
      setPosts([])
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { fetchPendingPosts() }, [])

  const filteredPosts = selectedPlatform === "All"
    ? posts
    : posts.filter(p => p.platform?.toLowerCase() === selectedPlatform.toLowerCase())

  async function handleApprove(postId: string) {
    setApprovingId(postId)
    try {
      await approvePost(postId, new Date().toISOString())
      toast.success("Post approved!")
      setPosts(prev => prev.filter(p => p.id !== postId))
      setPendingCount(prev => Math.max(0, prev - 1))
      sessionStorage.setItem("posts_updated_at", Date.now().toString())
      router.push("/published")
    } catch (err: any) {
      toast.error(err.message || "Approval failed")
    } finally {
      setApprovingId(null)
    }
  }

  async function handleReject(postId: string, reason: string) {
    try {
      await rejectPost(postId, reason)
      toast.success("Post rejected")
      setPosts(prev => prev.filter(p => p.id !== postId))
      setPendingCount(prev => Math.max(0, prev - 1))
      sessionStorage.setItem("posts_updated_at", Date.now().toString())
    } catch (err: any) {
      toast.error(err.message || "Failed to reject")
    }
  }

  async function handleQuickReject(postId: string) {
    setRejectModal({ postId, busy: false })
  }

  async function confirmReject() {
    if (!rejectModal) return
    const { postId } = rejectModal
    setRejectModal(m => m ? { ...m, busy: true } : null)

    try {
      await handleReject(postId, rejectReason || "Rejected by reviewer")
      setRejectModal(null)
    } catch {
      setRejectModal(m => m ? { ...m, busy: false } : null)
    }
  }

  // Platform display names and brand colours
  const PUBLISH_PLATFORMS: Record<string, { label: string; color: string; errorHint: string }> = {
    linkedin:  { label: "LinkedIn",   color: "#0A66C2", errorHint: "Add LINKEDIN_ACCESS_TOKEN to .env" },
    twitter:   { label: "Twitter / X", color: "#1DA1F2", errorHint: "Add TWITTER_API_KEY / ACCESS_TOKEN to .env" },
    facebook:  { label: "Facebook",   color: "#1877F2", errorHint: "Add FACEBOOK_PAGE_ACCESS_TOKEN to .env" },
  }

  async function handlePublish(postId: string, content: string, platform?: string) {
    const platformKey = (platform || "").toLowerCase()
    const meta = PUBLISH_PLATFORMS[platformKey]
    const platformLabel = meta?.label || platform || "platform"

    try {
      setPublishing(postId)
      const result = await publishPost(postId, content)

      if (result.success) {
        setPublishedIds(prev => [...prev, postId])
        setTokenErrors(prev => ({ ...prev, [postId]: false }))
        toast.success(`🎉 Published to ${platformLabel} successfully!`, { duration: 6000 })

        setPosts(prev => prev.filter(p => p.id !== postId))
        setPendingCount(prev => Math.max(0, prev - 1))

        if (result.post_url) {
          window.open(result.post_url, "_blank")
        }
        router.push("/published")
      } else {
        const errorMessage = result.error || "Publishing failed"
        toast.error(`${platformLabel}: ${errorMessage}`, { duration: 8000 })

        if (
          errorMessage.toLowerCase().includes("token") ||
          errorMessage.toLowerCase().includes("credential") ||
          errorMessage.toLowerCase().includes("not configured")
        ) {
          setTokenErrors(prev => ({ ...prev, [postId]: true }))
        }
      }
    } catch (err: any) {
      const errorMessage = err.message || "Cannot connect to server"
      toast.error(errorMessage)

      if (
        errorMessage.toLowerCase().includes("token") ||
        errorMessage.toLowerCase().includes("credential") ||
        errorMessage.toLowerCase().includes("not configured")
      ) {
        setTokenErrors(prev => ({ ...prev, [postId]: true }))
      }
    } finally {
      setPublishing(null)
    }
  }

  return (
    <DashboardLayout>
      <div className="space-y-6">
        
        {/* Page header */}
        <div className="flex items-center justify-between">
          <div>
            <div className="flex items-center gap-3 mb-1">
              <h1 className="text-[22px] font-bold text-[#0F2044]">Pending Approvals</h1>
              {!loading && (
                <span className="bg-[#F59E0B] text-black text-sm px-3 py-1 rounded-full font-bold">
                  {pendingCount}
                </span>
              )}
            </div>
            <p className="text-sm text-muted">Review and approve content before publishing</p>
          </div>
          <button
            onClick={fetchPendingPosts}
            disabled={loading}
            className="flex items-center gap-2 px-4 py-2 text-sm font-medium text-slate-600 border border-[#E2E8F0] rounded-lg hover:bg-slate-50 transition-colors disabled:opacity-50"
          >
            <RefreshCw className="w-4 h-4" />
            Refresh
          </button>
        </div>

        {/* Filter bar */}
        <div className="bg-white rounded-xl p-4 shadow-sm border border-[#E2E8F0]">
          <div className="flex flex-wrap gap-2">
            {PLATFORM_FILTERS.map((platform) => {
              const color = platform === "All" ? "#1E4D8C" : platformColors[platform.toLowerCase()]
              return (
                <button
                  key={platform}
                  onClick={() => setSelectedPlatform(platform)}
                  className={`px-5 py-2 rounded-lg text-sm font-medium transition-all duration-200 min-h-[38px] ${
                    selectedPlatform === platform
                      ? "text-white shadow-sm"
                      : "text-slate-700 border border-[#E2E8F0] hover:bg-slate-50"
                  }`}
                  style={selectedPlatform === platform ? { backgroundColor: color } : {}}
                >
                  {platform}
                </button>
              )
            })}
          </div>
        </div>

        {/* Loading skeleton */}
        {loading && (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {[1, 2, 3].map(i => (
              <div key={i} className="bg-white rounded-xl border border-[#E2E8F0] h-64 animate-pulse" />
            ))}
          </div>
        )}

        {/* Post cards */}
        {!loading && posts.length > 0 && filteredPosts.length > 0 && (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {filteredPosts.map((post) => {
              const color = platformColors[post.platform] || "#1E4D8C"
              const isCardBusy = approvingId === post.id || publishing === post.id

              return (
                <div
                  key={post.id}
                  className={`bg-white rounded-xl shadow-sm overflow-hidden border border-[#E2E8F0] transition-all duration-200 ${
                    isCardBusy ? "opacity-60 pointer-events-none" : "hover:shadow-md hover:-translate-y-0.5"
                  }`}
                >
                  {/* Colored top strip */}
                  <div className="h-1.5" style={{ backgroundColor: color }} />

                  <div className="p-5">

                    {/* Platform badge */}
                    <div className="flex items-start justify-between mb-3">
                      <span
                        className="text-xs font-semibold px-2.5 py-1 rounded-full capitalize"
                        style={{ backgroundColor: `${color}18`, color }}
                      >
                        {post.platform}
                      </span>
                    </div>

                    {/* Variant */}
                    <h3 className="font-semibold text-slate-700 mb-1 text-sm">
                      Variant #{post.variant_number ?? 1}
                    </h3>

                    {/* Content preview or textarea when editing */}
                    {editing === post.id ? (
                      <div>
                        <textarea
                          value={editedContent[post.id] || post.content}
                          onChange={e => setEditedContent(prev => ({
                            ...prev,
                            [post.id]: e.target.value
                          }))}
                          style={{
                            width: "100%",
                            minHeight: "120px",
                            padding: "12px",
                            border: "1.5px solid #0EA5C9",
                            borderRadius: "8px",
                            fontSize: "13px",
                            lineHeight: 1.6,
                            resize: "vertical",
                            outline: "none",
                            fontFamily: "Inter, sans-serif"
                          }}
                        />
                        <div style={{
                          textAlign: "right",
                          fontSize: "11px",
                          color: (editedContent[post.id] || post.content).length > 3000 
                            ? "#DC2626" : "#64748B",
                          marginTop: "4px"
                        }}>
                          {(editedContent[post.id] || post.content).length}/3000
                        </div>
                      </div>
                    ) : (
                      <>
                        <p className="text-sm text-muted line-clamp-3 mb-2">
                          {post.content}
                        </p>

                        {/* Hashtags */}
                        {post.hashtags && post.hashtags.length > 0 && (
                          <div className="flex flex-wrap gap-1.5 mb-2">
                            {post.hashtags.slice(0, 3).map((tag: string) => (
                              <span key={tag} className="text-xs px-2 py-0.5 bg-slate-100 text-muted rounded-full">
                                {tag}
                              </span>
                            ))}
                          </div>
                        )}

                        {/* Media source + badge */}
                        {post.file_name && (
                          <div className="flex flex-wrap items-center gap-2 mb-3">
                            <span className="text-[11px] text-slate-400">
                              Source: {post.file_name}
                            </span>
                            {getMediaBadge(post.file_name) && (
                              <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                                getMediaBadge(post.file_name)!.color
                              }`}>
                                {getMediaBadge(post.file_name)!.label}
                              </span>
                            )}
                            {MEDIA_EXTS.has(post.file_name.split(".").pop()?.toLowerCase() || "") && (
                              <span className="text-[10px] text-cyan-600 font-semibold">
                                ✓ Posts with media
                              </span>
                            )}
                          </div>
                        )}
                      </>
                    )}

                    {/* Approve / Reject */}
                    <div className="flex gap-2 mb-2">
                      <button
                        onClick={() => handleApprove(post.id)}
                        disabled={isCardBusy}
                        className="flex-1 bg-[#16A34A] text-white py-2 rounded-lg text-xs font-medium hover:bg-green-700 transition-colors flex items-center justify-center gap-1 disabled:opacity-50"
                      >
                        {approvingId === post.id ? (
                          <><Loader2 className="w-3.5 h-3.5 animate-spin" /> Approving...</>
                        ) : (
                          <><CheckCircle className="w-3.5 h-3.5" /> Approve</>
                        )}
                      </button>
                      <button
                        onClick={() => handleQuickReject(post.id)}
                        disabled={isCardBusy}
                        className="flex-1 bg-[#DC2626] text-white py-2 rounded-lg text-xs font-medium hover:bg-red-700 transition-colors flex items-center justify-center gap-1 disabled:opacity-50"
                      >
                        <XCircle className="w-3.5 h-3.5" />
                        Reject
                      </button>
                    </div>

                    {/* View Details */}
                    <button
                      onClick={() => router.push(`/approvals/${post.id}`)}
                      disabled={isCardBusy}
                      className="w-full bg-[#1E4D8C] text-white py-2 rounded-lg text-xs font-medium hover:bg-[#0F2044] transition-all duration-200 mb-2 flex items-center justify-center gap-1.5 disabled:opacity-50"
                    >
                      View Details
                      <ArrowRight className="w-3.5 h-3.5" />
                    </button>

                    {/* Platform-specific direct publish — linkedin, twitter, facebook */}
                    {PUBLISH_PLATFORMS[post.platform] && (() => {
                      const meta = PUBLISH_PLATFORMS[post.platform]
                      const publishContent = editing === post.id
                        ? (editedContent[post.id] || post.content)
                        : post.content
                      return (
                        <>
                          {/* Edit button */}
                          {editing !== post.id && (
                            <button
                              onClick={() => {
                                setEditing(post.id)
                                setEditedContent(prev => ({
                                  ...prev,
                                  [post.id]: post.content
                                }))
                              }}
                              style={{
                                width: "100%",
                                padding: "8px",
                                background: "white",
                                color: meta.color,
                                border: `1.5px solid ${meta.color}`,
                                borderRadius: "8px",
                                fontSize: "13px",
                                fontWeight: "500",
                                cursor: "pointer",
                                marginTop: "8px"
                              }}
                            >
                              ✏ Edit Before Publishing
                            </button>
                          )}

                          {/* Token error banner */}
                          {tokenErrors[post.id] && (
                            <div style={{
                              background: "#FEF2F2",
                              border: "1px solid #FECACA",
                              borderRadius: "8px",
                              padding: "10px 14px",
                              fontSize: "12px",
                              color: "#991B1B",
                              marginTop: "8px"
                            }}>
                              ⚠ {meta.label} not configured.{" "}
                              {meta.errorHint} (Settings → Social Platforms).
                            </div>
                          )}

                          {/* Publish button */}
                          <button
                            onClick={() => handlePublish(post.id, publishContent, post.platform)}
                            disabled={publishing === post.id || publishedIds.includes(post.id)}
                            style={{
                              width: "100%",
                              padding: "10px",
                              background: publishedIds.includes(post.id)
                                ? "#16A34A"
                                : publishing === post.id
                                  ? "#64748B"
                                  : meta.color,
                              color: "white",
                              border: "none",
                              borderRadius: "8px",
                              fontSize: "13px",
                              fontWeight: "600",
                              cursor: publishing === post.id ? "not-allowed" : "pointer",
                              display: "flex",
                              alignItems: "center",
                              justifyContent: "center",
                              gap: "6px",
                              marginTop: "8px"
                            }}
                          >
                            {publishedIds.includes(post.id)
                              ? "✓ Published"
                              : publishing === post.id
                                ? "Publishing..."
                                : `Publish to ${meta.label}`}
                          </button>
                        </>
                      )
                    })()}
                  </div>
                </div>
              )
            })}
          </div>
        )}

        {/* Empty state */}
        {!loading && posts.length === 0 && (
          <div className="text-center py-20 bg-white rounded-xl border border-[#E2E8F0]">
            <p className="text-6xl mb-4">🎉</p>
            <h3 className="text-xl font-semibold text-[#1E293B] mb-2">
              All caught up!
            </h3>
            <p className="text-[#64748B] mb-6">
              No posts waiting for review
            </p>
            <button
              onClick={() => router.push("/drive")}
              className="px-6 py-3 bg-[#1E4D8C] text-white rounded-xl font-medium">
              Ingest New Content →
            </button>
          </div>
        )}

        {!loading && posts.length > 0 && filteredPosts.length === 0 && (
          <div className="text-center py-16 bg-white rounded-xl border border-[#E2E8F0]">
            <p className="text-slate-600 font-medium">No pending approvals for this platform.</p>
          </div>
        )}

        {/* Reject Confirmation Modal */}
        {rejectModal && (
          <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm z-50 flex items-center justify-center p-4">
            <div className="bg-white rounded-2xl max-w-md w-full shadow-2xl border border-slate-100 overflow-hidden transform transition-all scale-100">
              <div className="p-6">
                <div className="flex items-center gap-3 mb-4">
                  <div className="w-10 h-10 rounded-full bg-red-50 flex items-center justify-center text-red-500">
                    <XCircle className="w-6 h-6" />
                  </div>
                  <div>
                    <h3 className="text-lg font-semibold text-slate-800">Reject Post</h3>
                    <p className="text-xs text-slate-500">Please provide a reason for rejecting this post.</p>
                  </div>
                </div>

                <div className="space-y-4">
                  <div>
                    <label className="block text-xs font-semibold text-slate-600 uppercase tracking-wider mb-2">Rejection Reason</label>
                    <textarea
                      value={rejectReason}
                      onChange={(e) => setRejectReason(e.target.value)}
                      placeholder="e.g. Needs more focus on the pediatric care updates, check the stats."
                      rows={3}
                      className="w-full text-sm rounded-xl border border-slate-200 p-3 focus:outline-none focus:ring-2 focus:ring-red-500/20 focus:border-red-500 transition-all placeholder:text-slate-400"
                    />
                  </div>
                </div>

                <div className="flex gap-3 mt-6">
                  <button
                    onClick={() => {
                      setRejectModal(null)
                      setRejectReason("Rejected by reviewer")
                    }}
                    disabled={rejectModal.busy}
                    className="flex-1 bg-slate-100 hover:bg-slate-200 text-slate-700 py-2.5 rounded-xl text-xs font-semibold transition-all"
                  >
                    Cancel
                  </button>
                  <button
                    onClick={confirmReject}
                    disabled={rejectModal.busy}
                    className="flex-1 bg-red-600 hover:bg-red-700 text-white py-2.5 rounded-xl text-xs font-semibold shadow-lg shadow-red-600/20 transition-all flex items-center justify-center gap-1.5"
                  >
                    {rejectModal.busy ? (
                      <><Loader2 className="w-4 h-4 animate-spin" /> Rejecting...</>
                    ) : (
                      "Confirm Reject"
                    )}
                  </button>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </DashboardLayout>
  )
}
