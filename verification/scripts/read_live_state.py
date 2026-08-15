import json
import os
import subprocess
import sys
import time
from Crypto.Hash import keccak

# Get a free key at https://etherscan.io/apis (the v2 unified API covers all chains, including Arbitrum)
APIKEY = os.environ["ETHERSCAN_API_KEY"]
BRIDGE = "0xcde3f99bcb4c91e19124e41730489eaefec24565"
CHAINID = 42161

def selector(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return "0x" + k.hexdigest()[:8]

def eth_call(to, data, block="latest"):
    for attempt in range(5):
        url = f"https://api.etherscan.io/v2/api?chainid={CHAINID}&module=proxy&action=eth_call&to={to}&data={data}&tag={block}&apikey={APIKEY}"
        out = subprocess.run(["curl", "-s", url], capture_output=True, text=True).stdout
        time.sleep(0.4)
        try:
            d = json.loads(out)
        except json.JSONDecodeError:
            time.sleep(1)
            continue
        if "error" in d:
            if "rate limit" in json.dumps(d).lower():
                time.sleep(1.5)
                continue
            return None, d["error"]
        if isinstance(d.get("result"), str) and "rate limit" in d.get("result","").lower():
            time.sleep(1.5)
            continue
        return d.get("result"), None
    return None, "max retries exceeded"

def decode_address(hexresult):
    return "0x" + hexresult[-40:]

def decode_uint(hexresult):
    return int(hexresult, 16)

def decode_bool(hexresult):
    return int(hexresult, 16) != 0

def decode_bytes32(hexresult):
    return hexresult

def call_simple(name, sig, decoder):
    sel = selector(sig)
    res, err = eth_call(BRIDGE, sel)
    if err:
        print(f"{name}: ERROR {err}")
        return None
    val = decoder(res)
    print(f"{name}: {val}   (raw={res})")
    return val

if __name__ == "__main__":
    print("=== Bridge2 live state (Arbitrum One, chain 42161) ===")
    call_simple("usdcToken()", "usdcToken()", decode_address)
    call_simple("hotValidatorSetHash()", "hotValidatorSetHash()", decode_bytes32)
    call_simple("coldValidatorSetHash()", "coldValidatorSetHash()", decode_bytes32)
    call_simple("epoch()", "epoch()", decode_uint)
    call_simple("totalValidatorPower()", "totalValidatorPower()", decode_uint)
    call_simple("nValidators()", "nValidators()", decode_uint)
    call_simple("disputePeriodSeconds()", "disputePeriodSeconds()", decode_uint)
    call_simple("blockDurationMillis()", "blockDurationMillis()", decode_uint)
    call_simple("lockerThreshold()", "lockerThreshold()", decode_uint)
    call_simple("paused()", "paused()", decode_bool)

    print("\n--- pendingValidatorSetUpdate() ---")
    sel = selector("pendingValidatorSetUpdate()")
    res, err = eth_call(BRIDGE, sel)
    if res:
        raw = res[2:]
        words = [raw[i:i+64] for i in range(0, len(raw), 64)]
        labels = ["epoch","totalValidatorPower","updateTime","updateBlockNumber","nValidators","hotValidatorSetHash","coldValidatorSetHash"]
        for lbl, w in zip(labels, words):
            print(f"  {lbl}: {int(w,16)} (0x{w})")

    print("\n--- getLockersVotingLock() ---")
    sel = selector("getLockersVotingLock()")
    res, err = eth_call(BRIDGE, sel)
    print("  raw:", res)
