export interface Suspect { id: string; name: string; role: string; relation: string; portrait: string }
export interface Room { id: string; name: string; description: string; clue_count: number }
export interface Weapon { id: string; name: string }
export interface CaseView {
  title: string
  setting: string
  victim: string
  intro: string
  suspects: Suspect[]
  rooms: Room[]
  weapons: Weapon[]
  max_questions: number
  max_question_length: number
}
export interface CaseLine { who: string; text: string; to?: string; clue?: string; sources?: string[] }
export interface MysteryGame {
  id: string
  status: 'playing' | 'confirming' | 'won' | 'lost'
  history: CaseLine[]
  clues: { id: string; text: string }[]
  searched: string[]
  questions_used: number
  questions_left: number
  pending: { question: string; suspect: string; weapon: string } | null
  result: { outcome: string; points: number; effort: number } | null
}
interface StreamEvent { type: 'token' | 'done' | 'error'; text?: string; message?: string; game?: MysteryGame }

export function useMystery() {
  const { call, stream } = useApi()
  const { player } = useAuth()
  const caseView = ref<CaseView | null>(null)
  const game = ref<MysteryGame | null>(null)
  const busy = ref<'' | 'loading' | 'asking' | 'searching' | 'files' | 'accusing'>('')
  const error = ref('')
  const live = ref<{ suspect: string; question: string; text: string } | null>(null)
  const newClues = ref<string[]>([])
  const storageKey = computed(() => `mansion-case-${player.value?.game_id ?? 'guest'}`)

  function remember(id: string) {
    try { localStorage.setItem(storageKey.value, id) } catch { /* private mode */ }
  }
  function saved(): string | null {
    try { return localStorage.getItem(storageKey.value) } catch { return null }
  }
  function forget() {
    try { localStorage.removeItem(storageKey.value) } catch { /* private mode */ }
  }
  function explain(problem: unknown) {
    error.value = isApiError(problem) ? problem.message : 'Something went wrong in the mansion. Please try again.'
  }

  function update(next: MysteryGame) {
    const before = new Set(game.value?.clues.map((clue) => clue.id) ?? [])
    const found = next.clues.filter((clue) => !before.has(clue.id)).map((clue) => clue.text)
    if (game.value && found.length) newClues.value = found
    game.value = next
  }

  async function create() {
    const fresh = await call<MysteryGame>('/games/mystery/games', { method: 'POST' })
    game.value = fresh
    remember(fresh.id)
  }

  async function load() {
    busy.value = 'loading'
    error.value = ''
    try {
      caseView.value = await call<CaseView>('/games/mystery/case')
      const id = saved()
      if (id) {
        try {
          game.value = await call<MysteryGame>(`/games/mystery/games/${id}`)
        } catch {
          forget()
        }
      }
      if (!game.value) await create()
    } catch (problem) {
      explain(problem)
    } finally {
      busy.value = ''
    }
  }

  async function newCase() {
    busy.value = 'loading'
    error.value = ''
    try {
      await create()
    } catch (problem) {
      explain(problem)
    } finally {
      busy.value = ''
    }
  }

  async function act(kind: typeof busy.value, path: string, body: unknown) {
    if (!game.value) return
    busy.value = kind
    error.value = ''
    try {
      update(await call<MysteryGame>(`/games/mystery/games/${game.value.id}/${path}`, { method: 'POST', body }))
    } catch (problem) {
      explain(problem)
    } finally {
      busy.value = ''
    }
  }

  async function ask(suspect: string, question: string) {
    if (!game.value) return
    busy.value = 'asking'
    error.value = ''
    live.value = { suspect, question, text: '' }
    try {
      await stream<StreamEvent>(`/games/mystery/games/${game.value.id}/ask`, { suspect, question }, (event) => {
        if (event.type === 'token' && live.value) live.value.text += event.text ?? ''
        if (event.game) update(event.game)
        if (event.type === 'error') error.value = event.message ?? 'The answer did not come through. Please try again.'
      })
    } catch (problem) {
      explain(problem)
    } finally {
      live.value = null
      busy.value = ''
    }
  }

  return {
    caseView, game, busy, error, live, newClues, load, newCase, ask,
    search: (room: string) => act('searching', 'search', { room }),
    files: (question: string) => act('files', 'files', { question }),
    accuse: (suspect: string, weapon: string) => act('accusing', 'accuse', { suspect, weapon }),
    confirm: (sure: boolean) => act('accusing', 'confirm', { sure }),
  }
}
