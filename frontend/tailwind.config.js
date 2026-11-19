/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        background: "hsl(224 71% 4%)",
        foreground: "hsl(213 31% 91%)",
        border: "hsl(216 34% 17%)",
        primary: "hsl(217 91% 60%)",
        "primary-foreground": "hsl(210 40% 98%)",
        secondary: "hsl(222 47% 11%)",
        "secondary-foreground": "hsl(210 40% 98%)",
        muted: "hsl(223 47% 11%)",
        "muted-foreground": "hsl(215 20% 65%)",
        accent: "hsl(216 34% 17%)",
        "accent-foreground": "hsl(210 40% 98%)",
      },
      typography: {
        DEFAULT: {
          css: {
            maxWidth: 'none',
            code: {
              backgroundColor: 'hsl(223 47% 11%)',
              padding: '0.2em 0.4em',
              borderRadius: '0.25rem',
              fontWeight: '400',
            },
            'code::before': { content: '""' },
            'code::after': { content: '""' },
          },
        },
      },
    },
  },
  plugins: [
    require('@tailwindcss/typography'),
  ],
}
