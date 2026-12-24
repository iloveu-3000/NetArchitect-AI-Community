# Security and privacy

Use a private GitHub security advisory for security reports. Open **Security → Report a vulnerability** on this repository. Include the release tag, a minimal synthetic example and the expected behavior. Please keep sensitive information out of public issues and pull requests.

## Trust model

- This tool is for a trusted workstation. The supplied Compose file publishes on 127.0.0.1:8060. Do not publish that port on a LAN or the internet.
- The default mode permits local calculation and download without sign-in. Set NA_TEAM=1 before starting Compose to require a session for planning. All signed-in accounts share one project library. Separate customers who need access isolation must use separate installations.
- Accounts use Argon2 passphrase hashes. Sessions expire after 30 minutes. SQLite project records and downloads are unencrypted. Use encrypted storage, restrict operating-system access and verify backups before entrusting records to an installation.
- The engineering archive includes the submitted brief, addresses, configurations, equipment assumptions, pricing and comments. Review the customer proposal separately. It contains the customer and site names and can include supplier prices.
- Network designs, photos, inventory spreadsheets, screenshots, addresses, raw device exports and API keys belong outside the repository. The ignore rules are only a convenience.
- Local planning requires no provider credentials. Optional Gemini calls can transmit the brief, or a question and aggregate findings, after opt-in. Do not send customer information without permission.
- Generated settings are drafts. This release has no device login, discovery or deployment route. Test only on equipment you are authorized to manage. Review access policies, software versions and a rollback procedure independently.
