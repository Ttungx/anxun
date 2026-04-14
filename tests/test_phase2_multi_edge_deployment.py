from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
COMPOSE = ROOT / "docker-compose.yml"
DEPLOYMENT_DOC = ROOT / "docs/references/deployment.md"
README = ROOT / "README.md"


class Phase2MultiEdgeDeploymentTests(unittest.TestCase):
    def test_compose_declares_multi_edge_profile_services(self):
        text = COMPOSE.read_text(encoding="utf-8")

        self.assertIn("edge-agent-edge2:", text)
        self.assertIn("edge-agent-edge3:", text)
        self.assertIn("profiles:", text)
        self.assertIn('"multi-edge"', text)

    def test_central_agent_receives_edge_context_url_map(self):
        """验证 central-agent 的 environment 中显式透传 EDGE_CONTEXT_URL_MAP。

        这是 Phase 2 多 Edge 拓扑的关键契约：central-agent 必须能按 edge_id
        回拉指定 edge 的 context / actions。
        """
        text = COMPOSE.read_text(encoding="utf-8")

        # 验证 central-agent 服务中包含 EDGE_CONTEXT_URL_MAP 环境变量透传
        self.assertIn("EDGE_CONTEXT_URL_MAP=${EDGE_CONTEXT_URL_MAP:-}", text)

    def test_no_unused_named_volumes(self):
        """验证 volumes 段落中不存在未使用的 named volume 定义。

        edge2/edge3 使用 bind mount (./edge-agent/uploads-edge2 等)，
        named volume 段落不应定义 uploads-edge2 / uploads-edge3。
        """
        text = COMPOSE.read_text(encoding="utf-8")

        # 提取 volumes 段落（从 "volumes:" 行到文件末尾或下一个顶层 key）
        volumes_start = text.find("\nvolumes:")
        if volumes_start == -1:
            return  # 没有 volumes 段落，测试通过

        volumes_section = text[volumes_start:]

        # named volume 定义格式为 "  volume-name:" (缩进 + 名称 + 冒号)
        # 不应存在 uploads-edge2 或 uploads-edge3 的 named volume 定义
        self.assertNotIn("  uploads-edge2:", volumes_section)
        self.assertNotIn("  uploads-edge3:", volumes_section)

    def test_deployment_doc_describes_multi_edge_startup_and_context_map(self):
        text = DEPLOYMENT_DOC.read_text(encoding="utf-8")

        self.assertIn("docker compose --profile multi-edge up -d", text)
        self.assertIn(
            "EDGE_CONTEXT_URL_MAP='{"
            '"edge1":"http://edge-agent:8002",'
            '"edge2":"http://edge-agent-edge2:8002",'
            '"edge3":"http://edge-agent-edge3:8002"'
            "}'",
            text,
        )

    def test_readme_mentions_phase2_multi_edge_profile(self):
        text = README.read_text(encoding="utf-8")

        self.assertIn("multi-edge", text)
        self.assertIn("edge-agent-edge2", text)
        self.assertIn("edge-agent-edge3", text)


if __name__ == "__main__":
    unittest.main()
