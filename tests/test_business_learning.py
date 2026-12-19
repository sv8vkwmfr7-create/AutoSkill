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
