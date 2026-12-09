import argparse
import sys

from .survey import survey


def main():
    parser = argparse.ArgumentParser(
        prog="lorelands", description="Turn a pile of documents into an illustrated world."
    )
    commands = parser.add_subparsers(dest="command", required=True)

    command = commands.add_parser("survey", help="phase 1: documents to a map and legend (no artwork)")
    command.add_argument("corpus", help="JSONL file with id, title and text on each line")
    command.add_argument("world", help="folder to write the world to")
    command.add_argument("--regions", type=int, default=7, help="large areas with their own look (default 7, at most 8)")
    command.add_argument("--places", type=int, help="named places (default: one per five documents)")
    command.add_argument("--seed", type=int, default=7)

    args = parser.parse_args()
    try:
        legend, ashore = survey(args.corpus, args.world, args.regions, args.places, args.seed)
    except (OSError, ValueError) as error:
        sys.exit(f"lorelands: {error}")
    for entry in legend:
        print(f"{entry['look']:<22} {entry['documents']:>4} documents   {', '.join(entry['keywords'])}")
    print(f"{ashore:.0%} of documents are on land. Maps are in {args.world}/maps/")
