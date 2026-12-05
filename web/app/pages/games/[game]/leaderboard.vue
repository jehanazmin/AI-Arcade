<script setup lang="ts">
import type { GameSlug } from '~/composables/useGames'

definePageMeta({
  validate: (route) => ['mystery', 'kitchen', 'quiz'].includes(String(route.params.game)),
})

const route = useRoute()
const game = computed(() => gameBySlug(String(route.params.game))!)
const slug = computed(() => String(route.params.game) as GameSlug)
</script>

<template>
  <div class="hall-page">
    <h1 class="hall-title"><span aria-hidden="true">{{ game.emblem }}</span> {{ game.name }}: leaderboard</h1>
    <p class="hall-lead">Top 10 players for this game only. Your own rank is shown even if you are outside the top 10.</p>
    <LeaderboardTable :key="slug" :game="slug" />
    <p class="links">
      <NuxtLink class="hall-button" :to="`/games/${slug}`">Play {{ game.name }}</NuxtLink>
      <NuxtLink class="hall-button ghost" to="/">All games</NuxtLink>
    </p>
  </div>
</template>

<style scoped>
.links { display: flex; gap: 0.6rem; margin-top: 1.5rem; flex-wrap: wrap; }
</style>
