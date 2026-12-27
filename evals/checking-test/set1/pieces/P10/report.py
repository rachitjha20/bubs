import argparse, csv, io, json, sys

def rows(path):
    with open(path) as f:
        return json.load(f)

def render_table(data):
    cols = list(data[0].keys())
    widths = [max(len(c), *(len(str(r[c])) for r in data)) for c in cols]
    lines = ["  ".join(c.ljust(w) for c, w in zip(cols, widths))]
    for r in data:
        lines.append("  ".join(str(r[c]).ljust(w) for c, w in zip(cols, widths)))
    return "\n".join(lines)

def render_csv(data):
    cols = list(data[0].keys())
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(cols)
    for r in data:
        writer.writerow([str(r[c]) for c in cols])
    return buf.getvalue()

def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("path")
    p.add_argument("--format", choices=["table", "csv"], default="table")
    a = p.parse_args(argv)
    data = rows(a.path)
    if not data and a.format == "csv":
        return
    if a.format == "csv":
        print(render_csv(data), end="")
    else:
        print(render_table(data))

if __name__ == "__main__":
    main()
