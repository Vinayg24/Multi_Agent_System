"use client"

import { useParams, useRouter } from "next/navigation"
import { useState, useEffect } from "react"
import DashboardLayout from "@/components/DashboardLayout"
import toast from "react-hot-toast"
import { getPost, approvePost, rejectPost, publishDirect } from "@/lib/api"
import {
  ArrowLeft, Clock, CheckCircle2, XCircle, Loader2, Send,
  Edit3, Eye, Calendar, Zap, ExternalLink, Copy, Check
} from "lucide-react"

const platformColors: Record<string, string> = {
  linkedin: "#0A66C2", instagram: "#E1306C",
  facebook: "#1877F2", twitter: "#1DA1F2",
}
const platformBg: Record<string, string> = {
  linkedin: "#E8F0F9", instagram: "#FCE4EE",
  facebook: "#E7F0FE", twitter: "#E8F5FD",
}

// Steps: 1=Edit, 2=Preview, 3=Schedule, 4=Publish, 5=Confirm
type Step = 1 | 2 | 3 | 4 | 5

export default function PostDetailPage() {
  const params = useParams()
  const router = useRouter()
  const postId = params.id as string

  const [post, setPost] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [step, setStep] = useState<Step>(1)

  // Step 1 – Edit
  const [editedContent, setEditedContent] = useState("")

  // Step 3 – Schedule
  const [scheduledFor, setScheduledFor] = useState(
    new Date(Date.now() + 3600000).toISOString().slice(0, 16)
  )
  const [publishMode, setPublishMode] = useState<"schedule" | "now">("now")

  // Step 4 – Publishing
  const [publishing, setPublishing] = useState(false)
  const [publishResult, setPublishResult] = useState<any>(null)

  // Reject modal
  const [showRejectModal, setShowRejectModal] = useState(false)
  const [rejectReason, setRejectReason] = useState("")
  const [rejecting, setRejecting] = useState(false)

  // Copy state
  const [copied, setCopied] = useState(false)

  useEffect(() => { fetchPost() }, [postId])

  async function fetchPost() {
    setLoading(true)
    try {
      const data = await getPost(postId)
      if (data && data.post) {
        setPost(data.post)
        setEditedContent(data.post.content || "")
      } else {
        setPost(data)
        setEditedContent(data.content || "")
      }
    } catch (err: any) {
      toast.error(err.message || "Failed to load post")
    } finally {
      setLoading(false)
    }
  }

  async function handlePublish() {
    setPublishing(true)
    setPublishResult(null)
    try {
      const platform = post?.platform || "linkedin"
      let result: any

      if (platform === "linkedin") {
        // Direct publish via new endpoint
        result = await publishDirect(postId, {
          edited_content: editedContent !== post.content ? editedContent : undefined,
          scheduled_for: publishMode === "schedule" ? new Date(scheduledFor).toISOString() : undefined,
        })
      } else {
        // Use approve + n8n for other platforms
        result = await approvePost(postId, new Date(scheduledFor).toISOString())
        result = { success: true, message: result.message, state: "scheduled" }
      }

      setPublishResult(result)

      if (result.success) {
        try {
          const confetti = (await import("canvas-confetti")).default
          confetti({ particleCount: 120, spread: 70, colors: ["#16A34A", "#0EA5C9", "#1E4D8C"] })
        } catch {}
        sessionStorage.setItem("posts_updated_at", Date.now().toString())
        setStep(5)
        toast.success("Post published successfully!", { duration: 4000 })
      } else {
        toast.error(result.error || result.message || "Publishing failed")
      }
    } catch (err: any) {
      const msg = err.message || "Publishing failed"
      setPublishResult({ success: false, error: msg })
      toast.error(msg)
    } finally {
      setPublishing(false)
    }
  }

  async function handleReject() {
    if (!rejectReason.trim()) { toast.error("Please provide a rejection reason"); return }
    setRejecting(true)
    try {
      await rejectPost(postId, rejectReason.trim())
      toast.success("Post rejected")
      sessionStorage.setItem("posts_updated_at", Date.now().toString())
      setShowRejectModal(false)
      setTimeout(() => router.push("/approvals"), 1500)
    } catch (err: any) {
      toast.error(err.message || "Failed to reject post")
    } finally {
      setRejecting(false)
    }
  }

  function handleCopyContent() {
    navigator.clipboard.writeText(editedContent)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  /* ─── Loading / not found ──────────────────────────────────────────── */
  if (loading) {
    return (
      <DashboardLayout>
        <div className="flex items-center justify-center h-64">
          <Loader2 className="w-8 h-8 animate-spin text-[#1E4D8C]" />
        </div>
      </DashboardLayout>
    )
  }

  if (!post) {
    return (
      <DashboardLayout>
        <div className="flex flex-col items-center justify-center h-64 gap-4">
          <XCircle className="w-12 h-12 text-red-400" />
          <p className="text-[#64748B]">Post not found</p>
          <button
            onClick={() => router.push("/approvals")}
            className="px-4 py-2 bg-[#1E4D8C] text-white rounded-lg text-sm hover:bg-[#0F2044] transition-colors"
          >
            ← Back to Approvals
          </button>
        </div>
      </DashboardLayout>
    )
  }

  const platform = post.platform || "linkedin"
  const color = platformColors[platform] || "#1E4D8C"
  const bg = platformBg[platform] || "#F1F5F9"
  const isPending = ["pending_review", "draft", "approved"].includes(post.current_state || post.status || "")
  const isPublished = (post.current_state || post.status) === "published"
  const isScheduled = (post.current_state || post.status) === "scheduled"
  const isRejected = (post.current_state || post.status) === "rejected"
  const isReadOnly = isPublished || isScheduled || isRejected
  const stateLabel = (post.current_state || post.status || "unknown").replace(/_/g, " ")

  const STEPS = [
    { n: 1, icon: Edit3, label: "Edit" },
    { n: 2, icon: Eye, label: "Preview" },
    { n: 3, icon: Calendar, label: "Schedule" },
    { n: 4, icon: Zap, label: "Publish" },
    { n: 5, icon: CheckCircle2, label: "Confirm" },
  ]

  return (
    <DashboardLayout>
      <div className="max-w-3xl mx-auto space-y-6">

        {/* Back */}
        <button
          onClick={() => router.push("/approvals")}
          className="flex items-center gap-2 text-[#64748B] hover:text-[#1E293B] transition-colors text-sm font-medium"
        >
          <ArrowLeft className="w-4 h-4" /> Back to Approvals
        </button>

        {/* Step indicator — only show for pending posts in pipeline */}
        {!isReadOnly && (isPending || step > 1) && step < 5 && (
          <div className="bg-white rounded-xl border border-[#E2E8F0] px-6 py-4">
            <div className="flex items-center justify-between">
              {STEPS.filter(s => s.n <= 4).map((s, idx) => {
                const Icon = s.icon
                const isActive = step === s.n
                const isDone = step > s.n
                return (
                  <div key={s.n} className="flex items-center gap-2 flex-1">
                    <div className="flex items-center gap-2">
                      <div
                        className={`w-8 h-8 rounded-full flex items-center justify-center text-xs font-bold transition-colors ${
                          isDone ? "bg-green-500 text-white"
                          : isActive ? "text-white"
                          : "bg-slate-100 text-slate-400"
                        }`}
                        style={isActive ? { backgroundColor: color } : {}}
                      >
                        {isDone ? <Check className="w-4 h-4" /> : <Icon className="w-4 h-4" />}
                      </div>
                      <span className={`text-xs font-medium hidden sm:block ${isActive ? "text-slate-800" : isDone ? "text-green-600" : "text-slate-400"}`}>
                        {s.label}
                      </span>
                    </div>
                    {idx < 3 && <div className={`flex-1 h-0.5 mx-2 ${step > s.n ? "bg-green-400" : "bg-slate-200"}`} />}
                  </div>
                )
              })}
            </div>
          </div>
        )}

        {/* Main card */}
        <div className="bg-white rounded-2xl border border-[#E2E8F0] shadow-sm overflow-hidden">
          <div className="h-1.5" style={{ backgroundColor: color }} />

          <div className="p-8">
            {/* Header */}
            <div className="flex items-center gap-4 mb-6">
              <div className="w-12 h-12 rounded-xl flex items-center justify-center font-bold text-lg" style={{ backgroundColor: bg, color }}>
                {platform[0].toUpperCase()}
              </div>
              <div className="flex-1 min-w-0">
                <h1 className="text-xl font-bold text-[#1E293B] capitalize">{platform} Post</h1>
                <p className="text-sm text-[#64748B] mt-0.5">Variant {post.variant_number ?? 1}</p>
              </div>
              <span className={`px-3 py-1.5 rounded-full text-xs font-semibold uppercase tracking-wide ${
                isPending ? "bg-amber-100 text-amber-800"
                : isPublished ? "bg-green-100 text-green-800"
                : "bg-slate-100 text-slate-600"
              }`}>
                {stateLabel}
              </span>
            </div>

            {/* Metadata */}
            <div className="flex flex-wrap gap-2 mb-5">
              {post.suggested_time && (
                <span className="flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-medium bg-slate-100 text-slate-600">
                  <Clock className="w-3 h-3" />
                  Suggested: {new Date(post.suggested_time).toLocaleString()}
                </span>
              )}
              {post.phi_detected !== undefined && (
                <span className={`px-2.5 py-1 rounded-full text-xs font-medium ${post.phi_detected ? "bg-red-100 text-red-700" : "bg-green-100 text-green-700"}`}>
                  PHI: {post.phi_detected ? "⚠ Detected" : "✓ Clear"}
                </span>
              )}
            </div>

            {/* Status Banner */}
            {isReadOnly && (
              <div className={`mb-6 p-4 rounded-xl border flex items-center gap-3 ${
                isPublished ? "bg-green-50 border-green-200" :
                isScheduled ? "bg-blue-50 border-blue-200" :
                "bg-red-50 border-red-200"
              }`}>
                {isPublished && (
                  <>
                    <CheckCircle2 className="w-5 h-5 text-green-600 flex-shrink-0" />
                    <div>
                      <p className="font-semibold text-green-800">This post has been published successfully.</p>
                      {post.platform_post_id && (
                        <p className="text-xs text-green-600 mt-0.5 font-mono">ID: {post.platform_post_id}</p>
                      )}
                      {post.published_at && (
                        <p className="text-xs text-green-600">{new Date(post.published_at).toLocaleString()}</p>
                      )}
                    </div>
                  </>
                )}
                {isScheduled && (
                  <>
                    <Loader2 className="w-5 h-5 text-blue-600 animate-spin flex-shrink-0" />
                    <div>
                      <p className="font-semibold text-blue-800">This post is scheduled for publishing.</p>
                      {post.scheduled_for && (
                        <p className="text-xs text-blue-600 mt-0.5">Scheduled for: {new Date(post.scheduled_for).toLocaleString()}</p>
                      )}
                    </div>
                  </>
                )}
                {isRejected && (
                  <>
                    <XCircle className="w-5 h-5 text-red-600 flex-shrink-0" />
                    <div>
                      <p className="font-semibold text-red-800">This post has been rejected.</p>
                      {post.rejection_reason && (
                        <p className="text-xs text-red-600 mt-0.5">Reason: {post.rejection_reason}</p>
                      )}
                    </div>
                  </>
                )}
              </div>
            )}

            {isReadOnly ? (
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <h2 className="font-semibold text-slate-700">Post Content</h2>
                  <button onClick={handleCopyContent} className="flex items-center gap-1.5 text-xs text-slate-500 hover:text-slate-700 transition-colors">
                    {copied ? <><Check className="w-3.5 h-3.5 text-green-500" /> Copied!</> : <><Copy className="w-3.5 h-3.5" /> Copy</>}
                  </button>
                </div>
                <div className="w-full p-4 border border-[#E2E8F0] rounded-xl text-sm bg-slate-50 text-slate-700 leading-relaxed whitespace-pre-wrap">
                  {editedContent}
                </div>
                {/* Hashtags */}
                {post.hashtags?.length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {post.hashtags.map((tag: string, i: number) => (
                      <span key={i} className="px-3 py-1 rounded-full text-xs font-medium" style={{ backgroundColor: bg, color }}>{tag}</span>
                    ))}
                  </div>
                )}
                <div className="flex gap-3 pt-4 border-t border-slate-100">
                  <button
                    onClick={() => router.push("/content/posts")}
                    className="flex-1 py-3 bg-[#1E4D8C] text-white rounded-xl font-medium hover:bg-[#0F2044] transition-colors text-center"
                  >
                    Back to Posts
                  </button>
                </div>
              </div>
            ) : (
              <>
                {/* ─── STEP 5: Confirm ─────────────────────────────────── */}
                {step === 5 && publishResult?.success && (
                  <div className="space-y-4">
                    <div className="p-6 bg-green-50 border border-green-200 rounded-xl">
                      <div className="flex items-center gap-3 mb-3">
                        <CheckCircle2 className="w-8 h-8 text-green-600" />
                        <div>
                          <p className="font-bold text-green-800 text-lg">Published Successfully!</p>
                          <p className="text-green-700 text-sm capitalize">{platform} · {new Date().toLocaleString()}</p>
                        </div>
                      </div>
                      {publishResult.platform_post_id && (
                        <p className="text-xs text-green-700 mt-2">Platform Post ID: <span className="font-mono">{publishResult.platform_post_id}</span></p>
                      )}
                      {publishResult.post_url && (
                        <a
                          href={publishResult.post_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="mt-3 inline-flex items-center gap-2 text-sm text-[#0A66C2] font-medium hover:underline"
                        >
                          <ExternalLink className="w-4 h-4" /> View on LinkedIn
                        </a>
                      )}
                    </div>
                    <div className="flex gap-3">
                      <button
                        onClick={() => router.push("/approvals")}
                        className="flex-1 py-3 bg-[#1E4D8C] text-white rounded-xl font-medium hover:bg-[#0F2044] transition-colors"
                      >
                        Back to Approvals
                      </button>
                      <button
                        onClick={() => router.push("/content/posts")}
                        className="flex-1 py-3 border border-[#E2E8F0] text-slate-600 rounded-xl font-medium hover:bg-slate-50 transition-colors"
                      >
                        View All Posts
                      </button>
                    </div>
                  </div>
                )}

                {/* ─── STEP 1: Edit ─────────────────────────────────────── */}
                {step === 1 && (
                  <div className="space-y-4">
                    <div className="flex items-center justify-between">
                      <h2 className="font-semibold text-slate-700">Edit Content</h2>
                      <button onClick={handleCopyContent} className="flex items-center gap-1.5 text-xs text-slate-500 hover:text-slate-700 transition-colors">
                        {copied ? <><Check className="w-3.5 h-3.5 text-green-500" /> Copied!</> : <><Copy className="w-3.5 h-3.5" /> Copy</>}
                      </button>
                    </div>
                    <textarea
                      value={editedContent}
                      onChange={e => setEditedContent(e.target.value)}
                      rows={10}
                      className="w-full p-4 border border-[#E2E8F0] rounded-xl text-sm resize-none focus:outline-none focus:ring-2 focus:ring-[#0EA5C9]/30 focus:border-[#0EA5C9] transition-all leading-relaxed"
                    />
                    <div className="flex items-center justify-between text-xs text-slate-400">
                      <span>{editedContent.length} characters</span>
                      {editedContent !== post.content && (
                        <span className="text-amber-600 font-medium">● Content modified</span>
                      )}
                    </div>
                    {/* Hashtags */}
                    {post.hashtags?.length > 0 && (
                      <div className="flex flex-wrap gap-2">
                        {post.hashtags.map((tag: string, i: number) => (
                          <span key={i} className="px-3 py-1 rounded-full text-xs font-medium" style={{ backgroundColor: bg, color }}>{tag}</span>
                        ))}
                      </div>
                    )}
                    <div className="flex gap-3 pt-2 border-t border-slate-100">
                      {isPending && (
                        <button
                          onClick={() => setShowRejectModal(true)}
                          className="flex-1 py-2.5 border border-red-200 text-red-600 rounded-xl text-sm font-medium hover:bg-red-50 transition-colors"
                        >
                          Reject
                        </button>
                      )}
                      <button
                        onClick={() => setStep(2)}
                        className="flex-1 py-3 text-white rounded-xl font-semibold text-sm transition-colors"
                        style={{ backgroundColor: color }}
                      >
                        Preview →
                      </button>
                    </div>
                  </div>
                )}

                {/* ─── STEP 2: Preview ──────────────────────────────────── */}
                {step === 2 && (
                  <div className="space-y-4">
                    <h2 className="font-semibold text-slate-700">Preview</h2>
                    {/* Social post mock */}
                    <div className="border border-[#E2E8F0] rounded-xl p-5 bg-[#F8FAFC]">
                      <div className="flex items-center gap-3 mb-4">
                        <div className="w-10 h-10 rounded-full flex items-center justify-center text-white font-bold text-sm" style={{ backgroundColor: color }}>
                          {platform[0].toUpperCase()}
                        </div>
                        <div>
                          <p className="font-semibold text-sm text-slate-800">HelloHospital</p>
                          <p className="text-xs text-slate-400 capitalize">{platform} · Just now</p>
                        </div>
                      </div>
                      <p className="text-sm text-slate-700 leading-relaxed whitespace-pre-wrap">{editedContent}</p>
                      {post.hashtags?.length > 0 && (
                        <p className="mt-3 text-sm" style={{ color }}>
                          {post.hashtags.map((t: string) => t.startsWith("#") ? t : `#${t}`).join(" ")}
                        </p>
                      )}
                    </div>
                    <div className="flex gap-3 pt-2 border-t border-slate-100">
                      <button onClick={() => setStep(1)} className="flex-1 py-2.5 border border-[#E2E8F0] text-slate-600 rounded-xl text-sm font-medium hover:bg-slate-50 transition-colors">
                        ← Back to Edit
                      </button>
                      <button
                        onClick={() => setStep(3)}
                        className="flex-1 py-3 text-white rounded-xl font-semibold text-sm"
                        style={{ backgroundColor: color }}
                      >
                        Schedule →
                      </button>
                    </div>
                  </div>
                )}

                {/* ─── STEP 3: Schedule ─────────────────────────────────── */}
                {step === 3 && (
                  <div className="space-y-5">
                    <h2 className="font-semibold text-slate-700">Schedule Publishing</h2>
                    <div className="grid grid-cols-2 gap-3">
                      {[
                        { value: "now", label: "Publish Now", desc: "Immediately publish to " + platform },
                        { value: "schedule", label: "Schedule", desc: "Pick a future date/time" },
                      ].map(opt => (
                        <button
                          key={opt.value}
                          onClick={() => setPublishMode(opt.value as any)}
                          className={`p-4 rounded-xl border-2 text-left transition-all ${
                            publishMode === opt.value
                              ? "border-[#1E4D8C] bg-blue-50"
                              : "border-[#E2E8F0] hover:border-slate-300"
                          }`}
                        >
                          <p className="font-semibold text-sm text-slate-800">{opt.label}</p>
                          <p className="text-xs text-slate-500 mt-0.5">{opt.desc}</p>
                        </button>
                      ))}
                    </div>
                    {publishMode === "schedule" && (
                      <div>
                        <label className="block text-sm font-medium text-slate-700 mb-2">Publish Date & Time</label>
                        <input
                          type="datetime-local"
                          value={scheduledFor}
                          onChange={e => setScheduledFor(e.target.value)}
                          className="w-full p-3 border border-[#E2E8F0] rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-[#0EA5C9]/30 focus:border-[#0EA5C9] transition-all"
                        />
                      </div>
                    )}
                    <div className="flex gap-3 pt-2 border-t border-slate-100">
                      <button onClick={() => setStep(2)} className="flex-1 py-2.5 border border-[#E2E8F0] text-slate-600 rounded-xl text-sm font-medium hover:bg-slate-50 transition-colors">
                        ← Preview
                      </button>
                      <button
                        onClick={() => setStep(4)}
                        className="flex-1 py-3 text-white rounded-xl font-semibold text-sm"
                        style={{ backgroundColor: color }}
                      >
                        Review & Publish →
                      </button>
                    </div>
                  </div>
                )}

                {/* ─── STEP 4: Publish ──────────────────────────────────── */}
                {step === 4 && (
                  <div className="space-y-5">
                    <h2 className="font-semibold text-slate-700">Ready to Publish</h2>
                    <div className="bg-[#F8FAFC] rounded-xl p-5 border border-[#E2E8F0] space-y-3">
                      <div className="flex justify-between text-sm">
                        <span className="text-slate-500">Platform</span>
                        <span className="font-medium capitalize text-slate-800">{platform}</span>
                      </div>
                      <div className="flex justify-between text-sm">
                        <span className="text-slate-500">Timing</span>
                        <span className="font-medium text-slate-800">
                          {publishMode === "now" ? "Immediately" : new Date(scheduledFor).toLocaleString()}
                        </span>
                      </div>
                      <div className="flex justify-between text-sm">
                        <span className="text-slate-500">Content</span>
                        <span className="font-medium text-slate-800">{editedContent.length} characters</span>
                      </div>
                      {editedContent !== post.content && (
                        <div className="flex justify-between text-sm">
                          <span className="text-slate-500">Changes</span>
                          <span className="text-amber-600 font-medium">Content edited</span>
                        </div>
                      )}
                    </div>

                    {/* Content preview snippet */}
                    <div className="bg-white border border-[#E2E8F0] rounded-xl p-4">
                      <p className="text-xs text-slate-400 mb-2 uppercase tracking-wider font-medium">Content Preview</p>
                      <p className="text-sm text-slate-700 line-clamp-3 leading-relaxed">{editedContent}</p>
                    </div>

                    {/* Publish error */}
                    {publishResult && !publishResult.success && (
                      <div className="p-4 bg-red-50 border border-red-200 rounded-xl flex items-start gap-3">
                        <XCircle className="w-5 h-5 text-red-500 flex-shrink-0 mt-0.5" />
                        <p className="text-sm text-red-700">{publishResult.error || publishResult.message}</p>
                      </div>
                    )}

                    <div className="flex gap-3 pt-2 border-t border-slate-100">
                      <button onClick={() => setStep(3)} disabled={publishing} className="flex-1 py-2.5 border border-[#E2E8F0] text-slate-600 rounded-xl text-sm font-medium hover:bg-slate-50 transition-colors disabled:opacity-50">
                        ← Schedule
                      </button>
                      <button
                        onClick={handlePublish}
                        disabled={publishing}
                        className="flex-1 py-3 text-white rounded-xl font-semibold text-sm flex items-center justify-center gap-2 transition-all disabled:opacity-70"
                        style={{ backgroundColor: "#16A34A" }}
                      >
                        {publishing ? (
                          <><Loader2 className="w-4 h-4 animate-spin" /> Publishing…</>
                        ) : (
                          <><Send className="w-4 h-4" /> Publish Now</>
                        )}
                      </button>
                    </div>
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      </div>

      {/* Reject modal */}
      {showRejectModal && (
        <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4" onClick={() => setShowRejectModal(false)}>
          <div className="bg-white rounded-2xl p-6 w-full max-w-md shadow-2xl" onClick={e => e.stopPropagation()}>
            <h3 className="text-lg font-bold text-[#1E293B] mb-1">Reject Post</h3>
            <p className="text-sm text-[#64748B] mb-4">Please explain why this post is being rejected.</p>
            <textarea
              value={rejectReason}
              onChange={e => setRejectReason(e.target.value)}
              placeholder="e.g. Content needs revision — PHI risk in paragraph 2"
              className="w-full h-32 p-4 border border-[#E2E8F0] rounded-xl text-sm resize-none focus:outline-none focus:ring-2 focus:ring-red-300 focus:border-[#DC2626] transition-all mb-4"
              autoFocus
            />
            <div className="flex gap-3">
              <button
                onClick={() => { setShowRejectModal(false); setRejectReason("") }}
                className="flex-1 py-2.5 border border-[#E2E8F0] rounded-xl text-sm text-[#64748B] hover:bg-slate-50 transition-colors"
              >
                Cancel
              </button>
              <button
                onClick={handleReject}
                disabled={rejecting || !rejectReason.trim()}
                className="flex-1 py-2.5 bg-[#DC2626] text-white rounded-xl text-sm font-medium disabled:opacity-50 hover:bg-red-700 transition-colors"
              >
                {rejecting ? "Rejecting…" : "Confirm Reject"}
              </button>
            </div>
          </div>
        </div>
      )}
    </DashboardLayout>
  )
}
