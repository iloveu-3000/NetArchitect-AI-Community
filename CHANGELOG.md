# Changelog

## 0.1.0

First public community release for office planning. Includes a local dashboard and command line, structured inventory import, reviewed brief extraction, multi-site IPv4 planning, switch and power sizing, preliminary coverage, separate engineering and customer handovers, and optional revision review.

### Changes from the earlier planning model

- Growth rounds up once per device group across IP allocation, DHCP, switch ports and wireless capacity.
- Internal DNS servers are protected from allocation. Missing DNS for dynamic clients blocks customer handover.
- Prices in the customer proposal require an unexpired imported quote. Engineering outputs retain cost assumptions.
- The public application contains no classroom controllers, SSH collector, automatic device changes or inherited project database.
