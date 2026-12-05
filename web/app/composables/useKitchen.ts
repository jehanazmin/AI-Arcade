export interface PantryInfo {
  allergens: string[]
  max_ingredients: number
  pass_score: number
  max_attempts: number
  min_servings: number
  max_servings: number
}
export interface KitchenOrder { ingredients: string[]; allergies: string[]; servings: number }
export interface KitchenRound { attempt: number; title: string; score: number | null; comment: string; allergy_problem: string[] }
export interface KitchenDish {
  title: string
  ingredients: string[]
  steps: string[]
  calories_per_serving: number
  tip: string
  score: number
  comment: string
  improvement: string
}
export interface KitchenJob {
  id: string
  status: 'cooking' | 'served' | 'refused' | 'failed'
  order: KitchenOrder
  progress: string[]
  result: {
    outcome: string
    reason: string
    usable: string[]
    set_aside: string[]
    dish: KitchenDish | null
    rounds: KitchenRound[]
    redos: number
  } | null
}

const POLL_MS = 1500

export function useKitchen() {
  const { call } = useApi()
  const { player } = useAuth()
  const pantry = ref<PantryInfo | null>(null)
  const job = ref<KitchenJob | null>(null)
  const tickets = ref<KitchenJob[]>([])
  const error = ref('')
  const sending = ref(false)
  const startedAt = ref(0)
  let timer: ReturnType<typeof setTimeout> | null = null
  const storageKey = computed(() => `kitchen-order-${player.value?.game_id ?? 'guest'}`)

  function remember(id: string | null) {
    try {
      if (id) localStorage.setItem(storageKey.value, id)
      else localStorage.removeItem(storageKey.value)
    } catch { /* private mode */ }
  }

  function keep(next: KitchenJob) {
    job.value = next
    const index = tickets.value.findIndex((ticket) => ticket.id === next.id)
    if (index >= 0) tickets.value[index] = next
    else tickets.value.unshift(next)
    tickets.value = tickets.value.slice(0, 6)
  }

  function stop() {
    if (timer) clearTimeout(timer)
    timer = null
  }

  async function poll(id: string) {
    try {
      const next = await call<KitchenJob>(`/games/kitchen/orders/${id}`)
      keep(next)
      if (next.status === 'cooking') {
        timer = setTimeout(() => poll(id), POLL_MS)
      } else {
        remember(null)
      }
    } catch (problem) {
      if (isApiError(problem) && problem.status === 429) {
        timer = setTimeout(() => poll(id), (problem.retryAfter ?? 3) * 1000)
        return
      }
      if (isApiError(problem) && problem.status === 404) remember(null)
      error.value = isApiError(problem) ? problem.message : 'Lost track of the order. Please try again.'
    }
  }

  async function load() {
    error.value = ''
    try {
      pantry.value = await call<PantryInfo>('/games/kitchen/pantry')
    } catch (problem) {
      error.value = isApiError(problem) ? problem.message : 'The kitchen is closed right now.'
      return
    }
    let saved: string | null = null
    try { saved = localStorage.getItem(storageKey.value) } catch { saved = null }
    if (saved) {
      startedAt.value = Date.now()
      await poll(saved)
    }
  }

  async function cook(order: KitchenOrder) {
    stop()
    sending.value = true
    error.value = ''
    try {
      const next = await call<KitchenJob>('/games/kitchen/orders', { method: 'POST', body: order })
      startedAt.value = Date.now()
      keep(next)
      remember(next.id)
      timer = setTimeout(() => poll(next.id), POLL_MS)
    } catch (problem) {
      error.value = isApiError(problem) ? problem.message : 'The order did not reach the kitchen. Please try again.'
    } finally {
      sending.value = false
    }
  }

  function show(ticket: KitchenJob) {
    job.value = ticket
  }

  onBeforeUnmount(stop)

  return { pantry, job, tickets, error, sending, startedAt, load, cook, show, stop }
}
