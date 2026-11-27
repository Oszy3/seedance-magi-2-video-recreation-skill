# Example video: "Focus on the Road"

Format example only (an approved prompt from the original project, kept to show the structure). Version 6: the camera, not the golfer, turns back and reframes her at the end. The original lasts 6.13 s with audio (one continuous shot, no cuts); the clip is generated at 6 s.

## Decisiones del generador (generator decisions — tell the user)
- R10: the original visor has a brand logo and is described plain (R14); the original's white golf glove is left out. The original's very short pink shorts are lengthened to just above the knee, keeping the fitted look; the top becomes a relaxed cropped tank top with a modest neckline. White sneakers, as in the original.
- R14: the caption "Focus on the road bro" and the skull emoji are not generated: they go in the editor. The cart's small emblem is described without emblem or letters.
- R15: the crash (the cart hits the oak and both men fall to the ground) is described as soft and comic, with no injuries.
- R23/E5: the line "No bro, watch out, watch out!" (2.56-4.08 s) is shouted by the man in the white cap in the cart (user's indication; she has her back to the camera in that stretch). On screen, not off screen.
- R25/E11: nobody else in the background apart from the two men in the cart; they get their own movement (look at her, hold on, fall).
- Men's age: not verifiable; adults. Who drives and how much they smile: not verifiable.
- Audio: the cart's hum is removed; the thud and rattle of the crash are an assumption (broadband noise at 4.1-5.0 s is compatible). The user asked for a clear impact thud.
- Final framing (checked at 0.0 s and 5.95 s): head to sneakers, her in the left third; she goes from about 1/3 of the frame height to about 2/3: a clear push-in. The user confirmed it is a step forward by whoever holds the phone: described as a physical camera move, without showing the person filming (E2, R20).
- Camera: the pan right (~2.6-4.5 s) and the pan back with push-in (~5.1-6.0 s) are measured approximately (camera.txt + frames).
- Model risk: a chain of physical actions (swing, ball, cart, fall) in 6 s and two camera pans; see plan B.

## Prompt

```
Vertical 9:16 handheld smartphone video, 6 seconds long, one continuous take, no cuts. Filmed handheld on a phone from a position near the tee box of a golf course in the late afternoon, with a natural hand-held wobble. Ordinary low late-afternoon sunlight, natural phone-camera look, slightly compressed detail.

Reference images: all reference images are for the golfer. The two men in the golf cart have no reference and are generated from the text only.

Setting: the tee box of a golf course in the late afternoon: short, neatly mown green grass, a round flat tee marker on the grass at the right of the frame, a light gray concrete cart path crossing behind the tee box from left to right, a wide open fairway with scattered green trees and a dark tree line under a clear blue sky, and a thick dark branch of an oak tree hanging across the top of the frame. An oak with a thick dark brown trunk as wide as the cart stands at the right of the frame beside the cart path, out of view until the camera pans. A golf ball sits on a white tee in the grass at the lower right of the frame, closer to the camera than the golfer.

Golfer: the woman from the reference images, a young woman of about {EDAD}. {FORMULA_CORPORAL} She wears a plain white sun visor with no logo, a white cropped tank top with thin straps, a relaxed fit and a modest scoop neckline, fitted light pastel-pink bike shorts that end just above the knee, and plain white sneakers. She holds a black golf driver. {UÑAS}.

Golf cart: a beige-gray electric golf cart with a light beige-gray roof and a dark gray bench seat with a light beige backrest, with no emblem and no letters, and white-and-black golf bags strapped on the back rack. Two adult men sit side by side on the seat, both in white short-sleeved polo shirts and light gray shorts; the man nearer the camera wears a white cap.

Critical blocking:
Order: the golfer stands at the center of the frame facing the camera, sets up over the ball and swings the driver, hitting the ball off the tee; she ends the swing with her back to the camera, her head and torso turned toward the right of the frame. Behind her the golf cart rolls along the cart path from left to right with the two men looking toward her; it runs into the oak trunk at the right of the frame and the two men tumble out forward onto the ground beside the cart, the golf bags tipping with them; the cart stands upright and still. The golfer herself stays in place on the tee box with the driver over her shoulder; the camera pans back to her and finds her at the left of the frame, and she looks toward the crash.
Gaze: the golfer looks down at the ball from the first frame until the swing, then looks toward the right of the frame in her finish, in the direction the cart is traveling; at the end she looks toward the right of the frame, toward the cart, then turns her head to look over her shoulder into the camera. The two men look toward the golfer as the cart passes behind her.
Expression: the golfer is calm and focused, her face partly shaded by the visor; at the end she is mildly surprised, her eyebrows slightly raised, her eyes open and her lips slightly parted.
Tone: comedic and sudden.

Timeline:
0.0-0.8s: in the very first frame, a full-length shot of her from head to feet at the center of the frame, facing the camera with both hands low on the driver, its head resting on the grass behind the ball; at about 0.5s the front of the golf cart comes in at the left edge of the frame on the cart path behind her, the two men sitting on the seat; she begins to draw the club back toward the left of the frame.
0.8-1.8s: she takes the backswing, the driver rising to the top of the swing above her head at about 1.5s, her torso turned; the golf cart rolls to the right along the path behind her, the two men looking toward her.
1.8-2.5s: the downswing; at about 2.3s she hits the ball off the tee, her hair swinging with the movement; the cart passes behind her.
2.5-3.5s: she follows through and turns her back to the camera, her head and torso turned toward the right of the frame; at 2.56s the man in the white cap shouts urgently, his head turned back toward the golfer at the left of the frame, one arm stretched out behind him toward the left of the frame, palm open: "No bro, watch out, watch out!"; the cart reaches the right of the frame.
3.5-4.2s: she holds the finish with the driver across her shoulders behind her head, and as the camera moves away she slides out of the frame at the left edge by about 4.1s; the cart approaches the oak trunk at the right; from about 3.6s the man in the white cap faces forward again, his arm still stretched back until about 4.0s, then he lowers it.
4.2-5.2s: at about 4.25s the front of the cart bumps into the oak trunk; the two men lurch forward and by about 4.7s tumble out of the front of the cart onto the ground in front of the trunk with the golf bags, and by about 5.0s they lie on the ground beside the stopped, upright cart.
5.2-6.0s: the camera returns to the left; as the camera pans back it finds her again at the left edge at about 5.4s, standing in place on the tee box with the driver over her shoulder; she looks toward the right of the frame at the crash at about 5.7s and then turns her head over her shoulder to look into the camera, mildly surprised, at about 5.8s.

Camera: handheld near the tee box, a full-length shot of the golfer from head to feet, almost still with only a slight wobble until about 2.6s; from about 2.6s to about 4.5s a smooth pan to the right, about two thirds of the frame width in all, following the cart until the oak trunk fills the right side of the frame; steady with a slight tilt down from about 4.5s to about 5.0s; from about 5.1s a smooth pan back to the left while the camera itself moves one step forward toward her, ending in a full-length shot of her from head to feet, clearly closer than at the start, her whole body from head to feet filling about two thirds of the frame height (about a third at the start), with her at the left third of the frame. The camera stays near the tee box: it pans and tilts, and in the last second it moves one step forward toward her.

Audio: outdoor golf-course ambience with a light breeze. The man in the white cap, in the cart, shouts urgently: "No bro, watch out, watch out!" from 2.56s to about 4.08s; a loud, solid thud of impact as the front of the cart hits the oak trunk, followed by a short rattle of the golf bags. No music.

Natural color grading, no filter, consistent lighting.

Avoid: no text overlay, no subtitles, no watermark, no brand logos, no readable text, no scene change, no distorted hands or fingers, no extra fingers, no warping background
```

## Notas de entrega (delivery notes, R17)

**Title:** "Focus on the Road".

**Risks and plan B**

| Risk | Fix |
|---|---|
| The swing, the cart and the fall get compressed or skipped (many events in 6 s) | reinforce the key times; do **not** split into parts without the user's permission (R5) |
| The cart does not reach the oak or does not crash | *"the front of the cart bumps into the oak trunk at the right of the frame at about 4.25s"* |
| The men are thrown out violently | *"the two men slide forward off the seat and land sitting on the grass beside the cart"* |
| The pan to the right comes out as a cut | *"from 2.6s the camera pans smoothly to the right in one continuous motion, no cut"* |
| The ball is not seen leaving the tee | *"at about 2.3s the club meets the ball and the ball flies away from the tee toward the right of the frame"* |
| She does not turn her head at the end | *"at about 5.8s she turns her head over her shoulder and looks into the camera"* |
| A brand appears on the visor or the cart | *"a plain white visor"*, *"a plain golf cart"* |
| The shorts come out too short | *"fitted light pastel-pink bike shorts that end at the knee"* |

**Editor (CapCut or similar):** the caption "Focus on the road bro 💀" (static caption on a gray band, mid-height); music of your choice.
