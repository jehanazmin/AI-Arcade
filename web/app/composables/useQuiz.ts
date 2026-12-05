export interface QuizInfo { topics: string[]; rounds: number; answer_seconds: number; points: number }
export interface QuizRound {
  number: number
  question: string
  options: string[]
  correct: number
  picks: Record<string, number | null>
  reasons: Record<string, string>
  host: string
  fact_check: 'agrees' | 'disagrees' | 'unavailable'
  points: Record<string, number>
}
export interface QuizGame {
  id: string
  topic: string
  status: 'playing' | 'finished'
  round: number
  rounds_total: number
  answer_seconds: number
  scores: Record<string, number>
  ranking: { name: string; score: number }[]
  current: { number: number; question: string; options: string[]; seconds_left: number; answered: string[] } | null
  last_round: QuizRound | null
  result: { outcome: string; points: number; effort: number } | null
}
export type QuizPhase = 'lobby' | 'loading' | 'question' | 'locked' | 'reveal' | 'final'

export function useQuiz() {
  const { call } = useApi()
  const { player } = useAuth()
  const info = ref<QuizInfo | null>(null)
  const game = ref<QuizGame | null>(null)
  const phase = ref<QuizPhase>('lobby')
  const picked = ref<number | null>(null)
  const error = ref('')
  const storageKey = computed(() => `quiz-game-${player.value?.game_id ?? 'guest'}`)

  function remember(id: string | null) {
    try {
      if (id) localStorage.setItem(storageKey.value, id)
      else localStorage.removeItem(storageKey.value)
    } catch { /* private mode */ }
  }
  function explain(problem: unknown) {
    error.value = isApiError(problem) ? problem.message : 'The studio lost the signal. Please try again.'
  }
  function settle(next: QuizGame) {
    game.value = next
    if (next.status === 'finished') {
      phase.value = next.last_round && phase.value !== 'final' ? 'reveal' : 'final'
      remember(null)
    } else if (next.current) {
      phase.value = next.current.answered.includes(player.value?.game_id ?? '') ? 'locked' : 'question'
    } else {
      phase.value = next.last_round ? 'reveal' : 'loading'
    }
  }

  async function load() {
    error.value = ''
    try {
      info.value = await call<QuizInfo>('/games/quiz/topics')
      let saved: string | null = null
      try { saved = localStorage.getItem(storageKey.value) } catch { saved = null }
      if (saved) {
        try {
          settle(await call<QuizGame>(`/games/quiz/games/${saved}`))
        } catch {
          remember(null)
        }
      }
    } catch (problem) {
      explain(problem)
    }
  }

  async function next() {
    if (!game.value) return
    phase.value = 'loading'
    picked.value = null
    error.value = ''
    try {
      settle(await call<QuizGame>(`/games/quiz/games/${game.value.id}/next`, { method: 'POST' }))
    } catch (problem) {
      explain(problem)
      phase.value = game.value.last_round ? 'reveal' : 'lobby'
    }
  }

  async function start(topic: string) {
    phase.value = 'loading'
    error.value = ''
    try {
      const fresh = await call<QuizGame>('/games/quiz/games', { method: 'POST', body: { topic } })
      game.value = fresh
      remember(fresh.id)
      await next()
    } catch (problem) {
      explain(problem)
      phase.value = 'lobby'
    }
  }

  async function finish() {
    if (!game.value) return
    phase.value = 'locked'
    try {
      settle(await call<QuizGame>(`/games/quiz/games/${game.value.id}/finish`, { method: 'POST' }))
      phase.value = 'reveal'
    } catch (problem) {
      explain(problem)
    }
  }

  async function answer(choice: number) {
    if (!game.value || phase.value !== 'question') return
    picked.value = choice
    phase.value = 'locked'
    try {
      await call<QuizGame>(`/games/quiz/games/${game.value.id}/answer`, { method: 'POST', body: { choice } })
    } catch (problem) {
      explain(problem)
    }
    await finish()
  }

  function toLobby() {
    remember(null)
    game.value = null
    picked.value = null
    phase.value = 'lobby'
  }

  return { info, game, phase, picked, error, load, start, next, answer, finish, toLobby, showFinal: () => { phase.value = 'final' } }
}
