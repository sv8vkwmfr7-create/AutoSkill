"""真实 runner 执行故障技能，只有模型回复使用离线脚本。"""

import json

import pytest

from autoskill.learning import derive_case, failure_case
from autoskill.schemas import SkillMeta

from autoskill.vectorstore import VecHit

from .conftest import ADD_SKILL, FakeLLM, FakeStore, make_service

NAME = "add_numbers"
ARGS = {"a": 7, "b": 5}
ORACLE = {"expected": {"sum": 12}}
BUG = """def run(params):
    if params['a'] == 7:
        raise ValueError('private error context')
    return {'sum': params['a'] + params['b']}
"""


def broken(tmp_path, replies, **settings):
    svc = make_service(tmp_path, llm=FakeLLM(replies), **settings)
    svc.registry.register(NAME, ADD_SKILL["description"], ["math"], ADD_SKILL["params"], BUG, ADD_SKILL["tests"])
    return svc


def test_call_learns_after_restart_and_retries_wrong_answer(tmp_path):
    svc = broken(tmp_path, [])
    for _ in range(2):
        assert not svc.call(NAME, ARGS).ok
    assert not svc.llm.calls
    wrong = dict(ADD_SKILL, impl_code=BUG.replace("raise ValueError('private error context')", "return {'sum': 99}"))
    model = FakeLLM([ORACLE, wrong, ADD_SKILL])
    svc = make_service(tmp_path, llm=model)
    assert not svc.call(NAME, ARGS).ok
    assert svc.registry.get(NAME).version == 2
    assert len(model.calls) == 3
    assert "private error context" not in str(model.calls)
    assert "ValueError" in model.calls[1]["user"]
    assert "99" in model.calls[2]["user"]
    tests = json.loads((svc.registry.skill_dir(NAME) / "v2/tests.json").read_text(encoding="utf-8"))
    assert [c["expected"] for c in tests if c["input"] == ARGS] == [{"sum": 12}]
    assert not svc.registry.get(NAME).pending_failures
    assert make_service(tmp_path, llm=FakeLLM([])).call(NAME, ARGS).output == {"sum": 12}


def test_recall_failure_repairs_same_skill_with_exact_params(tmp_path):
    store = FakeStore([VecHit(id=NAME, document="", metadata={"status": "active"}, sim=0.9)])
    decision = {"decision": "use", "skill": NAME, "params": ARGS, "reason": "加法"}
    svc = broken(tmp_path, [decision, ORACLE, ADD_SKILL], store=store)
    result = svc.ensure("计算 7 加 5 的和")
    assert result.ok, result.error
    assert result.output == {"sum": 12}
    assert result.detail["learned_cases"] == 1
    assert svc.registry.get(NAME).version == 2


def test_uncertain_answer_keeps_failure_pending(tmp_path):
    svc = broken(tmp_path, [{"unknown": True}], breaker_threshold=1)
    assert not svc.call(NAME, ARGS).ok
    assert [e["stage"] for e in svc.events() if e["kind"] == "repair"] == ["expectation"]
    assert len(svc.llm.calls) == 1
    meta = svc.registry.get(NAME)
    assert meta.version == 1 and meta.status == "quarantined"
    assert len(meta.pending_failures) == 1


def test_compact_repair_keeps_original_schema(tmp_path):
    reply = {k: ADD_SKILL[k] for k in ("description", "impl_code", "tests")}
    svc = broken(tmp_path, [ORACLE, reply], breaker_threshold=1)
    assert not svc.call(NAME, ARGS).ok
    assert svc.registry.get(NAME).version == 2
    assert svc.registry.get(NAME).params_schema == ADD_SKILL["params"]
    assert svc.call(NAME, ARGS).output == ORACLE["expected"]


def test_private_fields_are_not_collected(tmp_path):
    svc = broken(tmp_path, [], breaker_threshold=1)
    assert not svc.call(NAME, {**ARGS, "access_token": "private-token"}).ok
    assert not svc.llm.calls
    assert not svc.registry.get(NAME).pending_failures
    assert "private-token" not in svc.registry.get(NAME).to_json()


def test_subsequent_upgrade_cannot_forget_learned_case(tmp_path):
    svc = broken(tmp_path, [ORACLE, ADD_SKILL], breaker_threshold=1)
    svc.call(NAME, ARGS)
    assert svc.registry.get(NAME).version == 2
    # v2 还未积满连续成功次数，普通同名升级也必须保留已学到的用例。
    args = {"params": {"a": 3, "b": 4}}
    svc.set_llm(FakeLLM([dict(ADD_SKILL, impl_code=BUG), args, ADD_SKILL, args]))
    svc.store = svc.router.store = FakeStore()
    assert not svc.ensure("计算 3 加 4").ok
    assert svc.registry.get(NAME).version == 2
    assert svc.ensure("计算 3 加 4").ok
    path = svc.registry.skill_dir(NAME) / "v3/tests.json"
    assert any(c["input"] == ARGS for c in json.loads(path.read_text(encoding="utf-8")))


@pytest.mark.parametrize("setting", [{"showcase": True}, {"egress_hosts": ["example.com"]}])
def test_no_learning_for_public_demo_or_network_skill(tmp_path, setting):
    svc = broken(tmp_path, [], breaker_threshold=1, **setting)
    meta = svc.registry.get(NAME)
    if not svc.settings.showcase:
        meta.egress = {"allow_hosts": ["example.com"]}
    svc.call(NAME, ARGS)
    assert not meta.pending_failures and not svc.llm.calls


def test_existing_expectation_wins_without_oracle_call(tmp_path):
    svc = broken(tmp_path, [ADD_SKILL], breaker_threshold=1)
    path = svc.registry.skill_dir(NAME) / "v1/tests.json"
    path.write_text(json.dumps([{"input": ARGS, **ORACLE}]), encoding="utf-8")
    svc.call(NAME, ARGS)
    assert len(svc.llm.calls) == 1
    assert svc.registry.get(NAME).version == 2
    assert svc.call(NAME, ARGS).output == {"sum": 12}


def test_non_reproducible_masked_text_is_not_queued(tmp_path):
    svc = make_service(tmp_path, llm=FakeLLM([]))
    svc.registry.register("text_length", "返回文本字符数", [],
                          {"type": "object", "properties": {"text": {"type": "string"}}},
                          "def run(params):\n    if params['text'] == 'Alice':\n        raise ValueError('bad')\n    return 5\n", [])
    svc.call("text_length", {"text": "Alice"})
    assert not svc.registry.get("text_length").pending_failures


def test_new_skill_failure_is_repaired_without_second_request(tmp_path):
    svc = make_service(tmp_path, llm=FakeLLM([dict(ADD_SKILL, impl_code=BUG), {"params": ARGS}, ORACLE, ADD_SKILL]))
    result = svc.ensure("计算 7 加 5")
    assert result.ok and result.output == {"sum": 12}
    assert result.detail["version"] == 2


def test_rejected_patch_keeps_frozen_expectation_for_retry(tmp_path):
    svc = broken(tmp_path, [ORACLE, dict(ADD_SKILL, impl_code=BUG)], breaker_threshold=1, max_repair_rounds=0)
    svc.call(NAME, ARGS)
    meta = svc.registry.get(NAME)
    assert meta.status == "quarantined" and meta.version == 1
    assert meta.pending_failures[0]["expected"] == {"sum": 12}
    store = FakeStore([VecHit(id=NAME, document="", metadata={"status": "quarantined"}, sim=0.9)])
    model = FakeLLM([ADD_SKILL, {"params": ARGS}])
    svc = make_service(tmp_path, llm=model, store=store)
    result = svc.ensure("计算 7 加 5")
    assert result.ok and result.output == {"sum": 12}
    assert len(model.calls) == 2


def test_learning_disabled_or_budget_exhausted(tmp_path):
    svc = broken(tmp_path, [], failure_learning=False, breaker_threshold=1)
    svc.call(NAME, ARGS)
    assert not svc.registry.get(NAME).pending_failures
    assert not svc.llm.calls
    svc = broken(tmp_path / "budget", [], daily_token_budget=1, breaker_threshold=1)
    svc._log_event("ensure", usage={"prompt_tokens": 1})
    svc.call(NAME, ARGS)
    assert svc.registry.get(NAME).pending_failures
    assert not svc.llm.calls


def test_repair_cannot_enable_network(tmp_path):
    net = dict(ADD_SKILL, egress={"allow_hosts": ["example.com"]})
    svc = broken(tmp_path, [ORACLE, net], breaker_threshold=1, egress_hosts=["example.com"])
    svc.call(NAME, ARGS)
    assert svc.registry.get(NAME).version == 1
    assert svc.registry.get(NAME).status == "quarantined"
    assert svc.registry.get(NAME).egress is None


def test_only_synthetic_text_reaches_model_and_saved_case(tmp_path):
    schema = {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}
    candidate = {
        "name": "text_length", "description": "返回文本字符数", "tags": [], "params": schema,
        "impl_code": "def run(params):\n    return len(params['text'])\n",
        "tests": [{"input": {"text": t}, "expected": len(t)} for t in ("", "x", "xx")],
    }
    model = FakeLLM([{"expected": 5}, candidate])
    svc = make_service(tmp_path, llm=model, breaker_threshold=1)
    svc.registry.register("text_length", candidate["description"], [], schema,
                          "def run(params):\n    raise ValueError(params['text'])\n", [])
    svc.call("text_length", {"text": "Alice"})
    saved = (svc.registry.skill_dir("text_length") / "v2/tests.json").read_text(encoding="utf-8")
    assert "Alice" not in saved
    synthetic = next(c["input"]["text"] for c in json.loads(saved) if c.get("source") == "model")
    assert len(synthetic) == 5 and synthetic[0].isupper() and synthetic[1:].islower()
    assert "Alice" not in str(model.calls)
    assert svc.call("text_length", {"text": "Alice"}).output == 5


def test_distinct_failures_are_bounded_and_deduplicated(tmp_path):
    svc = broken(tmp_path, [], breaker_threshold=10)
    for b in [1, 1, 2, 3, 4, 5, 6]:
        svc.call(NAME, {"a": 7, "b": b})
    pending = svc.registry.get(NAME).pending_failures
    assert [c["input"]["b"] for c in pending] == [1, 2, 3, 4, 5]


def test_synthetic_text_preserves_structure_without_copying_content():
    meta = SkillMeta("text_demo", "文本处理", [], {"properties": {"text": {"type": "string"}}})
    raw = "Anna\r\n广场\té🎵9000"
    case = failure_case(meta, {"text": raw}, "ValueError: private")
    masked = case["input"]["text"]
    assert masked != raw and "Anna" not in masked and "广场" not in masked
    assert [len(c.encode()) for c in masked] == [len(c.encode()) for c in raw]
    assert masked[1] == masked[2] != masked[3]
    assert masked[4:6] == "\r\n" and masked[8] == "\t"
    assert masked[-4:].isdigit() and int(masked[-4:]) > 0 and masked.endswith("000")
    assert case == failure_case(meta, {"text": raw}, "ValueError: different")


def test_oracle_gets_character_widths_for_synthetic_text_only():
    meta = SkillMeta("text_demo", "返回编码长度", [], {"properties": {"text": {"type": "string"}}})
    model = FakeLLM([{"expected": 10}])
    case = failure_case(meta, {"text": "Aé雪🪐"}, "ValueError: private")
    assert derive_case(model, meta, case, [])["expected"] == 10
    payload = json.loads(model.calls[0]["user"])
    assert payload["utf8_bytes_per_character"] == {"text": [1, 2, 3, 4]}
    assert payload["input"] == case["input"]
    assert "Aé雪🪐" not in str(payload)
    assert "expected" not in payload


@pytest.mark.parametrize("text", ["123400", "xxy", "XYZ", "一丁", "😀"])
def test_canonical_text_is_remapped_if_it_matches_input(text):
    meta = SkillMeta("text_demo", "文本处理", [], {"properties": {"text": {"type": "string"}}})
    sample = failure_case(meta, {"text": text}, "ValueError: failed")["input"]["text"]
    assert sample != text
    assert len(sample.encode()) == len(text.encode())
    assert len(set(sample)) == len(set(text))
