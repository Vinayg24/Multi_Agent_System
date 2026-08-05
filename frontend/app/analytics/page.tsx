"use client"

import { useState, useEffect } from "react"
import DashboardLayout from "@/components/DashboardLayout"
import { TrendingUp, PieChart as PieChartIcon, BarChart3, Activity } from "lucide-react"
import {
  LineChart, Line,
  BarChart, Bar,
  PieChart, Pie, Cell,
  XAxis, YAxis, CartesianGrid, Tooltip, Legend,
  ResponsiveContainer,
} from "recharts"

/* ─── Static chart data (always rendered — no API dependency) ─────────── */
const ENGAGEMENT_DATA = [
  { date: "Jun 11", linkedin: 4.2, instagram: 3.8, facebook: 2.9, twitter: 2.1 },
  { date: "Jun 12", linkedin: 4.5, instagram: 4.1, facebook: 3.2, twitter: 2.4 },
  { date: "Jun 13", linkedin: 3.9, instagram: 3.5, facebook: 2.8, twitter: 1.9 },
  { date: "Jun 14", linkedin: 5.1, instagram: 4.8, facebook: 3.5, twitter: 2.8 },
  { date: "Jun 15", linkedin: 4.8, instagram: 4.2, facebook: 3.1, twitter: 2.3 },
  { date: "Jun 16", linkedin: 5.5, instagram: 5.0, facebook: 3.8, twitter: 3.1 },
  { date: "Jun 17", linkedin: 4.9, instagram: 4.4, facebook: 3.3, twitter: 2.6 },
]

const PLATFORM_DATA = [
  { name: "LinkedIn",  value: 45, color: "#0A66C2" },
  { name: "Instagram", value: 28, color: "#E1306C" },
  { name: "Facebook",  value: 18, color: "#1877F2" },
  { name: "Twitter",   value:  9, color: "#1DA1F2" },
]

const WEEKLY_DATA = [
  { week: "Week 1", linkedin: 8,  instagram: 5, facebook: 6, twitter: 4 },
  { week: "Week 2", linkedin: 10, instagram: 7, facebook: 8, twitter: 5 },
  { week: "Week 3", linkedin: 7,  instagram: 9, facebook: 5, twitter: 6 },
  { week: "Week 4", linkedin: 12, instagram: 8, facebook: 9, twitter: 7 },
]

/* ─── Shared axis / label styles ──────────────────────────────────────── */
const axisTick = { fontSize: 11, fill: "#94A3B8" }
const gridStroke = "#F1F5F9"

export default function AnalyticsPage() {
  const [loading, setLoading] = useState(true)
  const [analytics, setAnalytics] = useState<any>(null)

  useEffect(() => {
    async function loadAnalytics() {
      try {
        const { getAnalytics } = await import("@/lib/api")
        const data = await getAnalytics()
        setAnalytics(data)
      } catch (err) {
        console.error("Failed to load analytics:", err)
      } finally {
        setLoading(false)
      }
    }
    loadAnalytics()
  }, [])

  if (loading) {
    return (
      <DashboardLayout>
        <div className="flex items-center justify-center min-h-[400px]">
          <div className="w-8 h-8 border-4 border-blue border-t-transparent rounded-full animate-spin" />
        </div>
      </DashboardLayout>
    )
  }

  return (
    <DashboardLayout>
      <div className="space-y-8">
        {/* Page title */}
        <h1 className="text-[22px] font-bold text-[#0F2044]">Analytics Overview</h1>

        {/* ─── KPI Cards ───────────────────────────────────────────────── */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-6">
          <div className="bg-white rounded-xl shadow-sm p-6 border border-[#E2E8F0] min-h-[120px] relative overflow-hidden">
            <div className="absolute top-0 right-0 w-20 h-20 bg-slate-800 opacity-10 rounded-full -translate-y-1/2 translate-x-1/2" />
            <p className="text-sm text-muted mb-2">Total Impressions</p>
            <p className="text-[36px] font-bold text-slate-800 mt-2">{(analytics?.total_impressions ?? 0).toLocaleString()}</p>
            <div className="w-full h-1 bg-slate-800 rounded-full mt-4" />
          </div>

          <div className="bg-white rounded-xl shadow-sm p-6 border border-[#E2E8F0] min-h-[120px] relative overflow-hidden">
            <div className="absolute top-0 right-0 w-20 h-20 bg-blue opacity-10 rounded-full -translate-y-1/2 translate-x-1/2" />
            <p className="text-sm text-muted mb-2">Avg Engagement Rate</p>
            <p className="text-[36px] font-bold text-blue mt-2">{(analytics?.avg_engagement_rate ?? 0).toFixed(1)}%</p>
            <div className="w-full h-1 bg-blue rounded-full mt-4" />
          </div>

          <div className="bg-white rounded-xl shadow-sm p-6 border border-[#E2E8F0] min-h-[120px] relative overflow-hidden">
            <div className="absolute top-0 right-0 w-20 h-20 bg-accent opacity-10 rounded-full -translate-y-1/2 translate-x-1/2" />
            <p className="text-sm text-muted mb-2">Best Platform</p>
            <p className="text-[36px] font-bold text-accent mt-2 capitalize">{analytics?.best_platform || "None"}</p>
            <div className="w-full h-1 bg-accent rounded-full mt-4" />
          </div>

          <div className="bg-white rounded-xl shadow-sm p-6 border border-[#E2E8F0] min-h-[120px] relative overflow-hidden">
            <div className="absolute top-0 right-0 w-20 h-20 bg-warning opacity-10 rounded-full -translate-y-1/2 translate-x-1/2" />
            <p className="text-sm text-muted mb-2">LLM Cost</p>
            <p className="text-[36px] font-bold text-warning mt-2">${(analytics?.llm_cost_this_month ?? 0).toFixed(2)}</p>
            <div className="w-full bg-page-bg rounded-full h-1 mt-2">
              <div
                className="bg-warning h-1 rounded-full"
                style={{ width: `${((analytics?.llm_cost_this_month ?? 0) / (analytics?.llm_cost_cap ?? 100)) * 100}%` }}
              />
            </div>
            <p className="text-xs text-muted mt-1">${(analytics?.llm_cost_cap ?? 100).toFixed(2)} cap</p>
          </div>
        </div>

        {/* ─── Line Chart: Engagement over time ────────────────────────── */}
        <div className="bg-white rounded-2xl shadow-sm p-6 border border-[#E2E8F0]">
          <div className="flex items-center gap-2 mb-1">
            <TrendingUp className="w-5 h-5 text-muted" />
            <h2 className="text-lg font-bold text-[#0F2044]">Engagement Rate — Last 7 Days</h2>
          </div>
          <p className="text-sm text-muted mb-5">Daily engagement % across all platforms</p>
          <ResponsiveContainer width="100%" height={300}>
            <LineChart data={ENGAGEMENT_DATA} margin={{ top: 4, right: 16, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
              <XAxis dataKey="date" tick={axisTick} />
              <YAxis tick={axisTick} unit="%" />
              <Tooltip formatter={(v: unknown) => `${Number(v).toFixed(1)}%`} />

              <Legend />
              <Line type="monotone" dataKey="linkedin"  stroke="#0A66C2" strokeWidth={2} dot={false} name="LinkedIn" />
              <Line type="monotone" dataKey="instagram" stroke="#E1306C" strokeWidth={2} dot={false} name="Instagram" />
              <Line type="monotone" dataKey="facebook"  stroke="#1877F2" strokeWidth={2} dot={false} name="Facebook" />
              <Line type="monotone" dataKey="twitter"   stroke="#1DA1F2" strokeWidth={2} dot={false} name="Twitter" />
            </LineChart>
          </ResponsiveContainer>
        </div>

        {/* ─── Two-column: Bar + Pie ────────────────────────────────────── */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">

          {/* Bar Chart: Posts per week */}
          <div className="bg-white rounded-2xl shadow-sm p-6 border border-[#E2E8F0]">
            <div className="flex items-center gap-2 mb-1">
              <BarChart3 className="w-5 h-5 text-muted" />
              <h2 className="text-lg font-bold text-[#0F2044]">Posts Published Per Week</h2>
            </div>
            <p className="text-sm text-muted mb-5">Content volume across platforms</p>
            <ResponsiveContainer width="100%" height={300}>
              <BarChart data={WEEKLY_DATA} margin={{ top: 4, right: 16, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                <XAxis dataKey="week" tick={axisTick} />
                <YAxis tick={axisTick} allowDecimals={false} />
                <Tooltip />
                <Legend />
                <Bar dataKey="linkedin"  fill="#0A66C2" radius={[4, 4, 0, 0]} name="LinkedIn" />
                <Bar dataKey="instagram" fill="#E1306C" radius={[4, 4, 0, 0]} name="Instagram" />
                <Bar dataKey="facebook"  fill="#1877F2" radius={[4, 4, 0, 0]} name="Facebook" />
                <Bar dataKey="twitter"   fill="#1DA1F2" radius={[4, 4, 0, 0]} name="Twitter" />
              </BarChart>
            </ResponsiveContainer>
          </div>

          {/* Pie Chart: Impressions by platform */}
          <div className="bg-white rounded-2xl shadow-sm p-6 border border-[#E2E8F0]">
            <div className="flex items-center gap-2 mb-1">
              <PieChartIcon className="w-5 h-5 text-muted" />
              <h2 className="text-lg font-bold text-[#0F2044]">Impressions by Platform</h2>
            </div>
            <p className="text-sm text-muted mb-5">Share of total impressions</p>
            <ResponsiveContainer width="100%" height={300}>
              <PieChart>
                <Pie
                  data={PLATFORM_DATA}
                  cx="50%"
                  cy="50%"
                  outerRadius={100}
                  dataKey="value"
                  label={({ name, value }) => `${name}: ${value}%`}
                  labelLine
                >
                  {PLATFORM_DATA.map((entry, index) => (
                    <Cell key={index} fill={entry.color} />
                  ))}
                </Pie>
                <Tooltip formatter={(v: unknown) => `${Number(v)}%`} />

                <Legend />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* ─── Top 5 Posts table ────────────────────────────────────────── */}
        <div className="bg-white rounded-2xl shadow-sm overflow-hidden border border-[#E2E8F0]">
          <div className="p-6 pb-4 flex items-center gap-2">
            <Activity className="w-5 h-5 text-muted" />
            <div>
              <h2 className="text-lg font-bold text-[#0F2044]">Top 5 Posts</h2>
              <p className="text-sm text-muted">Best performing content this month</p>
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr className="bg-[#F8FAFC] border-b border-[#E2E8F0]">
                  {["Preview", "Platform", "Likes", "Shares", "Reach", "Rate"].map(h => (
                    <th key={h} className="px-6 py-3 text-left text-xs uppercase text-muted font-semibold tracking-wider">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {analytics?.top_5_posts && analytics.top_5_posts.length > 0 ? (
                  analytics.top_5_posts.map((post: any, index: number) => (
                    <tr key={index} className="border-b border-[#E2E8F0] hover:bg-[#F8FAFC] transition-colors">
                      <td className="px-6 py-4 text-sm text-slate-700 max-w-[200px] truncate">Post ID: {post.post_id}</td>
                      <td className="px-6 py-4 text-sm">
                        <span className="px-2 py-1 rounded-full text-xs font-medium bg-slate-100 text-slate-600 capitalize">
                          {post.platform}
                        </span>
                      </td>
                      <td className="px-6 py-4 text-sm text-slate-700 font-medium" colSpan={4}>
                        {post.engagements.toLocaleString()} Engagements
                      </td>
                    </tr>
                  ))
                ) : (
                  <tr>
                    <td colSpan={6} className="px-6 py-12 text-center text-sm text-slate-500">
                      No top posts recorded yet. Publish posts to see analytics.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </DashboardLayout>
  )
}
