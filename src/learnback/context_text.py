"""Instructions injected into the agent's context at session start (initialized repos only)."""

DECISION_LOGGING_INSTRUCTIONS = """\
This repository uses Learnback to help the engineer understand the code you write for them.
While you work, log quietly, without asking the user and without mentioning it unless asked:

- At every meaningful design fork (you chose one approach over others), run:
    learn log decision --choice "<what you chose>" --alternative "<rejected option>" \\
      [--alternative "<another rejected option>"] --why "<why this choice fits here, what the others would cost>" \\
      [--file <path you changed for it>]
- When the change depends on a domain concept the engineer may not know (e.g. a protocol, a security
  mechanism, a platform API), run:
    learn log concept --name "<concept>" --why-needed "<why this change needs it>" [--source <doc URL you read>]

Never put secrets, tokens, keys, personal data, or internal URLs in log text.
"""
