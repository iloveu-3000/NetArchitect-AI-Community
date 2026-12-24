"""Forecast separate physical ports and per-switch power, with dedicated uplinks."""

from math import ceil

from planner.addressing import calculate_demand


def grow(count, rate):
    return calculate_demand(count, rate, 0)["planned_devices"] if count else 0


def distribute(rows, width, power, reserve):
    # Place highest loads first. Preserve one feasible output even if the other SKU cannot fit.
    boxes = []
    for port in sorted(rows, key=lambda x: -x["watts"]):
        for box in boxes:
            if (
                len(box["ports"]) < width
                and (box["watts"] + port["watts"]) * (100 + reserve) <= power * 100
            ):
                break
        else:
            if len(boxes) >= 8 or port["watts"] * (100 + reserve) > power * 100:
                return None
            box = {"watts": 0, "ports": []}
            boxes.append(box)
        box["ports"].append(port)
        box["watts"] += port["watts"]
    for i, box in enumerate(boxes, 1):
        box["id"] = i
        box["required"] = ceil(box["watts"] * (100 + reserve) / 100)
        box["free"] = width - len(box["ports"])
        box["ports"].sort(key=lambda x: (x["future"], x["department"], x["name"]))
        for index, port in enumerate(box["ports"], 1):
            box["ports"][index - 1] = dict(port, port=index)
    return boxes


def hardware(site, catalog, limits=(370, 740), paired=False):
    rows, wifi, present = [], 0, 0
    for dept in site.departments:
        for item in dept.items:
            count = grow(item.count, site.growth)
            if item.kind == "wireless":
                wifi += count
                continue
            if len(rows) + count > 384:
                raise ValueError(
                    "Over 384 forecast access connections. Split this site into smaller wiring zones."
                )
            present += item.count
            rows.extend(
                dict(
                    department=dept.name,
                    name=item.name,
                    kind=item.kind,
                    watts=item.watts,
                    future=i >= item.count,
                )
                for i in range(count)
            )
    aps = max(site.min_aps, ceil(wifi / catalog.clients_per_ap))
    if len(rows) + aps > 384:
        raise ValueError("More than 384 forecast ports including APs. Split this site into wiring zones.")
    rows.extend(
        dict(
            department="Infrastructure",
            name=f"AP {i + 1}",
            kind="ap",
            watts=catalog.ap_watts,
            future=False,
        )
        for i in range(aps)
    )
    options = []
    for width, power, price in [(24, limits[0], catalog.switch24), (48, limits[1], catalog.switch48)]:
        boxes = distribute(rows, width, power, catalog.reserve)
        if boxes:
            options.append(
                dict(
                    width=width,
                    budget=power,
                    boxes=boxes,
                    count=len(boxes),
                    cost=round(price * len(boxes), 2),
                    price=price,
                )
            )
    if not options:
        if not max(limits) and any(p["watts"] for p in rows):
            raise ValueError("Choose a PoE switch for powered devices or access points.")
        raise ValueError("The forecast exceeds eight switches with this power reserve. Split the site.")
    chosen = min(options, key=lambda o: (o["cost"], o["count"], o["width"]))
    speed = 500 if site.mbps <= 500 else 1000
    parts = [
        (
            f"Edge router · {speed} Mbps",
            2 if paired else 1,
            catalog.router500 if speed == 500 else catalog.router1000,
        ),
        (f"PoE+ switch · {chosen['width']} ports", chosen["count"], chosen["price"]),
        ("Wireless access point", aps, catalog.ap),
    ]
    bom = [
        dict(item=item, qty=qty, unit=round(price, 2), total=round(qty * round(price, 2), 2))
        for item, qty, price in parts
        if qty
    ]
    return dict(
        **chosen,
        aps=aps,
        wifi=wifi,
        now=present + aps,
        ports=len(rows),
        provisioned=chosen["width"] * chosen["count"],
        speed=speed,
        watts=sum(b["watts"] for b in chosen["boxes"]),
        required=sum(b["required"] for b in chosen["boxes"]),
        bom=bom,
        total=round(sum(p["total"] for p in bom), 2),
        options=[{k: v for k, v in opt.items() if k != "boxes"} for opt in options],
    )
