"""Indicadores com cobertura explícita e regras descritivas."""
from collections import defaultdict
from statistics import mean

from backend.storage import METRICS

# O conjunto comum permite usar a mesma fórmula nas duas redes.
INTERACTIONS = ("curtidas", "comentarios", "compartilhamentos")
INDICATORS = (*METRICS, "interacoes")


def summarize(posts):
    result = {}
    for metric in INDICATORS:
        values = [post[metric] for post in posts if post[metric] is not None]
        result[metric] = {
            "total": sum(values) if values else None,
            "media": round(mean(values), 2) if values else None,
            "cobertura": len(values),
        }
    return {"publicacoes": len(posts), **result}


def group_posts(posts, dimension):
    groups = defaultdict(list)
    for post in posts:
        key = post["data"][:7] if dimension == "mes" else post[dimension]
        groups[key].append(post)
    return [{"grupo": key, **summarize(groups[key])} for key in sorted(groups)]


def insights(posts, monthly):
    if not posts:
        return []
    result = []
    formats = [item for item in group_posts(posts, "formato") if item["interacoes"]["cobertura"] >= 2]
    if len(formats) >= 2:
        top = max(formats, key=lambda item: item["interacoes"]["media"])
        if sum(item["interacoes"]["media"] == top["interacoes"]["media"] for item in formats) == 1:
            metric = top["interacoes"]
            result.append(f"{top['grupo']} teve a maior média de interações entre os formatos com pelo menos "
                          f"dois posts medidos ({metric['media']:.2f} em {metric['cobertura']} posts).")
    if len(monthly) >= 2:
        previous, current = monthly[-2:]
        old = previous["interacoes"]["media"]
        new = current["interacoes"]["media"]
        if old is not None and old > 0 and new is not None:
            change = (new - old) / old * 100
            result.append(f"A média de interações por post variou {change:+.1f}% de {previous['grupo']} "
                          f"para {current['grupo']} nos posts medidos do recorte.")
    coverage = sum(post["visualizacoes"] is not None for post in posts)
    result.append(f"Visualizações estão disponíveis em {coverage} de {len(posts)} publicações no recorte.")
    return result


def analyze(posts):
    enriched = [
        {**post, "interacoes": sum(post[metric] for metric in INTERACTIONS)
         if all(post[metric] is not None for metric in INTERACTIONS) else None}
        for post in posts
    ]
    monthly = group_posts(enriched, "mes")
    return {
        "indicadores": summarize(enriched),
        "mensal": monthly,
        "por_tema": group_posts(enriched, "tema"),
        "por_formato": group_posts(enriched, "formato"),
        "insights": insights(enriched, monthly),
        "publicacoes": enriched,
    }
