"""Small offline nearest-centroid text classifier with transparent training examples."""

import re
from collections import Counter
from math import log, sqrt

EXAMPLES = {
    "budget": "keep costs low affordable lower price budget spending money save cost cheap reduce expenses",
    "capacity": "room future growth hire hiring more expansion capacity expand spare extra users desks space grow",
    "continuity": "reliable uptime downtime failover backup redundant redundancy resilience continuity outages availability",
    "wireless": "wifi wireless coverage roaming signal density warehouse handheld tablets scanners access points",
    "separation": "separate segmentation isolation isolate guest guests private privacy security policy restrict voice",
}


def tokens(text):
    return Counter(re.findall("[a-z]+", text.lower().replace("wi-fi", "wifi")))


def classify(text):
    corpus = {k: tokens(v) for k, v in EXAMPLES.items()}
    terms = tokens(text)
    weights = {
        term: 1 + log((len(corpus) + 1) / (1 + sum(term in d for d in corpus.values())))
        for term in set().union(*corpus.values())
    }

    def vector(counts):
        v = {k: weights[k] * count for k, count in counts.items() if k in weights}
        length = sqrt(sum(n * n for n in v.values())) or 1
        return {k: n / length for k, n in v.items()}

    query = vector(terms)
    scores = [
        (sum(query.get(k, 0) * v for k, v in vector(d).items()), name) for name, d in corpus.items()
    ]
    return [name for score, name in sorted(scores, reverse=True) if score > 0][:2]


def advise(project, sites, summary):
    themes = classify(project.brief)
    largest = max(sites, key=lambda s: s["hardware"]["total"])
    rows = [(s, a) for s in sites for a in s["allocations"] if not a["infra"]]
    site, tight = min(rows, key=lambda pair: pair[1]["spare_addresses"])
    wifi = max(sites, key=lambda s: s["hardware"]["wifi"])
    isolated = sum(a["isolated"] for _, a in rows)
    advice = {
        "budget": f"{largest['name']} has the highest hardware subtotal at SGD {largest['hardware']['total']:,.2f}. "
        "Compare both switch sizes and request a supplier quotation before committing.",
        "capacity": f"{site['name']} / {tight['department']} has {tight['spare_addresses']} usable IPs left after growth. "
        "Try a higher forecast in a new revision and compare subnet boundaries.",
        "continuity": f"The {len(sites)} site design assumes {sites[0]['hardware']['bom'][0]['qty']} edge router(s) per site. "
        "Plan a second path, redundant power and failure testing before promising uptime.",
        "wireless": f"{wifi['name']} has {wifi['hardware']['wifi']} forecast wireless clients and "
        f"{wifi['hardware']['aps']} planned APs. Check floor plans, walls and roaming with a site survey.",
        "separation": f"{isolated} of {len(rows)} user networks request outbound separation. "
        "Confirm required services and test the proposed ACLs before any rollout.",
    }
    selected = list(
        dict.fromkeys(themes + ["capacity", "budget"] + (["wireless"] if summary["aps"] else []))
    )
    return dict(
        themes=themes, notes=[dict(topic=k, text=advice[k]) for k in selected], clarify=not themes
    )
