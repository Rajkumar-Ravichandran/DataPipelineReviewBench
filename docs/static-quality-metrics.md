# Static source-shape measures

`reviewbench verify-patches` reports source-shape measures for the original and submitted
primary Python file. The Open Code Review repair report includes the same measures for each
assembled candidate.

| Measure | Definition |
| --- | --- |
| Source bytes | UTF-8 byte count of the file |
| Source lines | Number of lines returned by Python `splitlines()` |
| Function count | Sync and async definitions, including nested functions and methods |
| Branch points | Conditional, loop, and exception nodes; extra boolean operands; match cases; comprehension filters |
| Maximum function length | Largest AST line span from a function definition to its final line |
| Exact duplicate function bodies | Extra AST-identical function bodies, ignoring source locations |

The report includes before values, after values, and numeric deltas. It does not combine them into
a score or use them to pass or fail a repair. Lower values do not always mean better code. These
measures do not inspect callers, types, runtime performance, documentation quality, or behavior
outside the case invariant. Exact duplicate detection does not find renamed or structurally similar
code. Treat the values as review prompts.

This local, deterministic layer complements executable invariants and clean controls. Recent
maintainability research also shows that passing tests alone does not establish that a change
resolved a code review ([ReviewBench-M](https://arxiv.org/abs/2612.07307)).
