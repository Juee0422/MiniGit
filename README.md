# MiniGit

**MiniGit** is a lightweight, educational version control system built completely from scratch in Python using only the standard library.

It demonstrates how Git works internally — content-addressed storage, SHA-256 hashing, staging areas, immutable commit graphs, branches, unified diffs, safe restoration, and 3-way branch merging — without wrapping or calling `git` under the hood.

> **Disclaimer:** MiniGit is an educational implementation inspired by Git. It is **not** compatible with real Git repositories and simplifies several internals (object headers, compression, index format, and merge resolution) so every piece is easy to read and learn from.

---

## Features

- [x] **Repository initialization** (`init`) with `.minigit/` internal layout
- [x] **Content-addressed object storage** using SHA-256 with deduplication & corruption checks
- [x] **Recursive file staging** (`add`) supporting multiple files, directories, and tracked deletions
- [x] **Working tree status** (`status`) distinguishing staged, unstaged, deleted, and untracked files
- [x] **Commit snapshots** (`commit`) with deterministic IDs, parent links, timestamps, and author config
- [x] **Commit history** (`log` and `log --oneline`) with parent and merge ancestry
- [x] **Unified diffs** (`diff` and `diff --staged`) with binary file detection
- [x] **Safe file restoration** (`restore` and `checkout <commit> -- <file>`) preserving exact binary bytes
- [x] **Branch management** (`branch`, `switch`, `switch -c`) with safety checks against data loss
- [x] **Simplified 3-way branch merging** (`merge`) with fast-forward, 2-parent merge commits, and non-destructive conflict reporting
- [x] **Repository configuration** (`config`) for `user.name` and `user.email`
- [x] **Safety & integrity**: atomic writes (`tempfile` + `os.fsync` + `os.replace`), SHA-256 verification, and path-traversal protection
- [x] **Automated test suite** using `unittest` (44 tests)

---

## Technology Stack

- **Python 3.11+** (tested on Python 3.13)
- **Standard library only** — zero external runtime dependencies:
  - `hashlib` — SHA-256 content and commit hashing
  - `pathlib` & `os` — filesystem operations and path safety
  - `json` — readable metadata, config, staging index, and commit serialization
  - `argparse` — command-line interface
  - `dataclasses` — clean immutable/structured models
  - `difflib` — unified diff generation
  - `tempfile` — atomic file writes & isolated tests
  - `datetime` — UTC ISO 8601 timestamps
  - `unittest` — automated test suite

---

## Project Architecture

```text
MiniGit/
├── minigit/
│   ├── __init__.py       # Package version & metadata
│   ├── cli.py            # argparse CLI commands, formatting, and exit codes
│   ├── repository.py     # Repository initialization, scanning, and status
│   ├── objects.py        # SHA-256 hashing and content-addressed object database
│   ├── staging.py        # Staging index (.minigit/index.json) and `add` logic
│   ├── commits.py        # Commit model, deterministic IDs, refs, and history BFS
│   ├── branches.py       # Branch validation, switching, and safe file restoration
│   ├── merge.py          # LCA ancestry lookup, fast-forward & 3-way merge
│   ├── diff.py           # Unified diff generation and binary detection
│   ├── config.py         # Repository config (.minigit/config.json)
│   └── utils.py          # Shared paths, atomic writes, JSON helpers, path safety
├── tests/
│   ├── __init__.py       # Shared isolated temp-repo TestCase
│   ├── test_init.py
│   ├── test_objects.py
│   ├── test_staging.py
│   ├── test_commits.py
│   ├── test_branches.py
│   ├── test_merge.py
│   ├── test_restore.py
│   └── test_diff_config_cli.py
├── main.py               # Entry point (`python3 main.py <command>`)
├── minigit.py            # Backward-compatible wrapper (`python3 minigit.py <command>`)
├── pyproject.toml        # Packaging metadata & `minigit` console script
├── LICENSE               # MIT License
├── .gitignore            # Excludes .minigit/, __pycache__/, build artifacts
└── README.md
```

---

## Installation

### Option 1 — Run directly with Python (no install required)

```bash
git clone https://github.com/Juee0422/MiniGit.git
cd MiniGit
python3 main.py --help
```

### Option 2 — Install editable CLI command (`minigit`)

```bash
pip install -e .
minigit --help
```

---

## Command Reference

| Command | Description |
| :--- | :--- |
| `minigit init` | Initialize a new `.minigit/` repository in the current directory. |
| `minigit config user.name "<name>"` | Set the author name stored in `.minigit/config.json`. |
| `minigit config user.email "<email>"` | Set the author email stored in `.minigit/config.json`. |
| `minigit config <key>` | Read a configuration value. |
| `minigit config --list` | List all configured key-value pairs. |
| `minigit add <path>...` | Stage one or more files, directories (recursively), or tracked deletions. |
| `minigit status` | Show current branch, staged changes, unstaged changes, and untracked files. |
| `minigit diff` | Show unified diff between working tree files and `HEAD`. |
| `minigit diff --staged` | Show unified diff between staged changes and `HEAD`. |
| `minigit commit -m "<msg>"` | Commit staged changes (supports `--allow-empty`). |
| `minigit log` | Show full commit history (newest first). |
| `minigit log --oneline` | Show compact single-line commit history. |
| `minigit restore <file>` | Restore `<file>` from `HEAD` (supports `--source <ref>` and `--force`). |
| `minigit checkout <commit> -- <file>` | Restore `<file>` from a specific commit or branch (supports `--force`). |
| `minigit branch` | List all branches (`*` marks the current branch). |
| `minigit branch <name>` | Create a new branch at the current commit. |
| `minigit switch <name>` | Safely switch to an existing branch. |
| `minigit switch -c <name>` | Create a new branch and switch to it. |
| `minigit merge <name>` | Merge `<name>` into the current branch. |

---

## Example Terminal Session

```text
$ minigit init
Initialized empty MiniGit repository in '/path/to/demo/.minigit'.

$ minigit config user.name "Juee Patil"
Set user.name = Juee Patil

$ minigit config user.email "juee@example.com"
Set user.email = juee@example.com

$ minigit add index.html notes.txt
Added 'index.html' to staging area (ea4311e, new object).
Added 'notes.txt' to staging area (9060554, new object).

$ minigit status
On branch main

Changes to be committed:
  new file:   index.html
  new file:   notes.txt

$ minigit commit -m "Initial website"
[main b853ba6] Initial website
 2 files changed.

$ minigit diff
diff --minigit a/index.html b/index.html
--- a/index.html
+++ b/index.html
@@ -1 +1,2 @@
-<h1>Hello MiniGit</h1>
+<h1>Hello MiniGit v2</h1>
+<p>Built from scratch.</p>

$ minigit switch -c feature/about
Switched to a new branch 'feature/about'.

$ minigit add about.html && minigit commit -m "Add about page"
[feature/about 4da4fa5] Add about page
 1 file changed.

$ minigit switch main
Switched to branch 'main' (0 updated, 1 removed).

$ minigit merge feature/about
Merged branch 'feature/about' into 'main' as commit 6d7836e.
 (1 updated, 0 removed).

$ minigit log --oneline
6d7836e Merge branch 'feature/about' into main
f03fc91 Add README
4da4fa5 Add about page
37c9ce2 Update homepage
b853ba6 Initial website
```

### Safe Conflict Handling

When two branches modify the same file differently, MiniGit refuses to overwrite your working tree:

```text
$ minigit merge conflict-branch
Merge conflict: could not merge 'conflict-branch' into 'main'.
Your working tree was left unchanged. Conflicting files:
  - notes.txt (modify/modify: main=4c2f633, conflict-branch=db8672c)
Resolve the conflicts manually, commit the result, and try again.
```

---

## How MiniGit Works Internally

### Internal `.minigit/` Layout

```text
.minigit/
├── HEAD                  # Current branch name (e.g. "main")
├── config.json           # Author configuration (user.name, user.email)
├── index.json            # Delta staging index ({path: sha256 | null})
├── objects/
│   └── <sha256>          # Immutable raw file bytes (content-addressed)
├── commits/
│   └── <commit-id>.json  # Commit metadata + full {path: sha256} snapshot
└── refs/
    └── heads/
        └── main          # Latest commit ID on branch `main`
```

### 1. Object Storage & SHA-256
Whenever you run `minigit add`, MiniGit reads the file in **binary mode** (`rb`), computes its SHA-256 digest, and writes the raw bytes to `.minigit/objects/<sha256>`. Two files with identical content share a **single** object automatically (deduplication). Whenever an object is read back, MiniGit re-hashes the bytes to verify it has not been corrupted.

### 2. Staging Index (`.minigit/index.json`)
MiniGit uses a simplified *delta* staging index: it stores only changes staged since the latest commit (`HEAD`). Staged additions/modifications map `"path"` to a SHA-256 hash; staged deletions map `"path"` to `null`. When a commit succeeds, `index.json` is cleared to `{}`.

### 3. Commits & Parent Graph
Each commit stores a JSON object containing `author`, `timestamp`, `message`, `parents` (empty for the initial commit, 1 parent for normal commits, 2 parents for merge commits), and `files` (a sorted `{path: sha256}` snapshot of every tracked file). The commit's `id` is the SHA-256 hash of its canonical JSON payload, making IDs deterministic.

### 4. Branches & Merging
A branch is simply a file inside `.minigit/refs/heads/` containing a commit ID. Switching branches verifies that no staged or uncommitted work would be overwritten, pre-validates all target objects, removes files absent from the target snapshot, writes updated files atomically, and updates `.minigit/HEAD`.

Merging finds the closest common ancestor (Lowest Common Ancestor via BFS):
- If the target branch is already reachable from `HEAD` → *Already up to date*.
- If `HEAD` is reachable from the target branch → *Fast-forward*.
- Otherwise → *3-way file-level merge*, creating a two-parent merge commit when conflict-free, or aborting safely with a conflict report if both sides changed the same path differently.

---

## Differences & Limitations vs. Real Git

| Aspect | MiniGit | Real Git |
| :--- | :--- | :--- |
| Object format | Raw file bytes named by SHA-256 | `"<type> <size>\0<content>"` header, zlib-compressed, sharded dirs |
| Tree structure | Flat `{path: sha256}` dict inside commit JSON | Recursive binary `tree` objects |
| Staging area | Delta JSON (`index.json`), cleared after commit | Full binary `.git/index` with stat caches |
| `HEAD` format | Plain branch name (`main`) | Symbolic ref (`ref: refs/heads/main`) or detached commit |
| Merging | Whole-file 3-way merge; non-destructive conflict report | Line-level 3-way merge with conflict markers & recursive/ort strategies |
| Metadata | File paths & raw bytes only (no empty dirs or file modes) | Tracks file modes (`100644`/`100755`), symlinks, submodules |
| Networking | Local repositories only | Remotes, fetch, pull, push, packfiles |
| Garbage collection | None (objects stay stored) | `git gc` / pruning unreachable objects |

---

## Running Automated Tests

```bash
python3 -m unittest discover -s tests -v
```

The suite covers repository init/reinit, SHA-256 hashing and corruption checks, deduplication, recursive staging, path-traversal protection, all `status` states, commit chains, deterministic IDs, `log`, unified diffs, `config`, `restore`/`checkout`, branching, safe switching, fast-forward/3-way merges, and conflict detection.

---

## Future Improvements

- Line-level 3-way merging with inline conflict markers (`<<<<<<<`, `=======`, `>>>>>>>`)
- `minigit reset` / unstaging support and `minigit rm`
- `.minigitignore` pattern matching (similar to `.gitignore`)
- Detached `HEAD` support for `checkout <commit>`
- Branch deletion (`minigit branch -d <name>`) and tags
- Zlib compression and sharded object directories (`objects/ab/cdef...`)

---

## License

Released under the [MIT License](LICENSE).
