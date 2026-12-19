"""Business records must preserve structure without exposing undeclared fields."""
import json

import pytest

from autoskill.learning import derive_case, failure_case
from autoskill.schemas import SkillMeta

from .conftest import FakeLLM, make_service


def sample(rows, **extra_fields):
    fields = {"sku": {"type": "string"}, "qty": {"type": "integer"}, **extra_fields}
    schema = {"properties": {"lines": {"type": "array", "items": {"type": "object", "properties": fields}}}}
    meta = SkillMeta("line_count", "计算订单数量", [], schema)
    return failure_case(meta, {"lines": rows}, "KeyError: private")


def test_nested_text_preserves_equality_and_missing_fields():
    original = [{"sku": "AB-11", "qty": 2}, {"sku": "CD-22"}, {"sku": "AB-11"}]
    case = sample(original)
    a, b, c = case["input"]["lines"]
    assert a["sku"] == c["sku"] != b["sku"]
    assert a["qty"] == 2 and "qty" not in b
    assert "AB-11" not in json.dumps(case) and "CD-22" not in json.dumps(case)
    assert original[0]["sku"] == "AB-11"


@pytest.mark.parametrize("key", ["access_token", "email", "密码", "phone", "secret", "api_key"])
def test_sensitive_nested_field_rejects_whole_record(key):
    assert sample([{"qty": 1}, {key: "private"}], **{key: {"type": "string"}}) is None


def test_unknown_or_oversized_payload_is_not_collected():
    assert sample([{"extra": 1}]) is None
    assert sample([{"qty": 1_000_001}]) is None
    assert sample([{"sku": "s" * 65}]) is None
    assert sample([{"qty": 1}] * 33) is None
    assert sample([{"sku": "s" * 64}] * 32) is None


def test_string_list_and_nested_numbers():
    meta = SkillMeta("tags", "标签", [], {"properties": {
        "items": {"type": "array", "items": {"type": "string"}},
        "flag": {"type": "object", "properties": {"enabled": {"type": "boolean"}}},
    }})
    case = failure_case(meta, {"items": ["AB", "CD", "AB"], "flag": {"enabled": False}}, "IndexError: test")
    a, b, c = case["input"]["items"]
    assert a == c != b
    assert case["input"]["flag"] == {"enabled": False}


def test_missing_optional_field_repairs_real_call(tmp_path):
    schema = {"type": "object", "properties": {"item": {
        "type": "object", "properties": {"qty": {"type": "integer"}, "off": {"type": "integer"}},
    }}}
    patch = {
        "name": "line_net", "description": "扣除可选抵扣数量", "params": schema, "tags": [],
        "impl_code": "def run(params):\n    x = params['item']\n    return x['qty'] - x.get('off', 0)\n",
        "tests": [{"input": {"item": {"qty": n, "off": 1}}, "expected": n - 1} for n in (2, 3, 4)],
    }
    model = FakeLLM([{"expected": 8}, patch])
    service = make_service(tmp_path, llm=model, breaker_threshold=1)
    meta = service.registry.register("line_net", patch["description"], [], schema,
                                     "def run(params):\n    return params['item']['qty'] - params['item']['off']\n", [])
    assert not service.call("line_net", {"item": {"qty": 8}}).ok
    assert meta.version == 2
    assert service.call("line_net", {"item": {"qty": 9}}).output == 9


def test_prediction_only_gets_prior_output_types():
    model = FakeLLM([{"expected": 9}])
    meta = SkillMeta("stock_sum", "返回库存之和", [], {"properties": {"qty": {"type": "integer"}}})
    tests = [{"input": {"qty": 84561}, "expected": 84561},
             {"input": {"qty": 13}, "expected": None},
             {"input": {"qty": 14}, "expected": {"_check": {"type_is": "int"}}}]
    derive_case(model, meta, {"input": {"qty": 9}, "error_type": "KeyError"}, tests)
    payload = model.calls[0]["user"]
    assert json.loads(payload)["previous_output_types"] == ["integer", "null"]
    assert "84561" not in payload and "_check" not in payload


def test_model_prediction_is_blind_to_patch_generator_even_on_retry(tmp_path):
    from .conftest import ADD_SKILL

    model = FakeLLM([{"expected": {"sum": 895321}}, ADD_SKILL, ADD_SKILL])
    service = make_service(tmp_path, llm=model, breaker_threshold=1, max_repair_rounds=1)
    meta = service.registry.register("add_numbers", ADD_SKILL["description"], [], ADD_SKILL["params"],
                                     "def run(params):\n    raise ValueError('bad')\n", [])
    service.call(meta.name, {"a": 40, "b": 9})
    assert len(model.calls) == 3
    for call in model.calls[1:]:
        assert "895321" not in call["user"]
        assert "ValueError" in call["user"]
    assert meta.pending_failures[0]["expected"] == {"sum": 895321}
    assert meta.version == 1 and meta.status == "quarantined"


@pytest.mark.parametrize(("text", "unit"), [("2Y", "Y"), ("18M", "M"), ("1.5kg", "kg"), ("301g", "g")])
def test_declared_unit_survives_masking(text, unit):
    meta = SkillMeta("normalize_input", "支持 M、Y、kg 和 g 单位", [], {"properties": {"x": {"type": "string"}}})
    masked = failure_case(meta, {"x": text}, "ValueError: invalid")["input"]["x"]
    assert masked != text and masked.endswith(unit)
    assert float(masked[:-len(unit)]) > 0


def test_arbitrary_suffix_and_undeclared_units_are_not_copied():
    meta = SkillMeta("record_code", "记录编号 只支持 kg", [], {"properties": {"x": {"type": "string"}}})
    for text in ("58Y", "42ACME", "raw42kg", "8g"):
        masked = failure_case(meta, {"x": text}, "ValueError: invalid")["input"]["x"]
        assert not masked.endswith(("Y", "ACME", "kg", "g"))


def test_ratio_patch_must_preserve_old_cap(tmp_path):
    schema = {"type": "object", "properties": {"x": {"type": "object", "properties": {
        "seen": {"type": "integer"}, "opened": {"type": "integer"},
    }}}}
    title = "返回打开率（0到1之间），分母为零时返回0"
    def args(n, d):
        return {"x": {"opened": n, "seen": d}}
    candidate = {
        "name": "open_rate", "description": title, "params": schema, "tags": [],
        "impl_code": "def run(params):\n    x = params['x']\n    return x['opened']/x['seen'] if x['seen'] else 0\n",
        "tests": [{"input": args(i, 10), "expected": i/10} for i in (0, 1, 2)],
    }
    model = FakeLLM([{"expected": 0}, candidate])
    svc = make_service(tmp_path, llm=model, breaker_threshold=1, max_repair_rounds=0)
    meta = svc.registry.register("open_rate", title, [], schema,
                                 "def run(params):\n    x=params['x']\n    return min(1,x['opened']/x['seen'])\n",
                                 [{"input": args(1, 10), "expected": 0.1}])
    for _ in range(2):
        assert svc.call(meta.name, args(1, 10)).ok
    assert not svc.call(meta.name, args(0, 0)).ok
    assert meta.version == 1 and meta.status == "quarantined"


@pytest.mark.parametrize(("description", "value", "expected"), [
    ("温差单位 F、C、K", "F", "F"),
    ("电量 Wh 或 kWh", "kWh", "kWh"),
    ("货币 EUR、JPY", "JPY", "JPY"),
    ("支持 KiB", "42KiB", "12KiB"),
    ("ISO 周和天", "P4W", "P1W"),
])
def test_declared_domain_tokens(description, value, expected):
    meta = SkillMeta("convert_data", description, [], {"properties": {"x": {"type": "string"}}})
    assert failure_case(meta, {"x": value}, "KeyError: test")["input"]["x"] == expected


def test_masking_respects_domain_and_size_limits():
    meta = SkillMeta("convert_data", "记录编号", [], {"properties": {"x": {"type": "string"}}})
    for value in ("F", "JPY", "kWh", "P4W", "42KiB"):
        assert failure_case(meta, {"x": value}, "KeyError: test")["input"]["x"] != value
    meta.description = "日期 YYYYMMDD"
    from datetime import date
    for value in ("20120423", "20241231", "20200229"):
        result = failure_case(meta, {"x": value}, "TypeError: test")["input"]["x"]
        assert result != value and len(result) == 8 and date.fromisoformat(result)
    meta.params_schema["properties"]["x"] = {"type": "number"}
    assert failure_case(meta, {"x": 9876543.25}, "ValueError: test") is None
    meta.description = "按千位分组，保留小数"
    fake = failure_case(meta, {"x": 9876543.25}, "ValueError: test")["input"]["x"]
    assert 1000 < fake < 1000000 and not fake.is_integer()
    assert failure_case(meta, {"x": float("inf")}, "ValueError: test") is None


def test_repair_prompt_uses_previous_type_without_previous_values(tmp_path):
    from .conftest import ADD_SKILL
    model = FakeLLM([{"expected": 7}, ADD_SKILL])
    svc = make_service(tmp_path, llm=model, breaker_threshold=1, max_repair_rounds=0)
    meta = svc.registry.register("compute_total", "计算合计", [], ADD_SKILL["params"],
                                 "def run(params):\n    raise ValueError('invalid')\n",
                                 [{"input": {"a": 73451, "b": 2}, "expected": 73453}])
    svc.call(meta.name, {"a": 3, "b": 4})
    prompt = model.calls[1]["user"]
    assert "previous_output_types" in prompt
    assert "73451" not in prompt and "73453" not in prompt


def test_per_character_oracle_requires_one_result_per_character():
    meta = SkillMeta("convert_text", "按电话键盘将英文字母转数字，其余字符保留", [], {})
    failure = {"input": {"x": "x-yz"}}
    tests = [{"input": {"x": "1"}, "expected": "1"}]
    model = FakeLLM([{"expected": ["9", "-", "9", "9"]}, {"expected": ["9", "-", "99"]}])
    assert derive_case(model, meta, failure, tests)["expected"] == "9-99"
    with pytest.raises(ValueError):
        derive_case(model, meta, failure, tests)


def test_signed_string_probes_cover_both_directions():
    from autoskill.learning import signed_probes
    schema = {"properties": {"hours": {"type": "string"}}}
    meta = SkillMeta("time_label", "整数字符串，正负显示方向", [], schema)
    assert not list(signed_probes(meta, {"hours": "2"}))
    meta.stable_version = meta.version
    assert list(signed_probes(meta, {"hours": "2"})) == [{"hours": "-1"}, {"hours": "1"}]
    assert not list(signed_probes(meta, {"hours": "abc"}))


def test_retry_reports_wrapper_without_revealing_expected_value(tmp_path):
    from .conftest import ADD_SKILL
    model = FakeLLM([{"expected": 754831}, ADD_SKILL, ADD_SKILL])
    svc = make_service(tmp_path, llm=model, breaker_threshold=1, max_repair_rounds=1)
    meta = svc.registry.register("add_numbers", "数字相加", [], ADD_SKILL["params"],
                                 "def run(params):\n    raise ValueError('invalid')\n",
                                 [{"input": {"a": 1, "b": 1}, "expected": 2}])
    svc.call(meta.name, {"a": 17, "b": 4})
    retry = model.calls[-1]["user"]
    assert "多余的对象包装" in retry and "754831" not in retry
    assert meta.version == 1
