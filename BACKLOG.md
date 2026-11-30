# Backlog

Order agreed on 2026-11-30: monitoring, then backups.

## Next

### 1. Monitoring
Nothing reports a failure today. Alerts must use a channel other than email, and at least one
check must run outside the server. Things to watch:

| What | Failure it catches |
|---|---|
| Test message every 15 minutes, end to end | Anything on the receiving path |
| Age of the oldest object in R2 `inbox/` | Fetch script, server or Dovecot down |
| `mail-fetch`, `dovecot`, `tailscaled`, `rspamd` | A stopped service |
| `renew-mail-cert.timer` and certificate expiry | Phone can no longer connect |
| Disk, available memory, swap, out-of-memory kills | The 1 GB server running out |
| Worker errors, and any use of the Outlook fallback | R2 save failing |
| Mail Manager rule-set logs | Phone shows "sent" but the message was not sent |
| SES bounces, complaints and account health | Sending being limited |
| Server reachable | Oracle reclaimed or stopped it |
| AWS budget alert, R2 usage alert | An unexpected bill ([PRICING.md](PRICING.md)) |

### 2. Mailbox backups
Encrypted, every 10 minutes (Backblaze B2 candidate), with restore tests. Until a restore has been
tested, keep bank, 2FA and account-recovery mail on Outlook.

## Loose ends from v1
3. Rspamd is running. Confirm the spam test lands in Junk, and memory use is acceptable after
   an hour. Check the format of Cloudflare's `Received:` header, which the script reads the sender's
   IP from.
4. Limit the Mail Manager IAM role to `ses:FromAddress = sathish@thethinkingstack.fyi`, then send a test.
   - Confirm the SES plan and the domain renewal price, then compare with the first bills ([PRICING.md](PRICING.md)).
   - The notes copy of the blog post still has the old wording. The blog repository has the corrected one.

## Later
5. **Analyse the Outlook fallback** (the Worker forwards a message when R2 fails):
   - Microsoft sees those messages
   - Forwarded mail can fail the sender's DMARC policy, and landed in Junk in testing
   - Those messages skip R2, so they never reach the mailbox. How are they brought back?
   - A reply from Outlook exposes the Outlook address
   - Loop risk if Outlook ever auto-forwards to this domain
   - Alternative: no forward, rely on retry. A forced double failure arrived later (one test)
6. **Automation and search index.** Index stays on the server. Automation gets read-only copies
   and can never block delivery.
7. Account security review: second hardware key, offline recovery codes

## Spam
8. Redis for Bayes learning. Only once Rspamd has run for two weeks with at least 200 MB available,
   filtering mistakes are a real nuisance, and there are about 200 spam and 200 good messages to train with.
9. Larger server (Arm, if capacity appears). Move the mailbox before deleting the old server.

## Access and addresses
10. Desktop access: Tailscale and Thunderbird on the Mac if allowed, otherwise webmail in the browser through Cloudflare Tunnel and Access
   ([tunnel](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/),
   [access](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/self-hosted-public-app/),
   [Roundcube](https://hub.docker.com/r/roundcube/roundcubemail)). Confirm Access pricing first.
11. More addresses: `postmaster@`, `abuse@`, `hello@`, `accounts@`

## Hardening
12. R2: 30-day deletion lock, delete after 1 year (only once backups exist)
13. DMARC from `p=none` to `p=reject` after clean reports
14. Confirm domain auto-renew is on (expires 2027-07-15)

## Failover
15. Scripted rebuild on Lightsail, target under 1 hour, rehearsed quarterly
16. Move registrar, since Cloudflare Registrar requires Cloudflare nameservers; then DNSSEC
17. SES receiving as a standby, with DNS records kept in Git
18. Terraform and Ansible
