"""Requirements are separate from generated outputs. No input is a device command."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator


class Form(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True, allow_inf_nan=False)


Label = Annotated[
    str, StringConstraints(min_length=1, max_length=70, pattern=r"^[\p{L}\p{N}][\p{L}\p{N} .,'&()/_-]*$")
]
Price = Annotated[float, Field(gt=0, le=1000000)]
Vlan = Annotated[int, Field(ge=2, le=4094)]


class Item(Form):
    name: Label
    kind: Literal["wired", "wireless", "phone", "printer", "powered"]
    count: int = Field(ge=1, le=5000)
    watts: int = Field(default=0, ge=0, le=30)

    @model_validator(mode="after")
    def power(self):
        if (self.kind in ("phone", "powered")) != bool(self.watts):
            raise ValueError("Set 1 to 30 W for each phone or powered device. Other connections use 0 W.")
        return self


class Department(Form):
    name: Label
    items: list[Item] = Field(min_length=1, max_length=20)
    vlan: Vlan | None = None
    isolated: bool = False


class Site(Form):
    name: Label
    block: str = Field(default="", max_length=24)
    growth: float = Field(default=25, ge=0, le=300)
    mbps: int = Field(default=300, ge=1, le=1000)
    min_aps: int = Field(default=0, ge=0, le=100)
    avoid_vlans: list[Vlan] = Field(default_factory=list, max_length=128)
    departments: list[Department] = Field(min_length=1, max_length=32)


class Catalog(Form):
    router500: Price = 680
    router1000: Price = 1100
    switch24: Price = 930
    switch48: Price = 1650
    ap: Price = 240
    clients_per_ap: int = Field(default=25, ge=5, le=80)
    ap_watts: int = Field(default=20, ge=1, le=30)
    reserve: int = Field(default=20, ge=0, le=100)

    @model_validator(mode="after")
    def price_precision(self):
        for price in (self.router500, self.router1000, self.switch24, self.switch48, self.ap):
            if price != round(price, 2):
                raise ValueError("Use SGD prices with at most two decimal places.")
        return self


class Brief(Form):
    name: Label
    customer: Label
    brief: str = Field(default="", max_length=2500)
    block: str = Field(min_length=1, max_length=24)
    reserved: list[Annotated[str, StringConstraints(max_length=24)]] = Field(
        default_factory=list, max_length=64
    )
    sites: list[Site] = Field(min_length=1, max_length=12)
    catalog: Catalog = Field(default_factory=Catalog)
    budget: int = Field(default=0, ge=0, le=100000000)


class Save(Form):
    project: Brief
    previous: int = Field(ge=0, le=1000000)
    project_id: int | None = Field(default=None, ge=1)
