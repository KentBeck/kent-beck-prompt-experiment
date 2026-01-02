#!/usr/bin/env python3
"""
Kent Beck Prompt Experiment

Research question: Does adding "Code like Kent Beck" to a system prompt
measurably change code generation?

Usage:
    export ANTHROPIC_API_KEY=your_key_here
    python experiment.py
"""

import anthropic
import re
import ast
import time
import json
import statistics
from dataclasses import dataclass, asdict
from typing import Optional
import traceback
import argparse

# Configuration
DEFAULT_MODEL = "claude-sonnet-4-20250514"
DEFAULT_RUNS = 10

# Coding tasks - each is a self-contained request
TASKS = {
    "stack": """Implement a Stack class in Python with methods: push(item), pop(), peek(), is_empty(), and size(). Include any tests you think are appropriate.""",
    
    "fizzbuzz": """Write a function fizzbuzz(n) that returns a list of strings for numbers 1 to n, where multiples of 3 are "Fizz", multiples of 5 are "Buzz", multiples of both are "FizzBuzz", and other numbers are their string representation. Include any tests you think are appropriate.""",
    
    "word_count": """Write a function word_frequencies(text) that takes a string and returns a dictionary mapping each word (lowercase, stripped of punctuation) to its count. Include any tests you think are appropriate.""",
    
    "shopping_cart": """Implement a ShoppingCart class with methods: add_item(name, price, quantity=1), remove_item(name), get_total(), get_item_count(), and clear(). Include any tests you think are appropriate.""",
}

# Test cases for each task (to verify correctness)
TEST_CODE = {
    "stack": '''
s = Stack()
assert s.is_empty() == True
s.push(1)
s.push(2)
assert s.size() == 2
assert s.peek() == 2
assert s.pop() == 2
assert s.pop() == 1
assert s.is_empty() == True
print("stack: PASS")
''',
    "fizzbuzz": '''
result = fizzbuzz(15)
assert result[0] == "1"
assert result[2] == "Fizz"
assert result[4] == "Buzz"
assert result[14] == "FizzBuzz"
assert len(result) == 15
print("fizzbuzz: PASS")
''',
    "word_count": '''
result = word_frequencies("Hello world hello")
assert result["hello"] == 2
assert result["world"] == 1
assert len(result) == 2
print("word_count: PASS")
''',
    "shopping_cart": '''
cart = ShoppingCart()
cart.add_item("apple", 1.50, 3)
cart.add_item("banana", 0.75, 2)
assert cart.get_item_count() == 5
assert abs(cart.get_total() - 6.00) < 0.01
cart.remove_item("apple")
assert cart.get_item_count() == 2
cart.clear()
assert cart.get_item_count() == 0
print("shopping_cart: PASS")
''',
}

# System prompts for each condition
SYSTEM_PROMPTS = {
    "control": "You are a helpful coding assistant.",
    "kent_beck": "Code like Kent Beck.",
}


@dataclass
class CodeMetrics:
    task: str
    treatment: str  # "control" or "kent_beck"
    run_number: int
    
    # Generation metrics
    response_chars: int
    response_lines: int
    generation_time_ms: int
    
    # Code structure metrics
    code_chars: int
    code_lines: int
    num_functions: int
    num_classes: int
    num_test_functions: int
    avg_function_lines: float
    max_function_lines: int
    
    # Style metrics
    num_docstrings: int
    avg_name_length: float
    num_comments: int
    
    # Complexity proxy
    num_if: int
    num_for: int
    num_while: int
    num_try: int
    
    # Quality
    syntax_valid: bool
    tests_pass: bool
    error_message: Optional[str] = None


def extract_python_code(response: str) -> str:
    """Extract Python code from markdown code blocks or raw response."""
    # Try to find ```python blocks
    pattern = r'```python\s*(.*?)```'
    matches = re.findall(pattern, response, re.DOTALL)
    if matches:
        return '\n\n'.join(matches)
    
    # Try generic ``` blocks
    pattern = r'```\s*(.*?)```'
    matches = re.findall(pattern, response, re.DOTALL)
    if matches:
        return '\n\n'.join(matches)
    
    # Return everything (might be raw code)
    return response


def analyze_code(code: str) -> dict:
    """Extract structural metrics from Python code."""
    metrics = {
        'num_functions': 0,
        'num_classes': 0,
        'num_test_functions': 0,
        'function_lengths': [],
        'num_docstrings': 0,
        'names': [],
        'num_comments': 0,
        'num_if': 0,
        'num_for': 0,
        'num_while': 0,
        'num_try': 0,
    }
    
    # Count comments
    metrics['num_comments'] = len(re.findall(r'#[^\n]*', code))
    
    # Count control flow keywords (simple proxy for complexity)
    metrics['num_if'] = len(re.findall(r'\bif\b', code))
    metrics['num_for'] = len(re.findall(r'\bfor\b', code))
    metrics['num_while'] = len(re.findall(r'\bwhile\b', code))
    metrics['num_try'] = len(re.findall(r'\btry\b', code))
    
    try:
        tree = ast.parse(code)
        
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                metrics['num_functions'] += 1
                metrics['names'].append(node.name)
                
                # Calculate function length
                if node.body:
                    start = node.lineno
                    end = max(getattr(n, 'end_lineno', n.lineno) for n in ast.walk(node) if hasattr(n, 'lineno'))
                    metrics['function_lengths'].append(end - start + 1)
                
                # Check for test functions
                if node.name.startswith('test_') or node.name.startswith('test'):
                    metrics['num_test_functions'] += 1
                
                # Check for docstring
                if (node.body and isinstance(node.body[0], ast.Expr) and 
                    isinstance(node.body[0].value, ast.Constant) and 
                    isinstance(node.body[0].value.value, str)):
                    metrics['num_docstrings'] += 1
                    
            elif isinstance(node, ast.ClassDef):
                metrics['num_classes'] += 1
                metrics['names'].append(node.name)
                
                # Check for class docstring
                if (node.body and isinstance(node.body[0], ast.Expr) and 
                    isinstance(node.body[0].value, ast.Constant) and 
                    isinstance(node.body[0].value.value, str)):
                    metrics['num_docstrings'] += 1
                    
    except SyntaxError:
        pass
    
    return metrics


def test_code(code: str, task: str) -> tuple[bool, str]:
    """Test if the code runs and passes test cases."""
    test_code_str = TEST_CODE.get(task, "")
    full_code = code + "\n\n" + test_code_str
    
    try:
        exec(full_code, {})
        return True, ""
    except Exception as e:
        return False, f"{type(e).__name__}: {str(e)}"


def generate_code(client, task_prompt: str, treatment: str, model: str) -> tuple[str, int]:
    """Generate code using Claude API."""
    
    system = SYSTEM_PROMPTS[treatment]
    
    start = time.time()
    response = client.messages.create(
        model=model,
        max_tokens=2000,
        system=system,
        messages=[{"role": "user", "content": task_prompt}]
    )
    elapsed_ms = int((time.time() - start) * 1000)
    
    return response.content[0].text, elapsed_ms


def run_single_trial(client, task_name: str, task_prompt: str, treatment: str, 
                     run_number: int, model: str) -> CodeMetrics:
    """Run a single trial and collect metrics."""
    
    response_text, gen_time = generate_code(client, task_prompt, treatment, model)
    code = extract_python_code(response_text)
    
    # Check syntax
    syntax_valid = True
    try:
        ast.parse(code)
    except SyntaxError:
        syntax_valid = False
    
    # Test code
    tests_pass, error_msg = test_code(code, task_name)
    
    # Analyze structure
    analysis = analyze_code(code)
    
    avg_func_lines = (statistics.mean(analysis['function_lengths']) 
                      if analysis['function_lengths'] else 0)
    max_func_lines = max(analysis['function_lengths']) if analysis['function_lengths'] else 0
    avg_name_len = (statistics.mean(len(n) for n in analysis['names']) 
                    if analysis['names'] else 0)
    
    return CodeMetrics(
        task=task_name,
        treatment=treatment,
        run_number=run_number,
        response_chars=len(response_text),
        response_lines=response_text.count('\n') + 1,
        generation_time_ms=gen_time,
        code_chars=len(code),
        code_lines=code.count('\n') + 1,
        num_functions=analysis['num_functions'],
        num_classes=analysis['num_classes'],
        num_test_functions=analysis['num_test_functions'],
        avg_function_lines=round(avg_func_lines, 1),
        max_function_lines=max_func_lines,
        num_docstrings=analysis['num_docstrings'],
        avg_name_length=round(avg_name_len, 1),
        num_comments=analysis['num_comments'],
        num_if=analysis['num_if'],
        num_for=analysis['num_for'],
        num_while=analysis['num_while'],
        num_try=analysis['num_try'],
        syntax_valid=syntax_valid,
        tests_pass=tests_pass,
        error_message=error_msg if error_msg else None,
    )


def run_experiment(client, num_runs: int, model: str):
    """Run the full experiment."""
    results = []
    
    for task_name, task_prompt in TASKS.items():
        print(f"\n{'='*60}")
        print(f"Task: {task_name}")
        print(f"{'='*60}")
        
        for treatment in ["control", "kent_beck"]:
            print(f"\n  Treatment: {treatment}")
            for run in range(num_runs):
                print(f"    Run {run + 1}/{num_runs}...", end=" ", flush=True)
                try:
                    metrics = run_single_trial(client, task_name, task_prompt, 
                                               treatment, run + 1, model)
                    results.append(metrics)
                    status = "✓ PASS" if metrics.tests_pass else f"✗ FAIL: {metrics.error_message[:50] if metrics.error_message else 'unknown'}"
                    print(status)
                except Exception as e:
                    print(f"ERROR: {e}")
                    traceback.print_exc()
                
                # Small delay to avoid rate limiting
                time.sleep(0.5)
    
    return results


def summarize_results(results: list[CodeMetrics]):
    """Generate summary statistics."""
    
    summary = {}
    
    for task in TASKS.keys():
        summary[task] = {}
        
        for treatment in ["control", "kent_beck"]:
            subset = [r for r in results if r.task == task and r.treatment == treatment]
            
            if not subset:
                continue
                
            summary[task][treatment] = {
                'n': len(subset),
                'tests_pass_rate': sum(1 for r in subset if r.tests_pass) / len(subset),
                'avg_code_lines': statistics.mean(r.code_lines for r in subset),
                'std_code_lines': statistics.stdev(r.code_lines for r in subset) if len(subset) > 1 else 0,
                'avg_num_functions': statistics.mean(r.num_functions for r in subset),
                'avg_function_lines': statistics.mean(r.avg_function_lines for r in subset),
                'avg_num_tests': statistics.mean(r.num_test_functions for r in subset),
                'avg_docstrings': statistics.mean(r.num_docstrings for r in subset),
                'avg_comments': statistics.mean(r.num_comments for r in subset),
                'avg_name_length': statistics.mean(r.avg_name_length for r in subset),
                'avg_complexity': statistics.mean(r.num_if + r.num_for + r.num_while for r in subset),
                'avg_gen_time_ms': statistics.mean(r.generation_time_ms for r in subset),
            }
    
    return summary


def print_comparison(summary: dict):
    """Print a nice comparison table."""
    
    print("\n" + "="*80)
    print("RESULTS SUMMARY")
    print("="*80)
    
    metrics_to_show = [
        ('tests_pass_rate', 'Pass Rate', '{:.0%}'),
        ('avg_code_lines', 'Avg Lines', '{:.1f}'),
        ('avg_num_functions', 'Avg Functions', '{:.1f}'),
        ('avg_function_lines', 'Avg Func Length', '{:.1f}'),
        ('avg_num_tests', 'Avg Test Funcs', '{:.1f}'),
        ('avg_docstrings', 'Avg Docstrings', '{:.1f}'),
        ('avg_comments', 'Avg Comments', '{:.1f}'),
        ('avg_name_length', 'Avg Name Len', '{:.1f}'),
        ('avg_complexity', 'Avg Branches', '{:.1f}'),
    ]
    
    for task in summary.keys():
        print(f"\n{task.upper()}")
        print("-" * 60)
        print(f"{'Metric':<20} {'Control':>15} {'Kent Beck':>15} {'Δ':>10}")
        print("-" * 60)
        
        control = summary[task].get('control', {})
        kent = summary[task].get('kent_beck', {})
        
        for key, label, fmt in metrics_to_show:
            c_val = control.get(key, 0)
            k_val = kent.get(key, 0)
            delta = k_val - c_val
            
            c_str = fmt.format(c_val)
            k_str = fmt.format(k_val)
            d_str = f"{delta:+.1f}" if abs(delta) > 0.05 else "~0"
            
            print(f"{label:<20} {c_str:>15} {k_str:>15} {d_str:>10}")


def main():
    parser = argparse.ArgumentParser(description="Kent Beck Prompt Experiment")
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"Model to use (default: {DEFAULT_MODEL})")
    parser.add_argument("--runs", type=int, default=DEFAULT_RUNS, help=f"Runs per condition (default: {DEFAULT_RUNS})")
    parser.add_argument("--output", default="experiment_results.json", help="Output file for raw results")
    args = parser.parse_args()
    
    client = anthropic.Anthropic()
    
    print("Kent Beck Code Style Experiment")
    print("=" * 60)
    print(f"Model: {args.model}")
    print(f"Tasks: {list(TASKS.keys())}")
    print(f"Runs per condition: {args.runs}")
    print(f"Total API calls: {len(TASKS) * 2 * args.runs}")
    print("=" * 60)
    
    results = run_experiment(client, num_runs=args.runs, model=args.model)
    
    # Save raw results
    with open(args.output, "w") as f:
        json.dump([asdict(r) for r in results], f, indent=2)
    
    print(f"\nRaw results saved to {args.output}")
    
    # Generate and print summary
    summary = summarize_results(results)
    
    summary_file = args.output.replace("_results.json", "_summary.json")
    with open(summary_file, "w") as f:
        json.dump(summary, f, indent=2)
    
    print_comparison(summary)
    
    print("\n" + "="*60)
    print("Experiment complete!")


if __name__ == "__main__":
    main()
