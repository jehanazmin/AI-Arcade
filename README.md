# AI Arcade

Three games played against AI, behind one account:

| Game | What you do | Built with |
|---|---|---|
| **Midnight Mansion** | A detective mystery. Question four suspects, search the rooms, read the case files, then name the killer and the weapon | LangChain + LangGraph |
| **Fridge Wars** | Tell the kitchen crew what is in your fridge and who is allergic to what. A chef, a nutritionist and a critic cook up a safe dish | CrewAI |
| **Quiz Showdown** | A game-show quiz on any topic, against three AI contestants with their own personalities | Google ADK |

Each game has its own leaderboard. You can use AI models from many providers (OpenAI, Anthropic, Google
Gemini, Mistral, Groq, DeepSeek, OpenRouter, a model on your own computer with Ollama, or any
OpenAI-compatible server).

### What it looks like

After you sign in, the home page shows the three games, each with its own leaderboard:

![The AI Arcade home page after signing in, showing Midnight Mansion, Fridge Wars and Quiz Showdown](docs/screenshots/home.png)

The small AI Arcade window starts the games on your computer. Its settings window is where you choose the AI model:

![The AI Arcade window with four green "ready" lights, and its settings window for the model and the optional email](docs/screenshots/arcade-settings.png)

### The games and their rules

#### Midnight Mansion: a detective mystery

![Midnight Mansion: the suspects, the map of the manor and the detective's notebook](docs/screenshots/mystery.png)

Ravenhollow Manor, a stormy autumn night in 1928. Someone has been murdered, and you are the detective.

- **Five suspects:** Lady Margaret Ravenhollow, Victor Hale, Clara Finch, Dr. Julian Moss and Oliver Ravenhollow.
  Each is played by the AI, knows only their own part of the story, and may hide something.
- **Question the suspects:** you have **12 questions** in total. Choose who to ask and type your question.
- **Search the rooms** (Study, Library, Kitchen, Conservatory) for clues, and **ask the case files** about the
  background. These do not use up your questions.
- Your **notebook** keeps every answer and clue you have found.
- **Accuse once.** Name the killer **and** the weapon (silver letter opener, foxglove poison in the brandy, brass
  candlestick, or pistol from the gun room). You are asked to confirm, and then the case is closed. Both must be
  right to win.
- **Leaderboard:** most cases solved, then fewest questions used on the solved cases.

#### Fridge Wars: a cooking show

![Fridge Wars: the fridge, the allergy buttons and the kitchen crew at their stations](docs/screenshots/kitchen.png)

Your leftovers become dinner. An AI kitchen crew cooks with what is in your fridge.

- **Fill the fridge** with up to **12 ingredients**, from the pantry or typed in.
- **Mark any allergies:** peanut, tree nut, dairy, egg, gluten, shellfish, fish, soy or sesame. Choose **1 to 8 servings**.
- **Send the order.** The head chef writes a recipe from your ingredients only, the nutritionist estimates the
  calories and adds a health tip, and the critic tastes it and scores it out of 10.
- A dish needs **7 or more** from the critic to be **served**. Below that, it goes back for a redo, up to
  **2 redos** (3 tries in all). If the critic is still unhappy, nothing is served.
- Every recipe is also checked against your allergies by the kitchen itself, not by the AI. A dish with an
  ingredient you are allergic to is never served, whatever its score.
- **Leaderboard:** highest total of critic scores for served dishes, then fewest redos on those dishes.

#### Quiz Showdown: a game-show quiz

![Quiz Showdown: a question on the big card, the four coloured answer tiles and the scoreboard](docs/screenshots/quiz.png)

Five fast rounds against three AI contestants: Riley the Rookie, Prof. Penrose and Jojo the Joker.

- **Pick a topic** from the tiles, or type your own (letters, numbers, spaces, `&`, `'` and `-`).
- **5 rounds.** Each question has four answers. You have **30 seconds** to pick one; the clock is kept on the
  server, so a late answer scores nothing.
- **10 points** for each right answer. The AI contestants answer the same question in their own style.
- After each round the host reveals the answer and the fact checker gives its verdict. Each new question is
  checked against the earlier ones, so one game does not ask the same thing twice.
- At the end, the podium shows the top three.
- **Leaderboard:** most total points, then most games finished.

Every leaderboard counts only results the gateway saw happen in a game. Scores cannot be posted from outside.

---

## Play it (no programming needed)

### 1. Download

Go to the [**Releases** page](../../releases/latest) and download the file for your computer:

| Computer | File |
|---|---|
| Windows 10 or 11 (64-bit) | `AI-Arcade-Setup-<version>.exe` |
| Linux (64-bit) | `AI-Arcade-<version>-x86_64.AppImage` |

You do not need Python, Node, Docker or a terminal. Everything is inside the download.

### 2. Install

**Windows**
1. Double-click `AI-Arcade-Setup-<version>.exe`.
2. Windows may say "Windows protected your PC", because this student project is not signed. Click
   **More info**, then **Run anyway**.
3. Click **Next** until it finishes. It installs for you only and does not need an administrator.
4. Leave **Start AI Arcade now** ticked and click **Finish**. Next time, open **AI Arcade** from the Start menu.

**Linux**
1. Right-click the `.AppImage` file, choose **Properties**, then **Permissions**, and tick **Allow executing file as program**
   (or run `chmod +x AI-Arcade-*.AppImage` in a terminal).
2. Double-click it. The first time, it adds **AI Arcade** to your applications menu.

### 3. The first-run window

The first time AI Arcade opens, it asks for the AI model to use (the settings window in the second picture above):

1. **Provider:** for example OpenAI.
2. **Model name:** the model's name from the provider's website (for OpenAI it fills in `gpt-6-luna`).
3. **API key:** create one on your provider's website and paste it here. Then click **Test key**. A green tick
   means it works. (Ollama, on your own computer, needs no key.)
4. **Forgot password (optional):** a Gmail address and a Gmail *app password*
   ([how to make one](https://support.google.com/accounts/answer/185833)). With them, players can get a
   password-reset email. Leave both empty and the login page will say "Password reset is off".
5. Click **Save and start**.

Your key and settings are saved only on this computer, in your own data folder (see below). They are never
put in the program or sent anywhere except to the provider you chose. Change them any time with the
**Settings** button.

### 4. Play

The AI Arcade window shows four lights. When they all say **● ready**, your browser opens the arcade at
`http://localhost:3100` (or another number if 3100 is busy). Sign up with an email, a username and a
password, then pick a game.

**Keep the small AI Arcade window open while you play. Closing it stops the games.**

### Where your data is

| | Folder |
|---|---|
| Windows | `%LOCALAPPDATA%\AI Arcade` (paste it into the File Explorer address bar) |
| Linux | `~/.local/share/ai-arcade` |

It holds your settings, the accounts and scores (one SQLite file), and logs. Installing a new version keeps
it. To start completely fresh, close AI Arcade and delete that folder.

### What it costs

The games call the AI model you chose and your provider bills you for it. From our cost report (20 games each,
OpenAI `gpt-6-luna` at $0.10 per million input tokens and $0.50 per million output tokens):

| Game | Average cost per game |
|---|---|
| Midnight Mansion | about $0.0003 |
| Fridge Wars | about $0.0012 |
| Quiz Showdown | about $0.0013 |
| **All three, on average** | **about $0.0009** (under $1 for 1,000 games) |

The full report is in [`reports/`](reports/). Other models cost more or less; check your provider's price page.
Each player can make at most 300 AI moves a day, so nobody can run up a large bill by accident.

### Troubleshooting

| What you see | What to do |
|---|---|
| **Test key** says "The provider refused this key" | Copy the whole key again from the provider's website. Keys are long; make sure nothing was cut off |
| **Test key** says "no credit or hit a limit" | Add credit or a payment method on the provider's billing page |
| **Test key** says "does not know this model name" | Check the exact model name on the provider's website (spelling and dashes matter) |
| A light says **✘ stopped** | Click **Data folder**, open `logs`, and look at the newest `.console.log` file. Close AI Arcade and open it again. If it keeps happening, open an issue on GitHub and attach that file (it should never contain your key, but look before you share it) |
| The browser did not open | Click **Open the arcade** in the AI Arcade window |
| "Too many tries. Try again in N seconds." | A safety limit (for example 5 sign-in tries in 15 minutes). Wait the number of seconds shown |
| "Password reset is off" | No email was added. Open **Settings** in the AI Arcade window and add a Gmail address and app password |
| Signed out after a while | For safety, sign-ins last at most 7 days. Sign in again |
| Linux: double-clicking does nothing | Make the file executable (step 2 above). On very old systems, run it from a terminal to see the message |
| Opening AI Arcade twice | The second one just opens the browser at the running arcade |

The limits that stop people guessing passwords or overusing the AI are counted in memory in the Player
build, because it is one program on one computer. They reset when you close AI Arcade.

---

## For developers

- [`DEVELOPING.md`](DEVELOPING.md): set up, start, test and stop; the folder map; how to add a game; how to contribute.
- [`ARCHITECTURE.md`](ARCHITECTURE.md): the diagram, what happens on one click, and every endpoint.
- [`HARNESS.md`](HARNESS.md), [`SECURITY.md`](SECURITY.md), [`PRODUCTION.md`](PRODUCTION.md): the safety harness,
  private traffic, and how we would run it in production.
- `docker compose up --build` starts the whole system with the free practice model at http://localhost:3100.

All characters, art and stories are original to this project.
