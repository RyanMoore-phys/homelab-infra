# PM-005: Prometheus stayed stopped for 44 hours after node1's weekly reboot

**Date:** 2026-11-29 · **Severity:** Low · **Status:** Fixed · **Duration:** 44 h 36 min

## Summary
node1's weekly drained reboot stopped Prometheus before its database had
closed. Docker killed it after its default 10 seconds, then did not start it
again when node1 came back, although its restart policy is `unless-stopped`.
For 44 hours no alert could fire. The gateway's watchdog reported it after 12
minutes. It was found and fixed during a security review: Prometheus now gets
two minutes to stop, and was started again.

## Impact
* For 44 h 36 min no metrics were recorded and no alert rule ran; Grafana
  shows a gap.
* Backups ran as usual. Their status is written to files on each machine,
  which Prometheus read again once it was back.
* No other failure is known to have happened in that window. Had one
  happened, only the single "Monitoring is down" message would have hinted
  at it.
* No data was lost: the database opened cleanly.

## Timeline (UTC)
| Time | Event |
|---|---|
| 2026-11-29 05:30:29 | node1's weekly check finds a reboot required (kernel and libc updates) and asks Slurm to reboot it after its jobs ([PM-002](pm-002-nodes-running-an-old-kernel.md)'s fix, running for the first time) |
| 05:30:32 | Prometheus receives the stop signal and begins shutting down |
| 05:30:42 | Docker: "Container failed to exit within 10s of signal 15 - using the force", for Prometheus and nine other containers |
| 05:32:16 | Docker is back after the reboot. The other containers start; Prometheus does not |
| 05:42:55 | The gateway's watchdog has seen no heartbeat for 15 minutes and posts "Monitoring is down" to the phone |
| 2026-12-01, shortly before 02:00 | A security review lists node1's containers: Prometheus "Exited (255) 44 hours ago" |
| 02:06:38 | Prometheus started with a two-minute stop grace period; ready, every target up |
| 02:07:46 | Heartbeats again; the watchdog posts "Monitoring is back" |

## Detection
The watchdog on the gateway worked as designed. "Monitoring is down" reached
ntfy 12 minutes after the last heartbeat. But it is sent only once, nothing
followed it up, and the stop was found 44 hours later while reading node1's
container list for an unrelated review.

## Root cause
* **Killed during its shutdown.** Docker gives a container 10 seconds to stop
  before killing it. Prometheus needs longer to close its database, so the
  reboot killed it partway through its shutdown.
* **Why Docker then left it stopped is not established.** The ten other
  force-killed containers logged the same restore errors and started. Being
  killed in the middle of its own shutdown is the one thing that set
  Prometheus apart, and that is what was changed.

**Contributing factors:**
* The watchdog's message is sent once. A single notification is easy to miss.
* The monitoring stack is defined in the training repository, and node1's
  live copy had drifted from it (comments, and `extra_hosts` lines that the
  live copy lacks). Every change there has to be made twice, by hand.
* The first drained reboots ran without a check, afterwards, that every
  service had come back.

## What went well
* The watchdog caught it 12 minutes in, from a different machine, as designed.
* The database was intact, and nothing was lost beyond the gap.
* The fix kept the exact image that was running: the restart pinned it by
  digest ([ADR-0011](../decisions/0011-no-rsa-in-what-the-lab-trusts.md)).

## What went badly
* 44 hours without alerts, ended by chance.

## Action items
| Action | Status | Where |
|---|---|---|
| Give Prometheus two minutes to stop (`stop_grace_period: 2m`) | Done | training repository `docker/monitor/docker-compose.yml`, and node1's copy |
| Make the watchdog repeat "Monitoring is still down" until it is back | Open (owner's decision) | `roles/ntfy` (watchdog script) |
| Bring node1's monitoring compose file back in line with the training repository | Open | training repository `docker/monitor` |

## Lessons
* A restart policy is a promise Docker keeps only when it can. After a
  reboot, check what is running, not what was configured.
* An alert sent once is not a page. Repeat it until it is resolved.
