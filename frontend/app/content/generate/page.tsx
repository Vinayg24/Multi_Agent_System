"use client"

import { useState, useEffect } from "react"
import { useRouter } from "next/navigation"
import DashboardLayout from "@/components/DashboardLayout"
import { generatePosts } from "@/lib/api"
import toast from "react-hot-toast"
import { motion, AnimatePresence } from "framer-motion"
import {
  Sparkles, ArrowRight, CheckCircle2, ChevronRight,
  Copy, Check, Send, AlertTriangle, Loader2
} from "lucide-react"
import confetti from "canvas-confetti"

const CONTENT_TYPES = [
  { value: "medical_awareness", label: "Medical Awareness", desc: "Informative content highlighting diseases, prevention, and general health awareness." },
  { value: "doctor_branding", label: "Doctor Branding", desc: "Promoting clinical expertise, credentials, achievements, and bios of medical staff." },
  { value: "hospital_marketing", label: "Hospital Marketing", desc: "Highlighting facilities, advanced equipment, successful operations, or milestones." },
  { value: "patient_education", label: "Patient Education", desc: "Actionable advice, checklists, and wellness tips for active patient care." },
  { value: "research_update", label: "Research Update", desc: "Scientific discoveries, clinical trial milestones, or publishing highlights." },
  { value: "community_outreach", label: "Community Outreach", desc: "Charity camps, health fairs, vaccination drives, and localized community impact." },
]

const PLATFORM_COLORS: Record<string, string> = {
  linkedin: "#0A66C2",
  instagram: "#E1306C",
  facebook: "#1877F2",
  twitter: "#1DA1F2",
}

const PLATFORM_LABELS: Record<string, string> = {
  linkedin: "LinkedIn",
  instagram: "Instagram",
  facebook: "Facebook",
  twitter: "Twitter",
}

type GeneratedPost = {
  id: string
  platform: string
  variant_number: number
  content: string
  hashtags: string[]
  suggested_time?: string
  character_count?: number
}

type GenerationResult = {
  success: boolean
  posts_generated: number
  posts: GeneratedPost[]
  model_used?: string
  message?: string
}

export default function PostGeneratorPage() {
  const router = useRouter()
  const [content, setContent] = useState("")
  const [contentType, setContentType] = useState("medical_awareness")
  const [tagInput, setTagInput] = useState("")
  const [tags, setTags] = useState<string[]>(["healthcare"])
  const [generating, setGenerating] = useState(false)
  const [generationStep, setGenerationStep] = useState(0)
  const [results, setResults] = useState<GenerationResult | null>(null)
  const [error, setError] = useState("")
  const [activePlatform, setActivePlatform] = useState("")
  const [copiedId, setCopiedId] = useState<string | null>(null)
  const [sendingId, setSendingId] = useState<string | null>(null)

  const steps = [
    { label: "Parsing Source Healthcare Content", duration: 2500 },
    { label: "Scanning Text for Protected Health Information (PHI)", duration: 2500 },
    { label: "Generating Multi-Platform Content Custom Variants", duration: 3000 },
  ]

  useEffect(() => {
    if (!generating) return
    setGenerationStep(0)
    const timers: NodeJS.Timeout[] = []
    const t1 = setTimeout(() => setGenerationStep(1), steps[0].duration)
    const t2 = setTimeout(() => setGenerationStep(2), steps[0].duration + steps[1].duration)
    timers.push(t1, t2)
    return () => timers.forEach(clearTimeout)
  }, [generating])

  // Set default active platform when results arrive
  useEffect(() => {
    if (results?.posts?.length) {
      const platforms = Array.from(new Set(results.posts.map(p => p.platform)))
      if (platforms.length && !activePlatform) setActivePlatform(platforms[0])
    }
  }, [results])

  const handleAddTag = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" || e.key === ",") {
      e.preventDefault()
      const cleanTag = tagInput.trim().replace(/^#/, "").toLowerCase()
      if (cleanTag && !tags.includes(cleanTag)) setTags([...tags, cleanTag])
      setTagInput("")
    }
  }

  const handleRemoveTag = (indexToRemove: number) => {
    setTags(tags.filter((_, i) => i !== indexToRemove))
  }

  const handleCopy = async (post: GeneratedPost) => {
    const text = `${post.content}\n\n${post.hashtags.map(h => `#${h}`).join(" ")}`
    await navigator.clipboard.writeText(text)
    setCopiedId(post.id)
    toast.success("Copied to clipboard!")
    setTimeout(() => setCopiedId(null), 2000)
  }

  const handleSendToApprovals = async (post: GeneratedPost) => {
    setSendingId(post.id)
    try {
      toast.success("Post already saved to Approvals queue!")
      sessionStorage.setItem("posts_updated_at", Date.now().toString())
      setTimeout(() => router.push("/approvals"), 1500)
    } catch (err: any) {
      toast.error(err.message || "Failed to send post")
    } finally {
      setSendingId(null)
    }
  }

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault()
    if (content.trim().length < 50) {
      toast.error("Please enter at least 50 characters of clinical/healthcare context")
      return
    }
    setGenerating(true)
    setError("")
    setResults(null)
    setActivePlatform("")

    const totalAnimationTime = steps.reduce((acc, step) => acc + step.duration, 0)

    try {
      const data = await generatePosts(content, contentType, tags)

      setTimeout(() => {
        setGenerating(false)
        if (data?.success && data?.posts?.length > 0) {
          setResults(data)
          sessionStorage.setItem("posts_updated_at", Date.now().toString())
          confetti({ particleCount: 120, spread: 70, origin: { y: 0.6 } })
          toast.success(`Generated ${data.posts_generated} posts! Review them below.`, { duration: 4000 })
        } else {
          setError("Generation succeeded but no posts were returned. Please try again.")
        }
      }, totalAnimationTime)

    } catch (err: any) {
      // Graceful fallback — still complete the animation then show error
      setTimeout(() => {
        setGenerating(false)
        const msg = err.message || "Generation failed"
        if (msg.toLowerCase().includes("connect")) {
          setError("Cannot connect to backend server. Make sure the API is running.")
        } else if (msg.toLowerCase().includes("unauthorized") || msg.toLowerCase().includes("401")) {
          router.push("/login")
        } else {
          setError(msg)
        }
      }, totalAnimationTime)
    }
  }

  // Get unique platforms from results
  const platforms = results?.posts
    ? Array.from(new Set(results.posts.map(p => p.platform))).filter(p => PLATFORM_LABELS[p])
    : []

  const variantsForPlatform = results?.posts?.filter(p => p.platform === activePlatform) || []

  const charCountColor =
    content.length < 50 ? "bg-red-50 text-red-700 border border-red-200" :
    content.length < 200 ? "bg-amber-50 text-amber-700 border border-amber-200" :
    "bg-emerald-50 text-emerald-700 border border-emerald-200"

  return (
    <DashboardLayout title="AI Generator">
      <div className="max-w-4xl mx-auto space-y-8">
        {/* Breadcrumbs */}
        <div className="flex items-center gap-2 text-sm text-slate-500">
          <span className="hover:text-primary cursor-pointer" onClick={() => router.push("/content/posts")}>Content</span>
          <ChevronRight className="w-4 h-4" />
          <span className="font-semibold text-slate-700">AI Post Generator</span>
        </div>

        <AnimatePresence mode="wait">
          {!generating ? (
            <motion.div
              key="generator-form"
              initial={{ opacity: 0, y: 15 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -15 }}
              className="bg-white rounded-2xl border border-border shadow-sm overflow-hidden"
            >
              {/* Top Banner */}
              <div className="p-8 bg-gradient-to-r from-[#0F2044] via-[#1E4D8C] to-[#0EA5C9] text-white flex items-center justify-between">
                <div>
                  <h1 className="text-2xl font-bold flex items-center gap-2">
                    <Sparkles className="w-6 h-6 text-[#0EA5C9] fill-[#0EA5C9] animate-pulse" />
                    AI Post Generator
                  </h1>
                  <p className="text-slate-200 text-sm mt-1 max-w-lg">
                    Input a patient case, research report, or health bulletin. The AI will scan for PHI, draft 3 tailored variants for LinkedIn, Instagram, Facebook, and Twitter.
                  </p>
                </div>
                <div className="hidden md:flex w-16 h-16 rounded-2xl bg-white/10 items-center justify-center backdrop-blur-md">
                  <span className="text-3xl">🤖</span>
                </div>
              </div>

              {/* Form */}
              <form onSubmit={handleGenerate} className="p-8 space-y-6">
                <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                  {/* Content Type */}
                  <div className="md:col-span-1 space-y-2">
                    <label className="block text-sm font-semibold text-slate-700">Content Type</label>
                    <select
                      value={contentType}
                      onChange={(e) => setContentType(e.target.value)}
                      className="w-full p-3 border border-border rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-primary focus:border-transparent bg-white cursor-pointer"
                    >
                      {CONTENT_TYPES.map((type) => (
                        <option key={type.value} value={type.value}>{type.label}</option>
                      ))}
                    </select>
                    <div className="p-3 bg-slate-50 border border-slate-100 rounded-xl mt-4">
                      <p className="text-xs text-slate-500 font-semibold uppercase tracking-wider mb-1">Format Guidelines</p>
                      <p className="text-xs text-muted leading-relaxed">
                        {CONTENT_TYPES.find((t) => t.value === contentType)?.desc}
                      </p>
                    </div>
                  </div>

                  {/* Topic Tags */}
                  <div className="md:col-span-2 space-y-2">
                    <label className="block text-sm font-semibold text-slate-700">
                      Topic Tags
                      <span className="text-xs font-normal text-muted ml-2">(press enter or comma to add)</span>
                    </label>
                    <div className="flex flex-wrap items-center gap-2 p-2 border border-border rounded-xl bg-slate-50 focus-within:ring-2 focus-within:ring-primary focus-within:bg-white transition-all">
                      <div className="flex flex-wrap gap-1.5">
                        {tags.map((tag, idx) => (
                          <span key={tag} className="inline-flex items-center gap-1 text-xs font-medium px-2.5 py-1 bg-sky-50 text-sky-800 border border-sky-200 rounded-lg">
                            #{tag}
                            <button type="button" onClick={() => handleRemoveTag(idx)} className="text-sky-600 hover:text-sky-900 focus:outline-none ml-1 text-xs font-bold">&times;</button>
                          </span>
                        ))}
                      </div>
                      <input
                        type="text"
                        value={tagInput}
                        onChange={(e) => setTagInput(e.target.value)}
                        onKeyDown={handleAddTag}
                        placeholder={tags.length === 0 ? "e.g., cardiology, wellness" : "Add tag..."}
                        className="flex-1 min-w-[120px] bg-transparent border-0 outline-none p-1 text-sm focus:ring-0 text-slate-800"
                      />
                    </div>
                  </div>
                </div>

                {/* Source Content Textarea */}
                <div className="space-y-2">
                  <label className="block text-sm font-semibold text-slate-700">
                    Healthcare & Clinical Source Context
                    <span className="text-xs font-normal text-muted ml-2">(Paste patient bulletins, medical summaries, or healthcare articles)</span>
                  </label>
                  <div className="relative">
                    <textarea
                      value={content}
                      onChange={(e) => setContent(e.target.value)}
                      placeholder={`Enter healthcare content context here...\nExample: We are excited to announce our neurology wing has completed its upgrade, now housing two new high-fidelity Siemens MRI systems. The team led by Dr. Elizabeth Vance is hosting a community health workshop next Thursday at 6:00 PM.`}
                      className={`w-full h-52 p-4 border rounded-2xl text-sm focus:outline-none focus:ring-2 focus:ring-primary focus:border-transparent resize-none placeholder:text-slate-400 leading-relaxed ${
                        content.trim().length > 0 && content.trim().length < 50 ? "border-red-300" : "border-border"
                      }`}
                    />
                    <div className="absolute bottom-4 right-4 flex items-center gap-2">
                      <span className={`text-xs px-2.5 py-1 rounded-full font-medium ${charCountColor}`}>
                        {content.length} chars
                      </span>
                    </div>
                  </div>
                  <p className="text-xs text-slate-400">* AI will process the text to filter out Protected Health Information (PHI) before content generation.</p>
                </div>

                {/* Error Box */}
                {error && (
                  <div className="bg-red-50 border border-red-200 rounded-xl p-4 text-red-800 text-sm">
                    ⚠ {error}
                  </div>
                )}

                {/* Submit */}
                <div className="pt-4 border-t border-slate-100 flex justify-end">
                  <button
                    type="submit"
                    disabled={content.trim().length < 50}
                    className="flex items-center gap-2 py-3 px-8 bg-primary hover:bg-[#153a6d] disabled:opacity-50 disabled:cursor-not-allowed font-semibold text-white rounded-xl hover:shadow-lg transition-all duration-200 min-h-[44px]"
                  >
                    Generate Social Content
                    <ArrowRight className="w-5 h-5" />
                  </button>
                </div>
              </form>
            </motion.div>
          ) : (
            /* Generation Progress */
            <motion.div
              key="generator-loading"
              initial={{ opacity: 0, scale: 0.98 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0 }}
              className="bg-white rounded-2xl border border-border shadow-sm p-12 flex flex-col items-center justify-center space-y-8 min-h-[500px]"
            >
              <div className="relative w-28 h-28 flex items-center justify-center">
                <div className="absolute inset-0 rounded-full border-4 border-slate-100 border-t-accent animate-spin" />
                <Sparkles className="w-12 h-12 text-[#0EA5C9] animate-pulse" />
              </div>
              <div className="text-center max-w-md space-y-6">
                <div>
                  <h2 className="text-xl font-bold text-navy">AI Engine Generation Running</h2>
                  <p className="text-sm text-slate-500 mt-1">Please keep this window open while we parse and scan.</p>
                </div>
                <div className="w-full bg-slate-100 h-2 rounded-full overflow-hidden">
                  <motion.div
                    className="bg-gradient-to-r from-primary to-accent h-full"
                    initial={{ width: "0%" }}
                    animate={{ width: generationStep === 0 ? "30%" : generationStep === 1 ? "65%" : "100%" }}
                    transition={{ duration: 1.5 }}
                  />
                </div>
                <div className="space-y-3.5 text-left border border-slate-100 bg-slate-50/50 p-6 rounded-2xl w-full">
                  {steps.map((step, idx) => {
                    const isActive = generationStep === idx
                    const isCompleted = generationStep > idx
                    return (
                      <div key={step.label} className={`flex items-center gap-3.5 text-sm transition-all duration-300 ${isActive ? "text-slate-800 font-semibold" : isCompleted ? "text-emerald-700 font-medium" : "text-slate-400"}`}>
                        {isCompleted ? (
                          <CheckCircle2 className="w-5 h-5 text-emerald-500 fill-emerald-50 shrink-0" />
                        ) : isActive ? (
                          <div className="w-5 h-5 rounded-full border-2 border-accent border-t-transparent animate-spin shrink-0" />
                        ) : (
                          <div className="w-5 h-5 rounded-full border-2 border-slate-200 shrink-0" />
                        )}
                        <span>{step.label}</span>
                      </div>
                    )
                  })}
                </div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {/* ─── Results Section ───────────────────────────────────────────────── */}
        {results && !generating && (
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            className="space-y-6"
          >
            {/* Header */}
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                <h2 className="text-xl font-bold text-[#0F2044]">Generated Content</h2>
                <span className="bg-green-100 text-green-800 text-xs font-semibold px-3 py-1 rounded-full">
                  ✓ Ready — {results.posts_generated} posts
                </span>
                {results.model_used && (
                  <span className="bg-slate-100 text-slate-600 text-xs px-3 py-1 rounded-full">{results.model_used}</span>
                )}
              </div>
              <button
                onClick={() => { setResults(null); setError(""); setContent(""); setActivePlatform("") }}
                className="text-sm text-slate-500 hover:text-primary transition-colors"
              >
                ← Generate Again
              </button>
            </div>

            {/* Platform Tabs */}
            <div className="flex gap-2 flex-wrap">
              {platforms.map(platform => (
                <button
                  key={platform}
                  onClick={() => setActivePlatform(platform)}
                  className="px-5 py-2 rounded-xl text-sm font-semibold transition-all duration-200"
                  style={
                    activePlatform === platform
                      ? { backgroundColor: PLATFORM_COLORS[platform], color: "#fff" }
                      : { backgroundColor: "#F8FAFC", color: "#475569", border: "1px solid #E2E8F0" }
                  }
                >
                  {PLATFORM_LABELS[platform] || platform}
                </button>
              ))}
            </div>

            {/* Variant Cards */}
            <div className="space-y-4">
              {variantsForPlatform.map((post) => (
                <div
                  key={post.id}
                  className="bg-white border border-[#E2E8F0] rounded-2xl p-6 shadow-sm hover:shadow-md transition-shadow"
                >
                  {/* Card header */}
                  <div className="flex items-center justify-between mb-4">
                    <div className="flex items-center gap-2">
                      <span
                        className="text-xs font-semibold px-3 py-1 rounded-full"
                        style={{ backgroundColor: `${PLATFORM_COLORS[post.platform]}18`, color: PLATFORM_COLORS[post.platform] }}
                      >
                        Variant {post.variant_number}
                      </span>
                      {post.character_count && (
                        <span className="text-xs text-slate-500 bg-slate-100 px-2 py-1 rounded-full">
                          {post.character_count} chars
                        </span>
                      )}
                    </div>
                  </div>

                  {/* Content */}
                  <p className="text-sm text-slate-700 leading-relaxed mb-4 whitespace-pre-wrap">{post.content}</p>

                  {/* Hashtags */}
                  {post.hashtags?.length > 0 && (
                    <div className="flex flex-wrap gap-2 mb-4">
                      {post.hashtags.map(tag => (
                        <span key={tag} className="text-xs px-2.5 py-1 bg-slate-100 text-slate-600 rounded-full">#{tag}</span>
                      ))}
                    </div>
                  )}

                  {/* Actions */}
                  <div className="flex gap-3 pt-3 border-t border-slate-100">
                    <button
                      onClick={() => handleCopy(post)}
                      className="flex items-center gap-2 px-4 py-2 text-sm font-medium border border-[#E2E8F0] rounded-lg hover:bg-slate-50 transition-colors text-slate-700"
                    >
                      {copiedId === post.id ? (
                        <><Check className="w-4 h-4 text-green-500" /> Copied!</>
                      ) : (
                        <><Copy className="w-4 h-4" /> Copy</>
                      )}
                    </button>
                    <button
                      onClick={() => handleSendToApprovals(post)}
                      disabled={sendingId === post.id}
                      className="flex items-center gap-2 px-4 py-2 text-sm font-medium text-white rounded-lg transition-colors disabled:opacity-60"
                      style={{ backgroundColor: "#1E4D8C" }}
                    >
                      {sendingId === post.id ? (
                        <><Loader2 className="w-4 h-4 animate-spin" /> Sending…</>
                      ) : (
                        <><Send className="w-4 h-4" /> Send to Approvals</>
                      )}
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </motion.div>
        )}
      </div>
    </DashboardLayout>
  )
}
