# Engineering guide for local network planning

Use this workflow for a new office proposal and an engineer-supervised pilot. Work from the customer’s approved inventory and reserved address list. Keep the internal ZIP and field files private.

## 1. Reproduce the paired-office plan

Start the [dashboard](../README.md) or use a Python environment with the repository requirements installed.

```sh
python -m enterprise.cli examples/paired-office.json --reviewed --out out/paired
```

The fictional two-site company has 140 devices now and 178 after growth. The paired design has four edge routers, two switches and six APs. Its sample hardware subtotal is SGD 6,740. The two extra routers account for SGD 1,360 of that subtotal. Prices are illustrative.

| Sales allocation | Expected value |
|---|---|
| Current and forecast endpoints | 52 and 67 |
| IPv4 LAN | `10.42.0.0/25` |
| Virtual gateway | `10.42.0.1` |
| R1 and R2 | `10.42.0.2` and `10.42.0.3` |
| Printers including growth | `10.42.0.4` through `10.42.0.6` |
| First dynamic address | `10.42.0.7` |

In the dashboard, use **Requirements → Pair edge routers at every site**. R1 connects to the first switch. R2 connects to the second uplink of the last switch. The switch chain remains a failure domain. Check the actual port identifiers and optics. A chain break can partition a VLAN. Test for dual-active gateway behavior, upstream tracking, split paths and independent power before relying on redundancy.

For multiple offices the planner reserves two /30 WAN links per branch, plus one /30 routed crosslink per site. R1 uses the primary path with OSPF cost 10. R2 uses cost 100. The crosslink costs 5. The WAN drafts assume separately provisioned protected tunnels. Check routing, MTU, underlay independence and policy on both paths.

**DHCP continuity.** By default, only R1 owns the local pools. A working virtual IP does not guarantee new leases during failure. For an existing resilient DHCP service, enter two different private IPv4 addresses under **External DHCP pair** or use `dhcp_servers` in the project JSON. Both routers then relay DHCP requests and neither hosts local pools. The planner protects server addresses inside the company block. Provision synchronized scopes externally with the planned exclusions, DNS and virtual gateway. Confirm relay return routes including guest VLANs, restrict UDP helper protocols, and test both server and router failure. A second server address alone cannot synchronize leases.

**IPv6.** Use `--ipv6` and repeatable `--reserve6` on the CLI or the IPv6 fields in Requirements. Provide an aligned /32 through /56 inside `2000::/3` or `fd00::/8`. Confirm the prefix is actually assigned to you. Any occupied range excludes the entire enclosing /56. Sites receive /56s in project order. VLANs receive /64s in numeric VLAN order. The inter-site links use /127s in a dedicated additional /56. Review changes after reordering sites or VLANs. ULA space is for private routing. Replace documentation prefixes and example addresses. IPv6 is a reservation plan. Verify router advertisements, resilient default routes, DNS, ICMPv6 and firewall parity independently. Hold guest activation until controls have been tested.

## 2. Test a path failure without customer equipment

The optional test uses the fixed fictional project, Docker with Linux containers, IPv6 and VXLAN support, and the Python dependencies installed above.

```sh
docker build -t na-community-bird:local labs
python -m labs.failover
```

The test creates four temporary routers on an internal bridge. Virtual links carry the planned /30 and /127 addresses. It checks both IPv6 peer links. With BIRD it then checks IPv4 OSPF and IPv6 OSPFv3 forwarding from the hub to the branch before, during and after a primary link outage. Look for eight PASS lines. The optional FRRouting path checks IPv4 OSPF and the two IPv6 peer links. Add `--report lab-result.json` for a new success report. Verification times include polling and ping duration. It verifies the next hop and a round-trip probe for each IPv4 state. It removes its containers and bridge on exit.

A compatible FRRouting image can be tested with `python -m labs.failover --frr --image YOUR_LOCAL_IMAGE`. It must already contain iproute2, ping, vtysh, zebra and ospfd able to start with the container’s default capabilities plus NET_ADMIN. Some distributions require broader privileges. Use the included BIRD build in that case.

Both implementations passed locally. This exercise tests the calculated addresses and route preferences using Linux routing software. It does not emulate Cisco HSRP, Junos, DHCP failover, IPsec, AP firmware, throughput or vendor-specific IPv6 behavior. For licensed Cisco Modeling Labs, the engineering ZIP includes a separate LAN trunk exercise. Paired sites include a second router. Check image support independently.

## 3. Check switch selection and pricing

The catalogue has 13 profile choices covering 21 unique Cisco and Juniper switch models. It uses single-supply PoE budgets. The source link beside each profile opens the applicable manufacturer sheet.

| Series | Modeled power available for 24 and 48 ports |
|---|---|
| Catalyst 9200L data only | 0 and 0 W. Powered endpoints require another profile |
| Catalyst 9200L and modular 9200 PoE+ | 370 and 740 W, or 370 W on both for PL |
| Catalyst 9300L | 505 and 505 W, or 890 W on the 48PF |
| EX3400 | 370 and 740 W |

Modular 9200 pricing assumes the C9200-NM-4G uplink is included in each bundle. Verify quoted SKUs, number of power supplies, transceivers, software, licenses and available power on the exact installed hardware. Edge and AP pricing uses generic roles. Quotes in the app use SGD. Stock and support status require supplier confirmation.

Use **Requirements → Supplier quote → Quote template** for manual quotes. For the optional live adapter, an operator must have a trusted supplier or procurement gateway serving one current UTF-8 CSV per profile. For the default family the request is `GET /prices/4G.csv` when the configured base ends in `/prices`. The catalogue code is the only project selection sent. Use HTTPS on port 443 and an optional bearer token. No URL parameters, embedded credentials or redirects are accepted. Limit files to 16,000 bytes. Use the template header and exactly one row per role.

```csv
supplier,reference,issued,expires,currency,slot,sku,unit_price
```

The five roles are `switch24`, `switch48`, `router500`, `router1000` and `ap`. Both switch SKUs must match the selected family. Repeat the same supplier, quote reference and ISO issue and expiry dates in every row. Prices must be positive with at most two decimals. A supplier with a different API needs a gateway that produces this format.

Sign in as an engineer. Select **Fetch supplier prices**, inspect every SKU and date and choose **Apply all five prices**. Recalculate and save a new revision. A failed request leaves prior prices intact. Supplier checks used a simulated HTTPS response. No distributor account or current commercial prices were available.

## 4. Opt in to external services

Offline use is the default. Configure only the desired environment variables in the server process. Use a secret manager and leave unrelated keys unset. For Docker, the following command explicitly passes the configured provider variables into the container.

```sh
docker compose -f compose.yaml -f compose.providers.yaml up -d --build --wait
```

| Variable | Purpose |
|---|---|
| `NA_SUPPLIER_URL` | Trusted HTTPS catalogue base URL |
| `NA_SUPPLIER_TOKEN` | Optional supplier bearer token |
| `NA_ENABLE_GEMINI` | Set to `1` to enable engineer-confirmed Gemini calls |
| `GEMINI_API_KEY` | Local Google API credential |
| `NA_GEMINI_MODEL` | Optional model ID. Default `gemini-3.1-flash-lite` |

The provider receives the submitted brief for extraction, or the question and six computed summaries for ranking. Check authorization before sending anything. Each action makes one request without automatic retry. Review any error and use the local reader or local review if needed. Two live fictional tests returned two offices and 140 devices, then prioritized resilience and wireless for a question about those topics. Model answers may vary. Calculations and approval decisions remain local.

## 5. Compare the radio model with measurements

Under **Requirements**, set floor dimensions, transmit EIRP, band, noise floor and wall losses. Use only locally permitted channels for the selected band. Defaults are candidate channels for a preliminary 20 MHz study. The model assigns channels in AP order by minimizing received power from earlier co-channel APs. Under **Design → Wi-Fi**, switch between strongest signal and co-channel SINR. The latter combines the configured noise floor and other same-channel signals in linear power units.

The model samples up to 40 × 32 points. Joint coverage requires signal and SINR to pass. Dual coverage counts points that hear two APs above the signal threshold. The example HQ reaches 94.9% joint coverage, so its warning deserves review even with all design checks passing. A two-dimensional log-distance estimate cannot certify roaming, capacity, wall materials, external interference, reflections, antenna patterns or regulatory compliance. Use a professional survey for acceptance.

## 6. Record field evidence and customer feedback

1. Download **Design → Field review → Download field checklist** or extract `field-evidence.json` from the engineering ZIP. Preserve the fingerprint and device IDs. A different calculation or software version may require a fresh form.
2. Enter `measured_on` as YYYY-MM-DD and a non-sensitive `witness_ref`. For each actual switch record model, firmware, access port count, working uplinks and total usable PoE budget in watts after accounting for PSU redundancy. Confirm the firmware and optics independently.
3. Add readings from the strongest planned AP on the modeled band at each location. Coordinates use metres from the upper left, with y increasing downwards. The array below illustrates the format with synthetic values.

```json
[
  {"site": 1, "x": 3, "y": 2, "strongest_dbm": -63},
  {"site": 1, "x": 9, "y": 7, "strongest_dbm": -59},
  {"site": 1, "x": 18, "y": 11, "strongest_dbm": -66}
]
```

4. Supply at least three distinct samples per wireless floor to run the basic comparison. Take enough measurements for the actual site. Follow up on any weak sample or a mean absolute prediction error above 6 dB. These screening thresholds do not establish compliance with a survey standard.
5. Keep each test `pending` until witnessed, then use `pass` or `fail`. Record `customer` as `pending`, `changes requested` or `accepted` and add sanitized `feedback`. Retain the signed originals in the customer’s own records.
6. Choose **Check completed JSON** and save the resulting report, or run the command below. Exit code 3 indicates follow-up, 2 indicates an input problem and 0 indicates a complete record for engineering review.

```sh
python -m enterprise.cli examples/paired-office.json --reviewed --field out/paired/field-evidence.json
```

The application checks consistency and completeness. It cannot authenticate a witness or issue installation approval. Field submissions are processed on the local server and stay outside the customer proposal. Secure all downloaded files. Never attach real records to a public issue.
