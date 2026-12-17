# Security center: defensive fleet integrity exercise

FleetOps already uses per-node mTLS identities, bounded action catalogs and
nonroot agents. The security workspace lets an operator inspect several of
those controls **on demand**, investigate a measured deviation and approve a
limited repair. Service health and security assessment are separate.

## What is actually measured?

| Evidence | Why it matters | What this lab does |
| --- | --- | --- |
| Policy fixture SHA-256 | An unexpected content change needs investigation | Reads a fixed non-executable file and compares it to a known baseline |
| Policy fixture mode | Excessive file permissions increase exposure | Compares actual mode with 0600; the containing directory is private |
| Managed executable SHA-256 and mode | Detects deviation from the locally trusted release catalog | Reads the active artifact, compares digest and 0700 mode |
| Identity key mode | A private identity key should not be broadly accessible | Checks local key metadata against 0600; never reads or exports the key |
| Effective UID and capabilities | Least privilege reduces impact of a compromised process | Measures process EUID and Linux CapEff, expects nonroot and zero effective capabilities |
| NoNewPrivs and Seccomp | Useful defense-in-depth process controls | Reports actual values; they are observations, not a universal compliance policy. Docker mode configures no-new-privileges and drops all capabilities. |

A finding is not proof of a breach. A passing report is not proof that a system
is safe; it covers only the listed controls at the measurement time. An offline
node is shown as unknown; stored observations are historical. The agent and
local release catalog are trusted; there is no remote attestation.

## Guided exercise (four-node lab)

1. Open **Security center** and choose **Audit all nodes**. Select the last
   node and inspect its exact hashes, modes and job ID.
2. Choose **Prepare integrity drill**. Review the actual selected node and
   the proposed fixture mode, then choose **Approve selected action**. The
   system checks all agents again before it changes anything. Rejecting the
   plan performs no mutation.
3. The harmless drill writes fixed alternate content and changes the private
   fixture mode from 0600 to 0644. It does not introduce malware, exploit a
   vulnerability, create persistence, execute attack code or modify host
   security settings. Independent scans verify both deviations. Other nodes
   are remeasured and must retain the same observations.
4. Inspect the findings and job/trace; export the JSON run evidence. The
   dedicated security page keeps the most recent per-node observation outside
   the fleet-wide 50-job window. The audit log records measured findings.
5. Choose **Prepare restore fixture**, review and approve. The agent restores
   the known content and mode, then the controller runs another independent
   audit. Unrelated key/executable/process findings are not silently repaired.

These actions correspond to three real server-verified milestones in Getting
started. They are also included in `scripts/verify-browser.py` and the local
release review. The browser posts only the finite plan and exact enrolled IDs.

### Verify from inside the selected Docker agent

Use the existing Terminal page and copy the local container shell command.
After entering the **selected dedicated lab container**, read the following
without changing anything:

```sh
sha256sum /var/lib/fleet/release/security-lab/managed-policy.conf
stat -c %a /var/lib/fleet/release/security-lab/managed-policy.conf
stat -c %a /tls/identity.key
```

Compare the first two values with the Security center evidence. Do not print
or copy the identity key. The fixed fixture is not an actual access policy;
repairing it only demonstrates the integrity-and-permissions lifecycle.

## If a real machine may have been compromised

Preserve evidence, assess scope, validate against independently trusted
artifacts and logs, follow the organization's incident isolation procedure,
and rotate affected credentials after containment. Do not assume a remote
agent on a potentially compromised system can provide trustworthy proof, or
replace forensic evidence with a known file before collecting it. Real-world
coverage would require separate trusted logging, endpoint monitoring, OS
patch assessment, configuration baselines and incident-response controls.
This portfolio lab deliberately does not offer those capabilities.
