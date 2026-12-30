# Aetheris laboratory v1

**Development only. No monetary value. Not the official SMW chain.**

This fork adds a separate registered `aetheris-lab` profile to the upstream
MIT-licensed PC node implementation. It does not alter upstream network profiles.
Use a fresh directory and an isolated environment, not the original SUMUWW
database, wallets, binaries, public nodes, or startup scripts.

| Setting | Laboratory value |
| --- | --- |
| Profile | aetheris-lab |
| Protocol identity | aetheris-isolated-lab-v1 |
| Address prefix | aetherislab |
| Wire magic | a37e4101 |
| Genesis | Independent, deterministic; zero output value |
| Genesis hash (display order) | `5258035e2890180ca1d1adb7594ee84a262834798afa53ccc36bb424a2252311` |
| Mining | Easy regtest proof of work, no retarget |
| Issuance | Original shared subsidy rules retained for testing; not final tokenomics |
| Transport | Direct numeric loopback only; no LAN, public internet, automatic discovery, Tor or seeds |

## Verification

From `PC/Source`, run the dependency-free identity and transport-policy tests
in an isolated local environment with Python 3.12:

```sh
python -m unittest discover -s tests -p 'test_aetheris_lab.py' -v
python -m unittest discover -s tests -p 'test_profiles.py' -v
```

The upstream CLI recognizes `--network aetheris-lab`. The peer daemon rejects
external transport options for this profile. Other upstream profiles are still
present; do not run them or the upstream GUI as part of Aetheris experiments.
The application checks are not a substitute for OS-level network isolation.

Before a full node or wallet run, audit and install verified dependencies in a
fresh environment. Run `python -m unittest discover -s tests -p 'test_aetheris_lab_node.py' -v` to exercise local block relay and rejection of external settings. Full node, wallet and RPC require additional integration tests before any deployment. Test coins have no market
value. No public release, ownership transfer, or production supply is implied.
