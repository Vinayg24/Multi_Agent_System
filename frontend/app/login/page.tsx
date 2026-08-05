"use client"
import { useState, useEffect } from "react"
import { useRouter } from "next/navigation"
import { Eye, EyeOff, Loader2, ShieldCheck, Zap, Globe } from "lucide-react"
import { login } from "@/lib/api"

function getAuthCookie(): string | null {
  if (typeof document === "undefined") return null
  const m = document.cookie.match(/(?:^|;\s*)auth_token=([^;]+)/)
  return m ? decodeURIComponent(m[1]) : null
}

const features = [
  { icon: Zap,         text: "AI-Powered Content Generation" },
  { icon: ShieldCheck, text: "Automatic PHI Detection" },
  { icon: Globe,       text: "Multi-Platform Publishing" },
]

export default function LoginPage() {
  const router = useRouter()
  const [email, setEmail]       = useState("")
  const [password, setPassword] = useState("")
  const [show, setShow]         = useState(false)
  const [loading, setLoading]   = useState(false)
  const [error, setError]       = useState("")

  // If the user already has a valid cookie (e.g. pressed Back from the dashboard),
  // redirect them forward to the dashboard immediately.
  useEffect(() => {
    const redirectIfAuthed = () => {
      if (getAuthCookie()) {
        window.location.replace("/dashboard")
      }
    }
    redirectIfAuthed()
    window.addEventListener("pageshow", redirectIfAuthed)
    return () => window.removeEventListener("pageshow", redirectIfAuthed)
  }, [])

  async function handleSubmit(e?: React.FormEvent) {
    e?.preventDefault()
    if (!email || !password) { setError("Please enter email and password"); return }
    setLoading(true)
    setError("")
    try {
      await login(email, password)
      router.push("/dashboard")
    } catch {
      setError("Invalid email or password")
    } finally {
      setLoading(false)
    }
  }

  return (
    <div style={{ display: "flex", minHeight: "100vh", width: "100%", fontFamily: "'Inter', -apple-system, sans-serif" }}>

      {/* ── Left brand panel ── */}
      <div style={{
        width: "460px",
        minHeight: "100vh",
        flexShrink: 0,
        background: "linear-gradient(135deg, #0F2044 0%, #1A3260 100%)",
        display: "flex",
        flexDirection: "column",
        justifyContent: "center",
        padding: "48px",
      }}
      >
        {/* Logo */}
        <div style={{ marginBottom: "48px" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "12px", marginBottom: "8px" }}>
            <div style={{
              width: "44px", height: "44px",
              background: "#0EA5C9",
              borderRadius: "12px",
              display: "flex", alignItems: "center", justifyContent: "center",
            }}>
              <span style={{ color: "#fff", fontWeight: 800, fontSize: "22px" }}>H</span>
            </div>
            <span style={{ color: "#fff", fontWeight: 700, fontSize: "22px" }}>
              Hello<span style={{ color: "#0EA5C9" }}>Hospital</span>
            </span>
          </div>
          <p style={{ color: "#94A3B8", fontSize: "12px", letterSpacing: "0.15em", textTransform: "uppercase", paddingLeft: "56px" }}>
            AI Automation Platform
          </p>
        </div>

        {/* Feature list */}
        <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
          {features.map(({ icon: Icon, text }) => (
            <div key={text} style={{
              display: "flex", alignItems: "center", gap: "16px",
              padding: "16px",
              background: "rgba(255,255,255,0.05)",
              border: "1px solid rgba(255,255,255,0.1)",
              borderRadius: "12px",
            }}>
              <div style={{
                width: "38px", height: "38px", flexShrink: 0,
                background: "#0EA5C9",
                borderRadius: "10px",
                display: "flex", alignItems: "center", justifyContent: "center",
              }}>
                <Icon size={18} color="#fff" />
              </div>
              <span style={{ color: "#fff", fontSize: "14px", fontWeight: 500 }}>{text}</span>
            </div>
          ))}
        </div>
      </div>

      {/* ── Right login panel ── */}
      <div style={{
        flex: 1,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: "32px 24px",
        background: "#F8FAFC",
      }}>
        <div style={{
          width: "100%",
          maxWidth: "440px",
          background: "#fff",
          borderRadius: "20px",
          padding: "48px",
          border: "1px solid #E2E8F0",
          boxShadow: "0 4px 24px rgba(15,32,68,0.08)",
        }}>
          {/* Card header */}
          <div style={{ textAlign: "center", marginBottom: "32px" }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: "8px", marginBottom: "8px" }}>
              <div style={{
                width: "36px", height: "36px",
                background: "#0EA5C9",
                borderRadius: "8px",
                display: "flex", alignItems: "center", justifyContent: "center",
              }}>
                <span style={{ color: "#fff", fontWeight: 700, fontSize: "18px" }}>H</span>
              </div>
              <h1 style={{ margin: 0, fontSize: "20px", fontWeight: 700, color: "#0F2044" }}>
                Hello<span style={{ color: "#0EA5C9" }}>Hospital</span>
              </h1>
            </div>
            <p style={{ margin: 0, fontSize: "14px", color: "#64748B", marginTop: "4px" }}>
              Sign in to your account
            </p>
            <div style={{ height: "1px", background: "#E2E8F0", marginTop: "24px" }} />
          </div>

          {/* Form */}
          <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: "20px" }}>
            {/* Email */}
            <div>
              <label
                htmlFor="email"
                style={{ display: "block", fontSize: "13px", fontWeight: 600, color: "#374151", marginBottom: "8px" }}
              >
                Email Address
              </label>
              <input
                id="email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="admin@hellohospital.com"
                required
                style={{
                  width: "100%",
                  height: "48px",
                  padding: "0 16px",
                  border: "1.5px solid #E2E8F0",
                  borderRadius: "10px",
                  fontSize: "14px",
                  color: "#1E293B",
                  background: "#F8FAFC",
                  outline: "none",
                  boxSizing: "border-box",
                  transition: "border-color 0.2s",
                }}
                onFocus={(e) => { e.target.style.borderColor = "#0EA5C9"; e.target.style.background = "#fff" }}
                onBlur={(e)  => { e.target.style.borderColor = "#E2E8F0"; e.target.style.background = "#F8FAFC" }}
              />
            </div>

            {/* Password */}
            <div>
              <label
                htmlFor="password"
                style={{ display: "block", fontSize: "13px", fontWeight: 600, color: "#374151", marginBottom: "8px" }}
              >
                Password
              </label>
              <div style={{ position: "relative" }}>
                <input
                  id="password"
                  type={show ? "text" : "password"}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  required
                  style={{
                    width: "100%",
                    height: "48px",
                    padding: "0 48px 0 16px",
                    border: "1.5px solid #E2E8F0",
                    borderRadius: "10px",
                    fontSize: "14px",
                    color: "#1E293B",
                    background: "#F8FAFC",
                    outline: "none",
                    boxSizing: "border-box",
                    transition: "border-color 0.2s",
                  }}
                  onFocus={(e) => { e.target.style.borderColor = "#0EA5C9"; e.target.style.background = "#fff" }}
                  onBlur={(e)  => { e.target.style.borderColor = "#E2E8F0"; e.target.style.background = "#F8FAFC" }}
                />
                <button
                  type="button"
                  onClick={() => setShow(!show)}
                  style={{
                    position: "absolute",
                    right: "14px",
                    top: "50%",
                    transform: "translateY(-50%)",
                    background: "none",
                    border: "none",
                    cursor: "pointer",
                    color: "#64748B",
                    padding: "4px",
                    display: "flex",
                    alignItems: "center",
                  }}
                >
                  {show ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>
            </div>

            {/* Error */}
            {error && (
              <div style={{
                background: "#FEF2F2",
                border: "1px solid #FECACA",
                color: "#DC2626",
                padding: "12px 16px",
                borderRadius: "8px",
                fontSize: "13px",
                fontWeight: 500,
              }}>
                {error}
              </div>
            )}

            {/* Submit */}
            <button
              type="submit"
              disabled={loading}
              style={{
                width: "100%",
                height: "48px",
                background: loading ? "#94A3B8" : "linear-gradient(135deg, #1E4D8C 0%, #0EA5C9 100%)",
                color: "#fff",
                border: "none",
                borderRadius: "10px",
                fontSize: "15px",
                fontWeight: 600,
                cursor: loading ? "not-allowed" : "pointer",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                gap: "8px",
                transition: "opacity 0.2s",
              }}
            >
              {loading ? (
                <>
                  <Loader2 size={18} style={{ animation: "spin 1s linear infinite" }} />
                  <span>Signing in...</span>
                </>
              ) : "Sign In"}
            </button>
          </form>

          {/* Footer hint */}
          <p style={{ textAlign: "center", fontSize: "12px", color: "#94A3B8", marginTop: "24px", margin: "24px 0 0" }}>
            Use your administrator credentials to sign in
          </p>
        </div>
      </div>

      <style>{`
        @keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
      `}</style>
    </div>
  )
}