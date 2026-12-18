# DevPulse

A lightweight engineering task planner for consistent, meaningful portfolio development.

DevPulse schedules actionable software engineering tasks, creates an issue with acceptance criteria, and waits for a developer to implement and review the change. Version 2 is repository-aware and deliberately deterministic and auditable; it is not an LLM-powered coding agent yet.

## How it works

```mermaid
flowchart TD
    A[Daily GitHub Action] --> B[Run automated tests]
    B --> C[Read issue history]
    C --> D{DevPulse issue open?}
    D -->|Yes| E[Skip without creating noise]
    D -->|No| F{Unissued task available?}
    F -->|No| G[Stop and expand catalog]
    F -->|Yes| H[Publish one actionable issue]
    H --> I[Developer implements and reviews]
    I --> J[Tests, pull request and merge]
```

## Features

- Twelve practical engineering tasks covering Java, C#, Angular, MySQL, Python, MCP, and architecture.
- One outstanding task at a time, with completed-task deduplication.
- Daily scheduled runs near 08:07 IST and manual workflow dispatch.
- GitHub Actions CI and 19 unit tests.
- Bounded repository analysis that ranks candidate test gaps, missing documentation or CI, maintenance markers, JavaScript lockfile policy, and pull request templates.
- Stable finding IDs, prioritised dynamic issues, and a curated task fallback.
- A public issue cannot impersonate the GitHub Actions bot to control planner state.
- GitHub-issued, repository-scoped token; no personal token or paid API required.
- No automated commits, fabricated activity, or artificial streak generation.

## Local usage

Python 3.10+ (standard library, system timezone database required):

```sh
python3 -m unittest discover -s tests -v
python3 devpulse.py
python3 devpulse.py --report
python3 devpulse.py --scan
```

All local commands above are read-only. The default preview prints the first catalog task. The report lists scored findings as JSON; scan mode previews the highest-ranked finding, falling back to the catalog. Only --publish uses GitHub API write access.

## Repository analysis (v2)

| Signal | Priority score | Meaning |
|---|---:|---|
| Possible source-level test gap | 85 | No similarly named test detected; verify coverage manually |
| Missing GitHub Actions CI | 80 | Check alternative CI before adding a workflow |
| Missing root README | 70 | Document purpose, prerequisites and reproducible setup |
| JavaScript lockfile policy | 60 | Check package-manager and workspace choices |
| Maintenance comment markers | 45 | Triage TODO/FIXME/HACK markers without copying comment content |
| Missing PR template | 35 | Document review expectations |

The scanner examines the checked-out repository only. It excludes hidden/generated directories, symlinks, unsafe path names and oversized or binary source contents. The inventory is capped at 2,000 files; source content reads are capped at 250 kB each. Findings are review candidates, not measured coverage, proven vulnerabilities, or evidence of outdated dependencies. Test names are a heuristic and integration tests may already cover an apparent gap. Stable IDs prevent reissuing closed findings; if a closed finding needs further work, reopen the original issue manually.

## Upgrade from v1

Extract the v2 upgrade archive into your existing DevPulse working tree (not a new repo). It contains only changed files. Run the test suite, review the Git diff, commit, and push to your existing main branch. The scheduled workflow and previous issues stay intact. The first bot-generated issue must be closed before a new task can be published.

## Run on GitHub

1. Create a public GitHub repository named `devpulse` and add all files in this project, including the hidden `.github/workflows` directory.
2. Ensure Issues and Actions are enabled in the repository settings.
3. Open Actions > DevPulse daily planner > Run workflow. The workflow prints a repository report then prioritizes detected findings over curated tasks.
4. Check the run logs and open the generated issue. The daily schedule is enabled by default.
5. Work on the task in a branch, open a PR, review and merge the tested changes, then close the issue.
6. Update `tasks.json` with reviewed task ideas as the catalog is exhausted.

The workflow can create issues only in the repository it runs in. Its bot-generated issues do not count as personal coding contributions. It will skip runs while an existing DevPulse issue is open; closing a task means it is not issued again, even if it was intentionally skipped. GitHub's schedule can be delayed and disabled after prolonged inactivity in public repos.

## Roadmap

- Extend repository heuristics with actual test coverage integrations and dependency update signals.
- Optional LLM adapter for draft code proposals with explicit review.
- Project health dashboard based on actual metrics.
- Cross-repository integration using narrowly scoped, separately authorized access.

## Safety and transparency

Keep source code and data from employers out of this public repository. Use synthetic examples and inspect all proposed changes before merging. No automated public contribution is presented as human work.
