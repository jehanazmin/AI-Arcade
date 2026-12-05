import type { GameSlug } from './useGames'

export interface BoardRow {
  rank: number
  username: string
  game_id: string
  [stat: string]: string | number
}

export interface Board {
  game: GameSlug
  rule: string
  top: BoardRow[]
  me: BoardRow | null
  players: number
}

export const BOARD_COLUMNS: Record<GameSlug, { key: string; label: string }[]> = {
  mystery: [
    { key: 'solved', label: 'Cases solved' },
    { key: 'questions', label: 'Questions used' },
    { key: 'played', label: 'Cases played' },
  ],
  kitchen: [
    { key: 'points', label: 'Critic points' },
    { key: 'redos', label: 'Redos' },
    { key: 'served', label: 'Dishes served' },
  ],
  quiz: [
    { key: 'points', label: 'Points' },
    { key: 'games', label: 'Games finished' },
  ],
}

export function useLeaderboard(game: GameSlug) {
  const { call } = useApi()
  const board = ref<Board | null>(null)
  const error = ref('')
  const loading = ref(false)

  async function load() {
    loading.value = true
    error.value = ''
    try {
      board.value = await call<Board>(`/leaderboard/${game}`)
    } catch (problem) {
      error.value = isApiError(problem) ? problem.message : 'Could not load the leaderboard.'
    } finally {
      loading.value = false
    }
  }

  return { board, error, loading, load }
}
