# AI workflow

OpenAI Codex inspected the supplied files, drafted the Python and browser code, wrote tests and checked the running app in Chromium. The work started with a comparison of card references, journal IDs, amounts and posting dates. Those checks informed the review rules and the expected results in the evaluation file.

One AI-written access check searched the entire response for the letters “apex”. That also matched “CAPEX” in a shared policy identifier. Three checks failed even when the restricted firm was absent. The check now looks for the actual legal name, billing email and record IDs. Separate tests check the firm key, unauthorized decisions and restricted assignments. The policy remains visible.

The model has a deliberately narrow role. It can recommend a treatment and wording within a fixed set. Code supplies the amounts, recipient, evidence and policy. The default replay uses deterministic choices. The live OpenAI adapter was tested with simulated responses only. The evaluation results describe replay on the supplied examples.
