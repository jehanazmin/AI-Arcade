<script setup lang="ts">
defineProps<{ kind: string; size?: number }>()
</script>

<template>
  <svg :width="size ?? 88" :height="(size ?? 88) * 1.2" viewBox="0 0 100 120" role="img" :aria-label="`Portrait: ${kind}`" class="portrait">
    <defs>
      <radialGradient id="mm-sepia" cx="50%" cy="35%" r="70%">
        <stop offset="0%" stop-color="#e9d8b2" />
        <stop offset="100%" stop-color="#b89462" />
      </radialGradient>
    </defs>
    <ellipse cx="50" cy="60" rx="46" ry="56" fill="url(#mm-sepia)" stroke="#5b4326" stroke-width="3" />
    <path d="M14 118 Q50 78 86 118 Z" :fill="kind === 'clara' ? '#3d3a44' : kind === 'doctor' ? '#2f3a44' : kind === 'margaret' ? '#4b2340' : kind === 'oliver' ? '#30402e' : '#3f2d22'" />
    <circle cx="50" cy="52" r="20" fill="#f1d7b8" stroke="#6b4c2e" stroke-width="1.5" />

    <template v-if="kind === 'margaret'">
      <path d="M30 50 Q32 26 50 27 Q68 26 70 50 Q64 38 50 37 Q36 38 30 50 Z" fill="#2c1b14" />
      <circle cx="50" cy="24" r="8" fill="#2c1b14" />
      <g fill="#f6f1e6"><circle cx="40" cy="80" r="2.2" /><circle cx="45" cy="82" r="2.2" /><circle cx="50" cy="83" r="2.2" /><circle cx="55" cy="82" r="2.2" /><circle cx="60" cy="80" r="2.2" /></g>
      <path d="M44 60 Q50 63 56 60" stroke="#8e1b1b" stroke-width="2" fill="none" />
    </template>

    <template v-else-if="kind === 'victor'">
      <path d="M29 48 Q31 28 50 29 Q69 28 71 48 L66 40 Q50 33 34 40 Z" fill="#1f1611" />
      <path d="M41 58 Q50 54 59 58 Q50 61 41 58 Z" fill="#1f1611" />
      <path d="M43 84 L50 80 L57 84 L50 88 Z" fill="#8e1b1b" />
      <path d="M44 64 Q50 69 56 64" stroke="#6b4c2e" stroke-width="2" fill="none" />
    </template>

    <template v-else-if="kind === 'clara'">
      <path d="M31 48 Q33 31 50 31 Q67 31 69 48 Q60 40 50 40 Q40 40 31 48 Z" fill="#6d6a72" />
      <path d="M30 34 Q50 18 70 34 Q66 30 50 28 Q34 30 30 34 Z" fill="#fbf8f2" stroke="#c8c1b4" />
      <path d="M33 34 Q50 26 67 34" stroke="#c8c1b4" stroke-width="2" fill="none" stroke-dasharray="2 2" />
      <path d="M38 82 L50 92 L62 82" stroke="#fbf8f2" stroke-width="5" fill="none" />
      <path d="M45 61 Q50 59 55 61" stroke="#6b4c2e" stroke-width="2" fill="none" />
    </template>

    <template v-else-if="kind === 'doctor'">
      <path d="M30 48 Q30 30 50 30 Q70 30 70 48 Q66 36 50 35 Q34 36 30 48 Z" fill="#9a958c" />
      <g fill="none" stroke="#2a2420" stroke-width="1.8"><circle cx="42" cy="51" r="5" /><circle cx="58" cy="51" r="5" /><path d="M47 51 L53 51" /></g>
      <path d="M38 80 Q36 96 46 98 Q52 99 52 92" stroke="#b8b8b8" stroke-width="2.5" fill="none" />
      <circle cx="52" cy="90" r="3" fill="#cfcfcf" />
      <path d="M45 62 L55 62" stroke="#6b4c2e" stroke-width="2" />
    </template>

    <template v-else>
      <path d="M28 50 Q26 28 44 27 Q52 22 62 28 Q74 32 72 50 Q68 36 58 38 Q46 32 40 40 Q32 40 28 50 Z" fill="#8a5a2b" />
      <path d="M40 80 Q50 92 60 80 L56 96 L44 96 Z" fill="#c99b3a" />
      <path d="M44 62 Q48 60 56 63" stroke="#6b4c2e" stroke-width="2" fill="none" />
    </template>

    <g fill="#2a2420"><circle cx="42" cy="51" r="1.8" /><circle cx="58" cy="51" r="1.8" /></g>
  </svg>
</template>

<style scoped>
.portrait { display: block; filter: drop-shadow(0 3px 4px rgba(0, 0, 0, 0.45)); }
</style>
