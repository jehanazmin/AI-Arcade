<script setup lang="ts">
import type { KitchenJob } from '~/composables/useKitchen'

const props = defineProps<{ job: KitchenJob; passScore: number }>()
defineEmits<{ again: []; edit: [] }>()
const result = computed(() => props.job.result)
const dish = computed(() => result.value?.dish ?? null)
const stars = computed(() => Math.round((dish.value?.score ?? 0) / 2))
</script>

<template>
  <section class="result" :class="job.status" aria-live="polite">
    <template v-if="job.status === 'served' && dish">
      <p class="banner">Order up!</p>
      <div class="plate" aria-hidden="true"><span>🍽️</span></div>
      <h2>{{ dish.title }}</h2>
      <p class="stars" :aria-label="`Critic score ${dish.score} out of 10`">
        <span v-for="n in 5" :key="n" :class="{ lit: n <= stars }">★</span>
        <strong>{{ dish.score }}/10</strong>
      </p>
      <blockquote>“{{ dish.comment }}” <cite>The critic</cite></blockquote>
      <p class="tip"><strong>Next time:</strong> {{ dish.improvement }}</p>
      <div class="recipe">
        <div>
          <h3>Ingredients <small>({{ job.order.servings }} servings)</small></h3>
          <ul><li v-for="item in dish.ingredients" :key="item">{{ item }}</li></ul>
        </div>
        <div>
          <h3>Steps</h3>
          <ol><li v-for="step in dish.steps" :key="step">{{ step }}</li></ol>
        </div>
      </div>
      <p class="nutrition">🔥 About {{ dish.calories_per_serving }} kcal per serving · 🥗 {{ dish.tip }}</p>
    </template>

    <template v-else-if="job.status === 'refused'">
      <p class="banner red">Sent back!</p>
      <div class="plate" aria-hidden="true"><span>🚫</span></div>
      <h2>Nothing was served</h2>
      <p class="reason">{{ result?.reason }}</p>
      <p v-if="result?.rounds.some((round) => round.allergy_problem.length)" class="alarm">
        ⚠️ The allergy check caught:
        <span v-for="allergy in result?.rounds.flatMap((round) => round.allergy_problem)" :key="allergy" class="badge">{{ allergy }}</span>
      </p>
    </template>

    <template v-else-if="job.status === 'failed'">
      <p class="banner red">Kitchen trouble</p>
      <h2>The kitchen had a problem</h2>
      <p class="reason">Nothing was served and nothing was lost. Please try again.</p>
    </template>

    <div v-if="result?.rounds.length" class="rounds">
      <h3>The critic's tastings</h3>
      <ol>
        <li v-for="round in result.rounds" :key="round.attempt" :class="{ pass: (round.score ?? 0) >= passScore, allergy: round.allergy_problem.length }">
          <span class="try">Try {{ round.attempt }}</span>
          <span class="dish">{{ round.title }}</span>
          <span class="mark">{{ round.allergy_problem.length ? 'allergy!' : `${round.score}/10` }}</span>
        </li>
      </ol>
      <p v-if="result.set_aside.length" class="aside">Set aside for your allergies: {{ result.set_aside.join(', ') }}</p>
    </div>

    <div class="actions">
      <button type="button" class="go" @click="$emit('again')">Cook it again</button>
      <button type="button" class="alt" @click="$emit('edit')">Change the fridge</button>
    </div>
  </section>
</template>

<style scoped>
button { color: var(--fw-ink); }
.result { background: #fff; border: 4px solid var(--fw-ink); border-radius: 22px; padding: 1.2rem; box-shadow: 6px 6px 0 var(--fw-ink); text-align: center; animation: pop 0.45s cubic-bezier(0.2, 1.6, 0.4, 1); }
.banner { display: inline-block; margin: 0; background: var(--fw-mint); border: 3px solid var(--fw-ink); border-radius: 999px; padding: 0.2rem 1rem; font-weight: 900; font-size: 1.2rem; transform: rotate(-3deg); }
.banner.red { background: var(--fw-tomato); color: #fff; }
.plate { font-size: 3.6rem; margin: 0.5rem 0 0; animation: spin-in 0.6s ease; }
h2 { margin: 0.2rem 0 0.4rem; font-size: 1.5rem; }
.stars { font-size: 1.8rem; margin: 0; letter-spacing: 0.1em; color: #e3d9c4; }
.stars .lit { color: var(--fw-mustard); text-shadow: 0 0 0 var(--fw-ink), 2px 2px 0 var(--fw-ink); }
.stars strong { font-size: 1.1rem; margin-left: 0.4rem; color: var(--fw-ink); letter-spacing: 0; }
blockquote { margin: 0.6rem auto; max-width: 46ch; font-style: italic; font-size: 1.02rem; }
cite { display: block; font-size: 0.8rem; font-style: normal; font-weight: 800; color: var(--fw-tomato); }
.tip { font-size: 0.9rem; margin: 0.3rem 0 0.8rem; }
.recipe { display: grid; grid-template-columns: 1fr 1.4fr; gap: 1rem; text-align: left; background: var(--fw-cream); border: 3px dashed var(--fw-ink); border-radius: 14px; padding: 0.8rem 1rem; }
.recipe h3 { margin: 0 0 0.3rem; font-size: 1rem; }
.recipe ul, .recipe ol { margin: 0; padding-left: 1.1rem; font-size: 0.9rem; display: grid; gap: 0.2rem; }
.nutrition { font-size: 0.88rem; margin: 0.7rem 0 0; }
.reason { font-size: 1.02rem; max-width: 46ch; margin: 0.3rem auto; }
.alarm { font-weight: 700; }
.badge { display: inline-block; background: var(--fw-tomato); color: #fff; border: 2px solid var(--fw-ink); border-radius: 999px; padding: 0 0.6rem; margin: 0 0.2rem; text-transform: capitalize; }
.rounds { margin-top: 1rem; text-align: left; }
.rounds h3 { font-size: 0.95rem; margin: 0 0 0.4rem; }
.rounds ol { list-style: none; margin: 0; padding: 0; display: grid; gap: 0.35rem; }
.rounds li { display: grid; grid-template-columns: auto 1fr auto; gap: 0.6rem; align-items: center; background: #fff1ec; border: 2px solid var(--fw-ink); border-radius: 10px; padding: 0.35rem 0.6rem; font-size: 0.88rem; }
.rounds li.pass { background: #e3fbef; }
.rounds li.allergy { background: #ffd9d0; }
.try { font-weight: 800; }
.mark { font-weight: 900; }
.aside { font-size: 0.85rem; margin: 0.5rem 0 0; }
.actions { display: flex; gap: 0.6rem; justify-content: center; flex-wrap: wrap; margin-top: 1rem; }
.actions button { color: var(--fw-ink); border: 3px solid var(--fw-ink); border-radius: 14px; padding: 0.6rem 1.1rem; font: inherit; font-weight: 900; cursor: pointer; box-shadow: 3px 3px 0 var(--fw-ink); }
.go { background: var(--fw-mustard); }
.alt { background: #fff; }
@keyframes pop { from { transform: scale(0.85); opacity: 0; } to { transform: none; opacity: 1; } }
@keyframes spin-in { from { transform: rotate(-200deg) scale(0.3); } to { transform: none; } }
@media (max-width: 640px) { .recipe { grid-template-columns: 1fr; } }
</style>
