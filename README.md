# My mail server: thethinkingstack.fyi

Goal of v1: send and receive mail as `sathish@thethinkingstack.fyi`. One user, one address.
Status (2026-11-30): **v1 is live.** Receiving and sending work from Android, and all v1 checks passed.
Next: monitoring, then mailbox backups. Rspamd is running; its spam test and memory use
are still to be checked.

- [SETUP.md](SETUP.md): what was installed, in order, with commands and official guides
- [PRICING.md](PRICING.md): what it costs, and what could make it expensive
- [BACKLOG.md](BACKLOG.md): what comes next
- [Blog post](https://blog.thethinkingstack.fyi/posts/building-my-own-mail-server/): the design explained
- [email-worker.js](email-worker.js), [mail-fetch.py](mail-fetch.py), [mail-fetch.service](mail-fetch.service): the custom code

## How it works

![Mail server architecture: incoming mail goes through Cloudflare and R2 to a server inside a Tailscale network, and outgoing mail goes from the phone through Amazon SES](architecture.svg)

Steps 1-7 receive and deliver, 8 reads, A-C send. The dashed green box is the Tailscale network: the phone
and the server are both in it. The server still reaches R2, and the phone reaches SES, over the internet.
Dashed arrows are the fallback and DNS checks. Arrow 4 points to R2 because the server pulls. The fallback
client is Outlook. After delivery, the script records it in SQLite and moves the message to `archive/`. The mail app saves sent copies to Dovecot over IMAP. SES is used through a Mail Manager login.

The server only fetches mail, so it needs no public mail ports. If it is down, new mail
waits in R2.

## Decisions

| Area | v1 choice |
|---|---|
| Domain, registrar, DNS | Cloudflare for all three |
| Receiving | Cloudflare Email Routing, Worker, R2. No queue |
| Mailbox | Dovecot with Sieve |
| Spam | Cloudflare checks first. Lean Rspamd without Redis; if it is down, mail is delivered unscanned. Junk, never delete |
| Host | Oracle Cloud free tier, Mumbai, `VM.Standard.E2.1.Micro` (1 GB). Arm had no capacity on 2026-11-29 |
| Server access | Tailscale only for mail |
| Phone | Android |
| Desktop | None in v1. Tailscale on the Mac may follow if it is allowed there |
| Sending | Amazon SES Mail Manager, N. Virginia (`us-east-1`) |
| R2 failure | Worker forwards that message to Outlook. If both failed, a test message (2026-11-29) arrived later |
| Outlook mail | Stays in Outlook. Not forwarded here |

## Known limits of v1

- No monitoring. If something stops, nothing reports it.
- No mailbox backup. Losing the server loses sent mail, folders and read status. Received
  messages can be replayed from R2.
- Cloudflare can read incoming mail, and AWS can read outgoing mail.
- Cloudflare holds the domain, DNS and receiving. A locked account stops all three.
- Mail Manager may accept a message before the sending rule runs, so the phone can show "sent" for a
  message that was not sent.
- Delivery is at least once. A crash just after Dovecot accepts a message, or a lost reply from Dovecot, can
  deliver it twice. A sender's own resend also arrives as a new message.
- A message that can never be delivered is retried every hour for ever, and only the log shows it.
- New recipients may still find mail in spam: the domain was registered 2026-07-15 and has little history.
- Oracle may reclaim a server it considers idle: CPU (95th percentile) and network both under 20% for 7 days.
  This server could easily meet that.
- Keep bank, 2FA and account-recovery mail on Outlook until backups are tested.

## History

| Date | What happened |
|---|---|
| 2026-11-29 to 30 | Scope cut to v1, send and receive only. Server, Tailscale, Dovecot, R2, Worker, fetch script, SES and Android set up |
| 2026-11-29 | Worker failure tests: a failed save forwards to the fallback; a double failure arrived later (one test) |
| 2026-11-30 | SES production access and DKIM confirmed. Sending moved to Mail Manager, and the `send` MX corrected to `us-east-1` |
| 2026-11-30 | All v1 checks passed. Rspamd running, without Redis |
| 2026-11-30 | Pricing and the diagram added. Blog post published, then its wording corrected |

## Not verified yet

- Rspamd: the spam test lands in Junk, and memory use after an hour (SETUP step 8)
- Whether the Mail Manager role is limited to one sender (SETUP step 9)

- Instant notifications in Thunderbird for Android over Tailscale (SETUP step 10)
- Whether 1 GB of memory is enough with Rspamd running. Before it was confirmed: 579 MB available, 22 MB of swap used (2026-11-30)
- Whether a double failure (R2 and Outlook) is always retried. One test message arrived later
