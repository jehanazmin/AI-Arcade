<script setup lang="ts">
const props = defineProps<{ name: string; score: number; me?: boolean; state?: 'thinking' | 'locked' | 'right' | 'wrong' | 'none'; pick?: string; reason?: string; delta?: number }>()

const LOOKS: Record<string, { label: string; face: string; colour: string; motto: string }> = {
  rookie: { label: 'Riley the Rookie', face: '🐣', colour: '#4cc9f0', motto: 'Fast fingers, big heart' },
  professor: { label: 'Prof. Penrose', face: '🦉', colour: '#b388ff', motto: 'Never guesses' },
  joker: { label: 'Jojo the Joker', face: '🃏', colour: '#ff9f1c', motto: 'Here for the laughs' },
}
const look = computed(() => LOOKS[props.name] ?? { label: 'You', face: '⭐', colour: '#ffd60a', motto: 'The challenger' })
</script>

<template>
  <div class="contestant" :class="[state, { me }]" :style="{ '--c': look.colour }">
    <div class="face" aria-hidden="true">{{ look.face }}</div>
    <div class="info">
      <strong>{{ me ? 'You' : look.label }}</strong>
      <span class="motto">{{ me ? 'The challenger' : look.motto }}</span>
      <span v-if="pick" class="pick">Picked: {{ pick }}</span>
      <span v-if="reason" class="reason">“{{ reason }}”</span>
    </div>
    <div class="score">
      <span class="num">{{ score }}</span>
      <span v-if="delta" class="delta">+{{ delta }}</span>
    </div>
    <span v-if="state === 'thinking'" class="badge" aria-label="thinking">…</span>
    <span v-else-if="state === 'locked'" class="badge" aria-label="locked in">🔒</span>
    <span v-else-if="state === 'right'" class="badge ok" aria-label="right">✔</span>
    <span v-else-if="state === 'wrong'" class="badge no" aria-label="wrong">✘</span>
  </div>
</template>

<style scoped>
.contestant { position: relative; display: grid; grid-template-columns: auto 1fr auto; gap: 0.7rem; align-items: center; background: rgba(255, 255, 255, 0.08); border: 3px solid var(--c); border-radius: 16px; padding: 0.55rem 0.8rem; transition: transform 0.25s ease; }
.contestant.me { background: rgba(255, 214, 10, 0.16); }
.contestant.right { animation: cheer 0.6s ease; }
.contestant.wrong { opacity: 0.75; }
.face { width: 46px; height: 46px; border-radius: 50%; display: grid; place-items: center; font-size: 1.6rem; background: var(--c); box-shadow: inset 0 -4px 0 rgba(0, 0, 0, 0.2); }
.info { display: grid; line-height: 1.25; min-width: 0; }
.info strong { font-size: 0.98rem; }
.motto { font-size: 0.75rem; opacity: 0.75; }
.pick { font-size: 0.8rem; font-weight: 700; margin-top: 0.15rem; }
.reason { font-size: 0.78rem; font-style: italic; opacity: 0.85; overflow-wrap: anywhere; }
.score { display: grid; justify-items: end; }
.num { font-size: 1.5rem; font-weight: 900; font-variant-numeric: tabular-nums; }
.delta { color: #7cff8a; font-weight: 900; font-size: 0.85rem; animation: rise 1s ease; }
.badge { position: absolute; top: -10px; right: -8px; background: #fff; color: #222; border-radius: 999px; padding: 0 0.45rem; font-weight: 900; border: 2px solid var(--c); }
.badge.ok { background: #26c485; color: #fff; }
.badge.no { background: #e63946; color: #fff; }
@keyframes cheer { 30% { transform: scale(1.06) rotate(-1deg); } 60% { transform: scale(0.98); } }
@keyframes rise { from { transform: translateY(8px); opacity: 0; } to { transform: none; opacity: 1; } }
</style>
