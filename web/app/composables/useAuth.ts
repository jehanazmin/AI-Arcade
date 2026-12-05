export interface Player {
  username: string
  game_id: string
}

export interface PasswordRules {
  password_reset?: boolean
  password_min: number
  password_max: number
  username: string
  password: string[]
}

export function useAuth() {
  const player = useState<Player | null>('player', () => null)
  const checked = useState<boolean>('auth-checked', () => false)
  const { call } = useApi()

  async function load(): Promise<Player | null> {
    try {
      const me = await call<{ player: Player }>('/me', { redirectOn401: false })
      player.value = me.player
    } catch {
      player.value = null
    } finally {
      checked.value = true
    }
    return player.value
  }

  async function signIn(email: string, password: string) {
    const result = await call<{ player: Player }>('/auth/login', { method: 'POST', body: { email, password } })
    player.value = result.player
    checked.value = true
    return result.player
  }

  async function register(email: string, username: string, password: string, passwordAgain: string) {
    return call<{ message: string }>('/auth/register', {
      method: 'POST',
      body: { email, username, password, password_again: passwordAgain },
    })
  }

  async function signOut(everywhere = false) {
    try {
      await call(everywhere ? '/auth/logout-all' : '/auth/logout', { method: 'POST', redirectOn401: false })
    } finally {
      player.value = null
      checked.value = true
    }
  }

  return { player, checked, load, signIn, register, signOut }
}
