# Besidely

Study side by side. Besidely turns studying into something you do with friends: pick a study mode like you
would pick a game mode, meet in a 3D room as your avatar, share a whiteboard, keep your streak alive and earn
coins for cosmetics.

Built for [Cosmo Hacks 2026](https://cosmohacks.devpost.com/) (theme: Tech for Student & Community Life),
Middle/High School division. Work in progress.

## Run it locally

```bash
# server
cd server && uv run uvicorn app:app --reload --ws-max-size 600000

# tests (in server/)
uv run pytest -n 4

# website, in another terminal
cd web && npm install && npm run dev
```

## How AI was used

The code is written with Claude (Anthropic) under the direction of the author, who makes the product and design
decisions, tests the app and reviews the work.

## Prior work

Everything in this repository was written during the hackathon. The idea of the fishing mini-game comes from an
earlier personal project; no code or artwork was copied from it.

## License

All rights reserved: the code is public to be read, not reused. See [LICENSE](LICENSE).
