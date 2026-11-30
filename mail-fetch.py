#!/usr/bin/python3
"""Move new mail from R2 to Dovecot, checking it with Rspamd on the way.

Order matters: deliver, record, then archive. A crash can never lose a message.
A crash between deliver and record can, rarely, deliver one message twice.
"""
import http.client
import json
import logging
import os
import re
import smtplib
import sqlite3
import ssl
import time
from urllib.parse import unquote

import boto3
from botocore.config import Config

POLL_SECONDS = 30
MAX_BACKOFF = 3600
log = logging.getLogger("mail-fetch")


class LMTPS(smtplib.SMTP_SSL):
    """LMTP over TLS. With one recipient, only the greeting differs from SMTP."""
    ehlo_msg = "lhlo"


def deliver(raw, sender, mailbox, host, port):
    # Local connection only, so the certificate is not checked. An expired
    # certificate must not stop delivery.
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    if not sender.isascii():
        sender = ""
    with LMTPS(host, port, timeout=60, context=ctx) as lmtp:
        lmtp.ehlo()
        options = ["BODY=8BITMIME"] if lmtp.has_extn("8bitmime") else []
        # Raises unless Dovecot accepts the message.
        lmtp.sendmail(sender, [mailbox], raw, mail_options=options)


def split_headers(raw):
    """Return (headers, rest). The blank line stays at the start of rest."""
    end = re.search(rb"\r?\n(?=\r?\n)", raw)
    return (raw[:end.end()], raw[end.end():]) if end else (raw, b"")


def sender_ip(headers):
    """The connecting IP, only from the newest Received header and only if Cloudflare wrote it."""
    first = re.search(rb"(?im)^Received:.*(?:\r?\n[ \t].*)*", headers)
    if not first or b"by cloudflare-email.net" not in first.group():
        return None
    ip = re.search(rb"[(\[](?:IPv6:)?([0-9a-f.:]+)[)\]]", first.group(), re.I)
    return ip.group(1).decode() if ip else None


def scan(raw, sender, mailbox, host="127.0.0.1", port=11333):
    """Ask Rspamd for its verdict. Returns (action, score)."""
    request = {"From": sender if sender.isascii() else "", "Rcpt": mailbox}
    ip = sender_ip(split_headers(raw)[0])
    if ip:
        request["IP"] = ip
    conn = http.client.HTTPConnection(host, port, timeout=60)
    try:
        conn.request("POST", "/checkv2", body=raw, headers=request)
        response = conn.getresponse()
        body = response.read()
        if response.status != 200:
            raise IOError(f"Rspamd returned HTTP {response.status}")
        result = json.loads(body)
        return result["action"], float(result["score"])
    finally:
        conn.close()


def mark_spam(raw, sender, mailbox, scan_fn=scan):
    """Add X-Spam headers for Sieve. If scanning fails, the message still gets delivered."""
    headers, rest = split_headers(raw)
    # Remove X-Spam headers the sender may have added.
    headers = re.sub(rb"(?im)^X-Spam[^\r\n:]*:.*(?:\r?\n[ \t].*)*(?:\r?\n|\Z)", b"", headers)
    try:
        action, score = scan_fn(raw, sender, mailbox)
    except Exception as e:
        log.warning("not scanned, delivering anyway: %s", e)
        return headers + rest
    spam = action in ("add header", "rewrite subject", "reject")
    log.info("scanned: %s, score %.1f", action, score)
    flag = "Yes" if spam else "No"
    return f"X-Spam: {flag}\r\nX-Spam-Score: {score:.1f}\r\n".encode() + headers + rest


def open_db(path):
    db = sqlite3.connect(path)
    db.execute("PRAGMA synchronous=FULL")
    db.execute("CREATE TABLE IF NOT EXISTS delivered (key TEXT PRIMARY KEY, at TEXT)")
    db.commit()
    return db


def get_new_keys(s3, bucket):
    keys = []
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix="inbox/"):
        keys += [o["Key"] for o in page.get("Contents", []) if o["Key"].endswith(".eml")]
    return sorted(keys)


def process(s3, db, bucket, key, deliver_fn):
    if not db.execute("SELECT 1 FROM delivered WHERE key = ?", (key,)).fetchone():
        obj = s3.get_object(Bucket=bucket, Key=key)
        raw = obj["Body"].read()
        if len(raw) != obj["ContentLength"]:
            raise IOError(f"read {len(raw)} of {obj['ContentLength']} bytes")
        deliver_fn(raw, unquote(obj.get("Metadata", {}).get("sender", "")))
        db.execute("INSERT INTO delivered VALUES (?, datetime('now'))", (key,))
        db.commit()
        log.info("delivered %s (%d bytes)", key, len(raw))
    archive = "archive/" + key[len("inbox/"):]
    s3.copy_object(Bucket=bucket, Key=archive, CopySource={"Bucket": bucket, "Key": key})
    s3.delete_object(Bucket=bucket, Key=key)


def poll_for_new_emails(s3, db, bucket, deliver_fn, retry, now):
    """Try every due message. One bad message never blocks the others."""
    keys = get_new_keys(s3, bucket)
    for old in set(retry) - set(keys):
        del retry[old]
    for key in keys:
        due, wait = retry.get(key, (0, POLL_SECONDS))
        if now < due:
            continue
        try:
            process(s3, db, bucket, key, deliver_fn)
            retry.pop(key, None)
        except Exception as e:
            db.rollback()
            retry[key] = (now + wait, min(wait * 2, MAX_BACKOFF))
            log.error("failed %s, retry in %ds: %s", key, wait, e)


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    env = os.environ
    s3 = boto3.client(
        "s3", endpoint_url=env["R2_ENDPOINT"], region_name="auto",
        config=Config(connect_timeout=10, read_timeout=60, retries={"max_attempts": 3}))
    db = open_db(os.path.join(env["STATE_DIRECTORY"], "delivered.db"))

    def deliver_fn(raw, sender):
        marked = mark_spam(raw, sender, env["MAILBOX"])
        deliver(marked, sender, env["MAILBOX"], "127.0.0.1", 31024)

    retry = {}
    log.info("Email polling job started")
    while True:
        try:
            poll_for_new_emails(s3, db, env["R2_BUCKET"], deliver_fn, retry, time.monotonic())
        except Exception as e:
            log.error("could not check Email Bucket: %s", e)
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
