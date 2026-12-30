# Replace a web container without a gap

For a site or an API behind Traefik on one host with Docker Compose. Taken from the switches of three products on 2026-12-22.

**Why.** `docker compose up -d` removes the old container before the new one serves. Traefik routes only to healthy
containers, so the address answers 404 until the first health check passes: 33 seconds on one product, up to a minute on
another. A crawler reads that as a removed page, and a check that starts right after the switch fails.

## The order

1. **Look first.** No other switch, dump or restore runs on the host, and no container ending in `-next` is left. A twin
   left by an unfinished switch may be the only one that serves: finish that switch, do not delete it.
2. **Start a twin**, `<container>-next`, from the new image.
3. **Check the twin**, on the public address where it can be told apart. If it fails, remove it: nothing has changed.
4. **Replace the container** under its own name with `up -d --no-deps` and wait until it is healthy.
5. **Drain the twin.** Make its health check fail, wait 45 seconds after Traefik has let it go, then `docker stop -t 20`.
6. If step 4 fails, the twin stays and serves while the old image is put back.

## What each part needs

- **The container's health check asks whether the process answers, not the database** (django-cfg: `/healthz/live`; up to 2.4.300 it fails with the
  database all the same where `ATOMIC_REQUESTS` is on, the default: try yours with the database stopped, not only paused). The proxy leaves out a container that
  Docker calls unhealthy, so a check that needs the database takes every container away when the database restarts, and people get a 404 on all pages.
  The switch itself asks for the database before it lets traffic over (`/healthz/ready`, and there `checks.databases.status`: up to django-cfg 2.4.300 the
  code is 200 also without a database, later versions answer 503). **It asks twice:** the twin before the old container leaves, the new container before
  the twin goes, for Docker's check no longer proves that either reaches its database. On the way back it asks, prints a warning and goes on: the
  release that is left may be what keeps the database away. **Moving an existing check there:** first see where the drain mark below is read. In the check's own command:
  move it at once. In a middleware that answers `/healthz/ready` alone: first let it answer on both addresses, and move the check only when the image
  you would go back to does so too. Otherwise the mark has no effect and the old container is stopped with people on it.
- **A health check that can fail on purpose:** `test ! -e /tmp/draining && <the usual check>`. The first switch to such a
  check replaces a container that does not know it yet. An app may answer 503 itself instead; then only the container's own
  check may see it (no `X-Forwarded-For`), never a request through the proxy, or a monitor reports an outage.
- **The 45 seconds.** Traefik kept sending to a container already out of its list for 3 seconds on one switch and 26 on
  another. A request that meets a dead address hangs for 20 seconds or more.
- **Names inside the network.** The twin also answers to the container's name on every network, or other containers lose it.
- **Fixed addresses.** Two containers cannot share one. Give the twin its own and add exactly that address wherever the
  first is trusted (an exempt list, a firewall) before the switch. Check that a forged `X-Forwarded-For` cannot reach it.
- **Migrations first, additive only.** Both versions run on the new schema for some minutes, and the old one has to for as
  long as it is the rollback. Run the old image on a migrated empty copy with invented data; reading the code is not enough.
- **Workers and schedulers do not overlap.** Stop the old scheduler, replace the workers, start the new scheduler.

## One router or two

| | The same router for both | A router of its own for the twin, one priority step higher |
|---|---|---|
| While both run | requests go to either | all requests go to the twin |
| Fits | interchangeable versions, such as an API with additive changes | a site: a page of the new build must not ask the old one for its files |
| Watch | mixed builds | the twin's labels are rewritten; the default priority is the length of the rule |

## Measure it

One request every half second from outside during the whole switch, counted by status, with the time of every answer above
3 seconds. Done means no 5xx, no 404 and no answer you cannot explain: a 429 from the product's own rate limit is the
probe's doing, so probe below the limit.

| Product | Requests | Result |
|---|---|---|
| A, API and site, six switches | 6,086 | all 200, slowest 6.1 s |
| B, API and three sites, first switch | 2,085 | 2,079 × 200, 6 × 429 from its own rate limit |
| B, second switch | 1,636 | all 200 |
| B, two sites, third switch | 945 | all 200 |
| C, web candidate | 516 | all 200, slowest 0.83 s |
| C, web production | 364 | all 200, slowest 2.33 s |
| C, API and site candidate, two runs | 2,946 and 3,550 | all 200, slowest 3.43 s |

## Lessons

- A switch script checks its baseline before it touches anything. Three stopped there, and no visitor noticed.
- A green switch says that the address answers, not that the feature works. A form that could not send passed every probe;
  one marked request through the live page found it. Run the page in a real browser before the switch.
- Prepare the way back before the way in. Switching one setting off again needs the same overlap, and it was not ready when
  it was needed.
