<script setup lang="ts">
import type { PasswordRules } from '~/composables/useAuth'

const { call } = useApi()
const email = ref('')
const busy = ref(false)
const done = ref('')
const error = ref('')
const resetOff = ref(false)

onMounted(async () => {
  try {
    const rules = await call<PasswordRules>('/auth/rules', { redirectOn401: false })
    resetOff.value = rules.password_reset === false
  } catch {
    // the form still works; the server answers if reset is off
  }
})

async function submit() {
  busy.value = true
  error.value = ''
  try {
    const reply = await call<{ message: string }>('/auth/forgot', { method: 'POST', body: { email: email.value.trim() } })
    done.value = reply.message
  } catch (problem) {
    error.value = isApiError(problem) ? problem.message : 'Something went wrong. Please try again.'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="hall-page narrow">
    <h1 class="hall-title">Forgot your password?</h1>
    <p class="hall-lead">Type the email you signed up with. If it has an account, we will send a link that works once, for 30 minutes.</p>
    <div v-if="resetOff" class="hall-panel">
      <StatusMessage kind="info" message="Password reset is off. It works once an email account is added in the AI Arcade settings." />
      <NuxtLink to="/login">Back to sign in</NuxtLink>
    </div>
    <form v-else class="hall-panel hall-form" @submit.prevent="submit">
      <div class="hall-field">
        <label for="email">Email</label>
        <input id="email" v-model="email" type="email" autocomplete="email" required>
      </div>
      <StatusMessage kind="success" :message="done" />
      <StatusMessage kind="error" :message="error" />
      <button class="hall-button" type="submit" :disabled="busy || !!done">{{ busy ? 'Sending…' : 'Send the link' }}</button>
      <NuxtLink to="/login">Back to sign in</NuxtLink>
    </form>
  </div>
</template>

<style scoped>
.narrow { max-width: 520px; }
</style>
