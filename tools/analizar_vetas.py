"""Resumen de los datos de vetas: qué hay, cuánto es ruido y qué falta para medir la vida y el respawn.

Uso: .venv/Scripts/python.exe tools/analizar_vetas.py [carpeta_vetas]
Lee vetas/vetas.csv (aparece/desaparece/identificada) y vetas/visitas.csv (una fila por canal leído).
No usa ningún modelo: cuenta, y dice cuántos datos faltan."""
import csv
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path


def leer_csv(ruta: Path):
    if not ruta.exists():
        return []
    with open(ruta, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def resumen_vetas(filas) -> str:
    out = []
    ev = Counter(f["evento"] for f in filas)
    out.append("Eventos en vetas.csv: " + ", ".join(f"{k}={v}" for k, v in sorted(ev.items())))
    desap = [_num(f["minutos_visible"]) for f in filas if f["evento"] == "desaparece"]
    desap = [d for d in desap if d is not None]
    ruido = sum(1 for d in desap if d < 0.3)
    out.append(f"'desaparece': {len(desap)}; con menos de 0,3 min visibles (ruido, no es vida): {ruido}.")
    por_canal, slots = Counter(), defaultdict(Counter)
    for f in filas:
        if f["evento"] == "identificada" and f.get("nombre"):
            canal = f.get("canal") or "?"
            if "lágrima" in f["nombre"].lower() or "lagrima" in f["nombre"].lower():
                por_canal[canal] += 1
            try:
                slots[(canal, int(f["x"]) // 24, int(f["y"]) // 24)][f["nombre"]] += 1
            except (TypeError, ValueError):
                pass
    out.append("Lágrimas identificadas por canal: " + (", ".join(f"{k}={v}" for k, v in sorted(por_canal.items())) or "ninguna"))
    repetidos = sum(1 for c in slots.values() if sum(c.values()) >= 2)
    out.append(f"Puntos (celdas de 24 u) con 2 o más veces vista una veta: {repetidos} de {len(slots)} "
               "(si son muchos, los puntos de aparición son fijos).")
    return "\n".join(out)


def resumen_visitas(filas) -> str:
    if not filas:
        return "visitas.csv: todavía no hay visitas (se llena sola cuando el vigilante cambia de canal)."
    por_canal = defaultdict(list)
    for f in filas:
        por_canal[f["canal"]].append(f)
    out = [f"visitas.csv: {len(filas)} visitas."]
    for canal, fs in sorted(por_canal.items()):
        con = sum(1 for f in fs if (_num(f.get("lagrimas")) or 0) > 0)
        seg = [x for x in (_num(f["segundos_leyendo"]) for f in fs) if x is not None]
        out.append(f"  {canal}: {len(fs)} visitas, con lágrima {con} ({100 * con // len(fs)} %), lectura media "
                   f"{statistics.mean(seg):.0f} s" if seg else f"  {canal}: {len(fs)} visitas")
    if len(filas) < 30:
        out.append("Pocos datos: lo anterior es orientativo (hacen falta unas decenas de visitas por canal).")
    return "\n".join(out)


def main(argv) -> int:
    base = Path(argv[1]) if len(argv) > 1 else Path(__file__).resolve().parent.parent / "vetas"
    print(resumen_vetas(leer_csv(base / "vetas.csv")))
    print()
    print(resumen_visitas(leer_csv(base / "visitas.csv")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
