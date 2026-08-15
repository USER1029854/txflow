import json
import os
import subprocess
import time
from Crypto.Hash import keccak
from eth_abi import decode as abi_decode

# Get a free key at https://etherscan.io/apis (the v2 unified API covers all chains, including Arbitrum)
APIKEY = os.environ["ETHERSCAN_API_KEY"]
BRIDGE = "0xcde3f99bcb4c91e19124e41730489eaefec24565"
USDC = "0xaf88d065e77c8cc2239327c5edb3a432268e5831"
CHAINID = 42161

def get(url):
    for attempt in range(6):
        out = subprocess.run(["curl", "-s", url], capture_output=True, text=True).stdout
        time.sleep(0.4)
        try:
            d = json.loads(out)
        except json.JSONDecodeError:
            time.sleep(1)
            continue
        blob = json.dumps(d).lower()
        if "rate limit" in blob:
            time.sleep(1.5)
            continue
        return d
    return {"error": "max retries"}

def selector(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return "0x" + k.hexdigest()[:8]

def topic(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return "0x" + k.hexdigest()

def eth_call(to, data):
    url = f"https://api.etherscan.io/v2/api?chainid={CHAINID}&module=proxy&action=eth_call&to={to}&data={data}&tag=latest&apikey={APIKEY}"
    d = get(url)
    return d.get("result")

def get_logs(address, topic0, fromBlock="0", toBlock="latest"):
    url = f"https://api.etherscan.io/v2/api?chainid={CHAINID}&module=logs&action=getLogs&address={address}&topic0={topic0}&fromBlock={fromBlock}&toBlock={toBlock}&apikey={APIKEY}"
    d = get(url)
    return d.get("result", [])

def get_code(addr):
    url = f"https://api.etherscan.io/v2/api?chainid={CHAINID}&module=proxy&action=eth_getCode&address={addr}&tag=latest&apikey={APIKEY}"
    d = get(url)
    return d.get("result", "0x")

print("=== ModifiedLocker events (all-time) ===")
logs = get_logs(BRIDGE, topic("ModifiedLocker(address,bool)"))
print(f"count: {len(logs)}")
for l in logs:
    addr = "0x" + l["topics"][1][-40:]
    isLocker = int(l["data"], 16) != 0
    print(f"  block {int(l['blockNumber'],16)}: {addr} -> isLocker={isLocker}  tx={l['transactionHash']}")

print("\n=== ModifiedFinalizer events (all-time) ===")
logs = get_logs(BRIDGE, topic("ModifiedFinalizer(address,bool)"))
print(f"count: {len(logs)}")
for l in logs:
    addr = "0x" + l["topics"][1][-40:]
    isFinalizer = int(l["data"], 16) != 0
    print(f"  block {int(l['blockNumber'],16)}: {addr} -> isFinalizer={isFinalizer}  tx={l['transactionHash']}")

print("\n=== RequestedValidatorSetUpdate events (all-time) ===")
logs = get_logs(BRIDGE, topic("RequestedValidatorSetUpdate(uint64,bytes32,bytes32,uint64)"))
print(f"count: {len(logs)}")
for l in logs:
    print(f"  block {int(l['blockNumber'],16)}: tx={l['transactionHash']} data={l['data']}")

print("\n=== FinalizedValidatorSetUpdate events (all-time) ===")
logs = get_logs(BRIDGE, topic("FinalizedValidatorSetUpdate(uint64,bytes32,bytes32)"))
print(f"count: {len(logs)}")
for l in logs:
    print(f"  block {int(l['blockNumber'],16)}: tx={l['transactionHash']} data={l['data']}")

print("\n=== ChangedLockerThreshold / DisputePeriod / BlockDuration events ===")
for sig in ["ChangedDisputePeriodSeconds(uint64)","ChangedBlockDurationMillis(uint64)","ChangedLockerThreshold(uint64)"]:
    logs = get_logs(BRIDGE, topic(sig))
    print(f"  {sig}: count={len(logs)}")
    for l in logs:
        print(f"    block {int(l['blockNumber'],16)}: tx={l['transactionHash']} data={l['data']}")

print("\n=== USDC balanceOf(bridge) ===")
sel = selector("balanceOf(address)")
data = sel + BRIDGE[2:].rjust(64, "0")
res = eth_call(USDC, data)
print("raw:", res)
if res and res != "0x":
    bal = int(res, 16)
    print(f"balance: {bal} raw units, {bal/1e6:,.2f} USDC (assuming 6 decimals)")

print("\n=== Validator address code check (EOA vs contract) ===")
addrs = {
  "HOT-1": "0x31f7babd4e0649983aa2c5d4229fd4b0a53c8134",
  "HOT-2": "0xf4e71b19749df62b1696fa017d07806ba7e426e7",
  "HOT-3": "0xe715d160cb48afaacc29716c39fe8e3925388aa0",
  "HOT-4": "0xb4ff72f641e32cdcce4ed47bf729108fc6f102a0",
  "COLD-1": "0xc20ca0e8d9eb1d4c68f4ea38f3ce3dbc848f0fd6",
  "COLD-2": "0xae4f28b7ee42cb0b0be6ebe279ef4846197c96e2",
  "COLD-3": "0x5121a8245c820613f1787734d7da0d9cc50960cf",
  "COLD-4": "0xd8048e11796d96b41b685c9420fb7d9e98946aa9",
}
for label, a in addrs.items():
    code = get_code(a)
    kind = "CONTRACT" if code and code != "0x" else "EOA (no code)"
    print(f"  {label} {a}: {kind}  (codelen={len(code)-2 if code else 0})")
