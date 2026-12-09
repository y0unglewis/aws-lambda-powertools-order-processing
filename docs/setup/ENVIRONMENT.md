# Development environment — W1-06 / W2-01 (partial)

## Tools

| Tool | Requirement | Purpose |
|---|---|---|
| Node.js | 22 LTS (>=22.13), latest security patch in 22.x | Local runtime; planned Lambda runtime nodejs22.x |
| npm | 10+ compatible with Node 22 | Install locked dependencies |
| TypeScript | 5.9.3 | Strict typechecking and compile to JavaScript |
| ESLint | 10.x | Code checks |
| Jest | 30.x | Local unit tests |
| Git | Current supported version | Branches and PRs |
| AWS CLI | v2 | Later Learner Lab preflight/deployment |
| Python | 3.10+ | Worklog tooling only |
| VS Code / Postman | Optional | Editing/API tests later |

Node 22 is supported by AWS Lambda at the time of planning. Verify availability in the actual Learner Lab before deployment. See [Lambda runtimes](https://docs.aws.amazon.com/lambda/latest/dg/lambda-runtimes.html). No AWS calls or credentials are needed for local setup. Do not install CDK, Docker, SAM or Powertools yet; add runtime packages with the corresponding implementation tasks.

## Windows setup

Use PowerShell. Check tools first to avoid reinstalling existing software:

```powershell
git --version
node --version
npm.cmd --version
aws --version
py -3 --version
```

Install missing tools only: [Git for Windows](https://git-scm.com/download/win), [Node.js 22](https://nodejs.org/en/download), [AWS CLI v2](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html), [Python](https://www.python.org/downloads/windows/). Select the latest patch for the Node 22 major version, rather than blindly selecting another major. Reopen the terminal after installation. Do not change PowerShell execution policy; use npm.cmd if npm.ps1 is blocked.

If already cloned, run only git fetch and switch commands. Otherwise:

```powershell
git clone https://github.com/y0unglewis/aws-lambda-powertools-order-processing.git
cd aws-lambda-powertools-order-processing
git fetch origin
git switch --track origin/chore/w1-06-dev-environment
```

If branch already exists locally: git switch chore/w1-06-dev-environment. After PR merge, use develop instead.

```powershell
npm.cmd ci --ignore-scripts
npm.cmd run typecheck
npm.cmd run lint
npm.cmd run build
npm.cmd test
py -3 -m unittest discover -s tests -p "test_summarize_worklogs.py"
py -3 scripts/summarize_worklogs.py --check
```

Build outputs dist/ and is not a Lambda deployment bundle. Tests use compiled TypeScript to avoid introducing a separate TS test transformer. The sample region validation is a local smoke check, not the order application.

## AWS CLI

Installing the CLI and checking aws --version is enough for this task. W1-08 will verify identity, role, permissions and budget with the official temporary Learner Lab credentials. Do not create IAM credentials, configure a personal AWS account, or commit secrets. Do not paste credentials or raw identity output into chat/GitHub.

## Student acceptance (not completed yet)

- [ ] Confirm Node/npm/Git/AWS CLI/Python versions on the student's machine.
- [ ] npm ci succeeds from the committed lockfile.
- [ ] typecheck/lint/build/test succeed locally.
- [ ] Understand what each command does; review AI-generated changes.
- [ ] Record actual minutes and evidence in worklog (no AI execution time).
- [ ] W1-07 architecture/API/data contracts approved before W2-01 final acceptance.

## AI-assisted record

2026-12-09: ChatGPT prepared the development configuration, local region smoke tests, CI and Windows instructions at the student's request. The student has not confirmed installing/running the tools or reviewing the code. No student minutes recorded; no AWS resources deployed. W1-06 and W2-01 are not closed.

## Verified CI evidence (2026-12-09)

- Initial run [48212115632](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/actions/runs/48212115632) failed because the TypeScript lint rule disallowed CommonJS test imports. Fixed only in the test scope; migrated ESLint 9 (EOL) to 10.
- Bootstrap run [48212271744](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/actions/runs/48212271744): Node 22.23.5, npm 10.9.9; lockfile v3 generated and committed; install, typecheck, lint, build, 4 Jest unit tests, 4 Python worklog tests and summary check passed. Lock resolved TypeScript 5.9.3, ESLint 10.16.0, Jest 30.5.2, typescript-eslint 8.75.0.
- npm reported deprecated transitive glob dependencies; these are development dependencies. Deprecation warnings are not a completed security assessment. Check audit output separately before adding deployment dependencies. No claim of zero vulnerabilities.
- The one-time lockfile bootstrap workflow was removed after generating the lock. Persistent CI has contents: read only; no AWS access.
- Student Windows machine, AWS CLI and Learner Lab remain unverified. This CI evidence does not satisfy the student local acceptance or AWS deployment requirements. No student minutes inferred.
