"""Paid, opt-in live model benchmark. Run from the repository root with --live."""
import argparse
import hashlib
import json
import logging
import os
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from autoskill.config import Settings, load_dotenv  # noqa: E402
from autoskill.schemas import values_equal  # noqa: E402
from autoskill.service import AutoSkillService  # noqa: E402

# name, contract, fault predicate, original expression, triggering pair, known pair, two held-out pairs
CASES = [
    ("safe_div", "计算 a 除以 b，除数为零时返回数字 0，否则返回商", "b == 0", "a / b",
     ({"a": 7, "b": 0}, 0), ({"a": 8, "b": 2}, 4), ({"a": -1, "b": 0}, 0), ({"a": 1, "b": 4}, 0.25)),
    ("list_mean", "返回 x 列表的算术平均值，空列表返回数字 0", "not x", "sum(x)/len(x)",
     ([], 0), ([1, 3], 2), ([-7, 3], -2), ([0, 1, 3, 6], 2.5)),
    ("second_max", "返回整数列表 x 中第二大的不同数，不足两个不同值时返回 null", "len(set(x)) < 2",
     "sorted(set(x))[-2]", ([5, 5], None), ([4, 2], 2), ([], None), ([7, 7, 6, 3], 6)),
    ("rotate_list", "把列表 x 循环左移 k 位并返回新列表，负数表示右移，空列表返回空列表",
     "k < 0", "x[k%len(x):]+x[:k%len(x)] if x else []",
     ({"x": [1, 2, 3], "k": -1}, [3, 1, 2]), ({"x": [3, 5], "k": 1}, [5, 3]),
     ({"x": [], "k": -3}, []), ({"x": [0, 1, 2], "k": 7}, [1, 2, 0])),
    ("run_lengths", "对整数列表 x 做连续游程编码，返回 [[值,连续次数],...]，保留原顺序",
     "len(x) != len(set(x))", "[[i,1] for i in x]",
     ([2, 2, 3, 2], [[2, 2], [3, 1], [2, 1]]), ([4], [[4, 1]]), ([], []), ([-1, -1, -1], [[-1, 3]])),
    ("floor_tens", "将整数 x 向负无穷取整到 10 的整数倍，返回整数", "x < 0", "x//10*10",
     (-11, -20), (34, 30), (-9, -10), (0, 0)),
    ("utf8_size", "返回字符串 x 在 UTF-8 编码下占用的字节数", "not x.isascii()", "len(x)",
     ("汉字a", 7), ("abc", 3), ("é", 2), ("🐬x", 5)),
    ("emoji_count", "统计字符串 x 中码点大于 65535 的字符个数，返回整数", "any(ord(c)>65535 for c in x)", "0",
     ("好😀", 1), ("test", 0), ("😀🦊!", 2), ("上海", 0)),
    ("split_lines", "返回字符串 x 按 Python splitlines 规则拆分的行列表，不保留换行符",
     "'\\n' in x or '\\r' in x", "x.splitlines()",
     ("a\nb", ["a", "b"]), ("ok", ["ok"]), ("a\r\nb\n", ["a", "b"]), ("", [])),
    ("count_tabs", "统计字符串 x 中制表符的数量，返回整数", "'\\t' in x", "0",
     ("a\tb\t", 2), ("ab", 0), ("\t", 1), ("a  b", 0)),
    ("leap_year", "输入 x 为四位年份字符串，按公历规则判断是否为闰年，返回布尔值",
     "int(x)%100 == 0 and int(x)>0", "int(x)%4 == 0",
     ("1900", False), ("2024", True), ("2000", True), ("2100", False)),
    ("first_unique", "返回字符串 x 中第一个只出现一次的字符的从零开始的下标，没有则返回 -1",
     "len(x)>1 and x[0]==x[1] and len(set(x))>1", "next((i for i,c in enumerate(x) if x.count(c)==1),-1)",
     ("aab", 2), ("ab", 0), ("zzxyx", 3), ("aaa", -1)),
]


def params(x):
    return x if isinstance(x, dict) else {"x": x}


def field(x):
    if isinstance(x, list):
        return {"type": "array", "items": {"type": "integer"}}
    return {"type": "string" if isinstance(x, str) else "integer"}


def run(config, case, *, preflight=False):
    name, description, spec, expr, trigger, known, *hidden = case
    if isinstance(spec, dict):
        def wrap(value):
            return {"x": value}
        schema = {"type": "object", "required": ["x"], "properties": {"x": spec}}
        impl = f"def run(params):\n    x = params['x']\n    return {expr}\n"
    else:
        wrap = params
        original = wrap(trigger[0])
        schema = {"type": "object", "required": list(original), "properties": {k: field(v) for k, v in original.items()}}
        body = "".join(f"    {k} = params[{k!r}]\n" for k in original)
        impl = f"def run(params):\n{body}    if {spec}:\n        raise ValueError('fixture')\n    return {expr}\n"
    args = wrap(trigger[0])
    with tempfile.TemporaryDirectory() as tmp:
        svc = AutoSkillService(replace(config, skills_dir=Path(tmp)/"skills", data_dir=Path(tmp)/"data"))
        meta = svc.registry.register(name, description, [], schema, impl, [
            {"input": wrap(known[0]), "expected": known[1]}])
        for _ in range(2):
            result = svc.call(name, wrap(known[0]))
            if not result.ok or not values_equal(result.output, known[1]):
                raise RuntimeError(f"invalid fixture: {name} {result.error or 'wrong output'}")
        start = time.monotonic()
        for _ in range(1 if preflight else 3):
            result = svc.call(name, args)
            kind = (result.error or "").partition(":")[0]
            if result.ok or kind not in {"ValueError", "KeyError", "ZeroDivisionError", "IndexError", "TypeError"}:
                raise RuntimeError(f"expected runtime failure: {name} {kind}")
        if preflight:
            return kind
        events = [e for e in svc.events() if e["kind"] == "repair"]
        promoted = meta.version > 1
        status = "not_captured" if not events else "not_promoted"
        failed = []
        if promoted:
            labels = ["trigger", "known"] + [f"hidden{i+1}" for i in range(len(hidden))]
            for label, (x, expected) in zip(labels, (trigger, known, *hidden)):
                out = svc.executor.execute(svc.registry.skill_dir(name), wrap(x), timeout_s=config.exec_timeout_s)
                if not out.ok or not values_equal(out.data, expected):
                    failed.append(label)
            status = "wrong_result" if failed else "pass"
        row = dict(name=name, status=status, failed=failed, exception=kind,
                   stage=(events[-1].get("stage") or events[-1].get("error_kind")) if events else None,
                   seconds=round(time.monotonic()-start, 2),
                   **svc.llm.snapshot_usage())
        print(json.dumps(row), flush=True)
        return row


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", required=True, action="store_true")
    parser.add_argument("--suite", choices=["original", "dev", "holdout", "regression", "transfer",
                                            "recovery", "independent", "stability", "external"], default="original")
    parser.add_argument("--serial", action="store_true", help="Run one skill at a time on resource-limited hosts")
    parser.add_argument("--env", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    opt = parser.parse_args()
    if opt.out.exists():
        parser.error("choose a fresh output path")
    logging.disable(logging.CRITICAL)
    load_dotenv(opt.env)
    settings = Settings.load()
    for key in list(os.environ):
        if key.startswith("AUTOSKILL_"):
            del os.environ[key]
    config = Settings(llm_api_key=settings.llm_api_key, llm_base_url=settings.llm_base_url, llm_model=settings.llm_model,
                      embedding_backend="local", vector_store="local", llm_temperature=0, max_repair_rounds=1,
                      llm_timeout_s=60)
    cases = CASES
    if opt.suite == "dev":
        from business_cases import DEV
        cases = DEV
    elif opt.suite == "holdout":
        from business_holdout import HOLDOUT
        cases = HOLDOUT
    elif opt.suite == "regression":
        from business_holdout import HOLDOUT
        extra = {
            "contract_term": [("17Y", 204), ("0M", 0), ("36", 36)],
            "parcel_mass": [("0.007kg", 7), ("2300g", 2300), ("3.125kg", 3125)],
            "campaign_ctr": [({"impressions": 7, "clicks": 20}, 1), ({"impressions": 0, "clicks": 9}, 0),
                             ({"impressions": 8, "clicks": 5}, 0.625)],
        }
        cases = [(*case, *extra[case[0]]) for case in HOLDOUT if case[0] in extra]
    elif opt.suite == "transfer":
        from business_transfer import TRANSFER
        cases = TRANSFER
    elif opt.suite == "recovery":
        from business_transfer import TRANSFER
        previous = Path(__file__).resolve().parents[1] / "eval" / "transfer-A.json"
        misses = {r["name"] for r in json.loads(previous.read_text())["cases"] if r["status"] != "pass"}
        cases = [case for case in TRANSFER if case[0] in misses]
    elif opt.suite == "independent":
        from business_independent import INDEPENDENT
        cases = INDEPENDENT
    elif opt.suite == "stability":
        from business_independent import INDEPENDENT
        folder = Path(__file__).resolve().parents[1] / "eval"
        misses = {r["name"] for tag in ("A", "B")
                  for r in json.loads((folder / f"independent-{tag}.json").read_text())["cases"]
                  if r["status"] != "pass"}
        cases = [case for case in INDEPENDENT if case[0] in misses]
    elif opt.suite == "external":
        from business_external import EXTERNAL
        cases = EXTERNAL
    digest = hashlib.sha256(json.dumps(cases, sort_keys=True).encode()).hexdigest()
    with ThreadPoolExecutor(max_workers=1 if opt.serial else 3) as pool:
        results = list(pool.map(lambda case: run(config, case), cases))
    report = dict(model=config.llm_model, suite=opt.suite, serial=opt.serial, fixture_sha256=digest,
                  passed=sum(r["status"] == "pass" for r in results), cases=results)
    opt.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
