# SprayTag benchmark report

This directory contains reproducible evaluation harnesses for the fake-account
demo. `experiments.py` runs deterministic in-process checks and writes
`results.json`. `poc_http.py` runs the local HTTP regression harness and writes
`poc_http_results.json`.

## Reproduce

```powershell
python distributed-spray-research/experiments.py
python distributed-spray-research/poc_http.py
```

The benchmark uses only fake accounts and localhost. Results are generated on
the current machine, so timing values should be reported with the machine and
Python version. The complexity-bomb median is an engineering measurement, not
a universal performance claim.

The current scaffold has five distinct behavioral scenarios and replay checks
to reach the requested 13 v1 and 15 v2 case counts. Before presenting a final
research result, replace those replay entries with the full scenario matrix
and record the exact expected status and rationale for each case.

## Interpretation

v1 uses a short IP/account graph window. v2 combines keyed password
fingerprints, real-password tag binding, decayed account velocity, success
burst detection and IP throttling. The expected outcome table is stored in
`results.json` and every case records its observed value.

## Open limitations

The evaluation must retain the known limitations. First-hit ordering can avoid
the failure-before-success gate. Account velocity can be poisoned by repeated
failures. A bounded fingerprint store can evict state after more than 100,000
fingerprints. The HMAC key needs KMS/HSM lifecycle management in production.
IP throttling can affect users behind shared NAT. Demo state is in memory and
resets on process restart.

