# v1 setup

What was set up, in order, with commands to repeat it. Never put passwords, keys or tokens in this folder.

Everything is installed and running (2026-11-30). Two things are not confirmed: the Rspamd spam test and
memory check (step 8), and limiting the Mail Manager role to one sender (step 9).

## 1. Accounts

| Service | Used for |
|---|---|
| Cloudflare | Domain, DNS, Email Routing, Workers, R2 |
| AWS, `us-east-1` | SES sending |
| Oracle Cloud, home region Mumbai | Server |
| Tailscale (Personal plan) | Private access to the mailbox |

- Turn on multi-factor sign-in for all four.
- SES production access is granted per region and is already approved in `us-east-1`.
  [Request production access](https://docs.aws.amazon.com/ses/latest/dg/request-production-access.html)

## 2. Oracle server

Guides: [first Linux instance](https://docs.oracle.com/en-us/iaas/Content/Compute/tutorials/first-linux-instance/overview.htm),
[launching an instance](https://docs.oracle.com/en-us/iaas/Content/Compute/Tasks/launchinginstance.htm),
[free limits](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm)

- Shape `VM.Standard.E2.1.Micro` (1 GB), Ubuntu. Arm (`VM.Standard.A1.Flex`) had no capacity on 2026-11-29.
- Public subnet with a public IPv4 address, your own SSH public key, 50 GB disk at 10 VPU.
- 2 GB of swap.
- Allow inbound SSH (22) from your own IP only, with keys and no passwords. Open nothing else.
- The boot-volume price shown is the list price before the free allowance.

## 3. Tailscale and certificate

Guides: [Linux](https://tailscale.com/docs/install/linux),
[Android](https://tailscale.com/docs/install/android),
[HTTPS certificates](https://tailscale.com/docs/how-to/set-up-https-certificates)

1. Install it on the server and the phone. Do not configure an exit node.
2. In **Machines**, rename the server to something bland (the name becomes public), untick
   **Auto-generate from OS hostname**, and disable key expiry.
3. In **DNS**, turn on MagicDNS, then **HTTPS Certificates → Enable HTTPS**.
4. On the server, create the certificate script. It renews when less than 30 days remain:

```bash
sudo tee /usr/local/sbin/renew-mail-cert >/dev/null <<'EOF'
#!/bin/bash
set -euo pipefail
umask 077
DIR=/etc/dovecot-certs
NAME="$(tailscale status --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))')"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

tailscale cert --min-validity 720h --cert-file "$TMP/tls.crt" --key-file "$TMP/tls.key" "$NAME"
install -d -o 1000 -g 1000 -m 700 "$DIR"

if ! cmp -s "$TMP/tls.crt" "$DIR/tls.crt" || ! cmp -s "$TMP/tls.key" "$DIR/tls.key"; then
  install -o 1000 -g 1000 -m 600 "$TMP/tls.key" "$DIR/tls.key"
  install -o 1000 -g 1000 -m 600 "$TMP/tls.crt" "$DIR/tls.crt"
  if command -v docker >/dev/null && docker ps --format '{{.Names}}' | grep -qx dovecot; then
    docker restart dovecot
  fi
fi
EOF
sudo chmod 755 /usr/local/sbin/renew-mail-cert && sudo /usr/local/sbin/renew-mail-cert
```

5. Run it weekly:

```bash
sudo tee /etc/systemd/system/renew-mail-cert.service >/dev/null <<'EOF'
[Unit]
Description=Renew the mail server certificate
Wants=network-online.target
After=network-online.target tailscaled.service

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/renew-mail-cert
EOF
sudo tee /etc/systemd/system/renew-mail-cert.timer >/dev/null <<'EOF'
[Unit]
Description=Renew the mail server certificate weekly

[Timer]
OnCalendar=weekly
RandomizedDelaySec=1h
Persistent=true

[Install]
WantedBy=timers.target
EOF
sudo systemctl daemon-reload && sudo systemctl enable --now renew-mail-cert.timer
```

Check the expiry date:

```bash
sudo openssl x509 -in /etc/dovecot-certs/tls.crt -noout -dates -ext subjectAltName
```

## 4. Docker and Dovecot

Guides: [Docker on Ubuntu](https://docs.docker.com/engine/install/ubuntu/) (install from Docker's apt repository),
[Dovecot in Docker](https://doc.dovecot.org/latest/installation/docker.html)

1. Make Docker wait for Tailscale at boot, or Dovecot's address may not exist yet:

```bash
sudo mkdir -p /etc/systemd/system/docker.service.d
sudo tee /etc/systemd/system/docker.service.d/wait-tailscale.conf >/dev/null <<'EOF'
[Unit]
Wants=tailscaled.service
After=tailscaled.service

[Service]
ExecStartPre=-/usr/bin/timeout 60 /bin/sh -c 'until ip -4 addr show tailscale0 2>/dev/null | grep -q "inet "; do sleep 1; done'
EOF
sudo systemctl daemon-reload && sudo systemctl restart docker
```

2. Create the folders and login setting. It replaces the image's test login, which accepts any username:

```bash
sudo install -d -o 1000 -g 1000 -m 700 /srv/vmail /etc/dovecot-auth
sudo install -d -m 755 /etc/dovecot-config
sudo install -o 1000 -g 1000 -m 600 /dev/null /etc/dovecot-auth/users
sudo tee /etc/dovecot-config/auth.conf >/dev/null <<'EOF'
passdb passwd-file {
  passwd_file_path = /etc/dovecot/auth/users
}

userdb passwd-file {
  passwd_file_path = /etc/dovecot/auth/users
}
EOF
```

3. Hash the mailbox password (it prompts for it):

```bash
sudo docker run --rm -it dovecot/dovecot:2.4.5 doveadm -O pw -s BLF-CRYPT -r 10
```

4. With `sudo nano /etc/dovecot-auth/users`, add one line. `HASH` is the whole output, including `{BLF-CRYPT}`:

```text
sathish@thethinkingstack.fyi:HASH:1000:1000::/srv/vmail/sathish@thethinkingstack.fyi::
```

5. Start it. Never publish plain `993:31993`, as Docker can bypass host firewall rules:

```bash
sudo docker run -d --name dovecot --restart unless-stopped \
  --log-opt max-size=10m --log-opt max-file=3 \
  -p "$(tailscale ip -4):993:31993" \
  -p 127.0.0.1:31024:31024 \
  -v /srv/vmail:/srv/vmail \
  -v /etc/dovecot-certs:/etc/dovecot/ssl:ro \
  -v /etc/dovecot-auth:/etc/dovecot/auth:ro \
  -v /etc/dovecot-config/auth.conf:/etc/dovecot/conf.d/auth.conf:ro \
  dovecot/dovecot:2.4.5
```

6. Check the **local address** column: `100.x` for 993 and `127.0.0.1` for 31024. The peer column always
   shows `0.0.0.0:*`.

```bash
sudo ss -ltn | grep -E ':(993|31024) '
```

7. Count messages (the folders Sent, Drafts, Junk and Trash come with the image):

```bash
sudo docker exec dovecot doveadm mailbox status -u sathish@thethinkingstack.fyi messages INBOX
```

## 5. R2

Guides: [R2](https://developers.cloudflare.com/r2/get-started/),
[API tokens](https://developers.cloudflare.com/r2/api/tokens/)

- Private bucket `hosted-mailserver`, with `inbox/` and `archive/`. No `r2.dev` URL and no custom domain.
- Account API token: **Object Read & Write**, this bucket only.
- On the server:

```bash
sudo install -d -m 700 /etc/mail-fetch && sudo install -m 600 /dev/null /etc/mail-fetch/r2.env && sudo nano /etc/mail-fetch/r2.env
```

```text
R2_ENDPOINT=https://ACCOUNT_ID.r2.cloudflarestorage.com
R2_BUCKET=hosted-mailserver
AWS_ACCESS_KEY_ID=...
AWS_SECRET_ACCESS_KEY=...
```

## 6. Email Worker and Email Routing

Guides: [Workers](https://developers.cloudflare.com/workers/get-started/guide/),
[email handler](https://developers.cloudflare.com/email-service/api/route-emails/email-handler/),
[route emails](https://developers.cloudflare.com/email-service/get-started/route-emails/)

1. Add Outlook as a destination address and verify it, or the fallback fails with
   `destination address not verified`.
2. Create the Worker (`mailserver`) and paste in [email-worker.js](email-worker.js).
3. Bindings: `MAIL_BUCKET` (R2 bucket) and `FALLBACK_ADDRESS` (secret, exactly the verified address).
4. Turn on Workers Logs. Disable the `workers.dev` and preview URLs.
5. Onboard the domain, which adds MX, SPF and DKIM records. The blog's records stay as they are.
6. Route `sathish@` to the Worker. Leave catch-all off.

- **Never auto-forward Outlook to `sathish@`.** With the fallback, that creates a mail loop.
- **Failure tests:** set `TEST_FAIL` to `save` or `all`, deploy and send a message. Real mail is affected
  too, so delete it straight afterwards. Results: `save` forwards to Outlook; with both failing,
  the message arrived later (2026-11-29, one test).

## 7. Fetch script

The code is in [mail-fetch.py](mail-fetch.py) and [mail-fetch.service](mail-fetch.service).
Every 30 seconds it lists `inbox/`, skips anything already recorded, delivers to Dovecot over LMTP, records
it, then moves it to `archive/`. Failures are retried with a delay that grows to one hour.

```bash
sudo apt install -y python3-boto3
```

Copy `mail-fetch.py` to `/usr/local/bin/mail-fetch` and `mail-fetch.service` to `/etc/systemd/system/`, then:

```bash
sudo systemctl daemon-reload && sudo systemctl enable --now mail-fetch
```

```bash
sudo journalctl -u mail-fetch -n 20 --no-pager
```

SQLite comes with Python. Variables come from `r2.env` and the service file, so run it through systemd only.
These two files include the Rspamd step. If Rspamd is not running, mail is delivered unscanned and each message
logs `not scanned`.

## 8. Rspamd

Guide: [installation](https://docs.rspamd.com/getting-started/installation/)

No Redis, no Hyperscan, one worker, and a memory limit. If it is down, mail is delivered unscanned.

1. Local DNS resolver. The first part keeps it away from the server's own DNS, which Tailscale uses.
   The `dig` should return `127.0.0.2`:

```bash
sudo systemctl mask unbound-resolvconf.service && sudo apt update && sudo apt install -y unbound dnsutils
```

```bash
dig +short @127.0.0.1 2.0.0.127.zen.spamhaus.org
```

2. Settings, before installing:

```bash
sudo mkdir -p /etc/rspamd/local.d /etc/systemd/system/rspamd.service.d
sudo tee /etc/rspamd/local.d/options.inc >/dev/null <<'EOF'
dns {
  nameserver = ["127.0.0.1"];
}
disable_hyperscan = true;
EOF
echo 'count = 1;' | sudo tee /etc/rspamd/local.d/worker-normal.inc >/dev/null
echo 'enabled = false;' | sudo tee /etc/rspamd/local.d/worker-proxy.inc >/dev/null
sudo tee /etc/systemd/system/rspamd.service.d/memory.conf >/dev/null <<'EOF'
[Service]
MemoryHigh=300M
MemoryMax=400M
OOMScoreAdjust=500
Restart=always
RestartSec=30
EOF
```

3. Install and start. Ports 11333 and 11334 must be on `127.0.0.1` or `[::1]` only:

```bash
sudo apt install -y lsb-release wget gpg
sudo mkdir -p /etc/apt/keyrings
wget -qO- https://rspamd.com/apt-stable/gpg.key | gpg --dearmor | sudo tee /etc/apt/keyrings/rspamd.gpg >/dev/null
echo "deb [signed-by=/etc/apt/keyrings/rspamd.gpg] https://rspamd.com/apt-stable/ $(lsb_release -cs) main" | sudo tee /etc/apt/sources.list.d/rspamd.list
sudo apt update && sudo apt install -y --no-install-recommends rspamd
sudo systemctl daemon-reload && sudo rspamadm configtest && sudo systemctl enable rspamd && sudo systemctl restart rspamd
```

```bash
sudo ss -ltnp | grep -E 'rspamd|:1133'
```

4. Junk rule:

```bash
sudo install -d -o 1000 -g 1000 -m 700 /etc/dovecot-sieve
sudo tee /etc/dovecot-sieve/spam.sieve >/dev/null <<'EOF'
require ["fileinto"];
if header :is "X-Spam" "Yes" {
  fileinto "Junk";
  stop;
}
EOF
sudo chown 1000:1000 /etc/dovecot-sieve/spam.sieve
sudo tee /etc/dovecot-config/spam.conf >/dev/null <<'EOF'
sieve_script spam {
  type = before
  path = /etc/dovecot/sieve/spam.sieve
}
EOF
```

5. Recreate the container (`sudo docker stop dovecot && sudo docker rm dovecot`) with the command from
   step 4 plus these two mounts. Mail is in `/srv/vmail`, so it is kept:

```text
  -v /etc/dovecot-config/spam.conf:/etc/dovecot/conf.d/spam.conf:ro \
  -v /etc/dovecot-sieve:/etc/dovecot/sieve \
```

6. Restart `mail-fetch`, then put a harmless spam test into R2. Expect `scanned: reject` in its log, and the
   message in Junk:

```bash
sudo bash -c 'set -a; . /etc/mail-fetch/r2.env; python3 -' <<'EOF'
import os, boto3
s = boto3.client("s3", endpoint_url=os.environ["R2_ENDPOINT"], region_name="auto")
body = (b"From: test@example.com\r\nTo: sathish@thethinkingstack.fyi\r\nSubject: Spam test\r\n"
        b"Date: Mon, 30 Nov 2026 12:00:00 +0000\r\nMessage-ID: <spamtest@example.com>\r\n\r\n"
        b"XJS*C4JDBQADN1.NSBN3*2IDNEN*GTUBE-STANDARD-ANTI-UBE-TEST-EMAIL*C.34X\r\n")
s.put_object(Bucket=os.environ["R2_BUCKET"], Key="inbox/spam-test.eml", Body=body)
print("sent")
EOF
```

The delivery log remembers names, so use a new `Key` to repeat the test. Check memory after an hour:

```bash
free -h && systemctl show rspamd -p MemoryCurrent -p MemoryPeak -p NRestarts
```

## 9. Amazon SES, region `us-east-1` (N. Virginia)

Guides: [verify a domain](https://docs.aws.amazon.com/ses/latest/dg/creating-identities.html),
[custom MAIL FROM](https://docs.aws.amazon.com/ses/latest/dg/mail-from.html),
[Mail Manager SMTP credentials](https://docs.aws.amazon.com/ses/latest/dg/smtp-credentials-mail-manager.html)

1. Verify `thethinkingstack.fyi` with Easy DKIM and custom MAIL FROM `send.thethinkingstack.fyi`.
2. DNS records in Cloudflare:

| Type | Name | Value |
|---|---|---|
| CNAME ×3 | as SES shows | as SES shows, **DNS only** |
| MX | `send` | `feedback-smtp.us-east-1.amazonses.com`, priority 10. Must match the SES region, and be the only one |
| TXT | `send` | `v=spf1 include:amazonses.com ~all` |
| TXT | `_dmarc` | `v=DMARC1; p=none; rua=mailto:sathish@thethinkingstack.fyi` |

3. Create a Mail Manager login. Its endpoint must be **Authenticated** and **Public**. Open and mTLS
   endpoints cost $50 a month. Its rule set needs a **Send to internet** action.
4. Limit the role used by that action to one sender, then send a test and check that it **arrives**. To find
   the role, open Mail Manager, then Rule sets, the rule, and its **Send to internet** action:

```json
"Condition": {"StringEquals": {"ses:FromAddress": "sathish@thethinkingstack.fyi"}}
```

## 10. Android

Install Tailscale and a mail app such as [Thunderbird](https://www.thunderbird.net/en-US/mobile/).

| | Server | Port | Security | Login |
|---|---|---|---|---|
| Incoming | the server's `*.ts.net` name | 993 | SSL/TLS | Dovecot user |
| Outgoing | the Mail Manager endpoint from the `.csv` | 587 | **STARTTLS** | raw `inp-...` username and raw password |

- SSL/TLS on port 587 shows up as a timeout.
- A new domain's mail may land in spam even when SPF, DKIM and DMARC pass. Outlook first put it in Junk, and later
  in the inbox after it was marked as not junk and MAIL FROM was working. The cause is not proven.
- Save sent messages to Sent. Exempt Tailscale and the mail app from battery optimisation.

## 11. v1 checks (all passed, 2026-11-30)

- [x] Mail from Gmail and Outlook reaches the phone within about a minute
- [x] A reply arrives from `sathish@`, with SPF, DKIM and DMARC all passing
- [x] Mail sent while the server is off appears once it is back, with no loss or duplicates
- [x] The Worker failure test has a known result
- [x] Port 993 is unreachable from a device without Tailscale
