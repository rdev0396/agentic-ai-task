# Take-home assignment: Catalog to Reels Autopilot

**Role:** Agentic AI Engineer, Grapes Worldwide
**Time:** plan for about one working day (8–10 hours). You have **48 hours** from when you receive this.
**Cost:** $0. Use only free tiers and free credits, with your own accounts. You should not spend any money.
**Tools:** AI coding tools are allowed.
**After you submit:** a 45-minute call where you demo it, walk us through the code and make one small change live.

The code stays yours; we won't use it.

---

## The product

A small web app that turns a store's catalog into short vertical video reels (9:16, 10–15 seconds each).

You point it at a catalog. It picks the products worth promoting and plans a reel for each. It spends a small, scarce free video-model budget only where motion matters, and checks every clip for a changed product. It ends with a review queue of finished reels.

### What it does, step by step

1. **Import:** load a catalog from Shopify's public demo store ([mock.shop](https://mock.shop)) or a CSV we send. It has titles, prices, photos and tags.
2. **Planner agent:** pick 5 products worth promoting, with a one-line reason for each (price, newness, photo quality…).
3. **Director agent:** write a 3-shot plan per reel (hook, hero motion shot, call to action), with on-screen text and a short voice-over line.
4. **Budget agent:** free video credits are scarce. Decide which shots get a real image-to-video clip and which get cheap motion (pan, zoom or parallax from the still). Show the reason for each choice.
5. **Make:** turn the **real product photo** into video, then add the voice-over, word-timed captions and a music bed, and assemble it with ffmpeg.
6. **Critic agent:** compare the frames with the real photo. If the product changed (shape, colour, logo or text), redo it once with a new seed or cheap motion. If it's still wrong, mark it "needs a person".
7. **Review queue:** approve or reject each reel. A comment on one shot redoes only that shot.
8. **Live dashboard:** show progress per product and the free quota left per provider. It must survive a page refresh.

---

## What it must do

### Product
- A web app: import a catalog, see the 5 picks with reasons, the plan for each reel, the review queue, and a player with download.
- At least **5 finished reels**. At least **2** must use a real image-to-video clip of the actual product.
- The budget agent's choices are visible, for example "shot X got video because…; shot Y got cheap motion because…".
- Live dashboard: progress per product and quota left per provider. It survives a refresh.
- Commenting on one shot redoes only that shot.

### Engineering rules: prove each with a test or a script
1. **Two brands** (log in as either) never see each other's catalog, reels or files. The brand comes from the login, never from the request.
2. **Re-submitting the same batch** (or a double-click) creates no duplicate jobs or AI calls.
3. **Hard budget:** video seconds and credits never go over the limit, even with 5 products running at the same time.
4. **Crash mid-batch, then restart:** it resumes, and finished clips are not made again.
5. **Provider failure or 429:** back off and retry with a cap, then fall back to cheap motion or "needs a person". Never a silent pass.
6. **Critic catches drift:** show one case where the critic caught a changed product.
7. **Every AI call is logged** with model, units, time and cost. No keys in git (`.env.example` only).

---

## Free stack (suggestions)

Use your own accounts, and check each current free limit yourself, since free offers change often.

| Job | Free options | Note |
|---|---|---|
| Image-to-video | Any video model with free signup credits or a free tier (e.g. Runway signup credits, Google AI Studio video if your account has it), or an open model such as LTX-Video or Wan on free Hugging Face Spaces / free inference credits | Free video credits are small and change often, which is the point: the budget agent must work within them. Open models on free GPU Spaces count. |
| Agents (text + vision) | Gemini API (Flash) free tier · Groq free tier · OpenRouter free models | Groq returns a 429 at the limit, never a charge. |
| Stills, backgrounds | Cloudflare Workers AI (`flux-1-schnell`) | 10,000 neurons a day free. |
| Voice | ElevenLabs free plan · Kokoro / Piper (open source) | ElevenLabs free plan: 10k credits a month, non-commercial. |
| Captions | Groq Whisper free tier | Word timings for burned-in captions. |
| Catalog | mock.shop or our CSV | No key needed for mock.shop. |
| Assembly, storage | ffmpeg · SQLite/Postgres · Cloudflare D1/R2 free | Running locally is fine. |

---

## How we score it (pass = 70+)

| Area | What great looks like | Weight |
|---|---|---|
| Agent design | Separate agents with small jobs and typed outputs; the budget agent makes sensible, explained trade-offs | 25% |
| Product accuracy | The real product is kept in motion clips; the critic actually catches drift; it falls back instead of shipping a bad clip | 20% |
| Reliability proofs | Brand separation, no duplicates, hard budget under concurrency, resume, 429 / provider fallback, all tested | 25% |
| Working product | 5 reels that look like real social ads; the review queue and redo-one-shot work | 20% |
| Code and README | One-command setup, a diagram, an honest "what I'd do next" | 10% |

---

## Send back

- A git repo link with a README: one-command setup, an architecture diagram, how the agents talk to each other, and what you'd do next.
- The 5 finished reels (at least 2 with a real image-to-video clip).
- Test output for rules 1–5, and the critic example (rule 6).
- A 3–5 minute screen recording of a full batch.

Good luck, and we look forward to seeing it!

Amrit, Grapes Worldwide
