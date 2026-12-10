import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        pulse: {
          bg: "#09090E",
          card: "#12121B",
          elevated: "#1A1A27",
          border: "#27273A",
          pink: "#FE2C55",
          cyan: "#25F4EE",
          violet: "#8B5CF6",
          lime: "#A3E635",
        },
      },
      fontFamily: {
        sans: [
          "-apple-system",
          "BlinkMacSystemFont",
          "SF Pro Display",
          "Inter",
          "system-ui",
          "sans-serif",
        ],
      },
      boxShadow: {
        neonPink: "0 0 24px -4px rgba(254, 44, 85, 0.45)",
        neonCyan: "0 0 24px -4px rgba(37, 244, 238, 0.35)",
      },
    },
  },
  plugins: [],
} satisfies Config;
