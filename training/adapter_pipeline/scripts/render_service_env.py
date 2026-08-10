from __future__ import annotations

import argparse


def build_env_payload(adapter_name: str, adapter_path: str) -> str:
    return "\n".join(
        [
            "ENABLE_ADAPTERS=true",
            f"DEFAULT_ADAPTER={adapter_name}",
            f"DEFAULT_ADAPTER_PATH={adapter_path}",
            "VLLM_MAX_LORA_RANK=32",
        ]
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Render central-edge-model-service adapter env.")
    parser.add_argument("--adapter-name", required=True)
    parser.add_argument("--adapter-path", required=True)
    args = parser.parse_args()
    print(build_env_payload(args.adapter_name, args.adapter_path))


if __name__ == "__main__":
    main()
