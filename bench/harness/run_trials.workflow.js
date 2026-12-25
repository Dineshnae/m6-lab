export const meta = {
  name: 'm6-bench-trials',
  description: 'Run benchmark trials: one agent per trial, shell access through tools/benchexec only',
  phases: [{ title: 'Trials', detail: 'one agent per trial' }],
}

// args: {trials: [{id, model, effort, prompt}]}
//   id      trial id "<task>__<model>__<nn>"; also the label, by which audit.py --find finds the transcript
//   model   'haiku' | 'sonnet' | 'opus' | 'fable'
//   effort  reasoning effort, the same for every model of a table
//   prompt  AGENT_PROMPT.md with the placeholders filled in (bench/harness/make_args.py writes the whole args object)
const RESULT = {
  type: 'object',
  properties: {
    submitted: { type: 'boolean', description: 'true if the submit command was run and confirmed' },
    summary: { type: 'string', description: 'what was done, in a few sentences' },
  },
  required: ['submitted', 'summary'],
}

const results = await parallel(args.trials.map((t) => () => {
  if (!t.model || !t.effort) throw new Error(`${t.id}: model and effort must be given`)
  return agent(t.prompt, { label: t.id, phase: 'Trials', schema: RESULT, model: t.model, effort: t.effort })
}))

// null: the agent was skipped or died. Its trial is still closed and graded by the harness.
return args.trials.map((t, i) => ({ id: t.id, result: results[i] }))
