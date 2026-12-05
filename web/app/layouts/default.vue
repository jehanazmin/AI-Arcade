<script setup lang="ts">
const { player, signOut } = useAuth()
const route = useRoute()
const router = useRouter()
const inGame = computed(() => route.path.startsWith('/games/'))
const leaving = ref(false)

async function leave() {
  leaving.value = true
  await signOut()
  leaving.value = false
  await router.push('/login')
}
</script>

<template>
  <div class="shell">
    <header class="top">
      <NuxtLink to="/" class="brand" aria-label="AI Arcade, back to the games">
        <span class="logo" aria-hidden="true">◆</span> AI Arcade
      </NuxtLink>
      <NuxtLink v-if="inGame" to="/" class="back">← Back to games</NuxtLink>
      <nav v-if="player" class="who" aria-label="Your account">
        <span class="name">{{ player.username }} <span class="gid">{{ player.game_id }}</span></span>
        <NuxtLink to="/account" class="link">Account</NuxtLink>
        <button type="button" class="link" :disabled="leaving" @click="leave">Sign out</button>
      </nav>
    </header>
    <main>
      <slot />
    </main>
  </div>
</template>

<style scoped>
.shell { min-height: 100vh; display: flex; flex-direction: column; }
.top {
  position: sticky; top: 0; z-index: 20;
  display: flex; align-items: center; gap: 1rem; flex-wrap: wrap;
  padding: 0.7rem 1.25rem;
  background: rgba(18, 18, 28, 0.92);
  backdrop-filter: blur(8px);
  border-bottom: 1px solid var(--hall-line);
}
.brand { color: var(--hall-text); text-decoration: none; font-family: var(--hall-display); font-weight: 800; font-size: 1.15rem; letter-spacing: 0.03em; }
.logo { color: var(--hall-accent); }
.back { color: var(--hall-text); text-decoration: none; border: 1px solid var(--hall-line); border-radius: 999px; padding: 0.25rem 0.8rem; font-size: 0.9rem; }
.back:hover { border-color: var(--hall-accent); }
.who { margin-left: auto; display: flex; align-items: center; gap: 0.9rem; font-size: 0.92rem; }
.name { font-weight: 600; }
.gid { font-family: ui-monospace, Consolas, monospace; color: var(--hall-muted); font-size: 0.8rem; margin-left: 0.25rem; }
.link { background: none; border: 0; color: var(--hall-accent); cursor: pointer; padding: 0; text-decoration: underline; font: inherit; }
main { flex: 1; }
@media (max-width: 640px) { .name .gid { display: none; } }
</style>
