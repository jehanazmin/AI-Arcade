<script setup lang="ts">
const { caseView, game, busy, error, live, newClues, load, newCase, ask, search, files, accuse, confirm } = useMystery()

const selected = ref('')
const question = ref('')
const lookup = ref('')
const accusing = ref(false)
const showVerdict = ref(false)
const searchingRoom = ref('')
const board = ref<{ load: () => Promise<void> } | null>(null)
const talk = ref<HTMLElement | null>(null)

onMounted(async () => {
  await load()
  selected.value = caseView.value?.suspects[0]?.id ?? ''
  if (game.value?.status === 'won' || game.value?.status === 'lost') showVerdict.value = true
})

const suspect = computed(() => caseView.value?.suspects.find((s) => s.id === selected.value))
const playing = computed(() => game.value?.status === 'playing')
const finished = computed(() => game.value?.status === 'won' || game.value?.status === 'lost')
const totalClues = computed(() => caseView.value?.rooms.reduce((sum, room) => sum + room.clue_count, 0) ?? 0)
const foundIn = computed(() => Object.fromEntries((caseView.value?.rooms ?? []).map((room) => [room.id, game.value?.searched.includes(room.id) ? room.clue_count : 0])))
const conversation = computed(() => (game.value?.history ?? []).filter((line) => (line.who === 'detective' && line.to === selected.value) || line.who === selected.value))
const askedOf = (id: string) => (game.value?.history ?? []).filter((line) => line.who === 'detective' && line.to === id).length
const verdict = computed(() => [...(game.value?.history ?? [])].reverse().find((line) => line.who === 'verdict')?.text ?? '')
const progress = computed(() => {
  if (!game.value || !caseView.value) return 0
  const parts = [game.value.clues.length / Math.max(1, totalClues.value), game.value.searched.length / caseView.value.rooms.length]
  return Math.round((parts.reduce((a, b) => a + b, 0) / parts.length) * 100)
})
const maxLength = computed(() => caseView.value?.max_question_length ?? 200)

watch(() => game.value?.status, (now, before) => {
  if (now === 'confirming') accusing.value = true
  if (before === 'confirming' && now === 'playing') accusing.value = false
  if ((now === 'won' || now === 'lost') && before && before !== now) {
    accusing.value = false
    showVerdict.value = true
    board.value?.load()
  }
})
watch(newClues, (found) => {
  if (found.length) setTimeout(() => { newClues.value = [] }, 4500)
})
watch(() => [conversation.value.length, live.value?.text], async () => {
  await nextTick()
  talk.value?.scrollTo({ top: talk.value.scrollHeight, behavior: 'smooth' })
})

async function sendQuestion() {
  const text = question.value.trim()
  if (!text || !suspect.value) return
  question.value = ''
  await ask(suspect.value.id, text)
}

async function searchRoom(room: string) {
  searchingRoom.value = room
  await search(room)
  searchingRoom.value = ''
}

async function sendLookup() {
  const text = lookup.value.trim()
  if (!text) return
  lookup.value = ''
  await files(text)
}

async function startOver() {
  if (playing.value && !window.confirm('Abandon this case and open a new one?')) return
  showVerdict.value = false
  accusing.value = false
  await newCase()
}
</script>

<template>
  <div class="mansion">
    <div v-if="busy === 'loading' && !game" class="loading" role="status">
      <span class="candle" aria-hidden="true">🕯️</span> Opening the case file…
    </div>

    <template v-else-if="caseView && game">
      <header class="case-head">
        <div>
          <p class="stamp">Case file · {{ caseView.setting }}</p>
          <h1>{{ caseView.title }}</h1>
          <p class="victim">Victim: {{ caseView.victim }}</p>
        </div>
        <dl class="meters" aria-label="Case progress">
          <div>
            <dt>Questions left</dt>
            <dd><strong>{{ game.questions_left }}</strong> / {{ caseView.max_questions }}</dd>
            <div class="bar" aria-hidden="true"><span :style="{ width: `${(game.questions_left / caseView.max_questions) * 100}%` }" /></div>
          </div>
          <div><dt>Clues</dt><dd><strong>{{ game.clues.length }}</strong> / {{ totalClues }}</dd></div>
          <div><dt>Rooms searched</dt><dd><strong>{{ game.searched.length }}</strong> / {{ caseView.rooms.length }}</dd></div>
          <div><dt>Case progress</dt><dd><strong>{{ progress }}%</strong></dd></div>
        </dl>
        <div class="head-actions">
          <button type="button" class="btn accuse" :disabled="!playing && game.status !== 'confirming'" @click="accusing = true">Make an accusation</button>
          <button type="button" class="btn ghost" :disabled="busy !== ''" @click="startOver">New case</button>
        </div>
      </header>

      <details class="briefing" :open="game.history.length === 0">
        <summary>Read the briefing</summary>
        <p>{{ caseView.intro }}</p>
      </details>

      <StatusMessage kind="error" :message="error" />

      <div class="desk">
        <section class="corkboard" aria-label="Suspects">
          <h2>Suspects</h2>
          <ul>
            <li v-for="person in caseView.suspects" :key="person.id">
              <button type="button" class="card" :class="{ on: person.id === selected }" :aria-pressed="person.id === selected" @click="selected = person.id">
                <span class="pin" aria-hidden="true" />
                <MysteryPortrait :kind="person.portrait" :size="58" />
                <span class="who">
                  <strong>{{ person.name }}</strong>
                  <span>{{ person.relation }}</span>
                  <em v-if="askedOf(person.id)">{{ askedOf(person.id) }} question{{ askedOf(person.id) === 1 ? '' : 's' }} asked</em>
                </span>
              </button>
            </li>
          </ul>
        </section>

        <section class="interview" aria-label="Interrogation room">
          <header v-if="suspect" class="interview-head">
            <MysteryPortrait :kind="suspect.portrait" :size="72" />
            <div>
              <h2>{{ suspect.name }}</h2>
              <p>{{ suspect.role }}</p>
            </div>
          </header>
          <div ref="talk" class="talk" aria-live="polite">
            <p v-if="conversation.length === 0 && !live" class="quiet">{{ suspect?.name }} waits, hands folded. Ask your first question.</p>
            <p v-for="(line, index) in conversation" :key="index" class="line" :class="line.who === 'detective' ? 'you' : 'them'">
              <span class="speaker">{{ line.who === 'detective' ? 'You' : suspect?.name }}</span>{{ line.text }}
            </p>
            <template v-if="live && live.suspect === selected">
              <p class="line you"><span class="speaker">You</span>{{ live.question }}</p>
              <p class="line them typing"><span class="speaker">{{ suspect?.name }}</span>{{ live.text }}<span class="caret" aria-hidden="true">▍</span></p>
            </template>
          </div>
          <form class="ask" @submit.prevent="sendQuestion">
            <label for="question" class="sr-only">Your question for {{ suspect?.name }}</label>
            <input id="question" v-model="question" :maxlength="maxLength" :disabled="!playing || busy !== '' || game.questions_left === 0" :placeholder="game.questions_left === 0 ? 'No questions left. Time to accuse.' : `Ask ${suspect?.name ?? 'a suspect'} something…`" autocomplete="off">
            <span class="counter" aria-hidden="true">{{ question.length }}/{{ maxLength }}</span>
            <button type="submit" class="btn" :disabled="!playing || busy !== '' || !question.trim() || game.questions_left === 0">{{ busy === 'asking' ? 'Listening…' : 'Ask' }}</button>
          </form>
        </section>

        <MysteryNotebook class="notes" :clues="game.clues" :history="game.history" :total-clues="totalClues" :fresh="newClues" />
      </div>

      <div class="lower">
        <section class="plan" aria-label="Search the mansion">
          <h2>The mansion</h2>
          <MysteryMap :rooms="caseView.rooms" :searched="game.searched" :found-in="foundIn" :disabled="!playing || busy !== ''" :busy-room="searchingRoom" @search="searchRoom" />
        </section>
        <section class="archive" aria-label="Case files">
          <h2>Case files</h2>
          <p class="hint">Police notes, the coroner's report, the will and staff statements. Searching the files does not use a question.</p>
          <form class="ask" @submit.prevent="sendLookup">
            <label for="lookup" class="sr-only">What do you look up?</label>
            <input id="lookup" v-model="lookup" :maxlength="maxLength" :disabled="!playing || busy !== ''" placeholder="e.g. What was the cause of death?" autocomplete="off">
            <button type="submit" class="btn" :disabled="!playing || busy !== '' || !lookup.trim()">{{ busy === 'files' ? 'Reading…' : 'Look up' }}</button>
          </form>
          <div class="leader">
            <LeaderboardTable ref="board" game="mystery" compact />
          </div>
        </section>
      </div>

      <Transition name="drop">
        <div v-if="newClues.length" class="evidence-toast" role="status">
          <strong>New evidence!</strong>
          <span v-for="clue in newClues" :key="clue">{{ clue }}</span>
        </div>
      </Transition>

      <MysteryAccusation
        v-if="accusing && (playing || game.status === 'confirming')"
        :suspects="caseView.suspects"
        :weapons="caseView.weapons"
        :game="game"
        :busy="busy === 'accusing'"
        @accuse="accuse"
        @confirm="confirm"
        @close="accusing = false"
      />

      <div v-if="showVerdict && finished" class="verdict" :class="game.status" role="alertdialog" aria-labelledby="verdict-title">
        <div class="verdict-card">
          <p class="big-stamp" aria-hidden="true">{{ game.status === 'won' ? 'CASE CLOSED' : 'CASE GONE COLD' }}</p>
          <h2 id="verdict-title">{{ game.status === 'won' ? 'You solved it, detective!' : 'The killer walks free' }}</h2>
          <p>{{ verdict }}</p>
          <p v-if="game.status === 'won'" class="score">Solved with {{ game.questions_used }} question{{ game.questions_used === 1 ? '' : 's' }}.</p>
          <div class="verdict-actions">
            <button type="button" class="btn" @click="startOver">Open a new case</button>
            <NuxtLink class="btn ghost" to="/games/mystery/leaderboard">Leaderboard</NuxtLink>
            <button type="button" class="btn ghost" @click="showVerdict = false">Look over the case</button>
          </div>
        </div>
      </div>
    </template>

    <div v-else class="loading">
      <StatusMessage kind="error" :message="error || 'The case file could not be opened.'" />
      <button type="button" class="btn" @click="load">Try again</button>
    </div>
  </div>
</template>

<style scoped>
.mansion {
  --mm-wood: #1b1410;
  --mm-wood-2: #2a1d14;
  --mm-parchment: #efe3c6;
  --mm-brass: #c9a14a;
  --mm-blood: #8e1b1b;
  --mm-serif: "Palatino Linotype", "Book Antiqua", Palatino, Georgia, serif;
  --mm-type: "Courier New", Courier, monospace;
  --board-bg: #23180f; --board-text: #efe3c6; --board-line: #5b4326; --board-muted: #c9b48a; --board-me: rgba(201, 161, 74, 0.18);
  min-height: calc(100vh - 56px);
  background: radial-gradient(ellipse at top, #3a2818 0%, var(--mm-wood) 60%) fixed;
  color: var(--mm-parchment);
  font-family: var(--mm-serif);
  padding: 1.5rem 1.25rem 4rem;
}
.mansion > * { max-width: 1280px; margin-left: auto; margin-right: auto; }
h1, h2 { font-family: var(--mm-serif); margin: 0; letter-spacing: 0.02em; }
h2 { font-size: 1.2rem; color: var(--mm-brass); margin-bottom: 0.6rem; }

.loading { display: grid; justify-items: center; gap: 1rem; padding: 5rem 1rem; font-size: 1.2rem; }
.candle { font-size: 2.5rem; animation: flicker 1.2s ease-in-out infinite alternate; }

.case-head { display: grid; grid-template-columns: 1.3fr 2fr auto; gap: 1.25rem; align-items: center; border-bottom: 2px solid var(--mm-brass); padding-bottom: 1rem; margin-bottom: 1rem; }
.stamp { font-family: var(--mm-type); color: var(--mm-brass); text-transform: uppercase; letter-spacing: 0.15em; font-size: 0.75rem; margin: 0; }
h1 { font-size: clamp(1.6rem, 3vw, 2.3rem); }
.victim { margin: 0.2rem 0 0; color: #c9b48a; font-style: italic; }
.meters { display: grid; grid-template-columns: repeat(4, 1fr); gap: 0.6rem; margin: 0; }
.meters > div { background: var(--mm-wood-2); border: 1px solid #5b4326; border-radius: 8px; padding: 0.5rem 0.7rem; }
dt { font-family: var(--mm-type); font-size: 0.7rem; text-transform: uppercase; color: #c9b48a; }
dd { margin: 0; font-size: 1.1rem; }
.bar { height: 5px; background: #3a2a1d; border-radius: 3px; margin-top: 0.3rem; overflow: hidden; }
.bar span { display: block; height: 100%; background: var(--mm-brass); transition: width 0.4s ease; }
.head-actions { display: grid; gap: 0.5rem; }

.btn { border: 0; border-radius: 8px; padding: 0.65rem 1rem; font: 700 0.95rem var(--mm-serif); cursor: pointer; background: var(--mm-brass); color: #1b1410; text-decoration: none; text-align: center; }
.btn:disabled { opacity: 0.45; cursor: not-allowed; }
.btn.ghost { background: transparent; color: var(--mm-parchment); border: 1px solid #8a6a3f; }
.btn.accuse { background: var(--mm-blood); color: #fff4e0; }

.briefing { background: var(--mm-wood-2); border-left: 4px solid var(--mm-blood); padding: 0.6rem 1rem; border-radius: 6px; margin-bottom: 1rem; }
.briefing summary { cursor: pointer; color: var(--mm-brass); font-weight: 700; }
.briefing p { margin: 0.6rem 0 0.2rem; line-height: 1.6; }

.desk { display: grid; grid-template-columns: 290px 1fr 320px; gap: 1rem; align-items: start; margin-top: 1rem; }
.corkboard { background: #9c7448 radial-gradient(rgba(0, 0, 0, 0.15) 1px, transparent 1.5px) 0 0 / 7px 7px; border: 8px solid #5b4326; border-radius: 6px; padding: 0.8rem; }
.corkboard h2 { color: #1b1410; background: var(--mm-parchment); display: inline-block; padding: 0.1rem 0.6rem; transform: rotate(-2deg); }
.corkboard ul { list-style: none; margin: 0.4rem 0 0; padding: 0; display: grid; gap: 0.6rem; }
.card { position: relative; width: 100%; display: flex; gap: 0.7rem; align-items: center; text-align: left; background: var(--mm-parchment); color: #2a1d14; border: 2px solid transparent; border-radius: 4px; padding: 0.5rem; cursor: pointer; box-shadow: 0 4px 8px rgba(0, 0, 0, 0.35); transition: transform 0.15s ease; font-family: var(--mm-serif); }
.corkboard li:nth-child(odd) .card { transform: rotate(-1deg); }
.corkboard li:nth-child(even) .card { transform: rotate(1deg); }
.card:hover, .card.on { transform: rotate(0) scale(1.02); border-color: var(--mm-blood); }
.pin { position: absolute; top: -6px; left: 50%; width: 12px; height: 12px; border-radius: 50%; background: var(--mm-blood); box-shadow: 0 2px 2px rgba(0, 0, 0, 0.5); }
.who { display: grid; gap: 0.1rem; font-size: 0.82rem; }
.who strong { font-size: 0.95rem; }
.who em { color: var(--mm-blood); font-size: 0.75rem; }

.interview { background: var(--mm-wood-2); border: 1px solid #5b4326; border-radius: 10px; display: flex; flex-direction: column; min-height: 520px; }
.interview-head { display: flex; gap: 0.9rem; align-items: center; padding: 0.9rem 1rem; border-bottom: 1px solid #5b4326; background: linear-gradient(90deg, rgba(201, 161, 74, 0.12), transparent); }
.interview-head h2 { margin: 0; color: var(--mm-parchment); }
.interview-head p { margin: 0; color: #c9b48a; font-style: italic; }
.talk { flex: 1; overflow-y: auto; padding: 1rem; display: grid; gap: 0.7rem; align-content: start; max-height: 460px; }
.quiet { color: #c9b48a; font-style: italic; text-align: center; margin-top: 2rem; }
.line { margin: 0; padding: 0.6rem 0.8rem; border-radius: 10px; max-width: 85%; line-height: 1.5; }
.line .speaker { display: block; font: 700 0.7rem var(--mm-type); text-transform: uppercase; letter-spacing: 0.08em; margin-bottom: 0.2rem; opacity: 0.8; }
.line.you { justify-self: end; background: #3a2a1d; border: 1px solid #8a6a3f; font-family: var(--mm-type); font-size: 0.92rem; }
.line.them { justify-self: start; background: var(--mm-parchment); color: #2a1d14; }
.caret { animation: blink 0.8s steps(1) infinite; }
.ask { display: flex; gap: 0.5rem; align-items: center; padding: 0.8rem; border-top: 1px solid #5b4326; position: relative; }
.ask input { flex: 1; background: #1b1410; color: var(--mm-parchment); border: 1px solid #8a6a3f; border-radius: 8px; padding: 0.7rem 3.6rem 0.7rem 0.8rem; font-family: var(--mm-type); }
.ask input:focus { outline: 2px solid var(--mm-brass); }
.counter { position: absolute; right: 6.2rem; font: 0.7rem var(--mm-type); color: #8a6a3f; }

.lower { display: grid; grid-template-columns: 1.2fr 1fr; gap: 1rem; margin-top: 1rem; }
.plan, .archive { background: var(--mm-wood-2); border: 1px solid #5b4326; border-radius: 10px; padding: 1rem; }
.archive .ask { padding: 0; border: 0; }
.archive .ask input { padding-right: 0.8rem; }
.hint { color: #c9b48a; font-size: 0.88rem; margin: 0 0 0.7rem; }
.leader { margin-top: 1rem; }

.evidence-toast { position: fixed; bottom: 1.5rem; right: 1.5rem; max-width: 380px; background: var(--mm-parchment); color: #2a1d14; border: 3px solid var(--mm-brass); border-radius: 8px; padding: 0.9rem 1rem; display: grid; gap: 0.35rem; box-shadow: 0 10px 30px rgba(0, 0, 0, 0.5); z-index: 40; font-size: 0.9rem; }
.evidence-toast strong { color: var(--mm-blood); font-size: 1.05rem; letter-spacing: 0.05em; }
.drop-enter-active { animation: slam 0.45s cubic-bezier(0.2, 1.4, 0.4, 1); }
.drop-leave-active { transition: opacity 0.4s ease; }
.drop-leave-to { opacity: 0; }

.verdict { position: fixed; inset: 0; display: grid; place-items: center; z-index: 60; padding: 1rem; background: rgba(8, 5, 3, 0.88); }
.verdict-card { max-width: 560px; text-align: center; background: var(--mm-wood-2); border: 3px solid var(--mm-brass); border-radius: 12px; padding: 2rem 1.5rem; position: relative; }
.big-stamp { font: 900 2.4rem var(--mm-type); letter-spacing: 0.08em; margin: 0 0 0.6rem; transform: rotate(-6deg); display: inline-block; padding: 0.2rem 0.8rem; border: 5px double; animation: stamp 0.5s cubic-bezier(0.2, 1.6, 0.4, 1); }
.won .big-stamp { color: #5fdc9b; }
.lost .big-stamp { color: #e05555; }
.score { color: var(--mm-brass); font-weight: 700; }
.verdict-actions { display: flex; flex-wrap: wrap; gap: 0.6rem; justify-content: center; margin-top: 1rem; }

@keyframes flicker { from { opacity: 0.6; transform: scale(0.96); } to { opacity: 1; transform: scale(1.04); } }
@keyframes blink { 50% { opacity: 0; } }
@keyframes slam { from { transform: translateY(40px) scale(0.9); opacity: 0; } to { transform: none; opacity: 1; } }
@keyframes stamp { from { transform: rotate(-6deg) scale(2.4); opacity: 0; } to { transform: rotate(-6deg) scale(1); opacity: 1; } }

@media (max-width: 1100px) {
  .desk { grid-template-columns: 1fr 1fr; }
  .notes { grid-column: 1 / -1; }
  .case-head { grid-template-columns: 1fr; }
  .head-actions { grid-auto-flow: column; justify-content: start; }
}
@media (max-width: 760px) {
  .desk, .lower { grid-template-columns: 1fr; }
  .meters { grid-template-columns: repeat(2, 1fr); }
  .corkboard ul { grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); }
  .interview { min-height: 420px; }
}
</style>
