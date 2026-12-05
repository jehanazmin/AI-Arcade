<script setup lang="ts">
import type { PasswordRules, Player } from '~/composables/useAuth'

const { call } = useApi()
const { player, signOut } = useAuth()
const router = useRouter()
const rules = ref<PasswordRules>({ password_min: 10, password_max: 256, username: '3 to 20 characters: letters, numbers or underscore', password: [] })

const pw = reactive({ current: '', next: '', again: '', busy: false, error: '', done: '' })
const name = reactive({ current: '', username: '', busy: false, error: '', done: '' })
const remove = reactive({ password: '', sure: false, busy: false, error: '' })
const everywhere = reactive({ busy: false })

onMounted(async () => {
  try {
    rules.value = await call<PasswordRules>('/auth/rules')
  } catch {
    // keep the defaults
  }
})

function message(problem: unknown) {
  return isApiError(problem) ? problem.message : 'Something went wrong. Please try again.'
}

async function changePassword() {
  Object.assign(pw, { busy: true, error: '', done: '' })
  try {
    const reply = await call<{ message: string }>('/account/password', {
      method: 'POST', body: { current_password: pw.current, password: pw.next, password_again: pw.again },
    })
    Object.assign(pw, { current: '', next: '', again: '', done: reply.message })
  } catch (problem) {
    pw.error = message(problem)
  } finally {
    pw.busy = false
  }
}

async function changeUsername() {
  Object.assign(name, { busy: true, error: '', done: '' })
  try {
    const reply = await call<{ message: string; player: Player }>('/account/username', {
      method: 'POST', body: { current_password: name.current, username: name.username.trim() },
    })
    player.value = reply.player
    Object.assign(name, { current: '', username: '', done: reply.message })
  } catch (problem) {
    name.error = message(problem)
  } finally {
    name.busy = false
  }
}

async function signOutEverywhere() {
  everywhere.busy = true
  await signOut(true)
  await router.push('/login')
}

async function deleteAccount() {
  Object.assign(remove, { busy: true, error: '' })
  try {
    await call('/account/delete', { method: 'POST', body: { password: remove.password } })
    player.value = null
    await router.push('/login')
  } catch (problem) {
    remove.error = message(problem)
  } finally {
    remove.busy = false
  }
}
</script>

<template>
  <div class="hall-page">
    <h1 class="hall-title">Your account</h1>
    <p class="hall-lead">Signed in as <strong>{{ player?.username }}</strong>, Game ID <code>{{ player?.game_id }}</code>. Every change below needs your current password.</p>

    <div class="hall-grid">
      <form class="hall-panel hall-form" @submit.prevent="changePassword">
        <h2>Change password</h2>
        <div class="hall-field"><label for="pw-current">Current password</label><input id="pw-current" v-model="pw.current" type="password" autocomplete="current-password" required></div>
        <PasswordRules :password="pw.next" :again="pw.again" :username="player?.username" :min="rules.password_min" :max="rules.password_max" />
        <div class="hall-field"><label for="pw-next">New password</label><input id="pw-next" v-model="pw.next" type="password" autocomplete="new-password" required></div>
        <div class="hall-field"><label for="pw-again">Type it again</label><input id="pw-again" v-model="pw.again" type="password" autocomplete="new-password" required></div>
        <StatusMessage kind="error" :message="pw.error" />
        <StatusMessage kind="success" :message="pw.done" />
        <button class="hall-button" type="submit" :disabled="pw.busy">Save password</button>
      </form>

      <form class="hall-panel hall-form" @submit.prevent="changeUsername">
        <h2>Change username</h2>
        <div class="hall-field"><label for="name-new">New username</label><input id="name-new" v-model="name.username" required pattern="[A-Za-z0-9_]{3,20}" maxlength="20"><p class="hall-hint">{{ rules.username }}</p></div>
        <div class="hall-field"><label for="name-current">Current password</label><input id="name-current" v-model="name.current" type="password" autocomplete="current-password" required></div>
        <StatusMessage kind="error" :message="name.error" />
        <StatusMessage kind="success" :message="name.done" />
        <button class="hall-button" type="submit" :disabled="name.busy">Save username</button>
      </form>

      <section class="hall-panel hall-form">
        <h2>Sign out everywhere</h2>
        <p class="hall-hint">Ends every session on every device, including this one. Use it if you signed in on a computer you do not own.</p>
        <button class="hall-button ghost" type="button" :disabled="everywhere.busy" @click="signOutEverywhere">Sign out on every device</button>
      </section>

      <form class="hall-panel hall-form danger-zone" @submit.prevent="deleteAccount">
        <h2>Delete account</h2>
        <p class="hall-hint">Removes your account and your results from every leaderboard. This cannot be undone.</p>
        <div class="hall-field"><label for="del-password">Password</label><input id="del-password" v-model="remove.password" type="password" autocomplete="current-password" required></div>
        <label class="check"><input v-model="remove.sure" type="checkbox"> I understand this deletes everything</label>
        <StatusMessage kind="error" :message="remove.error" />
        <button class="hall-button danger" type="submit" :disabled="remove.busy || !remove.sure">Delete my account</button>
      </form>
    </div>
  </div>
</template>

<style scoped>
h2 { margin: 0; font-size: 1.15rem; }
code { color: var(--hall-accent); }
.check { display: flex; gap: 0.5rem; align-items: center; font-size: 0.92rem; }
.danger-zone { border-color: rgba(255, 122, 122, 0.45); }
</style>
