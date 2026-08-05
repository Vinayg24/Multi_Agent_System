"use client"

import { useState, useEffect, useCallback } from "react"
import { useRouter } from "next/navigation"
import DashboardLayout from "@/components/DashboardLayout"
import { 
  HardDrive, 
  ArrowRight, 
  AlertTriangle, 
  CheckCircle, 
  XCircle, 
  Loader2, 
  RefreshCw, 
  Settings, 
  ExternalLink,
  FileText,
  Clock,
  Database
} from "lucide-react"
import toast from "react-hot-toast"
import { getDriveFiles, ingestDriveFile, getIngestedFiles, tokenStore } from "@/lib/api"

export default function DrivePage() {
  const router = useRouter()
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  
  const [folderId, setFolderId] = useState("")
  const [files, setFiles] = useState<any[]>([])
  const [ingested, setIngested] = useState<any[]>([])
  
  const [ingestingId, setIngestingId] = useState<string | null>(null)
  const [ingestionStatus, setIngestionStatus] = useState<Record<string, any>>({})

  async function getToken(): Promise<string | null> {
    return tokenStore.get()
  }

  const loadData = useCallback(async (silent = false) => {
    if (!silent) setLoading(true)
    else setRefreshing(true)
    
    try {
      // Fetch available files
      const filesRes = await getDriveFiles()
      setFolderId(filesRes.folder_id || "")
      setFiles(filesRes.files || [])

      // Fetch ingested history
      const ingestedRes = await getIngestedFiles()
      setIngested(ingestedRes || [])
    } catch (err: any) {
      toast.error(err.message || "Failed to load Google Drive data")
    } finally {
      setLoading(false)
      setRefreshing(false)
    }
  }, [])

  useEffect(() => {
    loadData()
  }, [loadData])

  // Poll ingested history if any file is in non-final state (received, queued, running, pending)
  useEffect(() => {
    const activeStates = ["received", "queued", "running", "processing", "pending"]
    const hasActiveJobs = ingested.some(f => activeStates.includes(f.status?.toLowerCase()) || activeStates.includes(f.job_status?.toLowerCase()))

    if (hasActiveJobs) {
      const interval = setInterval(() => {
        loadData(true)
      }, 3000)
      return () => clearInterval(interval)
    }
  }, [ingested, loadData])

  async function handleIngest(file: any) {
    setIngestingId(file.id)
    setIngestionStatus(prev => ({
      ...prev,
      [file.id]: { status: "processing", message: "Starting..." }
    }))
    
    const API_URL = {
      toString: () => {
        if (typeof window === "undefined") return "http://fastapi:8000"
        const publicUrl = process.env.NEXT_PUBLIC_API_URL
        if (publicUrl && !publicUrl.includes("fastapi")) return publicUrl
        return `http://${window.location.hostname}:8000`
      }
    } as unknown as string
    
    try {
      const token = await getToken()
      
      // Build the best available download URL
      const driveDownloadUrl = 
        file.drive_download_url
        || file.downloadUrl
        || (file.id && !file.id.startsWith("mock_")
            ? `https://drive.google.com/uc?export=download&id=${file.id}`
            : "")
      
      const response = await fetch(
        `${API_URL}/api/v1/ingest/process-file`,
        {
          method: "POST",
          headers: {
            "Authorization": `Bearer ${token}`,
            "Content-Type": "application/json"
          },
          body: JSON.stringify({
            file_id: file.id,
            file_name: file.name,
            file_type: file.effective_extension || file.name.split(".").pop()?.toLowerCase() || "pdf",
            file_size_bytes: file.size_bytes || file.size || 0,
            mime_type: file.mime_type || file.mimeType || "application/octet-stream",
            drive_download_url: driveDownloadUrl,
            content_type: detectContentType(file.mime_type || file.mimeType || "")
          })
        }
      )
      
      const result = await response.json()
      
      if (response.ok && result.success) {
        setIngestionStatus(prev => ({
          ...prev,
          [file.id]: {
            status: "processing",
            message: "AI generating posts...",
            job_id: result.job_id
          }
        }))
        
        toast.success("File accepted! AI is generating posts...")
        
        pollJobStatus(result.job_id, file.id, file.name)
      } else {
        setIngestionStatus(prev => ({
          ...prev,
          [file.id]: {
            status: "failed",
            message: result.detail || "Failed to process"
          }
        }))
        toast.error(result.detail || "Ingest failed")
      }
    } catch (err: any) {
      setIngestionStatus(prev => ({
        ...prev,
        [file.id]: { status: "failed", message: err.message }
      }))
      toast.error("Failed to connect to backend")
    } finally {
      setIngestingId(null)
    }
  }

  async function pollJobStatus(
    jobId: string,
    fileId: string,
    fileName: string
  ) {
    const API_URL = {
      toString: () => {
        if (typeof window === "undefined") return "http://fastapi:8000"
        const publicUrl = process.env.NEXT_PUBLIC_API_URL
        if (publicUrl && !publicUrl.includes("fastapi")) return publicUrl
        return `http://${window.location.hostname}:8000`
      }
    } as unknown as string
    const maxAttempts = 40
    let attempts = 0
    
    const poll = async () => {
      attempts++
      
      try {
        const token = await getToken()
        const resp = await fetch(
          `${API_URL}/api/v1/ingest/job-status/${jobId}`,
          { headers: { "Authorization": `Bearer ${token}` } }
        )
        
        if (resp.ok) {
          const status = await resp.json()
          
          if (status.status === "completed") {
            setIngestionStatus(prev => ({
              ...prev,
              [fileId]: {
                status: "completed",
                message: `✓ ${status.posts_created} posts generated!`,
                posts_count: status.posts_created
              }
            }))
            toast.success(
              `✓ ${status.posts_created} posts generated from ${fileName}! Check Approvals.`,
              { duration: 6000 }
            )
            loadData(true)
            return
          }
          
          if (status.status === "failed") {
            const errorMsg = status.error || "Processing failed"
            
            setIngestionStatus(prev => ({
              ...prev,
              [fileId]: {
                status: status.error?.includes("PHI")
                  ? "phi_blocked"
                  : "failed",
                message: status.error?.includes("PHI")
                  ? "🛡 PHI Detected — File blocked for compliance"
                  : errorMsg
              }
            }))
            
            if (status.error?.includes("PHI")) {
              toast.error("PHI detected! File blocked for HIPAA compliance.", { duration: 6000 })
            } else {
              toast.error(`Processing failed: ${errorMsg}`)
            }
            loadData(true)
            return
          }
          
          setIngestionStatus(prev => ({
            ...prev,
            [fileId]: {
              ...prev[fileId],
              message: `Processing... (${attempts}/${maxAttempts})`
            }
          }))
        }
      } catch (err) {
        console.error("Poll error:", err)
      }
      
      if (attempts < maxAttempts) {
        setTimeout(poll, 3000)
      } else {
        setIngestionStatus(prev => ({
          ...prev,
          [fileId]: {
            status: "failed",
            message: "Timed out — check Approvals page"
          }
        }))
        loadData(true)
      }
    }
    
    setTimeout(poll, 3000)
  }

  function formatBytes(bytes: number) {
    if (!bytes || bytes === 0) return "0 Bytes"
    const k = 1024
    const sizes = ["Bytes", "KB", "MB", "GB"]
    const i = Math.floor(Math.log(bytes) / Math.log(k))
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + " " + sizes[i]
  }

  function detectContentType(mimeType: string): string {
    if (!mimeType) return "medical_awareness"
    if (mimeType.startsWith("image/")) return "visual_content"
    if (mimeType.startsWith("video/")) return "video_content"
    if (mimeType.includes("pdf")) return "medical_awareness"
    if (mimeType.includes("presentation")) return "hospital_marketing"
    return "medical_awareness"
  }

  function getMediaTypeBadge(file: any): { label: string; color: string } | null {
    const mime: string = file.mime_type || ""
    const ext: string = (file.effective_extension || "").toLowerCase()
    if (mime.startsWith("image/") || ["jpg","jpeg","png","gif","webp","bmp"].includes(ext))
      return { label: "🖼️ Image", color: "bg-purple-100 text-purple-700" }
    if (mime.startsWith("video/") || ["mp4","mov","avi","webm","mpeg"].includes(ext))
      return { label: "🎥 Video", color: "bg-rose-100 text-rose-700" }
    if (mime === "application/pdf" || ext === "pdf")
      return { label: "📕 PDF", color: "bg-orange-100 text-orange-700" }
    if (mime.includes("presentation") || ["pptx","ppt"].includes(ext))
      return { label: "📊 Slides", color: "bg-amber-100 text-amber-700" }
    if (mime.includes("word") || ["doc","docx"].includes(ext))
      return { label: "📝 Doc", color: "bg-blue-100 text-blue-700" }
    return null
  }

  function willPostWithMedia(file: any): boolean {
    const mime: string = file.mime_type || ""
    const ext: string = (file.effective_extension || "").toLowerCase()
    const mediaExts = ["jpg","jpeg","png","gif","webp","mp4","mov","pdf","docx","pptx"]
    return (
      mime.startsWith("image/") ||
      mime.startsWith("video/") ||
      mime === "application/pdf" ||
      mime.includes("presentation") ||
      mime.includes("word") ||
      mediaExts.includes(ext)
    )
  }

  function getFileTypeLabel(file: any): string {
    if (file.effective_extension) return file.effective_extension.toUpperCase()
    const mime: string = file.mime_type || ""
    if (mime.startsWith("application/vnd.google-apps.")) {
      const gs = mime.split(".").pop() || "doc"
      const map: Record<string, string> = {
        document: "GDOC", spreadsheet: "GSHEET", presentation: "GSLIDE", drawing: "GDRAW",
      }
      return map[gs] || gs.toUpperCase()
    }
    const parts = mime.split("/")
    return (parts[1] || "file").toUpperCase()
  }

  function getFileCategory(file: any): "image" | "video" | "audio" | "doc" | "pdf" | "other" {
    const mime: string = file.mime_type || ""
    const ext: string = (file.effective_extension || "").toLowerCase()
    if (mime.startsWith("image/") || ["jpg","jpeg","png","gif","webp"].includes(ext)) return "image"
    if (mime.startsWith("video/") || ["mp4","mov","avi","webm","wmv"].includes(ext)) return "video"
    if (mime.startsWith("audio/") || ["mp3","wav","ogg","m4a"].includes(ext)) return "audio"
    if (ext === "pdf" || mime === "application/pdf") return "pdf"
    return "doc"
  }

  function getStatusBadge(status: string, phi: boolean) {
    const s = status?.toLowerCase()
    
    if (phi || s === "phi_blocked") {
      return (
        <span className="flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-red-50 text-red-700 border border-red-200">
          <AlertTriangle className="w-3.5 h-3.5" /> Blocked (PHI)
        </span>
      )
    }

    switch (s) {
      case "processed":
      case "completed":
        return (
          <span className="flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-green-50 text-green-700 border border-green-200">
            <CheckCircle className="w-3.5 h-3.5" /> Processed
          </span>
        )
      case "failed":
        return (
          <span className="flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-red-50 text-red-700 border border-red-200">
            <XCircle className="w-3.5 h-3.5" /> Failed
          </span>
        )
      case "received":
      case "queued":
        return (
          <span className="flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-amber-50 text-amber-700 border border-amber-200">
            <Clock className="w-3.5 h-3.5" /> In Queue
          </span>
        )
      default:
        return (
          <span className="flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-blue-50 text-blue-700 border border-blue-200">
            <Loader2 className="w-3.5 h-3.5 animate-spin" /> Ingesting...
          </span>
        )
    }
  }

  return (
    <DashboardLayout>
      <div className="max-w-7xl mx-auto px-4 py-8">
        
        {/* Header */}
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 mb-8">
          <div>
            <h1 className="text-2xl font-bold text-slate-800 flex items-center gap-2">
              <HardDrive className="text-[#1E4D8C] w-7 h-7" />
              Google Drive Content Ingestor
            </h1>
            <p className="text-slate-500 text-sm mt-1">
              Select medical reports or campaign documents to scan for PHI compliance and generate ready-to-publish social posts.
            </p>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => loadData(true)}
              disabled={loading || refreshing}
              className="p-2.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-600 transition-all disabled:opacity-50"
              title="Refresh lists"
            >
              <RefreshCw className={`w-4 h-4 ${refreshing ? "animate-spin" : ""}`} />
            </button>
            <button
              onClick={() => router.push("/settings")}
              className="flex items-center gap-2 px-4 py-2.5 bg-slate-800 hover:bg-slate-900 text-white rounded-xl text-xs font-semibold transition-all shadow-sm"
            >
              <Settings className="w-4 h-4" /> Configure Folder
            </button>
          </div>
        </div>

        {/* Folder Connected Status Card */}
        <div className="bg-gradient-to-r from-blue-50 to-indigo-50 border border-blue-100 rounded-2xl p-4 mb-8 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="w-10 h-10 rounded-full bg-blue-500/10 flex items-center justify-center text-blue-600 shrink-0">
              <Database className="w-5 h-5" />
            </div>
            <div>
              <p className="text-xs font-semibold text-blue-800 uppercase tracking-wider">Connected Folder</p>
              <p className="text-sm font-medium text-slate-700 mt-0.5 break-all">
                ID: {folderId || "Not Configured"}
              </p>
            </div>
          </div>
          {folderId && (
            <a
              href={`https://drive.google.com/drive/folders/${folderId}`}
              target="_blank"
              rel="noopener noreferrer"
              className="flex items-center gap-1 text-xs font-semibold text-blue-600 hover:text-blue-800 self-start sm:self-center bg-white px-3 py-1.5 rounded-lg border border-blue-200 transition-all"
            >
              Open Google Drive <ExternalLink className="w-3.5 h-3.5" />
            </a>
          )}
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
          
          {/* Left Column: Available Files */}
          <div className="lg:col-span-7">
            <h2 className="text-lg font-bold text-slate-800 mb-4 flex items-center gap-2">
              Available Files
              <span className="bg-slate-100 text-slate-600 text-xs px-2 py-0.5 rounded-full font-bold">
                {files.length}
              </span>
            </h2>

            {loading ? (
              <div className="bg-white rounded-2xl border border-slate-100 p-12 text-center flex flex-col items-center justify-center">
                <Loader2 className="w-8 h-8 text-blue-500 animate-spin mb-3" />
                <p className="text-slate-500 text-sm">Scanning connected folder...</p>
              </div>
            ) : files.length === 0 ? (
              <div className="bg-white rounded-2xl border border-slate-200 p-12 text-center">
                <HardDrive className="w-12 h-12 text-slate-300 mx-auto mb-3" />
                <p className="text-slate-600 font-medium">No files found</p>
                <p className="text-slate-400 text-xs mt-1">Configure a valid Google Drive folder in settings first.</p>
              </div>
            ) : (
              <div className="space-y-4">
                {files.map((file) => {
                  const isIngesting = ingestingId === file.id
                  const category = getFileCategory(file)
                  const typeLabel = getFileTypeLabel(file)
                  const isRealDrive = !file.id?.startsWith("mock_")
                  const catColors: Record<string, string> = {
                    image: "bg-purple-50 text-purple-600",
                    video: "bg-rose-50 text-rose-600",
                    audio: "bg-amber-50 text-amber-600",
                    pdf: "bg-red-50 text-red-600",
                    doc: "bg-blue-50 text-blue-600",
                    other: "bg-slate-50 text-slate-600",
                  }
                  const catEmoji: Record<string, string> = {
                    image: "🖼️", video: "🎬", audio: "🎵", pdf: "📄", doc: "📝", other: "📁",
                  }

                  return (
                    <div
                      key={file.id}
                      className="bg-white rounded-2xl border border-slate-200 p-5 hover:border-blue-300 hover:shadow-lg hover:shadow-blue-500/5 transition-all duration-200 flex flex-col md:flex-row justify-between gap-4"
                    >
                      <div className="space-y-2 max-w-xl">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className={`p-1.5 rounded-lg text-sm ${catColors[category]}`}>
                            {catEmoji[category]}
                          </span>
                          <h3 className="font-semibold text-slate-800 text-sm break-all">{file.name}</h3>
                          <span className="text-[10px] font-bold uppercase tracking-wider bg-slate-100 text-slate-500 px-2 py-0.5 rounded">
                            {typeLabel}
                          </span>
                          {isRealDrive ? (
                            <span className="text-[10px] font-bold uppercase tracking-wider bg-green-100 text-green-700 px-2 py-0.5 rounded">
                              ✓ Real Drive
                            </span>
                          ) : (
                            <span className="text-[10px] font-bold uppercase tracking-wider bg-amber-100 text-amber-700 px-2 py-0.5 rounded">
                              Demo
                            </span>
                          )}
                          {file.is_google_workspace && (
                            <span className="text-[10px] font-bold uppercase tracking-wider bg-blue-100 text-blue-700 px-2 py-0.5 rounded">
                              Auto-Export
                            </span>
                          )}
                        </div>
                        <p className="text-slate-500 text-xs leading-relaxed">
                          {file.description || (isRealDrive ? "Google Drive file" : "Demo file")}
                        </p>
                        <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-400">
                          {file.size_bytes > 0 && <span>Size: {formatBytes(file.size_bytes)}</span>}
                          {file.size_bytes > 0 && <span>•</span>}
                          {file.modified_time && (
                            <span>Updated: {new Date(file.modified_time).toLocaleDateString()}</span>
                          )}
                          {/* Media type badge */}
                          {getMediaTypeBadge(file) && (
                            <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${getMediaTypeBadge(file)!.color}`}>
                              {getMediaTypeBadge(file)!.label}
                            </span>
                          )}
                        </div>
                        {/* LinkedIn media notice */}
                        {willPostWithMedia(file) && (
                          <p className="text-[11px] text-cyan-600 font-medium flex items-center gap-1">
                            ✓ Will post with media attachment to LinkedIn
                          </p>
                        )}
                      </div>

                      <div className="flex md:flex-col justify-end items-end shrink-0">
                        <button
                          onClick={() => handleIngest(file)}
                          disabled={
                            ingestingId === file.id
                            || ingestionStatus[file.id]?.status === "processing"
                            || ingestionStatus[file.id]?.status === "completed"
                          }
                          className={`w-full md:w-auto px-4 py-2 rounded-xl text-xs font-semibold transition-all flex items-center justify-center gap-2 ${
                            ingestionStatus[file.id]?.status === "completed"
                              ? "bg-green-100 text-green-700 cursor-default"
                              : ingestionStatus[file.id]?.status === "phi_blocked"
                              ? "bg-red-100 text-red-700 cursor-default"
                              : ingestionStatus[file.id]?.status === "processing"
                              ? "bg-blue-100 text-blue-700 cursor-default"
                              : "bg-[#1E4D8C] text-white hover:bg-[#0F2044]"
                          }`}>
                          {ingestionStatus[file.id]?.status === "processing" ? (
                            <>
                              <div className="w-3 h-3 border-2 border-blue-600 border-t-transparent rounded-full animate-spin" />
                              {ingestionStatus[file.id]?.message || "Processing..."}
                            </>
                          ) : ingestionStatus[file.id]?.status === "completed" ? (
                            `✓ ${ingestionStatus[file.id]?.posts_count || 0} posts ready`
                          ) : ingestionStatus[file.id]?.status === "phi_blocked" ? (
                            "🛡 PHI Blocked"
                          ) : ingestionStatus[file.id]?.status === "failed" ? (
                            "✗ Failed — Retry"
                          ) : (
                            <>Pick Up &amp; Ingest <ArrowRight className="w-3.5 h-3.5" /></>
                          )}
                        </button>
                      </div>
                    </div>
                  )
                })}
              </div>
            )}
          </div>

          {/* Right Column: Ingested Pipeline History */}
          <div className="lg:col-span-5">
            <h2 className="text-lg font-bold text-slate-800 mb-4 flex items-center gap-2">
              Ingestion History
              <span className="bg-slate-100 text-slate-600 text-xs px-2 py-0.5 rounded-full font-bold">
                {ingested.length}
              </span>
            </h2>

            {loading ? (
              <div className="bg-white rounded-2xl border border-slate-100 p-12 text-center flex flex-col items-center justify-center">
                <Loader2 className="w-8 h-8 text-blue-500 animate-spin mb-3" />
                <p className="text-slate-500 text-sm">Loading history...</p>
              </div>
            ) : ingested.length === 0 ? (
              <div className="bg-white rounded-2xl border border-slate-200 p-8 text-center text-slate-400 text-xs">
                No files ingested yet. Pick up a file from the list to start the pipeline.
              </div>
            ) : (
              <div className="space-y-4">
                {ingested.map((item) => {
                  const dateStr = item.uploaded_at ? new Date(item.uploaded_at).toLocaleString() : ""
                  const status = item.status || "received"
                  const isPhiBlocked = item.phi_detected || status.toLowerCase() === "phi_blocked"
                  const isSuccess = status.toLowerCase() === "processed"
                  
                  return (
                    <div 
                      key={item.id} 
                      className={`bg-white rounded-2xl border p-4 transition-all ${
                        isPhiBlocked ? "border-red-200 bg-red-50/10" : "border-slate-200 hover:border-slate-300"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-3 mb-2">
                        <div>
                          <h4 className="font-semibold text-slate-800 text-xs break-all">{item.file_name}</h4>
                          <span className="text-[10px] text-slate-400 mt-0.5 block">{dateStr}</span>
                        </div>
                        {getStatusBadge(status, item.phi_detected)}
                      </div>

                      {/* Details context based on state */}
                      {isPhiBlocked && (
                        <div className="text-[11px] text-red-600 bg-red-50 p-2.5 rounded-lg border border-red-100/50 mt-2 space-y-1">
                          <p className="font-semibold flex items-center gap-1">
                            <AlertTriangle className="w-3.5 h-3.5" /> HIPAA Compliance Block
                          </p>
                          <p className="leading-relaxed">
                            PHI Scanner detected sensitive personal health identifiers (SSN / patient records). The pipeline was blocked immediately to prevent leakage.
                          </p>
                        </div>
                      )}

                      {isSuccess && (
                        <div className="mt-3 flex items-center justify-between gap-2 bg-green-50/50 p-2 rounded-xl border border-green-100">
                          <span className="text-[11px] text-green-700 font-medium">
                            ✓ Generated social media posts
                          </span>
                          <button
                            onClick={() => router.push("/approvals")}
                            className="flex items-center gap-1 px-3 py-1 bg-green-600 hover:bg-green-700 text-white rounded-lg text-[10px] font-semibold transition-all shrink-0 shadow-sm shadow-green-600/10"
                          >
                            View Approvals <ArrowRight className="w-3 h-3" />
                          </button>
                        </div>
                      )}

                      {status.toLowerCase() === "failed" && item.job_error && (
                        <div className="text-[11px] text-red-600 bg-red-50 p-2 rounded-lg border border-red-100/50 mt-2">
                          <strong>Error:</strong> {item.job_error}
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
            )}
          </div>

        </div>
      </div>
    </DashboardLayout>
  )
}
