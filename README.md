# NetArchitect AI Community

[![Checks](https://github.com/iloveu-3000/NetArchitect-AI-Community/actions/workflows/checks.yml/badge.svg)](https://github.com/iloveu-3000/NetArchitect-AI-Community/actions/workflows/checks.yml) · [MIT license](LICENSE) · [Release notes](CHANGELOG.md) · [Contributing](CONTRIBUTING.md)

**Turn an office inventory into a checked IPv4 and optional IPv6 plan, equipment estimate and customer proposal.** Run locally from a browser or terminal. The calculations work without an AI account, cloud connection or access to network devices.

![Multi-site office network design for the fictional Meridian Freight example](docs/design.png)

**1.0.0 · Stable release for local office planning with engineer review.** Testing used synthetic inventories and virtual labs. Physical equipment and customer sites remain unverified. See [the release checks](docs/release.md). Use the [pilot guide](docs/pilot.md) to compare a saved revision with named hardware, field measurements, supplier stock and independent approval. The application does not connect to or configure production equipment.

## First project

1. Select **Guided setup**. Enter the office, private block and approved DNS resolver. Count each connected device separately. To practice without company information, choose **Explore 100 examples → Campus → Example 98**.
2. Review growth, phone power, guest isolation, the hub, branch circuits and existing networks. Set a suitable rack size. Confirm the assumptions and calculate.
3. In **Design**, check blockers first. Try a link outage in **Topology**, examine costs in **Compare**, then open **Virtual lab**. A review item still needs an engineering decision.
4. Under **Review & export**, keep the engineering ZIP private. It contains the PDF, Excel workbook, source project and generated drafts. The separate proposal is a printable HTML file. Only share it after checking its contents.
5. Use **Team sign in** for revisions, search and independent approval. Use the sun or moon button to change the local theme. **How to use** opens the short guide.

![Fictional campus example picker in dark mode](docs/examples.png)

## Validate a new design

Open **Design → Virtual lab**. The model reads the planner's own generated drafts, models WAN costs and screens individual link cuts. It does not simulate a vendor operating system. Check assumptions under Review. Hard limits block proposals. The engineering ZIP includes `virtual-validation.json`.

For a separate four-router packet test, export your reviewed project to a private folder. Use paired gateways, IPv6 and at least two sites. From a native checkout with the Python requirements installed and Docker running, execute

```sh
docker build -t na-community-bird:local labs
python -m labs.failover --project ../project.json --branch 2 --report ../lab-2.json
```

Select the same branch and import its report under Virtual lab. Repeat for each branch. A report match checks consistency, not authenticity. BIRD tests both IP families. The optional FRRouting image tests IPv4 routing and direct IPv6 peers. The exercise uses planned transit addresses and costs. VLAN, DHCP, ACL and NAT behavior are outside the packet test. Keep reports private.

### Independent checks and limits

Use `python -m enterprise.scenarios 98 ../office.json` to generate a fictional project for import. Numbers 1–20 are small offices, 21–40 regional offices, 41–55 branch networks, 56–65 schools, 66–75 hotels, 76–85 warehouses, 86–90 clinics and 91–100 campuses. These inventories are test cases, not evidence of adoption or regulatory approval.

A tagged trunk exercise works for any valid site. Build the same lab image, then run `python -m labs.vlan --project ../project.json --site 1 --report ../vlan-1.json`. It tests a synthetic endpoint on each VLAN and one gateway withdrawal and recovery. It does not execute vendor switch commands.

For a repeatable performance check run `python -m enterprise.endurance --runs 1000`. Add `--web` to exercise a local guest test instance on port 8060, or `--hours 24` for paced testing over a day on a machine that stays awake. Keep outputs private. This optional load test cannot qualify a stable release. The capacity fixture exercises 12 sites, 384 departments and 4,608 wired clients. It does not cover every possible combination of wireless and physical options.

## Plan a campus

Import [the campus example](examples/campus.json) under **Brief → Open a saved design**. Check the per-site architecture and searchable hardware catalogue in Requirements. Calculate and open **Design → Topology** for the port map and single-failure analysis. The [campus guide](docs/campus.md) explains limits, assumptions and manufacturer sources.

![Fictional campus after a core switch failure](docs/topology.png)

Under **Design → Topology**, trace an access switch, remove a device or link, and download an SVG or editable draw.io diagram. Dragged positions last for this view. VLAN counts include AP trunks carrying the WLAN. Green paths show a possible physical route after convergence.

For **Wi-Fi**, enter both tested per-AP goodput and peak client Mbps to size by load. Enter a survey correction only if derived from comparable measurements. **Suggest an AP move** checks nearby positions for up to 12 APs, evaluates up to six finalists on the full sample grid and offers a move only if joint coverage improves without reducing signal coverage. Review the mounting location, cable run and overlap before applying. Verify improvements with independent measurements.

### Compare design and procurement options

In **Design → Compare**, rank alternate layouts at the selected site by single-link risks, cost and rack space. A split VLAN counts as a risk even if each half can reach a router. All sites retain their existing router count. Enable paired gateways in Requirements to evaluate redundant alternatives.

The same tab generates a whole-project request. Keep every item and quantity unchanged. Enter the same supplier, reference, issue date, expiry, currency, SGD per currency unit and tax percentage on each row. Supply a positive equipment price and available quantity. Enter zero for any included services with no separate charge. Compare up to four CSVs. SGD, USD, EUR, GBP, MYR, THB, AUD and JPY are accepted. Enter agreed exchange rates and tax assumptions. Confirm these with the supplier. The separate internal comparison ranks reported stock first and then first-year cost. Saving a comparison never changes the design estimate or customer document.

## Start in Docker

Install Docker with Compose v2. On Windows, start Docker Desktop with Linux containers. Extract the Community ZIP into its own folder. For a new installation double-click `Start-NetArchitect.cmd`. It builds the local app, runs a self-check with temporary fictional data and displays the browser address.

**Upgrading an existing installation?** First [back up and verify recovery](docs/operations.md). Keep the same Compose project name and data volume. Launching from a differently named folder may create a separate empty library. Keep historical records private. To prepare a new proposal, open the latest saved revision, check Requirements, recalculate and save a new revision.

For a terminal installation run

```sh
git clone https://github.com/iloveu-3000/NetArchitect-AI-Community.git
cd NetArchitect-AI-Community
docker compose up -d --build --wait
```

Run `docker compose exec -T planner python -m enterprise.doctor --web` to check the installed software. The command uses only a temporary database. It does not read your library, contact providers or validate physical devices. For native command-line installations use `python -m enterprise.doctor`.

Open [http://127.0.0.1:8060](http://127.0.0.1:8060/). The first build downloads dependencies. The app binds to your own computer. Stop it with `docker compose down`. Keep the named volume if you have saved projects.

### Try a complete office handover

1. On **Brief**, choose **Load example → Read brief locally**. Alternatively, import the [example inventory CSV](examples/office-inventory.csv). With the CSV, enter Meridian Freight, Singapore offices, the private block `10.42.0.0/16` and the fictional DNS server `10.42.255.53`.
2. Under **Requirements**, check devices and watts per powered device. The first site is the hub. Enter occupied CIDRs, unavailable VLANs, actual DNS servers and WAN speeds. Confirm the assumptions and click **Calculate design**.
3. Open **Design → Addressing**. Sales has 25 laptops, 25 phones and two printers. At 25% growth those groups need 32 + 32 + 3 = 67 endpoint addresses. With a gateway the LAN needs 68 usable addresses, which fits a /25. Growth rounds up independently for each device group.
4. Check that the full example forecasts **178 endpoints from 140 today**, two switches and six APs. Under **Checks**, review subnet separation, DHCP capacity, VLANs, equipment arithmetic and port power. An automatic pass only checks the calculated design.
5. Under **Equipment**, compare the selected switch with the other port size. For real prices, return to **Requirements → Supplier quote**, download the template and fill in a current supplier offer. Recalculate after any change.
6. Under **Review & export**, keep the full engineering ZIP private. Extract the separate customer ZIP, review the HTML and print to PDF if needed. Sample prices stay out of the customer document.

![Brief input, CSV import and saved project entry points](docs/start.png)

### Rehearse a redundant office design

Open **Brief → Open a saved design** and choose [paired-office.json](examples/paired-office.json). Review the requirements and calculate. The same 140 devices now have two routers per site and separate primary and backup links. Verify the Sales virtual IP, both physical gateway addresses and the first DHCP lease under **Addressing**. Check **Wi-Fi** for weak spots and **Field review** for missing evidence.

The [engineering guide](docs/engineering.md) covers the four-router failover lab, channel planning, external DHCP servers, supplier prices and field checks. This version supports engineering review and controlled pilots. Physical devices and real customer sites need independent validation.

## Bring your own inventory

Use UTF-8 CSV with the exact header from the template. Keep one row per device group and one consistent spelling per site and department.

| Column | What to enter |
|---|---|
| site, department, device | Distinct names such as West Office, Finance and Desk phones |
| kind | `wired`, `wireless`, `phone`, `printer` or `powered` |
| count | Current devices in this group, excluding growth and gateways |
| watts | Per-device draw from 1 to 30 for phone or powered. Use 0 for other kinds |
| vlan | Optional explicit VLAN ID. Repeat it across all rows in that department or leave all blank |
| isolated | `yes` for a proposed outbound company-space block, otherwise `no` |
| growth_percent, wan_mbps | Numeric percentage and Mbps, identical on all rows for a site |

The first row sets the hub. Keep existing allocations in the occupied CIDR field. Internal DNS hosts inside the company block are protected automatically. Use **Open a saved design** with `project.json` from the engineering archive to edit an independent copy.

## What the engineer receives

| Output | Use |
|---|---|
| `design-checks.csv` | Review passed checks, blockers and assumptions |
| `addresses.csv`, `reservations.csv` | Compare VLANs, subnet boundaries, gateways, printer reservations and DHCP capacity |
| `gateways.csv`, `ipv6.csv` | Check paired gateways and IPv6 assignments when selected |
| `design-review.pdf`, `engineering.xlsx` | Private printable plans and spreadsheet with quantities, estimates, addressing and findings |
| `virtual-validation.json` | Model checks for the current calculation |
| `channels.csv`, `field-evidence.json` | Review radio reuse on modeled floors and collect private field observations |
| `ports.csv`, `rack.csv`, `cables.csv` | Review switch allocation, growth reservations, rack occupancy and unmapped runs |
| `hardware.csv`, `BOM.md` | Review equipment quantities and SGD cost assumptions |
| `floor.csv`, `rf-samples.csv` | Inspect AP placement and estimated signal at sample points |
| `HLD.md`, `LLD.md`, `MOP.md`, `UAT.csv` | Review architecture, implementation details, change steps and acceptance tests |
| `drafts/`, `labs/` | Review Cisco IOS-style and Junos ELS drafts, GNS3 VLAN exercises and Cisco Modeling Labs reference files |
| `project.json`, `evidence.json` | Preserve private inputs, calculated results and review history |

### Limits to consider before you quote

- Plan up to 12 sites with one private IPv4 block, one hub and one rectangular floor per site. Allow dedicated phone ports and at most eight access switches per wiring zone. Two WAN paths share one router unless you select paired edges. A shared access switch or power feed can still fail.
- The access catalogue uses 21 distinct switch models across [Cisco Catalyst 9200 and 9200L](https://www.cisco.com/c/en/us/products/collateral/switches/catalyst-9200-series-switches/nb-06-cat9200-ser-data-sheet-cte-en.html), [Catalyst 9300L](https://www.cisco.com/c/en/us/products/collateral/switches/catalyst-9300-series-switches/nb-06-cat9300-ser-data-sheet-cte-en.html) and [Juniper EX3400](https://networkingdocs.hpe.com/documentation/us/en/hardware/ex3400/topics/topic-map/ex3400-power-system.html) power ratings. Check the supply, uplinks and exact part numbers. Edge and AP pricing uses editable role prices even when you select specific models. Use a supplier CSV or an operator-configured HTTPS price feed. Confirm stock, support and orderable bundles with a supplier.
- To try floor planning, import [this fictional project](examples/meridian-studio.json). Use **Design → Wi-Fi** to overlay a cropped image, trace walls and move APs. The floor image stays in the current view. The design retains coordinates. Predicted coverage uses log-distance loss plus traced wall attenuation. Measure interference, coverage and cable routes on site.
- WAN links and policies express design intent. Verify optics, STP, routing, firewall rules, DNS, NAT and availability separately. Test drafts in an authorized lab. This app cannot push changes to devices. CML requires compatible licensed images. No vendor software is bundled.

## Command line

Use Python 3.12–3.14. Create and activate a virtual environment, then install the requirements. Use the activation line for your shell.

```sh
python -m venv .venv
# Linux or macOS
source .venv/bin/activate
# PowerShell instead
# .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m enterprise.cli examples/meridian-studio.json
```

Review the results. Use a fresh output directory for each export.

```sh
python -m enterprise.cli examples/office-inventory.csv --company "Meridian Freight" --name "Singapore offices" --block 10.42.0.0/16 --dns 10.42.255.53 --reserve 10.42.150.0/24 --reviewed --out out/office-r1
```

The CLI prints a JSON summary and exits with code 2 on invalid input or blocking findings. A successful reviewed export writes `engineering.zip`, `proposal.zip` and `plan.json`. The CLI never overwrites an existing output directory. Keep customer files outside the checkout.

## Optional local review accounts

The default installation allows unsigned calculation and export. Saving revisions and recording approvals require local accounts. For a shared trusted workstation, set `NA_TEAM=1` in a local `.env` file before starting Compose. Create each account through its private prompt.

```sh
docker compose exec planner python -m enterprise.accounts engineer planner1
docker compose exec planner python -m enterprise.accounts reviewer reviewer1
```

Sign in as the engineer, save the project and submit it. A reviewer can compare revisions, comment, return or approve a design. Approval records a design decision. It does not authorize installation. By default signed-in accounts share a library. For individual assignments, use the persistent project restriction option. See [project access, authenticator enrollment and encrypted recovery](docs/operations.md) and [security guidance](SECURITY.md).

## Optional AI and privacy

The local English reader recognizes explicit device counts and common brief patterns. Check any omitted or ambiguous requirements. The offline assistant ranks calculated findings. The optional Gemini integration can extract a brief or rank findings. It is **off by default** and the supplied Compose service passes no API keys. For an intentional native installation set `NA_ENABLE_GEMINI=1` and `GEMINI_API_KEY` in the server environment, then sign in as an engineer. Each request requires confirmation, may incur charges and sends the brief or question with computed summaries. Never submit protected customer information without authorization. Earlier fictional provider tests covered extraction and advice. Offline release checks make no live provider requests. Availability depends on model access, credentials and quota. See the [provider setup](docs/engineering.md) before enabling outbound requests.

## Build and contribute

Use Node.js 24 with npm for a native web build. With the Python environment active, run

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
npm --prefix frontend ci --ignore-scripts
npm --prefix frontend test
npm --prefix frontend run build
python -m enterprise.server
```

Bug reports with a small, fictional failing inventory and expected calculations are especially welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md). This community project is independent of the hardware vendors named in the catalogue.
