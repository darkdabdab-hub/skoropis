"""Local comparison of one predetermined set of ten manuscript readings."""
import argparse
import csv
import hashlib
import io
import json
from datetime import datetime, timezone
from pathlib import Path

FIELDS = ["id", "name", "second", "age"]

def digest(data):
    return hashlib.sha256(data).hexdigest()

def demand(ok, message):
    if not ok:
        raise SystemExit(message)

def table(file, header):
    data = file.read_bytes()
    rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), delimiter=";"))
    demand(rows and rows[0] == header, f"{file}: требуется {';'.join(header)}")
    rows = rows[1:]
    demand(len(rows) == 10 and all(len(r) == len(header) for r in rows),
           "Нужны ровно 10 строк установленного формата")
    ids = [r[0] for r in rows]
    demand(len(set(ids)) == 10 and all(i and i == i.strip() for i in ids),
           "Нужны 10 разных непустых идентификаторов без внешних пробелов")
    return rows, digest(data)

def write_once(path, data):
    with path.open("x", encoding="utf-8") as out:
        json.dump(data, out, ensure_ascii=False, indent=2)
        out.write("\n")
    print(path, digest(path.read_bytes()))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=("plan", "seal", "grade"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("key", type=Path, nargs="?")
    args = parser.parse_args()
    demand((args.step == "grade") == (args.key is not None),
           "Путь к ключу передают только при grade")
    root = args.folder
    plan, seal, result = [root / name for name in ("plan.json", "sealed.json", "result.json")]
    demand(not (root / {"plan":"plan.json","seal":"sealed.json","grade":"result.json"}[args.step]).exists(),
           "Этот этап уже сохранён. Не перезаписывайте попытку")
    slots, plan_hash = table(root / "slots.csv", ["id", "location"])
    ids = [s[0] for s in slots]
    loc = [" ".join(s[1].casefold().split()) for s in slots]
    demand(len(set(loc)) == 10 and all(loc), "Нужны разные адреса десяти записей")
    meta = {"utc":datetime.now(timezone.utc).isoformat(), "slots_sha256":plan_hash}
    if args.step == "plan":
        demand(not (root / "answers.csv").exists(), "План фиксируют до составления ответов")
        rules = (root / "rules.txt").read_text(encoding="utf-8-sig").strip()
        demand(rules, "Задайте источник, графу и правила")
        write_once(plan, dict(meta, rules=rules, order=slots))
        return
    original = json.loads(plan.read_text(encoding="utf-8"))
    demand(original["slots_sha256"] == plan_hash and original["order"] == slots,
           "Порядок или состав десятки изменён")
    demand(original["rules"] == (root / "rules.txt").read_text(encoding="utf-8-sig").strip(),
           "Правила изменены")
    meta["plan_sha256"] = digest(plan.read_bytes())
    answers, answer_hash = table(root / "answers.csv", FIELDS)
    demand([r[0] for r in answers] == ids, "Ответы должны идти в порядке плана")
    if args.step == "seal":
        write_once(seal, dict(meta, answers_sha256=answer_hash, answers=answers))
        return
    saved = json.loads(seal.read_text(encoding="utf-8"))
    demand(saved["plan_sha256"] == meta["plan_sha256"] and saved["answers_sha256"] == answer_hash
           and answers == saved["answers"], "План или ответы изменились после фиксации")
    demand(args.key.resolve() != (root / "answers.csv").resolve(), "Нужен отдельный ключ")
    key, key_hash = table(args.key, FIELDS)
    demand([r[0] for r in key] == ids, "Адреса ключа не совпали с планом")
    demand(all(s.strip() and not any(m in s for m in "?[]…") and "..." not in s
               for r in key for s in r[1:]), "Неполный ключ. Независимый зачёт невозможен")
    hits = [[a == b for a,b in zip(row[1:], ref[1:])] for row, ref in zip(answers, key)]
    counts = dict(zip(FIELDS[1:], map(sum, zip(*hits))))
    score = sum(map(all, hits))
    write_once(result, dict(meta, sealed_sha256=digest(seal.read_bytes()), key_sha256=key_hash,
                            fields=counts, exact=score, rows=dict(zip(ids, hits))))
    print(f"{score}/10", counts)

if __name__ == "__main__":
    main()
