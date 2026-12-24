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
    walls: list[Wall] = Field(default_factory=list, max_length=16)

    def check_bounds(self, length, width):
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
    estimate = at_one - 10 * rules.exponent * log10(distance)
    for wall in rules.walls:
        if intersects(ap["x"], ap["y"], dx, dy, wall):
            estimate -= wall.loss
    return estimate


def predict(points, office):
    if not points:
        return None
    rules = office.physical
    # Bound work on a large floor. Sample equal-area cells at their centres.
    nx, ny = min(40, office.length * 2), min(32, office.width * 2)
    at_one = rules.eirp - (32.45 + 20 * log10(float(rules.band)))
    grid, covered = [], 0
    for j in range(ny):
        row = []
        for i in range(nx):
            x, y = (i + 0.5) * office.length / nx, (j + 0.5) * office.width / ny
            value = max(signal(ap, x, y, rules, at_one) for ap in points)
            value = round(value, 2)
            covered += value >= rules.threshold
            row.append(value)
        grid.append(row)
    return dict(
        coverage=round(100 * covered / (nx * ny), 1),
        cells=grid,
        target=rules.threshold,
        weakest=min(map(min, grid)),
        band=rules.band,
        eirp=rules.eirp,
        exponent=rules.exponent,
    )


def build(site, office, plan):
    hw, rules, name = site["hardware"], office.physical, site["name"]
    components = ["Edge router · assumed 1U"]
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
    if hw["aps"] and not site["floor"]:
        plan["warnings"].append(name + " · Add floor dimensions for RF and AP cable estimates.")
