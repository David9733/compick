"""Collect DART raw files using a hidden prompt; never put the key in arguments."""
import argparse
import getpass
import json
from pathlib import Path
import warnings
from collection_v15 import Client, CollectionError, collect, make_plan

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--corp', nargs='+', required=True)
    parser.add_argument('--year', type=int, required=True)
    parser.add_argument('--scope', nargs='+', choices=['OFS', 'CFS'], default=['OFS'])
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--max-requests', type=int, default=50)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--resume', action='store_true')
    args = parser.parse_args()
    try:
        plan = make_plan(args.corp, args.year, args.scope, full_history=True)
        plan['filter_version'] = 17
        if not args.execute:
            print(json.dumps(plan, ensure_ascii=False, indent=2))
            return
        with warnings.catch_warnings():
            warnings.simplefilter('error', getpass.GetPassWarning)
            try:
                key = getpass.getpass('DART API key (hidden, not saved): ')
            except getpass.GetPassWarning:
                parser.exit(2, 'A terminal with hidden password input is required.\n')
        try:
            result = collect(plan, args.out, Client(key, args.max_requests), args.resume)
        finally:
            key = None
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (CollectionError, ValueError, FileExistsError) as error:
        parser.exit(2, str(error)+'\n')

if __name__ == '__main__':
    main()
