# Video engines: Seedance 2.5 and MAGI-2

The skill writes **one English prompt per video** that works in both engines. The method is the same (observe, measure, write what is seen, lint, audit); only a few platform details change. Set the engine at setup in `project.json` → `video.engine` (`"seedance-2.5"` or `"magi-2"`) and ask the user which platform they generate on.

| | Seedance 2.5 | MAGI-2 |
|---|---|---|
| Maker | ByteDance | Sand.ai (open weights, Apache 2.0) |
| Where to run it | Higgsfield, Dreamina, CapCut, BytePlus and other hosts | Sand.ai, the open weights (Hugging Face `sand-ai/MAGI-2-preview`, GitHub `SandAI-org/MAGI-2-preview`), ComfyUI and third-party APIs |
| Input | text + several reference images (on Higgsfield also a saved character `@name`) | text, or text + one still image (image-to-video) |
| Audio | generated with the video (voices, sound) | generated with the video in the same pass |
| Clip length | up to 30 s on most platforms (default `max_clip_seconds` 30) | the preview makes fixed **10 s** clips (default `max_clip_seconds` 10); a host may differ |
| Prompt style | long, structured, literal | long structured captions; the skill's format already fits |

## What changes with MAGI-2

- **Clip length.** Leave `video.max_clip_seconds` out of `project.json` (engine default 10 s) or set what your host allows. Longer originals are trimmed, never split (R5/R34); a 10 s limit trims more often, so tell the user what was removed.
- **Identity.** There is no saved character or `@Image N` syntax. Use a clear still of the model as the start image (her framing, outfit and pose as close as possible to the original's first frame), leave `character_handle` empty in `model.json` and write in `reference_images` what that image is (e.g. "start image: the model, full body, in the opening outfit"). Drop the `@…` reference sentences of R105/R113d; keep R113b (clothes come from the prompt).
- **Other women and extras** must still be described in text (E52): the start image only fixes the model.
- **Audio, dialogue and timing** follow the same rules (literal quoted lines, who says what, timeline windows).
- **Filters.** Each host has its own moderation. The usage policy applies the same way: never reword content to get past a filter.

## What stays the same

Everything else: evidence, measurements, scene sheet, blind reader, audit, delivery card, risk table with plan B, the rules in `reglas-vigentes.md`. Most rules were learned on Seedance generations ("Seedance exaggerates expressions", "reads a bare *her left* reversed"); read "Seedance" in them as **the video engine**. When a MAGI-2 generation shows a behavior the rules do not cover, record it as a new rule or lesson like any other.

Details of hosted MAGI-2 services (length, price, reference options) change quickly: check your platform's page and adjust `project.json`.
