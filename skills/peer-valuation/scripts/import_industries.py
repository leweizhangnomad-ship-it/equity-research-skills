"""Build the two frozen market trees from a local, licensed UTF-8 CSV export."""
import argparse
import csv
import json
from pathlib import Path

DATA = {
    "A": ("申万 2021", "https://www.swsresearch.com/institute_sw/allIndex/downloadCenter/industryType"),
    "US": ("GICS 2023", "https://www.msci.com/indexes/index-resources/gics"),
}
DEFAULT = Path(__file__).resolve().parents[1] / "references" / "industries.json"


def convert(path):
    catalog = {k:dict(version=name, url=url, directory=url, definition_url=url, nodes={})
               for k,(name,url) in DATA.items()}
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            market, code, name, parent = (row[k].strip() for k in ("market","code","name","parent"))
            if market not in catalog or not code or not name:
                raise ValueError(f"市场、节点代码或名称无效：{market} {code}")
            nodes = catalog[market]["nodes"]
            if code in nodes:
                raise ValueError(f"重复代码：{market} {code}")
            nodes[code] = dict(name=name, parent=parent or None)
            for field in ("idx","scope"):
                if (row.get(field) or "").strip():
                    nodes[code][field] = row[field].strip()
    for market, tree in catalog.items():
        nodes = tree["nodes"]
        if not nodes:
            raise ValueError(f"缺少市场：{market}")
        parents = {n["parent"] for n in nodes.values()}
        for code in nodes:
            chain, current = set(), code
            while current:
                if current in chain or current not in nodes:
                    raise ValueError(f"节点回环或父节点缺失：{market} {code}")
                chain.add(current)
                current = nodes[current]["parent"]
            if code not in parents:
                if len(chain) != (3 if market == "A" else 4):
                    raise ValueError(f"叶节点层数不符：{market} {code}")
                if market == "A" and not nodes[code].get("idx"):
                    raise ValueError(f"A 股叶节点缺少申万指数代码：{code}")
    return catalog


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--output", type=Path, default=DEFAULT)
    args = parser.parse_args()
    data = convert(args.csv)
    with args.output.open("x", encoding="utf-8") as out:
        json.dump(data, out, ensure_ascii=False, indent=2)
    print(args.output)
