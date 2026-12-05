<script setup lang="ts">
import type { PasswordRules } from '~/composables/useAuth'

const route = useRoute()
const router = useRouter()
const { signIn, register } = useAuth()
const { call } = useApi()

const mode = ref<'signin' | 'register'>('signin')
const email = ref('')
const username = ref('')
const password = ref('')
const again = ref('')
const busy = ref(false)
const error = ref('')
const notice = ref('')
const rules = ref<PasswordRules>({ password_min: 10, password_max: 256, username: '3 to 20 characters: letters, numbers or underscore', password: [] })
const resetOff = ref(false)

onMounted(async () => {
  try {
    rules.value = await call<PasswordRules>('/auth/rules', { redirectOn401: false })
    resetOff.value = rules.value.password_reset === false
  } catch {
    // keep the defaults
  }
})

function nextPage() {
  const next = typeof route.query.next === 'string' && route.query.next.startsWith('/') ? route.query.next : '/'
  return next.startsWith('//') ? '/' : next
}

async function submitSignIn() {
  busy.value = true
  error.value = ''
  try {
    await signIn(email.value.trim(), password.value)
    await router.push(nextPage())
  } catch (problem) {
    error.value = isApiError(problem) ? problem.message : 'Could not sign in. Please try again.'
  } finally {
    busy.value = false
  }
}

async function submitRegister() {
  busy.value = true
  error.value = ''
  try {
    await register(email.value.trim(), username.value.trim(), password.value, again.value)
    await signIn(email.value.trim(), password.value)
    await router.push('/')
  } catch (problem) {
    error.value = isApiError(problem) ? problem.message : 'Could not create the account. Please try again.'
  } finally {
    busy.value = false
  }
}

function switchTo(next: 'signin' | 'register') {
  mode.value = next
  error.value = ''
  notice.value = ''
  password.value = ''
  again.value = ''
}

definePageMeta({ layout: 'default' })
</script>

<template>
  <div class="hall-page login">
    <section class="intro">
      <h1 class="hall-title">Welcome to the AI Arcade</h1>
      <p class="hall-lead">Three games, one account. Solve a murder, out-cook a critic and beat three AI contestants at a quiz.</p>
      <ul class="games" aria-label="The three games">
        <li v-for="game in GAMES" :key="game.slug"><span aria-hidden="true">{{ game.emblem }}</span> {{ game.name }}</li>
      </ul>
    </section>

    <section class="hall-panel card" aria-live="polite">
      <div class="tabs" role="tablist">
        <button role="tab" :aria-selected="mode === 'signin'" :class="{ on: mode === 'signin' }" @click="switchTo('signin')">Sign in</button>
        <button role="tab" :aria-selected="mode === 'register'" :class="{ on: mode === 'register' }" @click="switchTo('register')">Create account</button>
      </div>

      <form v-if="mode === 'signin'" class="hall-form" @submit.prevent="submitSignIn">
        <div class="hall-field">
          <label for="email">Email</label>
          <input id="email" v-model="email" type="email" autocomplete="email" required>
        </div>
        <div class="hall-field">
          <label for="password">Password</label>
          <input id="password" v-model="password" type="password" autocomplete="current-password" required>
        </div>
        <StatusMessage kind="error" :message="error" />
        <button class="hall-button" type="submit" :disabled="busy">{{ busy ? 'Signing in…' : 'Sign in' }}</button>
        <NuxtLink v-if="!resetOff" to="/forgot" class="small">Forgot your password?</NuxtLink>
        <p v-else class="small hall-hint">Password reset is off. It works once an email account is added in the AI Arcade settings.</p>
      </form>

      <form v-else class="hall-form" @submit.prevent="submitRegister">
        <div class="hall-field">
          <label for="new-email">Email</label>
          <input id="new-email" v-model="email" type="email" autocomplete="email" required>
        </div>
        <div class="hall-field">
          <label for="new-username">Username</label>
          <input id="new-username" v-model="username" autocomplete="username" required minlength="3" maxlength="20" pattern="[A-Za-z0-9_]{3,20}">
          <p class="hall-hint">{{ rules.username }}. Shown on the leaderboards.</p>
        </div>
        <PasswordRules :password="password" :again="again" :email="email" :username="username" :min="rules.password_min" :max="rules.password_max" />
        <div class="hall-field">
          <label for="new-password">Password</label>
          <input id="new-password" v-model="password" type="password" autocomplete="new-password" required>
        </div>
        <div class="hall-field">
          <label for="new-again">Type the password again</label>
          <input id="new-again" v-model="again" type="password" autocomplete="new-password" required>
        </div>
        <StatusMessage kind="error" :message="error" />
        <button class="hall-button" type="submit" :disabled="busy">{{ busy ? 'Creating…' : 'Create account' }}</button>
      </form>
      <StatusMessage kind="success" :message="notice" />
    </section>
  </div>
</template>

<style scoped>
.login { display: grid; gap: 2rem; grid-template-columns: 1.1fr 1fr; align-items: start; }
.games { list-style: none; padding: 0; margin: 0; display: grid; gap: 0.6rem; font-size: 1.1rem; }
.games li { background: var(--hall-panel); border: 1px solid var(--hall-line); border-radius: 12px; padding: 0.8rem 1rem; }
.card { max-width: 460px; width: 100%; justify-self: end; }
.tabs { display: grid; grid-template-columns: 1fr 1fr; gap: 0.4rem; margin-bottom: 1.25rem; background: var(--hall-panel-2); padding: 0.3rem; border-radius: 12px; }
.tabs button { border: 0; background: transparent; color: var(--hall-muted); padding: 0.55rem; border-radius: 9px; font-weight: 700; cursor: pointer; }
.tabs button.on { background: var(--hall-accent); color: var(--hall-accent-ink); }
.small { font-size: 0.9rem; justify-self: center; }
@media (max-width: 820px) { .login { grid-template-columns: 1fr; } .card { justify-self: stretch; max-width: none; } }
</style>
