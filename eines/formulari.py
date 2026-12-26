#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Converteix un formulari enviat (el text de la incidència, a COS_FORMULARI) en una carpeta d'estil.

    python eines/formulari.py        escriu estils/<id>/ i la resposta per a l'autor a RESPOSTA; surt amb 1 si hi ha errors

El text i els fitxers són d'algú de fora: només es llegeixen com a dades, i només es baixen adjunts de GitHub.
"""
from __future__ import annotations

import io
import json
import os
import re
import sys
import unicodedata
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import estils  # noqa: E402

CAMPS = {"nom": "Nom", "categoria": "Tipus", "autor": "Autor", "autor_url": "Enllaç", "descripcio": "Descripció", "etiquetes": "Etiquetes",
         "render_studio": "Versió", "fitxer": "Fitxer", "imatge": "Imatge"}
ADJUNT = re.compile(r"https://github\.com/user-attachments/(?:files|assets)/[A-Za-z0-9._%/-]+")
AMPLE = 1600


class Error(Exception):
    pass


def camps(cos: str) -> dict:
    """Els valors del formulari; el títol de cada camp comença pel seu nom en català."""
    out = {}
    for tros in re.split(r"(?m)^### ", cos.replace("\r\n", "\n"))[1:]:
        titol, _, valor = tros.partition("\n")
        valor = valor.strip()
        for clau, inici in CAMPS.items():
            if titol.split("·")[0].strip() == inici and clau not in out:
                out[clau] = "" if valor == "_No response_" else valor
    return out


def linia(text: str, maxim: int) -> str:
    return " ".join("".join(c if c.isprintable() else " " for c in text).split())[:maxim].strip()


def ident(nom: str) -> str:
    pla = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", pla).strip("-")[:50].strip("-")


def baixa(text: str, maxim: int) -> bytes:
    trobat = ADJUNT.search(text or "")
    if not trobat:
        raise Error("hi falta un fitxer adjunt")
    with urllib.request.urlopen(urllib.request.Request(trobat[0], headers={"User-Agent": "styles-form"}), timeout=60) as r:
        dades = r.read(maxim + 1)
    if len(dades) > maxim:
        raise Error(f"un fitxer adjunt pesa més de {maxim // 1024 // 1024} MB")
    return dades


def exemple(dades: bytes) -> bytes:
    """La imatge en WebP, reduïda i sense les dades de la foto (lloc, aparell…)."""
    from PIL import Image, ImageOps
    try:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(dades))).convert("RGB")
    except Exception as exc:  # noqa: BLE001 - qualsevol cosa que no sigui una imatge
        raise Error("la imatge d'exemple no es pot obrir") from exc
    im.thumbnail((AMPLE, AMPLE))
    neta = Image.new("RGB", im.size)
    neta.paste(im)
    out = io.BytesIO()
    neta.save(out, "WEBP", quality=86)
    return out.getvalue()


def prepara(cos: str) -> tuple[str, list[str]]:
    c = camps(cos)
    nom = linia(c.get("nom", ""), 60)
    clau = ident(nom)
    if not clau:
        raise Error("hi falta el nom de l'estil")
    carpeta = estils.ESTILS / clau
    if carpeta.exists():
        raise Error(f"ja hi ha un estil que es diu «{clau}»: posa-li un altre nom")
    predefinit, imatge = baixa(c.get("fitxer", ""), estils.MAX_FITXER), exemple(baixa(c.get("imatge", ""), 20 * 1024 * 1024))
    etiquetes = [e for e in (linia(t, 30).lower() for t in c.get("etiquetes", "").split(",")) if e][:8]
    categoria = "fotografia" if c.get("categoria", "").startswith("Fotografia") else "dibuix"
    dades = {"nom": nom, "categoria": categoria, "autor": linia(c.get("autor", ""), 60), "autor_url": linia(c.get("autor_url", ""), 200),
             "descripcio": linia(c.get("descripcio", ""), 300), "etiquetes": etiquetes,
             "render_studio": linia(c.get("render_studio", ""), 20)}
    carpeta.mkdir(parents=True)
    (carpeta / f"{clau}.rspreset").write_bytes(predefinit)
    (carpeta / "exemple.webp").write_bytes(imatge)
    (carpeta / "fitxa.toml").write_text("".join(f"{k} = {json.dumps(v, ensure_ascii=False)}\n" for k, v in dades.items()),
                                        encoding="utf-8", newline="\n")
    return clau, estils.comprova(carpeta)


def main() -> int:
    try:
        clau, errors = prepara(os.environ.get("COS_FORMULARI", ""))
    except Error as exc:
        clau, errors = "", [str(exc)]
    except OSError:
        clau, errors = "", ["no s'ha pogut baixar un dels adjunts"]
    if errors:
        text = ("Cal corregir això (edita el formulari i es tornarà a mirar) · Hay que corregir esto · Please fix this:\n\n"
                + "\n".join("- " + e.replace("@", "@\u200b") for e in errors))
    else:
        text = "Tot correcte: a punt per revisar · Todo correcto: listo para revisar · All good: ready for review."
    Path(os.environ.get("RESPOSTA", "resposta.md")).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
