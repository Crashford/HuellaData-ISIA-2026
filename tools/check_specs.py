"""Chequeo de trazabilidad y análisis de impacto directo. Solo biblioteca estándar."""
import argparse
import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "docs/specs"

def load(root):
    def ids(name, pattern):
        return set(re.findall(pattern, (root / name).read_text(encoding="utf-8"), re.M))
    requirements = ids("requisitos.md", r"^\| ((?:RF|RNF)-\d+) \|")
    rules = ids("reglas.md", r"^\| (RN-\d+) \|")
    contexts = ids("dominio.md", r"^\| (BC-\d+) \|")
    with (root / "rtm.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    return requirements, rules, contexts, rows

def check(root=ROOT):
    requirements, rules, contexts, rows = load(root)
    errors = []
    seen = set()
    tags = set()
    for feature in (root / "features").glob("*.feature"):
        content = feature.read_text(encoding="utf-8")
        tags.update(re.findall(r"@((?:RF|RNF)-\d+)", content))
    for row in rows:
        rid = row["requisito"]
        if rid in seen: errors.append(f"Fila duplicada: {rid}")
        seen.add(rid)
        if rid not in requirements: errors.append(f"Requisito huérfano RTM: {rid}")
        for rule in row["reglas"].split(","):
            if rule not in rules: errors.append(f"Regla desconocida: {rid} {rule}")
        for bc in row["contextos"].split(","):
            if bc not in contexts: errors.append(f"Contexto desconocido: {rid} {bc}")
        feature = root / row["archivo_bdd"]
        if not feature.is_file() or not re.search(r"(?m)^\s*" + re.escape(row["tag_bdd"]) + r"\s*$", feature.read_text(encoding="utf-8")):
            errors.append(f"Escenario faltante: {rid}")
        if row["tag_bdd"] != "@" + rid: errors.append(f"Tag incorrecto: {rid}")
        spec = (root / "requisitos.md").read_text(encoding="utf-8")
        match = re.search(r"(?m)^\| " + re.escape(rid) + r" \| ([^|]+)\|[^|]+\| ([^|]+)\|", spec)
        if match and (match.group(1).strip() != row["contextos"] or match.group(2).strip() != row["reglas"]):
            errors.append(f"RTM difiere de SDD: {rid}")
    for rid in sorted(requirements - seen): errors.append(f"Requisito sin RTM: {rid}")
    for rid in sorted(requirements - tags): errors.append(f"Requisito sin BDD: {rid}")
    for rid in sorted(tags - requirements): errors.append(f"Tag huérfano: {rid}")
    return errors

def impact(rule, root=ROOT):
    _, rules, _, rows = load(root)
    if rule not in rules: raise ValueError(f"Regla desconocida: {rule}")
    selected = [r for r in rows if rule in r["reglas"].split(",")]
    return {"regla": rule, "requisitos": sorted(r["requisito"] for r in selected), "contextos": sorted({c for r in selected for c in r["contextos"].split(",")}), "archivos": sorted({r["archivo_bdd"] for r in selected}), "requiere_aprobacion": True}

if __name__ == "__main__":
    import json
    parser = argparse.ArgumentParser()
    parser.add_argument("--impacto")
    args = parser.parse_args()
    errors = check()
    if errors:
        print("\n".join(errors)); raise SystemExit(1)
    if args.impacto:
        try: print(json.dumps(impact(args.impacto), ensure_ascii=False, indent=2))
        except ValueError as exc: print(exc); raise SystemExit(1)
    else:
        requirements, rules, contexts, rows = load(ROOT)
        print(f"OK: {len(requirements)} requisitos, {len(rules)} reglas, {len(contexts)} contextos, {len(rows)} filas RTM. Cobertura estructural verificada.")
