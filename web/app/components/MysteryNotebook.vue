<script setup lang="ts">
import type { CaseLine } from '~/composables/useMystery'

const props = defineProps<{ clues: { id: string; text: string }[]; history: CaseLine[]; totalClues: number; fresh: string[] }>()
const notes = computed(() => props.history.filter((line) => line.who === 'files' || line.who === 'narrator').slice(-6).reverse())
</script>

<template>
  <section class="notebook" aria-label="Evidence notebook">
    <h2>Evidence notebook</h2>
    <p class="count">{{ clues.length }} of {{ totalClues }} clues found</p>
    <ol v-if="clues.length" class="clues">
      <li v-for="clue in clues" :key="clue.id" :class="{ fresh: fresh.includes(clue.text) }">{{ clue.text }}</li>
    </ol>
    <p v-else class="empty">No evidence yet. Search the rooms on the floor plan.</p>
    <template v-if="notes.length">
      <h3>Notes</h3>
      <ul class="notes">
        <li v-for="(line, index) in notes" :key="index">
          <span class="tag">{{ line.who === 'files' ? 'Files' : 'Scene' }}</span>
          {{ line.text }}
          <span v-if="line.sources?.length" class="src">[{{ line.sources.join(', ') }}]</span>
        </li>
      </ul>
    </template>
  </section>
</template>

<style scoped>
.notebook {
  background: #efe3c6 repeating-linear-gradient(transparent 0 27px, rgba(120, 90, 50, 0.25) 27px 28px);
  color: #2a1d14;
  border-radius: 6px 14px 14px 6px;
  border-left: 10px solid #8e1b1b;
  padding: 1rem 1.1rem 1.2rem;
  box-shadow: 0 8px 20px rgba(0, 0, 0, 0.45);
  font-family: "Courier New", Courier, monospace;
}
h2 { font-family: "Palatino Linotype", "Book Antiqua", Palatino, Georgia, serif; margin: 0; font-size: 1.25rem; }
h3 { font-family: Georgia, serif; font-size: 1rem; margin: 1rem 0 0.4rem; }
.count { margin: 0.2rem 0 0.8rem; font-size: 0.85rem; color: #6b4c2e; }
.clues { margin: 0; padding-left: 1.3rem; display: grid; gap: 0.55rem; font-size: 0.92rem; }
.clues li.fresh { animation: ink 1.6s ease; }
.empty { font-style: italic; color: #6b4c2e; }
.notes { list-style: none; margin: 0; padding: 0; display: grid; gap: 0.5rem; font-size: 0.85rem; }
.tag { display: inline-block; background: #2a1d14; color: #efe3c6; font-size: 0.7rem; padding: 0 0.35rem; border-radius: 3px; margin-right: 0.3rem; }
.src { color: #8e1b1b; }
@keyframes ink { from { background: rgba(201, 161, 74, 0.7); } to { background: transparent; } }
</style>
