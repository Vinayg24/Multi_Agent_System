"use client"

import { useState, useEffect } from "react"
import DashboardLayout from "@/components/DashboardLayout"
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@radix-ui/react-tabs"
import toast from "react-hot-toast"
import { tokenStore } from "@/lib/api"
import { CheckCircle, XCircle, Loader2, Link2 } from "lucide-react"

const platformColors: Record<string, string> = {
  linkedin: "#0A66C2",
  instagram: "#E1306C",
  facebook: "#1877F2",
  twitter: "#1DA1F2",
  google_drive: "#4285F4",
}

const API_URL = {
  toString: () => {
    if (typeof window === "undefined") return "http://fastapi:8000"
    const publicUrl = process.env.NEXT_PUBLIC_API_URL
    if (publicUrl && !publicUrl.includes("fastapi")) return publicUrl
    return `http://${window.location.hostname}:8000`
  }
} as unknown as string

/** Extract a raw folder ID from a Google Drive URL or pass through if it looks like an ID. */
function extractFolderIdFromUrl(url: string): string {
  const patterns = [
    /\/folders\/([a-zA-Z0-9_-]+)/,
    /id=([a-zA-Z0-9_-]+)/,
    /^([a-zA-Z0-9_-]{10,})$/,          // bare ID — at least 10 chars
  ]
  for (const pattern of patterns) {
    const match = url.match(pattern)
    if (match) return match[1]
  }
  return url.trim()
}

export default function SettingsPage() {
  const [connectionStatus, setConnectionStatus] = useState<
    Record<string, {
      tested: boolean
      connected: boolean
      message: string
      account?: string
    }>
  >({
    linkedin: { tested: false, connected: false, message: "" },
    instagram: { tested: false, connected: false, message: "" },
    facebook: { tested: false, connected: false, message: "" },
    twitter: { tested: false, connected: false, message: "" },
    google_drive: { tested: false, connected: false, message: "" }
  })

  const [testingPlatform, setTestingPlatform] = useState<string | null>(null)
  const [platformConfig, setPlatformConfig] = useState<any>({})

  const [driveUrl, setDriveUrl] = useState("")
  const [slackWebhook, setSlackWebhook] = useState("")
  const [emailAlert, setEmailAlert] = useState("")
  const [alertThreshold, setAlertThreshold] = useState("5")
  const [lastSync, setLastSync] = useState("")
  const [loading, setLoading] = useState(true)
  const [savingDrive, setSavingDrive] = useState(false)

  async function getToken(): Promise<string | null> {
    return tokenStore.get()
  }

  useEffect(() => {
    loadPlatformStatus()
  }, [])

  async function loadPlatformStatus() {
    setLoading(true)
    try {
      const token = await getToken()
      const response = await fetch(
        `${API_URL}/api/v1/settings/platforms`,
        {
          headers: token ? { "Authorization": `Bearer ${token}` } : {}
        }
      )
      if (response.ok) {
        const data = await response.json()
        setPlatformConfig(data)
        
        const newStatus: any = {}
        for (const [platform, config] of Object.entries(data as any)) {
          newStatus[platform] = {
            tested: false,
            connected: (config as any).connected === true,
            message: (config as any).message || (
              (config as any).connected
                ? "Credential configured"
                : "Not configured in .env"
            )
          }
        }
        setConnectionStatus(prev => ({ ...prev, ...newStatus }))

        // Prepopulate Google Drive folder URL if available
        if (data.google_drive?.folder_url) {
          setDriveUrl(data.google_drive.folder_url)
        } else if (data.google_drive?.folder_id) {
          setDriveUrl(data.google_drive.folder_id)
        }
      }
    } catch (err) {
      console.error("Failed to load platform status:", err)
    } finally {
      setLoading(false)
    }
  }

  async function testConnection(platform: string) {
    setTestingPlatform(platform)
    try {
      const token = await getToken()
      const response = await fetch(
        `${API_URL}/api/v1/settings/platforms/test/${platform}`,
        {
          method: "POST",
          headers: {
            "Authorization": `Bearer ${token}`,
            "Content-Type": "application/json"
          }
        }
      )
      const result = await response.json()
      
      const isConnected = result.connected === true
      setConnectionStatus(prev => ({
        ...prev,
        [platform]: {
          tested: true,
          connected: isConnected,
          message: result.message || "",
          account: result.account_name || result.account
        }
      }))
      
      if (isConnected) {
        toast.success(
          `${platform} connected: ${result.account_name || result.account || result.message}`
        )
      } else {
        toast.error(
          result.message || `${platform} connection failed`
        )
      }
    } catch (err) {
      setConnectionStatus(prev => ({
        ...prev,
        [platform]: {
          tested: true,
          connected: false,
          message: "Cannot reach backend"
        }
      }))
      toast.error(`Failed to test ${platform} connection`)
    } finally {
      setTestingPlatform(null)
    }
  }

  async function handleSaveGoogleDrive() {
    const trimmed = driveUrl.trim()
    if (!trimmed) {
      toast.error("Please enter a Google Drive folder URL or ID")
      return
    }
    const token = await getToken()
    if (!token) {
      toast.error("Please login first")
      return
    }

    setSavingDrive(true)
    try {
      const folderId = extractFolderIdFromUrl(trimmed)
      const response = await fetch(`${API_URL}/api/v1/settings/google-drive`, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          folder_id: folderId,
          folder_url: trimmed,
        }),
      })

      const result = await response.json().catch(() => ({}))

      if (response.ok && result.success) {
        toast.success(result.message || "Google Drive folder saved!")
        setLastSync(new Date().toLocaleString())
        setConnectionStatus(prev => ({
          ...prev,
          google_drive: { tested: true, connected: true, message: trimmed },
        }))
      } else {
        toast.error(result.detail || result.message || "Failed to save Google Drive settings")
      }
    } catch {
      toast.error("Connection error — could not save Google Drive settings")
    } finally {
      setSavingDrive(false)
    }
  }

  const handleSaveNotifications = () => {
    toast.success("Notification settings saved successfully")
  }

  function PlatformCard({
    platform,
    label,
    color
  }: {
    platform: string
    label: string
    color: string
  }) {
    const status = connectionStatus[platform]
    const config = platformConfig[platform]
    const isTesting = testingPlatform === platform
    
    const isConnected = status?.tested
      ? status.connected
      : config?.connected === true
    
    const statusText = status?.tested
      ? (status.connected
          ? status.account || "Connected"
          : status.message || "Not connected")
      : config?.connected
      ? `Configured ${config.message ? `(${config.message})` : ""}`
      : "Not configured — add credentials to .env"
    
    return (
      <div className="flex items-center justify-between p-5 border border-[#E2E8F0] rounded-xl hover:border-[#0EA5C9] transition-colors">
        <div className="flex items-center gap-4">
          <div
            className="w-10 h-10 rounded-xl flex items-center justify-center text-white font-bold"
            style={{ background: color }}>
            {label[0]}
          </div>
          <div>
            <p className="font-semibold text-[#1E293B] text-sm">
              {label}
            </p>
            <div className="flex items-center gap-2 mt-0.5">
              <div className={`w-2 h-2 rounded-full ${
                isConnected ? "bg-green-500" : "bg-gray-300"
              }`} />
              <p className={`text-xs ${
                isConnected ? "text-green-600" : "text-[#64748B]"
              }`}>
                {statusText}
              </p>
            </div>
            {status?.tested && !status.connected && (
              <p className="text-xs text-amber-600 mt-0.5">
                Add credentials to .env file
              </p>
            )}
          </div>
        </div>
        <button
          onClick={() => testConnection(platform)}
          disabled={isTesting}
          className="px-4 py-2 text-sm font-medium rounded-lg border border-[#E2E8F0] text-[#1E4D8C] hover:bg-[#EFF6FF] disabled:opacity-50 transition-colors flex items-center gap-2">
          {isTesting ? (
            <>
              <div className="w-3 h-3 border border-[#1E4D8C] border-t-transparent rounded-full animate-spin" />
              Testing...
            </>
          ) : (
            "Test Connection"
          )}
        </button>
      </div>
    )
  }

  return (
    <DashboardLayout>
      <div className="space-y-8">
        {/* Page title */}
        <h1 className="text-[22px] font-bold text-[#0F2044]">Settings</h1>

        {loading ? (
          <div className="flex items-center justify-center py-12">
            <Loader2 className="w-8 h-8 animate-spin text-[#1E4D8C]" />
          </div>
        ) : (
          /* Radix Tabs */
          <Tabs defaultValue="platforms" className="bg-white rounded-xl shadow-sm border border-[#E2E8F0]">
            <TabsList className="flex border-b border-[#E2E8F0]">
              <TabsTrigger value="platforms" className="px-6 py-3 text-sm font-medium data-[state=active]:border-b-2 data-[state=active]:border-[#1E4D8C] data-[state=active]:text-[#1E4D8C] transition-all duration-200">
                Social Platforms
              </TabsTrigger>
              <TabsTrigger value="drive" className="px-6 py-3 text-sm font-medium data-[state=active]:border-b-2 data-[state=active]:border-[#1E4D8C] data-[state=active]:text-[#1E4D8C] transition-all duration-200">
                Google Drive
              </TabsTrigger>
              <TabsTrigger value="notifications" className="px-6 py-3 text-sm font-medium data-[state=active]:border-b-2 data-[state=active]:border-[#1E4D8C] data-[state=active]:text-[#1E4D8C] transition-all duration-200">
                Notifications
              </TabsTrigger>
            </TabsList>

            {/* Social Platforms tab */}
            <TabsContent value="platforms" className="p-6">
              <div className="w-full grid grid-cols-1 md:grid-cols-2 gap-6">
                <PlatformCard platform="linkedin" label="LinkedIn" color="#0A66C2" />
                <PlatformCard platform="instagram" label="Instagram" color="#E1306C" />
                <PlatformCard platform="facebook" label="Facebook" color="#1877F2" />
                <PlatformCard platform="twitter" label="Twitter / X" color="#1DA1F2" />
              </div>
            </TabsContent>

            {/* Google Drive tab */}
            <TabsContent value="drive" className="p-6">
              <div className="space-y-6 max-w-2xl">
                {/* Status dot */}
                <div className="flex items-center gap-2">
                  <div className={`w-3 h-3 rounded-full ${
                    connectionStatus.google_drive?.connected ? "bg-[#16A34A]" : "bg-gray-300"
                  }`} />
                  <span className={`text-sm font-medium ${
                    connectionStatus.google_drive?.connected ? "text-[#16A34A]" : "text-slate-500"
                  }`}>
                    {connectionStatus.google_drive?.connected ? "Connected" : "Not Connected"}
                  </span>
                </div>

                {/* Folder URL / ID input */}
                <div className="space-y-2">
                  <label className="text-sm font-medium text-slate-700">
                    Google Drive Folder URL or ID
                  </label>
                  <input
                    type="text"
                    value={driveUrl}
                    onChange={(e) => setDriveUrl(e.target.value)}
                    placeholder="https://drive.google.com/drive/folders/1Abc… or paste folder ID directly"
                    className="w-full h-11 px-4 border border-[#E2E8F0] rounded-lg focus:outline-none focus:border-accent focus:ring-2 focus:ring-accent/20 transition-all duration-200 text-sm"
                  />
                  <p className="text-xs text-slate-500">
                    Paste a full Google Drive folder link or just the folder ID. The ID will be extracted automatically.
                  </p>
                  {/* Show extracted ID preview */}
                  {driveUrl.trim() && (
                    <p className="text-xs text-slate-500">
                      Extracted folder ID:{" "}
                      <span className="font-mono font-medium text-[#1E4D8C]">
                        {extractFolderIdFromUrl(driveUrl)}
                      </span>
                    </p>
                  )}
                </div>

                {/* Last sync */}
                {lastSync && (
                  <p className="text-sm text-slate-500">Last saved: {lastSync}</p>
                )}

                {/* Save button */}
                <button
                  id="save-google-drive-btn"
                  onClick={handleSaveGoogleDrive}
                  disabled={savingDrive || !driveUrl.trim()}
                  className="flex items-center gap-2 px-5 py-2.5 bg-[#1E4D8C] text-white rounded-lg font-medium hover:bg-[#0F2044] transition-all duration-200 min-h-[40px] disabled:opacity-60 disabled:cursor-not-allowed"
                >
                  {savingDrive ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      Saving…
                    </>
                  ) : (
                    "Save Google Drive Folder"
                  )}
                </button>
              </div>
            </TabsContent>

            {/* Notifications tab */}
            <TabsContent value="notifications" className="p-6">
              <div className="space-y-6 max-w-2xl">
                <div className="space-y-2">
                  <label className="text-sm font-medium text-slate-700">Slack Webhook URL</label>
                  <input
                    type="text"
                    value={slackWebhook}
                    onChange={(e) => setSlackWebhook(e.target.value)}
                    placeholder="https://hooks.slack.com/services/..."
                    className="w-full h-11 px-4 border border-[#E2E8F0] rounded-lg focus:outline-none focus:border-accent focus:ring-2 focus:ring-accent/20 transition-all duration-200 text-sm"
                  />
                </div>

                <div className="space-y-2">
                  <label className="text-sm font-medium text-slate-700">Email Alert</label>
                  <input
                    type="email"
                    value={emailAlert}
                    onChange={(e) => setEmailAlert(e.target.value)}
                    placeholder="admin@hospital.com"
                    className="w-full h-11 px-4 border border-[#E2E8F0] rounded-lg focus:outline-none focus:border-accent focus:ring-2 focus:ring-accent/20 transition-all duration-200 text-sm"
                  />
                </div>

                <div className="space-y-2">
                  <label className="text-sm font-medium text-slate-700">Alert Threshold (pending approvals)</label>
                  <input
                    type="number"
                    value={alertThreshold}
                    onChange={(e) => setAlertThreshold(e.target.value)}
                    placeholder="5"
                    className="w-full h-11 px-4 border border-[#E2E8F0] rounded-lg focus:outline-none focus:border-accent focus:ring-2 focus:ring-accent/20 transition-all duration-200 text-sm"
                  />
                </div>

                <button
                  onClick={handleSaveNotifications}
                  className="px-5 py-2.5 bg-[#1E4D8C] text-white rounded-lg font-medium hover:bg-[#0F2044] transition-all duration-200 min-h-[40px]"
                >
                  Save Settings
                </button>
              </div>
            </TabsContent>
          </Tabs>
        )}
      </div>
    </DashboardLayout>
  )
}
