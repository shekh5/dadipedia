# Contributing to Dadipedia

How our team of 4 works together on this repo during WeMakeDevs Winter Hacks 2026.
**Deadline: Sunday 20 Dec 2026, submit by 11:00 PM IST.**

## Branches

| Branch | What it is | Who merges into it |
| --- | --- | --- |
| `main` | Production. This is what the judges see. Must always run end to end. | Team lead only, from `develop`, at release times |
| `develop` | Integration. All features come together here and get tested. | Anyone, through a reviewed Pull Request |
| `feature/<area>-<name>` | One task, e.g. `feature/agent-steps`, `feature/fe-cook-mode` | Its owner |

```
feature/<area>-<name>  --PR-->  develop  --PR (release times only)-->  main
 (cut from latest develop)      (test all together)                   (production)
```

**Rules**
- Never commit directly to `main` or `develop`. Always use a feature branch + Pull Request.
- Feature PRs always target `develop`, never `main`.
- Only the team lead opens `develop` -> `main`, at the release times below.

## One-time setup

1. Accept the invite: https://github.com/shekh5/dadipedia/invitations
2. Clone and set your identity (use the SAME email as your GitHub account, otherwise your commits won't count as yours):

```bash
git clone https://github.com/shekh5/dadipedia.git
cd dadipedia
git config user.name  "Your Name"
git config user.email "your-github-email@example.com"
git switch develop
```

## Every task, step by step

```bash
# 1. Start from the latest develop
git switch develop
git pull

# 2. Create your feature branch
git switch -c feature/fe-cook-mode

# 3. Work in small steps. Commit every 30-60 minutes
git add -A
git commit -m "feat(frontend): seek video to step start and pause at end"
git push -u origin feature/fe-cook-mode     # first push; after that just: git push

# 4. Before opening the PR, catch up with develop
git fetch origin
git rebase origin/develop                   # fix conflicts if any, then:
git push --force-with-lease

# 5. On GitHub: open a Pull Request
#    base: develop   <-   compare: feature/fe-cook-mode
#    Post the PR link in the team group. One teammate reviews and merges.

# 6. After merge: delete the branch, then start the next task from step 1
```

**Commit message format:** `type(area): what changed`
Types: `feat`, `fix`, `docs`, `chore`, `test`.
Examples: `feat(agent): add find_moment tool`, `fix(aws): set S3 CORS for PUT`, `docs(readme): add setup steps`

**Pull Requests**
- One feature per PR, under about 300 lines.
- Reviewer checks: it runs, and it only touches the author's folder. Merge within 15 minutes.
- Use **Create a merge commit** (not squash), so everyone's commits stay in the history.

## Who owns what

Each person works in their own folder, so we almost never get merge conflicts.

| Member | Role | Folder | Branches (in order) |
| --- | --- | --- | --- |
| Bhawani (shekh5) | Backend + agent lead, repo admin | `backend/app/`, `backend/agent/` | `feature/agent-steps`, `feature/agent-find-moment`, `feature/agent-normalize` |
| Member 2 | AWS infra | `backend/aws/`, `infra/` | `feature/aws-clients`, `feature/transcribe-job`, `feature/voice-question`, `feature/deploy-sam` |
| Member 3 | Frontend | `frontend/` | `feature/fe-upload`, `feature/fe-cook-mode`, `feature/fe-ask-mic`, `feature/fe-polish` |
| Member 4 | Content, eval, docs | `samples/`, `eval/`, `docs/`, `README.md` | `feature/samples`, `feature/eval-script`, `feature/readme`, `feature/writeup` |

Shared folder `contracts/` (recipe JSON schema + API shapes): change only by a PR approved by Backend lead + Frontend.

## Sync and release times (IST)

At each **sync**: everyone pushes, open PRs get reviewed and merged into `develop`, everyone runs `git switch develop && git pull`. 10-minute call.
At each **release**: test the full flow on `develop` (upload -> steps -> ask -> clip plays), then the team lead merges `develop` -> `main`.

| Time | Type | Must be in `develop` |
| --- | --- | --- |
| Sat 7:00 PM | Sync | Scaffold, contracts, S3 client, upload page shell, sample fixtures |
| Sat 10:00 PM | Sync | Transcribe job + transcript parser, upload working |
| Sat 1:00 AM | Sync | Agent steps saved to DynamoDB; cook mode on mock JSON |
| Sun 11:00 AM | Sync | `find_moment` API; cook mode on real API; eval script |
| Sun 2:00 PM | **Release 1** | Full loop works on two laptops |
| Sun 5:00 PM | **Release 2** | Feature freeze: only fixes and docs after this |
| Sun 9:00 PM | **Final release** | Docs and fixes; tag `v1.0` |

## Things that must never happen

- **No secrets in Git.** AWS keys only in your local `.env` (it is in `.gitignore`). Copy `.env.example` to start.
- **No videos in Git.** Videos go to S3. GitHub blocks files over 100 MB.
- **No force-push to `main` or `develop`.** If `develop` breaks, use the **Revert** button on the merged PR, then fix it on a new feature branch.
- **Shared files are append-only:** `requirements.txt`, `package.json`, `README.md`. Add your lines; don't reorder or delete others'.

## Hackathon rules we must follow

- All code is written during the event (from 17 Dec). Commit often; the git history is checked.
- Credit any code or library we didn't write in the README "Credits" section.
- List the AI tools we used in the writeup.
- Every member: check in on WeMakeDevs and verify student status on AWS Builder Center.
