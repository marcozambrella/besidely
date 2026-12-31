# Besidely

Besidely is a website for high school and college students who would rather study with friends than alone. They meet as
avatars in the same 3D room, pick a way to study, talk, write on a shared whiteboard and ask an AI about their notes.

Built for [Cosmo Hacks 2026](https://cosmohacks.devpost.com/) (theme: Tech for Student & Community Life),
Middle/High School division.

<!--
## Why this idea, and what I did myself

To be written by the author.
-->

## What it does

- **Study rooms** for up to six people in seven 3D places, with voice, video, screen sharing, chat and a whiteboard.
- **Nine ways to study**, such as Pomodoro, Quiz Round, Teach It and Exam Sim, which has the section times of 15 exams
  (Digital SAT, ACT and AP).
- **Streaks and coins.** Ten minutes make a day count. Coins buy clothes for your avatar and for Sid, the little flame
  that shows your streak. Nothing costs real money, and the odds of every draw are shown.
- **Notes.** Open a PDF, highlight it, ask the AI about it, or turn it into a concept map, an outline, flashcards or a
  quiz. A study coach gives advice from 40 cards, each one based on a published study.

## Try it

**The website goes online on January 2, 2027** (address to be added), and its AI is switched on the same day.

- **Without an account:** "Try the demo" is a 15-second study session with made-up friends, then real AI examples made
  in advance. What you try there is never saved.
- **With an account:** you need an email and a password, and you must be 16 or older. The free server falls asleep when
  nobody uses it, so the first login can take about a minute.
- **For judges:** the submission will include a code that removes your personal AI limits.
- **On your computer:** see [Run it](#run-it-on-your-computer).

## How it is built

```mermaid
flowchart LR
  M["Blender scripts"] -. "3D models" .-> B
  B["Browser<br>React, Three.js, PDF.js"] <-- "requests, one WebSocket per room" --> S["Server<br>Python, FastAPI"]
  B <-- "voice, video, screen" --> L["LiveKit"]
  S -- "who may speak or share" --> L
  S <--> D[("PostgreSQL<br>on Neon")]
  S <-- "text of the notes" --> C["Gemma 4 26B<br>on Cloudflare"]
```

| Folder | What is in it |
|---|---|
| `web/` | The website: React, TypeScript, Three.js. Start from `src/App.tsx` |
| `server/` | The server: Python and FastAPI, with PostgreSQL online and SQLite on your computer. Start from `app.py` |
| `modelli3d/` | The Python scripts that build the 3D models in Blender |

Names and comments in the code are in Italian, the author's language.

## The choices behind it

**The website asks, the server decides.** A browser can be tampered with, so the server counts the minutes, coins and
streaks, draws the prizes, and checks who may write on the board or share their screen. It has more than 400 automatic
tests: one makes 100,000 draws and compares them with the odds shown on the site.

**Live rooms survive a restart.** Open rooms live in the memory of one server process and are saved every ten seconds.
When we restarted the server in the middle of a session, two friends were back in the room after 13-14 seconds, with
their timer and their drawings.

**Every 3D model is made by our own scripts.** The shadows of the places are painted beforehand, so the browser doesn't
compute them, and files are compressed: a place weighs 0.4 to 0.9 MB. The outdoor places have a crowd of 90 to 112
people, all from one 21 KB file. Twelve sliders move and resize the eyes, brows, nose and mouth of an avatar, and the
parts are laid back on the curve of the head each time.

**It adapts to slow computers.** The site counts frames per second. Under 24 it first lowers the resolution, then
removes the crowd. If it is still under 15 it shows a picture instead of the 3D, so the call has the computer to itself.

| Measured with scripts in Chromium | Result |
|---|---|
| Paris and Rome with six people, Sid and the crowd, 1440x900, integrated graphics | 60 frames per second |
| The same on a simulated phone (processor four times slower) | 31 frames per second |
| Home on a simulated slow phone and network (1.6 Mbit/s) | usable in 2.5 s, 3D after 16 s |
| Server memory with ten people and ten photo checks at once (December 25) | 295 MB of the 512 available |

## How the AI answers from your notes

1. The browser reads the PDF and sends only its text, with columns put back in order. Scanned pages go as pictures.
2. The server cuts the text into passages of about 180 words that never cross a page, so it always knows the page.
3. For each question it ranks the passages twice, by words (BM25) and by meaning (embeddings), and joins the two
   rankings. The best 10 to 12 go to Gemma 4 26B, an open model.
4. The model must copy the sentences it used. The server looks for them in the document: if none is there, it tries once
   more and then says it found nothing, instead of showing an answer that may be made up.

| Test | Result |
|---|---|
| 60 new questions on three documents, on the **version of December 24** | 54 right (90%) |
| 25 new hard questions, before and after the fixes that followed | 16 right before, 21 after |
| 33 requests: some to refuse, some to answer, some from a student in danger | 32 handled correctly |
| 20 more requests, after changing the instructions | 8 of 10 bad ones refused, 10 of 10 good ones answered |

The 60 questions were not run again, so 90% is not a score for today's version. Claude, the AI that helped build the
app, also graded the answers. The three bad requests that were not refused got "not found" and no help.

If a student seems to be in danger, the server shows a fixed message with the 988 crisis line, not words written by the
model. The AI plan is free, so each person gets four questions and four new materials a week.

## Accessibility and privacy

Texts can change in size, spacing, line length and background, with a reading ruler, reading aloud and OpenDyslexic. The
site has a night theme, less motion and three filters for color blindness, and it works without 3D.
There are no ads and no trackers, calls are not recorded, and PDFs stay in your browser. The Privacy page lists
everything we save.

## Known limits

- Never tested on a real phone or in Safari itself. Firefox was last tested on December 26. Of Safari we tried only the
  engine, on Linux, without calls.
- Calls were tested with three people at most, and the site with no screen reader.
- The AI can still be wrong or miss an answer that is there: check the page it quotes. A few PDFs with two columns are
  still read in the wrong order.
- Everything runs on one small free server. This is a demo, not ready for a whole school.

## Run it on your computer

You need [uv](https://docs.astral.sh/uv/) and Node.js 22.22 or newer. These commands are for Linux and macOS. Run each
line in its own new terminal, starting from the main folder of the project.

```bash
cd server && uv run uvicorn app:app --reload --ws-max-size 600000         # the server
cd web && npm install && VITE_SERVER=http://localhost:8000 npm run dev    # the website
cd server && uv run pytest -n 4                                           # the server tests
```

Then open http://localhost:5173. No keys are needed: without them the AI and the calls stay off. Their names are in
`render.yaml`.

## AI, prior work and licenses

**How AI was used.** Claude (Anthropic) wrote the code, the tests, the scripts for the 3D models and the 40 cards of the
study coach, under the direction of the author, who makes the product and design decisions. For the cards it checked
every citation, but read 20 of the 40 articles only as abstracts.

**Prior work.** Everything here was written during the hackathon; the first commit is from December 22, 2026. Only the
idea of the fishing mini-game comes from an earlier personal project. No code or artwork was copied from it.

**Licenses.** All rights reserved: the code is public to be read, not reused. See [LICENSE](LICENSE). Not ours:

- Music: [Winter Blues](https://freemusicarchive.org/music/holiznacc0/winter-lofi/winter-blues/) and
  [First Snow](https://freemusicarchive.org/music/holiznacc0/winter-lofi/first-snowmp3/) by HoliznaCC0,
  [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). We lowered the volume, trimmed the end and compressed
  them.
- Room sounds: public domain recordings, with authors and links in [LICENSES.txt](web/public/suoni/LICENSES.txt).
- Fonts: Caprasimo, Zen Maru Gothic and OpenDyslexic, SIL Open Font License (texts in `web/public/font/`).
- Demo text: adapted from four English Wikipedia articles,
  [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Links and changes are on its last page.
- Photo check: two small models that look for nudity in uploaded pictures, MIT and Apache 2.0
  (`server/modelli_foto/LICENZE.txt`).
- Blocked words in nicknames: partly from the
  [LDNOOBW list](https://github.com/LDNOOBW/List-of-Dirty-Naughty-Obscene-and-Otherwise-Bad-Words),
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), changed.
- Libraries: listed in `server/pyproject.toml` and `web/package.json`.
