# Optional: a status panel in Claude Desktop

**Not needed.** By default everything is delivered in the chat (`delivery-format.md`) and `tools/estado.py` prints the status. Offer the panel only if the user asks for a visual dashboard, or once, briefly, after their first few deliveries ("If you'd like, I can build a side panel in Claude Desktop with every video's status and a Copy button"). Do not build it without their yes.

The original project used a panel built as a **Claude Desktop mod** (a plugin with hooks that draws a pane beside the chat). A reference implementation is included in `assets/optional-panel/seedance-panel/`. Its labels are in Spanish and it relies on the Desktop mod API, which may change between app versions, so treat it as a starting point, not a finished product.

## What the panel shows

- **Summary tab:** batch progress (videos prepared, drafted, audited, delivered), what is waiting for the user, usage of the session.
- **Videos tab:** a search box and one card per video: title, stage of the audit cycle with a progress bar, fidelity bar of the last report (red at 0 %, green at 100 %, striped part = fixed but not re-audited), lint errors/warnings, buttons to **Copy** the prompt, **Request a change**, **See what changed** since the last copy, open the **delivery notes**, open the **original video**, and record how the generated video came out.
- **Pending tab:** open questions for the user with their options and the recommended one; a click records the answer (`tools/pendientes.py resolver`).
- A mini-status per video when the user asks for a change: "Request received" → "Modifying…" → "Ready · not copied" → "Copied (vN)".

## Data it reads (already in `scripts/tools/`)

| Tool | Gives |
|---|---|
| `panel_estado.py [--lote N]` | JSON `{"lote", "lotes", "cola", "videos": [...]}`; per video: id, title, stage (`progreso`), fidelity (`fidelidad`), lint summary, version, sha, delivery flag, original path, last result |
| `panel_estado.py --prompt <id>` | the prompt block (fetched separately; ~13 KB per video) |
| `panel_estado.py --entrega <id>` | the delivery notes |
| `panel_estado.py --copiado <id>` / `--cambios <id>` | marks what the user copied / phrases that changed since then |
| `pendientes.py listar|resolver` | open questions and answers |
| `resultados.py` | links generated videos to their prompt and stores the user's verdict |

Video ids must follow the pattern `loteN-vM-r` (e.g. `lote1-v3-r`) for `panel_estado.py`; `estado.py` accepts any id.

## How to build it

1. **Ask the user** to confirm they use the Claude Desktop app (mods do not run in the CLI or on claude.ai) and that they want it.
2. In Claude Desktop, use the built-in **plugin-authoring** skill ("make a mod… a panel or pane that stays beside the chat"). Give it: the feature list above, the data table above, and the reference implementation in `assets/optional-panel/seedance-panel/` (`hooks/register.tsx` = data loading, buttons, tool; `hooks/diseno.ts` = drawing; `types/index.d.ts` = data types).
3. Copy the mod into the project, e.g. `<project>/mods/seedance-panel/`, and register the folder as a local marketplace in `<project>/.claude/settings.json`:

   ```json
   {
     "enabledPlugins": {"seedance-panel@seedance-mods": true},
     "extraKnownMarketplaces": {"seedance-mods": {"source": {"source": "directory", "path": "<absolute path of the project>"}}}
   }
   ```

   and add the marketplace manifest `<project>/.claude-plugin/marketplace.json` (template: `assets/optional-panel/marketplace.example.json`).
4. Test it without restarting with `claude plugin test`, then reload the app.
5. Translate the labels to the user's language if they want (they are plain strings in `register.tsx` and `diseno.ts`).

The reference panel also registers a tool, `marcar_edicion`, that Claude calls when the user asks for a change so the card shows "Request received". If the panel is installed, call it at the start of every prompt change; without the panel, ignore it.

## Design preferences from the original project (adjustable)

- **Show options before applying a design:** a mock-up with 2-3 variants, viewed with the app in light and dark mode; the user picks.
- **No passive animation:** nothing moves at rest; only a short flash in response to a click.
- **Style:** sober "liquid glass": almost transparent, neutral tint, one dot of color per state; bars from red (0 %) to green (100 %).
- **Theme:** read from the Claude app's own setting, not from the operating system.
- **Size:** keep the drawing small (page the video cards, about 10 per page): very large panels stop rendering.

## Security

The panel only runs local commands from the project (`python3 tools/…`) and reads files inside the project folder. It does not need network access, keys or accounts. Review any change the mod-authoring step proposes before enabling it, as with any plugin.
