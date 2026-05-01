/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        brand: {
          50:  '#f0f7ff',
          100: '#dbebff',
          200: '#bedbff',
          300: '#92c2ff',
          400: '#5fa1fb',
          500: '#3a81f3',
          600: '#2763e3',
          700: '#204dc1',
          800: '#1f409a',
          900: '#1d3a7a',
        },
        up: '#10b981',
        down: '#ef4444',
        surface: {
          DEFAULT: '#0b1020',
          50:  '#0e1428',
          100: '#121933',
          200: '#172040',
          300: '#1d284e',
          400: '#25345f',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular', 'Menlo', 'monospace'],
      },
    },
  },
  plugins: [],
};
