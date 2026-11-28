# The lead model

In every video the user's model (a character defined by reference images) replaces the original lead and performs the main actions; everything else stays exactly as in the original. Identity (face, hair, body) comes from the **reference images** uploaded to the video platform (with MAGI-2: the start image), not from the text. The prompt only fixes what the images cannot guarantee.

## What to ask the user first

1. The model's name (used in the prompt and in lines where the original names the lead).
2. The apparent age, always written the same way: "a young woman of about {EDAD}".
3. How the platform refers to the character or images (on Higgsfield: a saved character `@name` and `@Image N` references; other platforms use other syntax — ask; MAGI-2 takes one start image and no `@` references, see `engines.md`).
4. Her hair color in the references (never written in the prompt; used so other women in the scene get different colors).
5. Whether they want a fixed body sentence or a fixed nails/rings sentence.
6. The target audience (country/culture): foreign elements are adapted to a local equivalent even if not asked.

Save it in `model.json` (template: `assets/project-template/model.example.json`). The lint reads the body sentence, the nails sentence and the age from it; an empty field turns that check off.

## How it goes in the prompt

- **Model paragraph:** "{MODELO}: the woman from the reference images, a young woman of about {EDAD}" (an adult who consented to her likeness being used, R148) + body sentence (if any; non-sexual, dropped if the platform objects, R9) + nails (if any) + the clothes of this video. Never hair color or length, never facial features: they come from the references. Only how the hair is worn (loose, ponytail, bun).
- **References line:** if the platform has a saved character, add at the end of `Reference images:` the literal sentence of R113d ("Use @{modelo} as the exact character: her face and body proportions must stay identical to this character…") and say clothing and footwear come from the prompt, not from the character (R113b: otherwise Seedance copies the clothes of the references).
- **Clothes:** the original's, adapted to an adult woman when the original role is a man, a child or a foreign uniform. With "exactly as the original" garment details are kept and described neutrally as garments (a V neckline is written as a V neckline, E64), never sexualized (R148). If the platform flags a video, the user is told and offered a less revealing outfit, a different pose, or leaving the video out; the content is never reworded to slip past the filter.
- **Scale:** if the original lead is a child or of a different height, heights and distances are adjusted to an adult model.
- **Other people:** their own look, clearly different from the model; other women with hair colors different from hers and from each other (R138).
- **Expression:** warm, never serious or deadpan; laughs and surprise one notch below the original (R38/R51); the model does not look at the lens unless the original or the user asks.

## Placeholders in the rules

`reglas-vigentes.md` and `reglas-compactas.md` use `{MODELO}`, `@{modelo}`, `{EDAD}`, `{FORMULA_CORPORAL}`, `{UÑAS}` and `{PELO_MODELO}` where the original project had the data of a specific model. Replace them with the values in `model.json` when writing. Rules about wardrobe for specific roles (teacher, librarian…) were the original user's taste: ask before applying them.
