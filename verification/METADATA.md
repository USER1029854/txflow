# Verification metadata

Raw provenance for every verified-source claim made in [`mapping/REPORT.md`](../mapping/REPORT.md). All reads are against **Arbitrum One (chainid 42161)** via the Etherscan v2 unified API, this session (2026-08-15).

## Bridge2 ("TxFlow Bridge")

| | |
|---|---|
| Address | `0xcDE3F99bCB4c91e19124e41730489EAeFEc24565` |
| Deploy tx | `0x2ebb1ced884e98e40b3477c35f7f9096381a7f4d4f09475c7f4eb286a8f1978d` |
| Deploy block | 440,058,526 |
| Deploy time | 2026-03-09T18:14:35Z |
| Deployer | `0x24E2A6af03F80F8600d60c0b7DE061dF47898A4a` (nonce 1, no ongoing privilege) |
| Compiler | v0.8.28+commit.7893614a, 200 optimizer runs, EVM target `cancun` |
| Proxy | No (Etherscan flag + manual source review agree) |
| Raw verification payload | [`bridge2-etherscan-verification.json`](./bridge2-etherscan-verification.json) — full standard-json-input as submitted to Etherscan; `contracts/txflow/` is this payload's `sources` unpacked to disk |

## USDC (the only token the bridge custodies)

| | |
|---|---|
| Address (proxy) | `0xaf88d065e77c8cC2239327C5EDb3A432268e5831` |
| Proxy type | `FiatTokenProxy` — Circle's own legacy pre-EIP-1967 `AdminUpgradeabilityProxy` |
| Proxy admin | `0xc7a599037fDa4Ff8029df9a042Af6053d061ebc9` (read from storage slot `0`; the EIP-1967 admin slot is empty, confirming the legacy pattern) |
| Implementation | `0x86E721b43d4ECFa71119Dd38c0f938A75Fdb57B3` — `FiatTokenV2_2`, compiler v0.6.12+commit.27d51765 |
| Raw verification payloads | [`usdc-proxy-etherscan-verification.json`](./usdc-proxy-etherscan-verification.json), [`usdc-implementation-etherscan-verification.json`](./usdc-implementation-etherscan-verification.json) |

Genuineness was cross-checked against Circle's own public announcement of this address as native Arbitrum USDC, independent of Arbiscan's label.

## Validator set reconstruction

The contract stores only `keccak256` checkpoints (`hotValidatorSetHash` / `coldValidatorSetHash`), never a raw address list. To recover the actual current membership:

1. Decoded the constructor's ABI-encoded arguments (the epoch-0 hot/cold address lists and powers) from the deployment transaction's input data.
2. Recomputed `keccak256(abi.encode(validators, powers, epoch))` locally for `epoch = 1` using those same epoch-0 addresses.
3. Compared against the live `hotValidatorSetHash()` / `coldValidatorSetHash()` reads — exact match, both hashes.

That match is a cryptographic proof that validator-set *membership* has not changed since deployment; only the epoch counter advanced (via one `RequestedValidatorSetUpdate`/`FinalizedValidatorSetUpdate` event pair at block 445,022,014 / 2026-03-24T03:15:09Z). `verification/scripts/read_live_state.py` reproduces the hash reads; the constructor-argument decode is a one-off (see `mapping/facts.json` for the recovered addresses/powers).

## Known-good baseline

`contracts/reference/hyperliquid/` was pulled from `github.com/hyperliquid-dex/contracts` (public repo, `master` branch) on 2026-08-15 and is the diff target for `mapping/diffs/`.
