import json

from training.adapter_pipeline.serializer import (
    SYSTEM_PROMPT,
    TRAIN_CHAT_TEMPLATE,
    _load_runtime_contract,
    build_runtime_user_prompt,
    build_training_messages,
)


def test_training_template_marks_only_assistant_generation() -> None:
    assert "{%- generation %}" in TRAIN_CHAT_TEMPLATE
    assert "{%- endgeneration %}" in TRAIN_CHAT_TEMPLATE
    assert TRAIN_CHAT_TEMPLATE.count("{%- generation %}") == 1
    assert "<think>\\n\\n</think>\\n\\n" in TRAIN_CHAT_TEMPLATE


def test_serializer_matches_runtime_system_and_user_contract() -> None:
    output = json.dumps(
        {
            "label": "Normal",
            "confidence": 0.9,
            "rationale": "ordinary TLS",
            "evidence_signals": [],
        }
    )
    messages = build_training_messages(
        {
            "flow_text": "ip.src: 10.0.0.1, tcp.dstport: 443",
            "five_tuple": {"src_ip": "10.0.0.1", "dst_port": 443, "protocol": "TCP"},
            "output": output,
        }
    )

    assert messages[0] == {"role": "system", "content": SYSTEM_PROMPT}
    assert messages[1]["role"] == "user"
    assert "Labels:" in messages[1]["content"]
    assert "Flow text: ip.src: 10.0.0.1, tcp.dstport: 443" in messages[1]["content"]
    assert messages[2] == {"role": "assistant", "content": output}


def test_serializer_uses_the_runtime_tokenizer_budget() -> None:
    flow_text = ", ".join(f"field{index}: {'x' * 40}" for index in range(200))
    five_tuple = {"src_ip": "10.0.0.1", "dst_ip": "10.0.0.2", "dst_port": 443}
    prompt = build_runtime_user_prompt(flow_text, five_tuple)

    contract = _load_runtime_contract()
    unbounded = contract.build_classification_prompt(flow_text=flow_text, five_tuple=five_tuple)
    runtime_prompt, runtime_truncated = contract.truncate_classification_prompt(
        unbounded,
        contract.DEFAULT_CLASSIFICATION_PROMPT_TOKEN_BUDGET,
    )
    assert runtime_truncated is True
    assert prompt == runtime_prompt
