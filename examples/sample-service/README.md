# checkout-api (fictional example)

This directory contains a complete, filled-in `ONCALL.md` for a
fictional service, `checkout-api`, showing every required section from
the [spec](../../spec/ONCALL.md) plus a few optional ones.

Everything here is invented for illustration: the service, the team,
the `*.acme.internal` links, and all numbers (SLOs, thresholds,
timings) are plausible examples, not measurements from a real system.
Copy the structure, replace every fact with your own service's.

Validate it with:

```sh
python3 ../../tools/validate_oncall.py ONCALL.md
```
