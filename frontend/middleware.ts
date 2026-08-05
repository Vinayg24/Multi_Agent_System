import { NextResponse } from "next/server"
import type { NextRequest } from "next/server"

export function middleware(request: NextRequest) {
  const token = request.cookies.get("auth_token")
  const isLoginPage = request.nextUrl.pathname === "/login"
  const isPublicPath = request.nextUrl.pathname === "/"

  if (!token && !isLoginPage && !isPublicPath) {
    return NextResponse.redirect(new URL("/login", request.url))
  }

  if (token && isLoginPage) {
    return NextResponse.redirect(new URL("/dashboard", request.url))
  }

  const response = NextResponse.next()

  // Prevent the browser from caching protected pages in the back-forward cache.
  // Without this header, pressing Back/Forward serves a stale cached copy and
  // bypasses this middleware entirely (the bfcache bug).
  if (!isLoginPage && !isPublicPath) {
    response.headers.set("Cache-Control", "no-store, no-cache, must-revalidate")
    response.headers.set("Pragma", "no-cache")
  }

  return response
}

export const config = {
  matcher: [
    "/((?!api|_next/static|_next/image|favicon.ico).*)"
  ]
}
