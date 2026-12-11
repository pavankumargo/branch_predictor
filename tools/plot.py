
import re
import argparse
import matplotlib.pyplot as plt

# ---------------------------------------
# Command line arguments
# ---------------------------------------

parser = argparse.ArgumentParser(
    description="Plot branch predictor performance"
)

parser.add_argument("filename", help="Input results file")

parser.add_argument(
    "--xaxis",
    choices=["storage", "history"],
    default="storage",
    help="Plot against storage or history"
)

args = parser.parse_args()

import os

os.makedirs("plots", exist_ok=True)

file_prefix = os.path.splitext(os.path.basename(args.filename))[0]

# ---------------------------------------
# Parse input file
# ---------------------------------------

results = []

current_history = None
current = None

def save_result():
    global current

    if current is not None:
        total = current["branches"]
        misses = current["mispredictions"]

        if total > 0:
            current["accuracy"] = 100 * (1 - misses / total)
        else:
            current["accuracy"] = 0

        results.append(current)

    current = None


with open(args.filename, "r", encoding="utf-8-sig") as file:

    for line in file:
        line = line.strip()

        if not line:
            continue

        # History header (optional)
        match = re.search(
            r"history\s*bits\s*=\s*['\"]?(\d+)['\"]?",
            line,
            re.IGNORECASE
        )

        if match:
            save_result()
            current_history = int(match.group(1))
            continue

        # Predictor header
        match = re.search(
            r"predictor:\s*(.*?)\s*\((\d+)\s*bits\)",
            line,
            re.IGNORECASE
        )

        if match:
            save_result()

            current = {
                "predictor": match.group(1),
                "storage": int(match.group(2)),
                "history": current_history,
                "branches": 0,
                "mispredictions": 0,
                "accuracy": 0,
                "mpki": None
            }
            continue

        if current is None:
            continue

        # Trace output
        match = re.search(
            r"\S+\.trace\.gz\s+(\d+)\s+(\d+)\s+[\d.]+%\s+([\d.]+)",
            line
        )

        if match:
            current["branches"] += int(match.group(1))
            current["mispredictions"] += int(match.group(2))
            continue

        # Average MPKI
        match = re.search(
            r"average MPKI:\s*([\d.]+)",
            line,
            re.IGNORECASE
        )

        if match:
            current["mpki"] = float(match.group(1))

save_result()

if not results:
    raise ValueError("No predictor results found in file!")

# ---------------------------------------
# Validate selected X-axis
# ---------------------------------------

if args.xaxis == "history":
    results = [
        r for r in results
        if r["history"] is not None
    ]

if not results:
    raise ValueError(
        f"No results available for x-axis: {args.xaxis}"
    )

# Sort results
results.sort(key=lambda r: r[args.xaxis])

x = [r[args.xaxis] for r in results]
accuracy = [r["accuracy"] for r in results]
mpki = [r["mpki"] for r in results]

# ---------------------------------------
# Print experiment summary
# ---------------------------------------

print("\nExperiment Summary")
print("-" * 85)

for r in results:
    print(
        f"Predictor: {r['predictor']:<12} "
        f"Storage: {r['storage']:>8} bits  "
        f"History: {str(r['history']):>4}  "
        f"Accuracy: {r['accuracy']:.2f}%  "
        f"MPKI: {r['mpki']}"
    )

print("-" * 85)

# ---------------------------------------
# Plot accuracy
# ---------------------------------------

plt.figure(figsize=(9, 5))

plt.plot(
    x,
    accuracy,
    marker="o",
    linewidth=2,
    markersize=7
)
for i, (xi, yi) in enumerate(zip(x, accuracy)):
    plt.annotate(
        f"{yi:.2f}%",
        (xi, yi),
        textcoords="offset points",
        xytext=(0, 10),
        ha="center",
        fontsize=9
    )
plt.xlabel(
    "Storage (bits)" if args.xaxis == "storage"
    else "History Bits"
)

plt.ylabel("Overall Accuracy (%)")

plt.title(f"Accuracy vs {args.xaxis.capitalize()}")

plt.grid(True, linestyle="--", alpha=0.5)

plt.tight_layout()

plt.savefig(
    f"plots/{file_prefix}_accuracy_vs_{args.xaxis}.png",
    dpi=300,
    bbox_inches="tight"
)

# ---------------------------------------
# Plot MPKI
# ---------------------------------------

plt.figure(figsize=(9, 5))

plt.plot(
    x,
    mpki,
    marker="o",
    linewidth=2,
    markersize=7,
    color="red"
)
for xi, yi in zip(x, mpki):
    plt.annotate(
        f"{yi:.3f}",
        (xi, yi),
        textcoords="offset points",
        xytext=(0, 10),
        ha="center",
        fontsize=9
    )

plt.xlabel(
    "Storage (bits)" if args.xaxis == "storage"
    else "History Bits"
)

plt.ylabel("Average MPKI")

plt.title(f"MPKI vs {args.xaxis.capitalize()}")

plt.grid(True, linestyle="--", alpha=0.5)

plt.tight_layout()

plt.savefig(
    f"plots/{file_prefix}_mpki_vs_{args.xaxis}.png",
    dpi=300,
    bbox_inches="tight"
)

plt.show()

print("\nPlots generated successfully!")
