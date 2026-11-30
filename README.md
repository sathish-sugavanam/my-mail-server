# My mail server

A small, self-hosted mail server for one person and one domain. It sends and receives mail without opening
any mail ports to the internet: the server fetches new mail instead of accepting it.

The design is explained in [Building My Own Mail Server](https://blog.thethinkingstack.fyi/posts/building-my-own-mail-server/).

## Architecture

![Mail server architecture: incoming mail goes through Cloudflare and R2 to a server inside a Tailscale network, and outgoing mail goes from the phone through Amazon SES](architecture.svg)

**Incoming (1 to 8).** Cloudflare Email Routing accepts the mail and triggers a Worker, which saves the raw
message to an R2 bucket. If the save fails, the Worker forwards the message to a fallback address. Every 30
seconds, a script on the server fetches new messages, asks Rspamd for a spam score, and delivers them to
Dovecot. The phone reads the mailbox over Tailscale.

**Outgoing (A to C).** The email client on the phone sends through Amazon SES, which signs the mail with DKIM
and delivers it.

Delivery is at least once. A message is removed from the inbox folder in R2 only after it has been delivered,
so a crash may, rarely, deliver it twice. Failed messages are retried, with a delay that grows to one hour.

## What is in this repository

| File | What it is |
|---|---|
| [email-worker.js](email-worker.js) | Cloudflare Email Worker that saves each incoming message to R2 |
| [mail-fetch.py](mail-fetch.py) | Script that moves mail from R2 to Dovecot, with spam scoring, retries and a SQLite delivery log |
| [mail-fetch.service](mail-fetch.service) | systemd service that runs the script |
| [SETUP.md](SETUP.md) | Step-by-step setup, with the commands and links to official guides |
| [PRICING.md](PRICING.md) | Estimated cost, about $5 to $6 a year, and what could make it expensive |
| [BACKLOG.md](BACKLOG.md) | Planned work |

## Using it yourself

Follow [SETUP.md](SETUP.md). You need a domain on Cloudflare, accounts with AWS, Oracle Cloud and Tailscale, and
a phone with an IMAP mail app. Replace `thethinkingstack.fyi`, `sathish@thethinkingstack.fyi` and the bucket name
`hosted-mailserver` with your own, including `MAILBOX` in `mail-fetch.service`.

The script reads its R2 keys from `/etc/mail-fetch/r2.env` on the server, which is created in
[step 5 of the setup](SETUP.md#5-r2).

## Limitations

- One user and one address.
- No monitoring or mailbox backups yet. Both are next in the [backlog](BACKLOG.md).
- Cloudflare can read incoming mail, and AWS can read outgoing mail.
- It is a personal project that fits my setup, so test it before relying on it.
