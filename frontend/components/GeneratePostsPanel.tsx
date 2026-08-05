"use client"
import { useState } from "react"
import { auth } from "@/lib/api"
import toast from "react-hot-toast"

function GeneratePostsPanel() {
  const [content, setContent] = useState("")
  const [contentType, setContentType] = useState("medical_awareness")
  const [generating, setGenerating] = useState(false)
  const [generated, setGenerated] = useState(false)

  const contentTypes = [
    { value: "medical_awareness", label: "Medical Awareness" },
    { value: "doctor_branding", label: "Doctor Branding" },
    { value: "hospital_marketing", label: "Hospital Marketing" },
    { value: "patient_education", label: "Patient Education" },
    { value: "research_update", label: "Research Update" },
    { value: "community_outreach", label: "Community Outreach" },
  ]

  async function handleGenerate() {
    if (!content.trim() || content.length < 50) {
      toast.error("Please enter at least 50 characters of content")
      return
    }

    setGenerating(true)
    setGenerated(false)

    const API_URL = {
      toString: () => {
        if (typeof window === "undefined") return "http://fastapi:8000"
        const publicUrl = process.env.NEXT_PUBLIC_API_URL
        if (publicUrl && !publicUrl.includes("fastapi")) return publicUrl
        return `http://${window.location.hostname}:8000`
      }
    } as unknown as string

    try {
      const token = auth.getToken()
      const response = await fetch(
        `${API_URL}/api/v1/posts/generate`,
        {
          method: "POST",
          headers: {
            "Authorization": `Bearer ${token}`,
            "Content-Type": "application/json"
          },
          body: JSON.stringify({
            content: content,
            content_type: contentType
          })
        }
      )

      const result = await response.json()

      if (response.ok && result.success) {
        setGenerated(true)
        toast.success(
          `✓ Generated ${result.posts_generated} posts using ${result.model_used}! Check Approvals.`,
          { duration: 5000 }
        )
        setContent("")
        setTimeout(() => {
          window.location.href = "/approvals"
        }, 2000)
      } else {
        toast.error(result.detail || "Generation failed")
      }
    } catch (err) {
      toast.error("Failed to generate posts")
    } finally {
      setGenerating(false)
    }
  }

  return (
    <div className="bg-white rounded-2xl border
      border-[#E2E8F0] shadow-sm p-6 mb-8">

      <div className="flex items-center gap-3 mb-6">
        <div className="w-10 h-10 rounded-xl
          bg-[#1E4D8C]/10 flex items-center justify-center">
          <span className="text-xl">🤖</span>
        </div>
        <div>
          <h2 className="text-lg font-semibold text-[#1E293B]">
            AI Post Generator
          </h2>
          <p className="text-sm text-[#64748B]">
            Paste healthcare content and AI generates
            posts for all 4 platforms automatically
          </p>
        </div>
      </div>

      <div className="mb-4">
        <label className="block text-sm font-medium
          text-[#374151] mb-2">
          Content Type
        </label>
        <select
          value={contentType}
          onChange={(e) => setContentType(e.target.value)}
          className="w-full p-3 border border-[#E2E8F0]
            rounded-xl text-sm focus:outline-none
            focus:border-[#0EA5C9] bg-white">
          {contentTypes.map(t => (
            <option key={t.value} value={t.value}>
              {t.label}
            </option>
          ))}
        </select>
      </div>

      <div className="mb-4">
        <label className="block text-sm font-medium
          text-[#374151] mb-2">
          Healthcare Content
          <span className="text-[#64748B] font-normal ml-2">
            (paste document text, article, or research summary)
          </span>
        </label>
        <textarea
          value={content}
          onChange={(e) => setContent(e.target.value)}
          placeholder="Paste your healthcare content here...
Example: Our cardiology department has achieved a milestone with 500 successful minimally invasive procedures. The team led by Dr. Sharma uses the latest robotic-assisted technology..."
          className="w-full h-40 p-4 border border-[#E2E8F0]
            rounded-xl text-sm focus:outline-none
            focus:border-[#0EA5C9] resize-none
            placeholder:text-gray-400"
        />
        <div className="flex justify-between mt-1">
          <p className="text-xs text-[#64748B]">
            Minimum 50 characters
          </p>
          <p className={`text-xs ${content.length < 50 ? "text-red-400" : "text-green-600"}`}>
            {content.length} characters
          </p>
        </div>
      </div>

      <button
        onClick={handleGenerate}
        disabled={generating || content.length < 50}
        className="w-full py-3 px-6 rounded-xl
          font-semibold text-white transition-all duration-200
          flex items-center justify-center gap-2
          disabled:opacity-50 disabled:cursor-not-allowed
          bg-[#1E4D8C] hover:bg-[#0F2044] hover:shadow-lg">
        {generating ? (
          <>
            <div className="w-5 h-5 border-2 border-white
              border-t-transparent rounded-full animate-spin" />
            AI is generating posts...
          </>
        ) : generated ? (
          <>
            <span>✓</span>
            Posts Generated! Redirecting...
          </>
        ) : (
          <>
            <span>🤖</span>
            Generate Posts for All 4 Platforms
          </>
        )}
      </button>

      {generating && (
        <div className="mt-4 p-4 bg-blue-50 rounded-xl">
          <p className="text-sm text-blue-700 text-center">
            AI is creating LinkedIn, Instagram,
            Facebook, and Twitter posts...
            <br />
            3 variants per platform = 12 posts total
          </p>
        </div>
      )}
    </div>
  )
}

export default GeneratePostsPanel
