<script setup lang="ts">
import type { PasswordRules } from '~/composables/useAuth'

const { call } = useApi()
const token = ref('')
const password = ref('')
const again = ref('')
const busy = ref(false)
const done = ref('')
const error = ref('')
const rules = ref<PasswordRules>({ password_min: 10, password_max: 256, username: '', password: [] })

onMounted(async () => {
  const match = window.location.hash.match(/token=([A-Za-z0-9_-]+)/)
  token.value = match?.[1] ?? ''
  history.replaceState(null, '', window.location.pathname)
  try {
    rules.value = await call<PasswordRules>('/auth/rules', { redirectOn401: false })
  } catch {
    // keep the defaults
  }
})

async function submit() {
  busy.value = true
  error.value = ''
  try {
    const reply = await call<{ message: string }>('/auth/reset', {
      method: 'POST',
      body: { token: token.value, password: password.value, password_again: again.value },
    })
    done.value = reply.message
    password.value = ''
    again.value = ''
  } catch (problem) {
    error.value = isApiError(problem) ? problem.message : 'Something went wrong. Please try again.'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="hall-page narrow">
    <h1 class="hall-title">Choose a new password</h1>
    <p v-if="!token && !done" class="hall-lead">This page needs the link from your email. Ask for a new one if it has expired.</p>
    <form v-if="token && !done" class="hall-panel hall-form" @submit.prevent="submit">
      <PasswordRules :password="password" :again="again" :min="rules.password_min" :max="rules.password_max" />
      <div class="hall-field">
        <label for="password">New password</label>
        <input id="password" v-model="password" type="password" autocomplete="new-password" required>
      </div>
      <div class="hall-field">
        <label for="again">Type it again</label>
        <input id="again" v-model="again" type="password" autocomplete="new-password" required>
      </div>
      <StatusMessage kind="error" :message="error" />
      <button class="hall-button" type="submit" :disabled="busy">{{ busy ? 'Saving…' : 'Save new password' }}</button>
    </form>
    <div v-if="done" class="hall-panel hall-form">
      <StatusMessage kind="success" :message="done" />
      <p class="hall-hint">For safety, every device that was signed in has been signed out.</p>
      <NuxtLink class="hall-button" to="/login">Sign in</NuxtLink>
    </div>
    <p v-if="!done"><NuxtLink to="/forgot">Ask for a new link</NuxtLink></p>
  </div>
</template>

<style scoped>
.narrow { max-width: 520px; }
</style>
