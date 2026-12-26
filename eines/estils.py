#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Comprova els estils i genera la galeria.

    python eines/estils.py comprova [id…]     mira els estils (tots, si no se'n diu cap)
    python eines/estils.py galeria            escriu README.md (la galeria) i catalog.json

Amb RENDER_STUDIO=<carpeta amb el codi de Render Studio>, comprova a més que el programa entén tots els ajustaments.
Només llegeix dades: no executa mai res del que porta un estil. Python 3.11 o posterior i Pillow.
"""
from __future__ import annotations

import hashlib
import html
import io
import json
import os
import re
import sys
import tomllib
import zipfile
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
ESTILS = ROOT / "estils"
MAX_FITXER = 10 * 1024 * 1024
MAX_OBERT = 60 * 1024 * 1024
MAX_IMATGE = 3 * 1024 * 1024
IMATGES = (".png", ".jpg", ".jpeg", ".webp", ".hdr", ".exr")
OBLIGATORIS = ("nom", "autor", "descripcio", "render_studio")
CATEGORIES = {"dibuix": "Dibuix i art · Dibujo y arte · Drawing and art", "fotografia": "Fotografia · Fotografía · Photography"}
INICI, FINAL = "<!-- galeria: inici -->", "<!-- galeria: final -->"
CAMI = re.compile(r"^(?:[A-Za-z]:[\\/]|[\\/]|~|file:)|\\|(?:^|/)\.\.(?:/|$)")


def _te_gps(dades: bytes) -> bool:
    from PIL import Image
    try:
        with Image.open(io.BytesIO(dades)) as im:
            return bool(im.getexif().get_ifd(0x8825))
    except Exception:  # noqa: BLE001 - un .hdr o un .exr, que Pillow no llegeix
        return False


def _textos(valor, on=""):
    if isinstance(valor, dict):
        for k, v in valor.items():
            yield from _textos(v, f"{on}.{k}".strip("."))
    elif isinstance(valor, list):
        for v in valor:
            yield from _textos(v, on)
    elif isinstance(valor, str):
        yield on, valor


def comprova_predefinit(cami: Path) -> list[str]:
    """Què hi ha de mal al fitxer .rspreset; una llista buida si està bé."""
    if cami.stat().st_size > MAX_FITXER:
        return [f"pesa més de {MAX_FITXER // 1024 // 1024} MB"]
    try:
        with zipfile.ZipFile(cami) as z:
            membres = z.infolist()
            if sum(m.file_size for m in membres) > MAX_OBERT:
                return ["un cop obert ocupa massa"]
            noms = [m.filename for m in membres]
            errors = []
            if len(set(noms)) != len(noms):
                errors.append("hi ha fitxers repetits a dins")
            for nom in noms:
                if nom in ("preset.json", "thumb.png"):
                    continue
                if not re.fullmatch(r"assets/[^/\\]+", nom) or not nom.lower().endswith(IMATGES):
                    errors.append(f"hi ha un fitxer que no toca: {nom!r}")
            if errors:
                return errors
            if "preset.json" not in noms:
                return ["no és un predefinit de Render Studio (no hi ha preset.json)"]
            dades = json.loads(z.read("preset.json").decode("utf-8"))
            if any(_te_gps(z.read(n)) for n in noms if n != "preset.json"):
                errors.append("una imatge de dins porta les coordenades del lloc on es va fer")
    except (OSError, ValueError, zipfile.BadZipFile, RuntimeError, NotImplementedError):
        return ["el fitxer no es pot obrir"]
    if not isinstance(dades, dict) or dades.get("render_studio_preset") != 2 or not isinstance(dades.get("settings"), dict):
        return errors + ["no és un predefinit de Render Studio 0.39 o posterior"]
    ajustaments, usats = dades["settings"], set()
    for clau, bloc, camp in (("hdri", ajustaments.get("hdri"), "path"), ("backdrop", ajustaments.get("backdrop"), "path"),
                             ("textura", ajustaments.get("fine"), "finish.texture_path")):
        cami_imatge = bloc.get(camp) if isinstance(bloc, dict) else None
        if not cami_imatge:
            continue
        if cami_imatge not in noms:
            errors.append(f"la imatge de «{clau}» no és dins del fitxer")
        usats.add(cami_imatge)
    for on, text in _textos(dades):
        if text not in usats and on != "name" and CAMI.search(text):
            errors.append(f"hi ha un camí de l'ordinador a «{on}»")
    for nom in noms:
        if nom.startswith("assets/") and nom not in usats:
            errors.append(f"hi ha una imatge que l'estil no fa servir: {nom!r}")
    for on, nom_material in (("style.material", (ajustaments.get("style") or {}).get("material")),
                             ("ground_material", (ajustaments.get("ground_material") or {}).get("name"))):
        if nom_material:
            errors.append(f"fa servir un material del model ({on}), que no viatja amb l'estil: tria un color")
    return errors + _amb_render_studio(ajustaments)


def _amb_render_studio(ajustaments: dict) -> list[str]:
    codi = os.environ.get("RENDER_STUDIO")
    if not codi:
        return []
    if codi not in sys.path:
        sys.path.insert(0, codi)
    from render_studio import preset_files
    net = preset_files.look_of(ajustaments)
    if net is None:
        return ["Render Studio no n'entén els ajustaments"]
    return [f"Render Studio no entén l'ajustament «{k}», o el canviaria" for k, v in ajustaments.items()
            if not _hi_es(v, net.get(k))]


def _hi_es(donat, net) -> bool:
    """El que diu l'estil hi és tal com és (el programa pot afegir-hi els valors que falten)."""
    if isinstance(donat, dict) and isinstance(net, dict):
        return all(_hi_es(v, net.get(k)) for k, v in donat.items())
    return donat == net


def fitxa(carpeta: Path) -> dict:
    return tomllib.loads((carpeta / "fitxa.toml").read_text(encoding="utf-8"))


def comprova(carpeta: Path) -> list[str]:
    ident = carpeta.name
    errors = []
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", ident):
        errors.append("el nom de la carpeta només pot tenir minúscules, xifres i guions")
    esperats = {f"{ident}.rspreset", "fitxa.toml", "exemple.webp"}
    reals = {p.name for p in carpeta.iterdir()}
    errors += [f"hi falta {n}" for n in sorted(esperats - reals)]
    errors += [f"hi sobra {n}" for n in sorted(reals - esperats)]
    if errors:
        return errors
    try:
        dades = fitxa(carpeta)
    except (tomllib.TOMLDecodeError, UnicodeError):
        return ["fitxa.toml no es pot llegir"]
    errors += [f"a la fitxa hi falta «{c}»" for c in OBLIGATORIS if not str(dades.get(c) or "").strip()]
    if dades.get("categoria") not in CATEGORIES:
        errors.append("a la fitxa, «categoria» ha de ser " + " o ".join(CATEGORIES))
    if dades.get("autor_url") and not str(dades["autor_url"]).startswith("https://"):
        errors.append("l'adreça de l'autor ha de començar per https://")
    exemple = carpeta / "exemple.webp"
    if exemple.stat().st_size > MAX_IMATGE:
        errors.append("la imatge d'exemple pesa massa")
    from PIL import Image
    try:
        with Image.open(exemple) as im:
            if im.format != "WEBP":
                errors.append("la imatge d'exemple no és un WebP")
    except OSError:
        errors.append("la imatge d'exemple no es pot obrir")
    return errors + comprova_predefinit(carpeta / f"{ident}.rspreset")


def tots() -> list[Path]:
    return sorted(p for p in ESTILS.iterdir() if p.is_dir())


def catalog() -> dict:
    out = []
    for carpeta in tots():
        d, fitxer = fitxa(carpeta), carpeta / f"{carpeta.name}.rspreset"
        base = f"estils/{carpeta.name}/"
        out.append({"id": carpeta.name, "name": d["nom"],
                    "names": {ll: d[f"nom_{ll}"] for ll in ("ca", "es", "en") if d.get(f"nom_{ll}")}, "category": d["categoria"], "author": d["autor"], "author_url": d.get("autor_url", ""),
                    "description": d["descripcio"],
                    "descriptions": {ll: d[f"descripcio_{ll}"] for ll in ("ca", "es", "en") if d.get(f"descripcio_{ll}")}, "tags": d.get("etiquetes", []), "render_studio": d["render_studio"],
                    "file": base + fitxer.name, "sha256": hashlib.sha256(fitxer.read_bytes()).hexdigest(),
                    "size": fitxer.stat().st_size, "image": base + "exemple.webp"})
    return {"format": 1, "styles": out}


def _cella(e: dict) -> str:
    esc = html.escape
    autor = esc(e["author"])
    if e["author_url"]:
        autor = f'<a href="{esc(e["author_url"])}">{autor}</a>'
    return (f'<td width="50%" valign="top"><img src="{e["image"]}" alt="{esc(e["name"])}"><br>'
            f'<b>{esc(e["name"])}</b> · {autor}<br>{esc(e["description"])}<br>'
            f'<a href="../../raw/main/{quote(e["file"])}">Baixa · Descargar · Download</a></td>')


def galeria() -> None:
    dades = catalog()
    (ROOT / "catalog.json").write_text(json.dumps(dades, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    grups = ""
    for clau, titol in CATEGORIES.items():
        celles = [_cella(e) for e in dades["styles"] if e["category"] == clau]
        files = "\n".join("<tr>\n" + "\n".join(celles[i:i + 2]) + "\n</tr>" for i in range(0, len(celles), 2))
        grups += f"\n## {titol}\n\n<table>\n{files}\n</table>\n" if celles else ""
    readme = ROOT / "README.md"
    text = readme.read_text(encoding="utf-8")
    abans, resta = text.split(INICI)
    despres = resta.split(FINAL)[1]
    readme.write_text(f"{abans}{INICI}\n{grups}\n{FINAL}{despres}", encoding="utf-8", newline="\n")


def main(args: list[str]) -> int:
    if args[:1] == ["galeria"]:
        galeria()
        return 0
    if args[:1] != ["comprova"]:
        print(__doc__)
        return 2
    malament = 0
    for carpeta in [ESTILS / a for a in args[1:]] or tots():
        errors = comprova(carpeta)
        malament += bool(errors)
        print(f"{carpeta.name}: " + ("bé" if not errors else "\n  - " + "\n  - ".join(errors)))
    return 1 if malament else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
