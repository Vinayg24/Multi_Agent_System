"use client"

import { useState, useEffect } from "react"
import DashboardLayout from "@/components/DashboardLayout"
import { CheckCircle, AlertTriangle, MessageSquare } from "lucide-react"
import toast from "react-hot-toast"

const sentimentColors: Record<string, string> = {
  positive: "bg-green-100 text-green-800",
  negative: "bg-amber-100 text-amber-800",
  critical: "bg-red-100 text-red-800",
  neutral: "bg-gray-100 text-gray-600",
}

export default function FeedbackPage() {
  const [selectedFilter, setSelectedFilter] = useState("All")
  const [selectedFeedback, setSelectedFeedback] = useState<any | null>(null)
  const [formattedDates, setFormattedDates] = useState<Record<string, string>>({})
  const [feedbackList, setFeedbackList] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  const [resolvingId, setResolvingId] = useState<string | null>(null)
  
  useEffect(() => {
    async function loadFeedback() {
      setLoading(true)
      try {
        const { getFeedback } = await import("@/lib/api")
        const data = await getFeedback()
        if (data && Array.isArray(data)) {
          setFeedbackList(data)
        } else {
          setFeedbackList([])
        }
      } catch (err) {
        console.error("Failed to load feedback from backend:", err)
        setFeedbackList([])
      } finally {
        setLoading(false)
      }
    }
    loadFeedback()
  }, [])

  useEffect(() => {
    const dates: Record<string, string> = {}
    feedbackList.forEach(f => {
      dates[f.id] = f.received_at ? new Date(f.received_at).toLocaleDateString() : ""
    })
    setFormattedDates(dates)
  }, [feedbackList])

  const handleMarkResolved = async (feedbackId: string) => {
    setResolvingId(feedbackId)
    
    // Check if ID is a valid UUID
    const isUuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(feedbackId)
    if (!isUuid) {
      toast.error("Invalid feedback ID format.")
      setResolvingId(null)
      return
    }

    try {
      const API_URL = {
        toString: () => {
          if (typeof window === "undefined") return "http://fastapi:8000"
          const publicUrl = process.env.NEXT_PUBLIC_API_URL
          if (publicUrl && !publicUrl.includes("fastapi")) return publicUrl
          return `http://${window.location.hostname}:8000`
        }
      } as unknown as string
      const { tokenStore } = await import("@/lib/api")
      const token = tokenStore.get()

      const response = await fetch(
        `${API_URL}/api/v1/feedback/${feedbackId}/resolve`,
        {
          method: "PATCH",
          headers: {
            "Authorization": `Bearer ${token}`,
            "Content-Type": "application/json",
          },
        }
      )

      if (response.ok) {
        toast.success("Feedback marked as resolved!")
        // Update list
        setFeedbackList(prev =>
          prev.map(f => f.id === feedbackId ? { ...f, is_resolved: true } : f)
        )
        // Update detail panel if it's the same item
        if (selectedFeedback?.id === feedbackId) {
          setSelectedFeedback((prev: any) => prev ? { ...prev, is_resolved: true } : prev)
        }
      } else {
        const err = await response.json().catch(() => ({}))
        toast.error(err.detail || `Failed to resolve (${response.status})`)
      }
    } catch {
      toast.error("Connection error — please try again.")
    } finally {
      setResolvingId(null)
    }
  }

  const filteredFeedback = selectedFilter === "All"
    ? feedbackList
    : feedbackList.filter(f => {
        if (selectedFilter === "Escalated") return f.is_escalated
        return f.sentiment === selectedFilter.toLowerCase()
      })

  // Sort: escalated items first
  const sortedFeedback = [...filteredFeedback].sort((a, b) => {
    if (a.is_escalated && !b.is_escalated) return -1
    if (!a.is_escalated && b.is_escalated) return 1
    return 0
  })

  const totalFeedback = feedbackList.length
  const positiveCount = feedbackList.filter(f => f.sentiment === "positive").length
  const negativeCount = feedbackList.filter(f => f.sentiment === "negative").length
  const criticalCount = feedbackList.filter(f => f.sentiment === "critical").length
  const positivePercent = totalFeedback > 0 ? Math.round((positiveCount / totalFeedback) * 100) : 0
  const negativePercent = totalFeedback > 0 ? Math.round((negativeCount / totalFeedback) * 100) : 0

  return (
    <DashboardLayout>
      <div className="space-y-8">
        {/* Page title */}
        <h1 className="text-[22px] font-bold text-[#0F2044]">Feedback</h1>

        {/* Top metrics bar */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-6 mb-8">
          <div className="bg-white rounded-xl shadow-sm p-6 border border-[#E2E8F0] min-h-[120px] relative overflow-hidden">
            <div className="absolute top-0 right-0 w-20 h-20 bg-slate-800 opacity-10 rounded-full -translate-y-1/2 translate-x-1/2" />
            <p className="text-sm text-muted mb-2">Total Feedback</p>
            <p className="text-[36px] font-bold text-slate-800 mt-2">{totalFeedback}</p>
            <div className="w-full h-1 bg-slate-800 rounded-full mt-4" />
          </div>
          <div className="bg-white rounded-xl shadow-sm p-6 border border-[#E2E8F0] min-h-[120px] relative overflow-hidden">
            <div className="absolute top-0 right-0 w-20 h-20 bg-success opacity-10 rounded-full -translate-y-1/2 translate-x-1/2" />
            <p className="text-sm text-muted mb-2">Positive %</p>
            <p className="text-[36px] font-bold text-success mt-2">{positivePercent}%</p>
            <div className="w-full h-1 bg-success rounded-full mt-4" />
          </div>
          <div className="bg-white rounded-xl shadow-sm p-6 border border-[#E2E8F0] min-h-[120px] relative overflow-hidden">
            <div className="absolute top-0 right-0 w-20 h-20 bg-warning opacity-10 rounded-full -translate-y-1/2 translate-x-1/2" />
            <p className="text-sm text-muted mb-2">Negative %</p>
            <p className="text-[36px] font-bold text-warning mt-2">{negativePercent}%</p>
            <div className="w-full h-1 bg-warning rounded-full mt-4" />
          </div>
          <div className="bg-white rounded-xl shadow-sm p-6 border border-[#E2E8F0] min-h-[120px] relative overflow-hidden">
            <div className="absolute top-0 right-0 w-20 h-20 bg-danger opacity-10 rounded-full -translate-y-1/2 translate-x-1/2" />
            <p className="text-sm text-muted mb-2">Critical Count</p>
            <p className="text-[36px] font-bold text-danger mt-2">{criticalCount}</p>
            <div className="w-full h-1 bg-danger rounded-full mt-4" />
          </div>
        </div>

        {/* Two column layout */}
        <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
          {/* Left: feedback list */}
          <div className="lg:col-span-2 space-y-4">
            {/* Filter buttons */}
            <div className="flex flex-wrap gap-2">
              {["All", "Positive", "Negative", "Critical", "Escalated"].map((filter) => (
                <button
                  key={filter}
                  onClick={() => setSelectedFilter(filter)}
                  className={`px-5 py-2.5 rounded-lg text-sm font-medium transition-all duration-200 min-h-[40px] ${
                    selectedFilter === filter
                      ? "bg-blue text-white"
                      : "bg-white text-slate-700 border border-border hover:bg-page-bg"
                  }`}
                >
                  {filter}
                </button>
              ))}
            </div>

            {/* Feedback list */}
            {loading ? (
              <div className="flex justify-center p-8 bg-white rounded-lg border border-[#E2E8F0]">
                <div className="animate-spin rounded-full h-8 w-8 border-2 border-blue border-t-transparent" />
              </div>
            ) : sortedFeedback.length === 0 ? (
              <div className="bg-white rounded-lg border border-[#E2E8F0] p-8 text-center text-muted">
                No feedback items found
              </div>
            ) : (
              <div className="space-y-3">
                {sortedFeedback.map((feedback) => (
                  <div
                    key={feedback.id}
                    onClick={() => setSelectedFeedback(feedback)}
                    className={`p-6 rounded-lg cursor-pointer transition-all shadow-sm ${
                      feedback.is_escalated ? "border-l-4 border-danger bg-white border border-[#E2E8F0]" : "bg-white border border-[#E2E8F0]"
                    } hover:shadow-md ${selectedFeedback?.id === feedback.id ? "border-accent bg-sky-50" : ""} ${feedback.is_resolved ? "opacity-60 line-through" : ""}`}
                  >
                    <div className="flex items-start justify-between mb-2">
                      <div className="flex items-center gap-2">
                        <MessageSquare className="w-4 h-4 text-muted" />
                        <span className="text-sm font-medium text-slate-700">{feedback.source}</span>
                      </div>
                      <span className={`inline-flex items-center px-3 py-1 rounded-full text-xs font-medium ${sentimentColors[feedback.sentiment]}`}>
                        {feedback.sentiment}
                      </span>
                    </div>
                    <p className="text-sm text-muted line-clamp-2 mb-2">
                      {feedback.original_text}
                    </p>
                    <div className="flex items-center gap-2 text-xs text-muted">
                      {feedback.is_escalated && (
                        <span className="text-danger font-medium">Escalated</span>
                      )}
                      {feedback.is_resolved && (
                        <span className="text-success font-medium">✓ Resolved</span>
                      )}
                      <span>{formattedDates[feedback.id] || ""}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Right: detail panel */}
          <div className="lg:col-span-3">
            {selectedFeedback ? (
              <div className="bg-white rounded-xl shadow-sm p-6 border border-[#E2E8F0] sticky top-24">
                <h2 className="text-[22px] font-bold text-[#0F2044] mb-4">Feedback Details</h2>
                
                {/* Full feedback text */}
                <div className="mb-4">
                  <p className="text-sm text-slate-700">{selectedFeedback.original_text}</p>
                </div>

                {/* Sentiment score */}
                <div className="mb-4">
                  <span className={`inline-flex items-center px-3 py-1 rounded-full text-sm font-medium ${sentimentColors[selectedFeedback.sentiment]}`}>
                    Sentiment: {selectedFeedback.sentiment} ({selectedFeedback.sentiment_score})
                  </span>
                </div>

                {/* Category */}
                <div className="mb-4">
                  <span className="inline-flex items-center px-3 py-1 bg-page-bg text-muted rounded-full text-sm">
                    {selectedFeedback.category}
                  </span>
                </div>

                {/* Action items */}
                {selectedFeedback.action_items && selectedFeedback.action_items.length > 0 && (
                  <div className="mb-4">
                    <h3 className="text-sm font-medium text-[#1E293B] mb-2">Action Items</h3>
                    <ul className="space-y-2">
                      {selectedFeedback.action_items.map((item: string, index: number) => (
                        <li key={index} className="flex items-start gap-2 text-sm text-muted">
                          <CheckCircle className="w-4 h-4 text-success mt-0.5 flex-shrink-0" />
                          <span>{item}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {/* Escalation status */}
                <div className="mb-4">
                  <div className="flex items-center gap-2">
                    {selectedFeedback.is_escalated ? (
                      <>
                        <AlertTriangle className="w-4 h-4 text-danger" />
                        <span className="text-sm text-danger font-medium">Escalated</span>
                      </>
                    ) : (
                      <>
                        <CheckCircle className="w-4 h-4 text-success" />
                        <span className="text-sm text-success font-medium">Not Escalated</span>
                      </>
                    )}
                  </div>
                </div>

                {/* Mark Resolved button */}
                <button
                  onClick={() => handleMarkResolved(selectedFeedback.id)}
                  disabled={resolvingId === selectedFeedback.id || selectedFeedback.is_resolved}
                  className={`w-full py-2.5 rounded-lg text-sm font-medium min-h-[40px] flex items-center justify-center gap-2 transition-all duration-200 disabled:cursor-not-allowed ${
                    selectedFeedback.is_resolved
                      ? "bg-slate-100 text-slate-500 opacity-70"
                      : "bg-success text-white hover:bg-green-600 disabled:opacity-60"
                  }`}
                >
                  {resolvingId === selectedFeedback.id ? (
                    <>
                      <span className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                      Resolving…
                    </>
                  ) : selectedFeedback.is_resolved ? (
                    "✓ Resolved"
                  ) : (
                    "✓ Mark as Resolved"
                  )}
                </button>
              </div>
            ) : (
              <div className="bg-white rounded-xl shadow-sm p-6 border border-[#E2E8F0] sticky top-24">
                <p className="text-center text-muted">Select a feedback item to view details</p>
              </div>
            )}
          </div>
        </div>
      </div>
    </DashboardLayout>
  )
}
