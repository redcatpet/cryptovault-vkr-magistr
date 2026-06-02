/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        // Monochrome "brand" — black primary, neutral scale.
        brand: {
          50:  '#f5f5f5',
          100: '#e5e5e5',
          200: '#d4d4d4',
          300: '#a3a3a3',
          400: '#737373',
          500: '#404040',
          600: '#262626',
          700: '#171717',
          800: '#0a0a0a',
          900: '#000000',
        },
        // Financial signal colors — used ONLY for P&L deltas and alert status.
        up:   '#16a34a',
        down: '#dc2626',
        surface: {
          DEFAULT: '#ffffff',
          50:  '#fafafa',
          100: '#ffffff',
          200: '#f5f5f5',
          300: '#e5e5e5',
          400: '#d4d4d4',
        },
      },
      fontFamily: {
        sans: ['"IBM Plex Sans"', 'Inter', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'],
        mono: ['"IBM Plex Mono"', '"JetBrains Mono"', 'ui-monospace', 'SFMono-Regular', 'Menlo', 'monospace'],
      },
      fontSize: {
        '2xs': ['0.6875rem', { lineHeight: '1rem' }],
      },
      letterSpacing: {
        tightish: '-0.01em',
      },
    },
  },
  plugins: [],
};
