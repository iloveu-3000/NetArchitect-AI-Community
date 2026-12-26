# Changelog

## 1.0.0

- The stable release covers local office network planning with engineer review. It includes guided inventory entry, IPv4 and optional IPv6 plans, draft configuration checks, diagrams, virtual lab reports and private PDF and Excel handovers.
- The rc.3 build completed 24 uninterrupted hours of isolated HTTP testing across 100 fictional inventories. All 4,317 requests passed with zero restarts. Only version labels and release documentation changed for 1.0.0.
- Before sharing an existing project, recalculate it and recheck the design. The planner version is part of the design fingerprint, so earlier lab reports need a new run.
- No physical devices or customer deployments were tested. Use the [pilot guide](docs/pilot.md) for site surveys, equipment checks and acceptance.

## 1.0.0-rc.3

- Added a guided office form, 100 editable example plans, project search, dark mode and an in-app guide. The private engineering ZIP now includes PDF and Excel summaries.
- Added a two-node tagged VLAN packet test. Added release-only monitoring that checks every local HTTP sample over a continuous 24-hour window. Short stress tests do not count as release qualification.
- Added request concurrency limits, login input controls, privacy headers and automated dependency inventories and audits.


- Added 100 fictional office inventories, nine rejection cases and independent arithmetic checks. Repeatable generated tests cover 10,000 distinct address demands and additional lease and power boundaries.

## 1.0.0-rc.2

- Added per-project model checks for generated access trunks, ports, guest IPv4 rules, addressing, DHCP, WAN advertisements and alternate paths. Hard limits now appear in the audit counter.
- The isolated packet lab accepts a private dual-stack paired project and branch number. The dashboard checks the report against design, branch and expected probes. Access to Docker remains outside the web service. Field acceptance stays separate.

## 1.0.0-rc.1

- Added a Windows launcher and a local self-check for the dashboard, example plan, physical paths, project assignments, private and customer exports, unfilled evidence and encrypted recovery.
- Stored the planner version with new calculations. Before issuing a new customer proposal from a saved project, open the latest revision, recalculate older plans and resolve changes. Historical engineering archives remain available.
- Candidate for controlled evaluation. Physical vendor equipment, field surveys, supplier records and customer acceptance still require independent evidence. See the [pilot guide](docs/pilot.md).

## 0.9.0

- Added a pilot report on saved revisions. It checks recalculation, revision currency, independent approval, named equipment, field outcomes and the entire supplier request, including tax, stock and expiry.
- Added evidence groups for edge, wireless, security, core and distribution equipment. Re-export the checklist after upgrading. The design fingerprint includes the software version.
- Added an isolated browser test covering two accounts, membership, review, approval and missing evidence. See [the pilot guide](docs/pilot.md) for the real-world checks still outstanding.

## 0.8.0

- Added persistent per-project membership, operator grants, revocation and authenticator codes. Back up before enabling membership. Existing projects initially have no assignments.
- Added encrypted, size-limited database snapshots. Restore checks integrity and creates a new file without live sessions. Keep the key separate. The working database and exports still need encrypted storage.

## 0.7.0

- Reserved and audited /127s for the routed edge crosslinks. BIRD checks IPv4 and IPv6 gateway-to-gateway reachability over both paths during link withdrawal and recovery. The optional JSON report records successful probes and verification durations.

## 0.6.0

- Added independent supplier comparison across eight currencies, exact item and quantity matching, stock checks, first-year costs and downloadable internal comparisons.
- Added computed architectural alternatives and included critical link counts in the review evidence. No provider call is needed to compare alternatives.

## 0.5.0

- Added wireless throughput sizing, survey correction and an optional placement search. Compare a suggested AP move before recalculating the design.

## 0.4.0

- Added draggable LAN diagrams, failure scenarios, port details, VLAN counts and export to SVG or editable draw.io XML. Diagram positions last for the current view.
- The browser test now parses both downloads and checks a gateway path after loss of a core switch.

## 0.3.0

- Added campus and collapsed-core layouts alongside the original branch layout. Per-site port schedules and physical path checks cover each interconnect and upstream switch.
- Added 16 selectable models and two reference routers alongside 21 access switch models. The planner checks band, power, rack, budget, optics and firewall capacity.
- Added a fictional mixed office example, engineering schedules and a searchable dashboard. Recalculate older plans in a new revision to include the new checks.

## 0.2.0

- Added dual-stack address planning, protected IPv6 prefixes, paired HSRPv2 edge drafts, distinct routed paths and optional external DHCP relay.
- Expanded the catalogue to 21 unique switch models. Added optional HTTPS retrieval of a dated five-line SGD offer and explicit price review.
- Added a channel plan, interference and signal layers, and a private field checklist with measurement error, equipment and customer feedback checks.
- Added a four-router Docker lab, browser regression checks, configurable Gemini model selection and bounded provider responses.
- Existing saved designs remain historical records. Back up the data volume before upgrading. Recalculate as a new revision before submitting older work for approval. New planning fields and checks change the calculated output.
- Real supplier access, vendor platform tests and field measurements remain site-specific prerequisites. No device rollout is included.

## 0.1.0

First public community release for office planning. Includes a local dashboard and command line, structured inventory import, reviewed brief extraction, multi-site IPv4 planning, switch and power sizing, preliminary coverage, separate engineering and customer handovers, and optional revision review.

### Changes from the earlier planning model

- Growth rounds up once per device group across IP allocation, DHCP, switch ports and wireless capacity.
- Internal DNS servers are protected from allocation. Missing DNS for dynamic clients blocks customer handover.
- Prices in the customer proposal require an unexpired imported quote. Engineering outputs retain cost assumptions.
- The public application contains no classroom controllers, SSH collector, automatic device changes or inherited project database.
