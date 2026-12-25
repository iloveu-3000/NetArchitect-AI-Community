# Campus planning

A fictional freight company is adding 64 wired workstations at its main office. The site needs two paths from each access switch and an existing pair of DHCP servers. The smaller warehouse keeps its branch layout.

1. Import [campus.json](../examples/campus.json) under **Brief → Open a saved design**.
2. In Requirements, select each site. The hub uses three tiers. Try the two-tier option and compare switches, optics, management addresses, rack units and price.
3. Check equipment and edit the example rates. A named AP sets a conservative switch-side reservation of 16 W for the U6 models or 30 W for the U7 Pro. Device draw and PoE reservations differ.
4. Inspect **Topology**. Follow an access switch to its gateway, then check the path after one link is lost. The physical test assumes working spanning tree and gateway failover. It cannot prove protocol state, performance or uptime.
5. Review interconnects.csv, switching-inventory.csv, failure-analysis.csv and the switching intent in the engineering ZIP. Check interface names and modules before staging.

Run `python -m enterprise.cli examples/campus.json --reviewed --out out/campus-r1` for the same result.

## Design decisions

- Branch mode chains access switches. Collapsed mode uses C1 and C2. Three-tier mode adds D1 and D2. Both redundant layouts require paired edge routers. Access switches have independent 1G trunks to each upstream chassis. Routed VLAN gateways stay on the edge. The planner models a single switching domain and floor per site.
- Each backbone pair uses two 10G members of a local LACP bundle. Plan spanning-tree roots and test blocked paths. Never bundle across independent chassis. The switching intent is a schedule. Device-specific core and distribution commands require separate staging.
- Check the longest 10G span against a 300 m OM3 or 10 km OS2 ceiling. Confirm loss and module compatibility. One optic is counted per 10G link end. Budget 1G handoffs separately. Validate aggregate rack demand against each closet.
- A selected firewall is a provisional perimeter quantity and throughput check per surviving device. Provision synchronization, routes, policies, power and subscriptions separately. The modeled WAN remains limited to 1 Gbps. Named routers and APs use the existing role prices. Verify licences, current support dates and orderable SKUs before purchase.

## Manufacturer references

The catalogue adds these profiles to the original 21 access models. Vendor benchmarks use different workloads. Review the exact SKU and firmware for the target environment.

| Model and source | Role | Reference |
|---|---|---|
| [C9500-24Y4C](https://www.cisco.com/c/en/us/products/collateral/switches/catalyst-9500-series-switches/nb-06-cat9500-ser-data-sheet-cte-en.html) | backbone | 24 × 1/10/25G · 4 × 40/100G |
| [C9500-48Y4C](https://www.cisco.com/c/en/us/products/collateral/switches/catalyst-9500-series-switches/nb-06-cat9500-ser-data-sheet-cte-en.html) | backbone | 48 × 1/10/25G · 4 × 40/100G |
| [EX4400-24X](https://www.juniper.net/gb/en/products/switches/ex-series/ex4400-line-of-ethernet-switches-datasheet.html) | backbone | 24 × 1/10G SFP+ |
| [JL658A](https://support.hpe.com/hpesc/public/api/document/a00073540enw#page=49) | backbone | 6300M · 24 SFP+ and 4 SFP56 |
| [C8300-1N1S-6T](https://www.cisco.com/c/en/us/products/collateral/routers/catalyst-8300-series-edge-platforms/datasheet-c78-744088.html) | edge | 1U · IPsec IMIX 1900 Mbps, autonomous mode |
| [C8300-1N1S-4T2X](https://www.cisco.com/c/en/us/products/collateral/routers/catalyst-8300-series-edge-platforms/datasheet-c78-744088.html) | edge | 1U · IPsec IMIX 6600 Mbps, autonomous mode |
| [C8300-2N2S-6T](https://www.cisco.com/c/en/us/products/collateral/routers/catalyst-8300-series-edge-platforms/datasheet-c78-744088.html) | edge | 2U · IPsec IMIX 1900 Mbps, autonomous mode |
| [C8300-2N2S-4T2X](https://www.cisco.com/c/en/us/products/collateral/routers/catalyst-8300-series-edge-platforms/datasheet-c78-744088.html) | edge | 2U · IPsec IMIX 9300 Mbps, autonomous mode |
| [FG-70F](https://www.fortinet.com/content/dam/fortinet/assets/data-sheets/Fortinet_Product_Matrix.pdf) | firewall | Threat protection · 800 Mbps enterprise mix |
| [FG-70G](https://www.fortinet.com/content/dam/fortinet/assets/data-sheets/Fortinet_Product_Matrix.pdf) | firewall | Threat protection · 1300 Mbps enterprise mix |
| [FG-80F](https://www.fortinet.com/content/dam/fortinet/assets/data-sheets/Fortinet_Product_Matrix.pdf) | firewall | Threat protection · 900 Mbps enterprise mix |
| [FG-90G](https://www.fortinet.com/content/dam/fortinet/assets/data-sheets/Fortinet_Product_Matrix.pdf) | firewall | Threat protection · 2200 Mbps enterprise mix |
| [U6-Lite](https://techspecs.ui.com/unifi/wifi/u6-lite) | ap | 12 W max · 1G · 2.4/5 GHz |
| [U6-Pro](https://techspecs.ui.com/unifi/wifi/u6-pro) | ap | 13 W max · 1G · 2.4/5 GHz |
| [U6+](https://techspecs.ui.com/unifi/wifi/u6-plus) | ap | 9 W max · 1G · 2.4/5 GHz |
| [U7-Pro](https://techspecs.ui.com/unifi/wifi/u7-pro) | ap | 21 W max · 1/2.5G · 2.4/5/6 GHz |
| [CCR2116-12G-4S+](https://mikrotik.com/product/ccr2116_12g_4splus) | reference | 4 SFP+ ports · RouterOS reference only |
| [CCR2004-1G-12S+2XS](https://mikrotik.com/product/ccr2004_1g_12s_2xs) | reference | 12 SFP+ ports · RouterOS reference only |

[10G optical reach reference](https://www.cisco.com/c/en/us/products/collateral/interfaces-modules/transceiver-modules/data_sheet_c78-455693.html)
