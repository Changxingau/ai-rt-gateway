#!/usr/bin/env python3
import argparse, sys, time, requests

def read_sse(url, headers, seconds=10):
    with requests.get(url, headers=headers, stream=True, timeout=seconds+5) as r:
        r.raise_for_status()
        r.encoding = "utf-8"
        start = time.time()
        buf = ""
        events = 0
        last_id = None
        for chunk in r.iter_lines(decode_unicode=True):
            if chunk is None: continue
            if chunk.startswith(":"):  # comment/heartbeat
                continue
            if chunk == "":
                # dispatch
                if buf:
                    events += 1
                    buf = ""
                if time.time() - start > seconds:
                    break
                continue
            if chunk.startswith("id:"):
                last_id = chunk[3:].strip()
            elif chunk.startswith("data:"):
                # optionally validate JSON shape (lightweight)
                pass
            buf += chunk + "\n"
        return events, last_id

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--graph", required=True)
    ap.add_argument("--jwt", required=True)
    ap.add_argument("--seconds", type=int, default=10)
    args = ap.parse_args()

    url = f"{args.base}/subscribe?stream=state.matched&domain=rail&graph_id={args.graph}&fps=5"
    headers = {"Authorization": f"Bearer {args.jwt}"}
    evs, last_id = read_sse(url, headers, args.seconds)
    assert evs > 0, "No SSE events received — ensure generator & matcher are running"
    print(f"SSE events received: {evs}, last_id={last_id or 'n/a'}")

    # Test resumption best-effort
    if last_id:
        headers["Last-Event-ID"] = last_id
        evs2, _ = read_sse(url, headers, 5)
        print(f"SSE resumed (best-effort), events: {evs2}")