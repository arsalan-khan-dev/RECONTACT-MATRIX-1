import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#0B0F14",
        surface: "#121821",
        card: "#171F2B",
        border: "#243042",
        brand: {
          DEFAULT: "#3B82F6",
          hover: "#2563EB",
        },
        text: {
          primary: "#E6EDF3",
          secondary: "#94A3B8",
          muted: "#64748B",
        },
        status: {
          critical: "#EF4444",
          high: "#F97316",
          medium: "#EAB308",
          low: "#38BDF8",
          success: "#10B981",
          advisory: "#8B5CF6",
        },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "monospace"],
      },
    },
  },
  plugins: [],
};

export default config;
