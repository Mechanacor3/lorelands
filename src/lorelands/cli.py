import argparse
import sys
import time


def main():
    parser = argparse.ArgumentParser(
        prog="lorelands", description="Turn a pile of documents into an illustrated world you can explore."
    )
    commands = parser.add_subparsers(required=True, metavar="COMMAND")

    command = commands.add_parser("survey", help="phase 1: documents to a map and legend (no artwork)")
    command.add_argument("corpus", help="JSONL file with id, title and text on each line")
    command.add_argument("world", help="new folder for the world")
    command.add_argument("--regions", type=int, default=7, help="large areas with their own look (default 7, at most 8)")
    command.add_argument("--places", type=int, help="named places (default: one per five documents)")
    command.add_argument("--seed", type=int, default=7, help="another seed gives another layout")
    command.set_defaults(run=run_survey)

    command = commands.add_parser("settle", help="add a large collection inside one region, moving nothing else")
    command.add_argument("world", help="surveyed world folder")
    command.add_argument("region", help="the region's name, or part of it")
    command.add_argument("corpus", help="JSONL file of documents")
    command.add_argument("--districts", type=int, help="named parts (default: one per 60 documents, at most 60)")
    command.set_defaults(run=run_settle)

    command = commands.add_parser("paint", help="phase 2: paint worlds, coarse tiles first")
    command.add_argument("worlds", nargs="+", metavar="world", help="surveyed world folders")
    command.add_argument("--depth", type=int, default=2, help="finest level to paint; each has up to 4 times the tiles (default 2)")
    command.add_argument("--to", metavar="TITLE", help="paint only the tiles that lead down to this document")
    command.add_argument("--crowd", type=int, metavar="N", help="only look closer at tiles that hold more than N documents")
    command.add_argument("--dry-run", action="store_true", help="count the paintings needed and stop")
    command.set_defaults(run=run_paint)

    command = commands.add_parser("serve", help="phase 3: browse worlds in a web browser")
    command.add_argument("folder", nargs="?", default="worlds", help="folder that holds worlds (default: worlds)")
    command.add_argument("--host", default="127.0.0.1", help="use :: to let other computers on your network in")
    command.add_argument("--port", type=int, default=8600)
    command.set_defaults(run=run_serve)

    command = commands.add_parser("export", help="copy painted worlds and the viewer into a folder for any static web host")
    command.add_argument("worlds", nargs="+", metavar="world", help="painted world folders; the first opens the site")
    command.add_argument("--out", required=True, help="new folder for the site")
    command.add_argument("--depth", type=int, help="finest level to include (default: all that are painted)")
    command.set_defaults(run=run_export)

    args = parser.parse_args()
    try:
        args.run(args)
    except (OSError, ValueError, RuntimeError) as error:
        sys.exit(f"lorelands: {error}")
    except KeyboardInterrupt:
        sys.exit(130)


def run_survey(args):
    from .survey import survey

    legend, ashore = survey(args.corpus, args.world, args.regions, args.places, args.seed)
    for entry in legend:
        print(f"{entry['name']:<26} {entry['documents']:>4} documents   {', '.join(entry['keywords'])}")
    print(f"{ashore:.0%} of documents are on land. Maps are in {args.world}/maps/")


def run_settle(args):
    from .settle import settle

    name, settlement = settle(args.world, args.region, args.corpus, args.districts)
    print(f"{len(settlement['documents'])} documents settled in {name}:")
    print(", ".join(place["name"] for place in settlement["places"]))


def run_paint(args):
    from .atlas import Atlas

    atlases = [Atlas(world) for world in args.worlds]
    jobs = [
        (atlas, tile)
        for depth in range(args.depth + 1)
        for atlas in atlases
        for tile in atlas.tiles(depth, atlas.find(args.to) if args.to else None)
        if args.crowd is None or depth == 0 or atlas.crowd(depth - 1, tile[1] // 2, tile[2] // 2) > args.crowd
    ]
    waiting = [(atlas, tile) for atlas, tile in jobs if "/".join(map(str, tile)) not in atlas.index]
    paintings = sum(atlas.cost(*tile) for atlas, tile in waiting)
    print(f"{len(jobs)} tiles: {len(jobs) - len(waiting)} done, {paintings} pictures to paint, {sum(atlas.cost(*tile) == 0 for atlas, tile in waiting)} open sea", flush=True)
    if args.dry_run:
        return
    done = 0
    for atlas, tile in waiting:
        how = patiently(lambda: atlas.finish(*tile))
        if isinstance(how, float):
            done += atlas.cost(*tile)
            print(f"{done}/{paintings}  {atlas.folder.name} {'/'.join(map(str, tile))}  {how:.0f}s", flush=True)


def patiently(job, tries=4, wait=30):
    """Long queues meet passing trouble, such as a busy GPU. Try a few times before giving up."""
    for attempt in range(1, tries + 1):
        try:
            return job()
        except RuntimeError as error:
            if attempt == tries:
                raise
            print(f"{error}\nTrying again in {wait * attempt}s", flush=True)
            time.sleep(wait * attempt)


def run_serve(args):
    from .serve import make_server

    server = make_server(args.folder, args.host, args.port)
    shown = "this computer's name or address" if args.host in ("::", "0.0.0.0") else args.host
    print(f"Serving {args.folder} on port {args.port} at {shown}", flush=True)
    server.serve_forever()


def run_export(args):
    from .export import export

    kept, tiles, size = export(args.worlds, args.out, args.depth)
    print(f"{', '.join(kept)}: {tiles:,} tiles, {size / 1e6:.0f} MB in {args.out}")
