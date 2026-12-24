"""wordcount: count words in text files."""
import argparse
import sys


def count_words(text):
    return len(text.split())


def main(argv=None):
    p = argparse.ArgumentParser(prog="wordcount")
    p.add_argument("files", nargs="+")
    a = p.parse_args(argv)
    total = 0
    for name in a.files:
        with open(name, encoding="utf-8") as f:
            n = count_words(f.read())
        print(f"{n}\t{name}")
        total += n
    print(f"{total}\ttotal")
    return 0


if __name__ == "__main__":
    sys.exit(main())
