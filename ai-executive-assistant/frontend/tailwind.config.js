/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Inter", "system-ui", "sans-serif"],
      },
      colors: {
        "bg-primary": "#0a0f1e",
        "bg-secondary": "#0f1629",
        "bg-card": "#141d35",
        "bg-elevated": "#1a2540",
        "accent-indigo": "#6366f1",
        "accent-purple": "#8b5cf6",
        "accent-blue": "#3b82f6",
        "accent-cyan": "#06b6d4",
        "accent-emerald": "#10b981",
        "accent-rose": "#f43f5e",
        "accent-amber": "#f59e0b",
      },
      boxShadow: {
        glow: "0 0 20px rgba(99,102,241,0.3)",
        "glow-lg": "0 0 40px rgba(99,102,241,0.4)",
        card: "0 4px 24px rgba(0,0,0,0.4)",
        "card-hover": "0 8px 40px rgba(0,0,0,0.6)",
      },
      animation: {
        "fade-in": "fadeIn 0.3s ease-in-out",
        "slide-up": "slideUp 0.4s ease-out",
        "pulse-glow": "pulseGlow 2s ease-in-out infinite",
      },
      keyframes: {
        fadeIn: { from: { opacity: "0" }, to: { opacity: "1" } },
        slideUp: { from: { transform: "translateY(20px)", opacity: "0" }, to: { transform: "translateY(0)", opacity: "1" } },
        pulseGlow: {
          "0%, 100%": { boxShadow: "0 0 20px rgba(99,102,241,0.3)" },
          "50%": { boxShadow: "0 0 40px rgba(99,102,241,0.6)" },
        },
      },
    },
  },
  plugins: [],
};
