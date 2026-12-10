# Shared host monitoring

Use this page at session start on a shared build host and whenever a build fails its capacity check. Keep the actual host, operator, hourly schedule, metrics endpoint, incident route, protected resources and build profiles in the private host runbook.

## Check coverage

Verify one host-wide responder in the real scheduler: enabled state, last completed run with a timestamp and result, and next run. Check the freshness of the existing host metrics and alert delivery independently. A scheduled job with no completed run has unverified execution. Continue with a direct check when coverage is stale or unavailable and record the gap. Reuse the host's existing telemetry, alerting and retention jobs across projects.

Read available bytes and inodes for each distinct filesystem, recent growth or fill forecast, load against CPU count, available memory and pressure, unhealthy containers and running builds. Locate Docker, containerd, caches and workspaces by mount. Use the [footprint and capacity checks](disk-and-docker.md#read-only-host-footprint-and-storage-preflight). Follow the host's thresholds and time windows. A blocked job also needs its own floor plus its expected writes. Distinguish runtime writable layers and bounded caches from image layers, BuildKit records, volumes and source/review archives on their actual devices. Keep sampled peaks separate from estimates. An hourly sample can miss a short build peak.

For BuildKit, compare workers running on the host with the builders registered in the current Buildx client configuration. A worker can retain cache after its client registration is removed. Verify its identity and endpoint before querying it. Count each worker once and report its logical cache size separately from filesystem usage. Record an unidentified or unreachable worker as unknown until coverage is restored.

## Act during the same pass

1. Identify the pressured device and the first blocked workload. Take one bounded inventory, rank cohorts by likely **exclusive bytes on that device** and time to recover them. Start with the largest verified disposable cohort. Assign disjoint resources to available operators. The detecting operator owns the incident until recovery or an acknowledged handoff.
2. Act immediately within the recorded retention and delegated host scope. A delegated operator may retire another project's explicitly covered reproducible artifacts after reconciling current claims, exact identities, stopped and running consumers, retained source and rollback. Recheck just before mutation and verify service health afterward. Unknown ownership, unique data, volumes containing application data, active builds and protected sources stay with their owner. Use the [batch retirement procedure](disk-and-docker.md#fast-bounded-retirement-batches) and [source worktree lifecycle](../teamwork/lane-lifecycle.md#lifecycle-and-retirement).
3. If the filesystem cannot absorb overlapping peaks, agree one build window with the affected owners. Follow real release dependencies. Recheck immediately before each heavy step. Record free bytes at admission, the lowest observed value during execution and at handover. A waiting or interrupted job releases the window explicitly. Repeat the next project's own preflight.
4. Recheck available bytes, inodes, retained rollback and affected services. Report Docker's logical sizes, observed filesystem deltas and attributable on-disk savings separately. Track an open reserve deficit even when a smaller build passes. Repeated incidents call for a measured per-builder cache budget or moving reproducible build output onto a filesystem with verified headroom. Record rebuild cost, consumers and rollback before changing retention or placement.

## Report an incident once

Keep a bounded private run history. Key each incident by host, device and condition. On opening, send the actionable finding to the affected owners on their established channel and link one private record. Include observed and required bytes, action already taken, owner and next check. Update the same record on material change, escalation or recovery. Carry forward unresolved work through retries and transport outages. Healthy checks and repeated unchanged samples stay in the run history. Close only after the relevant workload or host recovery check passes.
