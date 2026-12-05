export default defineNuxtConfig({
  compatibilityDate: '2026-12-01',
  ssr: false,
  devtools: { enabled: false },
  css: ['~/assets/css/main.css'],
  devServer: { port: 3100, host: '127.0.0.1' },
  runtimeConfig: {
    gatewayUrl: 'http://127.0.0.1:8300',
    trustProxy: false,
  },
  app: {
    head: {
      title: 'AI Arcade',
      htmlAttrs: { lang: 'en' },
      meta: [
        { name: 'viewport', content: 'width=device-width, initial-scale=1' },
        { name: 'description', content: 'Three AI games behind one sign-in.' },
        { name: 'referrer', content: 'no-referrer' },
      ],
    },
  },
  nitro: { preset: 'node-server' },
})
