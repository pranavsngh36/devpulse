# DevPulse

A lightweight engineering task planner for consistent, meaningful portfolio development.

DevPulse schedules actionable software engineering tasks, creates an issue with acceptance criteria, and waits for a developer to implement and review the change. The first version is deliberately deterministic and auditable; it is not an LLM-powered coding agent yet.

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
- GitHub Actions CI and nine unit tests.
- GitHub-issued, repository-scoped token; no personal token or paid API required.
- No automated commits, fabricated activity, or artificial streak generation.

## Local usage

Python 3.10+ (standard library, system timezone database required):

```sh
python3 -m unittest discover -s tests -v
python3 devpulse.py
```

The second command prints the first task in the catalog and never contacts GitHub.

## Run on GitHub

1. Create a public GitHub repository named `devpulse` and add all files in this project, including the hidden `.github/workflows` directory.
2. Ensure Issues and Actions are enabled in the repository settings.
3. Open Actions > DevPulse daily planner > Run workflow.
4. Check the run logs and open the generated issue. The daily schedule is enabled by default.
5. Work on the task in a branch, open a PR, review and merge the tested changes, then close the issue.
6. Update `tasks.json` with reviewed task ideas as the catalog is exhausted.

The workflow can create issues only in the repository it runs in. Its bot-generated issues do not count as personal coding contributions. It will skip runs while an existing DevPulse issue is open; closing a task means it is not issued again, even if it was intentionally skipped. GitHub's schedule can be delayed and disabled after prolonged inactivity in public repos.

## Roadmap

- Repository-aware task suggestions based on actual coverage gaps, TODOs and dependency updates.
- Optional LLM adapter for draft code proposals with explicit review.
- Project health dashboard based on actual metrics.
- Cross-repository integration using narrowly scoped, separately authorized access.

## Safety and transparency

Keep source code and data from employers out of this public repository. Use synthetic examples and inspect all proposed changes before merging. No automated public contribution is presented as human work.
