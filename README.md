# Kent Beck Prompt Experiment

**Research question:** Does adding "Code like Kent Beck" to a system prompt measurably change code generation?

## Background

This experiment emerged from a discussion about the economic value of encoding expertise in prompts. The hypothesis:

> "Code like Kent Beck" as a prompt might be *cheap insurance*—minimal cost increase (a few extra tokens), but it shifts the distribution away from the worst outcomes where code is so tangled that iterative improvement fails.

## What We Measure

### Structural Metrics
- **Line count** - total lines of code generated
- **Function count** - number of functions/methods defined
- **Average function length** - lines per function (smaller = more decomposed)
- **Test function count** - functions starting with `test_`
- **Docstring count** - documented functions/classes
- **Comment count** - inline documentation
- **Average name length** - proxy for intention-revealing names
- **Branching complexity** - count of if/for/while/try statements

### Quality Metrics
- **Syntax validity** - does it parse?
- **Test pass rate** - does it actually work?

## Experimental Design

- **Tasks:** 4 coding problems (Stack, FizzBuzz, Word Frequencies, Shopping Cart)
- **Conditions:** 
  - Control: `"You are a helpful coding assistant."`
  - Treatment: `"Code like Kent Beck."`
- **Trials:** 10 runs per task × condition = 80 API calls
- **Model:** Claude Sonnet (configurable)

## Running the Experiment

```bash
# Install dependencies
pip install anthropic

# Set your API key
export ANTHROPIC_API_KEY=your_key_here

# Run the experiment
python experiment.py
```

Results are saved to:
- `experiment_results.json` - raw data for all trials
- `experiment_summary.json` - aggregated statistics

## Hypotheses

| Metric | Control | "Kent Beck" | Rationale |
|--------|---------|-------------|-----------|
| Avg function length | 8-12 lines | 4-7 lines | Smaller functions is signature KB style |
| Num functions | 4-6 | 7-12 | More decomposition |
| Num test functions | 1-3 | 4-8 | TDD association |
| Avg name length | 6-8 chars | 8-12 chars | Intention-revealing names |

## Limitations

This measures *structure*, not *value*. The economically interesting questions require a second-stage experiment:

1. Take generated code from both conditions
2. Request modifications ("add a `peek_all()` method", "handle Unicode")
3. Measure: modification success rate, iteration count, breakage rate

The hypothesis: "Kent Beck" code has higher *option value*—it's easier to change safely.

## Contributing

Ideas for extensions:
- [ ] Add more coding tasks
- [ ] Test other "style" prompts (e.g., "Code like a Google engineer")
- [ ] Implement the modification/maintainability second stage
- [ ] Add cyclomatic complexity calculation
- [ ] Track token usage for cost analysis

## License

MIT

## Origin

This experiment was designed in a conversation between Kent Beck and Claude about estimating the ROI of software development and whether expertise can be economically encoded in prompts.
