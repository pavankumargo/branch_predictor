#!/usr/bin/env python3
"""
Branch trace pattern analyzer.

Input format (whitespace or comma separated):
    address outcome
Examples:
    0x400120 1
    400124 0
    4194600,1

Outputs a summary CSV set and optional plots. Address values are parsed as
integers and represented as 64-bit hexadecimal strings for analysis.

Usage:
    python branch_patterns.py trace.txt --out results
    python branch_patterns.py trace.txt --out results --region-sizes 256 4096 65536 1048576
    python branch_patterns.py trace.txt --plots
"""
import argparse
import os
import re
from collections import Counter, defaultdict

import numpy as np
import pandas as pd


def parse_address(token):
    token = token.strip().rstrip(",")
    # Treat 0x-prefixed values as hex; otherwise treat addresses as hex by default.
    if token.lower().startswith("0x"):
        value = int(token, 16)
    else:
        # The assignment says addresses are in hex, so unprefixed addresses are hex too.
        value = int(token, 16)
    if value < 0 or value >= 2**64:
        raise ValueError(f"Address outside unsigned 64-bit range: {token}")
    return value


def load_trace(path):
    rows = []
    errors = []
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line_no, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = re.split(r"[\s,;]+", line)
            if len(parts) < 2:
                errors.append((line_no, line, "expected address and outcome"))
                continue
            try:
                address = parse_address(parts[0])
                outcome = int(parts[1], 10)
                if outcome not in (0, 1):
                    raise ValueError("outcome must be 0 or 1")
                rows.append((line_no, address, outcome))
            except Exception as exc:
                errors.append((line_no, line, str(exc)))

    if not rows:
        raise ValueError("No valid trace records found. Expected: <hex_address> <0-or-1>.")
    df = pd.DataFrame(rows, columns=["line", "address", "outcome"])
    df["address64"] = df["address"].map(lambda x: f"0x{x:016X}")
    df["taken"] = df["outcome"]
    df["not_taken"] = 1 - df["outcome"]
    df["low_12_bits"] = df["address"].map(lambda x: x & 0xFFF)
    df["low_16_bits"] = df["address"].map(lambda x: x & 0xFFFF)
    df["upper_32_bits"] = df["address"].map(lambda x: x >> 32)
    df["low_6_bits"] = df["address"].map(lambda x: x & 0x3F)
    df["bit_string"] = df["address"].map(lambda x: f"{x:064b}")
    return df, errors


def entropy_binary(taken, not_taken):
    n = taken + not_taken
    if n == 0:
        return 0.0
    p = taken / n
    q = not_taken / n
    ans = 0.0
    for x in (p, q):
        if x > 0:
            ans -= x * np.log2(x)
    return float(ans)


def branch_summary(df):
    g = df.groupby("address", sort=False)["outcome"]
    out = g.agg(
        occurrences="size",
        taken_count="sum",
        taken_rate="mean",
        first_line="idxmin",
        last_line="idxmax",
        unique_outcomes="nunique",
    ).reset_index()
    # first_line/last_line above are DataFrame indices; replace with trace line numbers.
    line_map = df.reset_index().groupby("address")["line"].agg(["min", "max"])
    out = out.drop(columns=["first_line", "last_line"]).merge(
        line_map, on="address", how="left"
    ).rename(columns={"min": "first_line", "max": "last_line"})
    out["not_taken_count"] = out["occurrences"] - out["taken_count"]
    out["majority_prediction_accuracy"] = np.maximum(
        out["taken_rate"], 1 - out["taken_rate"]
    )
    out["majority_misprediction_rate"] = 1 - out["majority_prediction_accuracy"]
    out["outcome_entropy_bits"] = [
        entropy_binary(int(t), int(n))
        for t, n in zip(out["taken_count"], out["not_taken_count"])
    ]
    out["address64"] = out["address"].map(lambda x: f"0x{x:016X}")
    out["aligned_4byte"] = out["address"].map(lambda x: x % 4 == 0)
    return out.sort_values(["occurrences", "address"], ascending=[False, True])


def region_summary(df, region_sizes):
    outputs = []
    for size in region_sizes:
        if size <= 0 or (size & (size - 1)) != 0:
            raise ValueError(f"Region size must be a positive power of two: {size}")
        temp = df.copy()
        temp["region_base"] = (temp["address"] // size) * size
        g = temp.groupby("region_base")["outcome"]
        s = g.agg(
            branches="size",
            taken_count="sum",
            taken_rate="mean",
            unique_static_branches=lambda x: temp.loc[x.index, "address"].nunique(),
        ).reset_index()
        s["not_taken_count"] = s["branches"] - s["taken_count"]
        s["region_size_bytes"] = size
        s["region_end_exclusive"] = s["region_base"] + size
        s["region_start64"] = s["region_base"].map(lambda x: f"0x{x:016X}")
        s["region_end64_exclusive"] = s["region_end_exclusive"].map(lambda x: f"0x{x:016X}")
        s["outcome_entropy_bits"] = [
            entropy_binary(int(t), int(n))
            for t, n in zip(s["taken_count"], s["not_taken_count"])
        ]
        outputs.append(s)
    return pd.concat(outputs, ignore_index=True)


def transition_summary(df):
    # Overall adjacent dynamic outcomes: TT, TN, NT, NN.
    prev = df["outcome"].shift(1)
    valid = prev.notna()
    trans = pd.crosstab(prev[valid].astype(int), df.loc[valid, "outcome"])
    for idx in (0, 1):
        if idx not in trans.index:
            trans.loc[idx] = 0
    for col in (0, 1):
        if col not in trans.columns:
            trans[col] = 0
    trans = trans.sort_index().sort_index(axis=1)
    trans.index = ["previous_0", "previous_1"]
    trans.columns = ["current_0", "current_1"]
    trans.to_csv  # Keep this as a DataFrame for the caller.

    # Same-static-branch transitions, skipping intervening branches in the trace.
    same_branch_rows = []
    for address, grp in df.groupby("address", sort=False):
        outcomes = grp["outcome"].to_numpy()
        if len(outcomes) < 2:
            continue
        for a, b in zip(outcomes[:-1], outcomes[1:]):
            same_branch_rows.append((int(a), int(b)))
    same = pd.DataFrame(same_branch_rows, columns=["previous_outcome", "current_outcome"])
    if len(same):
        same_table = pd.crosstab(same["previous_outcome"], same["current_outcome"])
    else:
        same_table = pd.DataFrame()
    return trans, same_table


def history_pattern_summary(df, max_history=4):
    """
    For each branch address, test whether the last k outcomes of THAT SAME
    branch predict its next outcome. This is a diagnostic, not a full predictor
    simulation: no finite table aliasing or global history is modeled.
    """
    rows = []
    for address, grp in df.groupby("address", sort=False):
        outcomes = grp["outcome"].tolist()
        for k in range(1, max_history + 1):
            if len(outcomes) <= k:
                continue
            counts = defaultdict(Counter)
            for i in range(k, len(outcomes)):
                hist = tuple(outcomes[i-k:i])
                counts[hist][outcomes[i]] += 1
            correct = sum(max(c.values()) for c in counts.values())
            tested = sum(sum(c.values()) for c in counts.values())
            rows.append({
                "address64": f"0x{address:016X}",
                "address": address,
                "history_length": k,
                "tested_predictions": tested,
                "distinct_histories": len(counts),
                "history_lookup_accuracy": correct / tested if tested else np.nan,
            })
    return pd.DataFrame(rows)


def bit_summary(df):
    rows = []
    outcomes = df["outcome"].to_numpy()
    addresses = df["address"].to_numpy(dtype=np.uint64)
    for bit in range(64):
        values = ((addresses >> np.uint64(bit)) & np.uint64(1)).astype(int)
        counts = Counter()
        for bitval, outcome in zip(values, outcomes):
            counts[(int(bitval), int(outcome))] += 1
        total = len(outcomes)
        same = max(counts[(0, 0)] + counts[(1, 0)],
                   counts[(0, 1)] + counts[(1, 1)])
        # Empirical conditional majority accuracy using this one bit as a feature.
        correct = 0
        for bitval in (0, 1):
            zero = counts[(bitval, 0)]
            one = counts[(bitval, 1)]
            correct += max(zero, one)
        rows.append({
            "address_bit": bit,
            "outcome_rate_when_bit_0": (
                counts[(0, 1)] / (counts[(0, 0)] + counts[(0, 1)])
                if counts[(0, 0)] + counts[(0, 1)] else np.nan
            ),
            "outcome_rate_when_bit_1": (
                counts[(1, 1)] / (counts[(1, 0)] + counts[(1, 1)])
                if counts[(1, 0)] + counts[(1, 1)] else np.nan
            ),
            "one_bit_majority_accuracy": correct / total if total else np.nan,
        })
    return pd.DataFrame(rows)


def make_plots(df, branches, regions, outdir):
    import matplotlib.pyplot as plt

    os.makedirs(outdir, exist_ok=True)
    # Static branches: most frequently seen, colored by taken rate.
    top = branches.head(40).sort_values("occurrences")
    if len(top):
        plt.figure(figsize=(10, max(4, len(top) * 0.22)))
        plt.barh(top["address64"], top["taken_rate"])
        plt.xlabel("Taken rate")
        plt.ylabel("Static branch address (64-bit hex)")
        plt.xlim(0, 1)
        plt.title("Taken rate of the 40 most frequent static branches")
        plt.tight_layout()
        plt.savefig(os.path.join(outdir, "top_branch_taken_rates.png"), dpi=160)
        plt.close()

    # Taken rate by region for each region size.
    for size, grp in regions.groupby("region_size_bytes"):
        grp = grp.sort_values("region_base")
        if len(grp) > 200:
            grp = grp.nlargest(200, "branches").sort_values("region_base")
        plt.figure(figsize=(12, 4))
        labels = grp["region_start64"].tolist()
        plt.bar(range(len(grp)), grp["taken_rate"])
        plt.xticks(range(len(grp)), labels, rotation=90, fontsize=7)
        plt.ylabel("Taken rate")
        plt.xlabel("Region start address")
        plt.ylim(0, 1)
        plt.title(f"Taken rate by {size}-byte address region")
        plt.tight_layout()
        plt.savefig(os.path.join(outdir, f"region_taken_rate_{size}B.png"), dpi=160)
        plt.close()

    # Overall outcome sequence, first 5000 events.
    n = min(len(df), 5000)
    plt.figure(figsize=(12, 3))
    plt.plot(np.arange(n), df["outcome"].iloc[:n], ".", markersize=2)
    plt.xlabel("Dynamic branch event index")
    plt.ylabel("Outcome (0=NT, 1=T)")
    plt.yticks([0, 1], ["NT (0)", "T (1)"])
    plt.title(f"First {n} dynamic branch outcomes")
    plt.tight_layout()
    plt.savefig(os.path.join(outdir, "outcome_timeline.png"), dpi=160)
    plt.close()


def main():
    parser = argparse.ArgumentParser(description="Analyze address/outcome branch traces.")
    parser.add_argument("trace", help="Input trace file")
    parser.add_argument("--out", default="branch_analysis", help="Output directory")
    parser.add_argument(
        "--region-sizes", nargs="+", type=int,
        default=[256, 4096, 65536, 1048576],
        help="Power-of-two region sizes in bytes (default: 256 4096 65536 1048576)"
    )
    parser.add_argument("--max-history", type=int, default=4,
                        help="Maximum same-branch history length to test (default: 4)")
    parser.add_argument("--plots", action="store_true", help="Generate PNG plots")
    args = parser.parse_args()

    os.makedirs(args.out, exist_ok=True)
    df, errors = load_trace(args.trace)
    branches = branch_summary(df)
    regions = region_summary(df, args.region_sizes)
    transitions, same_transitions = transition_summary(df)
    histories = history_pattern_summary(df, args.max_history)
    bits = bit_summary(df)

    # Enriched event-level trace: preserves dynamic order.
    event_cols = [
        "line", "address64", "outcome", "low_6_bits", "low_12_bits",
        "low_16_bits", "upper_32_bits", "bit_string"
    ]
    df[event_cols].to_csv(os.path.join(args.out, "events_64bit.csv"), index=False)
    branches.to_csv(os.path.join(args.out, "per_branch_summary.csv"), index=False)
    regions.to_csv(os.path.join(args.out, "region_summary.csv"), index=False)
    transitions.to_csv(os.path.join(args.out, "global_outcome_transitions.csv"))
    same_transitions.to_csv(os.path.join(args.out, "same_branch_outcome_transitions.csv"))
    histories.to_csv(os.path.join(args.out, "same_branch_history_accuracy.csv"), index=False)
    bits.to_csv(os.path.join(args.out, "address_bit_correlations.csv"), index=False)

    if errors:
        pd.DataFrame(errors, columns=["line", "raw_text", "error"]).to_csv(
            os.path.join(args.out, "parse_errors.csv"), index=False
        )

    total = len(df)
    taken = int(df["outcome"].sum())
    print(f"Loaded {total:,} valid dynamic branch events.")
    print(f"Unique static branch addresses: {df['address'].nunique():,}")
    print(f"Overall taken rate: {taken / total:.3%}; not-taken rate: {(total-taken) / total:.3%}")
    print(f"Output directory: {os.path.abspath(args.out)}")
    print("Key files:")
    print("  events_64bit.csv                    - each event, in original trace order")
    print("  per_branch_summary.csv              - per-address frequency and bias")
    print("  region_summary.csv                  - address-region outcome rates")
    print("  global_outcome_transitions.csv      - consecutive dynamic outcome patterns")
    print("  same_branch_outcome_transitions.csv - successive outcomes for each static branch")
    print("  same_branch_history_accuracy.csv    - same-branch history lookup diagnostic")
    print("  address_bit_correlations.csv        - outcome rates conditioned on each address bit")
    if errors:
        print(f"Skipped {len(errors)} malformed line(s); see parse_errors.csv.")
    if args.plots:
        make_plots(df, branches, regions, args.out)
        print("Plots saved as PNG files.")


if __name__ == "__main__":
    main()
