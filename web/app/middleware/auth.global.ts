const PUBLIC_PAGES = ['/login', '/forgot', '/reset']

export default defineNuxtRouteMiddleware(async (to) => {
  const { player, checked, load } = useAuth()
  if (!checked.value) await load()
  if (PUBLIC_PAGES.includes(to.path)) {
    if (player.value && to.path === '/login') return navigateTo('/')
    return
  }
  if (!player.value) return navigateTo({ path: '/login', query: { next: to.fullPath } })
})
