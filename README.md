# TxFlow Bridge — security mapping

Pre-audit contract graph for TxFlow's Arbitrum `Bridge2` contract (`0xcDE3F99bCB4c91e19124e41730489EAeFEc24565`, Arbitrum One): everything downstream it depends on, everything upstream that holds power over it, every proxy resolved through to real logic, and the live on-chain state at time of snapshot — plus an explicit list of what couldn't be resolved.

This is a mapping exercise, not an exploitability assessment: it exists so a subsequent audit has the complete graph in front of it before it starts, rather than discovering mid-review that the real risk lives in a contract, key, or role the target's own source never mentions.

## Start here

**[`mapping/REPORT.md`](./mapping/REPORT.md)** — the full write-up. A designed HTML version is also included at [`mapping/REPORT.html`](./mapping/REPORT.html) (open locally, or view the [published artifact](https://claude.ai/code/artifact/af7da76c-a26b-4108-b154-37f76c1dec54)).

**[`audit/AUDIT.md`](./audit/AUDIT.md)** — the follow-on exploitability audit that consumed this map: whether an unprivileged, low-capital attacker can extract protocol-scale value or seize control. **Result: 0 qualifying findings**, with the verification receipts and 26 dismissed candidates behind that result. Designed version at [`audit/AUDIT.html`](./audit/AUDIT.html) ([published artifact](https://claude.ai/code/artifact/0ac8209f-1220-43ec-bbdb-f39d1ea90b46)).

## Layout

```
mapping/
  REPORT.md / REPORT.html   the full mapping report
  facts.json                every finding as structured data (source of truth behind the report)
  diffs/                    byte-for-byte diffs vs. the known-good Hyperliquid baseline

contracts/
  txflow/                   Bridge2, Signature, BatchDeposit, USDCTestToken — as verified on Arbiscan,
                             plus the exact OpenZeppelin 5.4.0 / Arbitrum dependency tree that compiled
                             into the deployed bytecode (contracts/txflow/lib/)
  reference/
    hyperliquid/             Hyperliquid's own public Bridge2.sol / Signature.sol — the contract TxFlow's
                             bridge is forked from, used as the known-good comparison baseline
    usdc/                    the token the bridge custodies, resolved through its proxy: proxy/ (FiatTokenProxy)
                             and implementation/ (FiatTokenV2_2, Circle's real logic)

verification/
  *-etherscan-verification.json   raw Etherscan standard-json-input verification payloads (full provenance)
  scripts/                        the two scripts used to read live on-chain state and event history —
                                   re-run them against Arbitrum any time to re-verify this snapshot
```

## Headline findings

- **The discovery brief's explorer link was wrong.** It pointed at Ethereum mainnet; the contract is deployed on **Arbitrum One**. `eth_getCode` on chain 1 returns `0x`.
- **No owner or admin role exists.** Every privileged action is gated by off-chain EOA signature quorum across two independent 4-key clusters (hot / cold) — the real authority graph runs through keys the contract's own code never names as addresses.
- **Lockers and finalizers are currently the same 4 hot keys**, with no independent third party holding either role — confirmed via event history and direct state reads, not just the code path.
- **`Bridge2.sol` / `Signature.sol` are a clean fork of Hyperliquid's own live bridge contracts** — diffed byte-for-byte, only cosmetic rebranding and the (correct, necessary) EIP-712 domain change survive.
- **The bridge's transfer history contains 8 unverified lookalike/spam token contracts** (Unicode-homoglyph "USDC" impersonators, a fake "bridge coin," unlabeled dust) — all inbound-only, no code path into the bridge's real logic, but worth knowing about before anyone reads that history at face value.

Full detail, live-state tables, and the 9-item unresolved-gaps list are in [`mapping/REPORT.md`](./mapping/REPORT.md).

## Reproducing the live-state reads

```
export ETHERSCAN_API_KEY=<your key>   # free tier at https://etherscan.io/apis
pip install pycryptodome eth-abi
python3 verification/scripts/read_live_state.py
python3 verification/scripts/read_events_and_balances.py
```

Both talk to the Etherscan v2 unified API against chain 42161 (Arbitrum One) and reproduce the state/event/balance figures in the report as of whenever you run them.
