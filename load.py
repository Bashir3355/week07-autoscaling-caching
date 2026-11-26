"""Generate sustained, concurrent requests to the local compute route."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from time import monotonic
from urllib.error import HTTPError
from urllib.request import urlopen


def worker(deadline):
    counts = Counter()
    while monotonic() < deadline:
        try:
            with urlopen("http://127.0.0.1:8080/api/compute", timeout=12) as response:
                response.read()
                counts[str(response.status)] += 1
        except HTTPError as error:
            with error:
                counts[str(error.code)] += 1
        except OSError:
            counts["connection error"] += 1
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=45)
    parser.add_argument("--clients", type=int, default=32)
    args = parser.parse_args()
    if args.seconds < 1 or args.clients < 1:
        parser.error("seconds and clients must both be positive")

    deadline = monotonic() + args.seconds
    print(f"Sending compute traffic with {args.clients} clients for {args.seconds}s.", flush=True)
    totals = Counter()
    with ThreadPoolExecutor(max_workers=args.clients) as pool:
        for result in pool.map(worker, [deadline] * args.clients):
            totals.update(result)
    print("Responses:", dict(totals))
    if not totals or set(totals) != {"200"}:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
