<script setup lang="ts">
import type { KitchenJob } from '~/composables/useKitchen'

const { pantry, job, tickets, error, sending, startedAt, load, cook, show } = useKitchen()

const ingredients = ref<string[]>(['rice', 'eggs', 'carrot'])
const allergies = ref<string[]>([])
const servings = ref(2)
const now = ref(Date.now())
const board = ref<{ load: () => Promise<void> } | null>(null)
let clock: ReturnType<typeof setInterval> | null = null

const ALLERGY_ICONS: Record<string, string> = {
  dairy: '🥛', egg: '🥚', fish: '🐟', gluten: '🌾', peanut: '🥜', sesame: '⚪', shellfish: '🦐', soy: '🫘', 'tree nut': '🌰',
}
const STATIONS = [
  { key: 'inspect', name: 'Pantry check', emoji: '🔍', who: 'Inspector' },
  { key: 'cook', name: 'The stove', emoji: '🍳', who: 'Head chef' },
  { key: 'nutrition', name: 'Nutrition desk', emoji: '🥗', who: 'Nutritionist' },
  { key: 'critic', name: "Critic's table", emoji: '🎩', who: 'Food critic' },
]

onMounted(async () => {
  await load()
  clock = setInterval(() => { now.value = Date.now() }, 1000)
})
onBeforeUnmount(() => { if (clock) clearInterval(clock) })

const cooking = computed(() => job.value?.status === 'cooking')
const finished = computed(() => job.value && job.value.status !== 'cooking')
const lastLine = computed(() => job.value?.progress.at(-1) ?? '')
const elapsed = computed(() => {
  if (!cooking.value || !startedAt.value) return '0:00'
  const seconds = Math.max(0, Math.floor((now.value - startedAt.value) / 1000))
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
})

function stationOf(line: string) {
  const text = line.toLowerCase()
  if (text.includes('allergy check failed')) return 'alarm'
  if (text.includes('order up')) return 'serve'
  if (text.includes('critic')) return 'critic'
  if (text.includes('nutritionist')) return 'nutrition'
  if (text.includes('chef') || text.includes('stove')) return 'cook'
  if (text.includes('inspector') || text.includes('thrown out') || text.includes('set aside') || text.includes('order received')) return 'inspect'
  return ''
}
const active = computed(() => (cooking.value ? stationOf(lastLine.value) : ''))
const attempt = computed(() => {
  const found = [...(job.value?.progress ?? [])].reverse().map((line) => line.match(/attempt (\d+) of (\d+)/)).find(Boolean)
  return found ? `${found[1]} of ${found[2]}` : ''
})

watch(() => job.value?.status, (status, before) => {
  if (before === 'cooking' && status && status !== 'cooking') board.value?.load()
})

function toggleAllergy(name: string) {
  allergies.value = allergies.value.includes(name) ? allergies.value.filter((a) => a !== name) : [...allergies.value, name]
}

async function send() {
  await cook({ ingredients: ingredients.value, allergies: allergies.value, servings: servings.value })
}

async function again() {
  if (job.value) await cook(job.value.order)
}

function edit() {
  if (job.value) {
    ingredients.value = [...job.value.order.ingredients]
    allergies.value = [...job.value.order.allergies]
    servings.value = job.value.order.servings
  }
  job.value = null
}

function ticketIcon(ticket: KitchenJob) {
  return { cooking: '⏳', served: '✅', refused: '🚫', failed: '⚠️' }[ticket.status]
}
</script>

<template>
  <div class="fridge-wars">
    <header class="sign">
      <h1><span aria-hidden="true">🍳</span> Fridge Wars</h1>
      <p>Your leftovers, our AI kitchen crew. Score {{ pantry?.pass_score ?? 7 }}/10 or more from the critic to get served. The chef gets {{ (pantry?.max_attempts ?? 3) - 1 }} redos.</p>
      <div v-if="cooking" class="timer" role="timer" aria-live="off">⏱️ {{ elapsed }}</div>
    </header>

    <StatusMessage kind="error" :message="error" />

    <section v-if="tickets.length" class="queue" aria-label="Order queue">
      <h2 class="sr-only">Your orders</h2>
      <button v-for="ticket in tickets" :key="ticket.id" type="button" class="ticket" :class="[ticket.status, { on: ticket.id === job?.id }]" @click="show(ticket)">
        <span class="t-icon" aria-hidden="true">{{ ticketIcon(ticket) }}</span>
        <span class="t-dish">{{ ticket.result?.dish?.title ?? ticket.order.ingredients.slice(0, 3).join(', ') }}</span>
        <span class="t-status">{{ ticket.status }}</span>
      </button>
    </section>

    <div class="floor">
      <div class="order-side">
        <KitchenPantry v-model="ingredients" :max="pantry?.max_ingredients ?? 12" :disabled="cooking || sending" />

        <section class="ticket-builder" aria-label="Order details">
          <h2>Allergies at the table</h2>
          <div class="allergies">
            <button
              v-for="name in pantry?.allergens ?? []"
              :key="name"
              type="button"
              class="allergy"
              :class="{ on: allergies.includes(name) }"
              :aria-pressed="allergies.includes(name)"
              :disabled="cooking || sending"
              @click="toggleAllergy(name)"
            >
              <span aria-hidden="true">{{ ALLERGY_ICONS[name] ?? '⚠️' }}</span> {{ name }}
            </button>
          </div>
          <div class="servings">
            <span id="servings-label">Servings</span>
            <button type="button" aria-label="Fewer servings" :disabled="servings <= (pantry?.min_servings ?? 1) || cooking" @click="servings--">−</button>
            <output aria-labelledby="servings-label">{{ servings }}</output>
            <button type="button" aria-label="More servings" :disabled="servings >= (pantry?.max_servings ?? 8) || cooking" @click="servings++">+</button>
          </div>
          <button type="button" class="send" :disabled="cooking || sending || ingredients.length === 0 || !pantry" @click="send">
            {{ sending ? 'Sending…' : cooking ? 'Cooking…' : 'Send to the kitchen!' }}
          </button>
        </section>
      </div>

      <div class="kitchen-side">
        <KitchenResult v-if="finished && job" :job="job" :pass-score="pantry?.pass_score ?? 7" @again="again" @edit="edit" />

        <section v-else class="kitchen" :class="{ alarm: active === 'alarm' }" aria-label="The kitchen">
          <div class="stations">
            <div v-for="station in STATIONS" :key="station.key" class="station" :class="{ active: active === station.key }">
              <span class="s-emoji" aria-hidden="true">{{ station.emoji }}</span>
              <strong>{{ station.name }}</strong>
              <span class="s-who">{{ station.who }}</span>
              <span v-if="active === station.key" class="steam" aria-hidden="true"><i /><i /><i /></span>
            </div>
          </div>
          <div class="bubble" aria-live="polite">
            <template v-if="cooking">
              <strong>{{ lastLine }}</strong>
              <span v-if="attempt" class="attempt">Attempt {{ attempt }}</span>
            </template>
            <template v-else>
              <strong>The kitchen is ready.</strong> Pick what is in your fridge, mark any allergies and send the order.
            </template>
          </div>
          <ol v-if="cooking && job" class="log">
            <li v-for="(line, index) in job.progress" :key="index">{{ line }}</li>
          </ol>
          <div v-if="ingredients.length && !cooking" class="counter-top" aria-label="On the counter">
            <span v-for="item in ingredients" :key="item" class="chip">{{ item }}</span>
          </div>
        </section>

        <div class="leader">
          <LeaderboardTable ref="board" game="kitchen" compact />
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.fridge-wars {
  --fw-ink: #2b2d42;
  --fw-cream: #fff6e0;
  --fw-tomato: #ff5a36;
  --fw-mustard: #ffc93c;
  --fw-mint: #3ddc97;
  --fw-sky: #4cc9f0;
  --board-bg: #ffffff; --board-text: #2b2d42; --board-line: #2b2d42; --board-muted: #5b5e77; --board-me: rgba(255, 201, 60, 0.35);
  min-height: calc(100vh - 56px);
  background: #ffe9b8 repeating-linear-gradient(90deg, rgba(255, 255, 255, 0.35) 0 40px, transparent 40px 80px), repeating-linear-gradient(0deg, rgba(255, 255, 255, 0.35) 0 40px, transparent 40px 80px);
  color: var(--fw-ink);
  font-family: "Trebuchet MS", "Arial Rounded MT Bold", "Segoe UI", system-ui, sans-serif;
  padding: 1.25rem 1.25rem 4rem;
}
.fridge-wars > * { max-width: 1280px; margin-left: auto; margin-right: auto; }
.sign { position: relative; background: var(--fw-tomato); color: #fff; border: 4px solid var(--fw-ink); border-radius: 22px; padding: 0.9rem 1.2rem; box-shadow: 6px 6px 0 var(--fw-ink); margin-bottom: 1rem; }
.sign h1 { margin: 0; font-size: clamp(1.8rem, 4vw, 2.6rem); font-weight: 900; letter-spacing: 0.02em; text-shadow: 3px 3px 0 var(--fw-ink); }
.sign p { margin: 0.2rem 0 0; font-weight: 700; max-width: 70ch; }
.timer { position: absolute; right: 1rem; top: 50%; transform: translateY(-50%); background: var(--fw-mustard); color: var(--fw-ink); border: 4px solid var(--fw-ink); border-radius: 999px; padding: 0.3rem 0.9rem; font-size: 1.5rem; font-weight: 900; font-variant-numeric: tabular-nums; }

.queue { display: flex; gap: 0.6rem; overflow-x: auto; padding: 0.3rem 0.2rem 0.8rem; }
.ticket { flex: 0 0 auto; display: grid; grid-template-columns: auto 1fr; gap: 0 0.4rem; text-align: left; background: #fff; border: 3px solid var(--fw-ink); border-radius: 6px 6px 14px 14px; padding: 0.4rem 0.7rem; cursor: pointer; font: inherit; color: var(--fw-ink); min-width: 170px; max-width: 240px; box-shadow: 3px 3px 0 var(--fw-ink); }
.ticket.on { background: var(--fw-cream); transform: translateY(-2px); }
.t-icon { grid-row: span 2; font-size: 1.4rem; align-self: center; }
.t-dish { font-weight: 800; font-size: 0.85rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.t-status { font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.06em; }
.ticket.cooking .t-icon { animation: wobble 0.8s ease-in-out infinite; }

.floor { display: grid; grid-template-columns: 1.05fr 1fr; gap: 1.2rem; align-items: start; }
.order-side { display: grid; gap: 1rem; }
.ticket-builder { background: #fff; border: 4px solid var(--fw-ink); border-radius: 20px; padding: 1rem; box-shadow: 6px 6px 0 var(--fw-ink); display: grid; gap: 0.8rem; }
.ticket-builder h2 { margin: 0; font-size: 1.2rem; }
.allergies { display: flex; flex-wrap: wrap; gap: 0.4rem; }
.allergy { border: 3px solid var(--fw-ink); background: var(--fw-cream); border-radius: 999px; padding: 0.25rem 0.7rem; font: inherit; font-weight: 700; cursor: pointer; text-transform: capitalize; color: var(--fw-ink); }
.allergy.on { background: var(--fw-tomato); color: #fff; }
.servings { display: flex; align-items: center; gap: 0.6rem; font-weight: 800; }
.servings button { color: var(--fw-ink); width: 2.2rem; height: 2.2rem; border: 3px solid var(--fw-ink); border-radius: 50%; background: var(--fw-sky); font-size: 1.2rem; font-weight: 900; cursor: pointer; }
.servings output { font-size: 1.4rem; min-width: 1.5rem; text-align: center; }
.send { border: 4px solid var(--fw-ink); background: var(--fw-mint); border-radius: 16px; padding: 0.8rem; font: inherit; font-size: 1.2rem; font-weight: 900; cursor: pointer; box-shadow: 4px 4px 0 var(--fw-ink); color: var(--fw-ink); }
.send:hover:not(:disabled) { transform: translate(-1px, -1px); box-shadow: 5px 5px 0 var(--fw-ink); }
.send:disabled { opacity: 0.55; cursor: not-allowed; }

.kitchen-side { display: grid; gap: 1rem; }
.kitchen { background: #d8f3ff; border: 4px solid var(--fw-ink); border-radius: 22px; padding: 1rem; box-shadow: 6px 6px 0 var(--fw-ink); position: relative; }
.kitchen.alarm { animation: alarm 0.4s ease-in-out 4; }
.stations { display: grid; grid-template-columns: repeat(4, 1fr); gap: 0.6rem; }
.station { position: relative; display: grid; justify-items: center; gap: 0.1rem; background: #fff; border: 3px solid var(--fw-ink); border-radius: 16px; padding: 0.7rem 0.3rem; text-align: center; transition: transform 0.2s ease, background 0.2s ease; }
.station.active { background: var(--fw-mustard); transform: translateY(-6px) scale(1.05); box-shadow: 0 6px 0 var(--fw-ink); }
.station.active .s-emoji { animation: bounce 0.6s ease-in-out infinite; }
.s-emoji { font-size: 2rem; }
.station strong { font-size: 0.82rem; }
.s-who { font-size: 0.72rem; opacity: 0.75; }
.steam { position: absolute; top: -22px; display: flex; gap: 6px; }
.steam i { width: 6px; height: 16px; border-radius: 6px; background: rgba(43, 45, 66, 0.35); animation: steam 1.2s ease-in-out infinite; }
.steam i:nth-child(2) { animation-delay: 0.2s; }
.steam i:nth-child(3) { animation-delay: 0.4s; }
.bubble { margin-top: 1rem; background: #fff; border: 3px solid var(--fw-ink); border-radius: 18px; padding: 0.8rem 1rem; position: relative; display: grid; gap: 0.2rem; }
.bubble::before { content: ""; position: absolute; top: -14px; left: 40px; border: 12px solid transparent; border-bottom-color: var(--fw-ink); border-top: 0; }
.attempt { font-size: 0.8rem; font-weight: 800; color: var(--fw-tomato); }
.log { margin: 0.8rem 0 0; padding-left: 1.2rem; font-size: 0.85rem; display: grid; gap: 0.15rem; max-height: 180px; overflow-y: auto; }
.counter-top { display: flex; flex-wrap: wrap; gap: 0.35rem; margin-top: 0.8rem; }
.chip { background: var(--fw-cream); border: 2px solid var(--fw-ink); border-radius: 999px; padding: 0.05rem 0.55rem; font-size: 0.82rem; font-weight: 700; }

@keyframes bounce { 50% { transform: translateY(-6px) rotate(-6deg); } }
@keyframes steam { 0% { transform: translateY(6px); opacity: 0; } 50% { opacity: 1; } 100% { transform: translateY(-10px); opacity: 0; } }
@keyframes wobble { 50% { transform: rotate(-15deg); } }
@keyframes alarm { 50% { background: #ffb4a3; transform: translateX(4px); } }

@media (max-width: 960px) {
  .floor { grid-template-columns: 1fr; }
  .kitchen-side { order: -1; }
}
@media (max-width: 560px) {
  .stations { grid-template-columns: repeat(2, 1fr); }
  .timer { position: static; transform: none; display: inline-block; margin-top: 0.5rem; }
}
</style>
