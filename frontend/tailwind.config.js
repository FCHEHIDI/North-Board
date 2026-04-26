/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
    "./lib/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: ["var(--font-sans)", "system-ui", "sans-serif"],
        mono: ["var(--font-mono)", "monospace"],
      },
      colors: {
        nl: {
          base:            "#070F1E",
          surface:         "#0C1829",
          elevated:        "#112236",
          sidebar:         "#050D1A",
          ticker:          "#040A14",
          border:          "#1C3050",
          "border-mid":    "#243C60",
          "border-strong": "#2A4570",
          gold:            "#C8A84B",
          "gold-hover":    "#E5C96A",
          positive:        "#34D399",
          negative:        "#F87171",
          warning:         "#FBBF24",
          info:            "#60A5FA",
          t1:              "#E4ECF7",
          t2:              "#8BAAC8",
          t3:              "#4A6B8A",
          t4:              "#2A4060",
        },
      },
    },
  },
  plugins: [],
};
