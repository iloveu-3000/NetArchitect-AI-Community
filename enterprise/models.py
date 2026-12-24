from datetime import date
from ipaddress import AddressValueError, IPv4Address
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, field_validator, model_validator

from designer.models import Brief, Form, Label, Save, Site
from enterprise.physical import Physical
from enterprise.supply import Offer, profile


class Office(Site):
    length: int = Field(default=0, ge=0, le=500)
    width: int = Field(default=0, ge=0, le=500)
    area_per_ap: int = Field(default=100, ge=10, le=500)
    physical: Physical = Field(default_factory=Physical)
    positions: dict[str, list[float]] | None = Field(default=None, max_length=384)

    @model_validator(mode="after")
    def floor(self):
        if bool(self.length) != bool(self.width):
            raise ValueError("Enter both floor dimensions or leave both at zero.")
        self.physical.check_bounds(self.length, self.width)
        if self.positions:
            for key, coords in self.positions.items():
                if len(coords) != 2:
                    raise ValueError("Specify an x and y coordinate for each access point.")
                x, y = coords
                if not key.isdigit() or not (0 <= x <= self.length and 0 <= y <= self.width):
                    raise ValueError("Check placement against the floor bounds.")
        return self


class Project(Brief):
    edition: Literal[4] = 4
    series: str = Field(default="", max_length=16)
    offer: Offer | None = None

    def power_limits(self):
        return tuple(p["poe"] for p in profile(self.vendor, self.series)["parts"])

    sites: list[Office] = Field(min_length=1, max_length=12)
    vendor: Literal["Cisco", "Juniper"] = "Cisco"
    backup: bool = False
    dns: list[Annotated[str, StringConstraints(max_length=15)]] = Field(
        default_factory=list, max_length=4
    )
    quote: Label | None = None
    quoted_on: str = Field(default="", max_length=10)
    acknowledged: bool = False

    @field_validator("dns")
    @classmethod
    def usable_dns(cls, values):
        for value in values:
            try:
                ip = IPv4Address(value)
            except AddressValueError:
                raise ValueError("Enter DNS servers as IPv4 addresses, for example 10.42.0.53.") from None
            if (
                ip.is_multicast
                or ip.is_unspecified
                or ip.is_loopback
                or ip.is_link_local
                or ip.is_reserved
            ):
                raise ValueError(f"{value} cannot be used as a DNS server.")
        if len(set(values)) != len(values):
            raise ValueError("List each DNS server once.")
        return values

    @model_validator(mode="after")
    def check_source(self):
        selected = profile(self.vendor, self.series)
        if self.offer:
            if (self.quote, self.quoted_on) != (self.offer.reference, self.offer.issued):
                raise ValueError("The supplier reference or date has changed.")
            if any(
                getattr(self.catalog, key) != price for key, price in self.offer.prices(selected).items()
            ):
                raise ValueError("Detach the imported quote before editing its prices.")
        if bool(self.quoted_on) != bool(self.quote):
            raise ValueError("Include both an equipment quote reference and its date.")
        if self.quote:
            if date.fromisoformat(self.quoted_on) > date.today():
                raise ValueError("Check the quote date.")
        return self


class Revision(Save):
    project: Project


class RequestText(Form):
    text: str = Field(min_length=3, max_length=2500)
    consent: bool = False


class Review(Form):
    action: Literal["submit", "withdraw", "approve", "return"]
    note: str = Field(min_length=10, max_length=800)
