"use client"
import Sidebar from "./Sidebar"
import { Bell, Search, LogOut, Settings, User } from "lucide-react"
import { auth, getPosts, getFeedback } from "@/lib/api"
import { useState, useEffect, useRef } from "react"
import { useRouter } from "next/navigation"

/** Read the auth_token cookie value directly from the browser */
function getAuthCookie(): string | null {
  if (typeof document === "undefined") return null
  const m = document.cookie.match(/(?:^|;\s*)auth_token=([^;]+)/)
  return m ? decodeURIComponent(m[1]) : null
}

export default function DashboardLayout({
  children,
  title = "Dashboard"
}: {
  children: React.ReactNode
  title?: string
}) {
  const router = useRouter()
  const user = auth.getUser()
  const [today, setToday] = useState("")
  const [showSearch, setShowSearch] = useState(false)
  const [showNotifications, setShowNotifications] = useState(false)
  const [showProfile, setShowProfile] = useState(false)
  const [searchQuery, setSearchQuery] = useState("")
  const [posts, setPosts] = useState<any[]>([])
  const [feedback, setFeedback] = useState<any[]>([])
  const searchRef = useRef<HTMLDivElement>(null)
  const notificationRef = useRef<HTMLDivElement>(null)
  const profileRef = useRef<HTMLDivElement>(null)
  
  // ── Auth guard ──────────────────────────────────────────────────────
  // Runs on mount AND on every bfcache restore (back/forward navigation).
  // If the auth cookie is gone, redirect to login and replace the history
  // entry so the user cannot press Forward to return to the dashboard.
  useEffect(() => {
    const checkAuth = () => {
      if (!getAuthCookie()) {
        router.replace("/login")
      }
    }
    // Check immediately on mount
    checkAuth()
    // Also check when the browser restores this page from bfcache
    window.addEventListener("pageshow", checkAuth)
    return () => window.removeEventListener("pageshow", checkAuth)
  }, [router])

  useEffect(() => {
    setToday(new Date().toLocaleDateString("en-US", {
      weekday: "long", year: "numeric", month: "long", day: "numeric"
    }))
  }, [])

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (searchRef.current && !searchRef.current.contains(event.target as Node)) {
        setShowSearch(false)
      }
      if (notificationRef.current && !notificationRef.current.contains(event.target as Node)) {
        setShowNotifications(false)
      }
      if (profileRef.current && !profileRef.current.contains(event.target as Node)) {
        setShowProfile(false)
      }
    }
    document.addEventListener("mousedown", handleClickOutside)
    return () => document.removeEventListener("mousedown", handleClickOutside)
  }, [])

  // Load search & notification data from backend when toggled or mounted
  useEffect(() => {
    async function loadData() {
      try {
        const [postsData, feedbackData] = await Promise.all([
          getPosts().catch(() => []),
          getFeedback().catch(() => [])
        ])
        setPosts(Array.isArray(postsData) ? postsData : [])
        setFeedback(Array.isArray(feedbackData) ? feedbackData : [])
      } catch (err) {
        console.error("Failed to load search and notification data:", err)
      }
    }
    if (getAuthCookie()) {
      loadData()
    }
  }, [showSearch, showNotifications])

  const getSearchResults = (): any[] => {
    if (!searchQuery) return []
    const q = searchQuery.toLowerCase()
    const matchingPosts = posts
      .filter(p => p.content?.toLowerCase().includes(q) || p.file_name?.toLowerCase().includes(q) || p.platform?.toLowerCase().includes(q))
      .map(p => ({
        id: p.id,
        type: 'post',
        title: p.file_name || p.content?.substring(0, 40) || 'Post Detail',
        platform: p.platform,
        status: p.status,
      }))
    const matchingFeedback = feedback
      .filter(f => f.original_text?.toLowerCase().includes(q) || f.source?.toLowerCase().includes(q))
      .map(f => ({
        id: f.id,
        type: 'feedback',
        title: f.original_text?.substring(0, 40) || 'Patient Feedback',
        source: f.source,
        sentiment: f.sentiment,
      }))
    return [...matchingPosts, ...matchingFeedback]
  }

  const searchResults = getSearchResults()

  const getNotifications = () => {
    const list: any[] = []
    
    // Add PHI quarantined posts
    posts.forEach(p => {
      if (p.status === 'phi_quarantined') {
        list.push({
          id: `phi-${p.id}`,
          type: 'phi',
          title: 'PHI Alert',
          message: `PHI detected in ${p.file_name || 'uploaded file'}`,
          time: p.updated_at ? new Date(p.updated_at).toLocaleTimeString() : 'Recent',
          read: false,
          link: `/content/posts/${p.id}`
        })
      } else if (p.status === 'pending_review') {
        list.push({
          id: `review-${p.id}`,
          type: 'approved',
          title: 'Post Pending Review',
          message: `New post pending review: ${p.file_name || p.content?.substring(0, 30)}`,
          time: p.updated_at ? new Date(p.updated_at).toLocaleTimeString() : 'Recent',
          read: false,
          link: `/content/posts/${p.id}`
        })
      } else if (p.status === 'published') {
        list.push({
          id: `pub-${p.id}`,
          type: 'published',
          title: 'Post Published',
          message: `Post published successfully to ${p.platform}`,
          time: p.updated_at ? new Date(p.updated_at).toLocaleTimeString() : 'Recent',
          read: true,
          link: `/content/posts/${p.id}`
        })
      }
    })

    // Add escalated feedback
    feedback.forEach(f => {
      if (f.is_escalated && !f.is_resolved) {
        list.push({
          id: `feed-${f.id}`,
          type: 'escalated',
          title: 'Feedback Escalated',
          message: `Critical feedback escalated: ${f.original_text?.substring(0, 30)}...`,
          time: f.received_at ? new Date(f.received_at).toLocaleTimeString() : 'Recent',
          read: false,
          link: `/feedback`
        })
      }
    })

    return list.slice(0, 10) // show top 10
  }

  const notifications = getNotifications()

  const handleLogout = () => {
    auth.clear()
    router.push("/login")
  }

  return (
    <div className="flex min-h-screen w-full bg-page-bg">
      <Sidebar />

      {/* Main area */}
      <div className="ml-[260px] flex min-h-screen flex-1 flex-col w-[calc(100%-260px)] lg:ml-[260px] lg:w-[calc(100%-260px)] md:ml-0 md:w-full">
        {/* Header */}
        <div className="h-16 bg-white border-b border-border flex items-center justify-between px-8 sticky top-0 z-40 flex-shrink-0">
          <div className="flex items-center gap-3">
            <span className="text-lg font-semibold text-navy">{title}</span>
            <span className="text-sm text-muted">{today}</span>
          </div>

          <div className="flex items-center gap-2">
            {/* Search */}
            <div className="relative" ref={searchRef}>
              <button 
                onClick={() => setShowSearch(!showSearch)}
                className="p-2 rounded-lg border-none bg-none cursor-pointer text-muted flex items-center justify-center transition-colors hover:bg-page-bg"
              >
                <Search size={18} />
              </button>
              {showSearch && (
                <div className="absolute right-0 top-12 w-80 bg-white rounded-lg shadow-lg border border-border p-4 z-50">
                  <input
                    type="text"
                    placeholder="Search posts, feedback..."
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    className="w-full px-3 py-2 border border-border rounded-lg focus:outline-none focus:border-accent text-sm"
                    autoFocus
                  />
                  {searchQuery && (
                    <div className="mt-3 space-y-2 max-h-60 overflow-y-auto">
                      <p className="text-xs text-muted">Search results for "{searchQuery}"</p>
                      {searchResults.length === 0 ? (
                        <p className="text-xs text-muted p-2">No results found</p>
                      ) : (
                        searchResults.slice(0, 5).map((result) => (
                          <div 
                            key={`${result.type}-${result.id}`} 
                            onClick={() => router.push(result.type === 'post' ? `/content/posts/${result.id}` : '/feedback')}
                            className="p-2 hover:bg-page-bg rounded cursor-pointer"
                          >
                            <p className="text-sm text-slate-700 truncate">{result.title}</p>
                            <p className="text-xs text-muted">
                              {result.type === 'post' ? `${result.platform} • ${result.status?.replace('_', ' ')}` : `${result.source} • ${result.sentiment}`}
                            </p>
                          </div>
                        ))
                      )}
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* Notifications */}
            <div className="relative" ref={notificationRef}>
              <button 
                onClick={() => setShowNotifications(!showNotifications)}
                className="p-2 rounded-lg border-none bg-none cursor-pointer text-muted relative flex items-center justify-center transition-colors hover:bg-page-bg"
              >
                <Bell size={18} />
                {notifications.some(n => !n.read) && (
                  <span className="absolute top-1 right-1 w-2 h-2 bg-danger rounded-full border-2 border-white" />
                )}
              </button>
              {showNotifications && (
                <div className="absolute right-0 top-12 w-80 bg-white rounded-lg shadow-lg border border-border z-50">
                  <div className="p-4 border-b border-border">
                    <h3 className="font-semibold text-slate-700">Notifications</h3>
                  </div>
                  <div className="max-h-80 overflow-y-auto">
                    {notifications.length === 0 ? (
                      <div className="p-8 text-center text-sm text-muted">
                        No new notifications
                      </div>
                    ) : (
                      notifications.slice(0, 6).map((notification) => (
                        <div 
                          key={notification.id} 
                          onClick={() => router.push(notification.link)}
                          className={`p-4 hover:bg-page-bg border-b border-border cursor-pointer ${!notification.read ? 'bg-slate-50' : ''}`}
                        >
                          <div className="flex gap-3">
                            <div className={`w-2 h-2 rounded-full mt-2 flex-shrink-0 ${
                              notification.type === 'phi' ? 'bg-danger' :
                              notification.type === 'approved' ? 'bg-success' :
                              notification.type === 'published' ? 'bg-accent' :
                              notification.type === 'escalated' ? 'bg-danger' :
                              'bg-muted'
                            }`} />
                            <div>
                              <p className="text-sm text-slate-700">{notification.message}</p>
                              <p className="text-xs text-muted mt-1">{notification.time}</p>
                            </div>
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                  <div className="p-3 border-t border-border">
                    <button onClick={() => router.push('/content/posts')} className="text-sm text-accent hover:underline w-full text-center">View all posts</button>
                  </div>
                </div>
              )}
            </div>

            {/* Profile */}
            <div className="relative" ref={profileRef}>
              <button 
                onClick={() => setShowProfile(!showProfile)}
                className="w-9 h-9 rounded-full bg-accent flex items-center justify-center text-sm font-semibold text-white cursor-pointer ml-1 hover:opacity-90 transition-opacity"
              >
                {user?.email?.[0]?.toUpperCase() ?? "A"}
              </button>
              {showProfile && (
                <div className="absolute right-0 top-12 w-48 bg-white rounded-lg shadow-lg border border-border z-50">
                  <div className="p-4 border-b border-border">
                    <p className="text-sm font-medium text-slate-700">{user?.email || "admin@test.com"}</p>
                    <p className="text-xs text-muted">Admin</p>
                  </div>
                  <div className="py-2">
                    <button className="w-full px-4 py-2 text-left text-sm text-slate-700 hover:bg-page-bg flex items-center gap-2">
                      <User size={16} />
                      Profile
                    </button>
                    <button className="w-full px-4 py-2 text-left text-sm text-slate-700 hover:bg-page-bg flex items-center gap-2">
                      <Settings size={16} />
                      Settings
                    </button>
                    <button 
                      onClick={handleLogout}
                      className="w-full px-4 py-2 text-left text-sm text-danger hover:bg-page-bg flex items-center gap-2"
                    >
                      <LogOut size={16} />
                      Logout
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Content */}
        <div className="p-8 flex-1">
          {children}
        </div>
      </div>
    </div>
  )
}