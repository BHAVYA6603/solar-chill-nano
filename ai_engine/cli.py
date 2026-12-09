"""Command-line simulation runner for Solar Chill Nano."""

import argparse
import json
from .optimizer import compare_ai_vs_fixed, run_simulation
from .presets import COMMODITY_PRESETS


def main() -> None:
    parser = argparse.ArgumentParser(description="Solar Chill Nano 24h Battery-Free Simulation")
    parser.add_argument(
        "--preset",
        choices=sorted(COMMODITY_PRESETS.keys()),
        default="fruits_veg",
        help="Perishable commodity storage preset",
    )
    parser.add_argument("--ambient-peak", type=float, default=38.0, help="Peak ambient temperature (C)")
    parser.add_argument("--json", action="store_true", help="Print full JSON summary")
    args = parser.parse_args()

    summary = compare_ai_vs_fixed(preset_key=args.preset, ambient_max_c=args.ambient_peak)
    records = run_simulation(preset_key=args.preset, ambient_max_c=args.ambient_peak, use_ai=True)

    if args.json:
        print(json.dumps({"preset": args.preset, "summary": summary, "steps": len(records)}, indent=2))
        return

    print(f"=== Solar Chill Nano 24h Simulation ({args.preset}, peak ambient {args.ambient_peak:.1f}C) ===")
    for label, stats in summary.items():
        print(
            f"  {label:13s} | energy={stats['total_energy_wh']:6.1f} Wh | "
            f"in_band={stats['in_band_pct']:5.1f}% | peak_PCM={stats['peak_pcm_soc_pct']:5.1f}% | "
            f"avg_T={stats['avg_chamber_temp_c']:5.2f}C | end_T={stats['end_chamber_temp_c']:5.2f}C"
        )


if __name__ == "__main__":
    main()
