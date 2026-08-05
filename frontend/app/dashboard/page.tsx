"use client"

import { useState, useEffect } from "react"
import { useRouter } from "next/navigation"
import DashboardLayout from "@/components/DashboardLayout"
import { Clock, ShieldAlert, FileText, CheckCircle, ArrowRight, Loader2 } from "lucide-react"
import toast from "react-hot-toast"

const API_URL = {
  toString: () => {
    if (typeof window === "undefined") return "http://fastapi:8000"
    const publicUrl = process.env.NEXT_PUBLIC_API_URL
    if (publicUrl && !publicUrl.includes("fastapi")) return publicUrl
    return `http://${window.location.hostname}:8000`
  }
} as unknown as string

const platformColors: Record<string, string> = {
  linkedin: "#0A66C2",
  instagram: "#E1306C",
  facebook: "#1877F2",
  twitter: "#1DA1F2",
}

export default function DashboardPage() {
  const router = useRouter()
  const [stats, setStats] = useState({
    pendingApprovals: 0,
    publishedThisMonth: 0,
    phiAlerts: 0,
    activeTenants: 1
  })
  const [activities, setActivities] = useState<any[]>([])
  const [pendingPosts, setPendingPosts] = useState<any[]>([])
  const [loading, setLoading] = useState(true)

  async function getToken(): Promise<string | null> {
    try {
      const mod = await import("@/lib/api")
      const store = mod.tokenStore || mod.auth
      if (store?.get) return store.get()
    } catch {}
    return null
  }

  async function fetchDashboardData() {
    setLoading(true)
    try {
      const token = await getToken()
      const headers: Record<string, string> = {}
      if (token) {
        headers["Authorization"] = `Bearer ${token}`
      }

      // 1. Fetch posts
      const postsResp = await fetch(`${API_URL}/api/v1/posts?limit=100`, { headers })
      let allPosts: any[] = []
      if (postsResp.ok) {
        allPosts = await postsResp.json()
      }

      const pending = allPosts.filter((p: any) => p.current_state === "pending_review" || p.status === "pending_review")
      const published = allPosts.filter((p: any) => p.current_state === "published" || p.status === "published")

      // 2. Fetch PHI events
      let phiCount = 0
      try {
        const phiResp = await fetch(`${API_URL}/api/v1/admin/phi-events?limit=50`, { headers })
        if (phiResp.ok) {
          const phiData = await phiResp.json()
          phiCount = Array.isArray(phiData) ? phiData.length : 0
        }
      } catch {}

      // 3. Fetch audit logs / activities
      let recentActivities: any[] = []
      try {
        const auditResp = await fetch(`${API_URL}/api/v1/admin/audit-logs?limit=8`, { headers })
        if (auditResp.ok) {
          const auditData = await auditResp.json()
          recentActivities = Array.isArray(auditData) ? auditData : []
        }
      } catch {}

      // 4. Fetch system health for active tenants count
      let tenantCount = 1
      try {
        const healthResp = await fetch(`${API_URL}/api/v1/admin/system/health`, { headers })
        if (healthResp.ok) {
          const healthData = await healthResp.json()
          tenantCount = healthData.active_tenants || 1
        }
      } catch {}

      setStats({
        pendingApprovals: pending.length,
        publishedThisMonth: published.length,
        phiAlerts: phiCount,
        activeTenants: tenantCount
      })
      setPendingPosts(pending.slice(0, 3))
      setActivities(recentActivities)
    } catch (err: any) {
      toast.error("Failed to fetch dashboard overview")
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchDashboardData()
  }, [])

  function getActivityText(act: any) {
    if (act.action === "approve") return `Post approved for ${act.resource_type || "social media"}`
    if (act.action === "reject") return `Post rejected: ${act.details?.reason || "Needs changes"}`
    if (act.action === "publish") return `Successfully published to ${act.resource_type || "LinkedIn"}`
    if (act.action === "ingest") return `File uploaded & queued: ${act.details?.file_name || "New document"}`
    return `${act.action} action on ${act.resource_type || "system"}`
  }

  return (
    <DashboardLayout title="Dashboard">
      <div className="space-y-8">
        
        {loading ? (
          <div className="flex items-center justify-center py-20">
            <Loader2 className="w-8 h-8 animate-spin text-[#1E4D8C]" />
          </div>
        ) : (
          <>
            {/* KPI Cards */}
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-8">
              {/* Pending Approvals */}
              <div className="bg-white rounded-xl p-6 border border-[#E2E8F0] shadow-sm min-h-[140px] flex flex-col justify-between cursor-pointer hover:shadow-md transition-shadow" onClick={() => router.push("/approvals")}>
                <div className="text-xs font-semibold text-slate-500 uppercase tracking-wider flex items-center gap-2">
                  <FileText className="w-4 h-4 text-amber-500" />
                  Pending Approvals
                </div>
                <div className="text-5xl font-bold text-amber-500 leading-none">
                  {stats.pendingApprovals}
                </div>
                <div className="text-xs text-slate-400">Awaiting review</div>
                <div className="h-1 bg-amber-500 rounded-full mt-2" />
              </div>

              {/* Published */}
              <div className="bg-white rounded-xl p-6 border border-[#E2E8F0] shadow-sm min-h-[140px] flex flex-col justify-between cursor-pointer hover:shadow-md transition-shadow" onClick={() => router.push("/published")}>
                <div className="text-xs font-semibold text-slate-500 uppercase tracking-wider flex items-center gap-2">
                  <CheckCircle className="w-4 h-4 text-green-600" />
                  Published
                </div>
                <div className="text-5xl font-bold text-green-600 leading-none">
                  {stats.publishedThisMonth}
                </div>
                <div className="text-xs text-slate-400">Total live posts</div>
                <div className="h-1 bg-green-600 rounded-full mt-2" />
              </div>

              {/* PHI Alerts */}
              <div className="bg-white rounded-xl p-6 border border-[#E2E8F0] shadow-sm min-h-[140px] flex flex-col justify-between">
                <div className="text-xs font-semibold text-slate-500 uppercase tracking-wider flex items-center gap-2">
                  <ShieldAlert className="w-4 h-4 text-red-500" />
                  PHI Alerts
                </div>
                <div className={`text-5xl font-bold leading-none ${stats.phiAlerts > 0 ? "text-red-500" : "text-green-600"}`}>
                  {stats.phiAlerts}
                </div>
                <div className="text-xs text-slate-400">{stats.phiAlerts > 0 ? "Blocked files" : "All clean"}</div>
                <div className={`h-1 rounded-full mt-2 ${stats.phiAlerts > 0 ? "bg-red-500" : "bg-green-600"}`} />
              </div>

              {/* Active Tenants */}
              <div className="bg-white rounded-xl p-6 border border-[#E2E8F0] shadow-sm min-h-[140px] flex flex-col justify-between">
                <div className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                  Active Tenants
                </div>
                <div className="text-5xl font-bold text-[#1E4D8C] leading-none">
                  {stats.activeTenants}
                </div>
                <div className="text-xs text-slate-400">Total active hospitals</div>
                <div className="h-1 bg-[#1E4D8C] rounded-full mt-2" />
              </div>
            </div>

            {/* Recent Activity */}
            <div className="bg-white rounded-xl shadow-sm p-6 border border-[#E2E8F0]">
              <div className="flex items-center gap-2 mb-4">
                <Clock className="w-5 h-5 text-slate-500" />
                <h2 className="text-[22px] font-bold text-[#0F2044]">Recent Activity</h2>
              </div>
              <div className="space-y-0">
                {activities.length === 0 ? (
                  <p className="text-sm text-slate-500 py-4">No recent activity found.</p>
                ) : (
                  activities.map((activity, index) => (
                    <div key={activity.id} className={`flex items-center gap-4 py-3 border-b border-slate-100 ${index === activities.length - 1 ? "border-0" : ""}`}>
                      <div className="w-2 h-2 rounded-full bg-[#1E4D8C]" />
                      <p className="text-sm text-slate-700 flex-1">{getActivityText(activity)}</p>
                      <span className="text-xs text-slate-400 ml-auto">{new Date(activity.created_at).toLocaleTimeString()}</span>
                    </div>
                  ))
                )}
              </div>
            </div>

            {/* Pending Posts */}
            <div>
              <div className="flex items-center gap-2 mb-4">
                <h2 className="text-[22px] font-bold text-[#0F2044]">Pending Review</h2>
                <span className="bg-amber-500 text-white text-xs px-2 py-0.5 rounded-full font-bold">{stats.pendingApprovals}</span>
              </div>
              
              {pendingPosts.length === 0 ? (
                <div className="bg-white rounded-xl border border-[#E2E8F0] p-8 text-center">
                  <p className="text-slate-500 text-sm">All caught up! No pending posts to review.</p>
                </div>
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                  {pendingPosts.map((post) => (
                    <div key={post.id} className="bg-white rounded-xl p-6 border border-[#E2E8F0] border-l-4 hover:shadow-md hover:-translate-y-0.5 transition-all flex flex-col justify-between min-h-[200px]" style={{ borderLeftColor: platformColors[post.platform] || "#E2E8F0" }}>
                      <div>
                        <div className="flex justify-between items-center mb-2">
                          <span className="text-xs font-semibold px-2 py-0.5 rounded-full capitalize" style={{ backgroundColor: `${platformColors[post.platform]}18`, color: platformColors[post.platform] }}>
                            {post.platform}
                          </span>
                        </div>
                        <h3 className="font-semibold text-sm text-slate-700 truncate">{post.file_name || "Generated Post"}</h3>
                        <p className="text-xs text-slate-500 line-clamp-3 mt-1">{post.content}</p>
                      </div>
                      
                      <div className="flex items-center justify-between mt-4 pt-3 border-t border-slate-100">
                        <span className="text-xs text-amber-500 font-medium">Pending Review</span>
                        <button 
                          onClick={() => router.push(`/content/posts/${post.id}`)}
                          className="text-xs bg-[#1E4D8C] text-white px-4 py-2 rounded-lg font-medium hover:bg-[#0F2044] transition-colors flex items-center gap-1"
                        >
                          Review
                          <ArrowRight className="w-3 h-3" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </>
        )}
      </div>
    </DashboardLayout>
  )
}
