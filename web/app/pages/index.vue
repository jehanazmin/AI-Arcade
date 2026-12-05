<script setup lang="ts">
const { player } = useAuth()
const { health, refresh } = useGameHealth()
onMounted(refresh)

function running(slug: string) {
  return health.value[slug] !== 'down'
}
</script>

<template>
  <div class="hall-page">
    <h1 class="hall-title">Pick a game, {{ player?.username }}</h1>
    <p class="hall-lead">Each game keeps its own leaderboard. </p>
    <p> Your Game ID is <code>{{ player?.game_id }}</code>: that is the name other players see, never your email.</p>

    <div class="hall-grid">
      <article v-for="game in GAMES" :key="game.slug" class="card" :class="game.slug">
        <div class="art" aria-hidden="true">{{ game.emblem }}</div>
        <div class="body">
          <h2>{{ game.name }}</h2>
          <p class="tagline">{{ game.tagline }}</p>
          <p class="rules">{{ game.rules }}</p>
          <p v-if="!running(game.slug)" class="down" role="status">This game is not running right now.</p>
          <div class="actions">
            <NuxtLink class="hall-button play" :to="`/games/${game.slug}`">Play</NuxtLink>
            <NuxtLink class="hall-button ghost" :to="`/games/${game.slug}/leaderboard`">Leaderboard</NuxtLink>
          </div>
        </div>
      </article>
    </div>
  </div>
</template>

<style scoped>
.card { border-radius: 18px; overflow: hidden; display: flex; flex-direction: column; border: 1px solid var(--hall-line); background: var(--hall-panel); transition: transform 0.15s ease, box-shadow 0.15s ease; }
.card:hover { transform: translateY(-3px); box-shadow: 0 12px 30px rgba(0, 0, 0, 0.35); }
.art { font-size: 3.2rem; text-align: center; padding: 1.6rem 0; }
.mystery .art { background: radial-gradient(circle at 50% 40%, #4a3a20 0%, #1b1410 70%); }
.kitchen .art { background: repeating-linear-gradient(45deg, #ffe7a3 0 14px, #ffd26b 14px 28px); }
.quiz .art { background: linear-gradient(135deg, #46178f 0%, #1368ce 50%, #26890c 100%); }
.body { padding: 1.2rem 1.3rem 1.4rem; display: flex; flex-direction: column; gap: 0.5rem; flex: 1; }
h2 { margin: 0; font-family: var(--hall-display); }
.mystery h2 { font-family: Georgia, "Times New Roman", serif; }
.tagline { margin: 0; color: var(--hall-text); }
.rules { margin: 0; color: var(--hall-muted); font-size: 0.93rem; flex: 1; }
.down { margin: 0; color: var(--hall-bad); font-weight: 600; }
.actions { display: flex; gap: 0.6rem; flex-wrap: wrap; margin-top: 0.4rem; }
.play { flex: 1; }
code { color: var(--hall-accent); }
</style>
