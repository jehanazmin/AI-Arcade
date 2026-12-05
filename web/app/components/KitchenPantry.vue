<script setup lang="ts">
const props = defineProps<{ modelValue: string[]; max: number; disabled?: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [value: string[]] }>()

const SHELVES: { name: string; items: [string, string][] }[] = [
  { name: 'Fridge', items: [['eggs', '🥚'], ['milk', '🥛'], ['butter', '🧈'], ['cheese', '🧀'], ['chicken', '🍗'], ['beef', '🥩'], ['fish', '🐟'], ['prawns', '🦐'], ['tofu', '⬜']] },
  { name: 'Veg rack', items: [['carrot', '🥕'], ['onion', '🧅'], ['spring onion', '🌱'], ['garlic', '🧄'], ['tomato', '🍅'], ['potatoes', '🥔'], ['spinach', '🥬'], ['mushrooms', '🍄'], ['bell pepper', '🫑'], ['chilli', '🌶️'], ['corn', '🌽'], ['peas', '🫛'], ['avocado', '🥑']] },
  { name: 'Cupboard', items: [['rice', '🍚'], ['pasta', '🍝'], ['noodles', '🍜'], ['bread', '🍞'], ['beans', '🫘'], ['soy sauce', '🫙'], ['peanut butter', '🥜'], ['lemon', '🍋'], ['basil', '🌿'], ['honey', '🍯']] },
]

const custom = ref('')
const full = computed(() => props.modelValue.length >= props.max)

function toggle(item: string) {
  if (props.disabled) return
  const now = props.modelValue.includes(item)
    ? props.modelValue.filter((name) => name !== item)
    : full.value ? props.modelValue : [...props.modelValue, item]
  emit('update:modelValue', now)
}

function addCustom() {
  const name = custom.value.trim().toLowerCase().replace(/\s+/g, ' ')
  if (name && !props.modelValue.includes(name) && !full.value) emit('update:modelValue', [...props.modelValue, name])
  custom.value = ''
}

const emojiOf = (name: string) => SHELVES.flatMap((shelf) => shelf.items).find(([item]) => item === name)?.[1] ?? '🥫'
defineExpose({ emojiOf })
</script>

<template>
  <section class="pantry" aria-label="Pantry">
    <div class="pantry-head">
      <h2>The fridge</h2>
      <span class="count" :class="{ full }">{{ modelValue.length }}/{{ max }} items</span>
    </div>
    <div v-for="shelf in SHELVES" :key="shelf.name" class="shelf">
      <h3>{{ shelf.name }}</h3>
      <div class="items">
        <button
          v-for="[item, emoji] in shelf.items"
          :key="item"
          type="button"
          class="item"
          :class="{ on: modelValue.includes(item) }"
          :aria-pressed="modelValue.includes(item)"
          :disabled="disabled || (full && !modelValue.includes(item))"
          @click="toggle(item)"
        >
          <span class="emoji" aria-hidden="true">{{ emoji }}</span>
          <span class="label">{{ item }}</span>
        </button>
      </div>
    </div>
    <form class="custom" @submit.prevent="addCustom">
      <label for="custom-item" class="sr-only">Add your own leftover</label>
      <input id="custom-item" v-model="custom" maxlength="30" placeholder="Something else in your fridge…" :disabled="disabled || full" autocomplete="off">
      <button type="submit" :disabled="disabled || full || !custom.trim()">Add</button>
    </form>
    <p class="hint">Simple names work best. The pantry inspector throws out anything that is not food.</p>
  </section>
</template>

<style scoped>
button { color: var(--fw-ink); }
.pantry { background: var(--fw-cream); border: 4px solid var(--fw-ink); border-radius: 20px; padding: 1rem; box-shadow: 6px 6px 0 var(--fw-ink); }
.pantry-head { display: flex; justify-content: space-between; align-items: center; }
h2 { margin: 0; font-size: 1.4rem; }
h3 { margin: 0.8rem 0 0.4rem; font-size: 0.85rem; text-transform: uppercase; letter-spacing: 0.08em; color: var(--fw-tomato); }
.count { background: var(--fw-mint); border: 3px solid var(--fw-ink); border-radius: 999px; padding: 0.1rem 0.7rem; font-weight: 800; }
.count.full { background: var(--fw-mustard); }
.items { display: grid; grid-template-columns: repeat(auto-fill, minmax(86px, 1fr)); gap: 0.45rem; }
.item { display: grid; justify-items: center; gap: 0.15rem; background: #fff; border: 3px solid var(--fw-ink); border-radius: 14px; padding: 0.45rem 0.3rem; cursor: pointer; font: inherit; color: var(--fw-ink); transition: transform 0.1s ease, background 0.15s ease; }
.item:hover:not(:disabled) { transform: translateY(-2px) rotate(-2deg); }
.item.on { background: var(--fw-mustard); transform: scale(1.04); box-shadow: 3px 3px 0 var(--fw-ink); }
.item:disabled { opacity: 0.4; cursor: not-allowed; }
.emoji { font-size: 1.7rem; line-height: 1; }
.label { font-size: 0.78rem; font-weight: 700; text-align: center; }
.custom { display: flex; gap: 0.5rem; margin-top: 0.9rem; }
.custom input { flex: 1; border: 3px solid var(--fw-ink); border-radius: 12px; padding: 0.55rem 0.7rem; font: inherit; }
.custom button { border: 3px solid var(--fw-ink); background: var(--fw-sky); border-radius: 12px; padding: 0 1rem; font: inherit; font-weight: 800; cursor: pointer; }
.custom button:disabled { opacity: 0.5; }
.hint { font-size: 0.82rem; margin: 0.5rem 0 0; opacity: 0.8; }
</style>
