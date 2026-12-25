# Run an office design pilot

The deliverable is an independently reviewed office plan. Deployment stays with the customer's authorized change process. The public examples, quotes used by the tests and the isolated routing lab are fictional.

## 1. Set the boundary

Agree in writing on authorized sites, equipment, survey dates, permitted tests, the maintenance window and who can stop or reverse a change. Keep original records in the customer's protected storage. Use only sanitized references in checklists. Follow [the operator guide](operations.md) to restrict projects and rehearse recovery before accepting real records. Start a new revision after upgrading. Preserve the old release and its data offline.

## 2. Build a checked plan

- Import inventory, enter exclusions and confirm existing DHCP, DNS, VLAN and address assignments with the owner.
- Name the exact edge router and, where applicable, AP. Choose the access family and either a branch, collapsed core or three-tier design. Confirm power, links, licences, optics and supply redundancy against the ordered configuration.
- Calculate, resolve blockers and document what to do about every warning. Compare paths and open the engineering ZIP. Staging needs device-specific interface mapping, tested software and a real rollback plan.
- Save and submit the revision. Give a separate reviewer access. Have them inspect it and approve or return it. Save a new revision for any changes.

## 3. Compare with evidence

1. In **Review & export**, open the saved revision and download its engineering ZIP. Complete `supplier-request.csv` following [the comparison instructions](../README.md). Retain the supplier's original dated offer separately.
2. Keep the fingerprint in `field-evidence.json`. Follow the [measurement guide](engineering.md) for each switch, floor and service. Record each observed access switch individually. In `hardware` keep `group`, `expected_model` and `required` intact. Fill in `observed_model`, `observed_count` and `firmware` for the corresponding on-site group. Reconcile discrepancies before proceeding. Keep device-by-device serial numbers, image versions and support records outside this tool.
3. Document results for failure, policy, recovery, power, licensing and applicable wireless tests. Use `pending` for missing evidence and `fail` for unsuccessful tests. Enter genuine customer feedback and a witness reference. Retain signed originals privately.
4. Under **Pilot review** choose the completed whole-project supplier CSV first, then **Check completed JSON**. Download the pilot report. The report records the revision, check date, approval state, counts, screening results and any follow-up. The uploaded quote and observations are processed for the response only. Keep the report private.
5. If another revision is saved or the quote expires, run the checks again. A newer calculation may need a fresh form. Confirm who reviewed and witnessed the results against original documents.

**Evidence ready for independent verification** means the inputs were consistent at check time. The tool cannot authenticate a supplier, survey, witness or signature. A review decision never grants permission to change equipment. The unsigned field-only check under Design has narrower scope and omits the saved approval and quote.

## What still needs proof at each real site

The [software release checklist](release.md) applies to the office design tool. A successful software release does not satisfy any site-specific obligation below. Record unknown items as pending.

| Evidence | How to evaluate it |
|---|---|
| Reproducible software | Run the installation, browser, planning, recovery and isolated routing checks on precisely the source being proposed. |
| Representative equipment | Retain a model and firmware matrix with observed PoE, VLAN and trunk behavior, gateway and WAN recovery, DHCP, DNS, policy and rollback results from authorized equipment. Limit support claims to tested combinations. |
| Wireless and physical design | Compare the target floor, cable routes, racks, power, loaded wireless performance and roaming with a real survey. Resolve deviations with the designer. |
| Procurement | Check a current supplier offer, orderable bundles, optics, support, stock and installation assumptions against the chosen design. |
| Customer and operations | Have an independent engineer and customer review an actual pilot. Keep approval, follow-up, access review and a timed recovery rehearsal. Document residual risks and close release-blocking findings. |

Use public GitHub issues for reproducible fictional cases only. Do not upload real configurations, pricing, credentials or evidence.
