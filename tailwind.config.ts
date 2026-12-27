import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        pulse: {
          bg: "#06070A",
          surface: "#0C0E13",
          card: "#10131A",
          elevated: "#171B24",
          border: "#222736",
          pink: "#FF2E5B",
          cyan: "#2CE5DC",
          violet: "#8B6CF6",
          lime: "#A3E635",
        },
      },
      fontFamily: {
        sans: [
          "Plus Jakarta Sans",
          "-apple-system",
          "BlinkMacSystemFont",
          "SF Pro Display",
          "Inter",
          "system-ui",
          "sans-serif",
        ],
        mono: [
          "JetBrains Mono",
          "ui-monospace",
          "SFMono-Regular",
          "Menlo",
          "monospace",
        ],
      },
      boxShadow: {
        neonPink: "0 10px 28px -8px rgba(255, 46, 91, 0.42)",
        neonCyan: "0 8px 24px -8px rgba(44, 229, 220, 0.24)",
        studio: "0 20px 50px -20px rgba(0, 0, 0, 0.85)",
      },
    },
  },
  plugins: [],
} satisfies Config;
