# SPDX-License-Identifier: GPL-3.0-or-later
import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "eines"))
import estils  # noqa: E402
import formulari  # noqa: E402

BO = ROOT / "estils/bauhaus/bauhaus.rspreset"


def ajusta(canvi=None, extra=None) -> bytes:
    with zipfile.ZipFile(BO) as z:
        dades = json.loads(z.read("preset.json"))
    dades["settings"].update(canvi or {})
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("preset.json", json.dumps(dades))
        for nom, cos in (extra or {}).items():
            z.writestr(nom, cos)
    return out.getvalue()


def cos(nom="Línia <b>clara</b>"):
    return (f"### Nom · Nombre · Name\n\n{nom}\n\n### Autor · Autor · Author\n\nAnna \"A\"\n\n### Enllaç · Enlace · Link\n\n_No response_\n\n"
            "### Descripció · Descripción · Description\n\nTinta\n\n### Etiquetes · Etiquetas · Tags\n\nTinta, còmic\n\n"
            "### Versió · Versión · Version\n\n0.39.0\n\n### Fitxer · Archivo · File\n\n[x.zip](https://github.com/user-attachments/files/1/x.zip)\n\n"
            "### Imatge · Imagen · Image\n\n![i](https://github.com/user-attachments/assets/ab-1)\n")


class Predefinits(unittest.TestCase):
    def mira(self, dades: bytes) -> list:
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.rspreset"
            p.write_bytes(dades)
            return estils.comprova_predefinit(p)

    def test_bo(self):
        self.assertEqual(self.mira(BO.read_bytes()), [])

    def test_dolents(self):
        for dades in (b"res", ajusta({"backdrop": {"path": "C:\\Users\\algu\\foto.png"}}),
                      ajusta({"hdri": {"path": "\\\\servidor\\x.hdr"}}), ajusta({"backdrop": {"path": "assets/no-hi-es.png"}}),
                      ajusta(extra={"assets/virus.py": "x"}), ajusta(extra={"../fora.png": "x"}), ajusta(extra={"assets/sobra.png": "x"}),
                      ajusta({"ground_material": {"name": "Client"}}), ajusta({"look": "/home/algu"})):
            self.assertTrue(self.mira(dades))

    def test_amb_imatge(self):
        self.assertEqual(self.mira(ajusta({"backdrop": {"path": "assets/a b.png"}}, {"assets/a b.png": "x"})), [])


class Formulari(unittest.TestCase):
    def test_sencer(self):
        exemple = (ROOT / "estils/bauhaus/exemple.webp").read_bytes()
        with tempfile.TemporaryDirectory() as d, mock.patch.object(estils, "ROOT", Path(d)), \
                mock.patch.object(estils, "ESTILS", Path(d) / "estils"), \
                mock.patch.object(formulari, "baixa", lambda t, m: ajusta() if "files/" in t else exemple):
            self.assertEqual(formulari.prepara(cos()), ("linia-b-clara-b", []))
            (Path(d) / "README.md").write_text(f"a\n{estils.INICI}\n{estils.FINAL}\nz")
            estils.galeria()
            estils.galeria()
            readme = (Path(d) / "README.md").read_text(encoding="utf-8")
            self.assertIn("&lt;b&gt;clara", readme)
            self.assertEqual(readme.count("<table>"), 1)
            self.assertEqual(json.loads((Path(d) / "catalog.json").read_text(encoding="utf-8"))["styles"][0]["author"], 'Anna "A"')
            with self.assertRaises(formulari.Error):
                formulari.prepara(cos())

    def test_nomes_adjunts_de_github(self):
        with self.assertRaises(formulari.Error):
            formulari.baixa("https://exemple.com/x.zip", 10)


if __name__ == "__main__":
    unittest.main()
