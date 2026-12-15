"""Extract the two clean-case Apple sections from the SEC HTML files listed in sources.json."""
import argparse
import json
from pathlib import Path
import sys
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]/"pilot"))
from verify import item_1a

if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html_folder",type=Path)
    args=parser.parse_args()
    for record in json.loads((HERE/"sources.json").read_text()):
        original=args.html_folder/record["url"].rsplit("/",1)[1]
        name=HERE/f"AAPL-{record['period_end'][:4]}.txt"
        name.write_text(item_1a(original,record)+"\n")
        print(name.name)
