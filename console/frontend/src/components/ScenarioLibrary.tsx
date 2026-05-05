import type { ScenarioSummary } from '../types/api'

type ScenarioLibraryProps = {
  scenarios: ScenarioSummary[]
  isLoading: boolean
  error: string | null
  busyScenarioId: string | null
  onStartDryRun: (scenarioId: string) => void
}

export function ScenarioLibrary({
  scenarios,
  isLoading,
  error,
  busyScenarioId,
  onStartDryRun,
}: ScenarioLibraryProps) {
  return (
    <section aria-label="scenario library">
      <div>
        <span>Scenario Library</span>
        <h3>场景演示库</h3>
        <p>基于 manifest 预演多 Edge 协同故事；P4 第一版只执行 dry-run。</p>
      </div>

      {isLoading && <p>场景加载中...</p>}
      {error && <p>{error}</p>}
      {!isLoading && !error && scenarios.length === 0 && <p>暂无可用演示场景</p>}

      {scenarios.length > 0 && (
        <div>
          {scenarios.map((scenario) => (
            <article key={scenario.scenario_id}>
              <h4>{scenario.title}</h4>
              <p>{scenario.summary}</p>
              <p>{scenario.target_edges.join(', ')}</p>
              <p>{`步骤 ${scenario.step_count}`}</p>
              <p>{`review: ${scenario.expected_review_decision || 'not_applicable'}`}</p>
              <p>{`actions: ${scenario.expected_action_types.length > 0 ? scenario.expected_action_types.join(', ') : 'none'}`}</p>
              <p>{scenario.requires_context_request ? 'requires context request' : 'no context request required'}</p>
              {scenario.tags.length > 0 && <p>{scenario.tags.join(' · ')}</p>}
              <button
                type="button"
                disabled={busyScenarioId !== null}
                onClick={() => onStartDryRun(scenario.scenario_id)}
                aria-label={`Dry-run ${scenario.title}`}
              >
                {busyScenarioId === scenario.scenario_id ? 'Dry-run 生成中...' : '启动 Dry-run'}
              </button>
            </article>
          ))}
        </div>
      )}
    </section>
  )
}
