<script setup lang="ts">
const props = defineProps<{ password: string; again?: string; email?: string; username?: string; min: number; max: number }>()

const checks = computed(() => {
  const lowered = props.password.toLowerCase()
  const list = [
    { label: `At least ${props.min} characters`, ok: props.password.length >= props.min },
    { label: `At most ${props.max} characters`, ok: props.password.length > 0 && props.password.length <= props.max },
    {
      label: 'Not the same as your email or username',
      ok: props.password.length > 0 && lowered !== (props.email ?? '').trim().toLowerCase()
        && lowered !== (props.username ?? '').trim().toLowerCase(),
    },
  ]
  if (props.again !== undefined) list.push({ label: 'Both passwords match', ok: props.password.length > 0 && props.password === props.again })
  return list
})

const allGood = computed(() => checks.value.every((check) => check.ok))
defineExpose({ allGood })
</script>

<template>
  <div class="rules" aria-live="polite">
    <p class="title">Password rules</p>
    <ul>
      <li v-for="check in checks" :key="check.label" :class="{ ok: check.ok }">
        <span aria-hidden="true">{{ check.ok ? '✓' : '○' }}</span>
        {{ check.label }}
        <span class="sr-only">{{ check.ok ? '(met)' : '(not met yet)' }}</span>
      </li>
      <li class="server">
        <span aria-hidden="true">ⓘ</span> Not a common password (the server checks this one)
      </li>
    </ul>
  </div>
</template>

<style scoped>
.rules { background: var(--hall-panel-2); border-radius: 10px; padding: 0.75rem 1rem; }
.title { margin: 0 0 0.35rem; font-weight: 700; font-size: 0.9rem; }
ul { list-style: none; margin: 0; padding: 0; display: grid; gap: 0.2rem; font-size: 0.9rem; color: var(--hall-muted); }
li.ok { color: var(--hall-good); }
li span:first-child { display: inline-block; width: 1.2rem; }
.server { font-style: italic; }
</style>
