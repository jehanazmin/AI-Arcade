<script setup lang="ts">
const { info, game, phase, picked, error, load, start, next, answer, finish, toLobby, showFinal } = useQuiz()
const { player } = useAuth()

const TILES = [
  { shape: '▲', colour: '#e21b3c', name: 'red triangle' },
  { shape: '◆', colour: '#1368ce', name: 'blue diamond' },
  { shape: '●', colour: '#d89e00', name: 'yellow circle' },
  { shape: '■', colour: '#26890c', name: 'green square' },
]
const AI = ['rookie', 'professor', 'joker']
const custom = ref('')
const chosenTopic = ref('Space')
const remaining = ref(0)
const board = ref<{ load: () => Promise<void> } | null>(null)
let deadline = 0
let ticker: ReturnType<typeof setInterval> | null = null

onMounted(async () => {
  await load()
  ticker = setInterval(tick, 200)
})
onBeforeUnmount(() => { if (ticker) clearInterval(ticker) })

const me = computed(() => player.value?.game_id ?? '')
const total = computed(() => game.value?.answer_seconds ?? info.value?.answer_seconds ?? 30)
const round = computed(() => game.value?.last_round)
const shown = computed(() => (phase.value === 'reveal' && round.value
  ? { number: round.value.number, question: round.value.question, options: round.value.options }
  : game.value?.current))
const scoreboard = computed(() => [me.value, ...AI].map((name) => ({ name, score: game.value?.scores[name] ?? 0 })).sort((a, b) => b.score - a.score))
const podium = computed(() => (game.value?.ranking ?? []).slice(0, 3))
const myPlace = computed(() => (game.value?.ranking ?? []).findIndex((row) => row.name === me.value) + 1)

watch(() => [phase.value, game.value?.current?.number], () => {
  if (phase.value === 'question' && game.value?.current) {
    deadline = Date.now() + game.value.current.seconds_left * 1000
    tick()
  }
})
watch(phase, (now) => { if (now === 'final') board.value?.load() })

function tick() {
  if (phase.value !== 'question') return
  remaining.value = Math.max(0, (deadline - Date.now()) / 1000)
  if (remaining.value <= 0) finish()
}

function stateOf(name: string) {
  if (phase.value === 'question') return name === me.value ? 'none' : 'thinking'
  if (phase.value === 'locked') return name === me.value ? 'locked' : 'thinking'
  if (phase.value === 'reveal' && round.value) {
    const pick = round.value.picks[name]
    if (pick === null || pick === undefined) return 'none'
    return pick === round.value.correct ? 'right' : 'wrong'
  }
  return 'none'
}
function pickLabel(name: string) {
  if (phase.value !== 'reveal' || !round.value) return ''
  const pick = round.value.picks[name]
  return pick === null || pick === undefined ? 'no answer' : `${TILES[pick].shape} ${round.value.options[pick]}`
}
function tileClass(index: number) {
  if (phase.value === 'reveal' && round.value) return index === round.value.correct ? 'correct' : 'dim'
  if (picked.value !== null) return index === picked.value ? 'picked' : 'dim'
  return ''
}
function begin(topic: string) {
  const clean = topic.trim()
  if (clean) start(clean)
}
</script>

<template>
  <div class="showdown">
    <div class="lights" aria-hidden="true"><span /><span /><span /><span /></div>

    <header class="marquee">
      <h1>QUIZ <span>SHOWDOWN</span></h1>
      <p v-if="game && phase !== 'lobby'">Topic: <strong>{{ game.topic }}</strong> · Round {{ Math.max(1, game.round) }} of {{ game.rounds_total }}</p>
      <div v-if="game && phase !== 'lobby'" class="dots" aria-label="Rounds">
        <span v-for="n in game.rounds_total" :key="n" :class="{ done: n < game.round || (n === game.round && (phase === 'reveal' || phase === 'final')), now: n === game.round && phase !== 'reveal' && phase !== 'final' }" />
      </div>
    </header>

    <StatusMessage kind="error" :message="error" />

    <section v-if="phase === 'lobby'" class="lobby">
      <div class="stage-card">
        <h2>Pick your topic</h2>
        <p>{{ info?.rounds ?? 5 }} rounds · {{ info?.answer_seconds ?? 30 }} seconds a question · {{ info?.points ?? 10 }} points for each right answer. Three AI contestants play against you.</p>
        <div class="topics">
          <button v-for="topic in info?.topics ?? []" :key="topic" type="button" class="topic" :class="{ on: chosenTopic === topic }" @click="chosenTopic = topic">{{ topic }}</button>
        </div>
        <form class="custom" @submit.prevent="begin(custom || chosenTopic)">
          <label for="topic" class="sr-only">Or type your own topic</label>
          <input id="topic" v-model="custom" maxlength="40" placeholder="…or type your own topic" autocomplete="off">
          <button type="submit" class="go">Start the show!</button>
        </form>
        <p class="hint">Topics use letters, numbers, spaces, &amp;, ' and -.</p>
      </div>
      <div class="line-up">
        <h2>Tonight's contestants</h2>
        <QuizContestant :name="me" me :score="0" />
        <QuizContestant v-for="name in AI" :key="name" :name="name" :score="0" />
      </div>
      <div class="lobby-board"><LeaderboardTable ref="board" game="quiz" compact /></div>
    </section>

    <section v-else-if="phase === 'loading'" class="waiting" role="status">
      <div class="spotlight" aria-hidden="true">🎤</div>
      <p>The question writer is preparing your question…</p>
    </section>

    <section v-else-if="phase === 'final' && game" class="final">
      <h2>Final results</h2>
      <div class="podium">
        <div v-for="(row, index) in podium" :key="row.name" class="step" :class="`p${index + 1}`">
          <QuizContestant :name="row.name" :me="row.name === me" :score="row.score" />
          <div class="block"><span>{{ index + 1 }}</span></div>
        </div>
      </div>
      <p class="verdict">
        You finished <strong>{{ myPlace === 1 ? '1st' : myPlace === 2 ? '2nd' : myPlace === 3 ? '3rd' : `${myPlace}th` }}</strong>
        with <strong>{{ game.scores[me] ?? 0 }}</strong> points{{ game.result ? ` and ${game.result.effort} right answer${game.result.effort === 1 ? '' : 's'}` : '' }}.
      </p>
      <div class="actions">
        <button type="button" class="go" @click="toLobby">Play again</button>
        <NuxtLink class="ghost" to="/games/quiz/leaderboard">Full leaderboard</NuxtLink>
      </div>
      <div class="lobby-board"><LeaderboardTable ref="board" game="quiz" compact /></div>
    </section>

    <section v-else-if="game && shown" class="play">
      <div class="main">
        <div v-if="phase === 'question'" class="clock" role="timer" :aria-label="`${Math.ceil(remaining)} seconds left`">
          <div class="bar"><span :style="{ width: `${(remaining / total) * 100}%` }" :class="{ hurry: remaining < 6 }" /></div>
          <span class="secs" :class="{ hurry: remaining < 6 }">{{ Math.ceil(remaining) }}</span>
        </div>
        <h2 class="question">{{ shown.question }}</h2>
        <div class="tiles" role="group" aria-label="Answers">
          <button
            v-for="(option, index) in shown.options"
            :key="index"
            type="button"
            class="tile"
            :class="tileClass(index)"
            :style="{ '--tile': TILES[index].colour }"
            :disabled="phase !== 'question'"
            :aria-label="`${TILES[index].name}: ${option}`"
            @click="answer(index)"
          >
            <span class="shape" aria-hidden="true">{{ TILES[index].shape }}</span>
            <span class="text">{{ option }}</span>
            <span v-if="phase === 'reveal' && round && index === round.correct" class="tick" aria-hidden="true">✔</span>
          </button>
        </div>
        <p v-if="phase === 'locked'" class="locked" role="status">{{ picked === null ? "Time's up!" : 'Locked in!' }} The panel is answering…</p>
        <div v-if="phase === 'reveal' && round" class="reveal">
          <p v-if="round.host" class="host"><span aria-hidden="true">🎙️</span> {{ round.host }}</p>
          <p class="facts" :class="round.fact_check">Fact checker: {{ round.fact_check === 'agrees' ? 'agrees with the answer' : round.fact_check === 'disagrees' ? 'thinks the answer is wrong (the score still counts)' : 'unavailable this round' }}</p>
          <button v-if="game.status === 'playing'" type="button" class="go big" @click="next">Next question →</button>
          <button v-else type="button" class="go big" @click="showFinal">See the final results 🏆</button>
        </div>
      </div>

      <aside class="side" aria-label="Scoreboard">
        <h2>Scoreboard</h2>
        <TransitionGroup name="shuffle" tag="div" class="list">
          <QuizContestant
            v-for="row in scoreboard"
            :key="row.name"
            :name="row.name"
            :me="row.name === me"
            :score="row.score"
            :state="stateOf(row.name)"
            :pick="pickLabel(row.name)"
            :reason="phase === 'reveal' && row.name !== me ? round?.reasons[row.name] : ''"
            :delta="phase === 'reveal' ? round?.points[row.name] : 0"
          />
        </TransitionGroup>
      </aside>
    </section>
  </div>
</template>

<style scoped>
.showdown {
  --board-bg: rgba(255, 255, 255, 0.08); --board-text: #fff; --board-line: rgba(255, 255, 255, 0.25); --board-muted: #d6c8ff; --board-me: rgba(255, 214, 10, 0.2);
  position: relative;
  overflow: hidden;
  min-height: calc(100vh - 56px);
  background: radial-gradient(circle at 50% -10%, #7b2ff7 0%, #46178f 40%, #1d0b3d 100%);
  color: #fff;
  font-family: "Arial Black", "Segoe UI Black", "Trebuchet MS", system-ui, sans-serif;
  padding: 1.25rem 1.25rem 4rem;
}
.showdown > *:not(.lights) { position: relative; max-width: 1240px; margin-left: auto; margin-right: auto; }
.lights { position: absolute; inset: 0; pointer-events: none; }
.lights span { position: absolute; top: -20%; width: 30vw; height: 120%; background: linear-gradient(rgba(255, 255, 255, 0.12), transparent 70%); transform-origin: top center; animation: sweep 7s ease-in-out infinite alternate; }
.lights span:nth-child(1) { left: 0; transform: rotate(18deg); }
.lights span:nth-child(2) { left: 25%; animation-delay: -2s; }
.lights span:nth-child(3) { left: 50%; animation-delay: -4s; }
.lights span:nth-child(4) { right: 0; transform: rotate(-18deg); animation-delay: -1s; }

.marquee { text-align: center; margin-bottom: 1rem; }
.marquee h1 { margin: 0; font-size: clamp(2rem, 5vw, 3.2rem); letter-spacing: 0.06em; text-shadow: 0 4px 0 #1d0b3d; }
.marquee h1 span { color: #ffd60a; }
.marquee p { margin: 0.2rem 0 0; font-family: "Segoe UI", system-ui, sans-serif; }
.dots { display: flex; justify-content: center; gap: 0.4rem; margin-top: 0.5rem; }
.dots span { width: 14px; height: 14px; border-radius: 50%; background: rgba(255, 255, 255, 0.25); }
.dots span.done { background: #ffd60a; }
.dots span.now { background: #fff; animation: beat 0.8s ease-in-out infinite; }

.lobby { display: grid; grid-template-columns: 1.4fr 1fr; gap: 1.2rem; align-items: start; }
.stage-card, .line-up, .final, .play .side { background: rgba(255, 255, 255, 0.08); border: 2px solid rgba(255, 255, 255, 0.2); border-radius: 22px; padding: 1.2rem; backdrop-filter: blur(4px); }
.stage-card h2, .line-up h2, .side h2, .final h2 { margin: 0 0 0.6rem; }
.stage-card p, .hint { font-family: "Segoe UI", system-ui, sans-serif; }
.line-up { display: grid; gap: 0.6rem; }
.lobby-board { grid-column: 1 / -1; font-family: "Segoe UI", system-ui, sans-serif; }
.topics { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); grid-auto-rows: 1fr; gap: 0.6rem; margin: 1rem 0; }
.topic { display: flex; align-items: center; justify-content: center; min-height: 4.6rem; line-height: 1.2; text-align: center; border: 0; border-radius: 14px; padding: 0.9rem 0.6rem; font: inherit; font-size: 1rem; color: #fff; cursor: pointer; background: #1368ce; box-shadow: inset 0 -5px 0 rgba(0, 0, 0, 0.25); transition: transform 0.12s ease; }
.topic:nth-child(4n + 1) { background: #e21b3c; }
.topic:nth-child(4n + 2) { background: #1368ce; }
.topic:nth-child(4n + 3) { background: #d89e00; }
.topic:nth-child(4n + 4) { background: #26890c; }
.topic:hover { transform: translateY(-3px); }
.topic.on { outline: 4px solid #fff; transform: scale(1.04); }
.custom { display: flex; gap: 0.6rem; }
.custom input { flex: 1; border: 0; border-radius: 12px; padding: 0.8rem; font: inherit; font-family: "Segoe UI", system-ui, sans-serif; }
.go { border: 0; border-radius: 14px; padding: 0.8rem 1.3rem; font: inherit; font-size: 1.05rem; cursor: pointer; background: #ffd60a; color: #1d0b3d; box-shadow: inset 0 -5px 0 rgba(0, 0, 0, 0.2); text-decoration: none; }
.go.big { font-size: 1.25rem; padding: 1rem 1.6rem; }
.ghost { border: 2px solid #fff; color: #fff; border-radius: 14px; padding: 0.7rem 1.2rem; text-decoration: none; }

.waiting { display: grid; justify-items: center; gap: 1rem; padding: 5rem 1rem; font-size: 1.2rem; font-family: "Segoe UI", system-ui, sans-serif; }
.spotlight { font-size: 4rem; animation: beat 0.9s ease-in-out infinite; }

.play { display: grid; grid-template-columns: 1fr 340px; gap: 1.2rem; align-items: start; }
.clock { display: flex; align-items: center; gap: 0.8rem; margin-bottom: 0.8rem; }
.bar { flex: 1; height: 16px; background: rgba(255, 255, 255, 0.2); border-radius: 999px; overflow: hidden; }
.bar span { display: block; height: 100%; background: #ffd60a; transition: width 0.2s linear; }
.bar span.hurry { background: #ff4d6d; }
.secs { width: 64px; height: 64px; border-radius: 50%; background: #fff; color: #46178f; display: grid; place-items: center; font-size: 1.8rem; }
.secs.hurry { color: #e21b3c; animation: beat 0.5s ease-in-out infinite; }
.question { background: #fff; color: #1d0b3d; border-radius: 18px; padding: 1.4rem 1.2rem; text-align: center; font-size: clamp(1.2rem, 2.6vw, 1.8rem); margin: 0 0 1rem; box-shadow: 0 8px 0 rgba(0, 0, 0, 0.25); }
.tiles { display: grid; grid-template-columns: 1fr 1fr; gap: 0.8rem; }
.tile { position: relative; display: flex; align-items: center; gap: 0.9rem; min-height: 96px; border: 0; border-radius: 16px; padding: 1rem; background: var(--tile); color: #fff; font: inherit; font-size: clamp(1rem, 2vw, 1.25rem); text-align: left; cursor: pointer; box-shadow: inset 0 -7px 0 rgba(0, 0, 0, 0.25); transition: transform 0.12s ease, opacity 0.25s ease, filter 0.25s ease; }
.tile:hover:not(:disabled) { transform: translateY(-3px) scale(1.01); }
.tile:disabled { cursor: default; }
.tile.dim { opacity: 0.35; filter: grayscale(0.5); }
.tile.picked { outline: 5px solid #fff; animation: lock 0.35s ease; }
.tile.correct { outline: 5px solid #fff; animation: glow 1s ease-in-out infinite alternate; }
.shape { font-size: 2rem; text-shadow: 0 2px 0 rgba(0, 0, 0, 0.25); }
.tick { margin-left: auto; font-size: 2rem; }
.locked { text-align: center; font-size: 1.2rem; margin: 1rem 0 0; animation: beat 1s ease-in-out infinite; }
.reveal { display: grid; gap: 0.6rem; justify-items: center; margin-top: 1rem; font-family: "Segoe UI", system-ui, sans-serif; }
.host { background: rgba(0, 0, 0, 0.3); border-radius: 14px; padding: 0.7rem 1rem; font-size: 1.05rem; font-style: italic; margin: 0; }
.facts { margin: 0; font-size: 0.9rem; opacity: 0.9; }
.facts.disagrees { color: #ffb3c1; }
.side .list { display: grid; gap: 0.6rem; font-family: "Segoe UI", system-ui, sans-serif; }
.shuffle-move { transition: transform 0.5s ease; }

.final { text-align: center; }
.podium { display: grid; grid-template-columns: 1fr 1fr 1fr; align-items: end; gap: 0.8rem; margin: 1rem 0; font-family: "Segoe UI", system-ui, sans-serif; }
.step { display: grid; gap: 0.4rem; }
.p1 { order: 2; }
.p2 { order: 1; }
.p3 { order: 3; }
.block { display: grid; place-items: center; color: #1d0b3d; font-size: 2rem; border-radius: 12px 12px 0 0; animation: rise-up 0.7s cubic-bezier(0.2, 1.3, 0.4, 1); }
.p1 .block { height: 150px; background: #ffd60a; }
.p2 .block { height: 110px; background: #d9d9e8; }
.p3 .block { height: 80px; background: #e0a96d; }
.verdict { font-family: "Segoe UI", system-ui, sans-serif; font-size: 1.15rem; }
.actions { display: flex; justify-content: center; gap: 0.7rem; flex-wrap: wrap; margin-bottom: 1rem; }

@keyframes sweep { from { transform: rotate(-15deg); } to { transform: rotate(15deg); } }
@keyframes beat { 50% { transform: scale(1.08); } }
@keyframes lock { 50% { transform: scale(0.95); } }
@keyframes glow { from { box-shadow: 0 0 0 rgba(255, 255, 255, 0.6), inset 0 -7px 0 rgba(0, 0, 0, 0.25); } to { box-shadow: 0 0 30px rgba(255, 255, 255, 0.9), inset 0 -7px 0 rgba(0, 0, 0, 0.25); } }
@keyframes rise-up { from { transform: scaleY(0); transform-origin: bottom; } to { transform: scaleY(1); transform-origin: bottom; } }

@media (max-width: 980px) {
  .lobby, .play { grid-template-columns: 1fr; }
}
@media (max-width: 560px) {
  .tiles { grid-template-columns: 1fr; }
  .tile { min-height: 70px; }
  .podium { grid-template-columns: 1fr; }
  .p1, .p2, .p3 { order: initial; }
  .block { display: none; }
}
</style>
