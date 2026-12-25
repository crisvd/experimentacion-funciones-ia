# How AI was used in this repository

This project was built in a pair-programming session with an AI assistant (Claude, Anthropic), working from the repository owner's goals; the commit history declares it with `Co-Authored-By` trailers.

**What the AI did:** proposed the design, wrote the simulator and its closed-form truth, the statistics, the nine measured pitfalls, the planning and validation code, the frozen-plan mechanism and the decision rule, the report generator, the notebook builder and runner, the tests, the documentation and the CI workflow; ran them and interpreted what they showed. Several of its own mistakes were caught by its tests or by re-reading its own measurements; they are listed in the README.

**What the owner did:** chose the project (experimentation for AI features, aimed at a product-owner role), the constraints (zero cost, offline, public repository) and reviewed the results.

**What was and was not verified:** the tests run in CI and pass, the simulator is checked against its closed form, the sample-size formulas against simulation, and the notebook and report are re-generated in CI. **No real experiment, product, customer or effect is involved.** The feature, the numbers, the margins and the thresholds are inventions of this repository; the results show how a method behaves, not what an AI assistant does for anyone.
