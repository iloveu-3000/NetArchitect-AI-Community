# Security and privacy

Use a private GitHub security advisory for security reports. Open **Security → Report a vulnerability** on this repository. Include the release tag, a minimal synthetic example and the expected behavior. Please keep sensitive information out of public issues and pull requests.

## Trust model

- This tool is for a trusted workstation. The supplied Compose file publishes on 127.0.0.1:8060. Do not publish that port on a LAN or the internet.
- The default mode permits local calculation and download without sign-in. Set NA_TEAM=1 before starting Compose to require a session for planning. By default signed-in accounts share a library. Enable persistent per-project membership with NA_PROJECT_ACL=1. Use separate installations for independent customers. Administrators with host or database access can read all projects.
- Accounts use Argon2 passphrase hashes and optional authenticator codes. Follow the [operator guide](docs/operations.md) for enrollment, revocation and encrypted snapshots. Sessions expire after 30 minutes. SQLite project records and downloads are unencrypted. Use encrypted storage, restrict operating-system access and verify backups before entrusting records to an installation.
- The engineering archive includes the submitted brief, addresses, configurations, equipment assumptions, pricing and comments. Review the customer proposal separately. It contains the customer and site names and can include supplier prices.
- Network designs, photos, inventory spreadsheets, screenshots, addresses, raw device exports and API keys belong outside the repository. The ignore rules are only a convenience.
- Local planning requires no provider credentials. Optional Gemini calls can transmit the brief, or a question and aggregate findings, after opt-in. Do not send customer information without permission.
- Generated settings are drafts. This release has no device login, discovery or deployment route. Test only on equipment you are authorized to manage. Review access policies, software versions and a rollback procedure independently.

## Optional connections and field records

- The default Compose file forwards no provider keys. The optional `compose.providers.yaml` forwards the listed environment values to the local container. Unset credentials for services you do not intend to use. Local Docker administrators can inspect container environments. Never publish rendered Compose settings.
- Allow only a trusted HTTPS supplier origin under your control. The adapter sends the selected profile code and optional bearer token. The server ignores redirects and never accepts a destination from project data. A syntactically valid quote still requires commercial verification.
- Evidence forms and saved reports may reveal test outcomes, staff references and customer decisions. Keep them outside Git on encrypted storage. A design fingerprint helps detect file mix-ups. It cannot authenticate a witness or grant approval.
- The optional network lab grants network administration inside short-lived Linux containers on an internal Docker bridge. Run it only on an authorized machine with trusted images. It uses a fixed fictional example, no published ports and no host mounts.
