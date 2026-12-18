import { createError, defineNuxtRouteMiddleware, navigateTo, useAuth, useNuxtApp } from '#imports'

export default defineNuxtRouteMiddleware(async (to) => {
  // Nuxt is configured as SPA. Only the browser has the session cookie.
  if (import.meta.server) return

  const nuxtApp = useNuxtApp()
  const role = to.path.match(/^\/dashboard\/([^/]+)/)?.[1]
  const { user, redirectPath, refreshSession } = useAuth()
  // On first navigation restore the navbar as well as direct dashboard loads.
  // On later dashboard visits ask the API again rather than trusting stale UI state.
  if (!role && user.value !== undefined) return

  let profile
  try {
    profile = await refreshSession()
  } catch {
    if (role) throw createError({ statusCode: 503, statusMessage: 'Could not verify session', fatal: true })
    return
  }
  if (!role) return
  if (!profile) {
    redirectPath.value = to.fullPath
    return nuxtApp.runWithContext(() => navigateTo('/login'))
  }
  if (profile.role !== role) {
    return nuxtApp.runWithContext(() => navigateTo(`/dashboard/${profile.role}`))
  }
})
