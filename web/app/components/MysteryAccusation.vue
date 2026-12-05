<script setup lang="ts">
import type { MysteryGame, Suspect, Weapon } from '~/composables/useMystery'

const props = defineProps<{ suspects: Suspect[]; weapons: Weapon[]; game: MysteryGame; busy: boolean }>()
const emit = defineEmits<{ accuse: [suspect: string, weapon: string]; confirm: [sure: boolean]; close: [] }>()

const suspect = ref('')
const weapon = ref('')
const waiting = computed(() => props.game.status === 'confirming' && props.game.pending)
const accused = computed(() => props.suspects.find((s) => s.id === (props.game.pending?.suspect ?? suspect.value)))
const chosenWeapon = computed(() => props.weapons.find((w) => w.id === (props.game.pending?.weapon ?? weapon.value)))
const panel = ref<HTMLElement | null>(null)

onMounted(() => panel.value?.focus())
</script>

<template>
  <div class="backdrop" @click.self="!waiting && emit('close')">
    <div ref="panel" class="panel" role="dialog" aria-modal="true" aria-labelledby="accuse-title" tabindex="-1" @keydown.esc="!waiting && emit('close')">
      <template v-if="!waiting">
        <h2 id="accuse-title">Name the killer</h2>
        <p class="warn">You get one accusation. A wrong one ends the case.</p>
        <fieldset>
          <legend>Who did it?</legend>
          <div class="suspects">
            <label v-for="person in suspects" :key="person.id" class="pick" :class="{ on: suspect === person.id }">
              <input v-model="suspect" type="radio" name="suspect" :value="person.id" class="sr-only">
              <MysteryPortrait :kind="person.portrait" :size="64" />
              <span>{{ person.name }}</span>
            </label>
          </div>
        </fieldset>
        <fieldset>
          <legend>With what?</legend>
          <div class="weapons">
            <label v-for="item in weapons" :key="item.id" class="pick weapon" :class="{ on: weapon === item.id }">
              <input v-model="weapon" type="radio" name="weapon" :value="item.id" class="sr-only">
              {{ item.name }}
            </label>
          </div>
        </fieldset>
        <div class="actions">
          <button type="button" class="ghost" @click="emit('close')">Keep investigating</button>
          <button type="button" class="accuse" :disabled="!suspect || !weapon || busy" @click="emit('accuse', suspect, weapon)">
            {{ busy ? 'The room falls silent…' : 'I accuse!' }}
          </button>
        </div>
      </template>

      <template v-else>
        <h2 id="accuse-title" class="sure">{{ game.pending?.question }}</h2>
        <div class="charge">
          <MysteryPortrait v-if="accused" :kind="accused.portrait" :size="96" />
          <p>You are about to accuse <strong>{{ accused?.name }}</strong> of murder, with <strong>{{ chosenWeapon?.name.toLowerCase() }}</strong>.</p>
        </div>
        <div class="actions">
          <button type="button" class="ghost" :disabled="busy" @click="emit('confirm', false)">No, lower my hand</button>
          <button type="button" class="accuse" :disabled="busy" @click="emit('confirm', true)">{{ busy ? 'Judging…' : 'Yes, I am sure' }}</button>
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.backdrop { position: fixed; inset: 0; background: rgba(8, 5, 3, 0.82); display: grid; place-items: center; z-index: 50; padding: 1rem; }
.panel { background: #1f1610; border: 2px solid #c9a14a; border-radius: 12px; max-width: 720px; width: 100%; max-height: 92vh; overflow: auto; padding: 1.5rem; color: #efe3c6; box-shadow: 0 0 60px rgba(142, 27, 27, 0.45); outline: none; }
h2 { font-family: "Palatino Linotype", "Book Antiqua", Palatino, Georgia, serif; margin: 0 0 0.3rem; font-size: 1.6rem; }
.sure { color: #ffd77a; text-align: center; }
.warn { margin: 0 0 1rem; color: #e8a0a0; }
fieldset { border: 1px solid #5b4326; border-radius: 8px; margin: 0 0 1rem; padding: 0.8rem; }
legend { font-family: Georgia, serif; padding: 0 0.4rem; color: #c9a14a; }
.suspects { display: grid; grid-template-columns: repeat(auto-fit, minmax(110px, 1fr)); gap: 0.6rem; }
.weapons { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 0.5rem; }
.pick { display: grid; justify-items: center; gap: 0.3rem; padding: 0.5rem; border: 2px solid transparent; border-radius: 8px; cursor: pointer; text-align: center; font-size: 0.85rem; background: #2a1d14; }
.pick.weapon { font-family: "Courier New", monospace; }
.pick.on, .pick:focus-within { border-color: #ffd77a; background: #3a2a1d; }
.charge { display: flex; gap: 1rem; align-items: center; justify-content: center; margin: 1rem 0; font-size: 1.1rem; }
.actions { display: flex; justify-content: flex-end; gap: 0.7rem; flex-wrap: wrap; }
button { border-radius: 8px; padding: 0.7rem 1.1rem; font-weight: 700; cursor: pointer; font-family: Georgia, serif; }
.ghost { background: transparent; color: #efe3c6; border: 1px solid #8a6a3f; }
.accuse { background: #8e1b1b; color: #fff4e0; border: 0; }
.accuse:disabled { opacity: 0.5; cursor: not-allowed; }
</style>
