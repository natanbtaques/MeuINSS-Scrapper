"""
Filtra reviews do Meu INSS que indicam público idoso.
Entrada : output/all_reviews.json
Saída   : output/elderly_reviews.json  +  output/elderly_reviews_stats.json
"""

import json
import re
import logging
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

INPUT  = Path(__file__).parent / "output" / "all_reviews.json"
OUTPUT = Path(__file__).parent / "output" / "elderly_reviews.json"
STATS  = Path(__file__).parent / "output" / "elderly_reviews_stats.json"

# ──────────────────────────────────────────────────────────────
# Padrões de detecção — organizados por categoria para rastreio
# ──────────────────────────────────────────────────────────────

PATTERNS: dict[str, list[str]] = {
    "identidade_idoso": [
        r"\bidoso[sa]?\b",
        r"\bterceira\s+idade\b",
        r"\bmelhor\s+idade\b",
        r"\bs[eê]nior[es]?\b",
        r"\bpensionista[s]?\b",
    ],
    "aposentadoria": [
        r"\baposentad[oa][s]?\b",
        r"\baposentadoria[s]?\b",
    ],
    "familia_auxiliando": [
        r"\bvov[oó][s]?\b",
        r"\bvov[aá][s]?\b",
        r"\bav[oó][s]?\b",
        r"\bav[aá][s]?\b",
        r"\bneto[s]?\b",
        r"\bneta[s]?\b",
        r"\bsogr[oa][s]?\b",
        r"\bminha\s+m[aã]e\b",
        r"\bmeu\s+pai\b",
        r"\bpara\s+(minha\s+)?m[aã]e\b",
        r"\bpara\s+(meu\s+)?pai\b",
    ],
    "idade_numerica": [
        # qualquer idade de 60 a 119 anos
        r"\b(6[0-9]|7[0-9]|8[0-9]|9[0-9]|1[01][0-9])\s*anos\b",
    ],
    "beneficio_idoso": [
        r"\bBPC\b",
        r"\bLOAS\b",
    ],
    "termos_populares": [
        r"\bvelhin[ho]{2}[sa]?\b",   # velhinho/a
        r"\bvelho[sa]?\b",
        r"\bvelha[s]?\b",
    ],
}

# Compila todos os padrões em um único regex (case-insensitive)
ALL_PATTERN = re.compile(
    "|".join(p for patterns in PATTERNS.values() for p in patterns),
    re.IGNORECASE | re.UNICODE,
)

# Padrões individuais para registrar qual categoria disparou
COMPILED: dict[str, re.Pattern] = {
    cat: re.compile("|".join(pats), re.IGNORECASE | re.UNICODE)
    for cat, pats in PATTERNS.items()
}


def classify(text: str) -> list[str]:
    """Retorna lista de categorias que dispararam para o texto."""
    if not text:
        return []
    return [cat for cat, pat in COMPILED.items() if pat.search(text)]


def main() -> None:
    log.info("Carregando %s...", INPUT)
    with open(INPUT, encoding="utf-8") as f:
        data = json.load(f)

    reviews = data.get("reviews", data) if isinstance(data, dict) else data
    log.info("Total de reviews carregados: %d", len(reviews))

    elderly = []
    for r in reviews:
        text = r.get("text") or ""
        matched_cats = classify(text)
        if matched_cats:
            elderly.append({**r, "elderly_categories": matched_cats})

    log.info("Reviews filtrados (mencionam público idoso): %d", len(elderly))

    # Estatísticas por categoria
    cat_counts: dict[str, int] = {cat: 0 for cat in PATTERNS}
    for r in elderly:
        for cat in r["elderly_categories"]:
            cat_counts[cat] += 1

    # Estatísticas por fonte
    source_counts = {"playstore": 0, "appstore": 0}
    for r in elderly:
        src = r.get("source", "unknown")
        source_counts[src] = source_counts.get(src, 0) + 1

    # Distribuição de ratings
    rating_dist: dict[str, int] = {}
    for r in elderly:
        rating = str(r.get("rating", "N/A"))
        rating_dist[rating] = rating_dist.get(rating, 0) + 1

    stats = {
        "total_input":     len(reviews),
        "total_elderly":   len(elderly),
        "pct_elderly":     round(len(elderly) / len(reviews) * 100, 2),
        "by_source":       source_counts,
        "by_category":     cat_counts,
        "by_rating":       dict(sorted(rating_dist.items())),
    }

    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump(elderly, f, ensure_ascii=False, indent=2, default=str)

    with open(STATS, "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)

    log.info("Salvo: %s (%d registros)", OUTPUT, len(elderly))
    log.info("Salvo: %s", STATS)

    # Resumo no terminal
    sep = "-" * 50
    print(f"\n{sep}")
    print(f"  RESUMO")
    print(sep)
    print(f"  Total de reviews analisados : {stats['total_input']:>7,}")
    print(f"  Reviews com publico idoso   : {stats['total_elderly']:>7,}  ({stats['pct_elderly']}%)")
    print(f"\n  Por loja:")
    for src, n in stats["by_source"].items():
        print(f"    {src:<12}: {n:,}")
    print(f"\n  Por categoria de deteccao:")
    for cat, n in sorted(cat_counts.items(), key=lambda x: -x[1]):
        print(f"    {cat:<25}: {n:,}")
    print(f"\n  Distribuicao de ratings:")
    for rating, n in sorted(rating_dist.items()):
        stars = int(rating) * "*" if rating.isdigit() else rating
        print(f"    {stars:<6}: {n:,}")
    print(f"{sep}\n")


if __name__ == "__main__":
    main()
