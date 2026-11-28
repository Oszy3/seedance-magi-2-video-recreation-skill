# Delivering a prompt in the chat

Everything the user needs goes in the chat, in their working language (`project.json` → `user_language`; the prompt itself stays in English). Long reports stay in files; the chat carries the summary. Use this order.

## 1. Status card

Run `python3 tools/estado.py <id>` and show its output (translated to the user's language). It gives: stage of the cycle, prompt version, audits done / allowed, verdict of the last audit, fidelity of the last report (supported / evaluated claims, and whether that report audited the current text or was computed before later fixes), lint errors and warnings, open questions and where the delivery notes are.

For a batch, `python3 tools/estado.py --todos` prints one table with every video; show it at the start of each batch report.

## 2. The prompt

```
<the prompt block from prompts/<id>.md — only the text to paste into Seedance 2.5 or MAGI-2>
```

- **One** fenced code block, nothing else inside it (no notes, no Spanish, no title), so the user copies it in one click.
- Below it: the file path `prompts/<id>.md` and the clip length to choose on the platform (e.g. "15 s").
- Paste the full block once per delivered version. For later edits show the changed phrases as «before → now» and paste the full block again when the new version is final or the user asks.

## 3. Title

Spanish/English (or the user's language/English) title for the post, from the prompt file's notes.

## 4. Risks and plan B

| Risk | What the prompt does | Plan B if it happens |
|---|---|---|
| e.g. the hair does not cover the face (the joke) | "the wind whips her hair up and over her whole face" | "her hair streams up and across her face for about a second" |

Take it from the "Notas de entrega" section of the prompt file. Keep plan B short: the user has limited credits, so the prompt itself should already handle the risk; plan B is the fallback text, not an invitation to regenerate.

## 5. Editor notes

What goes in the editing app instead of the generation (CapCut or similar): the original song or a licensed one, on-screen captions or "POV" text, cuts the platform cannot do, speed changes.

## 6. What the user should know

- **Not verifiable** (`NO VERIFICABLE` items): what could not be checked and why (e.g. a sound only one witness hears).
- **User orders vs observed:** what is in the prompt because the user asked for it although the original differs.
- **Generator decisions** that change the original because of a rule (e.g. a foreign sign adapted to the user's audience).
- **Not re-audited:** every change made after the last audit, in one line ("audited once; these later changes were not re-audited").
- **Extra audit offer** (only when the status card shows it): fidelity below the threshold → ask whether to run one more audit, with the recommended kind (full or delta) and that it uses more of their plan.
- **Open questions** (`PUNTOS PARA EL USUARIO`): one line each, with the options and the recommended one marked; use a selection box if the interface has one.

## Example (shortened)

> **batch1-v4-r** · version v6 — Stage: delivered after audit 1 of 1 · Last audit: APPROVED · Fidelity: 96 % (24/25 supported, computed before 2 later fixes) · Lint: 0 errors
>
> *(prompt in one code block)*
>
> `prompts/batch1-v4-r.md` · clip length: 12 s
>
> **Title:** "The Subway Wind"
>
> | Risk | Prompt | Plan B |
> |---|---|---|
> | Train leaves in the wrong direction | "races past … from the left of the frame to the right" | "the train races past behind her, blurred by its speed" |
>
> **Editor:** the original song over the whole clip. **Not re-audited:** the flag sentence and the head size at 11.75 s. **Question:** keep the subway ambience under the music? (A, recommended: music only / B: keep it)
