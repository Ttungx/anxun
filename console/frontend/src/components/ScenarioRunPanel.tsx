import type { ScenarioRun } from '../types/api'

type ScenarioRunPanelProps = {
  run: ScenarioRun | null
  error: string | null
}

function formatExpected(value: ScenarioRun['expectation_report'][number]['expected']): string {
  if (Array.isArray(value)) return value.length > 0 ? value.join(', ') : 'none'
  if (value === null || value === undefined) return 'none'
  return String(value)
}

export function ScenarioRunPanel({ run, error }: ScenarioRunPanelProps) {
  return (
    <section aria-label="scenario dry-run panel">
      <h3>最近场景 Dry-run</h3>
      {error && <p>{error}</p>}
      {!run ? (
        <p>尚未启动场景 dry-run</p>
      ) : (
        <div>
          <p>{run.run_id}</p>
          <p>{run.scenario_title}</p>
          <p>{run.status}</p>
          <p>{run.target_edges.join(', ')}</p>

          <h4>步骤</h4>
          <ol>
            {run.steps.map((step) => (
              <li key={step.step_id}>
                <strong>{step.step_id}</strong>
                <p>{step.edge_id}</p>
                <p>{step.sample}</p>
                <p>{step.status}</p>
                <p>{step.expected_label}</p>
                <p>{step.expected_agent_effect}</p>
                <p>{step.dry_run_note}</p>
              </li>
            ))}
          </ol>

          <h4>预期校验</h4>
          <ul>
            {run.expectation_report.map((check) => (
              <li key={check.check_id}>
                <strong>{check.label}</strong>
                <p>{`expected: ${formatExpected(check.expected)}`}</p>
                <p>{check.status}</p>
                <p>{check.note}</p>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}
