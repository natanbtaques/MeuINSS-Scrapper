"""
Scraper de comentários do app Meu INSS - Play Store e App Store
Saída: JSON normalizado com campos equivalentes entre as duas lojas
"""

import json
import time
import logging
from datetime import datetime, timezone
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

OUTPUT_DIR = Path(__file__).parent / "output"
OUTPUT_DIR.mkdir(exist_ok=True)

PLAYSTORE_APP_ID  = "br.gov.dataprev.meuinss"
APPSTORE_APP_ID   = "1243048358"
APPSTORE_APP_NAME = "meu-inss-central-de-servicos"

# Limite por loja (None = todos disponíveis)
PLAYSTORE_MAX = 50_000
APPSTORE_MAX  = 10_000  # App Store costuma ter bem menos que Play Store


# ──────────────────────────────────────────────
# Play Store
# ──────────────────────────────────────────────

def fetch_playstore(app_id: str, max_count: int | None) -> list[dict]:
    from google_play_scraper import reviews, Sort

    log.info("Coletando reviews da Play Store...")
    all_reviews = []
    token = None
    batch = 200

    while True:
        result, token = reviews(
            app_id,
            lang="pt",
            country="br",
            sort=Sort.NEWEST,
            count=batch,
            continuation_token=token,
        )

        if not result:
            break

        all_reviews.extend(result)
        log.info("  Play Store: %d reviews coletados até agora", len(all_reviews))

        if max_count and len(all_reviews) >= max_count:
            all_reviews = all_reviews[:max_count]
            break

        if token is None:
            break

        time.sleep(0.5)  # cortesia para não sobrecarregar o endpoint

    return all_reviews


def normalize_playstore(raw: list[dict]) -> list[dict]:
    normalized = []
    for r in raw:
        reply_content = None
        if r.get("replyContent"):
            reply_content = {
                "text": r["replyContent"],
                "date": r["repliedAt"].isoformat() if r.get("repliedAt") else None,
            }

        normalized.append({
            "source":          "playstore",
            "id":              r.get("reviewId"),
            "author":          r.get("userName"),
            "rating":          r.get("score"),
            "date":            r["at"].isoformat() if r.get("at") else None,
            "text":            r.get("content"),
            "app_version":     r.get("reviewCreatedVersion"),
            "thumbs_up":       r.get("thumbsUpCount", 0),
            "developer_reply": reply_content,
        })
    return normalized


# ──────────────────────────────────────────────
# App Store
# ──────────────────────────────────────────────

def fetch_appstore(app_id: str, max_count: int | None) -> list[dict]:
    """
    Coleta reviews via iTunes RSS feed (JSON), paginando de 1 a 10 (máx 500 por país).
    Cada página retorna até 50 reviews. A Apple limita o RSS a 500 reviews no total.
    """
    import urllib.request

    log.info("Coletando reviews da App Store via iTunes RSS...")
    all_reviews = []
    base = f"https://itunes.apple.com/br/rss/customerreviews/page={{page}}/id={app_id}/sortby=mostrecent/json"

    for page in range(1, 11):  # páginas 1–10, 50 reviews cada = até 500
        url = base.format(page=page)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            log.warning("  App Store página %d: erro %s — encerrando paginação", page, e)
            break

        entries = data.get("feed", {}).get("entry", [])
        if not entries:
            log.info("  App Store página %d: sem mais reviews", page)
            break

        # A primeira entrada é metadado do app, não um review
        if page == 1 and entries and "im:rating" not in entries[0]:
            entries = entries[1:]

        all_reviews.extend(entries)
        log.info("  App Store: %d reviews coletados até agora (página %d)", len(all_reviews), page)

        if max_count and len(all_reviews) >= max_count:
            all_reviews = all_reviews[:max_count]
            break

        time.sleep(0.5)

    log.info("  App Store: total de %d reviews coletados", len(all_reviews))
    return all_reviews


def normalize_appstore(raw: list[dict]) -> list[dict]:
    """Normaliza entradas do iTunes RSS (formato Atom com campos prefixados)."""
    normalized = []
    for r in raw:
        # Campos do feed Atom têm estrutura {"label": "valor"} ou {"attributes": {...}}
        def label(key: str) -> str | None:
            v = r.get(key)
            if isinstance(v, dict):
                return v.get("label")
            return None

        normalized.append({
            "source":          "appstore",
            "id":              label("id"),
            "author":          r.get("author", {}).get("name", {}).get("label"),
            "rating":          int(label("im:rating")) if label("im:rating") else None,
            "date":            label("updated"),
            "text":            label("content"),
            "app_version":     label("im:version"),
            "thumbs_up":       None,
            "developer_reply": None,
        })
    return normalized


# ──────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────

def save(data: list[dict], path: Path) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, default=str)
    log.info("Salvo: %s (%d registros)", path, len(data))


def main() -> None:
    collected_at = datetime.now(timezone.utc).isoformat()

    # Play Store — salva imediatamente ao terminar
    ps_raw  = fetch_playstore(PLAYSTORE_APP_ID, PLAYSTORE_MAX)
    ps_data = normalize_playstore(ps_raw)
    save(ps_data, OUTPUT_DIR / "playstore_reviews.json")

    # App Store — salva imediatamente ao terminar
    as_raw  = fetch_appstore(APPSTORE_APP_ID, APPSTORE_MAX)
    as_data = normalize_appstore(as_raw)
    save(as_data, OUTPUT_DIR / "appstore_reviews.json")

    # Arquivo unificado com metadados de coleta
    combined = {
        "collected_at":    collected_at,
        "playstore_count": len(ps_data),
        "appstore_count":  len(as_data),
        "total":           len(ps_data) + len(as_data),
        "reviews":         ps_data + as_data,
    }
    save_combined(combined, OUTPUT_DIR / "all_reviews.json")

    log.info(
        "Coleta finalizada. Total: %d reviews (%d Play Store + %d App Store)",
        combined["total"], combined["playstore_count"], combined["appstore_count"],
    )


def save_combined(data: dict, path: Path) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, default=str)
    log.info("Salvo: %s (%d registros totais)", path, data["total"])


if __name__ == "__main__":
    main()
