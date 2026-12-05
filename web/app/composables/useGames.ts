export type GameSlug = 'mystery' | 'kitchen' | 'quiz'

export interface GameInfo {
  slug: GameSlug
  name: string
  tagline: string
  rules: string
  framework: string
  emblem: string
}

export const GAMES: GameInfo[] = [
  {
    slug: 'mystery',
    name: 'Midnight Mansion',
    tagline: 'A detective case in a stormy 1920s manor.',
    rules: 'Question suspects, search rooms, read the files, then name the killer and the weapon. One accusation only.',
    framework: 'LangGraph',
    emblem: '🕯️',
  },
  {
    slug: 'kitchen',
    name: 'Fridge Wars',
    tagline: 'A cooking show where your leftovers become dinner.',
    rules: 'Fill the fridge, mark any allergies and send the order. Score 7 or more from the critic to get it served.',
    framework: 'CrewAI',
    emblem: '🍳',
  },
  {
    slug: 'quiz',
    name: 'Quiz Showdown',
    tagline: 'Five fast rounds against three AI contestants.',
    rules: 'Pick a topic, then beat the clock: 30 seconds per question, 10 points for every right answer.',
    framework: 'Google ADK',
    emblem: '⚡',
  },
]

export function gameBySlug(slug: string): GameInfo | undefined {
  return GAMES.find((game) => game.slug === slug)
}

export function useGameHealth() {
  const { call } = useApi()
  const health = useState<Record<string, string>>('game-health', () => ({}))
  async function refresh() {
    try {
      const reply = await call<{ games: Record<string, string> }>('/health/games')
      health.value = reply.games
    } catch {
      health.value = {}
    }
  }
  return { health, refresh }
}
