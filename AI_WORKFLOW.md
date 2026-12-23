# AI workflow

OpenAI Codex inspected the supplied files, drafted the Python and browser code, wrote tests and checked the running app in Chromium. The work started with a comparison of card references, journal IDs, amounts and posting dates. Those checks informed the review rules and the expected results in the evaluation file.

One AI-written access check searched the entire response for the letters “apex”. That also matched “CAPEX” in a shared policy identifier. Three checks failed even when the restricted firm was absent. The check now looks for the actual legal name, billing email and record IDs. Separate tests check the firm key, unauthorized decisions and restricted assignments. The policy remains visible.

The model has a deliberately narrow role. It can recommend a treatment and wording within a fixed set. Code supplies the amounts, recipient, evidence and policy. The default replay uses deterministic choices. The live OpenAI integration was validated using GPT-4.1 Mini. During live testing, the model incorrectly classified a suspicious transaction as needing clarification instead of quarantine. The deterministic validation layer detected the conflict. I refined the prompt to prioritize security rules while preserving
the existing validation safeguards. All 70 evaluation checks subsequently passed in live mode.
