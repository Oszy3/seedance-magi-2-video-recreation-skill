# Video 9 del lote 2: «Concéntrate en la carretera» / "Focus on the Road"

Versión 6 (corrección del usuario: ella no se mueve ni «vuelve»; es la cámara la que gira de vuelta y la reencuadra). Versión 5 (iteración 4 del auditor: indicaciones del usuario R28; el de la gorra grita mirando atrás hacia ella con el brazo estirado atrás; asiento gris oscuro con respaldo beige). Versión 4 (iteración 3 del auditor: el finish mira a la DERECHA del encuadre, no a la izquierda; marcador plano). Versión 3 (iteración 2 del auditor: encuadre final, shorts pastel). Versión 2 (iteración 1 del auditor y del lint aplicada: plano final, shorts, quien graba y menores H4-H8). Versión 1: borrador del generador. El original dura 6.13 s con audio (la pista de video dura 6.00 s; un solo plano, sin cortes); el clip se genera a 6 s.

## Decisiones del generador (declarar al usuario)
- R10: la visera del original lleva un logotipo de marca y se describe lisa y sin logotipo (R14); el guante blanco de golf del original se omite (R10: sin guantes). Los shorts rosa ajustados del original son muy cortos: se alargan hasta justo encima de la rodilla manteniendo la silueta ajustada (R10); el top ajustado y escotado se pasa a un top corto de corte relajado con escote discreto. Zapatillas blancas, como el original.
- R14: el subtítulo «Focus on the road bro» y la calavera no se generan: van en CapCut. El carrito del original lleva un emblema pequeño: se describe sin emblema ni letras.
- R15: el choque del original (el carrito golpea el roble y los dos hombres caen al suelo) se describe suave y cómico, sin heridas ni sangre.
- R23/E5: la frase «No bro, watch out, watch out!» (2.56-4.08 s) la grita el hombre de la gorra blanca que va en el carrito (indicación del usuario, el original no permite comprobarlo; ella está de espaldas en esa franja; tono medio 239 Hz). Va en cuadro, no fuera de cuadro. Sin palabras de filtro ni marcas: no hay nada que adaptar.
- R25/E11: no hay nadie más de fondo salvo los dos hombres del carrito; reciben movimiento propio (miran hacia ella, se agarran, caen).
- R21: no hay fotograma del campo sin personas ni carrito; no se aporta imagen de entorno, el entorno va en texto.
- Edad de los hombres: no verificable y al usuario no le importa; adultos. Quién conduce el carrito y cuánto sonríen: no verificable.
- Audio (H7): el zumbido del carrito se quita; el golpe y el estrépito del choque son un supuesto (hay ruido de banda ancha en 4.1-5.0 s, compatible, pero no se distingue el sonido concreto). Golpe: el usuario pide que suene como un golpe claro de impacto (sin más detalle). Gorra blanca: el usuario confirma que el hombre más cercano a la cámara es el de la gorra blanca. Techo del carrito: claro beige-grisáceo (el usuario no sabe el tono exacto).
- Plano final (verificado a 0.0 s y 5.95 s): de cabeza a zapatillas, ella en el tercio izquierdo; pasa de ocupar ~1/3 del alto del cuadro (465 px de 1280) a ~2/3 (870 px): un acercamiento claro, no ligero. El usuario confirma que es un paso hacia delante de quien sostiene la cámara: el prompt lo describe como movimiento físico de la cámara, sin mostrar ni mencionar a quien graba (E2, R20).
- Cámara: el barrido a la derecha (~2.6-4.5 s) y el barrido de vuelta con acercamiento (~5.1-6.0 s) son medidos aproximadamente (camera.txt + fotogramas); el acercamiento final es un paso de quien graba (confirmado por el usuario).
- Riesgo del modelo: acción física encadenada (swing, bola, carrito, caída) en 6 s y dos barridos de cámara; ver plan B.

## Prompt

```
Vertical 9:16 handheld smartphone video, 6 seconds long, one continuous take, no cuts. Filmed handheld on a phone from a position near the tee box of a golf course at golden hour, with a natural hand-held wobble. Warm low late-afternoon sunlight, natural phone-camera look, slightly compressed detail.

Reference images: all reference images are for the golfer. The two men in the golf cart have no reference and are generated from the text only.

Setting: the tee box of a golf course at golden hour: short, neatly mown green grass, a round flat tee marker on the grass at the right of the frame, a light gray concrete cart path crossing behind the tee box from left to right, a wide open fairway with scattered green trees and a dark tree line under a clear blue sky, and a thick dark branch of a large oak tree hanging across the top of the frame. A very large oak with a thick dark brown trunk stands at the right of the frame beside the cart path, out of view until the camera pans. A golf ball sits on a white tee in the grass at the lower right of the frame, closer to the camera than the golfer.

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
2.5-3.5s: she follows through and turns her back to the camera, her head and torso turned toward the right of the frame; at 2.56s the man in the white cap shouts with his mouth wide open, his head turned back toward the golfer at the left of the frame, one arm stretched out behind him toward the left of the frame, palm open: "No bro, watch out, watch out!"; the cart reaches the right of the frame.
3.5-4.2s: she holds the finish with the driver across her shoulders behind her head, and as the camera moves away she slides out of the frame at the left edge by about 4.1s; the cart approaches the oak trunk at the right; from about 3.6s the man in the white cap faces forward again, his arm still stretched back until about 4.0s, then he lowers it.
4.2-5.2s: at about 4.25s the front of the cart bumps into the oak trunk; the two men lurch forward and by about 4.7s tumble out of the front of the cart onto the ground in front of the trunk with the golf bags, and by about 5.0s they lie on the ground beside the stopped, upright cart.
5.2-6.0s: the camera returns to the left; as the camera pans back it finds her again at the left edge at about 5.4s, standing in place on the tee box with the driver over her shoulder; she looks toward the right of the frame at the crash at about 5.7s and then turns her head over her shoulder to look into the camera, mildly surprised, at about 5.8s.

Camera: handheld near the tee box, a full-length shot of the golfer from head to feet, almost still with only a slight wobble until about 2.6s; from about 2.6s to about 4.5s a smooth pan to the right, about two thirds of the frame width in all, following the cart until the oak trunk fills the right side of the frame; steady with a slight tilt down from about 4.5s to about 5.0s; from about 5.1s a smooth pan back to the left while the camera itself moves one step forward toward her, ending in a full-length shot of her from head to feet, clearly closer than at the start, her whole body from head to feet filling about two thirds of the frame height (about a third at the start), with her at the left third of the frame. The camera stays near the tee box: it pans and tilts, and in the last second it moves one step forward toward her.

Audio: outdoor golf-course ambience with a light breeze. The man in the white cap, in the cart, shouts urgently: "No bro, watch out, watch out!" from 2.56s to about 4.08s; a loud, solid thud of impact as the front of the cart hits the oak trunk, followed by a short rattle of the golf bags. No music.

Natural color grading, no filter, consistent lighting.

Avoid: no text overlay, no subtitles, no watermark, no brand logos, no readable text, no scene change, no distorted hands or fingers, no extra fingers, no warping background
```

## Notas de entrega (R17)

**Título:** «Concéntrate en la carretera» / «Focus on the Road».

**Tabla de riesgos y plan B**

| Riesgo | Ajuste |
|---|---|
| El swing, el carrito y la caída se comprimen o se saltan (muchos eventos en 6 s) | reforzar los tiempos clave; **no** dividir en partes sin permiso del usuario (R5) |
| El carrito no llega al roble o no choca | *"the front of the cart bumps into the oak trunk at the right of the frame at about 4.25s"* |
| Los hombres salen despedidos de forma violenta | *"the two men slide forward off the seat and land sitting on the grass beside the cart"* |
| El barrido a la derecha sale con un corte | *"from 2.6s the camera pans smoothly to the right in one continuous motion, no cut"* |
| La bola no se ve salir del tee | *"at about 2.3s the club meets the ball and the ball flies away from the tee toward the right of the frame"* |
| Ella no gira la cabeza al final | *"at about 5.8s she turns her head over her shoulder and looks into the camera"* |
| Aparece una marca en la visera o en el carrito | *"a plain white visor"*, *"a plain golf cart"* |
| Los shorts salen demasiado cortos | *"fitted light pastel-pink bike shorts that end at the knee"* |

**CapCut:** texto *«Focus on the road bro 💀»* (subtítulo estático en una franja gris sobre la imagen, a media altura), música a elección.
