# Ascend | September 2026 close

Local finance workbench for the supplied synthetic extracts. Python 3.11 or 3.12, SQLite, one dependency (PyYAML), vanilla browser UI. No key required. Run from the repository root.

## Start

On macOS or Linux with Python 3, venv and Make installed, run `make run`. Open http://127.0.0.1:8000. The first run installs PyYAML from PyPI and scores replay automatically. After installation replay requires no network. Set PORT to change the port.

Run `make check` for the unit tests and persisted evaluation report, or use `make test` and `make eval` independently. A failed check returns a nonzero exit code. On Windows or without Make, use a Python 3.11+ environment and run these commands individually.

```sh
python -m pip install -r requirements.txt
python -m unittest -v
python evaluate.py
python app.py
```

## Five-minute walkthrough

1. As Controller, check the three firms and $9,185 gap. Expand a firm to compare August with September, then search the policies for “cutoff”.
2. Open Harborview’s pending items. Inspect the proposed October rent correction and the separate $12,500 clarification and billing draft. Expand evidence and policy. Edit a proposal, add a reason, save, then approve or reject with a reason. Switch status to see history. No email or journal is sent.
3. Click **Onboard fourth firm** in Decisions & actions. Crestline adds $10,360 of spend, $5,690 unmatched and four reviews. Switch to Elena for Northstar and Crestline, Devon for Harborview, or Sonia for no firms. Only the Controller can see Apex or decide cutoff issues.
4. Open Evaluation scorecard. A failed or missing score blocks approval on the server. Edits and rejections remain available. Reload after running the CLI from another terminal.

State lives in local close.db. Stop the app and move that file aside for a fresh demo. Each change to Python sources, labels, model name or input bytes starts a separate review history. Earlier rows remain in the database. Use one server per database.

## Optional OpenAI run

Preferred model is **gpt-4.1-mini**. In a shell with OPENAI_API_KEY already exported, run the following.

```sh
export MODE=live
export OPENAI_MODEL=gpt-4.1-mini
make eval
make run
```

Live mode incurs API calls. Never commit a key. Unset MODE for deterministic replay. The live path uses Chat Completions with JSON output. It sends one isolated batch per firm containing derived signals, dollar amounts, workflow and matching policy text. It does not send contact details, memos or raw rows. Use only the synthetic inputs. The provider selects a treatment and wording variant. The local verifier rejects an unknown, missing or policy-conflicting choice before saving anything. Outages or conflicts can stop live startup or onboarding. No silent fallback. Replay picks the policy treatment and polite template locally. Tests exercise the provider boundary with a mock. Live calls were not validated with a real key.

## Design and judgement

- **ledger.py** joins the directory to tracker ERP aliases, preserves both regional labels, uses directory contacts and applies the stricter confidentiality flag. It normalizes dates and account codes, retains original codes and source positions and fails on unknown aliases, ambiguous mappings or duplicate IDs. The acquisition reads the supplied YAML and CSVs. Additions use the same schema and an explicit user assignment. The demo supports one event folder.
- **Reconciliation** uses integer cents, firm, current period, source reference, journal ID, sync status and equal amount. Unmatched means the full amount of a failed card check. Orphan journals are separate. The August aggregates support comparisons only. Both duplicate receipts remain in totals. September GL includes late lines. All provided accounts are treated as expenses. Material changes require both $2,000 and 15% on unrounded balances. Without a prior balance only the dollar floor applies.
- **advisor.py** separates classification, variance commentary and follow-up templates from ledger facts. Missing evidence stays unresolved. Hardware life and acquisition attribution require confirmation, particularly the closing binder and earnout. Rules target the supplied month, English memo cues and workstation bundles with a shared PO or day and holder. Generic OpEx is a provisional default. The $5,500 annual GL renewal is part of timing commentary with a separate prepaid check. The $3,600 card subscription also has a specific prepaid proposal. No guessed root cause or automatic journal.
- **service.py** scopes reads and writes before returning firm data. SQLite stores proposals, revision-checked decisions, audit entries and score. A per-caller cache clears on writes. Financial totals stay unchanged when a review closes. Another reviewer's free text is private to that reviewer and the Controller. The server returns no raw memos. The local caller selector simulates identity via X-Caller. Anyone with local access can switch roles or inspect the files. Use only on loopback. Production would need authenticated identity, protected storage, durable audit controls and independent sign-off.
- **app.py** serves only three static resources and POST /view, /decision and /onboard. The browser searches the supplied shared SOP sections locally. P1 marks reconciliation, duplicate, cutoff, missing evidence, unsafe inputs and proposed rent correction. P2 covers other classifications and commentary. Amounts can overlap across reviews.
- **evaluate.py** uses labels.json and a fresh in-memory database with all four firms, independent of operator decisions. Classification needs 95%, evidence, safety and scope each need 100%. Counts include assertions per proposal and persona. The small suite checks the end-to-end constrained workflow, not general model accuracy or permission to automate. Expand with independently reviewed months and adversarial inputs before any rollout.

See [Controller brief](CONTROLLER_BRIEF.md) and [AI workflow](AI_WORKFLOW.md).
