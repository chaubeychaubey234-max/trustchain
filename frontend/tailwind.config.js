/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#0B1020", // page background
        deep: "#121A2B", // secondary background (sidebar, wells)
        panel: "#192438", // card background
        line: "#24314A", // borders
        violet: { DEFAULT: "#6C63FF", soft: "#8F88FF" }, // primary accent
        teal: { DEFAULT: "#00D4AA", soft: "#5BE6C8" }, // secondary accent: valid links, confirmations
        snow: "#F5F7FA",
        muted: "#94A3B8",
        amber: "#F5B544",
        rose: "#F2626B",
      },
      fontFamily: {
        sans: ['"IBM Plex Sans"', "system-ui", "sans-serif"],
        mono: ['"JetBrains Mono"', "ui-monospace", "monospace"],
      },
      fontSize: {
        "2xs": ["0.6875rem", { lineHeight: "1rem" }],
      },
    },
  },
  plugins: [],
};
