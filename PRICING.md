# Pricing

**At my volume, the running cost is the domain plus a few cents a month for sending.** These are list prices in US dollars, before tax, checked on 30 November 2026.

| Part | Plan | Free allowance | My expected use | Cost |
|---|---|---|---|---|
| Email Routing | Free | Unlimited incoming | About 50 messages a day | $0 |
| Worker | Free | 100,000 requests a day | One per message: 0.05% | $0 |
| R2 storage | Free | 10 GB | Grows slowly | $0 |
| R2 writes and lists | Free | 1 million a month | About 92,000: 9% | $0 |
| R2 reads | Free | 10 million a month | About 1,600 | $0 |
| Oracle server | Always Free | 2 micro instances, 200 GB of disk | 1 instance, its boot disk | $0 |
| Tailscale | Personal | 6 users, unlimited user devices | 1 user, 2 devices | $0 |
| Dovecot, Docker Engine, Thunderbird | Open source | | | $0 |
| Amazon SES | Pay per use | None assumed | 100 messages a month | About $0.02 a month |
| Domain (`.fyi`) | Cloudflare Registrar | | 1 | About $5 a year* |
| **Total** | | | | **About $5 to $6 a year** |

\* From an [unofficial list](https://cfdomainpricing.com/) of Cloudflare's domain prices. A renewal can cost more or less.

The message counts are assumptions, since the server is new. None of this is billed yet, so it is an estimate and not a receipt.

## Where the numbers come from

**Incoming: checking for mail costs more than receiving it.** R2 counts every list request. Checking every 30 seconds is 89,280 requests in a 31-day month, even if no mail arrives. Each message adds two more, one to save it and one to copy it to `archive/`. Deleting is free.

| Messages a day | R2 writes and lists a month | Share of free allowance |
|---|---|---|
| 10 | 89,900 | 9.0% |
| 50 | 92,380 | 9.2% |
| 500 | 120,280 | 12.0% |

The interval is what matters. Checking every second would be 2.68 million requests, which costs $9 a month.

Storage is the part that grows, because `archive/` is never emptied. If an average message is 100 KB, 10 GB holds about 100,000 of them. That is over five years at 50 a day. After that, each extra GB costs $0.015 a month.

**Outgoing: SES charges per message and by size.** The account uses its SMTP login through a feature called Mail Manager, which costs $0.15 per 1,000 messages on à la carte pricing, or $0.16 on the Essentials plan. Larger messages add $0.09 per 1,000 chunks of 256 KB, and I allowed $0.12 per GB of attachments as well.

| 100 messages a month, one recipient each | Cost a month | Cost a year |
|---|---|---|
| Text only | $0.02 | $0.19 |
| Each with a 1 MB attachment | $0.08 | $0.98 |

## What could make it expensive

| Mistake | Cost |
|---|---|
| Choosing an **Open** or **mTLS** Mail Manager endpoint instead of Authenticated | $50 a month each, even when closed |
| Choosing the SES **Pro** plan | $105 a month |
| Moving to the paid Workers plan | $5 a month |
| Polling R2 every second | $9 a month |
| Using R2's Infrequent Access storage | The free allowance does not apply |
| Going past Oracle's 200 GB, or using a different region | Normal paid rates |

## The cost of free

The free server has a price that is not money. Oracle [may reclaim](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) an Always Free instance that it considers idle, which for this type means both CPU (95th percentile) and network use stay under 20% for seven days. A small mail server could easily meet that. New mail would wait in R2, but the mailbox on the server is not backed up yet.

Backups and monitoring may add cost, and this does not include them. 

Sources: [R2](https://developers.cloudflare.com/r2/pricing/), [Workers](https://developers.cloudflare.com/workers/platform/pricing/), [Email Routing](https://developers.cloudflare.com/email-service/platform/pricing/), [Amazon SES](https://aws.amazon.com/ses/pricing/), [Oracle Always Free](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm), [Tailscale](https://tailscale.com/pricing).

## To confirm

- **SES plan:** check the plan in the SES console. A region with no SES use since June 2025 starts on Essentials (no monthly fee).
- **Domain renewal:** check the Cloudflare dashboard. The figure above is from an unofficial list.
- **First bills:** compare this page with the first full month from AWS, Cloudflare and Oracle.
- **How SES counts a message:** the price list shows no extra send fee for one recipient through Mail Manager. If AWS
  counted processing and sending separately, 100 text messages a month would still cost under $0.40 a year.
