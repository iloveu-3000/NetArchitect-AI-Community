# Office planner release checks

A stable software release covers local, engineer-reviewed planning for new offices. It covers inventory import, documented calculations, supported draft checks, diagrams, private reports and review on a trusted computer. Real-site surveys, firmware support, purchasing approval and changes to devices require [separate evidence](pilot.md). A successful simulation never fills in a customer or witness response.

## Reproduce the checks

Use a clean copy of the release candidate. Keep outputs outside Git. Follow the [build instructions](../README.md) to prepare Python, the dashboard and Docker. No cloud key or customer project is needed.

| Check | Expected result |
|---|---|
| Python tests | All cases pass, including 100 companies, unrealistic requests, 10,000 generated address demands, additional Hypothesis cases and damaged configuration drafts. |
| User journeys | Frontend tests, two browser workflows, project isolation, independent approval, incomplete evidence and fresh installation checks pass. |
| Data recovery | Restore a disposable encrypted snapshot. Check revision history, assignment isolation, exclusion of old sessions and refusal to overwrite files. |
| Dependency review | Python runtime audit and npm advisory check pass. Download the CycloneDX inventories from the GitHub Actions run. This is a limited automated review. |
| Virtual labs | Check the assigned VLAN tags, interruption and restoration on Linux and both IP families over the paired BIRD paths. Exclude unsupported services. |
| Responsiveness | The slowest of three synthetic runs must be under 2 seconds for the small example, 5 seconds for the second example and 15 seconds for the 12-site wired capacity case. Repeat 1,000 plans with no failed or inconsistent output. This measures sequential requests. |
| Stability | A separate uninterrupted local run must pass for at least 24 hours before a stable tag. No short run, smoke test or set of separate intervals can substitute. |

The CI workflow documents the exact commands. For the two browser checks install Playwright in the test environment, run `python -m playwright install chromium`, then `python tests/browser_check.py` against the local Compose app and `python -m tests.browser_team` against a temporary database with built frontend files.

## Continuous verification

Use a dedicated, network-isolated instance of the candidate image. The ordinary Compose planner can remain running. In PowerShell from the reviewed checkout, use a fresh private journal directory and a new container name. Run only on an authorized computer that can stay powered and awake. Avoid Docker restarts during the trial.

```powershell
$rev = git rev-parse HEAD
$folder = New-Item -ItemType Directory -Path ./artifacts/release-monitor
docker build -t na-monitor:$rev .
docker run -d --network none --read-only --cap-drop ALL --security-opt no-new-privileges --memory 1g --tmpfs /tmp:rw,noexec,nosuid,size=128m --mount "type=bind,source=$($folder.FullName),target=/evidence" --name na-monitor na-monitor:$rev python -m enterprise.soak run /evidence/monitor.jsonl --revision $rev
docker logs --tail 2 na-monitor
```

The image runs as UID 10001. Grant write access only to the dedicated output directory. Inside the isolated container the server binds to loopback and uses a temporary database. Each request rotates through 100 generated inventories. The log records times, latency, case number, version, source revision and calculated design fingerprint. The independent service has no published port, credentials, saved customer projects or Docker socket.

A request failure, changed result, response taking 15 seconds or more, interruption over 45 seconds or clock discontinuity fails the run. Every sample and the final record must exist in one journal. Both wall and monotonic elapsed time must reach 86,400 seconds. Check exit status and verify the same revision from the matching checkout.

```powershell
docker inspect --format '{{.State.Status}} {{.State.ExitCode}}' na-monitor
python -m enterprise.soak verify ./artifacts/release-monitor/monitor.jsonl --revision $rev
```

The verifier rejects an incomplete record. Retain a failed record, correct the problem and start a fresh trial. Never combine intervals. The journal is local test evidence, not a signed attestation. Do not upload private records to GitHub.

## Release decision

Check the tested revision and Docker image identity, the full verified journal, the clean public source archive and all CI results. Review unresolved warnings. When only the release label and notes change, rerun the suite on the proposed stable build. Behavioral changes require a new candidate trial. Keep each release tied to its exact commit. Publish the stable tag only after these checks pass.

The PDF is a compact English summary with shortened labels. For labels outside its font repertoire or any shortened text, see the complete workbook and HTML. The workbook stores text as literal cells. Keep documents on encrypted storage. AI, real supplier calls and hardware access are not part of these checks.
