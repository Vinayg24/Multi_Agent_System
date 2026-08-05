"use client"

import { useState, useEffect, useCallback } from "react"
import { useRouter } from "next/navigation"
import DashboardLayout from "@/components/DashboardLayout"
import { getPosts, tokenStore } from "@/lib/api"
import toast from "react-hot-toast"
import { FileText, Eye, Sparkles, RefreshCw, Loader2 } from "lucide-react"

const statusColors: Record<string, string> = {
  pending_review: "bg-amber-100 text-amber-800",
  approved: "bg-blue-100 text-blue-800",
  published: "bg-green-100 text-green-800",
  rejected: "bg-red-100 text-red-800",
  draft: "bg-slate-100 text-slate-800",
  scheduled: "bg-indigo-100 text-indigo-800",
}

export default function PostsPage() {
  const router = useRouter()
  const [posts, setPosts] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  const [statusFilter, setStatusFilter] = useState("all")
  const [platformFilter, setPlatformFilter] = useState("all")

  async function getToken(): Promise<string | null> {
    return tokenStore.get()
  }

  async function fetchPosts() {
    setLoading(true)
    try {
      const token = await getToken()
      const params = new URLSearchParams()
      if (statusFilter !== "all") params.append("status", statusFilter)
      if (platformFilter !== "all") params.append("platform", platformFilter)
      params.append("limit", "100")
      
      const API_URL = {
        toString: () => {
          if (typeof window === "undefined") return "http://fastapi:8000"
          const publicUrl = process.env.NEXT_PUBLIC_API_URL
          if (publicUrl && !publicUrl.includes("fastapi")) return publicUrl
          return `http://${window.location.hostname}:8000`
        }
      } as unknown as string
      const resp = await fetch(
        `${API_URL}/api/v1/posts?${params.toString()}`,
        { headers: { "Authorization": `Bearer ${token}` } }
      )
      
      if (resp.ok) {
        const data = await resp.json()
        setPosts(Array.isArray(data) ? data : [])
      } else {
        setPosts([])
      }
    } catch {
      setPosts([])
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchPosts()
    const handleFocus = () => fetchPosts()
    window.addEventListener("focus", handleFocus)
    return () => window.removeEventListener("focus", handleFocus)
  }, [statusFilter, platformFilter])

  const filteredPosts = posts.filter(post => {
    const statusMatch = statusFilter === "all" || statusFilter === "All" || post.status?.toLowerCase() === statusFilter.toLowerCase()
    const platformMatch = platformFilter === "all" || platformFilter === "All" || post.platform?.toLowerCase() === platformFilter.toLowerCase()
    return statusMatch && platformMatch
  })

  return (
    <DashboardLayout>
      <div className="space-y-6">
        {/* Page title with action button */}
        <div className="flex items-center justify-between bg-white p-6 rounded-2xl border border-border shadow-sm">
          <div>
            <h1 className="text-[22px] font-bold text-[#0F2044]">Content Posts</h1>
            <p className="text-xs text-muted mt-1">Review all social media posts and platform drafts</p>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => fetchPosts()}
              disabled={loading}
              className="p-2.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-600 transition-all disabled:opacity-50"
              title="Refresh list"
            >
              <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} />
            </button>
            <button
              onClick={() => router.push("/content/generate")}
              className="flex items-center gap-2 px-5 py-2.5 bg-gradient-to-r from-[#1E4D8C] to-[#0EA5C9] text-white rounded-xl text-sm font-semibold hover:shadow-lg transition-all duration-200 min-h-[40px]"
            >
              <Sparkles className="w-4 h-4" />
              Generate AI Post
            </button>
          </div>
        </div>

        {/* Filters */}
        <div className="flex flex-wrap gap-4">
          <div className="flex items-center gap-2">
            <label className="text-sm font-medium text-[#1E293B]">Status:</label>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="px-4 py-2 border border-[#E2E8F0] rounded-lg focus:outline-none focus:ring-2 focus:ring-[#1E4D8C]"
            >
              <option value="all">All</option>
              <option value="pending_review">Pending Review</option>
              <option value="approved">Approved</option>
              <option value="scheduled">Scheduled</option>
              <option value="published">Published</option>
              <option value="rejected">Rejected</option>
            </select>
          </div>

          <div className="flex items-center gap-2">
            <label className="text-sm font-medium text-[#1E293B]">Platform:</label>
            <select
              value={platformFilter}
              onChange={(e) => setPlatformFilter(e.target.value)}
              className="px-4 py-2 border border-[#E2E8F0] rounded-lg focus:outline-none focus:ring-2 focus:ring-[#1E4D8C]"
            >
              <option value="all">All</option>
              <option value="linkedin">LinkedIn</option>
              <option value="instagram">Instagram</option>
              <option value="facebook">Facebook</option>
              <option value="twitter">Twitter</option>
            </select>
          </div>
        </div>

        {/* Table */}
        <div className="bg-white rounded-xl shadow-sm p-6 border border-[#E2E8F0]">
          {loading ? (
            <div className="flex flex-col items-center justify-center py-12">
              <Loader2 className="w-8 h-8 text-blue-500 animate-spin mb-3" />
              <p className="text-slate-500 text-sm">Loading posts...</p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead>
                  <tr className="border-b border-[#E2E8F0] bg-page-bg">
                    <th className="px-6 py-3 text-left text-xs uppercase text-muted font-semibold tracking-wider">Title/Content</th>
                    <th className="px-6 py-3 text-left text-xs uppercase text-muted font-semibold tracking-wider">Platform</th>
                    <th className="px-6 py-3 text-left text-xs uppercase text-muted font-semibold tracking-wider">Status</th>
                    <th className="px-6 py-3 text-left text-xs uppercase text-muted font-semibold tracking-wider">Created</th>
                    <th className="px-6 py-3 text-left text-xs uppercase text-muted font-semibold tracking-wider">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredPosts.map((post) => {
                    const postStatus = post.status || "draft"
                    const createdDate = post.created_at ? new Date(post.created_at).toLocaleDateString() : "-"
                    return (
                      <tr key={post.id} className="border-b border-[#E2E8F0] hover:bg-page-bg transition-colors">
                        <td className="px-6 py-4">
                          <div className="flex items-center gap-3">
                            <div className="p-2 bg-[#F8FAFC] rounded-lg">
                              <FileText className="w-5 h-5 text-[#64748B]" />
                            </div>
                            <div>
                              <p className="font-medium text-[#1E293B] line-clamp-1 max-w-md">
                                {post.content?.slice(0, 50)}...
                              </p>
                              <p className="text-xs text-[#64748B] line-clamp-1 max-w-md">
                                {post.content}
                              </p>
                            </div>
                          </div>
                        </td>
                        <td className="px-6 py-4">
                          <span className="capitalize text-sm text-slate-700">{post.platform}</span>
                        </td>
                        <td className="px-6 py-4">
                          <span className={`inline-flex items-center px-3 py-1 rounded-full text-xs font-medium ${statusColors[postStatus] || "bg-slate-100 text-slate-800"}`}>
                            {postStatus.replace("_", " ")}
                          </span>
                        </td>
                        <td className="px-6 py-4 text-sm text-muted">
                          {createdDate}
                        </td>
                        <td className="px-6 py-4">
                          <button
                            onClick={() => router.push(`/content/posts/${post.id}`)}
                            className="flex items-center gap-2 px-4 py-2 bg-[#1E4D8C] text-white rounded-lg text-xs font-semibold hover:bg-[#0F2044] transition-colors"
                          >
                            <Eye className="w-3.5 h-3.5" />
                            View Details
                          </button>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}

          {!loading && posts.length === 0 && (
            <div className="text-center py-16">
              <p className="text-5xl mb-4">📝</p>
              <h3 className="text-lg font-semibold text-[#1E293B] mb-2">
                No posts yet
              </h3>
              <p className="text-[#64748B] mb-6">
                Go to Google Drive and ingest a file to generate posts
              </p>
              <button
                onClick={() => router.push("/drive")}
                className="px-6 py-3 bg-[#1E4D8C] text-white rounded-xl font-medium">
                Go to Google Drive →
              </button>
            </div>
          )}

          {!loading && posts.length > 0 && filteredPosts.length === 0 && (
            <div className="text-center py-12">
              <p className="text-[#64748B]">No posts found matching the selected filters.</p>
            </div>
          )}
        </div>
      </div>
    </DashboardLayout>
  )
}
