# Security notes

- Never commit API keys, tokens or passwords. None are in this repo.
- The Databento client reads `DATABENTO_API_KEY` from the environment. Set it in your shell or user environment, never in code, config files or notebooks.
- `.env` is git-ignored. If you use one, keep it local.
- If a key is ever committed, revoke it at the provider immediately. Rewriting git history alone is not enough.