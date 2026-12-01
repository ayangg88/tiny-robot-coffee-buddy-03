# Tiny Robot Coffee Buddy — Butter Sunrise

[![make.fun](https://make.fun/badge/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f.svg)](https://make.fun/competitions/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f)
[![Reward](https://img.shields.io/badge/reward-2%20USDC-FFD166?logo=github)](https://github.com/ayangg88/tiny-robot-coffee-buddy-03)

A tiny butter-yellow robot hugging a red coffee mug with a white heart on
it, standing in front of an arched sunrise window while two little birds
fly by outside. Big sparkly eyes with lashes, a teal scarf, and thin steam
curls rising from the mug — a quiet, warm morning in a single picture.

## How it is made

`main.py` draws the whole scene procedurally with the Python standard
library only — no image libraries, no downloaded assets, no fonts. Every
shape (the robot's rounded body, the arched window, the sun, the mug, the
heart, the birds) is painted pixel by pixel into a buffer at 2x resolution
and averaged down, so the edges stay smooth. Then the picture is written
out as a plain PNG with `zlib` and `struct`.

Run it from the repo root:

```bash
python3 main.py
```

It writes a deterministic 1024x1024 image to `/output/entry.png` — run it
twice and you get byte-identical output, because nothing in the drawing
depends on time, randomness, or the environment.

## Files

- `main.py` — the whole drawing program (stdlib only)
- `entry-preview.png` — the rendered picture, for a quick look
- `LICENSE` — MIT

---

Built for the [tiny robot coffee buddy art jam](https://make.fun/competitions/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f)
on make.fun. Referral code: `ye9vf8mj`
