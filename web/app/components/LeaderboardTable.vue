<script setup lang="ts">
import type { GameSlug } from '~/composables/useGames'

const props = defineProps<{ game: GameSlug; compact?: boolean }>()
const { board, error, loading, load } = useLeaderboard(props.game)
const { player } = useAuth()
const columns = computed(() => BOARD_COLUMNS[props.game])
const showMeSeparately = computed(() => board.value?.me && board.value.me.rank > board.value.top.length)

onMounted(load)
defineExpose({ load })
</script>

<template>
  <section class="board" :class="{ compact }" aria-label="Leaderboard">
    <header>
      <h2>Leaderboard</h2>
      <button class="refresh" type="button" :disabled="loading" @click="load">{{ loading ? 'Loading…' : 'Refresh' }}</button>
    </header>
    <p v-if="board" class="rule">{{ board.rule }}</p>
    <StatusMessage kind="error" :message="error" />
    <p v-if="board && board.top.length === 0" class="empty">No finished games yet. Be the first on the board!</p>
    <table v-if="board && board.top.length">
      <thead>
        <tr>
          <th scope="col">#</th>
          <th scope="col">Player</th>
          <th v-for="column in columns" :key="column.key" scope="col">{{ column.label }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in board.top" :key="row.game_id" :class="{ me: row.game_id === player?.game_id }">
          <td>{{ row.rank }}</td>
          <td><strong>{{ row.username }}</strong> <span class="gid">{{ row.game_id }}</span></td>
          <td v-for="column in columns" :key="column.key">{{ row[column.key] }}</td>
        </tr>
        <tr v-if="showMeSeparately && board.me" class="me outside">
          <td>{{ board.me.rank }}</td>
          <td><strong>{{ board.me.username }}</strong> <span class="gid">you</span></td>
          <td v-for="column in columns" :key="column.key">{{ board.me[column.key] }}</td>
        </tr>
      </tbody>
    </table>
    <p v-if="board && !board.me && board.top.length" class="empty">Finish a game to get your own rank.</p>
  </section>
</template>

<style scoped>
.board { background: var(--board-bg, var(--hall-panel)); color: var(--board-text, var(--hall-text)); border: 1px solid var(--board-line, var(--hall-line)); border-radius: var(--hall-radius); padding: 1.25rem; }
header { display: flex; justify-content: space-between; align-items: center; gap: 1rem; }
h2 { margin: 0; font-size: 1.2rem; }
.refresh { background: transparent; color: inherit; border: 1px solid var(--board-line, var(--hall-line)); border-radius: 8px; padding: 0.3rem 0.7rem; cursor: pointer; }
.rule { color: var(--board-muted, var(--hall-muted)); font-size: 0.9rem; margin: 0.4rem 0 1rem; }
.empty { color: var(--board-muted, var(--hall-muted)); }
table { width: 100%; border-collapse: collapse; font-size: 0.95rem; }
th, td { text-align: left; padding: 0.5rem 0.4rem; border-bottom: 1px solid var(--board-line, var(--hall-line)); }
th { font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--board-muted, var(--hall-muted)); }
tr.me { background: var(--board-me, rgba(255, 207, 74, 0.12)); }
tr.outside td { border-top: 2px dashed var(--board-line, var(--hall-line)); }
.gid { font-family: ui-monospace, Consolas, monospace; font-size: 0.8rem; color: var(--board-muted, var(--hall-muted)); }
.compact table { font-size: 0.88rem; }
@media (max-width: 560px) { th:nth-child(n+4), td:nth-child(n+4) { display: none; } }
</style>
