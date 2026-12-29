"""Gera blocos e transações em um nó regtest isolado."""

import argparse
import json
import socket
import subprocess
import tempfile
from pathlib import Path


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--datadir", type=Path, help="New or empty directory for the regtest node data.")
    args = parser.parse_args()
    data_dir = (args.datadir or Path(tempfile.mkdtemp(prefix="bitcoin-regtest-"))).resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    if any(data_dir.iterdir()):
        parser.error(f"Directory must be empty: {data_dir}")

    options = ["-regtest", f"-datadir={data_dir}", f"-rpcport={free_port()}"]

    def cli(*command: str, wallet: bool = False) -> str:
        wallet_options = ["-rpcwallet=pipeline"] if wallet else []
        result = subprocess.run(
            ["bitcoin-cli", *options, *wallet_options, *command],
            check=False, capture_output=True, text=True,
        )
        if result.returncode:
            raise RuntimeError(result.stderr.strip())
        return result.stdout.strip()

    print(f"Data directory: {data_dir}", flush=True)
    subprocess.run(["bitcoind", *options, "-listen=0", "-daemonwait"], check=True)
    try:
        cli("createwallet", "pipeline")
        mining_address = cli("getnewaddress", wallet=True)
        cli("generatetoaddress", "101", mining_address)

        for address_type, fee in [
            ("legacy", 2), ("p2sh-segwit", 10),
            ("bech32", 50), ("bech32m", 10),
        ]:
            address = cli("getnewaddress", "", address_type, wallet=True)
            # fee_rate recebe sat/vB.
            txid = cli(
                "-named", "sendtoaddress", f"address={address}",
                "amount=1.0", f"fee_rate={fee}", wallet=True,
            )
            block_hash = json.loads(cli("generatetoaddress", "1", mining_address))[0]
            block = json.loads(cli("getblock", block_hash, "3"))
            tx = next(tx for tx in block["tx"] if tx["txid"] == txid)
            script_types = [out["scriptPubKey"]["type"] for out in tx["vout"]]
            print(f"{address_type} | {fee} sat/vB | {txid} | {script_types}")
    finally:
        cli("stop")


if __name__ == "__main__":
    main()
