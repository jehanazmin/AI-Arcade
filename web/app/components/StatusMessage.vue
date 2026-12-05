<script setup lang="ts">
defineProps<{ kind?: 'info' | 'error' | 'success'; message?: string }>()
</script>

<template>
  <p v-if="message" class="status" :class="kind ?? 'info'" :role="kind === 'error' ? 'alert' : 'status'">
    {{ message }}
  </p>
</template>

<style scoped>
.status {
  margin: 0;
  padding: 0.7rem 0.9rem;
  border-radius: 10px;
  font-size: 0.95rem;
  border: 1px solid transparent;
}
.info { background: rgba(255, 207, 74, 0.1); border-color: rgba(255, 207, 74, 0.35); }
.error { background: rgba(255, 122, 122, 0.12); border-color: rgba(255, 122, 122, 0.45); }
.success { background: rgba(95, 220, 155, 0.12); border-color: rgba(95, 220, 155, 0.45); }
</style>
