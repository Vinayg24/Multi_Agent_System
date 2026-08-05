import type { Config } from "tailwindcss"
const config: Config = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        // Sidebar / Brand
        sidebar: "#0F2044",
        "sidebar-hover": "#1A3260",
        navy: "#0F2044",
        // Primary actions
        primary: "#1E4D8C",
        blue: "#1E4D8C",
        // Accent / Highlight
        accent: "#0EA5C9",
        // Status colors
        success: "#16A34A",
        warning: "#F59E0B",
        danger: "#DC2626",
        scheduled: "#7C3AED",
        // Neutral UI tokens
        "page-bg": "#F8FAFC",
        muted: "#64748B",
        border: "#E2E8F0",
      },
      fontFamily: {
        sans: ["Inter", "-apple-system", "sans-serif"],
      },
    },
  },
  plugins: [],
}
export default config
