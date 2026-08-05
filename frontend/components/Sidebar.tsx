"use client"

import { useState, useEffect } from "react"
import Link from "next/link"
import { usePathname } from "next/navigation"
import { 
  LayoutDashboard, 
  CheckSquare, 
  FileText, 
  MessageSquare, 
  BarChart2, 
  Settings, 
  Shield,
  Menu,
  X,
  LogOut,
  SendHorizonal,
  HardDrive
} from "lucide-react"
import { getPosts, tokenStore } from "@/lib/api"

const navItems = [
  { icon: LayoutDashboard, path: "/dashboard", label: "Dashboard" },
  { icon: CheckSquare, path: "/approvals", label: "Approvals", key: "approvals" },
  { icon: FileText, path: "/content/posts", label: "Content" },
  { icon: HardDrive, path: "/drive", label: "Google Drive" },
  { icon: SendHorizonal, path: "/published", label: "Published" },
  { icon: MessageSquare, path: "/feedback", label: "Feedback" },
  { icon: BarChart2, path: "/analytics", label: "Analytics" },
  { icon: Settings, path: "/settings", label: "Settings" },
  { icon: Shield, path: "/admin", label: "Admin" },
]

let cachedCount: string | null = null
let lastFetchedAt: number = 0

export default function Sidebar() {
  const pathname = usePathname()
  const [isMobileOpen, setIsMobileOpen] = useState(false)
  const [approvalsCount, setApprovalsCount] = useState<string | null>(cachedCount)

  useEffect(() => {
    async function fetchCount() {
      try {
        const token = tokenStore.get()
        if (!token) return
        const data = await getPosts({ status: "pending_review" })
        if (Array.isArray(data)) {
          const countStr = data.length > 0 ? String(data.length) : null
          cachedCount = countStr
          lastFetchedAt = Date.now()
          setApprovalsCount(countStr)
        }
      } catch {}
    }

    const postsUpdatedAt = typeof window !== "undefined" ? sessionStorage.getItem("posts_updated_at") : null
    const needsRefetch = cachedCount === null || (postsUpdatedAt && Number(postsUpdatedAt) > lastFetchedAt)

    if (needsRefetch) {
      fetchCount()
    }
  }, [])

  const handleLogout = () => {
    // Clear the auth cookie so middleware does not redirect back to dashboard
    document.cookie = "auth_token=;expires=Thu, 01 Jan 1970 00:00:00 GMT;path=/"
    // Full page navigation forces middleware to read the now-empty cookie
    window.location.href = "/login"
  }

  const NavLinks = () => (
    <>
      <p className="text-[#475569] text-xs uppercase tracking-widest px-3 mb-2">MAIN MENU</p>
      {navItems.map((item) => {
        const Icon = item.icon
        const isActive = pathname === item.path
        const badge = item.key === "approvals" ? approvalsCount : null
        return (
          <Link
            key={item.path}
            href={item.path}
            className={`flex items-center gap-3 px-3 py-2.5 rounded-lg mb-1 text-sm font-medium cursor-pointer transition-all duration-200 ${
              isActive 
                ? "bg-gradient-to-r from-[#1E4D8C] to-[#1A3260] text-white shadow-[0_2px_8px_rgba(14,165,201,0.2)]" 
                : "text-[#94A3B8] hover:bg-[#1A3260] hover:text-white"
            }`}
          >
            <Icon className={`w-5 h-5 ${isActive ? "text-[#0EA5C9]" : ""}`} />
            <span>{item.label}</span>
            {badge && (
              <span className="ml-auto bg-[#F59E0B] text-black text-xs px-2 py-0.5 rounded-full font-bold">
                {badge}
              </span>
            )}
          </Link>
        )
      })}
    </>
  )

  return (
    <>
      {/* Mobile overlay */}
      {isMobileOpen && (
        <div
          className="fixed inset-0 bg-black/50 z-40 lg:hidden"
          onClick={() => setIsMobileOpen(false)}
        />
      )}

      {/* Mobile hamburger button */}
      <button
        className="lg:hidden fixed top-4 left-4 z-50 p-2 bg-[#0F2044] rounded-lg text-white"
        onClick={() => setIsMobileOpen(true)}
      >
        <Menu className="w-6 h-6" />
      </button>

      {/* Sidebar */}
      <aside
        className={`fixed top-0 left-0 z-50 h-full w-[260px] bg-[#0F2044] text-white flex flex-col transition-transform duration-300 lg:translate-x-0 ${
          isMobileOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        {/* Mobile close button */}
        <button
          className="lg:hidden absolute top-4 right-4 p-2 text-white/70 hover:text-white"
          onClick={() => setIsMobileOpen(false)}
        >
          <X className="w-6 h-6" />
        </button>

        {/* Logo */}
        <div className="p-6 border-b border-[#1A3260] pb-6">
          <div className="flex items-center gap-3 mb-2">
            <div className="w-9 h-9 bg-[#0EA5C9] rounded-lg flex items-center justify-center">
              <span className="text-white font-bold text-xl">H</span>
            </div>
            <div>
              <h1 className="font-bold text-lg">
                <span className="text-white">Hello</span>
                <span className="text-[#0EA5C9]">Hospital</span>
              </h1>
            </div>
          </div>
          <p className="text-[#94A3B8] text-xs uppercase tracking-widest ml-12">AI Platform</p>
        </div>

        {/* Navigation */}
        <nav className="flex-1 px-4 py-4 overflow-y-auto relative">
          <NavLinks />
          {/* Gradient overlay at bottom */}
          <div className="absolute bottom-0 left-0 right-0 h-24 bg-gradient-to-t from-[#0F2044] to-transparent pointer-events-none" />
        </nav>

        {/* User info */}
        <div className="p-4 border-t border-[#1A3260]">
          <div className="flex items-center gap-3 mb-2">
            <div className="w-10 h-10 bg-[#0EA5C9] rounded-full flex items-center justify-center">
              <span className="text-white font-semibold text-sm">AU</span>
            </div>
            <div>
              <p className="text-sm font-medium text-white">Admin User</p>
              <p className="text-xs text-[#94A3B8]">Administrator</p>
            </div>
          </div>
          <button
            onClick={handleLogout}
            className="flex items-center gap-2 text-sm text-[#94A3B8] hover:text-white mt-2 transition-colors"
          >
            <LogOut className="w-4 h-4" />
            <span>Logout</span>
          </button>
        </div>
      </aside>
    </>
  )
}
