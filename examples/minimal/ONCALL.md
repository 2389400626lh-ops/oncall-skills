---
service: image-resizer
owner: media-team
last_reviewed: 2026-12-01
spec_version: "0.1"
---

# ONCALL — image-resizer

## Service

Resizes uploaded images into the sizes the site serves. If it is down,
new uploads show placeholder images; existing images keep working.

## SLOs

No formal SLO yet. Informal bar: treat >5% resize failures for 15 min
as page-worthy.

## Dashboards

- [Image resizer overview](https://grafana.acme.internal/d/image-resizer)
  — request rate, failure rate, queue depth.

## Alerts

| Alert | Meaning | Severity |
|---|---|---|
| ImageResizerFailures | >5% failures for 15 min | page |

## Runbooks

- [Resize failures spiking](https://runbooks.acme.internal/image-resizer/failures)

## Dependencies

| Dependency | Owner | If it's down |
|---|---|---|
| Object storage | platform-team | resizes fail; placeholders served |

## Rollback

Redeploy the previous release from the
[deploy pipeline](https://deploy.acme.internal/image-resizer);
takes about 5 minutes and is safe to repeat.

## Escalation

- On-call: [media-team rotation](https://paging.acme.internal/rotations/media).
- No ack in 15 minutes → page the secondary on the same rotation.
- Team channel: `#media-oncall`.
