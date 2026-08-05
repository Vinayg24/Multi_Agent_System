"use client"
import { useState, useEffect } from "react"
import DashboardLayout from "@/components/DashboardLayout"
import { useRouter } from "next/navigation"

const API_URL = {
  toString: () => {
    if (typeof window === "undefined") return "http://fastapi:8000"
    const publicUrl = process.env.NEXT_PUBLIC_API_URL
    if (publicUrl && !publicUrl.includes("fastapi")) return publicUrl
    return `http://${window.location.hostname}:8000`
  }
} as unknown as string

export default function PublishedPage() {
  const router = useRouter()
  const [posts, setPosts] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  const [platformFilter, setPlatformFilter] = useState("all")
  const [searchQuery, setSearchQuery] = useState("")

  async function getToken(): Promise<string | null> {
    try {
      const mod = await import("@/lib/api")
      const store = (mod as any).tokenStore || (mod as any).auth
      if (store?.get) return store.get()
    } catch {}
    return null
  }

  async function fetchPublished() {
    setLoading(true)
    try {
      const token = await getToken()
      const params = new URLSearchParams()
      if (platformFilter !== "all") params.append("platform", platformFilter)

      const resp = await fetch(
        `${API_URL}/api/v1/posts/published?${params.toString()}`,
        { headers: { Authorization: `Bearer ${token}` } }
      )
      if (resp.ok) {
        const result = await resp.json()
        // Backend returns a flat PostResponse[] array
        setPosts(Array.isArray(result) ? result : [])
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
    fetchPublished()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [platformFilter])

  const platformColors: Record<string, string> = {
    linkedin: "#0A66C2",
    instagram: "#E1306C",
    facebook: "#1877F2",
    twitter: "#1DA1F2",
  }

  // Derive platform counts from the flat list
  const byPlatform = posts.reduce((acc: Record<string, number>, p: any) => {
    const pl = p.platform || "unknown"
    acc[pl] = (acc[pl] || 0) + 1
    return acc
  }, {})

  const filteredPosts = posts.filter((p: any) =>
    searchQuery
      ? p.content?.toLowerCase().includes(searchQuery.toLowerCase())
      : true
  )

  return (
    <DashboardLayout title="Published Posts">
      <div className="space-y-6">

        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold text-[#1E293B]">Published Posts</h1>
            <p className="text-sm text-[#64748B]">Track all posts published to social media</p>
          </div>
          <button
            onClick={fetchPublished}
            className="flex items-center gap-2 px-4 py-2 border border-[#E2E8F0] rounded-xl text-sm text-[#64748B] hover:bg-gray-50"
          >
            ↻ Refresh
          </button>
        </div>

        {/* KPI cards */}
        <div className="grid grid-cols-3 gap-4">
          {[
            { label: "Total Published", value: posts.length, color: "text-green-600" },
            { label: "LinkedIn Posts", value: byPlatform["linkedin"] || 0, color: "text-[#0A66C2]" },
            {
              label: "Other Platforms",
              value:
                (byPlatform["instagram"] || 0) +
                (byPlatform["facebook"] || 0) +
                (byPlatform["twitter"] || 0),
              color: "text-[#1E4D8C]",
            },
          ].map((stat) => (
            <div
              key={stat.label}
              className="bg-white rounded-2xl border border-[#E2E8F0] p-5 shadow-sm"
            >
              <p className={`text-3xl font-bold ${stat.color}`}>{stat.value}</p>
              <p className="text-sm text-[#64748B] mt-1">{stat.label}</p>
            </div>
          ))}
        </div>

        {/* Filters */}
        <div className="bg-white rounded-2xl border border-[#E2E8F0] p-4 flex gap-3 flex-wrap items-center">
          <input
            type="text"
            placeholder="Search published posts..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="flex-1 min-w-48 px-4 py-2 border border-[#E2E8F0] rounded-xl text-sm focus:outline-none focus:border-[#0EA5C9]"
          />
          <div className="flex gap-2">
            {["all", "linkedin", "instagram", "facebook", "twitter"].map((p) => (
              <button
                key={p}
                onClick={() => setPlatformFilter(p)}
                className={`px-3 py-2 rounded-lg text-sm font-medium transition-all ${
                  platformFilter === p
                    ? "bg-[#1E4D8C] text-white"
                    : "border border-[#E2E8F0] text-[#64748B] hover:border-[#0EA5C9]"
                }`}
              >
                {p.charAt(0).toUpperCase() + p.slice(1)}
              </button>
            ))}
          </div>
        </div>

        {/* Content */}
        {loading ? (
          <div className="flex items-center justify-center h-40">
            <div className="animate-spin rounded-full h-8 w-8 border-2 border-[#1E4D8C] border-t-transparent" />
          </div>
        ) : filteredPosts.length === 0 ? (
          <div className="bg-white rounded-2xl border border-[#E2E8F0] p-16 text-center">
            <p className="text-5xl mb-4">📤</p>
            <h3 className="text-lg font-semibold text-[#1E293B] mb-2">No published posts yet</h3>
            <p className="text-[#64748B] mb-6">
              Approve a post in the Approvals page to see it here
            </p>
            <button
              onClick={() => router.push("/approvals")}
              className="px-6 py-3 bg-[#1E4D8C] text-white rounded-xl font-medium hover:bg-[#0F2044]"
            >
              Go to Approvals →
            </button>
          </div>
        ) : (
          <div className="space-y-4">
            {filteredPosts.map((post: any) => (
              <div
                key={post.id}
                className="bg-white rounded-2xl border border-[#E2E8F0] shadow-sm p-5 hover:shadow-md transition-shadow"
              >
                <div className="flex items-start gap-4">
                  <div
                    className="w-10 h-10 rounded-xl flex items-center justify-center text-white font-bold text-sm flex-shrink-0"
                    style={{ background: platformColors[post.platform] || "#1E4D8C" }}
                  >
                    {post.platform?.[0]?.toUpperCase()}
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 mb-2">
                      <span className="text-sm font-semibold text-[#1E293B] capitalize">
                        {post.platform}
                      </span>
                      <span className="px-2 py-0.5 bg-green-100 text-green-700 text-xs rounded-full font-medium">
                        ✓ Published
                      </span>
                      {post.file_name && (
                        <span className="text-xs text-[#64748B]">From: {post.file_name}</span>
                      )}
                    </div>
                    <p className="text-sm text-[#1E293B] line-clamp-2 mb-2">{post.content}</p>
                    <div className="flex items-center gap-4 text-xs text-[#64748B]">
                      <span>
                        Published:{" "}
                        {post.published_at
                          ? new Date(post.published_at).toLocaleString()
                          : "—"}
                      </span>
                      {post.platform_post_id && (
                        <span className="font-mono">
                          ID: {String(post.platform_post_id).slice(-12)}
                        </span>
                      )}
                    </div>
                  </div>
                  {post.post_url && (
                    <a
                      href={post.post_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="flex-shrink-0 px-4 py-2 rounded-xl text-sm font-medium text-white transition-colors"
                      style={{ background: platformColors[post.platform] || "#1E4D8C" }}
                    >
                      View Live →
                    </a>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </DashboardLayout>
  )
}
