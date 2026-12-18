import { computed } from 'vue'
import { useRouter, useRuntimeConfig, useState } from '#imports'

type Role = 'participant' | 'organizer' | 'moderator'

type Profile = {
  id: number
  name: string
  surname: string
  email: string
  role: Role
  avatar?: string | null
}

function isProfile(value: unknown): value is Profile {
  if (!value || typeof value !== 'object') return false
  const profile = value as Partial<Profile>
  return typeof profile.id === 'number' && profile.id > 0 &&
    typeof profile.name === 'string' && typeof profile.surname === 'string' &&
    typeof profile.email === 'string' &&
    (profile.role === 'participant' || profile.role === 'organizer' || profile.role === 'moderator')
}

export function useAuth() {
  const apiBase = useRuntimeConfig().public.apiBase
  const router = useRouter()
  // undefined: not checked yet; null: no authenticated session.
  const user = useState<Profile | null | undefined>('user')
  const redirectPath = useState<string | null>('redirectPath', () => null)
  const isLoggedIn = computed(() => !!user.value)
  const hasRole = (role: Role) => user.value?.role === role
  const isOrganizer = computed(() => hasRole('organizer'))
  const isParticipant = computed(() => hasRole('participant'))
  const isModerator = computed(() => hasRole('moderator'))

  const refreshSession = async () => {
    const response = await fetch(`${apiBase}/profile`, {
      credentials: 'include',
      cache: 'no-store',
      headers: { Accept: 'application/json' },
      signal: AbortSignal.timeout(5000),
    })
    if (response.status === 401) {
      user.value = null
      return null
    }
    if (!response.ok) throw new Error('Не удалось проверить сессию')
    const profile: unknown = await response.json()
    if (!isProfile(profile)) throw new Error('Сервер вернул неполный профиль')
    user.value = profile
    return profile
  }

  const login = async () => {
    const profile = await refreshSession()
    if (!profile) throw new Error('Не удалось открыть сессию. Проверьте, разрешены ли cookie.')
    const path = redirectPath.value ?? `/dashboard/${profile.role}`
    redirectPath.value = null
    await router.push(path)
  }

  const logout = async () => {
    try {
      await fetch(`${apiBase}/logout`, { method: 'POST', credentials: 'include' })
    } catch {
      console.error('Ошибка при выходе из системы')
    }
    user.value = null
    redirectPath.value = null
    await router.push('/login')
  }

  return { user, isLoggedIn, hasRole, isOrganizer, isParticipant, isModerator, redirectPath, refreshSession, login, logout }
}
