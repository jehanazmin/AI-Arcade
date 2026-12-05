<script setup lang="ts">
import type { Room } from '~/composables/useMystery'

const props = defineProps<{ rooms: Room[]; searched: string[]; foundIn: Record<string, number>; disabled?: boolean; busyRoom?: string }>()
const emit = defineEmits<{ search: [room: string] }>()

const SPOTS = [
  { x: 14, y: 14, w: 168, h: 104 },
  { x: 218, y: 14, w: 168, h: 104 },
  { x: 14, y: 142, w: 168, h: 104 },
  { x: 218, y: 142, w: 168, h: 104 },
]
const placed = computed(() => props.rooms.map((room, index) => ({ room, spot: SPOTS[index % SPOTS.length] })))

function pick(room: Room) {
  if (!props.disabled) emit('search', room.id)
}
</script>

<template>
  <figure class="map">
    <svg viewBox="0 0 400 260" role="group" aria-label="Floor plan of the mansion. Choose a room to search.">
      <rect x="2" y="2" width="396" height="256" rx="6" fill="#2a1d14" stroke="#c9a14a" stroke-width="3" />
      <rect x="182" y="14" width="36" height="232" fill="#3a2a1d" />
      <text x="200" y="134" text-anchor="middle" class="hall" transform="rotate(-90 200 134)">GRAND HALL</text>
      <g
        v-for="{ room, spot } in placed"
        :key="room.id"
        class="room"
        :class="{ searched: searched.includes(room.id), busy: busyRoom === room.id, glass: room.name === 'Conservatory' }"
        role="button"
        :tabindex="disabled ? -1 : 0"
        :aria-label="`${room.name}. ${searched.includes(room.id) ? 'Already searched' : 'Not searched yet'}. ${room.description}`"
        :aria-disabled="disabled"
        @click="pick(room)"
        @keydown.enter.prevent="pick(room)"
        @keydown.space.prevent="pick(room)"
      >
        <rect :x="spot.x" :y="spot.y" :width="spot.w" :height="spot.h" rx="4" />
        <text :x="spot.x + spot.w / 2" :y="spot.y + 30" text-anchor="middle" class="name">{{ room.name }}</text>
        <text :x="spot.x + spot.w / 2" :y="spot.y + 54" text-anchor="middle" class="state">
          {{ busyRoom === room.id ? 'Searching…' : searched.includes(room.id) ? `Searched · ${foundIn[room.id] ?? 0} of ${room.clue_count} clues` : 'Click to search' }}
        </text>
        <g v-if="searched.includes(room.id)" :transform="`translate(${spot.x + spot.w - 34} ${spot.y + spot.h - 34})`" aria-hidden="true">
          <circle cx="12" cy="12" r="9" fill="none" stroke="#c9a14a" stroke-width="3" />
          <path d="M19 19 L27 27" stroke="#c9a14a" stroke-width="4" stroke-linecap="round" />
        </g>
      </g>
    </svg>
    <figcaption>Ravenhollow Manor, ground floor</figcaption>
  </figure>
</template>

<style scoped>
.map { margin: 0; }
svg { width: 100%; height: auto; display: block; }
.room rect { fill: #4a3626; stroke: #8a6a3f; stroke-width: 2; transition: fill 0.2s ease; }
.room.glass rect { fill: #3c4a3a; stroke-dasharray: 6 4; }
.room { cursor: pointer; outline: none; }
.room:hover rect, .room:focus-visible rect { fill: #6b4e33; stroke: #ffd77a; }
.room.searched rect { fill: #2f2419; }
.room.busy rect { animation: pulse 0.9s ease-in-out infinite alternate; }
.room[aria-disabled="true"] { cursor: not-allowed; }
.name { fill: #efe3c6; font: 700 17px "Palatino Linotype", "Book Antiqua", Palatino, Georgia, serif; letter-spacing: 0.04em; }
.state { fill: #c9b48a; font: 12px "Courier New", Courier, monospace; }
.hall { fill: #8a6a3f; font: 700 11px Georgia, serif; letter-spacing: 0.3em; }
figcaption { text-align: center; font: italic 0.85rem Georgia, serif; color: #c9b48a; margin-top: 0.4rem; }
@keyframes pulse { from { fill: #4a3626; } to { fill: #7a5a38; } }
</style>
