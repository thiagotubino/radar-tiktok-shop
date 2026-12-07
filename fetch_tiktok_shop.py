import json
import os
from datetime import datetime, timedelta, timezone
from urllib import request, error

API_URL = "https://openapi.fastmoss.com/live/v1/rank/topProduct"
OUTPUT_FILE = "radar_produtos.json"
HISTORY_FILE = "radar_historico.json"


def load_json(path, default):
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default
    return default


def fetch_top_products(token: str, date_str: str, pagesize: int = 25):
    payload = {
        "filter": {
            "region": "BR",
            "date_info": {
                "type": "day",
                "value": date_str,
            },
        },
        "orderby": [{"field": "units_sold", "order": "desc"}],
        "page": 1,
        "pagesize": pagesize,
    }

    req = request.Request(
        API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        },
        method="POST",
    )

    try:
        with request.urlopen(req, timeout=30) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            return body.get("data", {}).get("list", [])
    except error.HTTPError as e:
        details = e.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"Erro HTTP {e.code} na FastMoss API: {details}") from e


def normalize_products(raw_list, history_map):
    result = []
    for idx, item in enumerate(raw_list):
        product = item.get("product") or {}
        category = product.get("category") or {}
        top_live = item.get("top_live") or []

        prod_id = str(product.get("id") or product.get("product_id") or f"item_{idx}")
        nome = product.get("title") or product.get("name") or f"Produto TikTok #{idx + 1}"
        categoria = category.get("name") or "Casa e Decoração"

        vendas_24h = int(item.get("units_sold") or 0)
        gmv = float(item.get("gmv") or 0)
        preco_estimado = float(product.get("price") or (gmv / vendas_24h if vendas_24h > 0 and gmv > 0 else 69.90))
        preco_venda = round(max(1.0, preco_estimado), 2)

        # Mantém histórico real de até 7 dias entre execuções diárias
        prev_hist = history_map.get(prod_id, [])
        new_hist = (prev_hist + [vendas_24h])[-7:]
        while len(new_hist) < 7:
            new_hist.insert(0, new_hist[0] if new_hist else vendas_24h)
        history_map[prod_id] = new_hist

        base = new_hist[0] if new_hist[0] > 0 else 1
        crescimento_7d = round(((new_hist[-1] - base) / base) * 100)

        criadores = int(
            product.get("creator_count")
            or item.get("creator_count")
            or (len(top_live) if isinstance(top_live, list) and len(top_live) > 0 else 15)
        )
        nota = float(product.get("rating") or 4.7)

        result.append(
            {
                "nome": nome,
                "categoria": categoria,
                "precoVenda": preco_venda,
                "custoFornecedor": round(preco_venda * 0.40, 2),
                "embalagem": 2.50,
                "vendas24h": vendas_24h,
                "crescimento7dPct": crescimento_7d,
                "nota": round(min(5.0, max(1.0, nota)), 1),
                "criadores": criadores,
                "freteGratis": True,
                "comissaoAfiliadoPct": 10,
                "status": "Em observação",
                "historico7d": new_hist,
            }
        )
    return result


def main():
    token = os.environ.get("FASTMOSS_API_TOKEN", "").strip()
    if not token:
        raise RuntimeError("Defina a variável de ambiente FASTMOSS_API_TOKEN.")

    br_tz = timezone(timedelta(hours=-3))
    yesterday_br = (datetime.now(br_tz) - timedelta(days=1)).strftime("%Y-%m-%d")

    raw_list = fetch_top_products(token=token, date_str=yesterday_br, pagesize=25)
    history_map = load_json(HISTORY_FILE, {})
    radar_items = normalize_products(raw_list, history_map)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(radar_items, f, ensure_ascii=False, indent=2)

    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history_map, f, ensure_ascii=False, indent=2)

    print(f"Sucesso: {len(radar_items)} produtos salvos em {OUTPUT_FILE} (ref: {yesterday_br}).")


if __name__ == "__main__":
    main()
