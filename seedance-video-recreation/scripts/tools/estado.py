#!/usr/bin/env python3
"""Status card of one or more videos, in Markdown, to show in the chat (replaces the optional status panel).

Usage:  python3 tools/estado.py <id> [<id> ...]     one card per video
        python3 tools/estado.py --todos              one summary table with every prompt in prompts/

Per video: stage of the cycle, prompt version, audits done / allowed, verdict of the last audit, fidelity of the last
report (supported / evaluated claims, and whether that report audited the CURRENT text), lint errors and warnings,
questions for the user still open, whether the delivery notes exist, and — when the last audit's fidelity is below
audit.offer_extra_below (project.json, default 80 %) — the suggestion to offer ONE more audit. Read-only except the lint cache.
"""
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ciclo as C  # noqa: E402
import panel_estado as PS  # noqa: E402


def _veredicto(pid):
    informes = glob.glob(C.ev(pid, "auditor", "informe-[0-9]*.md"))
    if not informes:
        return ""
    ultimo = max(informes, key=lambda p: int(re.search(r"informe-(\d+)\.md$", p)[1]))
    m = re.search(r"VEREDICTO[^:\n]*:\s*([A-ZÁÉÍÓÚ_ ]+)", C.read(ultimo))
    return (m[1].strip() if m else "?").replace("APROBADO", "APPROVED").replace("RECHAZADO", "REJECTED")


def _pendientes(pid):
    try:
        import pendientes as PE
        return [e for e in PE.cargar() if e.get("video") == pid and e.get("estado") == "abierto"]
    except Exception:  # noqa: BLE001
        return []


def datos(pid):
    try:
        block = C.block_of(pid)
    except Exception:  # noqa: BLE001
        block = ""
    cur = C.sha(block) if block else ""
    entregado = os.path.exists(C.ev(pid, "entrega.md"))
    et = PS.etapa(pid, None, entregado)
    fid = PS.fidelidad(pid, cur)
    lint = PS.lintear(pid) if block else {}
    vs = sorted(int(m[1]) for p in glob.glob(C.ev(pid, "versiones", "v*.sha")) if (m := re.search(r"v(\d+)\.sha$", p)))
    return {"id": pid, "etapa": et, "fid": fid, "lint": lint or {}, "version": vs[-1] if vs else 0,
            "veredicto": _veredicto(pid), "pendientes": _pendientes(pid), "entrega": entregado}


_ETAPA_EN = [("Sellado en la auditoría", "Sealed at audit"), ("Entregado tras la auditoría", "Delivered after audit"),
             ("Entregado sin auditoría", "Delivered without audit"), ("Borrador (sin auditar)", "Draft (not audited)"),
             ("Preparando", "Preparing"), ("Auditoría", "Audit"), (" de ", " of "), ("fase A (ciega)", "phase A (blind)"),
             ("fase B (con el prompt)", "phase B (with the prompt)"), ("informe listo", "report ready"), ("consolidada", "consolidated")]


def _etapa_txt(et):
    t = et.get("etapa", "?")
    for es, en in _ETAPA_EN:
        t = t.replace(es, en)
    return t


def _fid_txt(f):
    if not f or f.get("pct") is None:
        return "— (not audited yet)"
    txt = f"{f['pct']} % ({f['respaldadas']}/{f['evaluadas']} supported"
    if f.get("no_auditadas"):
        txt += f", {f['no_auditadas']} not audited"
    txt += ")"
    return txt + (" · audited this exact text" if f.get("auditada") else " · computed before the later fixes (not re-audited)")


def _lint_txt(d):
    if not d:
        return "—"
    e, w = d.get("errores", d.get("errors", 0)), d.get("avisos", d.get("warnings", 0))
    return f"{e} errors, {w} warnings"


def oferta(pid, d):
    """Suggestion to offer ONE more audit when the last audit's fidelity is below audit.offer_extra_below (project.json).
    Returns "" when there is nothing to offer. The extra audit always needs the user's yes (it uses more of their plan)."""
    import config as CFG
    f, et = d["fid"], d["etapa"]
    if not f or f.get("pct") is None:
        return ""
    umbral = int(CFG.audit("offer_extra_below"))
    if f["pct"] >= umbral:
        return ""
    n, mx = et.get("iter", 0), et.get("max", C.MAX_ITER)
    modo = "COMPLETA" if f["pct"] < 60 else "DELTA"
    forzar = "CICLO_FORZAR=1 " if n >= mx else ""
    cmd = f"{forzar}CICLO_MODO={modo} python3 tools/ciclo.py brief {pid} {n + 1}"
    return (f"Fidelity {f['pct']} % is below {umbral} %: offer the user ONE more audit "
            f"({'a full audit' if modo == 'COMPLETA' else 'a delta check of what was fixed'}, recommended) after applying the fixes. "
            f"Ask first. If yes: `{cmd}`")


def tarjeta(pid):
    d = datos(pid)
    et = d["etapa"]
    lines = [f"**{pid}** · version v{d['version']}",
             f"- Stage: {_etapa_txt(et)} (audits {et.get('iter', 0)} of {et.get('max', C.MAX_ITER)})",
             f"- Last audit: {d['veredicto'] or '—'}",
             f"- Fidelity: {_fid_txt(d['fid'])}",
             f"- Lint: {_lint_txt(d['lint'])}",
             f"- Delivery notes: {'evidencia/' + pid + '/entrega.md' if d['entrega'] else 'not written yet'}"]
    extra = oferta(pid, d)
    if extra:
        lines.append(f"- Extra audit: {extra}")
    if d["pendientes"]:
        lines.append("- Questions for you:")
        lines += [f"  - {e.get('id', '')}: {e.get('pregunta', e.get('texto', ''))}" for e in d["pendientes"]]
    return "\n".join(lines)


def tabla(pids):
    out = ["| Video | Version | Stage | Last audit | Fidelity | Lint | Open questions | Extra audit? |", "|---|---|---|---|---|---|---|---|"]
    for pid in pids:
        d = datos(pid)
        f = d["fid"]
        fid = "—" if not f or f.get("pct") is None else f"{f['pct']} %" + ("" if f.get("auditada") else "*")
        out.append(f"| {pid} | v{d['version']} | {_etapa_txt(d['etapa'])} | {d['veredicto'] or '—'} | {fid} | "
                   f"{_lint_txt(d['lint'])} | {len(d['pendientes'])} | {'offer' if oferta(pid, d) else '—'} |")
    out.append("\n\\* computed before later fixes that were not re-audited.")
    return "\n".join(out)


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    if argv[0] == "--todos":
        pids = sorted(os.path.splitext(os.path.basename(p))[0] for p in glob.glob(C.P("prompts", "*.md")))
        print(tabla(pids))
        return 0
    print("\n\n".join(tarjeta(p) for p in argv))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
