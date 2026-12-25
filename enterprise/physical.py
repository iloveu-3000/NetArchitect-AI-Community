"""One-floor predictive planning. Geometry in metres, power in dBm, loss in dB."""

from math import ceil, hypot, log10

from pydantic import Field

from designer.models import Form


class Wall(Form):
    x: float = Field(ge=0, le=500)
    y: float = Field(ge=0, le=500)
    end_x: float = Field(ge=0, le=500)
    end_y: float = Field(ge=0, le=500)
    loss: int = Field(ge=1, le=40)


class Physical(Form):
    rack_u: int = Field(default=18, ge=1, le=48)
    rack_x: float = Field(default=0, ge=0, le=500)
    rack_y: float = Field(default=0, ge=0, le=500)
    drop: float = Field(default=3, ge=0, le=20)
    band: str = Field(default="5", pattern=r"^(2\.4|5|6)$")
    eirp: int = Field(default=17, ge=1, le=30)
    exponent: float = Field(default=3, ge=2, le=5)
    threshold: int = Field(default=-67, ge=-85, le=-45)
    noise: int = Field(default=-92, ge=-110, le=-60)
    min_sinr: int = Field(default=20, ge=5, le=45)
    channels: list[int] = Field(default_factory=list, max_length=16)
    offset_db: float = Field(default=0, ge=-15, le=15)
    active_percent: int = Field(default=50, ge=1, le=100)
    client_mbps: float = Field(default=0, ge=0, le=1000)
    ap_goodput: int = Field(default=0, ge=0, le=1000)
    walls: list[Wall] = Field(default_factory=list, max_length=16)

    def check_bounds(self, length, width):
        if bool(self.client_mbps) != bool(self.ap_goodput):
            raise ValueError("Enter both peak client Mbps and tested AP goodput, or leave both at zero.")
        if self.client_mbps > self.ap_goodput:
            raise ValueError("A single client needs more bandwidth than the tested AP goodput.")
        allowed = CHANNELS[self.band]
        if len(set(self.channels)) != len(self.channels) or not set(self.channels).issubset(allowed):
            raise ValueError(f"Choose distinct 20 MHz candidates for {self.band} GHz from {allowed}.")
        if self.rack_x > length or self.rack_y > width:
            raise ValueError("The rack must be on the floor. Reset its position before resizing.")
        for w in self.walls:
            if (
                max(w.x, w.end_x) > length
                or max(w.y, w.end_y) > width
                or (w.x, w.y) == (w.end_x, w.end_y)
            ):
                raise ValueError("Draw a nonzero wall inside the floor.")


def intersects(x, y, dx, dy, w):
    # Ray parameter t measures distance along the AP-to-sample segment.
    wx, wy = w.end_x - w.x, w.end_y - w.y
    determinant = dx * wy - dy * wx
    if abs(determinant) < 1e-9:
        return False
    ax, ay = w.x - x, w.y - y
    t = (ax * wy - ay * wx) / determinant
    u = (ax * dy - ay * dx) / determinant
    return 0 < t < 1 and 0 <= u < 1


def signal(ap, x, y, rules, at_one):
    dx, dy = x - ap["x"], y - ap["y"]
    distance = max(1, hypot(dx, dy))
    estimate = at_one + rules.offset_db - 10 * rules.exponent * log10(distance)
    for wall in rules.walls:
        if intersects(ap["x"], ap["y"], dx, dy, wall):
            estimate -= wall.loss
    return estimate


CHANNELS = {"2.4": [1, 6, 11], "5": [36, 40, 44, 48, 149, 153, 157, 161], "6": list(range(5, 230, 16))}


def channel_plan(points, rules, at_one):
    """Greedy reuse. Prefer the channel with the lowest received power from placed APs."""
    pool = rules.channels or CHANNELS[rules.band][:4]
    assigned = []
    for i, point in enumerate(points):
        powers = dict.fromkeys(pool, 0.0)
        for ap, ch in zip(points[:i], assigned, strict=True):
            powers[ch] += 10 ** (signal(ap, point["x"], point["y"], rules, at_one) / 10)
        assigned.append(min(pool, key=powers.get))
    return assigned


def predict(points, office, coarse=False):
    if not points:
        return None
    rules = office.physical
    nx, ny = min(40, office.length * 2), min(32, office.width * 2)
    if coarse:
        nx, ny = min(12, nx), min(10, ny)
    at_one = rules.eirp - (32.45 + 20 * log10(float(rules.band)))
    channels = channel_plan(points, rules, at_one)
    noise = 10 ** (rules.noise / 10)
    grid, quality = [], []
    covered = usable = roaming = 0
    for j in range(ny):
        row, ratios = [], []
        for i in range(nx):
            x, y = (i + 0.5) * office.length / nx, (j + 0.5) * office.width / ny
            signals = [signal(ap, x, y, rules, at_one) for ap in points]
            best = max(range(len(points)), key=signals.__getitem__)
            interference = sum(
                10 ** (p / 10)
                for k, p in enumerate(signals)
                if k != best and channels[k] == channels[best]
            )
            sinr = round(signals[best] - 10 * log10(noise + interference), 2)
            value = round(signals[best], 2)
            covered += value >= rules.threshold
            usable += value >= rules.threshold and sinr >= rules.min_sinr
            roaming += sum(p >= rules.threshold for p in signals) >= 2
            row.append(value)
            ratios.append(sinr)
        grid.append(row)
        quality.append(ratios)

    def pct(n):
        return round(100 * n / (nx * ny), 1)

    return dict(
        offset_db=rules.offset_db,
        coverage=pct(covered),
        cells=grid,
        target=rules.threshold,
        weakest=min(map(min, grid)),
        band=rules.band,
        eirp=rules.eirp,
        exponent=rules.exponent,
        channels=channels,
        noise=rules.noise,
        min_sinr=rules.min_sinr,
        sinr=quality,
        usable=pct(usable),
        overlap=pct(roaming),
    )


def build(site, office, plan):
    hw, rules, name = site["hardware"], office.physical, site["name"]
    components = list(hw["rack_devices"])
    links = []
    lengths = {}
    for ap in site["floor"]:
        run = abs(ap["x"] - rules.rack_x) + abs(ap["y"] - rules.rack_y) + rules.drop
        lengths[f"AP {ap['ap']}"] = ceil(run * 1.1)
    for b in hw["boxes"]:
        sw = b["id"]
        components.append(f"SW{sw} · " + hw["model"])
        for n in range(hw["width"] // 24):
            components.append(f"Panel {(sw - 1) * (hw['width'] // 24) + n + 1} · 24 ports")
        for port in b["ports"]:
            number = (sw - 1) * hw["width"] + port["port"] - 1
            metres = lengths.get(port["name"]) if port["kind"] == "ap" else None
            links.append(
                dict(
                    id=f"S{site['index']}-C{number + 1:03}",
                    switch=f"SW{sw}/{port['port']}",
                    panel=f"PP{number // 24 + 1}/{number % 24 + 1}",
                    destination=port["name"],
                    group=port["department"],
                    future=port["future"],
                    metres=metres,
                )
            )
    rack = dict(
        units=rules.rack_u,
        used=len(components),
        items=components,
        cables=links,
        metres=sum(lengths.values()),
        missing=sum(c["metres"] is None for c in links),
    )
    if rack["used"] > rack["units"]:
        plan["errors"].append(
            f"{name} · Need {rack['used']}U, only {rack['units']}U available. Increase rack size."
        )
    for c in links:
        if (c["metres"] or 0) > 90:
            plan["errors"].append(
                f"{name} · {c['id']} exceeds 90 m. Check the pathway and plan another wiring closet."
            )
    site["rack"] = rack
    site["rf"] = predict(site["floor"], office)
    if site["rf"] and site["rf"]["coverage"] < 95:
        plan["warnings"].append(
            f"{name} · Under 95% of samples meet the signal target. Review AP positions and survey."
        )
    if site["rf"]:
        rf = site["rf"]
        if rf["usable"] < 95:
            plan["warnings"].append(
                f"{name} · Only {rf['usable']}% of samples meet both signal and SINR goals. Review reuse and measure interference."
            )
        plan["warnings"].append(
            f"{name} · Confirm legal channels, indoor use and power limits for this location. The reuse estimate assumes simultaneous co-channel transmission."
        )
    if hw["aps"] and not site["floor"]:
        plan["warnings"].append(name + " · Add floor dimensions for RF and AP cable estimates.")
