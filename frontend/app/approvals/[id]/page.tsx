"use client"

import { useState, useEffect } from "react"
import { useRouter, useParams } from "next/navigation"
import DashboardLayout from "@/components/DashboardLayout"
import { ArrowLeft, CheckCircle, XCircle, Send, Loader2 } from "lucide-react"
import toast from "react-hot-toast"
import { publishDirect, approvePost, rejectPost, apiFetch } from "@/lib/api"

const platformColors: Record<string, string> = {
  linkedin: "#0A66C2",
  instagram: "#E1306C",
  facebook: "#1877F2",
  twitter: "#1DA1F2",
}

export default function ApprovalDetailPage() {
  const router = useRouter()
  const params = useParams()
  const postId = params.id as string
  const [post, setPost] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [publishing, setPublishing] = useState(false)

  const status = post?.current_state || post?.status || ""
  const isReadOnly = ["published", "scheduled", "rejected"].includes(status)

  useEffect(() => {
    fetchPost()
  }, [postId])

  const fetchPost = async () => {
    try {
      const data = await apiFetch(`/api/v1/posts/${postId}`)
      if (data && data.post) {
        setPost(data.post)
      } else {
        setPost(data)
      }
    } catch (error) {
      toast.error("Failed to load post details")
      router.push("/approvals")
    } finally {
      setLoading(false)
    }
  }

  const handleApprove = async () => {
    try {
      await approvePost(postId, new Date().toISOString())
      toast.success("Post approved successfully!")
      sessionStorage.setItem("posts_updated_at", Date.now().toString())
      router.push("/published")
    } catch (error) {
      toast.error("Failed to approve post")
    }
  }

  const handleReject = async () => {
    try {
      await rejectPost(postId, "Rejected from detail page")
      toast.success("Post rejected")
      sessionStorage.setItem("posts_updated_at", Date.now().toString())
      router.push("/approvals")
    } catch (error) {
      toast.error("Failed to reject post")
    }
  }

  const handlePublish = async () => {
    setPublishing(true)
    try {
      const result = await publishDirect(postId, { edited_content: post.content })
      if (result.success) {
        toast.success("Post published to LinkedIn! 🎉")
        sessionStorage.setItem("posts_updated_at", Date.now().toString())
        router.push("/published")
      } else {
        toast.error(result.error || "Failed to publish to LinkedIn")
      }
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : "Failed to publish to LinkedIn"
      toast.error(message)
    } finally {
      setPublishing(false)
    }
  }

  if (loading) {
    return (
      <DashboardLayout>
        <div className="flex items-center justify-center py-12">
          <Loader2 className="w-8 h-8 animate-spin text-primary" />
        </div>
      </DashboardLayout>
    )
  }

  if (!post) {
    return (
      <DashboardLayout>
        <div className="text-center py-12">
          <p className="text-muted">Post not found</p>
        </div>
      </DashboardLayout>
    )
  }

  return (
    <DashboardLayout>
      <div className="space-y-6">
        {/* Header */}
        <div className="flex items-center gap-4">
          <button
            onClick={() => router.push("/approvals")}
            className="p-2 hover:bg-page-bg rounded-lg transition-colors"
          >
            <ArrowLeft className="w-5 h-5" />
          </button>
          <div>
            <h1 className="text-[22px] font-bold text-[#0F2044]">Post Details</h1>
            <p className="text-sm text-muted">Review post content before approval</p>
          </div>
        </div>

        {/* Post details card */}
        <div className="bg-white rounded-xl shadow-sm border border-[#E2E8F0] overflow-hidden">
          {/* Top colored strip */}
          <div className="h-2" style={{ backgroundColor: platformColors[post.platform] || "#1E4D8C" }} />
          
          <div className="p-6">
            {/* Platform badge */}
            <div className="flex items-center justify-between mb-4">
              <span className="text-sm font-medium px-3 py-1 rounded-full text-capitalize" style={{ 
                backgroundColor: `${platformColors[post.platform] || "#1E4D8C"}20`, 
                color: platformColors[post.platform] || "#1E4D8C"
              }}>
                {post.platform}
              </span>
              <span className={`text-sm font-medium px-3 py-1 rounded-full uppercase ${
                post.status === "approved" ? "bg-green-100 text-green-800" :
                post.status === "published" ? "bg-green-100 text-green-800" :
                post.status === "scheduled" ? "bg-blue-100 text-blue-800" :
                post.status === "rejected" ? "bg-red-100 text-red-800" :
                "bg-yellow-100 text-yellow-800"
              }`}>
                {post.status?.replace("_", " ")}
              </span>
            </div>

            {/* Status Banner */}
            {isReadOnly && (
              <div className={`mb-6 p-4 rounded-xl border flex items-center gap-3 ${
                post.status === "published" ? "bg-green-50 border-green-200" :
                post.status === "scheduled" ? "bg-blue-50 border-blue-200" :
                "bg-red-50 border-red-200"
              }`}>
                {post.status === "published" && (
                  <>
                    <CheckCircle className="w-5 h-5 text-green-600 flex-shrink-0" />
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
                {post.status === "scheduled" && (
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
                {post.status === "rejected" && (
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

            {/* Variant number */}
            <div className="mb-4">
              <span className="text-sm text-muted">Variant #{post.variant_number}</span>
            </div>

            {/* Content */}
            <div className="mb-4">
              <h3 className="text-sm font-medium text-slate-700 mb-2">Content</h3>
              <p className="text-sm text-muted bg-page-bg p-4 rounded-lg whitespace-pre-wrap">
                {post.content}
              </p>
            </div>

            {/* Hashtags */}
            {post.hashtags && post.hashtags.length > 0 && (
              <div className="mb-4">
                <h3 className="text-sm font-medium text-slate-700 mb-2">Hashtags</h3>
                <div className="flex flex-wrap gap-2">
                  {post.hashtags.map((tag: string) => (
                    <span
                      key={tag}
                      className="text-sm px-3 py-1 bg-slate-100 text-muted rounded-full"
                    >
                      {tag}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {/* Metadata */}
            <div className="grid grid-cols-2 gap-4 mb-6">
              <div>
                <h3 className="text-sm font-medium text-slate-700 mb-1">Created At</h3>
                <p className="text-sm text-muted">
                  {post.created_at ? new Date(post.created_at).toLocaleString() : "N/A"}
                </p>
              </div>
              <div>
                <h3 className="text-sm font-medium text-slate-700 mb-1">Character Count</h3>
                <p className="text-sm text-muted">{post.character_count || 0}</p>
              </div>
            </div>

            {/* Action buttons */}
            {!isReadOnly ? (
              <>
                <div className="flex gap-3">
                  <button
                    onClick={handleApprove}
                    className="flex-1 bg-success text-white py-3 rounded-lg text-sm font-medium hover:bg-green-600 transition-colors flex items-center justify-center gap-2"
                  >
                    <CheckCircle className="w-4 h-4" />
                    Approve
                  </button>
                  <button
                    onClick={handleReject}
                    className="flex-1 bg-danger text-white py-3 rounded-lg text-sm font-medium hover:bg-red-600 transition-colors flex items-center justify-center gap-2"
                  >
                    <XCircle className="w-4 h-4" />
                    Reject
                  </button>
                </div>

                {/* Publish to LinkedIn - only for LinkedIn posts */}
                {post.platform === "linkedin" && (
                  <button
                    onClick={handlePublish}
                    disabled={publishing}
                    className="w-full mt-3 flex items-center justify-center gap-2 py-3 rounded-lg text-sm font-medium text-white transition-all duration-200 disabled:opacity-60 disabled:cursor-not-allowed"
                    style={{ backgroundColor: "#0A66C2" }}
                  >
                    {publishing ? (
                      <><Loader2 className="w-4 h-4 animate-spin" /> Publishing…</>
                    ) : (
                      <><Send className="w-4 h-4" /> Publish to LinkedIn</>
                    )}
                  </button>
                )}
              </>
            ) : (
              <button
                onClick={() => router.push("/approvals")}
                className="w-full py-3 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-lg text-sm font-medium transition-colors"
              >
                Back to Approvals
              </button>
            )}
          </div>
        </div>
      </div>
    </DashboardLayout>
  )
}
